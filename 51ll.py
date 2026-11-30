
# -*- coding: utf-8 -*-
"""
51ll (p3.51ll.fun, "YouTube成人版" / wyll) - Flutter 应用的加密 API 爬虫
实测 2026-11-30（服务器 + 她手机浏览器双重验证）：
- 站是 Flutter Web 壳，API 在 https://bak.oiyjxlvh.cc/api.php（备用 api4.oiyjxlvh.cc）
  路由 POST /api.php/api/<module>/<action>，表单 5 字段 client/timestamp/data/sign/_ver
- 请求加密 AES-128-CBC PKCS7，key "3ef437d981515946"，iv "824d375733b6245e"；
  签名 sha1(md5("_ver=v2&client=pwa&data=<data>&timestamp=<ts>" + SECRET))，
  SECRET "03d20341be99573e4c497a02d7eee40a"；响应 data 同方案解密
- 播放链接另有一套 AES-128-CBC（key "f5d965df75336270"，iv "97b60394abc2fbe1"），
  已是 m3u8 串时直接用，否则解密
- 全部字段/合并顺序/签名公式均按应用自己的 main.dart.js 源码复现（cHr/bn6/Ac/aVQ/dcv/Ft）
- ⚠️ 关键现状：服务器目前拒绝所有非应用本身的请求——服务器端、她手机浏览器
  （同网段同 Chrome）发来的请求都返回同样的 {"msg":"错误的请求"}，密文逐字节相同。
  加密/签名/参数已逐项对过源码，仍被拒，原因未明（可能是服务端会话或来源校验）。
  所以这个爬虫在 FongMi 里（她手机网络 + 可控 Referer/Origin）是唯一未验证的环境，
  推上去后必须在她手机上实测，服务器端无法验证播放和封面。
- 完整视频需 VIP：网页端只给 10 秒预览（is_pay/is_vip），游客播放只返回 preview_url；
  爬虫如实标注 VIP，不伪造播放源
- 传输：自定义 opener（ssl CERT_NONE + cookie jar + gzip 自解压 + 移动 UA），
  实测 bak 200（1.2s）；requests 作备用
- 纯 Python AES 兜底（_PureAES，抄 ju1m1.py），无 pycryptodome 也能跑
"""
import base64
import gzip
import hashlib
import json
import random
import re
import ssl
import string
import time
import urllib.error
import urllib.parse
import urllib.request
import http.cookiejar

try:
    import requests
except ImportError:  # pragma: no cover
    requests = None

try:
    from base.spider import Spider as BaseSpider
except ImportError:  # pragma: no cover
    class BaseSpider(object):
        pass


# ---------------------------------------------------------------- AES（双实现）
# ---------------------------------------------------------------- 纯 Python AES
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


def _mul(a, b):
    r = 0
    while b:
        if b & 1:
            r ^= a
        a = _xtime(a)
        b >>= 1
    return r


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

def _pkcs7_pad(data):
    n = 16 - len(data) % 16
    return data + bytes([n]) * n


def _strip_pad(data):
    """先试 PKCS7，不行就去尾部 0 填充（列表封面用 0 填充）。"""
    if not data:
        return data
    n = data[-1]
    if 1 <= n <= 16 and data[-n:] == bytes([n]) * n:
        return data[:-n]
    return data.rstrip(b"\x00")


try:
    from Crypto.Cipher import AES as _CryptoAES
    from Crypto.Util.Padding import pad as _crypto_pad
    from Crypto.Util.Padding import unpad as _crypto_unpad

    def _aes_cbc_encrypt(key, iv, data):
        c = _CryptoAES.new(key, _CryptoAES.MODE_CBC, iv)
        return c.encrypt(_crypto_pad(data, 16))

    def _aes_cbc_decrypt(key, iv, data):
        c = _CryptoAES.new(key, _CryptoAES.MODE_CBC, iv)
        try:
            return _crypto_unpad(c.decrypt(data), 16)
        except Exception:
            return _strip_pad(c.decrypt(data))

    _USE_CRYPTO = True
except Exception:  # pragma: no cover
    def _aes_cbc_encrypt(key, iv, data):
        a = _PureAES(key)
        out = b""
        prev = iv
        data = _pkcs7_pad(data)
        for i in range(0, len(data), 16):
            blk = bytes(x ^ y for x, y in zip(data[i:i + 16], prev))
            ct = a.encrypt_block(blk)
            out += ct
            prev = ct
        return out

    def _aes_cbc_decrypt(key, iv, data):
        a = _PureAES(key)
        out = b""
        prev = iv
        for i in range(0, len(data), 16):
            blk = data[i:i + 16]
            if len(blk) < 16:
                break
            dec = a.decrypt_block(blk)
            out += bytes(x ^ y for x, y in zip(dec, prev))
            prev = blk
        return _strip_pad(out)

    _USE_CRYPTO = False


# ---------------------------------------------------------------- API 配置
_SITE = "https://p3.51ll.fun/"
_HOSTS = ("https://bak.oiyjxlvh.cc", "https://api4.oiyjxlvh.cc",
          "https://api1.oiyjxlvh.cc", "https://api2.oiyjxlvh.cc",
          "https://api3.oiyjxlvh.cc", "https://api5.oiyjxlvh.cc",
          "https://api6.oiyjxlvh.cc", "https://api7.oiyjxlvh.cc")
_AES_KEY = b"3ef437d981515946"      # 请求/响应 AES-128-CBC
_AES_IV = b"824d375733b6245e"
_PLAY_KEY = b"f5d965df75336270"     # 播放链接 AES-128-CBC
_PLAY_IV = b"97b60394abc2fbe1"
_SECRET = "03d20341be99573e4c497a02d7eee40a"
_UA = ("Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36")
_TIME = 8


def _b64e(b):
    return base64.b64encode(b).decode("ascii")


def _oauth_id():
    """Ft()：16 位随机字符 + "_" + 毫秒时间戳，取 sha1 的标准 base64。"""
    raw = "".join(random.choice(string.ascii_letters + string.digits)
                  for _ in range(16)) + "_" + str(int(time.time() * 1000))
    return _b64e(hashlib.sha1(raw.encode("utf-8")).digest())


class Spider(BaseSpider):
    # 静态分类（云端浏览器实测首页栏目，2026-11-30）；
    # theme: 类在运行时用 home/index 返回的栏目名映射到 id，映射不到则为空列表
    CLASSES = [
        ("rec", "推荐"),
        ("discover", "发现"),
        ("new", "最新"),
        ("hot", "最热"),
        ("theme:AI短剧", "AI短剧"),
        ("theme:熟女少妇", "熟女少妇"),
        ("theme:黑料吃瓜", "黑料吃瓜"),
        ("theme:禁忌乱伦", "禁忌乱伦"),
        ("theme:极品女神", "极品女神"),
    ]

    def getName(self):
        return "51ll"

    def init(self, extend):
        self._oauth = _oauth_id()
        self._sess = None
        self._opener = None
        self._home_cache = None
        self._theme_map = None

    # ── 传输 ───────────────────────────────────────────────
    def _opener_get(self):
        if self._opener is None:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            jar = http.cookiejar.CookieJar()
            self._opener = urllib.request.build_opener(
                urllib.request.HTTPCookieProcessor(jar))
        return self._opener

    def _post(self, url, body):
        """返回原始响应字节；opener 优先，失败用 requests 兜底。"""
        data = urllib.parse.urlencode(body).encode("utf-8")
        headers = {"User-Agent": _UA,
                   "Content-Type": "application/x-www-form-urlencoded",
                   "Accept": "application/json, text/plain, */*",
                   "Accept-Encoding": "gzip",
                   "Origin": _SITE.rstrip("/"),
                   "Referer": _SITE}
        for _ in range(2):
            try:
                req = urllib.request.Request(url, data=data, headers=headers)
                with self._opener_get().open(req, timeout=_TIME) as r:
                    raw = r.read()
                    if r.headers.get("Content-Encoding") == "gzip":
                        raw = gzip.decompress(raw)
                    return raw
            except Exception:
                continue
        if requests is not None:
            for _ in range(2):
                try:
                    r = requests.post(url, data=body, headers=headers,
                                      timeout=_TIME)
                    if r.status_code == 200:
                        return r.content
                except Exception:
                    continue
        return b""

    # ── 请求构造（按应用源码 cHr/bn6/Ac/aVQ/dcv）────────────
    def _enc_params(self, params):
        """返回 (cHr 查询串, 时间戳, data, sign)。"""
        rg = {"bundleId": "com.pwa.wyll", "version": "2.1.1",
              "language": "zh", "via": "pwa",
              "oauth_id": self._oauth, "oauth_type": "web"}
        dev = {"sid": "", "device": "", "device_id": "",
               "device_brand": "", "device_model": "",
               "user_agent": _UA, "system_name": "",
               "system_version": "", "device_fingerprint": "",
               "fp_version": "3.0.0", "sdk_version": "1.4.6",
               "app_version": "2.1.1"}
        p = {}
        p.update(rg)
        p.update(dev)
        p.update(params or {})
        p["support_webp"] = 1
        p["new_hash"] = 0
        plain = json.dumps(p, ensure_ascii=False,
                           separators=(",", ":")).encode("utf-8")
        data = _b64e(_aes_cbc_encrypt(_AES_KEY, _AES_IV, plain))
        ts = str(int(time.time()))
        canon = "_ver=v2&client=pwa&data=" + data + "&timestamp=" + ts
        sign = hashlib.sha1(
            hashlib.md5((canon + _SECRET).encode("utf-8")).hexdigest()
            .encode("ascii")).hexdigest()
        qs = ("client=pwa&timestamp=" + ts + "&data=" + data +
              "&sign=" + sign + "&_ver=v2")
        return qs, ts, data, sign

    def _api(self, module, action, params=None):
        """调用一个 API，返回解密后的 data 字段（dict/list），失败返回 {}。"""
        _qs, ts, data, sign = self._enc_params(params)
        body = {"client": "pwa", "timestamp": ts, "data": data,
                "sign": sign, "_ver": "v2"}
        for host in _HOSTS:
            raw = self._post(host + "/api.php/api/" + module + "/" + action,
                             body)
            if not raw:
                continue
            try:
                env = json.loads(raw.decode("utf-8", "ignore"))
            except Exception:
                continue
            enc = env.get("data")
            if not enc or not isinstance(enc, str):
                continue
            try:
                plain = _aes_cbc_decrypt(_AES_KEY, _AES_IV,
                                         base64.b64decode(enc))
            except Exception:
                continue
            try:
                inner = json.loads(plain.decode("utf-8", "ignore"))
            except Exception:
                continue
            if isinstance(inner, dict):
                return inner.get("data", inner)
            return inner
        return {}

    # ── 解析（多形态容错：字段名/容器名按应用模型逐一尝试）───
    @staticmethod
    def _pick(d, keys, default=""):
        for k in keys:
            v = d.get(k)
            if v not in (None, ""):
                return v
        return default

    @classmethod
    def _vod(cls, d):
        if not isinstance(d, dict):
            return None
        vid = cls._pick(d, ("id", "mv_id", "vid", "video_id"))
        if vid in (None, ""):
            return None
        title = cls._pick(d, ("title", "name", "mv_name", "video_name"))
        if not title:
            title = "视频 " + str(vid)
        pic = cls._pick(d, ("cover_vertical", "cover", "cover_horizontal",
                            "thumb", "img_url", "preview_url"))
        if pic and not str(pic).startswith("http"):
            pic = _SITE.rstrip("/") + "/" + str(pic).lstrip("/")
        dur = cls._pick(d, ("duration", "dur", "length"))
        views = cls._pick(d, ("view_ct", "play_ct", "views", "view"))
        vip = d.get("is_vip") or d.get("is_pay")
        free = d.get("isfree")
        remarks = " · ".join(x for x in [
            str(dur) if dur else "",
            (str(views) + "次" if views else ""),
            "VIP" if vip and not free else ""] if x)
        return {"vod_id": "mv:" + str(vid), "vod_name": str(title),
                "vod_pic": str(pic), "vod_remarks": remarks}

    @classmethod
    def _list_from(cls, data):
        """从响应的各种容器里取出视频数组。"""
        items = []
        if isinstance(data, list):
            items = data
        elif isinstance(data, dict):
            for k in ("list", "data", "records", "videos", "result"):
                v = data.get(k)
                if isinstance(v, list):
                    items = v
                    break
            if not items:
                # 首页：多个栏目，每个栏目自带列表
                for k in ("sections", "recommend", "modules", "blocks"):
                    v = data.get(k)
                    if isinstance(v, list):
                        for sec in v:
                            if isinstance(sec, dict):
                                lst = (sec.get("list") or sec.get("data")
                                       or sec.get("videos") or [])
                                if isinstance(lst, list):
                                    items.extend(lst)
                        if items:
                            break
        out, seen = [], set()
        for d in items:
            v = cls._vod(d)
            if v and v["vod_id"] not in seen:
                seen.add(v["vod_id"])
                out.append(v)
        return out

    def _home(self):
        if self._home_cache is None:
            self._home_cache = self._api("home", "index",
                                         {"page": 1, "limit": 20})
        return self._home_cache or {}

    def _theme_id(self, name):
        if self._theme_map is None:
            self._theme_map = {}
            home = self._home()
            secs = []
            if isinstance(home, dict):
                for k in ("sections", "recommend", "modules", "blocks"):
                    v = home.get(k)
                    if isinstance(v, list):
                        secs = v
                        break
            for sec in secs:
                if isinstance(sec, dict):
                    nm = self._pick(sec, ("name", "title"))
                    sid = self._pick(sec, ("id", "theme_id"))
                    if nm and sid:
                        self._theme_map[str(nm)] = sid
        return self._theme_map.get(name)

    # ── 首页 / 分类 ──────────────────────────────────────────
    def homeContent(self, filter):
        return {"class": [{"type_id": t, "type_name": n}
                          for t, n in self.CLASSES]}

    def homeVideoContent(self):
        return {"list": self._list_from(self._home())}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg) if str(pg).isdigit() else 1
        tid = str(tid or "")
        if tid == "rec":
            data = self._api("home", "index", {"page": pg, "limit": 20})
        elif tid == "discover":
            data = self._api("home", "discover",
                             {"page": pg, "limit": 20, "sort": 0})
        elif tid == "new":
            data = self._api("mv", "index",
                             {"sort": 1, "id": 0, "page": pg, "limit": 20})
        elif tid == "hot":
            data = self._api("mv", "index",
                             {"sort": 2, "id": 0, "page": pg, "limit": 20})
        elif tid.startswith("theme:"):
            thid = self._theme_id(tid.split(":", 1)[1])
            if not thid:
                return {"list": [], "page": pg, "pagecount": 1,
                        "limit": 20, "total": 0}
            data = self._api("mv", "theme",
                             {"id": thid, "sort": 0, "page": pg, "limit": 20})
        else:
            return {"list": [], "page": pg, "pagecount": 1,
                    "limit": 20, "total": 0}
        return {"list": self._list_from(data), "page": pg,
                "pagecount": 9999, "limit": 20, "total": 999999}

    # ── 详情 ─────────────────────────────────────────────────
    def _id_of(self, sid):
        sid = str(sid or "")
        return sid.split(":", 1)[1] if sid.startswith("mv:") else sid

    def detailContent(self, ids):
        vid = self._id_of(ids[0] if ids else "")
        data = self._api("mv", "detail", {"id": vid})
        d = data if isinstance(data, dict) else {}
        if not d and isinstance(data, list) and data:
            d = data[0] if isinstance(data[0], dict) else {}
        v = self._vod(d) if d else None
        if not v:
            v = {"vod_id": "mv:" + str(vid), "vod_name": "视频 " + str(vid),
                 "vod_pic": "", "vod_remarks": ""}
        vip = d.get("is_vip") or d.get("is_pay")
        free = d.get("isfree")
        dur = self._pick(d, ("duration", "dur", "length"))
        views = self._pick(d, ("view_ct", "play_ct", "views", "view"))
        tags = d.get("tag_list") or d.get("tags") or []
        if isinstance(tags, list):
            tags = " ".join(str(t) for t in tags if t)
        remarks = " · ".join(x for x in [
            str(dur) if dur else "",
            (str(views) + "次" if views else ""),
            "VIP专享·仅10秒预览" if vip and not free else ""] if x)
        v["vod_remarks"] = remarks
        v["vod_content"] = str(tags)
        v["type_name"] = "视频"
        if vip and not free:
            # VIP 片：详情页不给播放源，只留 10 秒预览说明
            v["vod_play_from"] = ""
            v["vod_play_url"] = ""
        else:
            v["vod_play_from"] = "51ll"
            v["vod_play_url"] = "播放$play@@" + str(vid)
        return {"list": [v]}

    # ── 搜索 ─────────────────────────────────────────────────
    def searchContent(self, key, quick, pg):
        pg = int(pg) if str(pg).isdigit() else 1
        key = (key or "").strip()
        if not key:
            return {"list": [], "page": pg, "pagecount": 1,
                    "limit": 20, "total": 0}
        data = self._api("search", "search",
                         {"word": key, "page": pg, "limit": 20})
        return {"list": self._list_from(data), "page": pg,
                "pagecount": 9999, "limit": 20, "total": 999999}

    # ── 播放 ─────────────────────────────────────────────────
    @staticmethod
    def _decrypt_url(s):
        """dai/daj：已是 m3u8 串直接用，否则第二套密钥解密。"""
        if not s:
            return ""
        s = str(s).strip()
        if "#EXTM3U" in s or s.startswith("http"):
            return s
        try:
            raw = base64.b64decode(s)
            plain = _aes_cbc_decrypt(_PLAY_KEY, _PLAY_IV, raw)
            return plain.decode("utf-8", "ignore").strip()
        except Exception:
            return s

    def playerContent(self, flag, id, vipFlags):
        sid = str(id or "")
        m = re.match(r"play@@(.+)$", sid)
        if not m:
            return {"parse": 0, "url": ""}
        vid = m.group(1)
        data = self._api("mv", "play", {"id": vid})
        d = data if isinstance(data, dict) else {}
        url = ""
        for k in ("mv_m3_u8", "encrypt_url", "media_url", "url_264",
                  "url_265", "source_240", "preview_url"):
            v = d.get(k)
            if v:
                url = self._decrypt_url(v)
                if url.startswith("http"):
                    break
        if not url:
            return {"parse": 0, "url": ""}
        return {"parse": 0, "url": url,
                "header": {"User-Agent": _UA, "Referer": _SITE}}

    def isVideoFormat(self, url):
        return isinstance(url, str) and url.startswith("http") and (
            ".m3u8" in url or ".mp4" in url)

    def manualVideoCheck(self):
        return False


if __name__ == "__main__":
    print("crypto:", "pycryptodome" if _USE_CRYPTO else "pure-python")
    sp = Spider()
    sp.init("")
    print("name:", sp.getName())
    print("classes:", [n for _t, n in Spider.CLASSES])
    # 加密往返自检：用服务器回包的已知密文解密（2026-11-30 手机实测）
    known = ("/PL3trDRN5ZZKOlrpa11Pqkk0GtsHAEKeZLMXFVqTQYdZs7xw3ccd5NObiMIqr"
             "EOn/q/+qEWdxH0uD6rRYL74+3Qxb7rJheb5K2XDBiCteE=")
    dec = _aes_cbc_decrypt(_AES_KEY, _AES_IV, base64.b64decode(known))
    print("known ciphertext decrypts to:", dec.decode("utf-8", "ignore"))
    # 请求构造自检
    qs, ts, data, sign = sp._enc_params({"page": 1, "limit": 20})
    print("cHr sample:", qs[:80], "...")
    print("sign len:", len(sign))
    # 服务器实测：home/index（预期仍被拒，返回“错误的请求”）
    data = sp._api("home", "index", {"page": 1, "limit": 20})
    print("home/index live:", json.dumps(data, ensure_ascii=False)[:300])
    print("homeVideoContent:", len(sp.homeVideoContent()["list"]), "items")
    print("done")
