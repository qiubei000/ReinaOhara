#汤头条 FongMi 蜘蛛 v1.0.0（Kavi，2026-12-02）
import gzip
import html
import http.cookiejar
import json
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
import zlib

try:
    import requests
except Exception:
    requests = None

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

BRAND = "汤头条"
PLAY_FROM = "汤头条"
UA = "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
SITE = "https://www.ttt5.best"
RECT = 1.78
TIMEOUT = 8

CLASSES = [
    ("latest", "最新"),
    ("20", "国产自拍"),
    ("21", "制服丝袜"),
    ("22", "强奸乱伦"),
    ("23", "教师学生"),
    ("24", "素人系列"),
    ("25", "人妻熟女"),
    ("26", "日韩无码"),
    ("27", "日韩有码"),
    ("28", "中文字幕"),
    ("29", "欧美风情"),
    ("30", "经典伦理"),
    ("31", "卡通动漫"),
]
SORTS = [
    "new",
    "hot",
    "hot_month",
    "hot_week",
    "hot_day"
]

CARD_RE = re.compile(r'<a class="video-pic loading" data-original="([^"]+)" href="/(\d+)\.html" title="([^"]+)"[^>]*>[\s\S]*?<div class="subtitle text-time text-overflow">([^<]*)</div>')
TITLE_RE = re.compile(r'<title>(.*?) - 汤头条</title>', re.S)
CAT_RE = re.compile(r'<meta name="description" content="[^"]*_在线播放,([^,]+),')
RAWURL_RE = re.compile(r"const rawUrl = '([^']+)';")
RELATED_RE = re.compile(r'<a class="video-pic swiper-lazy" href="/(\d+)\.html" title="([^"]+)" data-background="([^"]+)"')
PAGE_RE = re.compile(r'/vodtype/(\d+)-(\d+)\.html')


def format_remarks(brand="汤头条", meta=""):
    clean_meta = str(meta or "").strip()
    clean_meta = re.sub(r"[\r\n\t]+", " ", clean_meta).strip()
    if clean_meta:
        return "%s | %s" % (brand, clean_meta)
    return brand


def clean_ep_name(name):
    return re.sub(r"[\$#]", "", str(name or "").strip())


def unpack_vod_id(vod_id):
    s = str(vod_id or "")
    for _ in range(3):
        d = urllib.parse.unquote(s)
        if d == s:
            break
        s = d
    if "@@" in s:
        base, packed = s.split("@@", 1)
        return base, urllib.parse.unquote(packed)
    return s, ""


def extract_vid(vod_id):
    base, poster = unpack_vod_id(vod_id)
    vid = base[4:] if base.startswith("vod/") else base
    if vid.isdigit():
        return vid, poster
    runs = re.findall(r"\d+", base)
    if runs:
        return max(runs, key=len), poster
    return "", poster


def pack_vod_id(vid, poster):
    if poster:
        return "vod/%s@@%s" % (vid, urllib.parse.quote(poster, safe=""))
    return "vod/%s" % vid


class Spider(BaseSpider):
    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self.siteUrl = SITE
        self.hosts = [SITE]
        self._host_idx = 0
        self.options = {}
        self._req_session = None
        self._opener = None

    def getName(self):
        return "汤头条"

    def init(self, extend=""):
        if extend:
            try:
                self.options = json.loads(extend)
            except Exception:
                self.options = {}
        return None

    def isVideoFormat(self, url):
        if not url:
            return False
        path = urllib.parse.urlsplit(url).path.lower()
        return any(path.endswith(ext) for ext in (".m3u8", ".mp4", ".m4a", ".mp3", ".flv", ".mkv", ".ts", ".mpd"))

    def manualVideoCheck(self):
        return False

    def destroy(self):
        self.options = {}

    def _get_host(self):
        if isinstance(self.options, dict):
            h = self.options.get("host") or self.options.get("siteUrl") or self.options.get("web_url") or self.options.get("request_url") or ""
            if h:
                return h.rstrip("/")
        return self.hosts[self._host_idx]

    def _session(self):
        if self._req_session is None:
            self._req_session = requests.Session()
        return self._req_session

    def _get_opener(self):
        if self._opener is None:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            jar = http.cookiejar.CookieJar()
            self._opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar), urllib.request.HTTPSHandler(context=ctx))
        return self._opener

    def _decode_body(self, raw, enc):
        if raw.startswith(b"\x1f\x8b") or enc == "gzip":
            raw = gzip.decompress(raw)
        elif enc == "deflate":
            try:
                raw = zlib.decompress(raw)
            except Exception:
                raw = zlib.decompress(raw, -zlib.MAX_WBITS)
        try:
            return raw.decode("utf-8")
        except Exception:
            return raw.decode("latin1", errors="ignore")

    def _fetch(self, url, referer=""):
        if not url:
            return {
                "code": 0,
                "text": "",
                "err": ""
            }
        if url.startswith("//"):
            url = "https:" + url
        headers = {
            "User-Agent": UA,
            "Referer": referer if referer else (self.siteUrl + "/"),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip, deflate",
            "Connection": "keep-alive"
        }
        last_err = ""
        if requests is not None:
            try:
                sess = self._session()
                r = sess.get(url, headers=headers, timeout=TIMEOUT)
                if r.status_code in (403, 451, 429):
                    h2 = dict(headers)
                    h2["Sec-Fetch-Site"] = "same-origin"
                    h2["Sec-Fetch-Mode"] = "cors"
                    h2["Sec-Fetch-Dest"] = "empty"
                    h2["Origin"] = self._get_host()
                    r2 = sess.get(url, headers=h2, timeout=TIMEOUT)
                    if r2.status_code not in (403, 451, 429):
                        r = r2
                try:
                    text = r.text
                except Exception:
                    text = r.content.decode("utf-8", errors="ignore")
                return {
                    "code": r.status_code,
                    "text": text,
                    "err": ""
                }
            except Exception as e:
                last_err = str(e)
        try:
            opener = self._get_opener()
            req = urllib.request.Request(url, headers=headers)
            resp = opener.open(req, timeout=TIMEOUT)
            code = resp.getcode()
            raw = resp.read()
            enc = resp.headers.get("Content-Encoding", "") or ""
            if isinstance(enc, list):
                enc = enc[0] if enc else ""
            text = self._decode_body(raw, enc)
            if code in (403, 451, 429):
                h2 = dict(headers)
                h2["Sec-Fetch-Site"] = "same-origin"
                h2["Sec-Fetch-Mode"] = "cors"
                h2["Sec-Fetch-Dest"] = "empty"
                h2["Origin"] = self._get_host()
                req2 = urllib.request.Request(url, headers=h2)
                resp2 = opener.open(req2, timeout=TIMEOUT)
                code = resp2.getcode()
                raw = resp2.read()
                enc = resp2.headers.get("Content-Encoding", "") or ""
                if isinstance(enc, list):
                    enc = enc[0] if enc else ""
                text = self._decode_body(raw, enc)
            return {
                "code": code,
                "text": text,
                "err": ""
            }
        except Exception as e:
            last_err = str(e)
        return {
            "code": -1,
            "text": "",
            "err": last_err
        }

    def _parse_cards(self, text, host):
        items = []
        seen = set()
        if not text:
            return items
        for poster, vid, title, date in CARD_RE.findall(text):
            if vid in seen:
                continue
            seen.add(vid)
            title = html.unescape(title).strip()
            poster = poster.strip()
            if poster and not poster.startswith("http"):
                poster = urllib.parse.urljoin(host, poster)
            date = date.strip()
            items.append({
                "vod_id": pack_vod_id(vid, poster),
                "vod_name": title,
                "vod_pic": poster,
                "vod_remarks": format_remarks(BRAND, date),
                "style": {
                    "type": "rect",
                    "ratio": RECT
                }
            })
        return items

    def _pagecount(self, text, tid, pg, has_cards):
        if not has_cards:
            return 1
        pages = []
        for m in PAGE_RE.finditer(text or ""):
            if not tid or m.group(1) == tid:
                pages.append(int(m.group(2)))
        for m in re.finditer(r'/page/(\d+)\.html', text or ""):
            pages.append(int(m.group(1)))
        if pages:
            return max(max(pages), pg)
        return pg + 1

    def homeContent(self, filter):
        result = {
            "class": [
                {
                    "type_id": tid,
                    "type_name": name
                }
                for tid, name in CLASSES
            ]
        }
        if filter:
            result["filters"] = {
                "latest": [
                    {
                        "key": "sort",
                        "name": "排序",
                        "init": "new",
                        "value": [
                            {
                                "n": "最新",
                                "v": "new"
                            },
                            {
                                "n": "最热",
                                "v": "hot"
                            },
                            {
                                "n": "月热",
                                "v": "hot_month"
                            },
                            {
                                "n": "周热",
                                "v": "hot_week"
                            },
                            {
                                "n": "日热",
                                "v": "hot_day"
                            }
                        ]
                    }
                ]
            }
        return result

    def homeVideoContent(self):
        host = self._get_host()
        res = self._fetch(host + "/label/new/page/1.html")
        items = self._parse_cards(res.get("text", ""), host) if res.get("code") == 200 else []
        return {"list": items}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            page = int(pg)
        except Exception:
            page = 1
        if page < 1:
            page = 1
        tid = urllib.parse.unquote(str(tid)).strip()
        host = self._get_host()
        if tid.isdigit():
            url = "%s/vodtype/%s-%s.html" % (host, tid, page)
        else:
            sort = "new"
            if isinstance(extend, dict):
                sort = extend.get("sort") or "new"
            if sort not in SORTS:
                sort = "new"
            if page <= 1:
                url = "%s/label/%s.html" % (host, sort)
            else:
                url = "%s/label/%s/page/%s.html" % (host, sort, page)
        res = self._fetch(url)
        text = res.get("text", "") if res.get("code") == 200 else ""
        items = self._parse_cards(text, host)
        pagecount = self._pagecount(text, tid if tid.isdigit() else "", page, bool(items))
        return {
            "list": items,
            "page": page,
            "pagecount": pagecount,
            "limit": 20,
            "total": pagecount * 72
        }

    def searchContent(self, key, quick, pg="1"):
        try:
            page = int(pg)
        except Exception:
            page = 1
        if page < 1:
            page = 1
        key = (key or "").strip()
        if not key:
            return {
                "list": [],
                "page": page,
                "pagecount": 1,
                "limit": 20,
                "total": 0
            }
        host = self._get_host()
        url = "%s/s/%s/page/%s.html" % (host, urllib.parse.quote(key, safe=""), page)
        res = self._fetch(url)
        text = res.get("text", "") if res.get("code") == 200 else ""
        items = self._parse_cards(text, host)
        pagecount = self._pagecount(text, "", page, bool(items))
        return {
            "list": items,
            "page": page,
            "pagecount": pagecount,
            "limit": 20,
            "total": pagecount * 72
        }

    def _detail(self, video_id):
        vid, poster = extract_vid(video_id)
        if not vid:
            return {
                "list": [],
                "msg": "找不到该影片"
            }
        host = self._get_host()
        url = "%s/%s.html" % (host, vid)
        res = self._fetch(url)
        text = res.get("text", "") if res.get("code") == 200 else ""
        if not text:
            return {
                "list": [],
                "msg": "找不到该影片"
            }
        title_m = TITLE_RE.search(text)
        title = html.unescape(title_m.group(1)).strip() if title_m else ""
        if not title:
            title = "视频 " + vid
        cat_m = CAT_RE.search(text)
        cat = cat_m.group(1).strip() if cat_m else ""
        m3u8_m = RAWURL_RE.search(text)
        m3u8 = m3u8_m.group(1).strip() if m3u8_m else ""
        related = []
        for rvid, rtitle, rpic in RELATED_RE.findall(text):
            rtitle = html.unescape(rtitle).strip()
            rpic = rpic.strip()
            if rpic and not rpic.startswith("http"):
                rpic = urllib.parse.urljoin(host, rpic)
            related.append((rvid, rtitle, rpic))
        if m3u8:
            episodes = ["正片$%s" % m3u8]
        else:
            episodes = []
        for rvid, rtitle, rpic in related:
            label = clean_ep_name(rtitle) or ("推荐" + rvid)
            episodes.append("%s$%s/%s.html@@@%s" % (label, host, rvid, rtitle))
        if not m3u8 and not related:
            return {
                "list": [],
                "msg": "找不到该影片"
            }
        if related:
            rel_names = "、".join([r[1] for r in related[:6]])
        else:
            rel_names = ""
        content_lines = [
            "标题：" + title,
            "分类：" + cat if cat else "分类：",
            "片源：" + PLAY_FROM,
            "编号：" + vid,
            "相关推荐：" + rel_names if rel_names else "相关推荐："
        ]
        vod = {
            "vod_id": pack_vod_id(vid, poster),
            "vod_name": title,
            "vod_pic": poster,
            "vod_bg": poster,
            "vod_background": poster,
            "vod_banner": poster,
            "vod_remarks": format_remarks(BRAND, cat),
            "vod_content": "\n".join(content_lines),
            "vod_play_from": PLAY_FROM,
            "vod_play_url": "#".join(episodes)
        }
        return {"list": [vod]}

    def detailContent(self, ids):
        if not ids:
            return {"list": []}
        try:
            responses = [self._detail(video_id) for video_id in ids]
        except Exception as e:
            return {
                "list": [],
                "msg": str(e)
            }
        for response in responses:
            if not response.get("list"):
                return {
                    "list": [],
                    "msg": "找不到该影片"
                }
        merged = []
        for response in responses:
            for item in response["list"]:
                merged.append(item)
        return {"list": merged}

    def playerContent(self, flag, id, vipFlags):
        if not isinstance(vipFlags, list):
            vipFlags = []
        raw = str(id or "").strip()
        if not raw:
            return {
                "parse": 0,
                "msg": "缺少播放标识"
            }
        raw = urllib.parse.unquote(raw)
        if "@@@" in raw:
            detail_url = raw.split("@@@", 1)[0].strip()
            host = self._get_host()
            res = self._fetch(detail_url, referer=host + "/")
            text = res.get("text", "") if res.get("code") == 200 else ""
            m = RAWURL_RE.search(text) if text else None
            if not m:
                return {
                    "parse": 0,
                    "msg": "未找到播放地址"
                }
            raw = m.group(1).strip()
        if raw.startswith("http") and ".m3u8" in raw.lower():
            headers = {
                "User-Agent": UA,
                "Referer": self._get_host() + "/"
            }
            return {
                "parse": 0,
                "playUrl": "",
                "url": raw,
                "header": headers
            }
        return {
            "parse": 0,
            "msg": "未找到播放地址"
        }

    def action(self, action):
        return {"msg": "ok"}

    def liveContent(self, url=""):
        return ""

    def proxy(self, params):
        return [
            404,
            "text/plain; charset=utf-8",
            "Proxy not configured",
            {}
        ]
