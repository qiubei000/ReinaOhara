#有料视频 FongMi 蜘蛛 v1.0.0（Kavi，2026-12-01）
import base64
import concurrent.futures
import hashlib
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
try:
    from base.spider import Spider as BaseSpider
except ImportError:
    try:
        from base.spider import BaseSpider
    except ImportError:
        try:
            from spider import Spider as BaseSpider
        except ImportError:
            try:
                from spider import BaseSpider
            except ImportError:

                class BaseSpider:
                    pass
_SBOX = [99, 124, 119, 123, 242, 107, 111, 197, 48, 1, 103, 43, 254, 215, 171, 118, 202, 130, 201, 125, 250, 89, 71, 240, 173, 212, 162, 175, 156, 164, 114, 192, 183, 253, 147, 38, 54, 63, 247, 204, 52, 165, 229, 241, 113, 216, 49, 21, 4, 199, 35, 195, 24, 150, 5, 154, 7, 18, 128, 226, 235, 39, 178, 117, 9, 131, 44, 26, 27, 110, 90, 160, 82, 59, 214, 179, 41, 227, 47, 132, 83, 209, 0, 237, 32, 252, 177, 91, 106, 203, 190, 57, 74, 76, 88, 207, 208, 239, 170, 251, 67, 77, 51, 133, 69, 249, 2, 127, 80, 60, 159, 168, 81, 163, 64, 143, 146, 157, 56, 245, 188, 182, 218, 33, 16, 255, 243, 210, 205, 12, 19, 236, 95, 151, 68, 23, 196, 167, 126, 61, 100, 93, 25, 115, 96, 129, 79, 220, 34, 42, 144, 136, 70, 238, 184, 20, 222, 94, 11, 219, 224, 50, 58, 10, 73, 6, 36, 92, 194, 211, 172, 98, 145, 149, 228, 121, 231, 200, 55, 109, 141, 213, 78, 169, 108, 86, 244, 234, 101, 122, 174, 8, 186, 120, 37, 46, 28, 166, 180, 198, 232, 221, 116, 31, 75, 189, 139, 138, 112, 62, 181, 102, 72, 3, 246, 14, 97, 53, 87, 185, 134, 193, 29, 158, 225, 248, 152, 17, 105, 217, 142, 148, 155, 30, 135, 233, 206, 85, 40, 223, 140, 161, 137, 13, 191, 230, 66, 104, 65, 153, 45, 15, 176, 84, 187, 22]
_RCON = [1, 2, 4, 8, 16, 32, 64, 128, 27, 54, 108, 216, 171, 77]
_INV_SBOX = [0] * 256
for _i, _v in enumerate(_SBOX):
    _INV_SBOX[_v] = _i

def _xtime(a):
    return (a << 1 ^ 27) & 255 if a & 128 else a << 1 & 255

def _gmul(a, b):
    r = 0
    while b:
        if b & 1:
            r ^= a
        a = _xtime(a)
        b >>= 1
    return r
_MUL9 = [_gmul(i, 9) for i in range(256)]
_MUL11 = [_gmul(i, 11) for i in range(256)]
_MUL13 = [_gmul(i, 13) for i in range(256)]
_MUL14 = [_gmul(i, 14) for i in range(256)]

def _expand_key128(key):
    Nk, Nr = (4, 10)
    w = [list(key[4 * i:4 * i + 4]) for i in range(Nk)]
    for i in range(Nk, 4 * (Nr + 1)):
        t = list(w[i - 1])
        if i % Nk == 0:
            t = [_SBOX[t[1]] ^ _RCON[i // Nk - 1], _SBOX[t[2]], _SBOX[t[3]], _SBOX[t[0]]]
        w.append([w[i - Nk][j] ^ t[j] for j in range(4)])
    return [bytes(sum(w[4 * r:4 * r + 4], [])) for r in range(Nr + 1)]

def _inv_shift_rows(s):
    out = [0] * 16
    for r in range(4):
        for c in range(4):
            out[4 * c + r] = s[4 * ((c - r) % 4) + r]
    return out

def _inv_mix_columns(s):
    out = [0] * 16
    for c in range(4):
        a0, a1, a2, a3 = s[4 * c:4 * c + 4]
        out[4 * c + 0] = _MUL14[a0] ^ _MUL11[a1] ^ _MUL13[a2] ^ _MUL9[a3]
        out[4 * c + 1] = _MUL9[a0] ^ _MUL14[a1] ^ _MUL11[a2] ^ _MUL13[a3]
        out[4 * c + 2] = _MUL13[a0] ^ _MUL9[a1] ^ _MUL14[a2] ^ _MUL11[a3]
        out[4 * c + 3] = _MUL11[a0] ^ _MUL13[a1] ^ _MUL9[a2] ^ _MUL14[a3]
    return out

def _aes128_decrypt_block(block, rkeys):
    s = [b ^ k for b, k in zip(block, rkeys[10])]
    for rnd in range(9, 0, -1):
        s = [_INV_SBOX[b] for b in s]
        s = _inv_shift_rows(s)
        s = [b ^ k for b, k in zip(s, rkeys[rnd])]
        s = _inv_mix_columns(s)
    s = [_INV_SBOX[b] for b in s]
    s = _inv_shift_rows(s)
    s = [b ^ k for b, k in zip(s, rkeys[0])]
    return bytes(s)
_AES_KEY = b'ec5279154d05ac2c'
_AES_IV = b'515cd1587d7cfbdd'
_AES_RKEYS = None

def _aes_cbc_decrypt(b64text):
    global _AES_RKEYS
    if _AES_RKEYS is None:
        _AES_RKEYS = _expand_key128(_AES_KEY)
    if isinstance(b64text, bytes):
        b64text = b64text.decode('ascii', 'ignore')
    b64text = ''.join(b64text.split())
    try:
        raw = base64.b64decode(b64text)
    except Exception:
        return b''
    if not raw or len(raw) % 16:
        return b''
    out = bytearray()
    prev = _AES_IV
    for i in range(0, len(raw), 16):
        blk = raw[i:i + 16]
        dec = _aes128_decrypt_block(blk, _AES_RKEYS)
        out.extend(bytes((a ^ b for a, b in zip(dec, prev))))
        prev = blk
    if out:
        pad = out[-1]
        if 1 <= pad <= 16 and len(out) >= pad:
            out = out[:-pad]
    return bytes(out)
_COVER_KEY = hashlib.sha256(b'sdkvgl2hj92h23h923h').digest()
_COVER_MAX_BYTES = 6000000

def _cover_sniff(data):
    if len(data) >= 2 and data[0] == 255 and (data[1] == 216):
        return 'image/jpeg'
    if len(data) >= 4 and data[:4] == b'\x89PNG':
        return 'image/png'
    if len(data) >= 3 and data[:3] == b'GIF':
        return 'image/gif'
    if len(data) >= 12 and data[8:12] == b'WEBP':
        return 'image/webp'
    if len(data) >= 2 and data[:2] == b'BM':
        return 'image/bmp'
    return 'image/jpeg'

def _cover_decrypt(text):
    if isinstance(text, bytes):
        try:
            text = text.decode('utf-8')
        except Exception:
            return b''
    b64 = ''.join(text.split())
    try:
        raw = base64.b64decode(b64)
    except Exception:
        return b''
    if len(raw) < 2:
        return b''
    n = raw[0]
    body = raw[1:]
    return bytes(((b - n ^ _COVER_KEY[i % 32]) & 255 for i, b in enumerate(body)))

class Spider(BaseSpider):
    SITE_NAME = '有料视频'
    HOST = 'https://ayfmjv.mbqehdy.cn'
    REFERER = 'https://ayfmjv.mbqehdy.cn/'
    UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36'
    TIMEOUT = 15
    PER_PAGE = 20
    SALT = 'a2ef62227536ab01'
    INIT_HOSTS = ['https://wyinit.al.ndsgnw.com/api', 'https://init.ylapi2028.com/api', 'https://wyinit.al.akqgmf.com/api', 'https://wyinit.ylapi9527.com/api']
    FALLBACK_CATS = [('348', '17岁'), ('44', '乱伦禁忌'), ('320', '热点爆料'), ('359', 'SM调教'), ('38', '国产精选'), ('48', '极致稀缺'), ('41', '福利博主'), ('37', '成人厂牌'), ('39', '日韩AV'), ('40', '欧美性爱'), ('262', '性爱课堂'), ('43', '二次元'), ('42', '三级片')]

    def getName(self):
        return self.SITE_NAME

    def init(self, extend=''):
        self.extend = extend or ''
        self._api_base = ''
        self._token = ''
        self._uid = ''
        self._index_cache = None
        self._inited = False
        self._cover_cache = {}

    def __init__(self):
        self.extend = ''
        self._api_base = ''
        self._token = ''
        self._uid = ''
        self._index_cache = None
        self._inited = False
        self._cover_cache = {}

    def _http_post(self, url, data, headers):
        last = b''
        for _ in range(2):
            try:
                req = urllib.request.Request(url, data=data, headers=headers, method='POST')
                with urllib.request.urlopen(req, timeout=self.TIMEOUT) as resp:
                    return resp.read()
            except urllib.error.HTTPError:
                return b''
            except Exception:
                time.sleep(0.5)
        return last

    def _http_get(self, url):
        h = {'User-Agent': self.UA, 'Referer': self.REFERER}
        for _ in range(2):
            try:
                req = urllib.request.Request(url, headers=h, method='GET')
                with urllib.request.urlopen(req, timeout=self.TIMEOUT) as resp:
                    return resp.read()
            except Exception:
                time.sleep(0.3)
        return b''

    def _decode_cover(self, url):
        if not url or not url.startswith('http'):
            return url or ''
        cached = self._cover_cache.get(url)
        if cached is not None:
            return cached
        result = url
        try:
            raw = self._http_get(url)
            if raw and len(raw) <= _COVER_MAX_BYTES:
                is_image = len(raw) >= 2 and raw[:2] == b'\xff\xd8' or (len(raw) >= 4 and raw[:4] == b'\x89PNG') or (len(raw) >= 3 and raw[:3] == b'GIF') or (len(raw) >= 2 and raw[:2] == b'BM') or (len(raw) >= 12 and raw[:4] == b'RIFF' and (raw[8:12] == b'WEBP'))
                if not is_image:
                    dec = _cover_decrypt(raw)
                    if dec and len(dec) >= 12:
                        mime = _cover_sniff(dec)
                        result = 'data:%s;base64,%s' % (mime, base64.b64encode(dec).decode('ascii'))
        except Exception:
            result = url
        self._cover_cache[url] = result
        return result

    def _fill_covers(self, items):
        todo = [it for it in items if it.get('vod_pic', '').startswith('http')]
        if not todo:
            return items
        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
            results = list(ex.map(self._decode_cover, [it['vod_pic'] for it in todo]))
        for it, uri in zip(todo, results):
            it['vod_pic'] = uri
        return items

    def _post(self, url, body, token=None, uid=None):
        t = int(time.time())
        pathname = urllib.parse.urlparse(url).path
        sign = hashlib.md5(('%s?time=%d&%s' % (pathname, t, self.SALT)).encode('utf-8')).hexdigest()
        data = urllib.parse.urlencode(body or {}).encode('utf-8')
        h = {'User-Agent': self.UA, 'Referer': self.REFERER, 'Content-Type': 'application/x-www-form-urlencoded', 'X-App-Version': '12', 'time': str(t), 'sign': sign}
        if token:
            h['Access-Token'] = token
        if uid:
            h['uid'] = str(uid)
        return self._http_post(url, data, h)

    @staticmethod
    def _parse_resp(raw):
        if not raw:
            return None
        try:
            return json.loads(raw.decode('utf-8', 'ignore'))
        except Exception:
            pass
        dec = _aes_cbc_decrypt(raw)
        if not dec:
            return None
        try:
            return json.loads(dec.decode('utf-8', 'ignore'))
        except Exception:
            return None

    def _do_init(self):
        body = {'system': '3', 'mobile_model': 'unknown', 'system_version': 'unknown', 'new_live': '1'}
        for host in self.INIT_HOSTS:
            url = host.rstrip('/') + '/player/do_init_h5'
            env = self._parse_resp(self._post(url, body))
            if env and env.get('code') == 1 and isinstance(env.get('data'), dict):
                d = env['data']
                api = (d.get('api_url') or '').rstrip('/')
                if not api:
                    continue
                if urllib.parse.urlparse(api).path in ('', '/'):
                    api = api + '/api'
                self._api_base = api
                pi = d.get('player_info') or {}
                self._token = str(pi.get('token') or '')
                self._uid = str(pi.get('uid') or '')
                self._inited = True
                return True
        return False

    def _ensure_init(self):
        if self._inited and self._api_base:
            return True
        return self._do_init()

    def _call(self, path, body=None, retry_auth=True):
        if not self._ensure_init():
            return None
        url = self._api_base.rstrip('/') + '/' + path.lstrip('/')
        env = self._parse_resp(self._post(url, body or {}, self._token, self._uid))
        if env and env.get('code') == 3 and retry_auth:
            self._inited = False
            self._api_base = ''
            self._token = ''
            self._uid = ''
            if self._ensure_init():
                url = self._api_base.rstrip('/') + '/' + path.lstrip('/')
                env = self._parse_resp(self._post(url, body or {}, self._token, self._uid))
        if env and env.get('code') == 1:
            return env.get('data')
        return None

    def _index(self):
        if self._index_cache is not None:
            return self._index_cache
        d = self._call('/video/index', {})
        if isinstance(d, dict):
            self._index_cache = d
            return d
        return {}

    def _cats(self):
        d = self._index()
        cats = []
        for c in d.get('cate_list') or []:
            cid = c.get('cate_id')
            name = (c.get('name') or '').strip()
            if cid is not None and name:
                cats.append((str(cid), name))
        if not cats:
            cats = list(self.FALLBACK_CATS)
        return cats

    def homeContent(self, filter):
        cats = [('0', '最新更新')] + self._cats()
        return {'class': [{'type_id': i, 'type_name': n} for i, n in cats], 'filters': {}}

    def homeVideoContent(self):
        d = self._index()
        items = []
        for g in d.get('recommend_list') or []:
            items = g.get('list') or []
            if items:
                break
        if not items:
            items = d.get('day_recommend') or []
        items = [v for v in (self._vod(x) for x in items[:self.PER_PAGE]) if v]
        return {'list': self._fill_covers(items)}

    @staticmethod
    def _vod(x):
        if not isinstance(x, dict):
            return None
        vid = x.get('video_id') or x.get('id')
        if vid is None:
            return None
        title = (x.get('title') or '').strip()
        if not title:
            return None
        remarks = (x.get('video_time') or '').strip()
        if x.get('is_vip'):
            remarks = remarks + ' · VIP' if remarks else 'VIP'
        try:
            coin = int(x.get('coin') or 0)
        except Exception:
            coin = 0
        if coin > 0:
            remarks = remarks + ' · 金币%d' % coin if remarks else '金币%d' % coin
        return {'vod_id': str(vid), 'vod_name': title, 'vod_pic': x.get('img') or '', 'vod_remarks': remarks, 'vod_actor': '', 'vod_content': ''}

    @staticmethod
    def _vod_cate(x, group_name):
        if not isinstance(x, dict):
            return None
        vid = x.get('video_id')
        if vid is None:
            return None
        title = (x.get('video_title') or '').strip()
        if not title:
            return None
        remarks = (x.get('video_time') or '').strip()
        if group_name:
            remarks = remarks + ' · ' + group_name if remarks else group_name
        if x.get('video_is_vip'):
            remarks = remarks + ' · VIP' if remarks else 'VIP'
        try:
            coin = int(x.get('coin') or 0)
        except Exception:
            coin = 0
        if coin > 0:
            remarks = remarks + ' · 金币%d' % coin if remarks else '金币%d' % coin
        return {'vod_id': str(vid), 'vod_name': title, 'vod_pic': x.get('video_img') or '', 'vod_remarks': remarks, 'vod_actor': '', 'vod_content': ''}

    def _cate_items(self, data):
        items = []
        if not isinstance(data, dict):
            return items
        for g in data.get('list') or []:
            if not isinstance(g, dict):
                continue
            gname = (g.get('cate2_name') or '').strip()
            for x in g.get('list') or []:
                v = self._vod_cate(x, gname)
                if v:
                    items.append(v)
        return items

    @staticmethod
    def _page(data):
        if isinstance(data, dict):
            items = data.get('list') or []
        elif isinstance(data, list):
            items = data
        else:
            items = []
        return items

    def _page_items(self, data):
        return [v for v in (self._vod(x) for x in self._page(data)) if v]

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg) if str(pg).isdigit() else 1
        tid = str(tid or '0')
        if tid == '0':
            data = self._call('/video/new_update_list', {'page': pg})
            items = self._fill_covers(self._page_items(data))
        else:
            try:
                cid = int(tid)
            except Exception:
                cid = tid
            data = self._call('/video/cate_list', {'cate_id': cid, 'page': pg})
            items = self._fill_covers(self._cate_items(data))
        pagecount = pg if len(items) < self.PER_PAGE else pg + 1
        return {'page': pg, 'pagecount': pagecount, 'limit': self.PER_PAGE, 'total': 0, 'list': items}

    def searchContent(self, key, quick, pg='1'):
        pg = int(pg) if str(pg).isdigit() else 1
        data = self._call('/video/search_list', {'keyword': key or '', 'page': pg})
        items = self._fill_covers(self._page_items(data))
        pagecount = pg if len(items) < self.PER_PAGE else pg + 1
        return {'page': pg, 'pagecount': pagecount, 'limit': self.PER_PAGE, 'total': 0, 'list': items}

    def _video_info(self, vid):
        d = self._call('/video/video_info', {'video_id': vid, 'is_h5': 1, 'system': 3})
        if isinstance(d, dict):
            return d.get('video_info') or {}
        return {}

    def _episodes(self, vid):
        d = self._call('/video/episode_list', {'video_id': vid})
        items = []
        if isinstance(d, dict):
            items = d.get('list') or d.get('episodes') or []
        elif isinstance(d, list):
            items = d
        eps = []
        for i, it in enumerate(items):
            if not isinstance(it, dict):
                continue
            url = it.get('url') or ''
            name = it.get('title') or it.get('name') or '第%d集' % (i + 1)
            if url:
                eps.append('%s$playurl@@%s' % (name, urllib.parse.quote(url, safe='')))
            else:
                eps.append('%s$playep@@%s@@%d' % (name, vid, i + 1))
        return eps

    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            raw = str(ids[0]) if ids else ''
        else:
            raw = str(ids or '').split(',')[0].strip()
        vid = raw.split('@@')[0].strip()
        if not vid:
            return {'list': []}
        vi = self._video_info(vid)
        if not vi:
            return {'list': []}
        title = (vi.get('title') or '').strip() or vid
        pic = vi.get('img') or ''
        remarks = (vi.get('video_time') or '').strip()
        if vi.get('is_vip'):
            remarks = remarks + ' · VIP' if remarks else 'VIP'
        try:
            coin = int(vi.get('coin') or 0)
        except Exception:
            coin = 0
        if coin > 0:
            remarks = remarks + ' · 金币%d' % coin if remarks else '金币%d' % coin
        try:
            ep_count = int(vi.get('episode_count') or 0)
        except Exception:
            ep_count = 0
        eps = self._episodes(vid) if ep_count > 0 else []
        if not eps:
            eps = ['第1集$play@@%s' % vid]
        content = (vi.get('tags') or '')[:300]
        item = {'vod_id': str(vid), 'vod_name': title, 'vod_pic': pic, 'vod_remarks': remarks, 'vod_actor': '', 'vod_content': content, 'vod_play_from': '有料视频', 'vod_play_url': '#'.join(eps)}
        return {'list': self._fill_covers([item])}

    @staticmethod
    def _full_url(url):
        if not url:
            return ''
        if 'index2.m3u8' in url:
            return url.replace('index2.m3u8', 'index.m3u8')
        if 'index1.m3u8' in url:
            return url.replace('index1.m3u8', 'index.m3u8')
        return url

    def playerContent(self, flag, id, vipFlags):
        raw = str(id or '')
        url = ''
        m = re.match('play@@(\\d+)', raw)
        if m:
            vi = self._video_info(m.group(1))
            url = vi.get('url') or ''
        elif raw.startswith('playurl@@'):
            url = urllib.parse.unquote(raw[len('playurl@@'):])
        elif raw.startswith('playep@@'):
            parts = raw.split('@@')
            if len(parts) == 3:
                try:
                    n = int(parts[2])
                except Exception:
                    n = 1
                d = self._call('/video/episode_list', {'video_id': parts[1]})
                items = []
                if isinstance(d, dict):
                    items = d.get('list') or d.get('episodes') or []
                elif isinstance(d, list):
                    items = d
                if 1 <= n <= len(items) and isinstance(items[n - 1], dict):
                    url = items[n - 1].get('url') or ''
                if not url:
                    vi = self._video_info(parts[1])
                    url = vi.get('url') or ''
        full = self._full_url(url)
        if not full.startswith('http'):
            return {'parse': 0, 'url': ''}
        return {'parse': 0, 'url': full, 'header': {'User-Agent': self.UA, 'Referer': self.REFERER}}

    def localProxy(self, param):
        return [404, 'text/plain', b'']