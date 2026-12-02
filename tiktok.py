#TikTok FongMi 蜘蛛 v1.0.0（Kavi，2026-12-02）

import gzip
import http.cookiejar
import json
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
import zlib
from urllib.parse import quote, unquote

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

DEFAULT_HOST = "https://porntok.io"
DEFAULT_UA = "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
TIMEOUT = 8
API_PATH = "/api/videos"
PAGE_SIZE = 50
LINE_NAME = "TikTok"

CLASSES = [
    ("all", "热门推荐"),
    ("amateur", "业余自拍"),
    ("milf", "熟女人妻"),
    ("lesbian", "女同"),
    ("bdsm", "调教"),
    ("big-tits", "巨乳"),
    ("anal", "后庭"),
    ("teen-18plus", "Teen 18+"),
    ("asian", "亚洲精选"),
    ("ebony", "黑人"),
    ("cosplay", "Cosplay"),
    ("hentai-animated", "动漫二次元"),
    ("cumshots", "颜射"),
    ("bbw", "丰满"),
    ("gay", "男同"),
    ("fetish", "恋物"),
    ("latina", "拉丁"),
    ("petite", "娇小"),
    ("redhead", "红发"),
    ("public-outdoor", "户外"),
    ("couples", "情侣"),
    ("trans", "变性"),
    ("indian", "印度"),
    ("creators", "热门创作者"),
    ("porn-for-women", "女性向"),
    ("ethical-porn", "健康伦理"),
]


def _page_num(pg):
    try:
        n = int(pg)
    except Exception:
        n = 1
    return n if n > 0 else 1


def _abs_url(raw, host):
    u = str(raw or "").strip()
    if not u:
        return ""
    if u.startswith("//"):
        u = "https:" + u
    if u.startswith("/"):
        u = host + u
    if not u.startswith("http"):
        u = "https://" + u
    return u


def _clean_ep_name(name):
    return str(name or "").replace("$", "_").replace("#", "_")


class Spider(BaseSpider):
    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self.siteUrl = DEFAULT_HOST
        self._sess = None
        self._opener = None
        self._seen = set()

    def getName(self):
        return "TikTok"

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
            self.siteUrl = host.strip().rstrip("/")
        return None

    def _session(self):
        if self._sess is None:
            s = requests.Session()
            s.headers.update({"User-Agent": DEFAULT_UA})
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

    def _request(self, url, referer="", accept=""):
        headers = {
            "User-Agent": DEFAULT_UA,
            "Accept": accept or "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "gzip",
            "Referer": referer or (self.siteUrl + "/"),
        }
        if requests is not None:
            try:
                r = self._session().get(url, headers=headers, timeout=TIMEOUT)
                return {"code": r.status_code, "content": r.content, "headers": dict(r.headers)}
            except Exception:
                pass
        try:
            req = urllib.request.Request(url, headers=headers)
            with self._opener().open(req, timeout=TIMEOUT) as resp:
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

    def _fetch(self, url, referer="", accept=""):
        res = self._request(url, referer, accept)
        raw = res.get("content", b"") or b""
        if isinstance(raw, str):
            raw = raw.encode("utf-8")
        enc = ""
        headers_out = res.get("headers") or {}
        if isinstance(headers_out, dict):
            enc = str(headers_out.get("Content-Encoding", "") or "").lower()
        if raw.startswith(b"\x1f\x8b") or enc == "gzip":
            try:
                raw = gzip.decompress(raw)
            except Exception:
                pass
        elif enc == "deflate":
            try:
                raw = zlib.decompress(raw)
            except Exception:
                try:
                    raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                except Exception:
                    pass
        try:
            text = raw.decode("utf-8")
        except Exception:
            text = raw.decode("latin1", errors="ignore")
        return {
            "code": res.get("code", 0),
            "text": text,
            "content": raw,
            "err": "" if 200 <= res.get("code", 0) < 400 else "HTTP %s" % res.get("code", 0),
            "headers": headers_out,
        }

    def _api_videos(self, params):
        url = self.siteUrl + API_PATH + "?" + urllib.parse.urlencode(params)
        res = self._fetch(url, self.siteUrl + "/", "application/json, */*")
        if res.get("code") != 200 or not res.get("text"):
            return [], False
        try:
            data = json.loads(res["text"])
        except Exception:
            return [], False
        if not isinstance(data, dict):
            return [], False
        videos = data.get("videos") or []
        if not isinstance(videos, list):
            videos = []
        return videos, bool(data.get("hasMore"))

    def _card(self, video, tid, idx):
        if not isinstance(video, dict):
            return None
        path = str(video.get("path") or "").strip()
        if not path.startswith("http"):
            return None
        vid = video.get("id")
        if vid is None:
            return None
        vid = str(vid)
        title = str(video.get("title") or "").strip()
        cat = str(video.get("category") or "").strip()
        if not title:
            tag = cat or "TikTok"
            title = "#" + tag + " 短视频 " + str(idx + 1).zfill(2)
        thumb = _abs_url(video.get("thumbnail_url") or "", self.siteUrl)
        if not thumb:
            thumb = path[:path.rfind(".")] + "_thumb.webp"
        views = video.get("view_count")
        remarks = cat
        if views is not None:
            try:
                remarks = cat + " · " + str(int(views)) + "次观看"
            except Exception:
                pass
        vod_id = vid + "@@" + quote(path, safe="") + "@@" + str(tid) + "@@" + quote(title, safe="")
        return {
            "vod_id": vod_id,
            "vod_name": title,
            "vod_pic": thumb,
            "vod_remarks": remarks,
            "style": {
                "type": "rect",
                "ratio": 1.78,
            },
        }

    def _list_page(self, params, page, tid):
        videos, has_more = self._api_videos(params)
        items = []
        for i, v in enumerate(videos):
            card = self._card(v, tid, i)
            if not card:
                continue
            key = card["vod_id"].split("@@")[0]
            if page > 1 and key in self._seen:
                continue
            self._seen.add(key)
            items.append(card)
        if page > 1 and len(items) < 10:
            videos2, has_more2 = self._api_videos(params)
            if videos2:
                has_more = has_more or has_more2
                for i, v in enumerate(videos2):
                    card = self._card(v, tid, i)
                    if not card:
                        continue
                    key = card["vod_id"].split("@@")[0]
                    if key in self._seen:
                        continue
                    self._seen.add(key)
                    items.append(card)
        if not items:
            return {
                "list": [],
                "page": page,
                "pagecount": 1,
                "limit": PAGE_SIZE,
                "total": 0,
            }
        return {
            "list": items,
            "page": page,
            "pagecount": page + 1 if has_more else page,
            "limit": PAGE_SIZE,
            "total": page * PAGE_SIZE,
        }

    def homeContent(self, filter):
        classes = []
        for cid, name in CLASSES:
            classes.append({
                "type_id": cid,
                "type_name": name,
            })
        return {"class": classes}

    def homeVideoContent(self):
        videos, _ = self._api_videos({})
        items = []
        for i, v in enumerate(videos[:20]):
            card = self._card(v, "all", i)
            if card:
                items.append(card)
        return {"list": items}

    def categoryContent(self, tid, pg, filter, extend):
        page = _page_num(pg)
        raw_tid = str(tid or "all").strip() or "all"
        params = {"page": page}
        if raw_tid != "all":
            params["category"] = raw_tid
        return self._list_page(params, page, raw_tid)

    def searchContent(self, key, quick, pg="1"):
        page = _page_num(pg)
        keyword = str(key or "").strip()
        if not keyword:
            return {
                "list": [],
                "page": page,
                "pagecount": 1,
                "limit": PAGE_SIZE,
                "total": 0,
            }
        params = {"search": keyword, "page": page}
        return self._list_page(params, page, "all")

    def _detail(self, raw_id):
        parts = str(raw_id).split("@@")
        link = unquote(parts[1]) if len(parts) > 1 else ""
        if not link.lower().startswith("http"):
            raise ValueError("未找到该影片")
        tid = parts[2] if len(parts) > 2 and parts[2] else "all"
        title = unquote(parts[3]) if len(parts) > 3 and parts[3] else "TikTok 短视频"
        screen = link[:link.rfind(".")] + "_thumb.webp"
        params = {"page": 1}
        if tid != "all":
            params["category"] = tid
        videos, _ = self._api_videos(params)
        stream = []
        seen = set()
        stream.append({
            "name": title,
            "url": link,
            "still": screen,
        })
        seen.add(link)
        for i, v in enumerate(videos):
            if not isinstance(v, dict):
                continue
            p = str(v.get("path") or "").strip()
            if not p.startswith("http") or p in seen:
                continue
            seen.add(p)
            tag = str(v.get("category") or "").strip()
            tag_name = tag if tag else "推荐"
            name = str(v.get("title") or "").strip()
            if not name:
                name = "#" + tag_name + " 短视频 " + str(i + 1).zfill(2)
            stream.append({
                "name": name,
                "url": p,
                "still": _abs_url(v.get("thumbnail_url") or "", self.siteUrl),
            })
        ep_strs = []
        for i, item in enumerate(stream):
            prefix = "" if i == 0 else str(i).zfill(2) + ". "
            name = _clean_ep_name(prefix + item["name"])
            ep_strs.append(name + "$" + item["url"])
        lines = [
            "标题：" + title,
            "分类：" + (tid if tid != "all" else "热门推荐"),
            "片源：" + LINE_NAME,
            "当前主站：" + self.siteUrl,
        ]
        vod = {
            "vod_id": raw_id,
            "vod_name": title,
            "vod_pic": screen,
            "vod_bg": screen,
            "vod_background": screen,
            "vod_banner": screen,
            "vod_actor": "",
            "vod_class": "短视频,TikTok",
            "vod_remarks": "直链秒开",
            "vod_content": "\n".join(lines),
            "vod_play_from": LINE_NAME,
            "vod_play_url": "#".join(ep_strs),
        }
        return vod

    def detailContent(self, ids):
        if not ids:
            return {"list": []}
        if isinstance(ids, (list, tuple)):
            id_list = list(ids)
        else:
            id_list = [ids]
        vods = []
        for video_id in id_list:
            try:
                vods.append(self._detail(str(video_id)))
            except ValueError as e:
                msg = str(e) or "未找到该影片"
                return {
                    "list": [],
                    "msg": msg,
                }
            except Exception:
                raise
        return {"list": vods}

    def playerContent(self, flag, id, vipFlags):
        if not isinstance(vipFlags, list):
            vipFlags = []
        play_url = str(id or "").strip()
        if not play_url or not play_url.lower().startswith("http"):
            return {
                "parse": 0,
                "msg": "未获取到有效的短视频媒体直链",
            }
        return {
            "parse": 0,
            "url": play_url,
            "header": {
                "User-Agent": DEFAULT_UA,
                "Referer": self.siteUrl + "/",
            },
        }

    def liveContent(self, url=""):
        return ""

    def proxy(self, params):
        return [
            404,
            "text/plain; charset=utf-8",
            b"Proxy not configured",
            {},
        ]
