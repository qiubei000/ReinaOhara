#易听书 FongMi 蜘蛛 v1.0.0（Kavi，2026-12-02）

import base64
import gzip
import http.cookiejar
import json
import re
import ssl
import time
import urllib.error
import urllib.request
from urllib.parse import quote
from urllib.parse import unquote

import requests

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

DEFAULT_HOST = "https://www.yitingshu.com"
HOSTS = [
    "https://www.yitingshu.com",
    "https://yitingshu.com",
]
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
CLASSES = [
    ("1", "言情"),
    ("2", "武侠"),
    ("3", "悬疑"),
    ("4", "历史"),
    ("5", "军事"),
    ("6", "评书"),
    ("7", "相声小品"),
    ("9", "商业财经"),
]
MAX_EP = 5000
PAGE_SIZE = 30
SEARCH_SIZE = 30
TIMEOUT_MS = 8000
CALL_TIMEOUT_MS = 25000
POSTER_RATIO = 1.0
LINE_NAME = "易听书网"
REL_LINE_NAME = "相关推荐"
DELETED_MARK = "该内容已被删除或者隐藏"
PLAYLIST_MARK = "stui-content__playlist"
AUDIO_EXT_RE = re.compile(r"\.(mp3|m4a|aac|ogg|m3u8)(\?|#|$)", re.I)
MEDIA_SUFFIXES = (
    ".m3u8",
    ".mp4",
    ".flv",
    ".ts",
    ".mkv",
    ".webm",
    ".mov",
    ".mpd",
    ".mp3",
    ".m4a",
    ".aac",
    ".ogg",
    ".flac",
    ".wav",
)


def _enc(s):
    return quote(str(s if s is not None else ""), safe="-_.!~*'()")


def _text(s):
    t = str(s or "")
    t = re.sub(r"<[^>]*>", "", t)
    t = t.replace("&nbsp;", " ")
    t = t.replace("&amp;", "&")
    t = t.replace("&lt;", "<")
    t = t.replace("&gt;", ">")
    t = t.replace("&quot;", '"')
    t = re.sub(r"&#39;|&apos;", "'", t)

    def _num(m):
        try:
            return chr(int(m.group(1)))
        except Exception:
            return m.group(0)

    t = re.sub(r"&#(\d+);", _num, t)
    t = re.sub(r"\s+", " ", t)
    return t.strip()


def _clean_name(s):
    return re.sub(r"\s+", " ", str(s or "").replace("#", " ").replace("$", " ")).strip()


FIELD_LABEL_RE = re.compile(r"\s*(?:作者|主播|演播|主演|导演|类型|地区|状态|更新|年代|语言|播放)\s*[:：]")


def _field_value(v):
    return FIELD_LABEL_RE.split(str(v or ""))[0].strip()


def _unescape_js(s):
    t = re.sub(r"%u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), str(s or ""))
    t = re.sub(r"%([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), t)
    return t


def _b64_decode_text(s):
    clean = re.sub(r"[^A-Za-z0-9+/=]", "", str(s or ""))
    if not clean:
        return ""
    clean += "=" * (-len(clean) % 4)
    try:
        return base64.b64decode(clean).decode("utf-8", "replace")
    except Exception:
        return ""


def _to_page(pg):
    try:
        p = int(pg)
    except Exception:
        p = 1
    return p if p > 0 else 1


def _page_form(page, cards, limit):
    n = len(cards)
    if n == 0:
        return {
            "page": page,
            "pagecount": 1,
            "limit": limit,
            "total": 0,
            "list": [],
        }
    total = (page - 1) * limit + n
    pagecount = page + 1 if n >= limit else page
    return {
        "page": page,
        "pagecount": pagecount,
        "limit": limit,
        "total": total,
        "list": cards,
    }


def _is_known_media(url):
    path = str(url or "").split("?")[0].split("#")[0].lower()
    if path.endswith("/"):
        path = path[:-1]
    for suffix in MEDIA_SUFFIXES:
        if path.endswith(suffix):
            return True
    return False


class Spider(BaseSpider):
    def __init__(self):
        self.custom = ""
        self.base_cached = ""
        self.base_exp = 0.0
        self.book_cache = {}
        self._req_session = None
        self._url_opener = None
        try:
            super().__init__()
        except Exception:
            pass

    def getName(self):
        return "易听书"

    def init(self, extend=""):
        host = ""
        ext = extend
        if isinstance(ext, str) and ext.strip():
            s = ext.strip()
            if s.startswith("{"):
                try:
                    d = json.loads(s)
                    if isinstance(d, dict):
                        host = str(d.get("host") or "").strip()
                except Exception:
                    host = ""
            elif s.startswith("http"):
                host = s
        if host and host.startswith("http"):
            self.custom = host.rstrip("/")
        return None

    def _display_host(self):
        return self.custom if self.custom else DEFAULT_HOST

    def _headers(self, base):
        return {
            "User-Agent": UA,
            "Referer": base + "/",
            "Accept-Language": "zh-CN,zh;q=0.9",
        }

    def _session(self):
        if self._req_session is None:
            self._req_session = requests.Session()
        return self._req_session

    def _get_opener(self):
        if self._url_opener is None:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            jar = http.cookiejar.CookieJar()
            self._url_opener = urllib.request.build_opener(
                urllib.request.ProxyHandler(),
                urllib.request.HTTPCookieProcessor(jar),
                urllib.request.HTTPSHandler(context=ctx)
            )
        return self._url_opener

    def _to_text(self, raw, enc=""):
        if isinstance(raw, str):
            return raw
        if not raw:
            return ""
        if raw[:2] == b"\x1f\x8b" or (isinstance(enc, str) and enc.strip().lower() == "gzip"):
            try:
                raw = gzip.decompress(raw)
            except Exception:
                pass
        return raw.decode("utf-8", "replace")

    def _net_text(self, url, options):
        net = getattr(self, "net", None)
        if net is None or not hasattr(net, "req"):
            raise ValueError("网络失败")
        resp = net.req(url, options)
        if not isinstance(resp, dict) or resp.get("error"):
            raise ValueError("网络无响应")
        code = resp.get("code")
        if not isinstance(code, int):
            raise ValueError("网络无响应")
        if code < 200 or code >= 300:
            raise ValueError("HTTP " + str(code))
        content = resp.get("content")
        enc = ""
        headers = resp.get("headers") or {}
        if isinstance(headers, dict):
            enc = str(headers.get("Content-Encoding") or headers.get("content-encoding") or "")
        text = self._to_text(content, enc)
        if not text:
            raise ValueError("页面为空")
        return text

    def _req_text(self, url, options):
        headers = dict(options.get("headers") or {})
        try:
            resp = self._session().get(url, headers=headers, timeout=TIMEOUT_MS / 1000)
        except Exception as e:
            raise ValueError(str(e) or "网络失败")
        if resp.status_code == 403:
            h2 = dict(headers)
            h2["Sec-Fetch-Site"] = "same-origin"
            h2["Origin"] = "/".join(url.split("/")[:3])
            h2["Sec-Fetch-Dest"] = "document"
            h2["Sec-Fetch-Mode"] = "navigate"
            try:
                resp = self._session().get(url, headers=h2, timeout=TIMEOUT_MS / 1000)
            except Exception as e:
                raise ValueError(str(e) or "网络失败")
        if resp.status_code < 200 or resp.status_code >= 300:
            raise ValueError("HTTP " + str(resp.status_code))
        text = resp.text
        if not text:
            raise ValueError("页面为空")
        return text

    def _url_text(self, url, options):
        headers = dict(options.get("headers") or {})
        headers["Accept-Encoding"] = "gzip"
        req = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with self._get_opener().open(req, timeout=TIMEOUT_MS / 1000) as resp:
                raw = resp.read()
                enc = resp.headers.get("Content-Encoding") or ""
                text = self._to_text(raw, enc)
        except urllib.error.HTTPError as e:
            raise ValueError("HTTP " + str(e.code))
        except Exception as e:
            raise ValueError(str(e) or "网络失败")
        if not text:
            raise ValueError("页面为空")
        return text

    def _get_raw(self, base, path):
        url = base + path
        options = {
            "headers": self._headers(base),
            "timeout": TIMEOUT_MS,
            "callTimeout": CALL_TIMEOUT_MS,
            "buffer": 3,
        }
        last = "网络失败"
        for _ in range(2):
            for fn in (self._net_text, self._req_text, self._url_text):
                try:
                    return fn(url, options)
                except Exception as e:
                    last = str(e) or "网络失败"
                    continue
            if last.startswith("HTTP 429") or last.startswith("HTTP 5"):
                continue
            break
        raise ValueError(last)

    def _base(self):

        if self.custom:
            return self.custom
        now = time.time()
        if self.base_cached and self.base_cached in HOSTS and now < self.base_exp:
            return self.base_cached
        return HOSTS[0]

    def _host_order(self):
        first = self._base()
        order = [first]
        for h in HOSTS:
            if h not in order:
                order.append(h)
        return order

    def _get(self, path):
        if self.custom:
            return self.custom, self._get_raw(self.custom, path)
        last = None
        for h in self._host_order():
            try:
                html = self._get_raw(h, path)
                self.base_cached = h
                self.base_exp = time.time() + 3600
                return h, html
            except Exception as e:
                last = e
                if self.base_cached == h:
                    self.base_cached = ""
                    self.base_exp = 0.0
        raise last if last else ValueError("网络失败")

    def _abs(self, base, url):
        u = str(url or "").strip()
        if not u:
            return ""
        if re.match(r"https?://", u, re.I):
            return u
        if u.startswith("//"):
            return "https:" + u
        if u.startswith("/"):
            return base + u
        return base + "/" + u

    def _path_of(self, base, url):
        u = str(url or "").strip()
        if not u:
            return ""
        if u.startswith(base):
            u = u[len(base):]
        elif re.match(r"https?://[^/]+", u, re.I):
            u = re.sub(r"^https?://[^/]+", "", u, flags=re.I)
        if not u.startswith("/"):
            u = "/" + u
        return u

    def _item_from_block(self, b):
        hm = re.search(r"/tingshu/(\d+)\.html", b)
        if not hm:
            return None
        bid = hm.group(1)
        title = ""
        h4 = re.search(r"<h4[^>]*>[\s\S]*?<a[^>]*>([\s\S]*?)</a>", b)
        if h4:
            title = _text(h4.group(1))
        if not title:
            tm = re.search(r'class="[^"]*stui-vodlist__thumb[^"]*"[^>]*title="([^"]+)"', b) or re.search(r'title="([^"]+)"[^>]*href="[^"]*/tingshu/\d+\.html', b)
            if tm:
                title = _text(tm.group(1))
        pic = ""
        pm = re.search(r'data-original="([^"]+)"', b) or re.search(r'<img[^>]+src="([^"]+)"', b)
        if pm:
            pic = pm.group(1)
        note = ""
        nm = re.search(r'class="[^"]*pic-text[^"]*"[^>]*>([\s\S]*?)</', b)
        if nm:
            note = _text(nm.group(1))
        if not note:
            am = re.search(r'class="[^"]*text-muted[^"]*"[^>]*>([\s\S]*?)</p>', b)
            if am:
                note = _text(am.group(1))
        return {
            "bid": bid,
            "title": title,
            "pic": pic or "",
            "note": note,
        }

    def _parse_blocks(self, html):
        items = []
        seen = {}
        blocks = re.findall(r"<li[^>]*>[\s\S]*?</li>", str(html or ""))
        for b in blocks:
            it = self._item_from_block(b)
            if it is None:
                continue
            if it["bid"] in seen:
                continue
            seen[it["bid"]] = 1
            items.append(it)
        return items

    def _parse_list(self, html):
        return self._parse_blocks(html)

    def _parse_grid(self, html):
        h = str(html or "")
        i = h.find("stui-vodlist clearfix")
        if i < 0:
            return []
        seg = h[i:]
        j = seg.find("</ul>")
        if j >= 0:
            seg = seg[:j]
        return self._parse_blocks(seg)

    def _card_id(self, bid, title):
        return bid + "@@" + quote(str(title or ""), safe="")

    def _card(self, item):
        vod = {
            "vod_id": self._card_id(item["bid"], item["title"]),
            "vod_name": item["title"] or ("听书" + item["bid"]),
            "vod_pic": item["pic"],
        }
        if item["note"]:
            vod["vod_remarks"] = item["note"]
        if item["pic"]:
            vod["style"] = {
                "type": "rect",
                "ratio": POSTER_RATIO,
            }
        return vod

    def homeContent(self, filter):
        classes = []
        for cid, name in CLASSES:
            classes.append({
                "type_id": cid,
                "type_name": name,
            })
        return {
            "class": classes,
            "list": [],
        }

    def homeVideoContent(self):
        try:
            base, html = self._get("/")
            items = self._parse_list(html)[:30]
        except Exception:
            items = []
        return {"list": [self._card(it) for it in items]}

    def categoryContent(self, tid, pg, filter, extend):
        page = _to_page(pg)
        try:
            base, html = self._get("/yi/" + _enc(tid) + "-" + str(page) + ".html")
            items = [self._card(it) for it in self._parse_grid(html)]
        except Exception:
            items = []
        return _page_form(page, items, PAGE_SIZE)

    def searchContent(self, key, quick, pg="1"):
        page = _to_page(pg)
        kw = str(key or "").strip()
        if not kw:
            return _page_form(page, [], SEARCH_SIZE)
        try:
            base, html = self._get("/search.php?searchword=" + _enc(kw) + "&page=" + str(page))
            items = [self._card(it) for it in self._parse_grid(html)]
        except Exception:
            items = []
        return _page_form(page, items, SEARCH_SIZE)

    def _parse_detail(self, html):
        h = str(html or "")
        title = ""
        t1 = re.search(r'<h1[^>]*class="[^"]*title[^"]*"[^>]*>([\s\S]*?)</h1>', h) or re.search(r"<h1[^>]*>([\s\S]*?)</h1>", h)
        if t1:
            title = _text(t1.group(1))
        if not title:
            t2 = re.search(r"<title>([\s\S]*?)</title>", h)
            if t2:
                title = re.sub(r"[-_].*$", "", _text(t2.group(1))).strip()
        pic = ""
        thumb = re.search(r"stui-content__thumb[\s\S]*?<img[^>]*>", h)
        if thumb:
            pm = re.search(r'data-original="([^"]+)"', thumb.group(0)) or re.search(r'src="([^"]+)"', thumb.group(0))
            if pm:
                pic = pm.group(1)
        if not pic:
            pm2 = re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"', h)
            if pm2:
                pic = pm2.group(1)
        actor = ""
        director = ""
        category = ""
        for pm in re.finditer(r'<p[^>]*class="[^"]*data[^"]*"[^>]*>[\s\S]*?</p>', h):
            tx = _text(pm.group(0))
            cm = re.search(r"类型\s*[:：]\s*(.*?)地区\s*[:：]", tx)
            if cm and cm.group(1).strip():
                category = cm.group(1).strip()
            if not actor:
                lm = re.search(r"(作者|主播|演播|主演)\s*[:：]\s*(.+)", tx)
                if lm:
                    v = _field_value(lm.group(2))
                    if v and v != "内详":
                        actor = v
            if not director:
                dm = re.search(r"导演\s*[:：]\s*(.+)", tx)
                if dm:
                    v = _field_value(dm.group(1))
                    if v and v != "内详":
                        director = v
        desc = ""
        d1 = re.search(r'<div[^>]+id="desc"[^>]*>([\s\S]*?)</div>', h) or re.search(r'class="[^"]*desc[^"]*"[^>]*>([\s\S]*?)</(?:div|p|span)>', h)
        if d1:
            desc = _text(d1.group(1))
        if desc.startswith("剧情介绍"):
            desc = desc[len("剧情介绍"):].lstrip(" ：:、，")
        chapters = []
        pidx = h.find(PLAYLIST_MARK)
        if pidx >= 0:
            seg = h[pidx:pidx + 800000]
            end = seg.find("</ul>")
            list_html = seg[:end] if end >= 0 else seg
            for m in re.finditer(r'<a[^>]+href="([^"]+)"[^>]*>([\s\S]*?)</a>', list_html):
                href = m.group(1)
                if not href or href.startswith("javascript") or href == "#":
                    continue
                name = _clean_name(_text(m.group(2)))
                chapters.append({
                    "name": name or ("第" + str(len(chapters) + 1) + "集"),
                    "href": href,
                })
                if len(chapters) >= MAX_EP:
                    break
        return {
            "title": title,
            "pic": pic,
            "actor": actor,
            "director": director,
            "category": category,
            "desc": desc,
            "chapters": chapters,
        }

    def _parse_related(self, html, self_bid):
        idx = str(html or "").find("猜你喜欢")
        if idx < 0:
            return []
        seg = str(html)[idx:idx + 60000]
        end = seg.find("</ul>")
        blk = seg[:end] if end >= 0 else seg
        out = []
        for it in self._parse_list(blk):
            if it["bid"] == self_bid:
                continue
            out.append(it)
        return out

    def _fetch_book(self, bid):
        try:
            base, html = self._get("/tingshu/" + bid + ".html")
        except Exception:
            raise ValueError("网络失败")
        if DELETED_MARK in html:
            raise ValueError("这本书暂时没有可播章节，请稍后再试")
        if PLAYLIST_MARK not in html:
            try:
                base, html = self._get("/tingshu/" + bid + ".html")
            except Exception:
                raise ValueError("网络失败")
            if DELETED_MARK in html:
                raise ValueError("这本书暂时没有可播章节，请稍后再试")
            if PLAYLIST_MARK not in html:
                raise ValueError("这本书暂时没有可播章节，请稍后再试")
        return base, html

    def _summary(self, info, bid, related, title):
        sep = ""
        for _ in range(28):
            sep += "━"
        lines = [
            "当前主站: " + self._display_host(),
            sep,
        ]
        if info["desc"]:
            lines.append(re.sub(r"\s+", " ", info["desc"])[:120])
        else:
            lines.append("标题：" + (title or ""))
            if info["category"]:
                lines.append("分类：" + info["category"])
            lines.append("片源：" + LINE_NAME)
            lines.append("编号：" + bid)
            titles = []
            for it in related[:6]:
                t = _clean_name(it["title"])
                if t:
                    titles.append(t)
            if titles:
                lines.append("相关推荐：" + "、".join(titles))
        return "\n".join(lines)

    def detailContent(self, ids):
        if isinstance(ids, str):
            ids = [ids]
        if not ids:
            return {"list": []}
        try:
            items = [self._detail(str(raw_id)) for raw_id in ids]
        except ValueError as exc:
            return {
                "list": [],
                "msg": str(exc) or "网络失败",
            }
        return {"list": items}

    def _detail(self, raw):
        body = raw[4:] if raw.startswith("rel:") else raw
        parts = body.split("@@")
        bid = parts[0].replace("b", "", 1) if parts and parts[0].startswith("b") else (parts[0] if parts else "")
        ref_title = ""
        if len(parts) > 1:
            ref_title = unquote(parts[1])
        if not bid or not bid.isdigit():
            raise ValueError("书目无效")
        now = time.time()
        cached = self.book_cache.get(bid)
        if cached and now < cached[0] and cached[1].get("chapters"):
            info = cached[1]
            related = cached[2]
        else:
            base, html = self._fetch_book(bid)
            d = self._parse_detail(html)
            chapters = []
            for c in d["chapters"]:
                chapters.append({
                    "n": c["name"],
                    "p": self._path_of(base, self._abs(base, c["href"])),
                })
            info = {
                "title": d["title"],
                "pic": self._abs(base, d["pic"]),
                "actor": d["actor"],
                "director": d["director"],
                "category": d["category"],
                "desc": d["desc"],
                "chapters": chapters,
            }
            related = self._parse_related(html, bid)
            if info["chapters"]:
                self.book_cache[bid] = (now + 1800, info, related)
        if not info["chapters"]:
            raise ValueError("这本书暂时没有可播章节，请稍后再试")
        title = info["title"] or ref_title or ""
        rel_eps = []
        for it in related:
            nm = _clean_name(it["title"]) or ("听书" + it["bid"])
            rel_eps.append(nm + "$rel:" + self._card_id(it["bid"], it["title"]))
        if len(info["chapters"]) == 1:
            main_name = _clean_name(title) or _clean_name(info["chapters"][0]["n"]) or "第1集"
            episodes = [main_name + "$" + info["chapters"][0]["p"]]
            episodes.extend(rel_eps)
            play_from = LINE_NAME
            play_url = "#".join(episodes)
        else:
            episodes = []
            for i, c in enumerate(info["chapters"]):
                name = _clean_name(c["n"]) or ("第" + str(i + 1) + "集")
                episodes.append(name + "$" + c["p"])
            play_from = LINE_NAME
            play_url = "#".join(episodes)
            if rel_eps:
                play_from = LINE_NAME + "$$$" + REL_LINE_NAME
                play_url = play_url + "$$$" + "#".join(rel_eps)
        pic = info["pic"]
        vod = {
            "vod_id": raw,
            "vod_name": title,
            "vod_pic": pic,
            "vod_bg": pic,
            "vod_background": pic,
            "vod_banner": pic,
            "vod_content": self._summary(info, bid, related, title),
            "vod_play_from": play_from,
            "vod_play_url": play_url,
        }
        if info["actor"]:
            vod["vod_actor"] = info["actor"]
        if info["director"]:
            vod["vod_director"] = info["director"]
        return vod

    def _audio_from_vars(self, html):
        for name in ("now", "url", "src", "mp3", "link"):
            m = re.search(r"var\s+" + name + r"\s*=\s*[\"']([^\"']+\.(?:mp3|m4a|aac|ogg|m3u8)[^\"']*)[\"']", html, re.I)
            if m:
                return m.group(1)
        return ""

    def _audio_from_player_data(self, html):
        blk = re.search(r"player_aaaa\s*=\s*(\{[\s\S]*?\})\s*(?:;|</script>)", html) or re.search(r"player_data\s*=\s*(\{[\s\S]*?\})\s*(?:;|</script>)", html)
        if not blk:
            return ""
        um = re.search(r'"url"\s*:\s*"([^"]+)"', blk.group(1))
        if not um:
            return ""
        u = um.group(1)
        em = re.search(r'"encrypt"\s*:\s*"?(\d)"?', blk.group(1))
        enc = int(em.group(1)) if em else 0
        try:
            if enc == 1:
                u = _unescape_js(u)
            elif enc == 2:
                u = _unescape_js(_b64_decode_text(u))
        except Exception:
            pass
        if AUDIO_EXT_RE.search(u) or (re.match(r"https?://", u, re.I) and not re.search(r"\.html(\?|#|$)", u, re.I)):
            return u
        return ""

    def _extract_audio(self, html, base):
        h = str(html or "")
        u = self._audio_from_player_data(h) or self._audio_from_vars(h)
        if not u:
            sm = re.search(r"<source[^>]+src=[\"']([^\"']+\.(?:mp3|m4a|aac|ogg|m3u8)[^\"']*)[\"']", h) or re.search(r"<audio[^>]+src=[\"']([^\"']+\.(?:mp3|m4a|aac|ogg|m3u8)[^\"']*)[\"']", h)
            if sm:
                u = sm.group(1)
        if not u:
            fm = re.search(r"(https?://[^\s\"'<>]+\.(?:mp3|m4a|aac|ogg|m3u8)[^\s\"'<>]*)", h)
            if fm:
                u = fm.group(1)
        return self._abs(base, u) if u else ""

    def _play_result(self, audio, base):
        result = {
            "parse": 0,
            "url": audio,
            "header": {
                "User-Agent": UA,
                "Referer": base + "/",
            },
        }
        if not _is_known_media(audio):
            result["format"] = "hls"
        return result

    def playerContent(self, flag, id, vipFlags):
        if not isinstance(vipFlags, list):
            vipFlags = []
        path = str(id or "")
        if not path or path.startswith("rel:"):
            return {
                "parse": 0,
                "msg": "播放单元无效",
            }
        if AUDIO_EXT_RE.search(path):
            base = self._base()
            return self._play_result(self._abs(base, path), base)
        if re.match(r"https?://", path, re.I):
            path = self._path_of(self._base(), path)
        elif not path.startswith("/"):
            return {
                "parse": 0,
                "msg": "播放单元无效",
            }
        audio = ""
        base = ""
        for attempt in range(2):
            try:
                base, html = self._get(path)
            except Exception:
                return {
                    "parse": 0,
                    "msg": "这一集没拿到播放地址，请稍后再试",
                }
            if DELETED_MARK in html:
                return {
                    "parse": 0,
                    "msg": "这一集没拿到播放地址，请稍后再试",
                }
            audio = self._extract_audio(html, base)
            if audio:
                break
            im = re.search(r"<iframe[^>]+src=[\"']([^\"']+)[\"']", html)
            if im and not AUDIO_EXT_RE.search(im.group(1)):
                try:
                    base2, html2 = self._get(self._path_of(base, self._abs(base, im.group(1))))
                    audio = self._extract_audio(html2, base2)
                    if audio:
                        base = base2
                        break
                except Exception:
                    pass
                break
        if not audio:
            return {
                "parse": 0,
                "msg": "这一集没拿到播放地址，请稍后再试",
            }
        return self._play_result(audio, base)

    def liveContent(self, url=""):
        return ""

    def proxy(self, params):
        return [
            404,
            "text/plain",
            "",
            {},
        ]

    def destroy(self):
        return None
