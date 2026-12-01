# -*- coding: utf-8 -*-
# 51黑料网 v2 — 封面走本机解密中转
# TG交流群 https://t.me/hshsjk9

import sys, re, json, html as H, http.client, ssl, threading
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote, urljoin
sys.path.append('..')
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

CATS = [
    ['jinriheiliao', '今日黑料'], ['bichiregua', '必吃热瓜'], ['shenghuoheiliao', '生活黑料'],
    ['zhutidasai', '主题大赛'], ['wanghongheiliao', '网红黑料'], ['bilujingping', '必撸精品'],
    ['jingxuanheji', '精选合集'], ['xiaoyuanyinluan', '校园淫乱'], ['AIfuli', '51动漫'],
    ['luanlunshequ', '乱伦社区'], ['mingxingheiliao', '明星黑料'], ['gouxueduanju', '狗血短剧'],
    ['lieqizhongkou', '猎奇重口'],
]

HOSTS = [
    'https://jgecz1.laskxwwk.cc',
    'https://jgecz2.laskxwwk.cc',
    'https://jgecz3.laskxwwk.cc',
    'https://d1csx7olm8mwg9.cloudfront.net',
    'https://51hlws.com',
]

def _mirror(pic):
    if not pic:
        return ''
    return re.sub(r'^https?://pic\.[^/]+', 'https://imgpublic.ycomesc.live', pic)


# ---------------------------------------------------------------- 封面解密 + 本机中转
# 站方图片是整图 AES-128-CBC + PKCS7 加密（前端 image.0821.js 的 decryptjs：
# 取图→base64→AES 解密→base64→真图）。密钥/IV 来自站方前端 JS 本身。
# v2：封面不再只走第三方镜像（imgpublic.ycomesc.live 在部分网络打不开），
# 改走本机中转解密；中转起不来或解密失败时才回退到镜像。端口 10100-10120，
# 与 51cg（10070-10090）、含羞草（10040-10060）错开。
_IMG_KEY = b"f5d965df75336270"
_IMG_IV = b"97b60394abc2fbe1"
_RELAY_UA = ('Mozilla/5.0 (Linux; Android 14; Redmi K70) AppleWebKit/537.36 '
             '(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36')
_RELAY_PORT_RANGE = (10100, 10120)
_RELAY_STATE = {"port": 0, "server": None}
_RELAY_LOCK = threading.Lock()
_COVER_CACHE = {}
_COVER_LOCK = threading.Lock()

_SBOX = [
    0x63, 0x7c, 0x77, 0x7b, 0xf2, 0x6b, 0x6f, 0xc5, 0x30, 0x01, 0x67, 0x2b, 0xfe, 0xd7, 0xab, 0x76,
    0xca, 0x82, 0xc9, 0x7d, 0xfa, 0x59, 0x47, 0xf0, 0xad, 0xd4, 0xa2, 0xaf, 0x9c, 0xa4, 0x72, 0xc0,
    0xb7, 0xfd, 0x93, 0x26, 0x36, 0x3f, 0xf7, 0xcc, 0x34, 0xa5, 0xe5, 0xf1, 0x71, 0xd8, 0x31, 0x15,
    0x04, 0xc7, 0x23, 0xc3, 0x18, 0x96, 0x05, 0x9a, 0x07, 0x12, 0x80, 0xe2, 0xeb, 0x27, 0xb2, 0x75,
    0x09, 0x83, 0x2c, 0x1a, 0x1b, 0x6e, 0x5a, 0xa0, 0x52, 0x3b, 0xd6, 0xb3, 0x29, 0xe3, 0x2f, 0x84,
    0x53, 0xd1, 0x00, 0xed, 0x20, 0xfc, 0xb1, 0x5b, 0x6a, 0xcb, 0xbe, 0x39, 0x4a, 0x4c, 0x58, 0xcf,
    0xd0, 0xef, 0xaa, 0xfb, 0x43, 0x4d, 0x33, 0x85, 0x45, 0xf9, 0x02, 0x7f, 0x50, 0x3c, 0x9f, 0xa8,
    0x51, 0xa3, 0x40, 0x8f, 0x92, 0x9d, 0x38, 0xf5, 0xbc, 0xb6, 0xda, 0x21, 0x10, 0xff, 0xf3, 0xd2,
    0xcd, 0x0c, 0x13, 0xec, 0x5f, 0x97, 0x44, 0x17, 0xc4, 0xa7, 0x7e, 0x3d, 0x64, 0x5d, 0x19, 0x73,
    0x60, 0x81, 0x4f, 0xdc, 0x22, 0x2a, 0x90, 0x88, 0x46, 0xee, 0xb8, 0x14, 0xde, 0x5e, 0x0b, 0xdb,
    0xe0, 0x32, 0x3a, 0x0a, 0x49, 0x06, 0x24, 0x5c, 0xc2, 0xd3, 0xac, 0x62, 0x91, 0x95, 0xe4, 0x79,
    0xe7, 0xc8, 0x37, 0x6d, 0x8d, 0xd5, 0x4e, 0xa9, 0x6c, 0x56, 0xf4, 0xea, 0x65, 0x7a, 0xae, 0x08,
    0xba, 0x78, 0x25, 0x2e, 0x1c, 0xa6, 0xb4, 0xc6, 0xe8, 0xdd, 0x74, 0x1f, 0x4b, 0xbd, 0x8b, 0x8a,
    0x70, 0x3e, 0xb5, 0x66, 0x48, 0x03, 0xf6, 0x0e, 0x61, 0x35, 0x57, 0xb9, 0x86, 0xc1, 0x1d, 0x9e,
    0xe1, 0xf8, 0x98, 0x11, 0x69, 0xd9, 0x8e, 0x94, 0x9b, 0x1e, 0x87, 0xe9, 0xce, 0x55, 0x28, 0xdf,
    0x8c, 0xa1, 0x89, 0x0d, 0xbf, 0xe6, 0x42, 0x68, 0x41, 0x99, 0x2d, 0x0f, 0xb0, 0x54, 0xbb, 0x16,
]
_INV_SBOX = [0] * 256
for _i, _v in enumerate(_SBOX):
    _INV_SBOX[_v] = _i
_RCON = [0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1b, 0x36, 0x6c, 0xd8, 0xab, 0x4d]


def _xtime(a):
    return ((a << 1) ^ 0x1b) & 0xff if a & 0x80 else (a << 1) & 0xff


def _mul_slow(a, b):
    r = 0
    while b:
        if b & 1:
            r ^= a
        a = _xtime(a)
        b >>= 1
    return r


# 乘法表：纯 Python AES 的热点是 GF 乘法，查表比循环快约 4 倍
_MUL = {}
for _b in (2, 3, 9, 11, 13, 14):
    _MUL[_b] = [_mul_slow(a, _b) for a in range(256)]


def _mul(a, b):
    return _MUL[b][a]


class _PureAES(object):
    """最小纯 Python AES，支持 128/192/256 位密钥的单块加解密。"""

    def __init__(self, key):
        self.nk = len(key) // 4
        self.nr = self.nk + 6
        w = [list(key[i * 4:(i + 1) * 4]) for i in range(self.nk)]
        for i in range(self.nk, 4 * (self.nr + 1)):
            t = list(w[i - 1])
            if i % self.nk == 0:
                t = t[1:] + t[:1]
                t = [_SBOX[x] for x in t]
                t[0] ^= _RCON[i // self.nk - 1]
            elif self.nk > 6 and i % self.nk == 4:
                t = [_SBOX[x] for x in t]
            w.append([w[i - self.nk][j] ^ t[j] for j in range(4)])
        self.w = w

    def _add_rk(self, s, rnd):
        for c in range(4):
            for r in range(4):
                s[r][c] ^= self.w[rnd * 4 + c][r]

    def _sub(self, s):
        for r in range(4):
            for c in range(4):
                s[r][c] = _SBOX[s[r][c]]

    def _inv_sub(self, s):
        for r in range(4):
            for c in range(4):
                s[r][c] = _INV_SBOX[s[r][c]]

    def _shift(self, s):
        for r in range(1, 4):
            s[r] = s[r][r:] + s[r][:r]

    def _inv_shift(self, s):
        for r in range(1, 4):
            s[r] = s[r][-r:] + s[r][:-r]

    def _mix(self, s):
        for c in range(4):
            a = [s[r][c] for r in range(4)]
            s[0][c] = _mul(a[0], 2) ^ _mul(a[1], 3) ^ a[2] ^ a[3]
            s[1][c] = a[0] ^ _mul(a[1], 2) ^ _mul(a[2], 3) ^ a[3]
            s[2][c] = a[0] ^ a[1] ^ _mul(a[2], 2) ^ _mul(a[3], 3)
            s[3][c] = _mul(a[0], 3) ^ a[1] ^ a[2] ^ _mul(a[3], 2)

    def _inv_mix(self, s):
        for c in range(4):
            a = [s[r][c] for r in range(4)]
            s[0][c] = _mul(a[0], 14) ^ _mul(a[1], 11) ^ _mul(a[2], 13) ^ _mul(a[3], 9)
            s[1][c] = _mul(a[0], 9) ^ _mul(a[1], 14) ^ _mul(a[2], 11) ^ _mul(a[3], 13)
            s[2][c] = _mul(a[0], 13) ^ _mul(a[1], 9) ^ _mul(a[2], 14) ^ _mul(a[3], 11)
            s[3][c] = _mul(a[0], 11) ^ _mul(a[1], 13) ^ _mul(a[2], 9) ^ _mul(a[3], 14)

    def encrypt_block(self, blk):
        s = [[blk[4 * c + r] for c in range(4)] for r in range(4)]
        self._add_rk(s, 0)
        for rnd in range(1, self.nr):
            self._sub(s)
            self._shift(s)
            self._mix(s)
            self._add_rk(s, rnd)
        self._sub(s)
        self._shift(s)
        self._add_rk(s, self.nr)
        return bytes(s[r][c] for c in range(4) for r in range(4))

    def decrypt_block(self, blk):
        s = [[blk[4 * c + r] for c in range(4)] for r in range(4)]
        self._add_rk(s, self.nr)
        for rnd in range(self.nr - 1, 0, -1):
            self._inv_shift(s)
            self._inv_sub(s)
            self._add_rk(s, rnd)
            self._inv_mix(s)
        self._inv_shift(s)
        self._inv_sub(s)
        self._add_rk(s, 0)
        return bytes(s[r][c] for c in range(4) for r in range(4))


def _strip_pad(data):
    if not data:
        return data
    n = data[-1]
    if 1 <= n <= 16 and data[-n:] == bytes([n]) * n:
        return data[:-n]
    return data.rstrip(b"\x00")


try:
    from Crypto.Cipher import AES as _CryptoAES
    from Crypto.Util.Padding import unpad as _crypto_unpad

    def _aes_cbc_decrypt(key, iv, data):
        return _crypto_unpad(_CryptoAES.new(key, _CryptoAES.MODE_CBC, iv).decrypt(data), 16)

    _USE_CRYPTO = True
except Exception:  # pragma: no cover
    def _aes_cbc_decrypt(key, iv, data):
        a = _PureAES(key)
        out = b""
        prev = iv
        for i in range(0, len(data), 16):
            blk = a.decrypt_block(data[i:i + 16])
            out += bytes(x ^ y for x, y in zip(blk, prev))
            prev = data[i:i + 16]
        return _strip_pad(out)

    _USE_CRYPTO = False


def _img_ctype(data):
    if data[:2] == b"\xff\xd8":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def _decrypt_cover_bytes(raw):
    if not raw or len(raw) % 16:
        return None
    try:
        out = _aes_cbc_decrypt(_IMG_KEY, _IMG_IV, raw)
    except Exception:
        return None
    if not out or not _img_ctype(out):
        return None
    return out


def _http_get_bytes(url, timeout=12):
    try:
        import requests
        r = requests.get(url, headers={"User-Agent": _RELAY_UA}, timeout=timeout, verify=False)
        if r.status_code == 200 and r.content:
            return r.content
    except Exception:
        pass
    try:
        req = urllib.request.Request(url, headers={"User-Agent": _RELAY_UA})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()
    except Exception:
        return None


def _fetch_cover(url):
    raw = _http_get_bytes(url, timeout=12)
    if raw is None:
        return None
    dec = _decrypt_cover_bytes(raw)
    if dec:
        return dec
    if _img_ctype(raw):  # 本来就没加密的图，原样返回
        return raw
    return None


class _RelayHandler(BaseHTTPRequestHandler):
    """本机服务：/cover 取加密图→解密→返回真图。"""

    def log_message(self, *args):  # 静默
        pass

    def _fail(self, code, body=b""):
        try:
            self.send_response(code)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if body:
                self.wfile.write(body)
        except Exception:
            pass

    def _send_bytes(self, body, ctype):
        try:
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except Exception:
            pass

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path != "/cover":
            self._fail(404, b"not found")
            return
        qs = urllib.parse.parse_qs(parsed.query)
        url = (qs.get("u") or [""])[0]
        if not url or not url.startswith("http"):
            self._fail(400, b"bad u")
            return
        img = _COVER_CACHE.get(url)
        if img is None:
            try:
                img = _fetch_cover(url)
            except Exception:
                img = None
            if img:
                with _COVER_LOCK:
                    if len(_COVER_CACHE) > 200:
                        _COVER_CACHE.clear()
                    _COVER_CACHE[url] = img
        if not img:
            mir = _mirror(url)
            if mir and mir != url:
                try:
                    self.send_response(302)
                    self.send_header("Location", mir)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                except Exception:
                    pass
            else:
                self._fail(502, b"cover failed")
            return
        self._send_bytes(img, _img_ctype(img))


def _start_relay():
    with _RELAY_LOCK:
        if _RELAY_STATE["port"]:
            return int(_RELAY_STATE["port"])
        for port in range(_RELAY_PORT_RANGE[0], _RELAY_PORT_RANGE[1]):
            try:
                server = ThreadingHTTPServer(("127.0.0.1", port), _RelayHandler)
            except OSError:
                continue
            server.daemon_threads = True
            threading.Thread(target=server.serve_forever, daemon=True).start()
            _RELAY_STATE["port"] = port
            _RELAY_STATE["server"] = server
            return port
    return 0


def _cover_url(url):
    """封面地址改写成本机中转地址；已是中转地址或中转起不来就回退到镜像。"""
    if not url or not url.startswith("http"):
        return url
    if url.startswith("http://127.0.0.1:"):
        return url
    port = _start_relay()
    if not port:
        return _mirror(url)
    return "http://127.0.0.1:%d/cover?u=%s" % (port, urllib.parse.quote(url, safe=""))


class Spider(BaseSpider):
    def init(self, extend=''):
        self.base = HOSTS[0]
        self.ua = 'Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36'
        self._conn = {}
        for host in HOSTS:
            h = self._get(host + '/')
            if h and '51黑料网' in h and 'post-card' in h and len(h) > 20000:
                self.base = host
                break
        return ''

    def _get(self, url, ref=None):
        for attempt in range(2):
            try:
                p = url.split('://', 1)[1]
                host, path = p.split('/', 1)
                path = '/' + path
                key = host
                if key not in self._conn:
                    self._conn[key] = http.client.HTTPSConnection(host, timeout=15, context=ssl.create_default_context())
                conn = self._conn[key]
                hd = {'User-Agent': self.ua, 'Accept-Language': 'zh-CN,zh;q=0.9', 'Connection': 'keep-alive', 'Accept-Encoding': 'identity'}
                if ref:
                    hd['Referer'] = ref
                conn.request('GET', path, headers=hd)
                r = conn.getresponse()
                b = r.read()
                return b.decode('utf-8', 'replace') if b else ''
            except Exception:
                try:
                    del self._conn[url.split('://', 1)[1].split('/', 1)[0]]
                except Exception:
                    pass
        return ''

    def _cards(self, html):
        out = []
        for m in re.finditer(r'<div class="post-card" id="post-card-(\d+)"', html):
            start = m.start()
            nxt = html.find('<div class="post-card" id="post-card-', start + 10)
            block = html[start:nxt if nxt > 0 else start + 3000]
            t = re.search(r'post-card-title[^>]*>\s*([^<]+)<', block)
            img = re.search(r'z-image-loader-url="([^"]+)"', block)
            if t:
                pic = _cover_url(img.group(1)) if img else ''
                out.append({'id': '/archives/%s/' % m.group(1), 'name': H.unescape(t.group(1)).strip(), 'pic': pic})
        return out

    def homeContent(self, filter=False):
        return {'class': [{'type_id': c[0], 'type_name': c[1]} for c in CATS], 'list': self.homeVideoContent()['list']}

    def homeVideoContent(self):
        h = self._get(self.base + '/')
        ls = []
        for it in self._cards(h)[:30]:
            ls.append({'vod_id': it['id'], 'vod_name': it['name'], 'vod_pic': it['pic'], 'vod_remarks': ''})
        return {'list': ls}

    def categoryContent(self, tid, pg, filter=False, extend=''):
        try:
            p = int(pg)
        except Exception:
            p = 1
        url = '%s/category/%s/' % (self.base, tid) if p <= 1 else '%s/category/%s/%d/' % (self.base, tid, p)
        h = self._get(url)
        ls = []
        for it in self._cards(h):
            ls.append({'vod_id': it['id'], 'vod_name': it['name'], 'vod_pic': it['pic'], 'vod_remarks': ''})
        return {'list': ls, 'page': p, 'pagecount': 30, 'total': 99999}

    def detailContent(self, ids, quick='1'):
        vid = ids[0] if isinstance(ids, (list, tuple)) and ids else ids
        self._last_vid = str(vid)
        url = urljoin(self.base, str(vid))
        h = self._get(url)
        if not h:
            return {'list': []}
        t = re.search(r'<h1[^>]*>([^<]+)</h1>', h)
        name = H.unescape(t.group(1)).strip() if t else vid
        m = re.search(r"data-config='(.*?)'", h, re.S)
        play = ''
        pic = ''
        if m:
            try:
                cfg = json.loads(H.unescape(m.group(1)))
                v = (cfg.get('video') or {})
                play = v.get('url') or ''
                pic = _cover_url(v.get('pic') or '')
            except Exception:
                pass
        if not pic:
            im = re.search(r'z-image-loader-url="([^"]+)"', h)
            pic = _cover_url(im.group(1)) if im else ''
        vod = {'vod_id': vid, 'vod_name': name, 'vod_pic': pic, 'vod_remarks': '51黑料'}
        if play:
            vod['vod_play_from'] = '正片'
            vod['vod_play_url'] = '正片$' + play
        else:
            vod['vod_play_from'] = ''
            vod['vod_play_url'] = ''
        return {'list': [vod]}

    def searchContent(self, key, quick=False, pg='1'):
        if not key:
            return {'list': []}
        h = self._get(self.base + '/search/' + quote(key) + '/')
        ls = []
        for it in self._cards(h)[:30]:
            ls.append({'vod_id': it['id'], 'vod_name': it['name'], 'vod_pic': it['pic'], 'vod_remarks': ''})
        return {'list': ls, 'page': 1}

    def playerContent(self, flag, id, vipFlags=None):
        u = id if id.startswith('http') else ''
        if not u:
            return {'parse': 0, 'url': '', 'msg': '无播放地址'}
        return {'parse': 0, 'url': u, 'header': {'User-Agent': self.ua, 'Referer': self.base + '/'}}


if __name__ == '__main__':
    # 自测：中转解密出真图 + 纯 Python AES 与 Crypto 库字节一致
    import urllib.request as _ur
    enc = 'https://pic.mmgbaa.cn/upload_01/xiao/20261120/2026112012253714854.jpeg'
    cu = _cover_url(enc)
    print('cover url:', cu)
    assert cu.startswith('http://127.0.0.1:101'), cu
    with _ur.urlopen(cu, timeout=30) as r:
        body = r.read()
        print('relay ->', r.status, r.headers.get('Content-Type'), len(body), 'bytes, magic', body[:4].hex())
    assert body[:2] == b'\xff\xd8', 'relay did not return a JPEG'
    raw = _http_get_bytes(enc, timeout=20)
    a = _aes_cbc_decrypt(_IMG_KEY, _IMG_IV, raw)
    globals()['_USE_CRYPTO'] = False
    def _pure(key, iv, data):
        p = _PureAES(key)
        out = b''
        prev = iv
        for i in range(0, len(data), 16):
            blk = p.decrypt_block(data[i:i + 16])
            out += bytes(x ^ y for x, y in zip(blk, prev))
            prev = data[i:i + 16]
        return _strip_pad(out)
    b = _pure(_IMG_KEY, _IMG_IV, raw)
    print('pure-AES == Crypto:', a == b, '| plain head:', a[:4].hex())
    assert a == b
    print('SELF-TEST OK')
