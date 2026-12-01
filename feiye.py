# -*- coding: utf-8 -*-
"""
绯夜 feiye.py — FongMi / WebHomeTV Python spider
站: https://feiye-17f.pages.dev/ （绯夜 · 深夜放映厅）
源: 苹果CMS JSON API，三条线路 /api/ /api2/ /api3/（各是一套独立片库），
    无登录、无加密、无签名，直接返回 vod_pic / vod_play_url。
播放: 直链 m3u8（720p 变体），片头 10~15 秒赞助广告是视频自带的，
    壳子从头播会先看到广告，无法跳过。
封面: 直链 https JPEG。
分类/视频 ID 均带线路前缀 L1:/L2:/L3:，三条线路的同名分类、同号视频互不冲突。
v2: 继承 BaseSpider（海角同款多级 import 兜底）；SSL opener 改为懒加载，
    不再在 import 时建 context（v1 在 FongMi 里报爬虫加载失败）。
"""
import gzip
import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import http.cookiejar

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

_VERSION = "v2"
_NAME = "绯夜"
_BASE = "https://feiye-17f.pages.dev"
_LINES = ["/api/", "/api2/", "/api3/"]
_MARK = ["①", "②", "③"]
_PAGE_SIZE = 30
_TIMEOUT = 8
_UA = ("Mozilla/5.0 (Linux; Android 14; Redmi K70) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36")

try:
    import requests as _requests
except Exception:
    _requests = None

_OPENER = None


def _get_opener():
    """Lazy opener (CERT_NONE + cookie jar). Built on first use, never at
    import time — v1 built it at import and FongMi refused to load the file."""
    global _OPENER
    if _OPENER is None:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        _OPENER = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
            urllib.request.HTTPSHandler(context=ctx),
        )
    return _OPENER


def _http_get(url, headers=None):
    """requests first (honours the environment proxy; proven on the
    phone by 91porn), lazy custom opener (gzip self-decode) as fallback.
    Returns bytes or b''."""
    hdrs = {"User-Agent": _UA, "Accept": "application/json, */*",
            "Accept-Encoding": "gzip", "Referer": _BASE + "/"}
    if headers:
        hdrs.update(headers)
    if _requests is not None:
        try:
            import urllib3 as _u3
            try:
                _u3.disable_warnings()
            except Exception:
                pass
        except Exception:
            pass
        try:
            r = _requests.get(url, headers=hdrs, timeout=_TIMEOUT, verify=False)
            if r.status_code == 200:
                return r.content
        except Exception:
            pass
    for _ in range(2):
        try:
            req = urllib.request.Request(url, headers=hdrs)
            with _get_opener().open(req, timeout=_TIMEOUT) as r:
                raw = r.read()
            if raw[:2] == b"\x1f\x8b":
                raw = gzip.decompress(raw)
            return raw
        except Exception:
            pass
    return b""


def _api(line, params):
    """Call one line's Apple CMS API. Returns dict or {} on failure."""
    qs = urllib.parse.urlencode(params)
    url = _BASE + _LINES[line] + "?" + qs
    try:
        return json.loads(_http_get(url).decode("utf-8", "ignore") or "{}")
    except Exception:
        return {}


def _norm_pg(pg):
    try:
        p = int(pg)
    except Exception:
        p = 1
    return p if p >= 1 else 1


def _parse_tid(tid):
    """'L2:23' -> (1, '23'); plain '23' -> (0, '23')."""
    m = re.match(r"^L([123]):(.+)$", str(tid or ""))
    if m:
        return int(m.group(1)) - 1, m.group(2)
    return 0, str(tid or "")


def _parse_vid(vid):
    """'L2:369747@@0:0' -> (line, vod_id, src_idx, ep_idx)."""
    s = str(vid or "")
    si, ei = 0, 0
    if "@@" in s:
        s, tail = s.split("@@", 1)
        try:
            si, ei = (int(x) for x in tail.split(":")[:2])
        except Exception:
            si, ei = 0, 0
    line, vod_id = _parse_tid(s)
    return line, vod_id, si, ei


def _split_sources(v):
    """vod_play_from / vod_play_url -> [{name, eps:[{name, url}]}].
    Uses lastIndexOf('$') because the URL itself may contain '$'."""
    froms = str(v.get("vod_play_from") or "").split("$$$")
    segs = str(v.get("vod_play_url") or "").split("$$$")
    out = []
    for i, seg in enumerate(segs):
        eps = []
        for part in seg.split("#"):
            k = part.rfind("$")
            if k < 0:
                continue
            url = part[k + 1:].strip()
            if not url.startswith("http"):
                continue
            eps.append({"name": part[:k].strip() or "播放", "url": url})
        if eps:
            name = froms[i].strip() if i < len(froms) and froms[i].strip() else ("线路%d" % (i + 1))
            out.append({"name": name, "eps": eps})
    return out


def _vod(v, line):
    return {
        "vod_id": "L%d:%s" % (line + 1, v.get("vod_id")),
        "vod_name": (v.get("vod_name") or "").strip(),
        "vod_pic": v.get("vod_pic") or "",
        "vod_remarks": v.get("vod_remarks") or "",
        "vod_actor": v.get("vod_actor") or "",
        "vod_area": v.get("vod_area") or "",
        "vod_year": (str(v.get("vod_time") or "")[:4]),
        "vod_content": (v.get("vod_blurb") or v.get("vod_content") or "").strip(),
        "type_name": v.get("type_name") or "",
        "vod_play_from": v.get("vod_play_from") or "",
        "vod_play_url": v.get("vod_play_url") or "",
    }


def _diag(text):
    return {"vod_id": "diag", "vod_name": "【绯夜 %s】%s" % (_VERSION, text),
            "vod_pic": "", "vod_remarks": "诊断", "vod_actor": "",
            "vod_area": "", "vod_year": "", "vod_content": text,
            "type_name": "", "vod_play_from": "", "vod_play_url": ""}


class Spider(BaseSpider):
    def getName(self):
        return _NAME

    def init(self, extend):
        pass

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        return False

    def homeContent(self, filter):
        classes = []
        seen = set()
        for line in range(3):
            d = _api(line, {"ac": "list"})
            for c in d.get("class") or []:
                tid = "L%d:%s" % (line + 1, c.get("type_id"))
                if tid in seen:
                    continue
                seen.add(tid)
                name = (c.get("type_name") or "").strip()
                if name:
                    classes.append({"type_id": tid,
                                    "type_name": _MARK[line] + name})
        if not classes:
            classes = [{"type_id": "L1:0",
                        "type_name": "【绯夜】接口连不上·点我看诊断"}]
        return {"class": classes}

    def homeVideoContent(self):
        d = _api(0, {"ac": "videolist", "pg": 1, "pagesize": _PAGE_SIZE})
        items = [_vod(v, 0) for v in d.get("list") or []]
        if not items:
            items = [_diag("首页拉不到列表，接口可能挂了，稍后再试")]
        return {"list": items}

    def categoryContent(self, tid, pg, filter, extend):
        pg = _norm_pg(pg)
        line, type_id = _parse_tid(tid)
        if type_id == "0":
            return {"list": [_diag("三条线路的接口都连不上，请检查网络后重试")],
                    "page": pg, "pagecount": 1, "limit": _PAGE_SIZE, "total": 1}
        d = _api(line, {"ac": "videolist", "pg": pg,
                        "pagesize": _PAGE_SIZE, "t": type_id})
        items = [_vod(v, line) for v in d.get("list") or []]
        if not items:
            items = [_diag("这个分类暂时没有内容（%s 线路 %s）" % (_MARK[line], type_id))]
        return {"list": items, "page": pg,
                "pagecount": int(d.get("pagecount") or 1),
                "limit": _PAGE_SIZE, "total": int(d.get("total") or len(items))}

    def searchContent(self, key, quick, pg):
        pg = _norm_pg(pg)
        items = []
        seen = set()
        pagecount = 1
        for line in range(3):
            d = _api(line, {"ac": "videolist", "pg": pg,
                            "pagesize": _PAGE_SIZE, "wd": key})
            pagecount = max(pagecount, int(d.get("pagecount") or 1))
            for v in d.get("list") or []:
                vid = "L%d:%s" % (line + 1, v.get("vod_id"))
                if vid in seen:
                    continue
                seen.add(vid)
                items.append(_vod(v, line))
                if len(items) >= _PAGE_SIZE * 3:
                    break
            if len(items) >= _PAGE_SIZE:
                break
        if not items:
            items = [_diag("没有找到「%s」，换个关键词试试" % key)]
        return {"list": items, "page": pg, "pagecount": pagecount,
                "limit": _PAGE_SIZE, "total": len(items)}

    def detailContent(self, ids):
        line, vod_id, _, _ = _parse_vid(ids[0] if ids else "")
        d = _api(line, {"ac": "detail", "ids": vod_id})
        lst = d.get("list") or []
        if not lst:
            return {"list": [_diag("这部拉不到详情，接口可能挂了")]}
        v = _vod(lst[0], line)
        srcs = _split_sources(lst[0])
        if srcs:
            v["vod_play_from"] = "$$$".join(s["name"] for s in srcs)
            parts = []
            for si, s in enumerate(srcs):
                eps = []
                for ei, e in enumerate(s["eps"]):
                    ep_id = "L%d:%s@@%d:%d" % (line + 1, vod_id, si, ei)
                    eps.append("%s$%s" % (e["name"], ep_id))
                parts.append("#".join(eps))
            v["vod_play_url"] = "$$$".join(parts)
        else:
            v["vod_play_from"] = ""
            v["vod_play_url"] = ""
            v["vod_remarks"] = "暂无可播地址"
        return {"list": [v]}

    def playerContent(self, flag, id, vipFlags):
        line, vod_id, si, ei = _parse_vid(id)
        d = _api(line, {"ac": "detail", "ids": vod_id})
        lst = d.get("list") or []
        srcs = _split_sources(lst[0]) if lst else []
        url = ""
        if srcs and si < len(srcs) and ei < len(srcs[si]["eps"]):
            url = srcs[si]["eps"][ei]["url"]
        if not url:
            return {"parse": 0, "playUrl": "", "url": "", "header": {}}
        return {"parse": 0, "playUrl": "", "url": url,
                "header": {"User-Agent": _UA, "Referer": _BASE + "/"}}

    def localProxy(self, param):
        return [200, "video/MP2T", None, ""]


if __name__ == "__main__":
    import urllib.request as _u
    sp = Spider()
    print("name:", sp.getName())
    sp.init("")
    t0 = time.time()
    hc = sp.homeContent({})
    print("homeContent: %d classes in %.1fs" % (len(hc["class"]), time.time() - t0))
    print("  first 5:", [c["type_name"] for c in hc["class"][:5]])
    t0 = time.time()
    hv = sp.homeVideoContent()
    print("homeVideo: %d items in %.1fs; first: %s" % (
        len(hv["list"]), time.time() - t0, hv["list"][0]["vod_name"][:30]))
    t0 = time.time()
    cat = sp.categoryContent("L1:23", "1", {}, {})
    print("category L1:23 日本有码: %d items, pagecount=%s, total=%s in %.1fs" % (
        len(cat["list"]), cat["pagecount"], cat["total"], time.time() - t0))
    t0 = time.time()
    sc = sp.searchContent("学生", False, "1")
    print("search 学生: %d items in %.1fs" % (len(sc["list"]), time.time() - t0))
    vid = hv["list"][0]["vod_id"]
    t0 = time.time()
    dc = sp.detailContent([vid])
    v = dc["list"][0]
    print("detail %s: %s | from=%s | url=%s" % (
        vid, v["vod_name"][:30], v["vod_play_from"], v["vod_play_url"][:80]))
    ep_id = v["vod_play_url"].split("$")[-1]
    t0 = time.time()
    pc = sp.playerContent("", ep_id, [])
    print("player: url=%s in %.1fs" % (pc["url"][:100], time.time() - t0))
    try:
        req = _u.Request(pc["url"], headers={"User-Agent": _UA})
        with _u.urlopen(req, timeout=15) as r:
            body = r.read(200)
        print("play probe: HTTP 200, m3u8=%s, head=%r" % (
            body.startswith(b"#EXTM3U"), body[:40]))
    except Exception as e:
        print("play probe FAILED:", e)
    try:
        req = _u.Request(hv["list"][0]["vod_pic"], headers={"User-Agent": _UA})
        with _u.urlopen(req, timeout=15) as r:
            head = r.read(3)
        print("cover probe: HTTP 200, jpeg=%s" % (head == b"\xff\xd8\xff",))
    except Exception as e:
        print("cover probe FAILED:", e)
