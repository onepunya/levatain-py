"""Zerochan client port matching the Levatain-MD API surface."""
from __future__ import annotations
import asyncio, json, random, re, time
from urllib.parse import quote, urlparse, unquote
import httpx

BASE_URL = "https://www.zerochan.net"
DEFAULT_UA = "Levatain-MD - Foxy"

class ZerochanError(RuntimeError):
    def __init__(self, message: str, status: int = 0, body=None):
        super().__init__(message); self.status = status; self.body = body

def decode_entities(value):
    import html
    return html.unescape(str(value or "")).replace("×", "×")

def parse_loose_json(raw):
    raw = str(raw or "").strip()
    if not raw: raise ZerochanError("Respons kosong", 502)
    try: return json.loads(raw)
    except Exception: pass
    body = re.sub(r'^\{\s*\{', '{', raw)
    html_at = re.search(r'<[a-z!/]', body, re.I)
    candidates = [body[:html_at.start()].strip()] if html_at else [body]
    for candidate in candidates:
        candidate = candidate[:candidate.rfind('}')+1] if '}' in candidate else candidate
        try: return json.loads(candidate)
        except Exception: pass
    raise ZerochanError("Respons JSON tidak bisa dibaca", 502, raw[:300])

def normalize_detail(data):
    if not isinstance(data, dict): return None
    ident = str(data.get('id') or '')
    return {'id': ident, 'primary': data.get('primary') or '', 'tags': data.get('tags') if isinstance(data.get('tags'), list) else [],
      'width': int(data.get('width') or 0), 'height': int(data.get('height') or 0), 'size': int(data.get('size') or 0),
      'hash': data.get('hash') or data.get('md5') or '', 'small': data.get('small') or '', 'medium': data.get('medium') or '',
      'large': data.get('large') or '', 'full': data.get('full') or '', 'pageUrl': f'{BASE_URL}/{ident}' if ident else ''}

def normalize_item(item):
    if not isinstance(item, dict): return None
    ident = str(item.get('id') or '')
    return {'id': ident, 'tag': item.get('tag') or '', 'tags': item.get('tags') if isinstance(item.get('tags'), list) else [],
      'thumbnail': item.get('thumbnail') or '', 'source': item.get('source') or '', 'width': int(item.get('width') or 0),
      'height': int(item.get('height') or 0), 'md5': item.get('md5') or '', 'pageUrl': f'{BASE_URL}/{ident}' if ident else '', 'full': item.get('full') or ''}

def parse_html_list(page_html, page=1):
    items=[]
    for match in re.finditer(r'<li[^>]*\bdata-id="(\d+)"[^>]*>([\s\S]*?)</li>', page_html, re.I):
        ident, block = match.groups(); img = re.search(r'<img\b[^>]*>', block, re.I); img = img.group(0) if img else ''
        def attr(name):
            m=re.search(r'\b'+name+r'="([^"]*)"', img, re.I); return decode_entities(m.group(1)) if m else ''
        title=attr('title'); alt=attr('alt'); src=attr('data-src') or attr('src')
        taglink=re.search(r'<p>\s*<a[^>]*href="([^"]+)"[^>]*>([^<]+)</a>', block, re.I)
        line=title.split('\n')[0] if title else ''; dims=re.search(r'(\d+)\s*[×x]\s*(\d+)', line, re.I)
        size=re.search(r'(\d+)\s*kb', line, re.I); fmt=re.search(r'\b(png|jpe?g|webp|avif|gif)\b', line, re.I)
        fav=re.search(r'class="fav"[^>]*>[\s\S]*?<b[^>]*>(\d+)</b>', block, re.I)
        parts=title.split('\n')
        items.append({'id':ident,'tag':alt,'tagSlug':decode_entities(taglink.group(1)) if taglink else '', 'tags':[alt] if alt else [],
          'thumbnail':src,'width':int(dims.group(1)) if dims else 0,'height':int(dims.group(2)) if dims else 0,
          'sizeKb':int(size.group(1)) if size else 0,'format':fmt.group(1).lower() if fmt else '', 'favorites':int(fav.group(1)) if fav else 0,
          'uploader':re.sub(r'^Uploaded by\s*','',parts[2]).strip() if len(parts)>=3 else '', 'source':'','md5':'', 'pageUrl':f'{BASE_URL}/{ident}','full':''})
    return {'items':items,'page':page,'hasNext':bool(re.search(r'rel="next"',page_html,re.I))}

class ZerochanClient:
    def __init__(self, user_agent=DEFAULT_UA, min_interval_ms=1100, timeout_ms=20000, max_retries=2, client=None):
        self.user_agent=user_agent; self.min_interval_ms=max(0,int(min_interval_ms)); self.timeout_ms=timeout_ms; self.max_retries=max(0,int(max_retries)); self.client=client; self._last=0; self._lock=asyncio.Lock()
    async def _request(self,url,accept='application/json,text/html,*/*',headers=None,as_buffer=False,timeout_ms=None,max_retries=None):
        last=None; retries=self.max_retries if max_retries is None else max_retries
        own=self.client is None
        client=self.client or httpx.AsyncClient(timeout=(timeout_ms or self.timeout_ms)/1000,follow_redirects=True)
        try:
            for attempt in range(retries+1):
                async with self._lock:
                    delay=self._last+self.min_interval_ms/1000-time.monotonic()
                    if delay>0: await asyncio.sleep(delay)
                    self._last=time.monotonic()
                try:
                    response=await client.get(url,headers={'User-Agent':self.user_agent,'Accept':accept,'Accept-Language':'en-US,en;q=0.9,id;q=0.8',**(headers or {})},timeout=(timeout_ms or self.timeout_ms)/1000)
                except Exception as exc:
                    last=ZerochanError(f'Gagal menghubungi Zerochan: {exc}',0)
                    if attempt<retries: await asyncio.sleep(1.2*(attempt+1)); continue
                    raise last
                body=response.text if not as_buffer or not response.headers.get('content-type','').lower().startswith('image/') else ''
                if response.status_code==503 and 'Checking browser' in body: raise ZerochanError('Zerochan meminta verifikasi browser. Coba lagi nanti.',503)
                has_list='"items"' in body or 'thumbs2' in body or re.search(r'data-id="\d+"',body)
                if (response.status_code==429 or response.status_code>=500) and attempt<retries and not has_list:
                    last=ZerochanError(f'Zerochan error ({response.status_code})',response.status_code,body[:300]); await asyncio.sleep(1.5*(attempt+1)); continue
                if response.is_error and not (response.status_code in (404,500) and has_list): raise ZerochanError(f'Request Zerochan gagal ({response.status_code})',response.status_code,body[:300])
                return {'buffer':response.content,'contentType':response.headers.get('content-type',''),'status':response.status_code,'url':str(response.url)} if as_buffer else {'text':body,'status':response.status_code,'url':str(response.url)}
            raise last or ZerochanError('Request Zerochan gagal')
        finally:
            if own: await client.aclose()
    async def _get_json(self,url): return parse_loose_json((await self._request(url))['text'])
    async def suggest_tags(self,query):
        q=str(query or '').strip()
        if not q:return []
        text=(await self._request(f'{BASE_URL}/suggest?q={quote(q)}',accept='text/html,*/*'))['text']
        out=[]
        for line in text.splitlines():
            if line.strip():
                parts=line.strip().split('|'); out.append({'name':parts[0].strip(),'type':parts[1].strip() if len(parts)>1 else '', 'count':parts[2].strip() if len(parts)>2 else ''})
        return out
    async def get_image(self,ident):
        clean=re.sub(r'\D','',str(ident or ''))
        if not clean: raise ZerochanError('id gambar wajib diisi',400)
        data=await self._get_json(f'{BASE_URL}/{clean}?json'); detail=normalize_detail(data)
        if not detail or not detail['id']: raise ZerochanError('Gambar tidak ditemukan',404,data)
        return detail
    async def get_images(self,ids): return [await self.get_image(i) for i in (ids or [])]
    async def get_tag_images(self,tags,**opts):
        tags=tags if isinstance(tags,list) else [tags]; tags=[str(t).strip() for t in tags if str(t or '').strip()]
        if not tags:return await self.get_all_images(**opts)
        page=max(1,int(opts.get('page',1))); limit=min(250,max(1,int(opts.get('limit',24))))
        params={'p':page,'l':limit,'s':'random' if opts.get('random') else opts.get('sort','fav')}
        for key,param in [('time','t'),('dimension','d'),('color','c')]:
            if opts.get(key) not in (None,''):params[param]=opts[key]
        if opts.get('strict'):params['strict']=''
        query='json&'+'&'.join(f'{k}={quote(str(v))}' for k,v in params.items())
        data=await self._get_json(f"{BASE_URL}/{'%2C'.join(quote(t,safe='') for t in tags)}?{query}")
        items=[x for x in (normalize_item(i) for i in (data.get('items') or [])) if x]
        return {'items':items,'page':page,'hasNext':len(items)>=limit or bool(data.get('hasNext'))}
    async def get_all_images(self,**opts):
        page=max(1,int(opts.get('page',1))); limit=min(250,max(1,int(opts.get('limit',24))))
        params={'p':page,'l':limit,'json':''}
        if opts.get('random'):params['s']='random'
        elif opts.get('sort') and opts['sort']!='fav':params['s']=opts['sort']
        for key,param in [('time','t'),('dimension','d'),('color','c')]:
            if opts.get(key) not in (None,''):params[param]=opts[key]
        query='&'.join(f'{k}={quote(str(v))}' for k,v in params.items())
        data=await self._get_json(f'{BASE_URL}/?{query}')
        items=[x for x in (normalize_item(i) for i in (data.get('items') or [])) if x]
        return {'items':items,'page':page,'hasNext':len(items)>=limit}
    async def search(self,query,**opts):
        q=str(query or '').strip()
        if not q:return await self.get_all_images(**opts)
        page=max(1,int(opts.get('page',1))); data=parse_html_list((await self._request(f'{BASE_URL}/search?q={quote(q)}&p={page}',accept='text/html,*/*'))['text'],page)
        limit=max(0,int(opts.get('limit',0)))
        if limit and len(data['items'])>limit:data['items']=data['items'][:limit];data['hasNext']=True
        if opts.get('enrich'):await self._enrich_items(data['items'])
        return data
    async def _enrich_items(self,items):
        for item in items:
            try:
                detail=await self.get_image(item['id']); thumb=item.get('thumbnail') or detail['medium']; tag=item.get('tag') or detail['primary']; item.update(detail);item.update({'thumbnail':thumb,'tag':tag})
            except Exception:pass
        return items
    async def search_full(self,**opts):
        enrich=opts.pop('enrich',True)
        if opts.get('tags'):result=await self.get_tag_images(opts.pop('tags'),**opts)
        elif opts.get('query'):
            query=opts.pop('query');result=await self.search(query,enrich=False,**opts)
            if not result['items']:
                suggestions=await self.suggest_tags(query)
                best=next((s for s in suggestions if s['type']!='Meta'),None)
                if best:result=await self.get_tag_images(best['name'],**opts)
        else:result=await self.get_all_images(**opts)
        if enrich:await self._enrich_items(result['items'])
        return result
    async def download_image(self,target,quality='full',referer=None,timeout_ms=40000):
        ident=''; url=''
        if isinstance(target,str) and target.startswith(('http://','https://')):
            url=target;m=re.search(r'\.(\d+)\.(?:png|jpe?g|webp|avif|gif)',target,re.I);ident=m.group(1) if m else ''
        elif isinstance(target,dict):
            ident=str(target.get('id') or '');url=target.get(quality) or target.get('full') or target.get('large') or target.get('medium') or target.get('small') or ''
        else:
            ident=re.sub(r'\D','',str(target or ''));detail=await self.get_image(ident);url=detail.get(quality) or detail.get('full') or detail.get('large') or detail.get('medium') or detail.get('small')
        if not url:raise ZerochanError('URL gambar tidak ditemukan',404)
        result=await self._request(url,accept='image/avif,image/webp,image/apng,image/*,*/*;q=0.8',headers={'Referer':referer or (f'{BASE_URL}/{ident}' if ident else BASE_URL+'/')},as_buffer=True,timeout_ms=timeout_ms,max_retries=1)
        buf=result['buffer'];mime=(result['contentType'] or '').split(';')[0].lower();ext=urlparse(url).path.rsplit('.',1)[-1].lower() if '.' in urlparse(url).path else ''
        ext=ext or {'image/png':'png','image/jpeg':'jpg','image/webp':'webp','image/avif':'avif','image/gif':'gif'}.get(mime,'jpg')
        name=unquote(urlparse(url).path.rsplit('/',1)[-1]) or f'zerochan-{ident}.{ext}'
        return {'buffer':buf,'mimetype':mime or ('image/jpeg' if ext=='jpg' else f'image/{ext}'),'fileName':name,'size':len(buf),'url':url,'id':ident}
    async def get_full_image(self,ident,**opts):
        detail=await self.get_image(ident);img=await self.download_image(detail.get('full') or detail.get('large'),referer=detail['pageUrl'],**opts)
        return {**detail,**img,'detail':detail}

_default=None
def get_default_zerochan_client():
    global _default
    if _default is None:_default=ZerochanClient()
    return _default

async def suggest_tags(*a,**kw):return await get_default_zerochan_client().suggest_tags(*a,**kw)
async def get_image(*a,**kw):return await get_default_zerochan_client().get_image(*a,**kw)
async def get_images(*a,**kw):return await get_default_zerochan_client().get_images(*a,**kw)
async def get_tag_images(*a,**kw):return await get_default_zerochan_client().get_tag_images(*a,**kw)
async def get_all_images(*a,**kw):return await get_default_zerochan_client().get_all_images(*a,**kw)
async def search_full(*a,**kw):return await get_default_zerochan_client().search_full(*a,**kw)
async def download_image(*a,**kw):return await get_default_zerochan_client().download_image(*a,**kw)
async def get_full_image(*a,**kw):return await get_default_zerochan_client().get_full_image(*a,**kw)

# Compatibility with the earlier compact Python plugin.
async def random_images(query: str, count: int = 3) -> list[str]:
    result=await get_default_zerochan_client().search_full(query=query,limit=max(1,min(5,int(count or 3))),enrich=True)
    pool=result.get('items') or [];random.shuffle(pool)
    return [x.get('large') or x.get('full') or x.get('medium') for x in pool if x.get('large') or x.get('full') or x.get('medium')][:count]
