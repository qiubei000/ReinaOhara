#Hanime1 FongMi 蜘蛛 v1.0.1（Kavi，2026-12-02）

import gzip
import html.parser
import http.cookiejar
import json
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request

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

_UA = "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
_SITE_NAME = "Hanime1"
_DEFAULT_HOST = "https://www.hanime101.com"
_MIRROR_HOSTS = [
    "https://www.hanime101.com",
    "https://hanime1.com",
    "https://hanime1.me",
    "https://www.hanime1.me",
]
_TIMEOUT_MS = 8000
_FAILOVER_CODES = (0, 403, 404, 451, 500, 502, 503)
_LINE_NAMES = [
    "Hanime1",
    "Hanime1·720P",
    "Hanime1·480P",
]
_RESOLUTIONS = [
    "1080p",
    "720p",
    "480p",
]
_CATEGORIES = [
    {"type_id": "裏番", "type_name": "里番"},
    {"type_id": "泡麵番", "type_name": "泡面番"},
    {"type_id": "Motion Anime", "type_name": "Motion Anime"},
    {"type_id": "3DCG", "type_name": "3DCG"},
    {"type_id": "2.5D", "type_name": "2.5D"},
    {"type_id": "2D動畫", "type_name": "2D动画"},
    {"type_id": "AI生成", "type_name": "AI生成"},
    {"type_id": "MMD", "type_name": "MMD"},
    {"type_id": "Cosplay", "type_name": "Cosplay"},
    {"type_id": "新番預告", "type_name": "新番预告"},
]
_SORTS = [
    "最新上市",
    "最新上傳",
    "本日排行",
    "本週排行",
    "本月排行",
    "讚好比例",
    "時長最長",
    "他們在看",
]
_DURATIONS = [
    "",
    "1 分鐘 +",
    "5 分鐘 +",
    "10 分鐘 +",
    "20 分鐘 +",
    "30 分鐘 +",
    "60 分鐘 +",
    "0 - 10 分鐘",
    "0 - 20 分鐘",
]


class _AnchorParser(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.cards = []
        self._stack = []
        self._cur = None
        self._field = ""
        self._buf = []

    def _in_playlist(self):
        for item in self._stack:
            if item[1].get("id") == "playlist-scroll":
                return True
        return False

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if tag not in ("img", "br", "hr", "meta", "link", "input", "source"):
            self._stack.append((tag, d))
        if tag == "a":
            href = d.get("href") or ""
            m = re.search(r"watch\?v=(\d+)", href)
            if m and self._cur is None:
                self._cur = {
                    "vid": m.group(1),
                    "href": href,
                    "title": (d.get("title") or "").strip(),
                    "pic": "",
                    "duration": "",
                    "in_playlist": self._in_playlist(),
                }
        if self._cur is not None:
            if tag == "img" and not self._cur["pic"]:
                src = (d.get("src") or d.get("data-src") or "").strip()
                if src.startswith("//"):
                    src = "https:" + src
                if src:
                    self._cur["pic"] = src
            if tag == "div" and not self._field:
                cls = d.get("class") or ""
                if "title" in cls:
                    self._field = "title"
                    self._buf = []
                elif "duration" in cls:
                    self._field = "duration"
                    self._buf = []

    def handle_data(self, data):
        if self._field:
            self._buf.append(data)

    def handle_endtag(self, tag):
        if tag == "div" and self._field:
            val = re.sub(r"\s+", " ", "".join(self._buf)).strip()
            if self._cur is not None and val:
                if self._field == "title" and not self._cur["title"]:
                    self._cur["title"] = val
                elif self._field == "duration" and not self._cur["duration"]:
                    self._cur["duration"] = val
            self._field = ""
            self._buf = []
        if tag == "a" and self._cur is not None:
            if self._cur["title"]:
                self.cards.append(self._cur)
            self._cur = None
        if self._stack:
            if self._stack[-1][0] == tag:
                self._stack.pop()
            else:
                for i in range(len(self._stack) - 1, -1, -1):
                    if self._stack[i][0] == tag:
                        del self._stack[i]
                        break


class Spider(BaseSpider):
    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self.siteUrl = _DEFAULT_HOST
        self._ua = _UA
        self._sess = None
        self._opener = None
        self._host_idx = 0

    def getName(self):
        return _SITE_NAME

    def init(self, extend=""):
        opts = {}
        if isinstance(extend, dict):
            opts = extend
        elif isinstance(extend, str) and extend.strip():
            try:
                parsed = json.loads(extend)
                if isinstance(parsed, dict):
                    opts = parsed
            except Exception:
                opts = {}
        host = opts.get("host")
        if isinstance(host, str) and host.strip().startswith("http"):
            host = host.strip().rstrip("/")
            self.siteUrl = host
            for i, h in enumerate(_MIRROR_HOSTS):
                if h.rstrip("/") == host:
                    self._host_idx = i
                    break
        return None

    def _session(self):
        if self._sess is None:
            s = requests.Session()
            s.headers.update({"User-Agent": self._ua})
            self._sess = s
        return self._sess

    def _opener(self):
        if self._opener is None:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            jar = http.cookiejar.CookieJar()
            self._opener = urllib.request.build_opener(
                urllib.request.HTTPCookieProcessor(jar),
                urllib.request.HTTPSHandler(context=ctx))
        return self._opener

    def _request(self, url, referer="", extra_headers=None, timeout=8):
        headers = {
            "User-Agent": self._ua,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip",
            "Referer": referer or (self.siteUrl + "/enter"),
        }
        if extra_headers:
            headers.update(extra_headers)
        if requests is not None:
            try:
                r = self._session().get(url, headers=headers, timeout=timeout)
                return {"code": r.status_code, "content": r.content, "headers": dict(r.headers)}
            except Exception:
                pass
        try:
            req = urllib.request.Request(url, headers=headers)
            with self._opener().open(req, timeout=timeout) as resp:
                raw = resp.read()
                if resp.headers.get("Content-Encoding", "").lower() == "gzip":
                    try:
                        raw = gzip.decompress(raw)
                    except Exception:
                        pass
                return {"code": resp.getcode(), "content": raw, "headers": dict(resp.headers)}
        except urllib.error.HTTPError as e:
            try:
                raw = e.read()
            except Exception:
                raw = b""
            if e.headers and e.headers.get("Content-Encoding", "").lower() == "gzip":
                try:
                    raw = gzip.decompress(raw)
                except Exception:
                    pass
            return {"code": e.code, "content": raw, "headers": dict(e.headers) if e.headers else {}}
        except Exception:
            return {"code": 0, "content": b"", "headers": {}}

    def _decompress(self, raw, headers):
        if not raw:
            return raw
        if raw[:2] == b"\x1f\x8b":
            try:
                return gzip.decompress(raw)
            except Exception:
                return raw
        enc = ""
        if isinstance(headers, dict):
            for key, value in headers.items():
                if key.lower() == "content-encoding":
                    enc = str(value).lower()
                    break
        if "deflate" in enc:
            try:
                import zlib
                return zlib.decompress(raw)
            except Exception:
                pass
            try:
                import zlib
                return zlib.decompress(raw, -zlib.MAX_WBITS)
            except Exception:
                return raw
        return raw

    def _swap_host(self, url):
        try:
            parts = urllib.parse.urlparse(url)
            hosts = [urllib.parse.urlparse(h).netloc for h in _MIRROR_HOSTS]
            if parts.netloc not in hosts:
                return ""
            cur = hosts.index(parts.netloc)
            nxt = (cur + 1) % len(hosts)
            self._host_idx = nxt
            self.siteUrl = _MIRROR_HOSTS[nxt]
            base = urllib.parse.urlparse(self.siteUrl)
            return urllib.parse.urlunparse(
                (
                    base.scheme or "https",
                    base.netloc,
                    parts.path,
                    parts.params,
                    parts.query,
                    parts.fragment,
                )
            )
        except Exception:
            return ""

    def _fetch(self, url, referer="", failover=True, attempts=2, timeout_ms=_TIMEOUT_MS):
        timeout = timeout_ms / 1000.0
        extra = None
        tried_fetch_headers = False
        swapped = 0
        last = {"code": 0, "text": "", "err": "no attempt", "content": b""}
        for attempt in range(attempts + 2):
            try:
                res = self._request(url, referer, extra, timeout)
            except Exception as err:
                last = {"code": 0, "text": "", "err": str(err), "content": b""}
                if failover and attempt == 0:
                    new_url = self._swap_host(url)
                    if new_url and new_url != url:
                        url = new_url
                        continue
                return last
            code = int(res.get("code", 0) or 0)
            raw = res.get("content", b"") or b""
            if isinstance(raw, str):
                raw = raw.encode("utf-8")
            raw = self._decompress(raw, res.get("headers", {}))
            try:
                text = raw.decode("utf-8", "ignore")
            except Exception:
                text = ""
            last = {"code": code, "text": text, "err": "", "content": raw}
            if 200 <= code < 300:
                return last
            if code == 403 and not tried_fetch_headers:
                tried_fetch_headers = True
                extra = {"Sec-Fetch-Site": "same-origin"}
                continue
            if failover and code in _FAILOVER_CODES and swapped < len(_MIRROR_HOSTS) - 1:
                new_url = self._swap_host(url)
                if new_url and new_url != url:
                    url = new_url
                    swapped += 1
                    extra = None
                    continue
            return last
        return last

    def _clean_text(self, text):
        if not text:
            return ""
        text = re.sub(r"\s+", " ", str(text))
        return text.strip()

    def _clean_episode_name(self, name):
        name = self._clean_text(name)
        name = name.replace("$", "").replace("#", "")
        return name.strip()

    def _clean_name(self, name):
        name = self._clean_text(name)
        name = re.sub(r"\s+-\s+[A-Za-z0-9.-]+\.[A-Za-z]{2,}$", "", name)
        return name.strip()

    def _escape_html(self, text):
        text = str(text or "")
        text = text.replace("&", "&amp;")
        text = text.replace("<", "&lt;")
        text = text.replace(">", "&gt;")
        return text

    def _mime_of(self, raw):
        if raw[:3] == b"\xff\xd8\xff":
            return "image/jpeg"
        if raw[:8] == b"\x89PNG\r\n\x1a\n":
            return "image/png"
        if raw[:6] in (b"GIF87a", b"GIF89a"):
            return "image/gif"
        if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
            return "image/webp"
        return ""

    def _pic_ratio(self, pic):
        if "/image/cover/" in pic:
            return 0.68
        if "/image/thumbnail/" in pic:
            return 1.78
        return None

    def _filters_for_category(self):
        sort_filter = {
            "key": "sort",
            "name": "排序",
            "value": [
                {"n": s, "v": s}
                for s in _SORTS
            ],
        }
        duration_filter = {
            "key": "duration",
            "name": "时长",
            "value": [
                {"n": ("全部" if d == "" else d), "v": d}
                for d in _DURATIONS
            ],
        }
        return [sort_filter, duration_filter]

    def homeContent(self, filter):
        classes = [
            {"type_id": c["type_id"], "type_name": c["type_name"]}
            for c in _CATEGORIES
        ]
        filters = {}
        if filter:
            for c in _CATEGORIES:
                filters[c["type_id"]] = self._filters_for_category()
        return {"class": classes, "filters": filters}

    def homeVideoContent(self):
        url = self.siteUrl + "/search?" + urllib.parse.urlencode({"genre": "裏番", "page": "1"})
        resp = self._fetch(url)
        text = resp.get("text", "") or ""
        return {"list": self._parse_cards(text)}

    def _to_page(self, pg):
        try:
            page = int(pg)
        except Exception:
            page = 1
        if page < 1:
            page = 1
        return page

    def _extend_filters(self, extend):
        sort = ""
        duration = ""
        data = {}
        if isinstance(extend, dict):
            data = extend
        elif isinstance(extend, str) and extend.strip():
            try:
                data = json.loads(extend)
            except Exception:
                data = {}
        if isinstance(data, dict):
            sort = str(data.get("sort", "") or "")
            duration = str(data.get("duration", "") or "")
        return sort, duration

    def categoryContent(self, tid, pg, filter, extend):
        page = self._to_page(pg)
        sort, duration = self._extend_filters(extend)
        params = {"genre": tid, "page": str(page)}
        if sort:
            params["sort"] = sort
        if duration:
            params["duration"] = duration
        url = self.siteUrl + "/search?" + urllib.parse.urlencode(params)
        resp = self._fetch(url)
        text = resp.get("text", "") or ""
        cards = self._parse_cards(text)
        return self._page_result(cards, page, text)

    def searchContent(self, key, quick, pg="1"):
        page = self._to_page(pg)
        params = {"query": key, "page": str(page)}
        url = self.siteUrl + "/search?" + urllib.parse.urlencode(params)
        resp = self._fetch(url)
        text = resp.get("text", "") or ""
        cards = self._parse_cards(text)
        return self._page_result(cards, page, text)

    def _parse_cards(self, text):
        cards = []
        if not text:
            return cards
        parser = _AnchorParser()
        try:
            parser.feed(text)
            parser.close()
        except Exception:
            return cards
        seen = set()
        for item in parser.cards:
            vid = item["vid"]
            if vid in seen:
                continue
            seen.add(vid)
            title = self._clean_text(item["title"])
            if not title:
                continue
            pic = (item["pic"] or "").strip()
            if pic.startswith("//"):
                pic = "https:" + pic
            elif pic.startswith("/"):
                pic = self.siteUrl + pic
            remarks = "Hanime1"
            if item["duration"]:
                remarks = "Hanime1 | " + item["duration"]
            card = {
                "vod_id": vid,
                "vod_name": title,
                "vod_pic": pic,
                "vod_remarks": remarks,
                "vod_year": "2026",
            }
            ratio = self._pic_ratio(pic)
            if ratio:
                card["style"] = {"type": "rect", "ratio": ratio}
            cards.append(card)
        return cards

    def _page_result(self, cards, page, text):
        if not cards:
            return {
                "list": [],
                "page": page,
                "pagecount": 1,
                "limit": 20,
                "total": 0,
            }
        pages = [int(n) for n in re.findall(r"page=(\d+)", text or "")]
        if pages:
            pagecount = max(pages)
        elif len(cards) >= 12:
            pagecount = page + 1
        else:
            pagecount = page
        if pagecount < page:
            pagecount = page
        return {
            "list": cards,
            "page": page,
            "pagecount": pagecount,
            "limit": len(cards),
            "total": len(cards),
        }

    def detailContent(self, ids):
        if not ids:
            return {"list": []}
        try:
            items = []
            for vid in ids:
                items.append(self._detail(str(vid)))
        except Exception as err:
            return {"list": [], "msg": str(err)}
        return {"list": items}

    def _og_text(self, text, prop):
        m = re.search(r'<meta[^>]+property="' + re.escape(prop) + r'"[^>]+content="([^"]*)"', text, re.I)
        if m:
            return m.group(1).strip()
        m = re.search(r'<meta[^>]+content="([^"]*)"[^>]+property="' + re.escape(prop) + r'"', text, re.I)
        if m:
            return m.group(1).strip()
        return ""

    def _vod_content(self, name, desc, related, vid):
        lines = [
            "当前主站：" + self.siteUrl,
            "━" * 28,
        ]
        desc = (desc or "").strip()
        if desc:
            lines.append(self._escape_html(desc))
        else:
            lines.append(self._escape_html(name))
            lines.append("分类：动漫")
            lines.append("片源：" + self.siteUrl)
            lines.append("编号：" + vid)
            if related:
                top = [r["name"] for r in related[:6]]
                lines.append("相关推荐：" + "、".join(top))
        return "\n".join(lines)

    def _ep_no(self, title):
        m = re.search(r"(?:第)?(\d+)\s*[話话集]?$", title or "")
        if m:
            try:
                return int(m.group(1))
            except Exception:
                return None
        return None

    def _playlist_episodes(self, text):
        eps = []
        seen = set()
        for m in re.finditer(
            r'data-href="https?://[^"]*watch\?v=(\d+)"', text
        ):
            vid = m.group(1)
            if vid in seen:
                continue
            seen.add(vid)
            seg = text[m.start():m.start() + 3000]
            tm = re.search(
                r'<h4 class="video-title">\s*<a[^>]*>(.*?)</a>',
                seg,
                re.S,
            )
            title = ""
            if tm:
                title = self._clean_episode_name(
                    re.sub(r"<[^>]+>", "", tm.group(1))
                )
            if title:
                eps.append({"id": vid, "name": title})
        return eps

    def _episodes(self, name, vid, playlist):
        main_name = self._clean_episode_name(name)
        if not main_name:
            main_name = "正片"
        eps = []
        seen = set()
        for item in playlist or []:
            if not item.get("id") or not item.get("name"):
                continue
            if item["id"] in seen:
                continue
            seen.add(item["id"])
            eps.append({"id": item["id"], "name": item["name"]})
        if vid not in seen:
            eps.append({"id": vid, "name": main_name})
        eps.sort(
            key=lambda e: (
                self._ep_no(e["name"]) is None,
                self._ep_no(e["name"]) or 0,
            )
        )
        lines = []
        for res in _RESOLUTIONS:
            parts = [
                e["name"] + "$" + "/watch?v=" + e["id"] + "@" + res
                for e in eps
            ]
            lines.append("#".join(parts))
        return "$$$".join(lines)

    def _detail(self, vid):
        url = self.siteUrl + "/watch?v=" + vid
        resp = self._fetch(url)
        if resp.get("code", 0) != 200:
            raise RuntimeError(
                "详情页 HTTP " + str(resp.get("code", 0))
            )
        text = resp.get("text", "") or ""
        if not text:
            raise RuntimeError("详情页为空")
        name = self._og_text(text, "og:title")
        if not name:
            m = re.search(r"<title>(.*?)</title>", text, re.S | re.I)
            if m:
                name = self._clean_text(re.sub(r"<[^>]+>", "", m.group(1)))
        if not name:
            raise RuntimeError("详情页无标题")
        name = self._clean_name(name)
        if not name:
            raise RuntimeError("详情页无标题")
        pic_url = self._og_text(text, "og:image")
        desc = self._og_text(text, "og:description")
        parser = _AnchorParser()
        try:
            parser.feed(text)
            parser.close()
        except Exception:
            parser = None
        related = []
        duration = ""
        if parser is not None:
            seen = set()
            for item in parser.cards:
                if item["vid"] == vid:
                    if item["in_playlist"] and not duration and item["duration"]:
                        duration = item["duration"]
                    continue
                if item["in_playlist"]:
                    continue
                if item["vid"] in seen:
                    continue
                title = self._clean_episode_name(item["title"])
                if not title:
                    continue
                seen.add(item["vid"])
                related.append({"id": item["vid"], "name": title})
                if len(related) >= 39:
                    break
        remarks = "Hanime1"
        if duration:
            remarks = "Hanime1 | " + duration
        content = self._vod_content(name, desc, related, vid)
        pic = pic_url if pic_url else ""
        playlist = self._playlist_episodes(text)
        vod = {
            "vod_id": vid,
            "vod_name": name,
            "vod_pic": pic,
            "vod_type": "动漫",
            "vod_year": "2026",
            "vod_area": "日本",
            "vod_remarks": remarks,
            "vod_actor": "",
            "vod_director": "",
            "vod_content": content,
            "vod_play_from": "$$$".join(_LINE_NAMES),
            "vod_play_url": self._episodes(name, vid, playlist),
            "vod_bg": pic,
            "vod_background": pic,
            "vod_banner": pic,
        }
        ratio = self._pic_ratio(pic_url)
        if ratio:
            vod["style"] = {"type": "rect", "ratio": ratio}
        return vod

    def _page_sources(self, text):
        sources = []
        seen = set()
        for match in re.finditer(
            r'<source[^>]*src=["\']([^"\']+)["\']', text, re.I
        ):
            src = match.group(1).strip()
            if not src or src in seen:
                continue
            seen.add(src)
            res = ""
            res_match = re.search(r"-(1080p|720p|480p)\.mp4", src, re.I)
            if res_match:
                res = res_match.group(1).lower()
            sources.append({"res": res, "url": src})
        if not sources:
            for match in re.finditer(
                r'"(https?://[^"\']+\.mp4[^"\']*)"', text, re.I
            ):
                src = match.group(1)
                if src not in seen:
                    seen.add(src)
                    sources.append({"res": "", "url": src})
        return sources

    def _pick_source(self, sources, res):
        order = [res, "1080p", "720p", "480p"]
        for want in order:
            for item in sources:
                if item.get("res", "") == want:
                    return item.get("url", "")
        if sources:
            return sources[0].get("url", "")
        return ""

    def playerContent(self, flag, id, vipFlags):
        raw = str(id or "").strip()
        target = raw
        res = "1080p"
        if "@" in raw:
            target, res = raw.rsplit("@", 1)
            target = target.strip()
            res = res.strip().lower()
        if res not in _RESOLUTIONS:
            res = "1080p"
        if target.startswith("http") and self.isVideoFormat(target):
            headers = {
                "User-Agent": self._ua,
                "Referer": self.siteUrl + "/",
                "Origin": self.siteUrl,
            }
            return {"parse": 0, "url": target, "header": headers}
        vid = ""
        match = re.search(r"v=(\d+)", target)
        if match:
            vid = match.group(1)
        elif re.match(r"^\d+$", target):
            vid = target
        if not vid:
            return {"parse": 0, "msg": "无效的播放 ID"}
        watch_url = self.siteUrl + "/watch?v=" + vid
        resp = self._fetch(watch_url)
        if resp.get("code", 0) != 200:
            return {"parse": 0, "msg": "播放页请求失败"}
        text = resp.get("text", "") or ""
        sources = self._page_sources(text)
        if not sources:
            return {"parse": 0, "msg": "未找到可播放地址"}
        play_url = self._pick_source(sources, res)
        if not play_url:
            return {"parse": 0, "msg": "未找到可播放地址"}
        headers = {
            "User-Agent": self._ua,
            "Referer": watch_url,
            "Origin": self.siteUrl,
        }
        return {"parse": 0, "url": play_url, "header": headers}

    def proxy(self, params):
        if not isinstance(params, dict):
            params = {}
        url = str(params.get("url", "") or "").strip()
        if not url.startswith("http"):
            return [400, "text/plain", b"bad url"]
        res = self._request(url, self.siteUrl + "/")
        code = int(res.get("code", 0) or 0)
        if not 200 <= code < 300:
            return [502, "text/plain", b"proxy upstream error"]
        raw = res.get("content", b"") or b""
        if isinstance(raw, str):
            raw = raw.encode("utf-8")
        if len(raw) > 20 * 1024 * 1024:
            return [502, "text/plain", b"body over 20MiB"]
        mime = self._mime_of(raw)
        if mime:
            return [200, mime, raw]
        return [404, "text/plain", b"bad image magic"]

    def liveContent(self, url=""):
        return {"list": []}

    def action(self, action):
        return {"msg": "不支持此操作"}

    def destroy(self):
        return None

    def manualVideoCheck(self):
        return False

    def isVideoFormat(self, url):
        if not url:
            return False
        return bool(
            re.search(
                r"\.(mp4|m3u8|mov|mkv|flv|ts|webm|avi)([?#]|$)",
                str(url),
                re.I,
            )
        )
