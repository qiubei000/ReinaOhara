#听友听书 FongMi 蜘蛛 v1.0.0（Kavi，2026-12-02）
import gzip
import http.cookiejar
import json
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
import zlib
from urllib.parse import urlencode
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
                class BaseSpider(object):
                    pass
DEFAULT_BASE = "https://tingyou.fm"
API_HOST_1 = "https://appp.fdhtbz.cn/api/h5/listening"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
BRAND_AUTHOR = "听友听书"
LINE_NAME = "正片"
PAGE_SIZE = 20
SEARCH_PAGE_SIZE = 10
POSTER_RATIO = 1.0
TIMEOUT_MS = 8000
NOVEL_TYPE_OPTIONS = [
    ("", "全部类型"),
    ("46", "玄幻奇幻"),
    ("11", "武侠小说"),
    ("19", "言情通俗"),
    ("21", "相声小品"),
    ("14", "恐怖惊悚"),
    ("17", "官场商战"),
    ("15", "历史军事"),
    ("9", "百家讲坛"),
    ("16", "刑侦反腐"),
    ("10", "有声文学"),
    ("18", "人物纪实"),
    ("36", "广播剧"),
    ("22", "英文读物"),
    ("23", "轻音清心"),
    ("31", "二人转"),
    ("33", "健康养生"),
    ("34", "综艺娱乐"),
    ("40", "头条"),
    ("38", "戏曲"),
    ("41", "脱口秀"),
    ("42", "商业财经"),
    ("43", "亲子教育"),
    ("44", "教育培训"),
    ("45", "时尚生活"),
    ("20", "童话寓言"),
    ("47", "未分类"),
]
PINGSHU_TYPE_OPTIONS = [
    ("1", "单田芳"),
    ("2", "刘兰芳"),
    ("3", "田连元"),
    ("4", "袁阔成"),
    ("5", "连丽如"),
    ("8", "孙一"),
    ("30", "王子封臣"),
    ("25", "马长辉"),
    ("26", "昊儒书场"),
    ("27", "王军"),
    ("28", "王玥波"),
    ("29", "石连君"),
    ("12", "粤语评书"),
    ("35", "关永超"),
    ("6", "张少佐"),
    ("7", "田战义"),
    ("13", "其他评书"),
]
SORT_OPTIONS = [
    ("comprehensive", "综合排序"),
    ("popular", "播放最多"),
    ("updated", "最近更新"),
    ("new", "最新发布"),
]
STATUS_OPTIONS = [
    ("", "全部"),
    ("1", "连载中"),
    ("0", "已完结"),
]
ALL_TYPE_OPTIONS = [("", "全部类型")] + NOVEL_TYPE_OPTIONS[1:] + PINGSHU_TYPE_OPTIONS
CLASSES = [
    ("all", "全部"),
    ("有声小说", "有声小说"),
    ("评书", "评书"),
]
BLOCK_KEYWORDS = [
    "幼女",
    "幼齿",
    "萝莉",
    "未成年",
    "小学生",
    "中学生",
    "儿童色情",
    "强奸",
    "轮奸",
    "迷奸",
    "兽交",
    "人兽",
]
def _filter_row(key, name, init, options):
    values = []
    for v, n in options:
        values.append({
            "n": n,
            "v": v,
        })
    return {
        "key": key,
        "name": name,
        "init": init,
        "value": values,
    }
FILTERS = {
    "all": [
        _filter_row("type", "类型", "", ALL_TYPE_OPTIONS),
        _filter_row("sort", "排序", "comprehensive", SORT_OPTIONS),
        _filter_row("status", "状态", "", STATUS_OPTIONS),
    ],
    "有声小说": [
        _filter_row("type", "类型", "", NOVEL_TYPE_OPTIONS),
        _filter_row("sort", "排序", "comprehensive", SORT_OPTIONS),
        _filter_row("status", "状态", "", STATUS_OPTIONS),
    ],
    "评书": [
        _filter_row("type", "名家", "1", PINGSHU_TYPE_OPTIONS),
        _filter_row("sort", "排序", "comprehensive", SORT_OPTIONS),
        _filter_row("status", "状态", "", STATUS_OPTIONS),
    ],
}
def _is_blocked(text):
    if not text:
        return False
    s = str(text).lower()
    for k in BLOCK_KEYWORDS:
        if k in s:
            return True
    return False
def _page_num(v):
    try:
        n = int(v)
    except (TypeError, ValueError):
        return 1
    return n if n >= 1 else 1
class Spider(BaseSpider):
    host = DEFAULT_BASE
    def getName(self):
        return "听友听书"
    def init(self, extend=""):
        self.host = DEFAULT_BASE
        custom = ""
        if isinstance(extend, dict):
            custom = str(extend.get("host") or "")
        elif extend:
            s = str(extend).strip()
            if s.startswith("{"):
                try:
                    obj = json.loads(s)
                except ValueError:
                    obj = None
                if isinstance(obj, dict):
                    custom = str(obj.get("host") or "")
            else:
                custom = s
        custom = custom.strip()
        if custom.startswith("http"):
            self.host = custom.rstrip("/")
        return None
    def destroy(self):
        return None
    def _get_session(self):
        if hasattr(self, "_session"):
            return self._session
        try:
            import requests
            self._session = requests.Session()
        except Exception:
            self._session = None
        return self._session
    def _get_opener(self):
        if hasattr(self, "_opener"):
            return self._opener
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        jar = http.cookiejar.CookieJar()
        self._cookie_jar = jar
        self._opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar), urllib.request.HTTPSHandler(context=ctx))
        return self._opener
    def _api_hosts(self, prefer_proxy=False):
        hosts = [
            API_HOST_1,
            self.host + "/listening-api",
        ]
        if prefer_proxy:
            hosts = [hosts[1], hosts[0]]
        return hosts
    def _api_headers(self):
        return {
            "User-Agent": UA,
            "Referer": self.host + "/",
            "Origin": self.host,
            "Accept": "application/json, text/plain, */*",
        }
    def _fetch_headers(self, options):
        opts = dict(options or {})
        headers = dict(opts.get("headers") or {})
        headers["Sec-Fetch-Site"] = "same-origin"
        headers["Sec-Fetch-Mode"] = "cors"
        headers["Sec-Fetch-Dest"] = "empty"
        opts["headers"] = headers
        return opts
    def _maybe_gunzip(self, raw, headers):
        if not isinstance(raw, (bytes, bytearray)):
            return raw
        raw = bytes(raw)
        enc = ""
        try:
            for k, v in dict(headers or {}).items():
                if str(k).lower() == "content-encoding":
                    enc = str(v).lower()
        except Exception:
            enc = ""
        try:
            if "gzip" in enc and raw[:2] == b"\x1f\x8b":
                return gzip.decompress(raw)
            if "deflate" in enc and raw[:2] == b"\x78":
                return zlib.decompress(raw)
        except Exception:
            pass
        return raw
    def _parse_api_bytes(self, raw, headers):
        raw = self._maybe_gunzip(raw, headers)
        if isinstance(raw, str):
            raw = raw.encode("utf-8")
        if not isinstance(raw, (bytes, bytearray)):
            return None
        try:
            data = json.loads(bytes(raw).decode("utf-8"))
        except ValueError:
            return None
        if isinstance(data, (dict, list)):
            return data
        return None
    def _api_call(self, url, options):
        net = getattr(self, "net", None)
        if net is not None and hasattr(net, "req"):
            for opts in (options, self._fetch_headers(options)):
                try:
                    resp = net.req(url, opts)
                except Exception:
                    resp = None
                    break
                if not isinstance(resp, dict):
                    break
                if resp.get("error"):
                    break
                code = resp.get("code", 0)
                if not isinstance(code, int) or code < 200 or code >= 300:
                    if code == 403 and opts is options:
                        continue
                    break
                raw = resp.get("content", b"")
                if isinstance(raw, str):
                    raw = raw.encode("utf-8")
                data = self._parse_api_bytes(raw, resp.get("headers") or {})
                if data is not None:
                    return data
                break
        return self._api_call_fallback(url, options)
    def _api_call_fallback(self, url, options):
        headers = dict((options or {}).get("headers") or {})
        timeout = 8
        try:
            timeout = int((options or {}).get("timeout") or TIMEOUT_MS) / 1000.0
        except Exception:
            timeout = 8
        method = str((options or {}).get("method") or "GET").upper()
        body = (options or {}).get("data")
        sess = self._get_session()
        for attempt in (1, 2):
            hdrs = dict(headers)
            if attempt == 2:
                hdrs["Sec-Fetch-Site"] = "same-origin"
                hdrs["Sec-Fetch-Mode"] = "cors"
                hdrs["Sec-Fetch-Dest"] = "empty"
            code = 0
            raw = b""
            resp_headers = {}
            if sess is not None:
                try:
                    if method == "POST":
                        r = sess.post(url, json=body, headers=hdrs, timeout=timeout)
                    else:
                        r = sess.get(url, headers=hdrs, timeout=timeout)
                    code = int(r.status_code or 0)
                    raw = r.content or b""
                    resp_headers = dict(r.headers or {})
                except Exception:
                    code = 0
            if code == 0:
                try:
                    data_bytes = None
                    if method == "POST":
                        data_bytes = json.dumps(body).encode("utf-8")
                    req = urllib.request.Request(url, data=data_bytes, headers=hdrs, method=method)
                    with self._get_opener().open(req, timeout=timeout) as resp:
                        code = int(resp.status or 0)
                        raw = resp.read()
                        resp_headers = dict(resp.headers or {})
                except urllib.error.HTTPError as e:
                    code = int(e.code or 0)
                    try:
                        raw = e.read() or b""
                    except Exception:
                        raw = b""
                    try:
                        resp_headers = dict(e.headers or {})
                    except Exception:
                        resp_headers = {}
                except Exception:
                    code = 0
            if code < 200 or code >= 300:
                if code == 403 and attempt == 1:
                    continue
                return None
            data = self._parse_api_bytes(raw, resp_headers)
            if data is not None:
                return data
            return None
        return None
    def _api_get(self, path, prefer_proxy=False):
        for h in self._api_hosts(prefer_proxy):
            url = h.rstrip("/") + "/" + path.lstrip("/")
            data = self._api_call(url, {
                "headers": self._api_headers(),
                "timeout": TIMEOUT_MS,
                "buffer": 3,
            })
            if data is not None:
                return data
        return {}
    def _api_post(self, path, body):
        headers = self._api_headers()
        headers["Content-Type"] = "application/json"
        for h in self._api_hosts(False):
            url = h.rstrip("/") + "/" + path.lstrip("/")
            data = self._api_call(url, {
                "method": "POST",
                "postType": "json",
                "data": body,
                "headers": headers,
                "timeout": TIMEOUT_MS,
                "buffer": 3,
            })
            if data is not None:
                return data
        return {}
    def _format_poster(self, url):
        if not url:
            return ""
        raw = str(url).strip().replace("&amp;", "&")
        if raw.startswith("//"):
            return "https:" + raw
        if raw.startswith("/"):
            return self.host + raw
        return raw
    def _parse_items(self, raw_list):
        items = []
        if not isinstance(raw_list, list):
            return items
        for it in raw_list:
            if not isinstance(it, dict):
                continue
            name = str(it.get("title") or "").strip()
            if not name or _is_blocked(name):
                continue
            vid = str(it.get("id") or "").strip()
            if not vid:
                continue
            pic = self._format_poster(it.get("cover_url"))
            st = it.get("status")
            cnt = it.get("count") or 0
            remarks = ""
            if st == 1:
                remarks = "连载中"
            elif st == 0:
                remarks = "已完结"
            if cnt:
                remarks = (remarks + " · " if remarks else "") + str(cnt) + "集"
            clean = remarks.strip()
            final = (BRAND_AUTHOR + " | " + clean) if clean else BRAND_AUTHOR
            card = {
                "vod_id": vid,
                "vod_name": name,
                "vod_pic": pic,
                "vod_remarks": final,
            }
            if pic:
                card["style"] = {
                    "type": "rect",
                    "ratio": POSTER_RATIO,
                }
            if it.get("cat"):
                card["vod_class"] = str(it.get("cat"))
            items.append(card)
        return items
    def _fetch_list(self, cat, sub_type, sort_by, status, page):
        params = [
            ("sort", sort_by if sort_by else "comprehensive"),
            ("page", str(page)),
        ]
        if cat:
            params.append(("cat", cat))
        if sub_type:
            params.append(("type", sub_type))
        if status != "" and status is not None:
            params.append(("status", str(status)))
        data = self._api_get("category?" + urlencode(params), False)
        raw = data.get("data") if isinstance(data, dict) else None
        return self._parse_items(raw)
    def _page_form(self, page, items, limit):
        n = len(items)
        if n == 0:
            return {
                "list": [],
                "page": page,
                "pagecount": 1,
                "limit": limit,
                "total": 0,
            }
        if n >= limit:
            pagecount = page + 1
        else:
            pagecount = page
        total = (page - 1) * limit + n
        return {
            "list": items,
            "page": page,
            "pagecount": pagecount,
            "limit": limit,
            "total": total,
        }
    def homeContent(self, filter=False):
        classes = []
        for cid, name in CLASSES:
            classes.append({
                "type_id": cid,
                "type_name": name,
            })
        result = {
            "class": classes,
        }
        if filter:
            result["filters"] = FILTERS
        return result
    def homeVideoContent(self):
        items = self._fetch_list("", "", "popular", "", 1)
        return {
            "list": items,
        }
    def categoryContent(self, tid, pg, filter, extend):
        page = _page_num(pg)
        category_id = str(tid or "").strip() or "all"
        cat = "" if category_id == "all" else category_id
        ext = extend if isinstance(extend, dict) else {}
        sub_type = str(ext.get("type") or "").strip()
        sort_by = str(ext.get("sort") or "").strip() or "comprehensive"
        status_val = str(ext.get("status")).strip() if ext.get("status") is not None else ""
        if cat == "评书" and not sub_type:
            sub_type = "1"
        items = self._fetch_list(cat, sub_type, sort_by, status_val, page)
        return self._page_form(page, items, PAGE_SIZE)
    def searchContent(self, key, quick, pg="1"):
        keyword = str(key or "").strip()
        page = _page_num(pg)
        if not keyword or _is_blocked(keyword):
            return self._page_form(page, [], SEARCH_PAGE_SIZE)
        data = self._api_post("search", {
            "keyword": keyword,
            "page": page,
        })
        raw = None
        if isinstance(data, dict):
            if isinstance(data.get("results"), list):
                raw = data["results"]
            elif isinstance(data.get("data"), list):
                raw = data["data"]
        items = self._parse_items(raw)
        return self._page_form(page, items, SEARCH_PAGE_SIZE)
    def _fetch_chapters(self, album_id):
        data = self._api_get("chapters/" + str(album_id), True)
        chapters = []
        if isinstance(data, dict) and isinstance(data.get("chapters"), list):
            for c in data["chapters"]:
                if not isinstance(c, dict):
                    continue
                idx = c.get("index")
                if idx is None:
                    continue
                try:
                    idx_num = int(idx)
                except (TypeError, ValueError):
                    continue
                title = str(c.get("title") or ("第" + str(idx) + "集")).strip()
                chapters.append({
                    "index": idx_num,
                    "title": title,
                })
        chapters.sort(key=lambda x: x["index"])
        return chapters
    def _summary(self, body):
        lines = [
            "当前主站: " + self.host,
            "━" * 28,
        ]
        if body:
            lines.append(body)
        return "\n".join(lines)
    def _detail(self, raw):
        raw = str(raw)
        item_id = raw.strip()
        if not item_id:
            raise ValueError("Item not found")
        album = self._api_get("album/" + item_id, False)
        if not isinstance(album, dict) or not album.get("id"):
            album = self._api_get("album/" + item_id, True)
        if not isinstance(album, dict) or not album.get("id"):
            raise ValueError("Album not found")
        title = str(album.get("title") or "").strip()
        if _is_blocked(title):
            raise ValueError("Content blocked")
        author = str(album.get("author") or "").strip()
        teller = str(album.get("teller") or "").strip()
        pic = self._format_poster(album.get("cover_url"))
        synopsis = str(album.get("synopsis") or "").strip()
        typ = str(album.get("type") or "").strip()
        cat = str(album.get("cat") or "").strip()
        cnt = album.get("count") or 0
        try:
            total_count = int(cnt)
        except (TypeError, ValueError):
            total_count = 0
        st = album.get("status")
        status_txt = "连载中" if st == 1 else ("已完结" if st == 0 else "")
        genres = []
        if typ:
            genres.append(typ)
        if cat and cat != typ:
            genres.append(cat)
        chapters = []
        if total_count <= 400:
            chapters = self._fetch_chapters(item_id)
        ep_strs = []
        if chapters:
            for ch in chapters:
                ep_title = re.sub(r"[\$#\r\n\t]+", " ", ch["title"]).strip()
                if not ep_title:
                    ep_title = "第" + str(ch["index"]) + "集"
                ep_strs.append(ep_title + "$" + item_id + "@@" + str(ch["index"]))
        else:
            limit_n = total_count if total_count > 0 else 1
            if limit_n > 5000:
                limit_n = 5000
            for i in range(1, limit_n + 1):
                ep_strs.append("第" + str(i) + "集" + "$" + item_id + "@@" + str(i))
        if len(ep_strs) == 1:
            main_name = re.sub(r"[\$#\r\n\t]+", " ", title).strip()
            if main_name:
                ep_strs[0] = main_name + "$" + item_id + "@@" + ep_strs[0].split("@@")[-1]
        actor_info = teller
        if author and author != teller:
            actor_info = (author + " / " + teller) if teller else author
        clean_actor = re.sub(r"_免费听书|\|免费|免费收听", "", actor_info).strip()
        if synopsis:
            body = synopsis
        else:
            body_lines = [
                "标题：" + title,
                "分类：" + (",".join(genres) if genres else cat),
                "片源：" + LINE_NAME,
                "编号：" + item_id,
            ]
            body = "\n".join(body_lines)
        remarks_meta = (status_txt + (" · " + str(total_count) + "集" if total_count else "")).strip()
        final_remarks = (BRAND_AUTHOR + " · " + remarks_meta) if remarks_meta else BRAND_AUTHOR
        vod = {
            "vod_id": raw,
            "vod_name": title,
            "vod_pic": pic,
            "vod_bg": pic,
            "vod_background": pic,
            "vod_banner": pic,
            "vod_actor": clean_actor,
            "vod_director": "",
            "vod_class": ",".join(genres),
            "vod_remarks": final_remarks,
            "vod_content": self._summary(body),
            "vod_play_from": LINE_NAME,
            "vod_play_url": "#".join(ep_strs),
        }
        return vod
    def detailContent(self, ids):
        if not ids:
            return {
                "list": [],
            }
        if isinstance(ids, (list, tuple)):
            id_list = list(ids)
        else:
            id_list = [ids]
        vods = []
        for video_id in id_list:
            try:
                vods.append(self._detail(video_id))
            except ValueError as e:
                msg = str(e) or "页面请求失败"
                return {
                    "list": [],
                    "msg": msg,
                }
        return {
            "list": vods,
        }
    def playerContent(self, flag, id, vipFlags):
        if not isinstance(vipFlags, list):
            vipFlags = []
        parts = str(id or "").split("@@")
        album_id = parts[0] if parts else ""
        chapter_idx = 1
        if len(parts) > 1:
            try:
                chapter_idx = int(parts[1])
            except ValueError:
                chapter_idx = 1
        if not album_id:
            return {
                "parse": 0,
                "msg": "Missing album ID",
            }
        data = self._api_post("play", {
            "album_id": str(album_id),
            "chapter_idx": chapter_idx,
        })
        play_url = ""
        if isinstance(data, dict):
            play_url = str(data.get("play_url") or "").strip()
        headers = {
            "User-Agent": UA,
            "Referer": self.host + "/",
            "Origin": self.host,
        }
        if play_url and play_url.startswith("http"):
            return {
                "parse": 0,
                "url": play_url,
                "header": headers,
            }
        return {
            "parse": 1,
            "url": self.host + "/listening/album/" + album_id,
            "header": headers,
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
