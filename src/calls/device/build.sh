#!/usr/bin/env sh
set -e
cd "$(dirname "$0")"
[ -f go.mod ] || go mod init callbridge
go get "github.com/purpshell/meowcaller@${MEOWCALLER_REF:-main}"
go get modernc.org/sqlite
go mod tidy
CGO_ENABLED=0 go build -trimpath -o callbridge .
echo "OK: $(pwd)/callbridge"
