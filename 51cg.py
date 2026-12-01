# -*- coding: utf-8 -*-
"""
51吃瓜 v8（基于 v7，多视频帖子全量选集）

每日大赛是大赛投稿帖，一个帖子里有 10 条参赛视频（每条各有 H265 版），
v7 只取了页面里第一个 video / video_h265，剩下 9 条播不到。v8 把
_video_urls 改成取全部（按顺序去重）：单视频帖子保持原样（在线播放 +
H265 两个选集）；多视频帖子在线播放给 视频1..视频N，另加 H265 线路
给 视频1..视频N；播放 id 带序号（play@@pid@@i、play@@pid@@i@@h265），
老 id（无序号）仍按第 1 条播。诊断卡带【v8】标记。
"""
import re
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from base.spider import Spider as BaseSpider

_VERSION = 'v8'
_DIAG = {'fetch': '', 'parse': ''}


# ---------------------------------------------------------------- 封面解密 + 本机中转
# 站方图片是整图 AES-128-CBC + PKCS7 加密（前端 JS 的 decryptjs 流程：
# 取图→base64→AES 解密→base64→真图）。密钥/IV 来自站方前端 JS 本身。
_IMG_KEY = b"f5d965df75336270"
_IMG_IV = b"97b60394abc2fbe1"
_RELAY_UA = ('Mozilla/5.0 (Linux; Android 14; Redmi K70) AppleWebKit/537.36 '
             '(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36')
_RELAY_PORT_RANGE = (10070, 10090)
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
    """封面地址改写成本机中转地址；已是中转地址或中转起不来就原样返回。"""
    if not url or not url.startswith("http"):
        return url
    if url.startswith("http://127.0.0.1:"):
        return url
    port = _start_relay()
    if not port:
        return url
    return "http://127.0.0.1:%d/cover?u=%s" % (port, urllib.parse.quote(url, safe=""))


class Spider(BaseSpider):
    HOSTS = ['https://51cg1.com', 'https://chigua.com', 'https://www.51cg61.cc', 'https://t0.51cg61.cc']
    UA = ('Mozilla/5.0 (Linux; Android 14; Redmi K70) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36')
    # 总时限：必须小于 FongMi 的 30 秒 VOD 调用超时，超时必返回诊断卡
    DEADLINE = 25
    ATTEMPT_TIMEOUT = 6

    CATS = [
        ('home', '首页推荐', '/'),
        ('mrds', '每日大赛', '/category/mrds/'),
        ('whhj', '网黄合集', '/category/whhj/'),
        ('mrdg', '吃瓜榜单', '/category/mrdg/'),
        ('qghj', '瓜友点播', '/category/qghj/'),
        ('rdsj', '热门大瓜', '/category/rdsj/'),
        ('bkdg', '必看大瓜', '/category/bkdg/'),
        ('ysyl', '成人视频', '/category/ysyl/'),
        ('lldd', '伦理道德', '/category/lldd/'),
        ('gcjq', '国产视频', '/category/gcjq/'),
        ('thjx', '探花精选', '/category/thjx/'),
        ('xsxy', '学生校园', '/category/xsxy/'),
        ('whhl', '网红黑料', '/category/whhl/'),
        ('snsn', '骚男骚女', '/category/snsn/'),
        ('whmx', '明星爆料', '/category/whmx/'),
        ('hwcg', '海外吃瓜', '/category/hwcg/'),
        ('rrcg', '人人吃瓜', '/category/rrcg/'),
        ('ldcg', '领导干部', '/category/ldcg/'),
        ('jpll', '软萌甜妹', '/category/jpll/'),
        ('sjb', '竞技吃瓜', '/category/sjb/'),
        ('qubk', '吃瓜看戏', '/category/qubk/'),
        ('dcbq', '擦边撩骚', '/category/dcbq/'),
        ('zzs', '性爱技巧', '/category/zzs/'),
        ('cgxw', '吃瓜新闻', '/category/cgxw/'),
        ('51djc', '51原创短剧', '/category/51djc/'),
        ('yczq', '原创博主', '/category/yczq/'),
    ]

    def getName(self):
        return '51吃瓜'

    def init(self, extend):
        pass

    # -- 传输层 --
    def _req(self, url, host_header=None, timeout=12):
        """requests 取一次；成功返回 (text, None)，失败返回 (None, 原因)。"""
        try:
            import requests
        except Exception as e:
            return None, 'no requests: %s' % e
        try:
            try:
                import urllib3
                urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
            except Exception:
                pass
            h = {'User-Agent': self.UA, 'Accept-Encoding': 'gzip'}
            if host_header:
                h['Host'] = host_header
            else:
                h['Referer'] = self.HOSTS[0] + '/'
            r = requests.get(url, headers=h, timeout=timeout, verify=False)
            if r.status_code == 200 and r.content:
                r.encoding = 'utf-8'
                return r.text, None
            return None, 'HTTP %s' % r.status_code
        except Exception as e:
            return None, '%s: %s' % (type(e).__name__, str(e)[:100])

    def _http(self, path, marker='<article'):
        """顺序 requests，一站一站试；返回 (html, host)，失败返回 ('', HOSTS[0])。

        探针同款：单次 requests.get，超时 6 秒；拿到带 marker 的正文就停。
        不用线程，不用 DoH，不用自建 opener。
        """
        if path.startswith('http'):
            urls = [path]
        else:
            urls = [h + path for h in self.HOSTS]
        notes = []
        start = time.monotonic()
        for url in urls:
            if time.monotonic() - start > self.DEADLINE:
                notes.append('总时限到，停')
                break
            body, err = self._req(url, timeout=self.ATTEMPT_TIMEOUT)
            if body and (marker is None or marker in body):
                notes.append('%s: OK %d bytes' % (url, len(body)))
                _DIAG['fetch'] = ' | '.join(notes)
                return body, self.HOSTS[0]
            notes.append('%s: %s' % (url, err or '空内容/无标记'))
        _DIAG['fetch'] = ' | '.join(notes)
        return '', self.HOSTS[0]

    def _diag_item(self, where):
        txt = '版本: %s\n位置: %s\n拉取: %s\n解析: %s' % (
            _VERSION, where, _DIAG.get('fetch', ''), _DIAG.get('parse', ''))
        _DIAG['text'] = txt
        short = _DIAG.get('fetch', '')[:60]
        return [{'vod_id': 'diag', 'vod_name': '【%s】诊断：列表为空（点开看原因）' % _VERSION,
                 'vod_pic': '', 'vod_remarks': short}]

    @staticmethod
    def _clean(s):
        if not s:
            return ''
        s = re.sub(r'<[^>]+>', ' ', s)
        s = (s.replace('&nbsp;', ' ').replace('&amp;', '&').replace('&#58;', ':')
             .replace('&quot;', '"').replace('&#39;', "'").replace('&lt;', '<')
             .replace('&gt;', '>'))
        return re.sub(r'\s+', ' ', s).strip()

    # -- 列表 --
    def _parse_list(self, html):
        items = []
        seen = set()
        if isinstance(html, bytes):
            html = html.decode('utf-8', 'ignore')
        if not isinstance(html, str):
            _DIAG['parse'] = '页面不是文本：%s' % type(html).__name__
            return items
        arts = re.findall(r'<article.*?</article>', html, re.S)
        for art in arts:
            m = re.search(r'href="/archives/(\d+)/"', art)
            if not m:
                continue
            pid = m.group(1)
            if pid in seen:
                continue
            seen.add(pid)
            t = re.search(r'<h2[^>]*class="post-card-title"[^>]*>(.*?)</h2>', art, re.S)
            title = self._clean(t.group(1)) if t else ''
            if not title:
                continue
            pic = ''
            # 封面在懒加载属性里：站方新版多用 z-bg-loader-url，少数帖子仍用
            # x-bg-loader-url；只认真图（pic.ksfwni.cn 的 http 地址），评论图标
            # 等主题图（Mirages/post-card-comment）一律不要，宁可空着也不给错图
            cands = re.findall(r'[xz]-bg-loader-url="([^"]+)"', art)
            cands += re.findall(r'<img[^>]*src="([^"]+)"', art)
            for c in cands:
                if c.startswith('http') and 'pic.ksfwni.cn' in c:
                    pic = c
                    break
            if not pic:
                for c in cands:
                    if c.startswith('http') and 'Mirages' not in c and 'post-card-comment' not in c:
                        pic = c
                        break
            pic = _cover_url(pic)  # 站方图是加密的，走本机中转解密
            meta = re.search(r'<span itemprop="datePublished"[^>]*>([^<]+)</span>', art)
            date = meta.group(1).strip() if meta else ''
            cats = re.findall(r'<span>([^<]{2,12})</span>', art)
            remarks = ' · '.join([x for x in [date, ' '.join(cats[:2])] if x])
            if 'post-card-info--hot' in art:
                remarks = ('热门 · ' + remarks) if remarks else '热门'
            items.append({
                'vod_id': 'post:' + pid,
                'vod_name': title,
                'vod_pic': pic,
                'vod_remarks': remarks,
            })
        _DIAG['parse'] = 'html %d bytes, article %d 个, 解析出 %d 条' % (
            len(html), len(arts), len(items))
        return items

    def homeContent(self, filter):
        return {'class': [{'type_id': t, 'type_name': n} for t, n, _ in self.CATS]}

    def homeVideoContent(self):
        try:
            html, _ = self._http('/')
            items = self._parse_list(html)
        except Exception as e:
            _DIAG['parse'] = 'homeVideoContent 异常：%s: %s' % (type(e).__name__, str(e)[:200])
            return {'list': self._diag_item('homeVideoContent /')}
        if not items:
            return {'list': self._diag_item('homeVideoContent /')}
        return {'list': items}

    def _list_path(self, tid, pg):
        pg = self._norm_pg(pg)
        for t, _, path in self.CATS:
            if t == tid:
                if pg <= 1:
                    return path
                if t == 'home':
                    return '/page/%d/' % pg
                return path.rstrip('/') + '/%d/' % pg
        return '/'

    @staticmethod
    def _norm_pg(pg):
        """FongMi 传来的 pg 可能是字符串，先转 int，转不了就当第 1 页。"""
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        return pg if pg >= 1 else 1

    def categoryContent(self, tid, pg, filter, extend):
        pg = self._norm_pg(pg)
        try:
            html, _ = self._http(self._list_path(tid, pg))
            items = self._parse_list(html)
        except Exception as e:
            _DIAG['parse'] = 'categoryContent 异常：%s: %s' % (type(e).__name__, str(e)[:200])
            return {'list': self._diag_item('categoryContent %s p%s' % (tid, pg)),
                    'page': pg, 'pagecount': 1, 'limit': 90, 'total': 1}
        if not items:
            return {'list': self._diag_item('categoryContent %s p%s' % (tid, pg)),
                    'page': pg, 'pagecount': 1, 'limit': 90, 'total': 1}
        return {'list': items, 'page': pg,
                'pagecount': 9999, 'limit': 90, 'total': 999999}

    def searchContent(self, key, quick, pg):
        pg = self._norm_pg(pg)
        try:
            q = urllib.parse.quote(key)
            path = '/search/%s/' % q if pg <= 1 else '/search/%s/%d/' % (q, pg)
            html, _ = self._http(path)
            items = self._parse_list(html)
        except Exception as e:
            _DIAG['parse'] = 'searchContent 异常：%s: %s' % (type(e).__name__, str(e)[:200])
            return {'list': self._diag_item('searchContent %s' % key), 'page': pg,
                    'pagecount': 1, 'limit': 90, 'total': 1}
        if not items:
            return {'list': self._diag_item('searchContent %s' % key), 'page': pg,
                    'pagecount': 1, 'limit': 90, 'total': 1}
        return {'list': items, 'page': pg,
                'pagecount': 9999, 'limit': 90, 'total': 999999}

    # -- 详情 --
    def _video_urls(self, html):
        """返回 (主 m3u8 列表, h265 m3u8 列表)，按页面顺序去重。

        大赛投稿帖一个帖子里有多个视频（每条各有 H265 版），只取第一条
        会丢掉其余投稿；单视频帖子列表长度为 1，行为与之前一致。
        """
        mains = []
        for u in re.findall(r'"video":\{"url":"([^"]+)"', html):
            u = u.replace('\\/', '/')
            if u not in mains:
                mains.append(u)
        h265s = []
        for u in re.findall(r'"video_h265":\{"url":"([^"]+)"', html):
            u = u.replace('\\/', '/')
            if u not in h265s:
                h265s.append(u)
        return mains, h265s

    def _post_body(self, html):
        """正文 div（平衡匹配），拿不到返回 ''"""
        m = re.search(r'<div[^>]*class="post-content[^"]*"[^>]*>', html)
        if not m:
            return ''
        return self._balanced_div(html, m.end())

    @staticmethod
    def _balanced_div(html, start):
        """从 start（某 div 的 > 之后）取到与之配对的 </div> 之前的内容"""
        depth = 1
        tag_re = re.compile(r'<(/?)div\b[^>]*>', re.I)
        for tm in tag_re.finditer(html, start):
            if tm.group(1) == '/':
                depth -= 1
                if depth == 0:
                    return html[start:tm.start()]
            else:
                depth += 1
        return html[start:]

    def _strip_ads(self, body):
        """去掉正文里的广告按钮区 txt-apps（平衡匹配，只删这一块）"""
        m = re.search(r'<div[^>]*class="txt-apps"[^>]*>', body)
        if not m:
            return body
        inner = self._balanced_div(body, m.end())
        return body[:m.start()] + body[m.end() + len(inner) + len('</div>'):]

    def _content_links(self, body, self_pid):
        """正文里的 /archives/ 链接（合集帖用），返回 [(id, 标题)]"""
        out = []
        seen = set()
        for u, t in re.findall(r'<a[^>]*href="/archives/(\d+)/"[^>]*>(.*?)</a>', body, re.S):
            if u in seen or u == self_pid:
                continue
            title = self._clean(t)
            title = title.replace('｜点击查看详情 →', '').replace('｜点击查看详情', '')
            title = title.replace('👉', '').replace('👈', '').replace(' 相关文章', '').strip()
            if len(title) < 10:
                continue
            if title.startswith(('上一篇', '下一篇')):
                continue
            seen.add(u)
            out.append((u, title))
        return out

    def _content_images(self, body):
        """正文图片（pic.ksfwni.cn），排除主题/插件图"""
        imgs = []
        seen = set()
        for src in re.findall(r'<img[^>]+src="(https://pic\.ksfwni\.cn[^"]+)"', body):
            if src in seen:
                continue
            seen.add(src)
            imgs.append(src)
        return imgs

    def detailContent(self, ids):
        if ids[0] == 'diag':
            return {'list': [{'vod_id': 'diag', 'vod_name': '诊断结果',
                              'vod_content': _DIAG.get('text', '无诊断信息'),
                              'vod_play_from': '诊断',
                              'vod_play_url': '说明$diagplay'}]}
        pid = ids[0].split(':', 1)[1] if ':' in ids[0] else ids[0]
        html, host = self._http('/archives/%s/' % pid, marker='post-content')
        if not html:
            return {'list': []}
        m = re.search(r'<title>(.*?)</title>', html, re.S)
        title = self._clean(m.group(1)).split(' | ')[0] if m else ''
        mains, h265s = self._video_urls(html)
        body = self._strip_ads(self._post_body(html))
        links = self._content_links(body, pid) if not mains else []
        imgs = self._content_images(body)
        imgs = [_cover_url(u) for u in imgs if u]  # 正文图同样加密，走中转
        content = self._clean(body)[:300]
        vod = {'vod_id': 'post:' + pid, 'vod_name': title, 'vod_content': content}
        pm = re.search(r'<meta itemprop="image" content="([^"]+)"', html)
        if pm:
            vod['vod_pic'] = pm.group(1)
        else:
            pm = re.search(r'[xz]-bg-loader-url="([^"]+)"', html)
            if pm:
                vod['vod_pic'] = pm.group(1)
            else:
                og = re.search(r'<meta property="og:image" content="([^"]+)"', html)
                if og and 'social-default' not in og.group(1):
                    vod['vod_pic'] = og.group(1)
                elif imgs:
                    vod['vod_pic'] = imgs[0]
        if vod.get('vod_pic'):
            vod['vod_pic'] = _cover_url(vod['vod_pic'])
        sources = []
        urls = []
        if mains:
            if len(mains) == 1:
                sources.append('在线播放')
                eps = ['在线播放$play@@' + pid]
                if h265s and h265s[0] != mains[0]:
                    eps.append('H265$play@@%s@@h265' % pid)
                urls.append('#'.join(eps))
            else:
                sources.append('在线播放')
                urls.append('#'.join('视频%d$play@@%s@@%d' % (i + 1, pid, i)
                                     for i in range(len(mains))))
                if h265s:
                    sources.append('H265')
                    urls.append('#'.join('视频%d$play@@%s@@%d@@h265' % (i + 1, pid, i)
                                         for i in range(len(mains))))
        if links:
            sources.append('合集选集')
            eps = ['%s$post:%s' % (t[:30], u) for u, t in links]
            urls.append('#'.join(eps))
        if imgs:
            sources.append('图片')
            chunks = [imgs[i:i + 20] for i in range(0, len(imgs), 20)]
            eps = ['图集%d$pics://%s' % (i + 1, '&&'.join(c)) for i, c in enumerate(chunks)]
            urls.append('#'.join(eps))
            sources.append('单张')
            urls.append('#'.join(['图%d$%s' % (i + 1, u) for i, u in enumerate(imgs)]))
        if not sources:
            sources.append('正文')
            urls.append('全文$play@@' + pid)
        vod['vod_play_from'] = '$$$'.join(sources)
        vod['vod_play_url'] = '$$$'.join(urls)
        return {'list': [vod]}

    # -- 播放 --
    def playerContent(self, flag, id, vipFlags):
        if id == 'diagplay':
            return {'parse': 0, 'url': '', 'header': {}}
        pid = id
        idx = 0
        h265 = False
        if id.startswith('play@@'):
            parts = id.split('@@')
            pid = parts[1]
            for p in parts[2:]:
                if p == 'h265':
                    h265 = True
                elif p.isdigit():
                    idx = int(p)
        elif id.startswith('post:'):
            pid = id.split(':', 1)[1]
        html, host = self._http('/archives/%s/' % pid, marker='post-content')
        mains, h265s = self._video_urls(html)
        if not mains:
            return {'parse': 0, 'url': '', 'header': {}}
        idx = min(idx, len(mains) - 1)
        url = None
        if h265 and idx < len(h265s) and h265s[idx]:
            url = h265s[idx]
        if not url:
            url = mains[idx]
        return {'parse': 0, 'url': url,
                'header': {'User-Agent': self.UA, 'Referer': host + '/'}}

    def isVideoFormat(self, url):
        u = url.lower()
        return (u.endswith('.m3u8') or u.endswith('.mp4') or u.endswith('.mkv')
                or u.endswith('.ts') or u.endswith('.jpg') or u.endswith('.jpeg')
                or u.endswith('.png') or u.endswith('.webp') or u.endswith('.gif')
                or u.startswith('pics://'))

    def manualVideoCheck(self):
        return False
