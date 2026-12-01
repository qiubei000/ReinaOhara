# -*- coding: utf-8 -*-
"""
ONE一个 - BieCuiLe Python Spider
版本：0.4.0
目标：BieCuiLe 1.1.5 / Python Spider（TVBox 风格接口）\n修复：封面 CDN 顺序、图片字段兼容、扩展封面字段识别（不复用其他视频封面）

本版基于原始 one一个.webox.js 的 API 逻辑移植：
- 官方分类标签：欧美=1、日本=2、国产=3、直播=4
- 视频流 model_id：6、3；按月分页并合并排序
- article/search、article/detail、collection_list
- bootstrap 下发的 image/resource/flutter_img/video/video_hls/audio 等域名
- video_download、video_file、video_hls、video_hls_h265 等播放线路

依赖：requests；AES 优先 pycryptodome，其次 cryptography，最后纯 Python 实现
（FongMi / WebHomeTV 没有 Crypto 也能跑）。
返回值按 FongMi / WebHomeTV 通用规范返回 dict。
v0.4.0 修复：dict 返回、纯 Python AES 兜底、BaseSpider 四级导入、
去掉失效种子域名、localProxy 标准返回。
"""

import base64
import hashlib
import html
import json
import re
import time
import uuid
from urllib.parse import quote, urlsplit

try:
    import requests
    from requests.adapters import HTTPAdapter
except Exception:
    requests = None
    HTTPAdapter = None

try:
    from Crypto.Cipher import AES
    from Crypto.Util.Padding import pad, unpad
    _AES_BACKEND = "pycryptodome"
except Exception:
    AES = None
    pad = unpad = None
    _AES_BACKEND = None
    try:
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        from cryptography.hazmat.primitives.padding import PKCS7
        from cryptography.hazmat.backends import default_backend
        _AES_BACKEND = "cryptography"
    except Exception:
        Cipher = None

# ---------------------------------------------------------------- 基础配置
_API_HOSTS = ("https://a82o.j3mqn.com", "https://a64x.gbr2q.com")
_AES_KEY = b"B77A9FF7F323B5404902102257503C2F"   # AES-256
_AES_IV = b"B77A9FF7F323B540"                    # 取前 16 字节
_IMG_KEY = b"46cc793c53dc451b"                   # 封面 AES-128-ECB
_UA = ("Mozilla/5.0 (Linux; Android 14; Redmi K70) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36")
_SITE = "https://www.ju1m1.com"
_PAGE_LEN = 20
_COVER_PORT_RANGE = (10040, 10060)

_CATS = [
    ("new", "今日上新"),
    ("hot", "最热"),
    ("4", "国产"),
    ("gather", "合集"),
    ("11", "主播"),
    ("17", "日韩"),
    ("23", "欧美"),
    ("29", "动漫"),
    ("pay:3", "付费精选"),
    ("pay:4", "会员精选"),
    ("pkg", "量贩优选"),
    ("subj:72", "AI短剧"),
    ("subj:73", "绿帽NTR"),
    ("subj:71", "母狗SM"),
    ("subj:68", "网红情侣流出"),
    ("subj:67", "角色扮演"),
    ("subj:66", "幼态萝莉"),
    ("subj:65", "人妻少妇"),
    ("subj:69", "反差婊"),
    ("subj:64", "精选AV"),
    ("subj:62", "热门吃瓜"),
    ("subj:11", "最美人妖"),
    ("subj:2", "黑白配"),
    ("tag:1", "传媒·兔子先生"),
    ("tag:11", "传媒·91制片厂"),
    ("tag:2", "传媒·麻豆传媒"),
    ("tag:3", "传媒·精东影业"),
    ("tag:4", "传媒·天美传媒"),
    ("tag:5", "传媒·蜜桃传媒"),
    ("tag:6", "传媒·星空传媒"),
    ("kw:枫花恋", "女优·枫花恋"),
    ("kw:白桃花", "女优·白桃花"),
    ("kw:三上悠亚", "女优·三上悠亚"),
    ("kw:葵司", "女优·葵司"),
    ("kw:河北彩花", "女优·河北彩花"),
    
]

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


def _pure_aes_cbc_encrypt(key, iv, data):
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


def _pure_aes_cbc_decrypt(key, iv, data):
    a = _PureAES(key)
    out = b""
    prev = iv
    for i in range(0, len(data), 16):
        blk = data[i:i + 16]
        pt = a.decrypt_block(blk)
        out += bytes(x ^ y for x, y in zip(pt, prev))
        prev = blk
    return _strip_pad(out)


if _AES_BACKEND is None:
    _AES_BACKEND = "pure"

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


SITE_NAME = "ONE一个"
PAGE_SIZE = 24
APP_KEY = b"l*bv%Ziq000Biaog"
APP_IV = b"8597506002939249"
SIGN_SALT = "m4n2hjPeYWkD6tFpqKF^3HO^h24P@idT"
APP_VERSION = "1.6.0"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
      "AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")
SEED_HOSTS = [
    "https://api.43b8477.com", "https://api.em1oifd0.com",
    "https://api.2b37894.com", "https://api.35a46dd.com",
    "https://api.5ce3771.com", "https://api.61c76a0.com",
    "https://api.3459381.com", "https://api.j7y675.com"
]
PLAIN_IMAGE_HOSTS = [
    "https://imgpw807.s7n7ue8.com", "https://imgpw807.2u7qzt7.com",
    "https://img807.hkq57tt.com", "https://imgsu807.hkq57tt.com"
]
ENC_IMAGE_HOSTS = ("gdliren123.com", "u3wwetf.com", "m6qzbb4.com",
                   "bdsy56.com", "gzjsqx.com", "k8b3rsp.com")
BAD_HOSTS = ("imgsu807.hkq57tt.com",)
VIDEO_MODELS = (6, 3)
REGION_TAGS = {"us": 1, "jp": 2, "cn": 3, "live": 4}
REGION_NAMES = {"us": "欧美", "jp": "日本", "cn": "国产", "live": "ONE 直播"}


def _clean(value):
    s = html.unescape(str(value or ""))
    s = re.sub(r"<[^>]*>", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _pick(*values):
    for value in values:
        if value is not None and str(value).strip() != "":
            return value
    return ""


def _host_list(value):
    if not value:
        return []
    values = value if isinstance(value, (list, tuple)) else [value]
    result = []
    for item in values:
        if isinstance(item, dict):
            item = _pick(item.get("url"), item.get("host"), item.get("domain"))
        host = str(item or "").strip().rstrip("/")
        if not host:
            continue
        if not host.startswith(("http://", "https://")):
            host = "https://" + host
        if host not in result:
            result.append(host)
    return result


class Spider(BaseSpider):
    def __init__(self):
        self.uid = str(uuid.uuid4())
        self.host = ""
        self.token = ""
        self.api_hosts = list(SEED_HOSTS)
        self.image_hosts = list(PLAIN_IMAGE_HOSTS)
        self.resource_hosts = []
        self.fimg_hosts = []
        self.video_hosts = ["https://46e9nz.mfpt8g.com"]
        self.video_hls_hosts = []
        self.audio_hosts = []
        self.video_play_hosts = []
        self.video_download_hosts = []
        self.audio_download_hosts = []
        self.session = None
        self.booted = False
        self.last_error = ""
        self._month_cache = {}
        self._search_cache = {}
        self._detail_cache = {}
        self._feed_states = {}
        self._cache_ttl_new = 120
        self._cache_ttl_old = 43200

    # ---------- BieCuiLe Spider lifecycle ----------
    def getName(self):
        return SITE_NAME

    def getDependence(self):
        return []

    def init(self, extend=""):
        self._ensure_session()

    def destroy(self):
        try:
            if self.session:
                self.session.close()
        except Exception:
            pass
        self.session = None

    def _ensure_session(self):
        if self.session is not None:
            return
        if requests is None:
            raise RuntimeError("运行环境缺少 requests 模块")
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": UA,
            "Accept": "*/*",
            "Connection": "keep-alive"
        })
        if HTTPAdapter:
            adapter = HTTPAdapter(pool_connections=8, pool_maxsize=8, max_retries=0)
            self.session.mount("https://", adapter)
            self.session.mount("http://", adapter)

    def isVideoFormat(self, url):
        return bool(re.search(r"\.(m3u8|mp4|m4v|mpd|webm)(?:$|[?#])", str(url or ""), re.I))

    def manualVideoCheck(self):
        return False

    def localProxy(self, param):
        return [404, "text/plain", b""]

    # ---------- crypto / HTTP ----------
    @staticmethod
    def _md5(value):
        return hashlib.md5(str(value).encode("utf-8")).hexdigest()

    def _aes_encrypt(self, text):
        raw = str(text).encode("utf-8")
        if _AES_BACKEND == "pycryptodome":
            encrypted = AES.new(APP_KEY, AES.MODE_CBC, APP_IV).encrypt(pad(raw, 16))
        elif _AES_BACKEND == "cryptography":
            padder = PKCS7(128).padder()
            padded = padder.update(raw) + padder.finalize()
            enc = Cipher(algorithms.AES(APP_KEY), modes.CBC(APP_IV), backend=default_backend()).encryptor()
            encrypted = enc.update(padded) + enc.finalize()
        else:
            encrypted = _pure_aes_cbc_encrypt(APP_KEY, APP_IV, raw)
        return base64.b64encode(encrypted).decode("ascii")

    def _aes_decrypt(self, text):
        raw = base64.b64decode(str(text))
        if _AES_BACKEND == "pycryptodome":
            plain = unpad(AES.new(APP_KEY, AES.MODE_CBC, APP_IV).decrypt(raw), 16)
        elif _AES_BACKEND == "cryptography":
            dec = Cipher(algorithms.AES(APP_KEY), modes.CBC(APP_IV), backend=default_backend()).decryptor()
            padded = dec.update(raw) + dec.finalize()
            unpadder = PKCS7(128).unpadder()
            plain = unpadder.update(padded) + unpadder.finalize()
        else:
            plain = _pure_aes_cbc_decrypt(APP_KEY, APP_IV, raw)
        return plain.decode("utf-8")

    def _parse_payload(self, body):
        if isinstance(body, dict):
            return body
        raw = str(body or "").strip()
        if not raw:
            return None
        if raw.startswith("{"):
            try:
                return json.loads(raw)
            except Exception:
                return None
        try:
            return json.loads(self._aes_decrypt(raw))
        except Exception:
            return None

    def _headers(self, token=None):
        ts = str(int(time.time()))
        sign = self._md5(self._md5("0.0.0.0.3." + ts + ".." + self.uid) + SIGN_SALT)
        return {
            "platform": "3", "uuid": self.uid, "timestamp": ts,
            "token": self.token if token is None else token,
            "app-version": APP_VERSION, "sign": sign,
            "user-key": "", "ip": "0.0.0.0",
            "User-Agent": UA, "Accept": "*/*",
            "Content-Type": "application/x-www-form-urlencoded"
        }

    def _post(self, host, path, params=None, token=None):
        self._ensure_session()
        body = ""
        if params:
            query = "&".join(
                quote(str(k), safe="") + "=" + quote(str(v), safe="")
                for k, v in params.items() if v is not None and v != ""
            )
            body = self._aes_encrypt(query)
        timeout = 5 if path == "bootstrap" else 9
        response = self.session.post(
            host.rstrip("/") + "/v2.5/" + path,
            data=body, headers=self._headers(token), timeout=(4, timeout)
        )
        response.raise_for_status()
        return self._parse_payload(response.text)

    def _host_candidates(self):
        result = []
        if self.host:
            result.append(self.host)
        for host in self.api_hosts + SEED_HOSTS:
            if host and host not in result:
                result.append(host)
        return result

    def _apply_domains(self, domain):
        if not isinstance(domain, dict):
            return
        mapping = (
            ("api", "api_hosts"), ("image", "image_hosts"),
            ("resource", "resource_hosts"), ("flutter_img", "fimg_hosts"),
            ("video", "video_hosts"), ("video_hls", "video_hls_hosts"),
            ("audio", "audio_hosts"),
            ("flutter_video_play", "video_play_hosts"),
            ("flutter_video_download", "video_download_hosts"),
            ("audio_download", "audio_download_hosts")
        )
        for key, attr in mapping:
            hosts = _host_list(domain.get(key))
            if hosts:
                setattr(self, attr, hosts)

    def _bootstrap(self, force=False):
        if self.booted and self.token and self.host and not force:
            return
        last = None
        # 成功 host 置顶；首次失败才按备用域名逐个尝试。
        for host in self._host_candidates():
            try:
                obj = self._post(host, "bootstrap", None, "")
                if obj and int(obj.get("code", 0)) == 200 and obj.get("data"):
                    data = obj["data"]
                    user = data.get("user") or {}
                    self.host = host
                    self.token = user.get("token", "")
                    self._apply_domains(data.get("domain"))
                    self.booted = True
                    self.last_error = ""
                    return
                last = RuntimeError("bootstrap 返回异常")
            except Exception as exc:
                last = exc
        self.last_error = str(last or "无可用 API")
        raise RuntimeError("ONE 初始化失败：" + self.last_error)

    def _call(self, path, params=None):
        self._bootstrap()
        last = None
        for attempt in range(2):
            for host in self._host_candidates():
                try:
                    obj = self._post(host, path, params)
                    if not obj:
                        last = RuntimeError("响应无法解析")
                        continue
                    code = int(obj.get("code", 0))
                    if code == 200:
                        if self.host != host:
                            self.host = host
                        return obj.get("data")
                    if code == 401:
                        last = RuntimeError("认证失效")
                        break
                    if code in (403, 450):
                        raise RuntimeError("当前账号没有此内容的访问权限")
                    last = RuntimeError("ONE 接口错误：" + str(code))
                except Exception as exc:
                    if "没有此内容的访问权限" in str(exc):
                        raise
                    last = exc
            if attempt == 0 and "认证失效" in str(last):
                self.booted = False
                self._bootstrap(True)
                continue
        self.last_error = str(last or "未知错误")
        raise RuntimeError("ONE 请求失败：" + self.last_error)

    # ---------- image / metadata ----------
    def _image_host_candidates(self):
        result = []
        # 与原始 one一个.webox.js 的 imgHosts() 顺序保持一致。
        # domain.image 不参与封面 CDN 选择，避免把缩略图路径发往错误域名。
        for group in (self.fimg_hosts, self.resource_hosts, PLAIN_IMAGE_HOSTS):
            for host in _host_list(group):
                if any(bad in host.lower() for bad in BAD_HOSTS):
                    continue
                if host not in result:
                    result.append(host)
        return result or ["https://img807.hkq57tt.com"]

    def _image(self, value):
        if isinstance(value, dict):
            value = _pick(value.get("url"), value.get("path"), value.get("thumbnail"),
                          value.get("src"), value.get("image"))
        if isinstance(value, (list, tuple)):
            value = value[0] if value else ""
        raw = str(value or "").strip()
        if not raw:
            return ""
        if raw.startswith("//"):
            raw = "https:" + raw
        if raw.startswith(("http://", "https://")):
            parts = urlsplit(raw)
            host = (parts.hostname or "").lower()
            if not any(x in host for x in ENC_IMAGE_HOSTS) and not any(x in host for x in BAD_HOSTS):
                return raw
            raw = parts.path or "/"
            if parts.query:
                raw += "?" + parts.query
            if parts.fragment:
                raw += "#" + parts.fragment
        hosts = self._image_host_candidates()
        # 与原始 JS 的 path hash 分配策略一致，稳定命中同一 CDN。
        h = 0
        for char in raw:
            h = (h * 31 + ord(char)) & 0xffffffff
        host = hosts[h % len(hosts)]
        return host.rstrip("/") + (raw if raw.startswith("/") else "/" + raw)

    def _best_image(self, article):
        """提取 ONE 目录中的封面；兼容原始字段和不同 API 返回的嵌套图片结构。"""
        if not isinstance(article, dict):
            return ""

        candidates = []
        # 原版官网/WeBox 源使用的字段优先，避免被低清小图覆盖。
        for key in ("thumbnail", "thumb", "video_cover", "cover", "thumb_tiny"):
            value = article.get(key)
            if value:
                candidates.append(value)

        # 某些内容类型会把图片放在扩展字段中。
        for key in ("poster", "poster_path", "posterPath", "image", "image_url",
                    "cover_url", "thumb_url", "thumbnail_url", "video_thumbnail",
                    "video_pic", "pic", "img", "avatar"):
            value = article.get(key)
            if value:
                candidates.append(value)

        for key in ("multi_pic_thumbnail", "thumbnail_list", "images", "pics"):
            value = article.get(key)
            if isinstance(value, (list, tuple)):
                candidates.extend(value)
            elif value:
                candidates.append(value)

        def unwrap(item):
            if isinstance(item, dict):
                for k in ("url", "path", "thumbnail", "src", "image",
                          "original", "small", "medium"):
                    if item.get(k):
                        return item[k]
                return ""
            return item

        gif_candidate = ""
        seen = set()
        for item in candidates:
            item = unwrap(item)
            if isinstance(item, (list, tuple)):
                for sub in item:
                    candidates.append(sub)
                continue
            raw = str(item or "").strip()
            if not raw or raw in seen:
                continue
            seen.add(raw)
            url = self._image(raw)
            if not url:
                continue
            if re.search(r"\\.gif(?:[?#]|$)", url, re.I):
                if not gif_candidate:
                    gif_candidate = url
                continue
            return url

        if gif_candidate:
            # BieCuiLe 部分图片组件对 GIF 支持不稳定，交给图片代理转 JPEG。
            return "https://wsrv.nl/?url=" + quote(gif_candidate, safe="") + "&output=jpg&w=520"
        return ""

    @staticmethod
    def _duration_seconds(article):
        try:
            n = int(article.get("video_length") or 0)
            if n > 0:
                return n
        except Exception:
            pass
        value = str(article.get("length") or article.get("duration") or "")
        match = re.match(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?$", value)
        if match:
            if match.group(3):
                return int(match.group(1)) * 3600 + int(match.group(2)) * 60 + int(match.group(3))
            return int(match.group(1)) * 60 + int(match.group(2))
        return 0

    @staticmethod
    def _duration_text(seconds):
        if seconds <= 0:
            return ""
        h, rem = divmod(int(seconds), 3600)
        m, s = divmod(rem, 60)
        return ("%d:%02d:%02d" % (h, m, s)) if h else ("%d:%02d" % (m, s))

    @staticmethod
    def _model_name(model):
        return {1: "图集", 2: "视频", 3: "视频", 4: "图文", 5: "音频", 6: "长视频"}.get(int(model or 0), "内容")

    @staticmethod
    def _strip_live_tag(title):
        match = re.match(r"^\[(ONE\s*直播[^\]]*)\]\s*", str(title or ""), re.I)
        if match:
            return str(title)[match.end():].strip(), True
        return str(title or ""), False

    def _article_item(self, article, fallback_cover=""):
        title, is_live = self._strip_live_tag(_clean(_pick(article.get("title"), article.get("video_name"),
                                                            "ONE #" + str(article.get("id", "")))))
        bits = ["直播回放" if is_live else self._model_name(article.get("model_id"))]
        if article.get("author"):
            bits.append(_clean(article.get("author")))
        if article.get("published_at"):
            bits.append(str(article.get("published_at"))[:10])
        if article.get("views"):
            bits.append("观看 " + str(article.get("views")))
        if article.get("like_number"):
            bits.append("赞 " + str(article.get("like_number")))
        size = str(article.get("size") or "").strip()
        if re.match(r"^\d+(?:\.\d+)?\s*(?:KB|MB|GB|TB)$", size, re.I):
            bits.append(size)
        seconds = self._duration_seconds(article)
        item = {
            "vod_id": str(article.get("id", "")),
            "vod_name": title,
            "vod_pic": self._best_image(article) or fallback_cover,
            "vod_remarks": " · ".join(bits),
            "vod_content": _clean(_pick(article.get("description"), article.get("subtitle"))),
            "vod_year": str(article.get("published_at", ""))[:4],
            "vod_area": REGION_NAMES.get(self._classify(article), ""),
            "vod_actor": _clean(article.get("author")),
            "vod_director": "",
            "vod_duration": seconds,
            "style": {"type": "rect", "ratio": 0.75}
        }
        if seconds:
            item["vod_remarks"] += " · " + self._duration_text(seconds)
        return item

    # ---------- original ONE taxonomy (ported from the supplied WeBox source) ----------
    @staticmethod
    def _tag_names(article):
        tags = article.get("tags") or []
        result = []
        for tag in tags:
            if isinstance(tag, dict):
                value = _pick(tag.get("slug"), tag.get("name"), tag.get("title"), tag.get("tag_name"))
            else:
                value = tag
            value = re.sub(r"\s+", " ", str(value or "")).strip()
            if value:
                result.append(value)
        return result

    def _classify(self, article):
        title = str(_pick(article.get("title"), article.get("video_name"), "") or "")
        if "[ONE直播" in title or ("直播回放" in title and "one直播" in title.lower()):
            return "live"
        low = (title + " " + str(article.get("author") or "")).lower()
        if re.search(r"[\u3040-\u30ff]", title):
            return "jp"
        if re.search(r"(p站|pornhub|onlyfans|fansly|faphouse|pjgirls|deeper|tushy|vixen|blacked|brazzers|realitykings|naughty|bangbros|teamskeet|mylf|chaturbate|cb站|推特|x站|洋马|白人|金发|碧眼|欧美|美国|英国|德国|法国|俄罗斯|乌克兰|巴西|拉美|拉丁|大洋马|洋妞|老外|外国|bbc|bwc|捷克|西班牙|意大利|加拿大|澳洲|印度|泰国|越南|菲律宾|印尼|马来西亚|阿拉伯|异域|土耳其|迪拜|以色列|韩国|韩系|波兰|匈牙利|罗马尼亚|latina|ebony|russian|blonde)", low, re.I):
            return "us"
        if re.search(r"\b[a-z]{2,5}[-_]\d{2,5}\b", low, re.I):
            return "jp"
        if re.search(r"(无码|有码|人妻|女优|痴女|素人|日系|日本|和服|风俗|fc2|heyzo|jav|myfans|oppai|s1|sod|falen|moodyz|prestige|ideapocket|ipx|ssni|miaa|madonna|ダスッ|カリビアン|加勒比|一本道|天然むすめ|tokyo\s*hot|10musume|heydouga|无修正|中文字幕|熟女|女教师|痴汉|电车|东京|大阪|温泉)", title, re.I):
            return "jp"
        if re.search(r"(ai短剧|短剧|探花|门事件|绿播|福利姬|网红|主播|大秀|微密圈|抖音|快手|b站|私拍|旗袍|学生妹|御姐|大圈|传媒|天美|麻豆|星空|糖心|91|抖阴|杏吧|蜜桃|精东|国产|国语|华语|coser|cosplay|推特福利|私人订制|定制合集)", title, re.I):
            return "cn"
        tags = self._tag_names(article)
        joined = " ".join(tags)
        us = sum(1 for tag in tags if re.match(r"^(欧美|美国|英国|德国|法国|意大利|西班牙|荷兰|瑞典|瑞士|奥地利|波兰|捷克|匈牙利|罗马尼亚|保加利亚|俄罗斯|乌克兰|白俄罗斯|拉脱维亚|立陶宛|爱沙尼亚|巴西|墨西哥|阿根廷|哥伦比亚|秘鲁|智利|古巴|委内瑞拉|拉美|拉丁|加拿大|澳洲|澳大利亚|新西兰|印度|泰国|越南|菲律宾|印尼|马来西亚|阿拉伯|异域|土耳其|迪拜|以色列|伊朗|黑人|金发|白人|碧眼|西方|外国|欧美无码|欧美精品)$", tag))
        jp = sum(1 for tag in tags if re.match(r"^(日本|日系|日韩|日本无码|日本精品)$", tag))
        cn = sum(1 for tag in tags if re.match(r"^(国产|国语|华语|国产精品|国产无码|港台|台湾|香港|新加坡)$", tag))
        if us and us >= jp and us >= cn:
            return "us"
        if jp and jp >= cn:
            return "jp"
        if cn:
            return "cn"
        cjk = len(re.findall(r"[\u3400-\u9fff]", title + " " + joined))
        latin = len(re.findall(r"[a-z]", (title + " " + joined), re.I))
        if latin > cjk * 1.5 and latin > 6:
            return "us"
        return "cn"

    # ---------- cached, incremental feed engine ----------
    @staticmethod
    def _month_start(offset):
        tm = time.localtime()
        year, month = tm.tm_year, tm.tm_mon - int(offset)
        while month <= 0:
            month += 12
            year -= 1
        return "%04d-%02d-01" % (year, month)

    def _fetch_month_page(self, model, offset, page, sort_mode):
        month = self._month_start(offset)
        key = (month, int(model), sort_mode, int(page))
        now = time.time()
        cached = self._month_cache.get(key)
        ttl = self._cache_ttl_new if int(offset) <= 1 else self._cache_ttl_old
        if cached and now - cached[0] < ttl:
            return cached[1]
        rows = self._call("article/discovery", {
            "model_id": int(model), "published_at": month,
            "page": int(page), "size": PAGE_SIZE, "sort": sort_mode
        })
        if not isinstance(rows, list):
            rows = []
        compact = []
        for row in rows:
            if isinstance(row, dict):
                compact.append(row)
        self._month_cache[key] = (now, compact)
        # 限制缓存体积，避免 Android 长时间运行不断增长。
        if len(self._month_cache) > 100:
            old_keys = sorted(self._month_cache, key=lambda k: self._month_cache[k][0])
            for old_key in old_keys[:30]:
                self._month_cache.pop(old_key, None)
        return compact

    @staticmethod
    def _sort_key(article, sort_mode):
        if sort_mode == "like_number":
            try:
                return int(article.get("like_number") or 0)
            except Exception:
                return 0
        return str(article.get("published_at") or "")

    def _new_month_cursor(self, offset, sort_mode):
        return {
            "offset": offset, "sort": sort_mode,
            "streams": [{"model": model, "page": 1, "queue": [], "at": 0,
                         "done": False, "previous": None} for model in VIDEO_MODELS]
        }

    def _next_month_article(self, cursor):
        # 只在某一路缓存耗尽时拉下一页；两路流头部比较后归并，避免每次扫 8 个月。
        missing = [s for s in cursor["streams"] if not s["done"] and s["at"] >= len(s["queue"])]
        for stream in missing:
            rows = self._fetch_month_page(stream["model"], cursor["offset"], stream["page"], cursor["sort"])
            signature = tuple(str(x.get("id")) for x in rows)
            if rows and stream["previous"] == signature:
                stream["done"] = True
                stream["queue"] = []
                continue
            stream["previous"] = signature
            stream["queue"] = rows
            stream["at"] = 0
            stream["page"] += 1
            if not rows:
                stream["done"] = True
        chosen = None
        for stream in cursor["streams"]:
            if stream["at"] >= len(stream["queue"]):
                continue
            current = stream["queue"][stream["at"]]
            if chosen is None:
                chosen = stream
            else:
                other = chosen["queue"][chosen["at"]]
                if self._sort_key(current, cursor["sort"]) > self._sort_key(other, cursor["sort"]):
                    chosen = stream
        if chosen is None:
            return None
        item = chosen["queue"][chosen["at"]]
        chosen["at"] += 1
        return item

    @staticmethod
    def _is_preview_only(article):
        if article.get("video_download"):
            return False
        file_url = str(article.get("video_file") or "")
        preview = str(article.get("preview_video") or "")
        if not file_url:
            return bool(preview)
        if preview and preview == file_url:
            return True
        return bool(re.search(r"preview|sample|_pr\.mp4|-pr\.mp4", file_url, re.I))

    def _feed_page(self, state_key, page, category=None, sort_mode="published_at"):
        page = max(1, int(page or 1))
        target = page * PAGE_SIZE
        state = self._feed_states.get(state_key)
        if state is None:
            state = {"items": [], "seen": set(), "offset": 0, "cursor": None,
                     "empty_run": 0, "month_found": 0, "done": False,
                     "sort": sort_mode, "stamp": self._month_start(0)}
            self._feed_states[state_key] = state
        # 跨月时把旧分页游标向后平移，避免用户翻页时重复或跳项。
        stamp = self._month_start(0)
        if state["stamp"] != stamp:
            old_y, old_m = [int(x) for x in state["stamp"].split("-")[:2]]
            new_y, new_m = [int(x) for x in stamp.split("-")[:2]]
            shift = (new_y - old_y) * 12 + new_m - old_m
            state["offset"] += shift
            if state["cursor"]:
                state["cursor"]["offset"] += shift
            state["stamp"] = stamp
        while len(state["items"]) < target and not state["done"] and state["offset"] < 400:
            if state["cursor"] is None:
                state["cursor"] = self._new_month_cursor(state["offset"], sort_mode)
            article = self._next_month_article(state["cursor"])
            if article is None:
                state["empty_run"] = 0 if state["month_found"] else state["empty_run"] + 1
                state["month_found"] = 0
                state["offset"] += 1
                state["cursor"] = None
                if state["empty_run"] >= 8:
                    state["done"] = True
                continue
            if self._is_preview_only(article):
                continue
            if category and self._classify(article) != category:
                continue
            state["month_found"] += 1
            article_id = str(article.get("id", ""))
            if not article_id or article_id in state["seen"]:
                continue
            state["seen"].add(article_id)
            state["items"].append(self._article_item(article))
        start = (page - 1) * PAGE_SIZE
        return state["items"][start:start + PAGE_SIZE]

    def _reset_feed_cache(self):
        self._feed_states = {}
        self._month_cache = {}

    # ---------- search / detail / play ----------
    def _search(self, keyword, page):
        key = (str(keyword).strip(), int(page))
        cached = self._search_cache.get(key)
        now = time.time()
        if cached and now - cached[0] < 45:
            return cached[1]
        # 官网搜索按 model_id=0 汇总全部内容类型。每页仍按官网 24 条分页，
        # 额外容错过滤无效记录，避免单条异常数据影响整页结果。
        rows = self._call("article/search", {
            "keyword": str(keyword).strip(), "model_id": 0,
            "series_category": 0, "page": int(page), "size": PAGE_SIZE
        })
        if not isinstance(rows, list):
            rows = []
        rows = [row for row in rows if isinstance(row, dict) and row.get("id") is not None]
        self._search_cache[key] = (now, rows)
        if len(self._search_cache) > 60:
            for old_key, _ in sorted(self._search_cache.items(), key=lambda kv: kv[1][0])[:20]:
                self._search_cache.pop(old_key, None)
        return rows

    def _detail(self, article_id):
        key = str(article_id)
        cached = self._detail_cache.get(key)
        now = time.time()
        if cached and now - cached[0] < 120:
            return cached[1]
        data = self._call("article/detail", {"id": key})
        if not isinstance(data, dict):
            raise RuntimeError("详情数据格式错误")
        self._detail_cache[key] = (now, data)
        if len(self._detail_cache) > 80:
            for old_key, _ in sorted(self._detail_cache.items(), key=lambda kv: kv[1][0])[:20]:
                self._detail_cache.pop(old_key, None)
        return data

    def _video_host_candidates(self):
        result = []
        for group in (self.video_hosts, self.video_download_hosts,
                      self.video_play_hosts, self.audio_download_hosts, self.audio_hosts):
            for host in _host_list(group):
                if any(bad in host.lower() for bad in BAD_HOSTS):
                    continue
                if host not in result:
                    result.append(host)
        return result or ["https://46e9nz.mfpt8g.com", "https://f86xxm.upmf83.com"]

    def _absolute_video(self, path, kind="video"):
        if not path:
            return ""
        raw = str(path).strip()
        if raw.startswith(("http://", "https://")):
            return raw
        if kind == "hls":
            hosts = self.video_hls_hosts or self.video_hosts
        elif kind == "audio":
            hosts = self.audio_hosts or self.audio_download_hosts or self.video_hosts
        else:
            hosts = self._video_host_candidates()
        hosts = _host_list(hosts)
        if not hosts:
            hosts = ["https://46e9nz.mfpt8g.com"]
        return hosts[0].rstrip("/") + (raw if raw.startswith("/") else "/" + raw)

    def _video_lines(self, article):
        lines = []
        hosts = self._video_host_candidates()

        def add(path, label, description, kind="video", max_hosts=5):
            if not path:
                return
            raw = str(path).strip()
            if raw.startswith(("http://", "https://")):
                urls = [raw]
            else:
                use_hosts = (self.video_hls_hosts or self.video_hosts) if kind == "hls" else hosts
                use_hosts = _host_list(use_hosts) or ["https://46e9nz.mfpt8g.com"]
                urls = [h.rstrip("/") + (raw if raw.startswith("/") else "/" + raw)
                        for h in use_hosts[:max_hosts]]
            for index, url in enumerate(urls):
                suffix = " · CDN%d" % (index + 1) if len(urls) > 1 else ""
                lines.append({"name": label + suffix, "url": url,
                              "description": description, "kind": kind})

        preview_only = self._is_preview_only(article)
        add(article.get("video_download"), "MP4 直连", "ONE 原始下载线路 · 优先", "video", 5)
        if article.get("video_file") and str(article.get("video_file")) != str(article.get("video_download") or ""):
            if preview_only:
                add(article.get("video_file"), "MP4 预告", "预告片线路，并非完整版", "video", 2)
            else:
                add(article.get("video_file"), "MP4 高清", "ONE 视频文件线路", "video", 5)
        # 仅在没有可用 MP4 或 MP4 为预览时追加 HLS 备用线路。
        if not lines or preview_only:
            add(article.get("video_hls"), "HLS 备用", "HLS 播放线路", "hls", 2)
            add(article.get("video_hls_h265"), "HLS H.265", "H.265 编码备用线路", "hls", 2)
        if article.get("audio_file"):
            add(article.get("audio_file"), "音频", "ONE FM 音频", "audio", 2)
        if article.get("audio_hls"):
            add(article.get("audio_hls"), "音频 HLS", "ONE FM HLS", "audio", 2)
        if not lines and article.get("preview_video"):
            add(article.get("preview_video"), "预览片段", "仅预览片段", "video", 1)

        unique, seen = [], set()
        for line in lines:
            url = line["url"]
            if url in seen or "/encry/" in url.lower():
                continue
            seen.add(url)
            unique.append(line)
        return unique

    @staticmethod
    def _collection(article):
        value = article.get("collection_list")
        if not isinstance(value, list):
            return []
        result, seen = [], set()
        for index, episode in enumerate(value, 1):
            if not isinstance(episode, dict) or not episode.get("id"):
                continue
            eid = str(episode.get("id"))
            if eid in seen:
                continue
            seen.add(eid)
            name = _clean(_pick(episode.get("video_name"), episode.get("title"),
                                "第 %d 集" % (episode.get("episode") or index)))
            result.append({"id": eid, "name": name})
        return result

    def _vod_detail(self, article):
        title, live = self._strip_live_tag(_clean(_pick(article.get("title"), article.get("video_name"), "ONE 内容")))
        tags = []
        raw_tags = article.get("tags") or []
        for tag in raw_tags:
            if isinstance(tag, dict):
                name = _pick(tag.get("name"), tag.get("title"), tag.get("slug"))
            else:
                name = tag
            if name:
                tags.append(_clean(name))
        lines = self._video_lines(article)
        episodes = self._collection(article)
        if not episodes and lines:
            episodes = [{"id": str(article.get("id")), "name": "正片" if not self._is_preview_only(article) else "预告片"}]
        # 合集优先用懒加载：点选某集时才请求该集详情，避免详情页连续请求几十次。
        groups = []
        if episodes:
            if lines:
                for line_index, line in enumerate(lines):
                    urls = [ep["name"] + "$" + str(line_index) + "|" + ep["id"] for ep in episodes]
                    groups.append((line["name"], "#".join(urls)))
            else:
                urls = [ep["name"] + "$0|" + ep["id"] for ep in episodes]
                groups.append(("ONE 自动线路", "#".join(urls)))
        vod = self._article_item(article)
        desc_parts = []
        description = _clean(_pick(article.get("description"), article.get("subtitle")))
        if description:
            desc_parts.append(description)
        if article.get("author"):
            desc_parts.append("作者：" + _clean(article.get("author")))
        if article.get("published_at"):
            desc_parts.append("发布时间：" + str(article.get("published_at"))[:10])
        if tags:
            desc_parts.append("标签：" + " / ".join(tags[:12]))
        if self._duration_seconds(article):
            desc_parts.append("时长：" + self._duration_text(self._duration_seconds(article)))
        vod.update({
            "vod_name": title,
            "vod_content": "\n\n".join(desc_parts),
            "vod_play_from": "$$$".join(x[0] for x in groups),
            "vod_play_url": "$$$".join(x[1] for x in groups),
            "vod_actor": _clean(article.get("author")),
            "vod_area": REGION_NAMES.get(self._classify(article), ""),
            "vod_year": str(article.get("published_at", ""))[:4],
            "style": {"type": "rect", "ratio": 0.75}
        })
        return vod

    # ---------- public Spider methods ----------
    def homeContent(self, filter):
        classes = [
            {"type_id": "newest", "type_name": "✨ 最新视频"},
            {"type_id": "hot", "type_name": "🔥 热门视频"},
            {"type_id": "jp", "type_name": "🇯🇵 日本"},
            {"type_id": "cn", "type_name": "🇨🇳 国产"},
            {"type_id": "us", "type_name": "🌍 欧美"},
            {"type_id": "live", "type_name": "📡 ONE 直播"}
        ]
        return ({"class": classes, "filters": {}})

    def homeVideoContent(self):
        try:
            rows = self._feed_page("newest", 1, None, "published_at")
            return ({"list": rows[:12]})
        except Exception as exc:
            self.last_error = str(exc)
            return ({"list": [], "error": self.last_error})

    def categoryContent(self, tid, pg, filter, extend):
        page = max(1, int(pg or 1))
        category = str(tid or "newest")
        try:
            if category == "live":
                rows = self._search("ONE直播", page)
                rows = [x for x in rows if isinstance(x, dict)]
                rows = [self._article_item(x) for x in rows]
            elif category == "hot":
                rows = self._feed_page("hot", page, None, "like_number")
            elif category in ("newest", "jp", "cn", "us"):
                rows = self._feed_page(category, page, None if category == "newest" else category,
                                       "published_at")
            else:
                rows = []
            return ({
                "page": page, "pagecount": 9999 if len(rows) == PAGE_SIZE else page,
                "limit": PAGE_SIZE, "total": 999999 if len(rows) == PAGE_SIZE else len(rows),
                "list": rows
            })
        except Exception as exc:
            self.last_error = str(exc)
            return ({"page": page, "pagecount": page, "limit": PAGE_SIZE,
                          "total": 0, "list": [], "error": self.last_error})

    def searchContent(self, key, quick, pg="1"):
        page = max(1, int(pg or 1))
        keyword = _clean(key)
        if not keyword:
            return ({"page": page, "pagecount": 1, "limit": PAGE_SIZE, "total": 0, "list": []})
        try:
            rows = self._search(keyword, page)
            items = [self._article_item(x) for x in rows if isinstance(x, dict)]
            return ({
                "page": page, "pagecount": 9999 if len(items) == PAGE_SIZE else page,
                "limit": PAGE_SIZE, "total": 999999 if len(items) == PAGE_SIZE else len(items),
                "list": items
            })
        except Exception as exc:
            self.last_error = str(exc)
            return ({"page": page, "pagecount": page, "limit": PAGE_SIZE,
                          "total": 0, "list": [], "error": self.last_error})

    def detailContent(self, ids):
        result = []
        for article_id in (ids or []):
            try:
                article = self._detail(str(article_id))
                result.append(self._vod_detail(article))
            except Exception as exc:
                self.last_error = str(exc)
        return ({"list": result})

    def playerContent(self, flag, id, vipFlags):
        try:
            raw = str(id or "")
            line_index = 0
            article_id = raw
            if "|" in raw:
                left, article_id = raw.split("|", 1)
                try:
                    line_index = max(0, int(left))
                except Exception:
                    line_index = 0
            article = self._detail(article_id)
            lines = self._video_lines(article)
            if not lines:
                return ({"parse": 0, "url": "", "msg": "该条目没有可用的直连播放地址"})
            if line_index >= len(lines):
                line_index = 0
            line = lines[line_index]
            url = line["url"]
            lower = url.lower()
            media_format = ("application/vnd.apple.mpegurl" if ".m3u8" in lower
                            else "application/dash+xml" if ".mpd" in lower
                            else "audio/mpeg" if line.get("kind") == "audio"
                            else "video/mp4")
            return ({
                "parse": 0, "jx": 0, "playUrl": "", "url": url,
                "flag": line["name"], "format": media_format,
                "artwork": self._best_image(article),
                "header": {"User-Agent": UA}
            })
        except Exception as exc:
            self.last_error = str(exc)
            return ({"parse": 0, "url": "", "msg": "播放地址获取失败：" + self.last_error})


# BieCuiLe Python Spider 加载器读取 Spider 类。
__all__ = ["Spider"]
