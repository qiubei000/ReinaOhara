#花千骨AV FongMi 蜘蛛 v1.0.0（Kavi，2026-12-01）
import gzip
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar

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

try:
    import requests as _requests
except ImportError:
    _requests = None

SITE = "https://ekdr5.hqgav11.lat"
UA = "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
_ZW = re.compile("[\u034f\u00ad\u180e\u200b-\u200d\ufeff\u2060-\u2064]")
_ZQH = re.compile(r"<zq-h\b[^>]*>.*?</zq-h>", re.S)
_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")

_OPENER = None


def _opener():
    global _OPENER
    if _OPENER is None:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        _OPENER = urllib.request.build_opener(
            urllib.request.ProxyHandler(),
            urllib.request.HTTPCookieProcessor(CookieJar()),
            urllib.request.HTTPSHandler(context=ctx),
        )
    return _OPENER


def _clean(text):
    if not text:
        return ""
    text = _ZQH.sub("", text)
    text = _TAG.sub(" ", text)
    text = _ZW.sub("", text)
    text = text.replace("&amp;", "&").replace("&nbsp;", " ").replace("&#39;", "'").replace("&quot;", '"')
    return _WS.sub(" ", text).strip()


def _fetch(url):
    headers = {
        "User-Agent": UA,
        "Referer": SITE + "/",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9",
    }
    try:
        req = urllib.request.Request(url, headers=headers)
        with _opener().open(req, timeout=20) as resp:
            raw = resp.read()
            if resp.headers.get("Content-Encoding") == "gzip":
                raw = gzip.decompress(raw)
            return raw.decode("utf-8", "ignore")
    except Exception:
        if _requests is None:
            raise
        r = _requests.get(url, headers=headers, timeout=20)
        r.raise_for_status()
        return r.text


def _card_title(attrs, inner):
    m = re.search(r"<h2[^>]*>(.*?)</h2>", inner, re.S)
    if m:
        t = _clean(m.group(1))
        if t:
            return t
    m = re.search(r'<div class="tt"[^>]*>(.*?)</div>', inner, re.S)
    if m:
        t = _clean(m.group(1))
        if t:
            return t
    m = re.search(r'title="([^"]*)"', attrs)
    if m:
        t = _clean(m.group(1))
        if t:
            return t
    m = re.search(r'<img\b[^>]*alt="([^"]*)"', inner)
    if m:
        t = _clean(m.group(1))
        if t:
            return t
    return ""


def _card_remarks(inner):
    m = re.search(r'<div class="gl-meta"[^>]*>(.*?)</div>', inner, re.S)
    if m:
        t = _clean(m.group(1))
        if t:
            return t
    m = re.search(r'<div class="mt"[^>]*>(.*?)</div>', inner, re.S)
    if m:
        t = _clean(m.group(1))
        if t:
            return t
    return ""


def _cards(html):
    out = []
    seen = set()
    for m in re.finditer(r"<a\b([^>]*)>(.*?)</a>", html, re.S):
        attrs, inner = m.group(1), m.group(2)
        hm = re.search(r'href="/shipin/([A-Za-z0-9]+)"', attrs)
        if not hm:
            continue
        slug = hm.group(1)
        if slug in seen:
            continue
        seen.add(slug)
        name = _card_title(attrs, inner)
        if not name:
            continue
        pm = re.search(r'<img\b[^>]*src="(https?://[^"]+)"', inner)
        pic = pm.group(1) if pm else ""
        out.append({
            "vod_id": slug,
            "vod_name": name,
            "vod_pic": pic,
            "vod_remarks": _card_remarks(inner),
        })
    return out


def _channels(html):
    out = []
    seen = set()
    for m in re.finditer(r'<a\b[^>]*href="/channel/([A-Za-z0-9]+)"[^>]*>(.*?)</a>', html, re.S):
        cid = m.group(1)
        if cid in seen:
            continue
        name = _clean(m.group(2))
        if not name:
            continue
        seen.add(cid)
        out.append({"type_id": cid, "type_name": name})
    return out


def _page_num(pg):
    try:
        return max(1, int(pg))
    except (TypeError, ValueError):
        return 1


class Spider(BaseSpider):
    def getName(self):
        return "花千骨AV"

    def init(self, extend=""):
        return None

    def isVideoFormat(self, url):
        u = (url or "").lower()
        return ".m3u8" in u or ".mp4" in u

    def manualVideoCheck(self):
        return False

    def homeContent(self, filter=False):
        html = _fetch(SITE + "/")
        return {"class": _channels(html), "filters": {}, "list": []}

    def homeVideoContent(self):
        html = _fetch(SITE + "/")
        return {"list": _cards(html)}

    def categoryContent(self, tid, pg, filter=False, extend=None):
        page = _page_num(pg)
        tid = str(tid or "").strip()
        url = SITE + "/channel/" + tid
        if page > 1:
            url += "/" + str(page)
        html = _fetch(url)
        items = _cards(html)
        total = 0
        tm = re.search(r"共\s*([0-9,]+)\s*部", _ZW.sub("", html))
        if tm:
            try:
                total = int(tm.group(1).replace(",", ""))
            except ValueError:
                total = 0
        if total > 0:
            pagecount = max(1, (total + 23) // 24)
        elif len(items) < 24:
            pagecount = page
        else:
            pagecount = page + 1
        return {"list": items, "page": page, "pagecount": pagecount, "limit": 24, "total": total}

    def detailContent(self, ids):
        slug = ids[0] if isinstance(ids, list) else ids
        slug = str(slug or "").strip()
        html = _fetch(SITE + "/shipin/" + slug)
        name = ""
        hm = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S)
        if hm:
            h1 = re.sub(r"<small[^>]*>.*?</small>", "", hm.group(1), flags=re.S)
            name = _clean(h1)
        if not name:
            tm = re.search(r"<title>(.*?)</title>", html, re.S)
            if tm:
                name = _clean(tm.group(1))
                name = re.sub(r"\s*-\s*花千骨AV\s*$", "", name)
                name = re.sub(r"\s*第\d+集\s*$", "", name)
        pic = ""
        vm = re.search(r'<video\b[^>]*poster="([^"]+)"', html)
        if vm:
            pic = vm.group(1)
        content = ""
        dm = re.search(r'<meta name="description" content="([^"]*)"', html)
        if dm:
            content = _clean(dm.group(1))
        vtype = ""
        km = re.search(r'<meta name="keywords" content="([^"]*)"', html)
        if km:
            parts = [p.strip() for p in _clean(km.group(1)).split("，") if p.strip()]
            if len(parts) > 1:
                vtype = "，".join(parts[1:])
        eps = {1}
        for s in re.findall(r"\?sid=(\d+)", html):
            try:
                eps.add(int(s))
            except ValueError:
                pass
        top = max(eps)
        play_url = "#".join("第%02d集$%s:%d" % (i, slug, i) for i in range(1, top + 1))
        vod = {
            "vod_id": slug,
            "vod_name": name,
            "vod_pic": pic,
            "vod_content": content,
            "vod_remarks": ("更新至%02d集" % top) if top > 1 else "",
            "vod_type": vtype,
            "vod_play_from": "在线播放",
            "vod_play_url": play_url,
        }
        return {"list": [vod]}

    def searchContent(self, key, quick=False, pg="1"):
        page = _page_num(pg)
        key = str(key or "").strip()
        if not key:
            return {"list": [], "page": page, "pagecount": 1}
        url = SITE + "/ss?q=" + urllib.parse.quote(key) + "&page=" + str(page)
        html = _fetch(url)
        items = _cards(html)
        if len(items) < 24:
            pagecount = page
        else:
            pagecount = page + 1
        return {"list": items, "page": page, "pagecount": pagecount}

    def playerContent(self, flag, id, vipFlags=None):
        token = str(id or "").strip()
        if ":" in token:
            slug, sid = token.rsplit(":", 1)
        else:
            slug, sid = token, "1"
        try:
            ep = int(sid)
        except ValueError:
            ep = 1
        url = SITE + "/shipin/" + slug
        if ep > 1:
            url += "?sid=" + str(ep)
        try:
            html = _fetch(url)
        except Exception:
            return {"parse": 1, "jx": 0, "url": url, "header": {"User-Agent": UA}}
        m = re.search(r'data-src="(https?://[^"]+\.m3u8[^"]*)"', html)
        if not m:
            m = re.search(r'"(https?://[^"]+\.m3u8[^"]*)"', html)
        if not m:
            return {"parse": 1, "jx": 0, "url": url, "header": {"User-Agent": UA}}
        return {
            "parse": 0,
            "jx": 0,
            "url": m.group(1),
            "header": {"User-Agent": UA, "Referer": SITE + "/"},
        }
