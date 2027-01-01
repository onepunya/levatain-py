package main

import (
	"bufio"
	"context"
	"encoding/base64"
	"encoding/binary"
	"encoding/json"
	"fmt"
	"math"
	"os"
	"strconv"
	"sync"
	"time"

	"github.com/purpshell/meowcaller"
	whatsmeow "github.com/polymorfa/hypermeow"
	"github.com/polymorfa/hypermeow/store"
	"github.com/polymorfa/hypermeow/store/sqlstore"
	"github.com/polymorfa/hypermeow/types/events"
	waLog "github.com/polymorfa/hypermeow/util/log"
	_ "modernc.org/sqlite"
)

const (
	ringTimeout  = 45 * time.Second
	replyTimeout = 90 * time.Second
	silenceEnd   = 1500 * time.Millisecond
	noSpeech     = 10 * time.Second
	maxListen    = 20 * time.Second
	quietFloor   = 0.002
	tailDelay    = 1500 * time.Millisecond
)

type command struct {
	Cmd      string `json:"cmd"`
	ID       string `json:"id"`
	To       string `json:"to"`
	Phone    string `json:"phone"`
	File     string `json:"file"`
	Greeting string `json:"greeting"`
	Listen   bool   `json:"listen"`
	Record   string `json:"record"`
	Live     bool   `json:"live"`
	Data     string `json:"data"`
}

type session struct {
	mu       sync.Mutex
	id       string
	call     *meowcaller.Call
	greeting string
	record   string
	listen   bool
	ready    bool
	accepted bool
	started  bool
	hearing  bool
	samples  []float32
	peak     float64
	frames   int
	quiet    bool
	since    time.Time
	voice    time.Time
	timer    *time.Timer
	done     bool
	outgoing bool
	live     bool // percakapan dua arah dengan Gemini Live
	duplex   bool
	out      *voiceBuffer
}

// voiceBuffer adalah sumber audio yang tidak pernah habis: hening kalau kosong.
type voiceBuffer struct {
	mu   sync.Mutex
	data []float32
}

func (b *voiceBuffer) ReadFrame() ([]float32, error) {
	b.mu.Lock()
	defer b.mu.Unlock()
	frame := make([]float32, meowcaller.FrameSamples)
	b.data = b.data[copy(frame, b.data):]
	return frame, nil
}

func (b *voiceBuffer) Close() error { return nil }

func (b *voiceBuffer) push(pcm []byte) {
	b.mu.Lock()
	defer b.mu.Unlock()
	for i := 0; i+1 < len(pcm); i += 2 {
		b.data = append(b.data, float32(int16(binary.LittleEndian.Uint16(pcm[i:])))/32768)
	}
}

func (b *voiceBuffer) clear() {
	b.mu.Lock()
	defer b.mu.Unlock()
	b.data = nil
}

func (b *voiceBuffer) empty() bool {
	b.mu.Lock()
	defer b.mu.Unlock()
	return len(b.data) == 0
}

// bye menutup panggilan setelah salam penutup selesai diputar.
func (s *session) bye(out *voiceBuffer) {
	fmt.Fprintln(os.Stderr, "[bye] menutup panggilan")
	time.Sleep(2500 * time.Millisecond)
	for i := 0; i < 100 && !out.empty(); i++ {
		time.Sleep(100 * time.Millisecond)
	}
	time.Sleep(tailDelay)
	s.finish("hangup")
}

func (s *session) converse() {
	s.mu.Lock()
	if s.done {
		s.mu.Unlock()
		return
	}
	s.duplex = true
	s.out = &voiceBuffer{}
	player := meowcaller.NewPlayer()
	s.call.Subscribe(player)
	player.Play(s.out)
	s.mu.Unlock()
	s.deadline(90*time.Second, "idle")
	time.AfterFunc(10*time.Minute, func() { s.finish("max_duration") })
}

var (
	outMu     sync.Mutex
	curMu     sync.Mutex
	current   *session
	wa        *whatsmeow.Client
	caller    *meowcaller.Client
	threshold = 0.015
)

func emit(event string, data map[string]any) {
	if data == nil {
		data = map[string]any{}
	}
	data["event"] = event
	line, err := json.Marshal(data)
	if err != nil {
		return
	}
	outMu.Lock()
	defer outMu.Unlock()
	fmt.Println(string(line))
}

func fail(id string, err error) {
	emit("error", map[string]any{"id": id, "message": err.Error()})
}

func active() *session {
	curMu.Lock()
	defer curMu.Unlock()
	return current
}

func claim(next *session) bool {
	curMu.Lock()
	defer curMu.Unlock()
	if current != nil {
		return false
	}
	current = next
	return true
}

func (s *session) finish(reason string) {
	s.mu.Lock()
	if s.done {
		s.mu.Unlock()
		return
	}
	s.done = true
	s.hearing = false
	var call *meowcaller.Call
	if s.outgoing || s.accepted {
		call = s.call
	}
	if s.timer != nil {
		s.timer.Stop()
	}
	s.mu.Unlock()
	curMu.Lock()
	if current == s {
		current = nil
	}
	curMu.Unlock()
	if call != nil {
		_ = call.Hangup()
	}
	emit("ended", map[string]any{"id": s.id, "reason": reason})
}

func (s *session) deadline(wait time.Duration, reason string) {
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.timer != nil {
		s.timer.Stop()
	}
	if s.done {
		return
	}
	s.timer = time.AfterFunc(wait, func() { s.finish(reason) })
}

func (s *session) stopTimer() {
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.timer != nil {
		s.timer.Stop()
	}
}

func (s *session) play(path string, then func()) {
	source, err := meowcaller.WAVFile(path)
	if err != nil {
		fail(s.id, err)
		s.finish("audio_error")
		return
	}
	player := meowcaller.NewPlayer()
	var once sync.Once
	player.OnFinish(func() { once.Do(func() { go then() }) })
	s.call.Subscribe(player)
	player.Play(source)
}

func (s *session) begin() {
	s.mu.Lock()
	if s.started || s.done || !s.ready || !s.accepted {
		s.mu.Unlock()
		return
	}
	s.started = true
	s.mu.Unlock()
	s.deadline(3*time.Minute, "max_duration")
	emit("answered", map[string]any{"id": s.id})
	time.Sleep(600 * time.Millisecond)
	s.play(s.greeting, func() {
		if s.listen && s.live {
			s.converse()
			return
		}
		if s.listen {
			s.hear()
			return
		}
		s.close()
	})
}

func (s *session) close() {
	time.Sleep(tailDelay)
	s.finish("done")
}

func (s *session) hear() {
	s.mu.Lock()
	s.hearing = true
	s.samples = nil
	s.peak, s.frames = 0, 0
	s.since = time.Now()
	s.voice = time.Time{}
	s.mu.Unlock()
	tick := time.NewTicker(200 * time.Millisecond)
	defer tick.Stop()
	for range tick.C {
		s.mu.Lock()
		if s.done {
			s.mu.Unlock()
			return
		}
		spoke := !s.voice.IsZero()
		over := time.Since(s.since) > maxListen ||
			(spoke && time.Since(s.voice) > silenceEnd) ||
			(!spoke && time.Since(s.since) > noSpeech)
		if !over {
			s.mu.Unlock()
			continue
		}
		s.hearing = false
		samples := s.samples
		s.samples = nil
		peak, frames := s.peak, s.frames
		s.mu.Unlock()
		// stderr masuk ke logs/callbridge.log
		fmt.Fprintf(os.Stderr, "[vad] frames=%d peak=%.5f threshold=%.5f spoke=%v\n", frames, peak, threshold, spoke)
		file := ""
		// suara pelan di bawah ambang tetap dikirim ke AI
		if spoke || peak > quietFloor {
			if err := writeWAV(s.record, samples); err != nil {
				fail(s.id, err)
			} else {
				file = s.record
			}
		}
		s.mu.Lock()
		s.quiet = file == ""
		s.mu.Unlock()
		s.deadline(replyTimeout, "reply_timeout")
		emit("heard", map[string]any{"id": s.id, "file": file})
		return
	}
}

func (s *session) feed(frame []float32) {
	var sum float64
	for _, v := range frame {
		sum += float64(v) * float64(v)
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.duplex && len(frame) > 0 {
		// semua suara dikirim, termasuk hening: Gemini yang menentukan giliran
		pcm := make([]byte, len(frame)*2)
		for i, v := range frame {
			binary.LittleEndian.PutUint16(pcm[i*2:], uint16(int16(math.Max(-1, math.Min(1, float64(v)))*32767)))
		}
		emit("audio", map[string]any{"id": s.id, "data": base64.StdEncoding.EncodeToString(pcm)})
		return
	}
	if !s.hearing || len(frame) == 0 {
		return
	}
	s.samples = append(s.samples, frame...)
	rms := math.Sqrt(sum / float64(len(frame)))
	s.frames++
	s.peak = math.Max(s.peak, rms)
	if rms > threshold {
		s.voice = time.Now()
	}
}

func (s *session) attach(call *meowcaller.Call) {
	s.mu.Lock()
	s.call = call
	s.mu.Unlock()
	call.OnEnd(func(reason string) { s.finish(reason) })
	call.Receive(meowcaller.SinkFunc(s.feed))
	call.OnReady(func() {
		s.mu.Lock()
		s.ready = true
		s.mu.Unlock()
		go s.begin()
	})
}

func writeWAV(path string, samples []float32) error {
	file, err := os.Create(path)
	if err != nil {
		return err
	}
	defer file.Close()
	size := uint32(len(samples) * 2)
	rate := uint32(meowcaller.SampleRate)
	header := []any{
		[]byte("RIFF"), 36 + size, []byte("WAVEfmt "), uint32(16), uint16(1), uint16(1),
		rate, rate * 2, uint16(2), uint16(16), []byte("data"), size,
	}
	for _, part := range header {
		if err := binary.Write(file, binary.LittleEndian, part); err != nil {
			return err
		}
	}
	pcm := make([]int16, len(samples))
	for i, v := range samples {
		pcm[i] = int16(math.Max(-1, math.Min(1, float64(v))) * 32767)
	}
	return binary.Write(file, binary.LittleEndian, pcm)
}

func pair(ctx context.Context, phone string) {
	if wa.Store.ID != nil {
		emit("ready", nil)
		return
	}
	wa.Disconnect()
	codes, err := wa.GetQRChannel(ctx)
	if err != nil {
		fail("", err)
		return
	}
	if err := wa.Connect(); err != nil {
		fail("", err)
		return
	}
	first, open := <-codes
	if !open || first.Event != "code" {
		wa.Disconnect()
		fail("", fmt.Errorf("pairing tidak bisa dimulai: event=%q error=%v", first.Event, first.Error))
		return
	}
	code, err := wa.PairPhone(ctx, phone, true, whatsmeow.PairClientChrome, "Chrome (Linux)")
	if err != nil {
		fail("", err)
		return
	}
	emit("pair_code", map[string]any{"code": code})
	go func() {
		for range codes {
		}
	}()
}

func dial(ctx context.Context, cmd command) {
	s := &session{id: cmd.ID, greeting: cmd.Greeting, record: cmd.Record, listen: cmd.Listen, outgoing: true, live: cmd.Live}
	if !wa.IsLoggedIn() {
		fail(cmd.ID, fmt.Errorf("perangkat panggilan belum tersambung"))
		emit("ended", map[string]any{"id": cmd.ID, "reason": "offline"})
		return
	}
	if !claim(s) {
		emit("ended", map[string]any{"id": cmd.ID, "reason": "busy"})
		return
	}
	call, err := caller.Call(ctx, cmd.To)
	if err != nil {
		fail(cmd.ID, err)
		s.finish("call_failed")
		return
	}
	call.OnPeerAccept(func() {
		s.mu.Lock()
		s.accepted = true
		s.mu.Unlock()
		go s.begin()
	})
	s.attach(call)
	s.deadline(ringTimeout, "no_answer")
}

func incoming(call *meowcaller.Call) {
	s := &session{id: call.ID(), call: call}
	if !claim(s) {
		return
	}
	call.OnEnd(func(reason string) { s.finish(reason) })
	peer := call.Peer()
	number := ""
	if pn, err := wa.Store.LIDs.GetPNForLID(context.Background(), peer); err == nil {
		number = pn.User
	}
	s.deadline(ringTimeout, "missed")
	emit("incoming", map[string]any{"id": s.id, "from": peer.User, "number": number})
}

func handle(ctx context.Context, cmd command) {
	switch cmd.Cmd {
	case "pair":
		pair(ctx, cmd.Phone)
		return
	case "call":
		dial(ctx, cmd)
		return
	}
	s := active()
	if s == nil || s.id != cmd.ID {
		return
	}
	switch cmd.Cmd {
	case "answer":
		s.mu.Lock()
		s.greeting, s.record, s.listen, s.accepted = cmd.Greeting, cmd.Record, cmd.Listen, true
		s.live = cmd.Live
		call := s.call
		s.mu.Unlock()
		s.attach(call)
		if err := call.Answer(); err != nil {
			fail(s.id, err)
			s.finish("answer_failed")
			return
		}
		s.deadline(ringTimeout, "no_media")
	case "ignore":
		curMu.Lock()
		current = nil
		curMu.Unlock()
		s.stopTimer()
		s.mu.Lock()
		s.done = true
		s.mu.Unlock()
	case "reply":
		s.deadline(2*time.Minute, "max_duration")
		s.mu.Lock()
		quiet := s.quiet
		s.mu.Unlock()
		// lanjut mendengarkan, tutup hanya kalau penelepon diam
		next := s.hear
		if quiet {
			next = s.close
		}
		s.play(cmd.File, next)
	case "chunk", "flush", "fallback", "bye":
		s.mu.Lock()
		out := s.out
		if cmd.Cmd == "fallback" {
			s.live, s.duplex = false, false
		}
		s.mu.Unlock()
		if out == nil {
			return
		}
		switch cmd.Cmd {
		case "chunk":
			data, err := base64.StdEncoding.DecodeString(cmd.Data)
			if err != nil {
				fail(s.id, err)
				return
			}
			out.push(data)
			s.deadline(90*time.Second, "idle")
		case "flush":
			out.clear()
		case "fallback":
			go s.hear()
		case "bye":
			go s.bye(out)
		}
	case "hangup":
		s.finish("hangup")
	}
}

func main() {
	ctx := context.Background()
	if value, err := strconv.ParseFloat(os.Getenv("CALL_VAD_RMS"), 64); err == nil && value > 0 {
		threshold = value
	}
	path := "callbridge.db"
	if len(os.Args) > 1 {
		path = os.Args[1]
	}
	dsn := "file:" + path + "?_pragma=foreign_keys(1)&_pragma=busy_timeout(10000)"
	container, err := sqlstore.New(ctx, "sqlite", dsn, waLog.Noop)
	if err != nil {
		fail("", err)
		os.Exit(1)
	}
	device, err := container.GetFirstDevice(ctx)
	if err != nil {
		fail("", err)
		os.Exit(1)
	}
	versionCtx, cancel := context.WithTimeout(ctx, 15*time.Second)
	if version, err := whatsmeow.GetLatestVersion(versionCtx, nil); err == nil {
		store.SetWAVersion(*version)
	}
	cancel()
	wa = whatsmeow.NewClient(device, waLog.Noop)
	wa.AddEventHandler(func(raw any) {
		switch raw.(type) {
		case *events.Connected:
			emit("ready", nil)
		case *events.LoggedOut:
			emit("logged_out", nil)
		}
	})
	caller = meowcaller.NewClient(wa)
	caller.OnIncomingCall(incoming)
	if wa.Store.ID == nil {
		emit("need_pair", nil)
	} else if err := wa.Connect(); err != nil {
		fail("", err)
		os.Exit(1)
	}
	input := bufio.NewScanner(os.Stdin)
	for input.Scan() {
		var cmd command
		if err := json.Unmarshal(input.Bytes(), &cmd); err != nil {
			fail("", err)
			continue
		}
		handle(ctx, cmd)
	}
	if s := active(); s != nil {
		s.finish("shutdown")
	}
	wa.Disconnect()
}
