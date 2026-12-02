#LissAV FongMi 蜘蛛 v1.0.0（Kavi，2026-12-02）
import re
import json
import base64
import gzip
import zlib
import html as html_lib
import http.cookiejar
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

TIMEOUT = 8
PROBE_TIMEOUT = 5
DEFAULT_UA = "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36"
DEFAULT_HOST = "https://madou8.pw"
LINE_NAME = "LissAV"

KNOWN_MIRRORS = [
    "https://madou8.pw",
    "https://lissav.sbs",
    "https://huangguo03.net",
    "https://lissav1.com"
]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def format_remarks(brand="LissAV", meta=""):
    clean_meta = str(meta or "").strip()
    clean_meta = re.sub(r"[\r\n\t]+", " ", clean_meta).strip()
    if clean_meta:
        return "%s | %s" % (brand, clean_meta)
    return brand


class Spider(BaseSpider):
    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self.defaultHost = DEFAULT_HOST
        self.siteUrl = self.defaultHost
        self._ua = DEFAULT_UA
        self.options = {}
        self._sess = None
        self._opener = None
        self._mirror_idx = 0

    def getName(self):
        return "LissAV"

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
        self.options = opts
        host = opts.get("host")
        if isinstance(host, str) and host.strip().startswith("http"):
            self.siteUrl = host.strip().rstrip("/")
            self.defaultHost = self.siteUrl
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
                _NoRedirect(),
                urllib.request.HTTPSHandler(context=ctx))
        return self._opener

    def _request(self, url, headers=None, fetch_headers=False):
        base = {
            "User-Agent": DEFAULT_UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip",
            "Referer": self.siteUrl + "/",
        }
        if isinstance(headers, dict):
            base.update(headers)
        if requests is not None:
            try:
                r = self._session().get(url, headers=base, timeout=TIMEOUT, allow_redirects=False)
                if r.status_code == 403 and not fetch_headers:
                    retry = dict(base)
                    retry["Origin"] = self.siteUrl
                    retry["Sec-Fetch-Site"] = "same-origin"
                    retry["Sec-Fetch-Mode"] = "cors"
                    retry["Sec-Fetch-Dest"] = "empty"
                    r2 = self._session().get(url, headers=retry, timeout=TIMEOUT, allow_redirects=False)
                    if r2.status_code != 403:
                        r = r2
                return {"code": r.status_code, "content": r.content, "headers": dict(r.headers)}
            except Exception:
                pass
        try:
            req = urllib.request.Request(url, headers=base)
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

    def _to_int(self, value, default=1):
        try:
            return int(str(value).strip())
        except Exception:
            return default

    def _decode_bytes(self, raw, headers=None):
        if not raw:
            return ""
        enc = ""
        if isinstance(headers, dict):
            enc = self._header_value(headers, "Content-Encoding")
        data = raw
        if data.startswith(b"\x1f\x8b") or enc == "gzip":
            try:
                data = gzip.decompress(data)
            except Exception:
                pass
        elif enc == "deflate":
            try:
                data = zlib.decompress(data)
            except Exception:
                try:
                    data = zlib.decompress(data, -zlib.MAX_WBITS)
                except Exception:
                    pass
        try:
            return data.decode("utf-8")
        except Exception:
            return data.decode("latin1", errors="ignore")

    def _header_value(self, headers, name):
        if not isinstance(headers, dict):
            return ""
        for key, value in headers.items():
            if str(key).lower() == name.lower():
                if isinstance(value, list):
                    if value:
                        return str(value[0])
                    return ""
                return str(value)
        return ""

    def _is_first_page_bounce(self, req_url, loc_url):
        req_path = urllib.parse.urlparse(req_url).path
        loc_path = urllib.parse.urlparse(loc_url).path
        m = re.search(r"/page/\d+/?$", req_path)
        if not m:
            return False
        base = req_path[:m.start()].rstrip("/")
        return loc_path.rstrip("/") == base

    def _refresh_site_url_from_mirrors(self):
        candidates = []
        if self.siteUrl and self.siteUrl not in candidates:
            candidates.append(self.siteUrl)
        for host in KNOWN_MIRRORS:
            if host not in candidates:
                candidates.append(host)
        if not candidates:
            self.siteUrl = self.defaultHost
            return False
        for _n in range(len(candidates)):
            host = candidates[self._mirror_idx % len(candidates)]
            self._mirror_idx = (self._mirror_idx + 1) % len(candidates)
            if host == self.siteUrl:
                continue
            try:
                res = self._request(host + "/status.html", headers={"User-Agent": self._ua}, fetch_headers=True)
            except Exception:
                continue
            if 200 <= res.get("code", 0) < 300:
                self.siteUrl = host
                return True
        self.siteUrl = self.defaultHost
        return False

    def _fetch_once(self, target_url, referer=""):
        if target_url.startswith("//"):
            target_url = "https:" + target_url
        elif target_url.startswith("/"):
            target_url = self.siteUrl + target_url
        headers = {
            "User-Agent": self._ua,
            "Referer": referer if referer else (self.siteUrl + "/asian/zh-CN"),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip, deflate",
            "Connection": "keep-alive"
        }
        current_url = target_url
        for _hop in range(4):
            try:
                resp = self._request(current_url, headers=headers)
            except Exception as e:
                return {
                    "code": -1,
                    "text": "",
                    "bytes": b"",
                    "content": b"",
                    "err": str(e),
                    "final_url": current_url,
                    "bounced": False
                }
            code = resp.get("code", 0)
            raw = resp.get("content", b"")
            if isinstance(raw, str):
                raw = raw.encode("utf-8")
            headers_out = resp.get("headers") or {}
            if code in (301, 302, 303, 307, 308):
                loc = self._header_value(headers_out, "Location")
                if not loc:
                    return {
                        "code": code,
                        "text": "",
                        "bytes": b"",
                        "content": b"",
                        "err": "redirect without Location",
                        "final_url": current_url,
                        "bounced": False
                    }
                loc_url = urllib.parse.urljoin(current_url, loc)
                if self._is_first_page_bounce(current_url, loc_url):
                    return {
                        "code": code,
                        "text": "",
                        "bytes": b"",
                        "content": b"",
                        "err": "first-page bounce",
                        "final_url": loc_url,
                        "bounced": True
                    }
                current_url = loc_url
                continue
            text = self._decode_bytes(raw, headers_out)
            return {
                "code": code,
                "text": text,
                "bytes": raw,
                "content": raw,
                "headers": headers_out,
                "err": "" if 200 <= code < 300 else "HTTP %s" % code,
                "final_url": current_url,
                "bounced": False
            }
        return {
            "code": -1,
            "text": "",
            "bytes": b"",
            "content": b"",
            "err": "too many redirects",
            "final_url": current_url,
            "bounced": False
        }

    def _fetch(self, target_url, referer=""):
        if not target_url:
            return {
                "code": 0,
                "text": "",
                "bytes": b"",
                "content": b"",
                "headers": {},
                "err": "",
                "final_url": "",
                "bounced": False
            }
        res = self._fetch_once(target_url, referer=referer)
        if res.get("bounced"):
            return res
        if 200 <= res.get("code", 0) < 300:
            return res
        if res.get("code") in (404, 451, 502, 503):
            old_host = urllib.parse.urlparse(self.siteUrl).netloc
            if self._refresh_site_url_from_mirrors():
                new_host = urllib.parse.urlparse(self.siteUrl).netloc
                if new_host and new_host != old_host:
                    parsed = urllib.parse.urlparse(str(target_url))
                    if parsed.netloc:
                        retry_url = urllib.parse.urlunparse(
                            parsed._replace(netloc=new_host)
                        )
                    else:
                        retry_url = str(target_url)
                    return self._fetch_once(retry_url, referer=referer)
        return self._fetch_once(target_url, referer=referer)

    def _fetch_json(self, target_url, referer=""):
        if not target_url:
            return {}
        if target_url.startswith("//"):
            target_url = "https:" + target_url
        elif target_url.startswith("/"):
            target_url = self.siteUrl + target_url
        headers = {
            "User-Agent": self._ua,
            "Referer": referer if referer else (self.siteUrl + "/asian/zh-CN"),
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "X-Requested-With": "XMLHttpRequest",
            "Accept-Encoding": "gzip, deflate",
            "Connection": "keep-alive"
        }
        res = None
        for _attempt in range(2):
            try:
                res = self._request(target_url, headers=headers)
            except Exception:
                res = None
                continue
            if not res or not 200 <= res.get("code", 0) < 300:
                res = None
                continue
            break
        if not res:
            return {}
        raw = res.get("content", b"")
        if isinstance(raw, str):
            raw = raw.encode("utf-8")
        try:
            text = raw.decode("utf-8")
        except Exception:
            text = raw.decode("latin1", errors="ignore")
        try:
            data = json.loads(text)
        except Exception:
            return {}
        if isinstance(data, dict):
            return data
        return {}

    def homeContent(self, filter):
        classes = [
            {"type_name": "今日热门", "type_id": "/asian/zh-CN/videos/hot/today"},
            {"type_name": "最近更新", "type_id": "/asian/zh-CN/videos/recent"},
            {"type_name": "新作上市", "type_id": "/asian/zh-CN/videos/new-releases"},
            {"type_name": "无码流出", "type_id": "/asian/zh-CN/videos/tag/无码流出"},
            {"type_name": "中文字幕", "type_id": "/asian/zh-CN/videos/tag/中文字幕"},
            {"type_name": "巨乳", "type_id": "/asian/zh-CN/videos/tag/巨乳"},
            {"type_name": "人妻", "type_id": "/asian/zh-CN/videos/tag/人妻"},
            {"type_name": "熟女", "type_id": "/asian/zh-CN/videos/tag/熟女"},
            {"type_name": "丝袜", "type_id": "/asian/zh-CN/videos/tag/丝袜"}
        ]
        result = {"class": classes}
        if filter:
            result["filters"] = {}
        return result

    def homeVideoContent(self):
        res = self._fetch("/asian/zh-CN/videos/recent")
        if res.get("bounced"):
            return {"list": []}
        return {"list": self._parse_vod_list(res.get("text", ""))}

    def _abs_url(self, url):
        if not url:
            return ""
        url = url.strip()
        if url.startswith("http"):
            return url
        if url.startswith("//"):
            return "https:" + url
        return urllib.parse.urljoin(self.siteUrl + "/", url.lstrip("/"))

    @staticmethod
    def _mime_of(data):
        if data[:3] == b"\xff\xd8\xff":
            return "image/jpeg"
        if data[:4] == b"\x89PNG":
            return "image/png"
        if data[:4] == b"GIF8":
            return "image/gif"
        if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            return "image/webp"
        return ""

    def _proxy_pic(self, url):
        url = self._abs_url(url)
        if not url:
            return ""
        try:
            return self.proxyUrl({"type": "img", "url": url})
        except Exception:
            return "%s@Referer=%s@User-Agent=%s" % (
                url,
                self.siteUrl + "/",
                urllib.parse.quote(self._ua, safe="")
            )

    @staticmethod
    def _clean_title(text):
        if not text:
            return ""
        clean = html_lib.unescape(str(text))
        clean = re.sub(r"<[^>]+>", "", clean).strip()
        if clean.startswith("麻豆视频"):
            clean = clean[len("麻豆视频"):].strip()
            clean = clean.lstrip("|").strip()
            clean = clean.lstrip("|-").strip()
        for suffix in ("- LissAV", "| LissAV", "LissAV"):
            if clean.endswith(suffix):
                clean = clean[:-len(suffix)].strip()
        return clean.strip(" -|_")

    @staticmethod
    def _clean_ep_name(text):
        clean = str(text or "").strip()
        clean = clean.replace("@@@", " ")
        clean = re.sub(r"[$#\r\n\t]+", " ", clean).strip()
        return clean

    @staticmethod
    def _same_video(a, b):
        return str(a or "").strip() == str(b or "").strip()

    def _vod_id_for_path(self, path):
        m = re.match(
            r"^/(domestic|asian)/zh-CN/video/(vid|cid)/([^/?#]+)",
            str(path or "").strip()
        )
        if not m:
            return ""
        return "vod/%s/%s/%s" % (m.group(1), m.group(2), m.group(3))

    def _path_for_vod_id(self, vod_id):
        m = re.match(
            r"^vod/(domestic|asian)/(vid|cid)/([^/?#]+)$",
            str(vod_id or "").strip()
        )
        if not m:
            return ""
        return "/%s/zh-CN/video/%s/%s" % (m.group(1), m.group(2), m.group(3))

    def _pick_duration(self, html_text, start):
        window = html_text[start:start + 1200]
        cut = window.find("streamit-video-card")
        if cut >= 0:
            window = window[:cut]
        found = re.search(r"(\d{1,2}:\d{2}(?::\d{2})?)", window)
        if found:
            return found.group(1)
        return ""

    def _parse_vod_list(self, html_text):
        cards = []
        if not html_text:
            return cards
        pattern = re.compile(
            r'<a[^>]+href=["\'](/[^"\']*/video/(?:cid|vid)/[^"\']*)["\'][^>]*>([\s\S]*?)</a>',
            re.I
        )
        seen = set()
        for match in pattern.finditer(html_text):
            href = match.group(1)
            block = match.group(2)
            path = urllib.parse.urlparse(href).path
            vod_id = self._vod_id_for_path(path)
            if not vod_id:
                continue
            if vod_id in seen:
                continue
            block_low = block.lower()
            if any(
                bad in block_low for bad in (
                    "9527.men",
                    "9527",
                    "迁移至",
                    "迁往",
                    "迁至",
                    "新网址",
                    "地址发布",
                    "永久回家"
                )
            ):
                continue
            img_src = ""
            for pat in (
                r"""src=["']([^"']+)["']""",
                r"""data-src=["']([^"']+)["']""",
                r"""data-original=["']([^"']+)["']"""
            ):
                m = re.search(pat, block, re.I)
                if not m:
                    continue
                candidate = m.group(1).strip()
                if candidate.endswith(".svg"):
                    continue
                if "data:image" in candidate.lower():
                    continue
                if any(
                    bad in candidate.lower() for bad in (
                        "9527",
                        "banner",
                        "notice",
                        "ad_"
                    )
                ):
                    continue
                img_src = candidate
                break
            if not img_src:
                continue
            title_m = re.search(r"""title=["']([^"']+)["']""", block, re.I)
            if not title_m:
                title_m = re.search(r"""alt=["']([^"']+)["']""", block, re.I)
            title = title_m.group(1).strip() if title_m else ""
            if not title:
                clean_inner = re.sub(r"<[^>]+>", "", block).strip()
                if clean_inner:
                    title = clean_inner.split("\n")[0].strip()
            if not title:
                continue
            title = html_lib.unescape(title)
            title_low = title.lower()
            if any(
                bad in title_low for bad in (
                    "9527",
                    "迁移",
                    "新网址",
                    "导航",
                    "地址发布"
                )
            ):
                continue
            seen.add(vod_id)
            duration = self._pick_duration(html_text, match.end())
            cards.append({
                "vod_id": vod_id,
                "vod_name": title,
                "vod_pic": self._proxy_pic(img_src),
                "vod_remarks": format_remarks("LissAV", duration),
                "style": {"type": "rect", "ratio": 1.78}
            })
        return cards

    def _page(self, cards, pg, limit=12):
        pg = self._to_int(pg, 1)
        if pg < 1:
            pg = 1
        if not cards:
            return {
                "list": [],
                "page": pg,
                "pagecount": 1,
                "limit": limit,
                "total": 0
            }
        return {
            "list": cards,
            "page": pg,
            "pagecount": pg + 1,
            "limit": limit,
            "total": len(cards)
        }

    def categoryContent(self, tid, pg, filter, extend):
        page_num = self._to_int(pg, 1)
        if page_num < 1:
            page_num = 1
        path = str(tid or "").strip().strip("/")
        if not (path.startswith("asian/") or path.startswith("domestic/")):
            path = "asian/zh-CN/" + path
        encoded_path = urllib.parse.quote(
            urllib.parse.unquote(path),
            safe="/:%"
        )
        if page_num > 1:
            req_url = "/%s/page/%d" % (encoded_path, page_num)
        else:
            req_url = "/%s" % encoded_path
        res = self._fetch(req_url)
        if res.get("bounced"):
            return self._page([], page_num)
        cards = self._parse_vod_list(res.get("text", ""))
        return self._page(cards, page_num)

    def searchContent(self, key, quick, pg="1"):
        page_num = self._to_int(pg, 1)
        if page_num < 1:
            page_num = 1
        keyword = str(key or "").strip()
        if not keyword:
            return self._page([], page_num)
        encoded_key = urllib.parse.quote(keyword)
        if page_num > 1:
            search_url = "/asian/zh-CN/videos/search/%s/page/%d" % (
                encoded_key,
                page_num
            )
        else:
            search_url = "/asian/zh-CN/videos/search/%s" % encoded_key
        res = self._fetch(search_url)
        if res.get("bounced"):
            return self._page([], page_num)
        cards = self._parse_vod_list(res.get("text", ""))
        return self._page(cards, page_num)

    def _extract_recs(self, html_text, self_path):
        recs = []
        category = ""
        if not html_text:
            return recs, category
        marker = 'data-streamit-rec-tab-panel="video"'
        idx = html_text.find(marker)
        if idx < 0:
            return recs, category
        window = html_text[idx:idx + 20000]
        next_tab = window.find('data-streamit-rec-tab-panel=', len(marker))
        if next_tab > 0:
            window = window[:next_tab]
        seen = set()
        for m in re.finditer(
            r"""<a[^>]+href=["']([^"']+)["'][^>]*>([\s\S]*?)</a>""",
            window,
            re.I
        ):
            href = m.group(1).strip()
            inner = re.sub(r"<[^>]+>", "", m.group(2)).strip()
            inner = html_lib.unescape(inner)
            path = urllib.parse.urlparse(href).path
            if "/videos/genre/" in path and inner == "更多":
                category = urllib.parse.unquote(path.rstrip("/").split("/")[-1])
                continue
            vid = self._vod_id_for_path(path)
            if not vid:
                continue
            if self_path and self._same_video(path, self_path):
                continue
            if vid in seen:
                continue
            if not inner:
                continue
            seen.add(vid)
            title = self._clean_ep_name(inner)
            if not title:
                continue
            recs.append((vid, title))
        return recs, category

    def _brand_head(self):
        host = self.siteUrl.replace("https://", "").replace("http://", "")
        return [
            "当前主站：" + host,
            "━" * 28,
            "━" * 7
        ]

    def _detail(self, video_id):
        raw_id = str(video_id or "").strip()
        if not raw_id:
            return {"list": [], "msg": "缺少影片 ID"}
        target_path = self._path_for_vod_id(raw_id)
        cached_title = ""
        if not target_path and raw_id.startswith("pkg_"):
            try:
                b64_str = raw_id[4:]
                pad = len(b64_str) % 4
                if pad:
                    b64_str += "=" * (4 - pad)
                pkg = json.loads(
                    base64.urlsafe_b64decode(
                        b64_str.encode("utf-8")
                    ).decode("utf-8")
                )
                target_path = str(pkg.get("url", ""))
                cached_title = str(pkg.get("title", ""))
            except Exception:
                target_path = ""
        if not target_path and raw_id.startswith("/"):
            target_path = raw_id
        if not target_path:
            return {"list": [], "msg": "无效的影片 ID"}
        res = self._fetch(target_path)
        html_text = res.get("text", "")
        if res.get("code", 0) != 200 or not html_text:
            return {"list": [], "msg": "详情页拉取失败"}
        vod_name = cached_title
        if not vod_name:
            m_title = re.search(
                r"<title>(.*?)</title>",
                html_text,
                re.I | re.S
            )
            if m_title:
                vod_name = self._clean_title(m_title.group(1))
        if not vod_name:
            m_og = re.search(
                r"""property=["']og:title["'][^>]+content=["']([^"']+)["']""",
                html_text,
                re.I
            )
            if m_og:
                vod_name = self._clean_title(m_og.group(1))
        if not vod_name:
            m_h1 = re.search(
                r"<h1[^>]*>([\s\S]*?)</h1>",
                html_text,
                re.I
            )
            if m_h1:
                vod_name = self._clean_title(m_h1.group(1))
        if not vod_name:
            vod_name = "日本精选视频"
        vod_pic_raw = ""
        cover_m = re.search(
            r"""<video[^>]+poster=["']([^"']+)["']""",
            html_text,
            re.I
        )
        if not cover_m:
            cover_m = re.search(
                r"""property=["']og:image["'][^>]+content=["']([^"']+)["']""",
                html_text,
                re.I
            )
        if cover_m:
            vod_pic_raw = self._abs_url(cover_m.group(1).strip())
        actor_matches = re.findall(
            r"""<a[^>]+href=["'](?:[^"']*/actors/[^"']*)["'][^>]*>([\s\S]*?)</a>""",
            html_text,
            re.I
        )
        actors = []
        for a in actor_matches:
            name = re.sub(r"<[^>]+>", "", a).strip()
            if name:
                actors.append(name)
        actor_str = ", ".join(actors)
        desc = ""
        desc_m = re.search(
            r"""<meta\s+name=["']description["']\s+content=["']([^"']*)["']""",
            html_text,
            re.I
        )
        if desc_m:
            desc = html_lib.unescape(desc_m.group(1)).strip()
            desc = re.sub(r"<[^>]+>", "", desc).strip()
        m_api = re.search(
            r"""var\s+streamApi\s*=\s*["']([^"']+)["']""",
            html_text
        )
        stream_endpoint = m_api.group(1) if m_api else ""
        m_uid = re.search(
            r"""var\s+videoUid\s*=\s*["']([^"']+)["']""",
            html_text
        )
        video_uid = m_uid.group(1) if m_uid else ""
        real_m3u8 = ""
        if video_uid and stream_endpoint:
            sep = "&" if "?" in stream_endpoint else "?"
            api_url = "%s%svideo_uid=%s" % (
                stream_endpoint,
                sep,
                video_uid
            )
            stream_data = self._fetch_json(
                api_url,
                referer=self.siteUrl + target_path
            )
            playlist = stream_data.get("playlist", [])
            if isinstance(playlist, list) and playlist:
                first_item = playlist[0]
                if isinstance(first_item, dict):
                    real_m3u8 = str(first_item.get("url", "")).strip()
            if not real_m3u8:
                m3u8_matches = re.findall(
                    r"https?://[^\s\"'<>]+\.m3u8[^\s\"'<>]*",
                    json.dumps(stream_data)
                )
                if m3u8_matches:
                    real_m3u8 = m3u8_matches[0]
        recs, category = self._extract_recs(html_text, target_path)
        if desc:
            lines = self._brand_head()
            lines.append(desc)
            content = "\n".join(lines)
        else:
            lines = self._brand_head()
            lines.append("片名：" + vod_name)
            if category:
                lines.append("分类：" + category)
            lines.append("片源：" + "LissAV")
            lines.append("编号：" + raw_id)
            if recs:
                rec_names = []
                for _vid, rec_title in recs[:6]:
                    rec_names.append(rec_title)
                lines.append("相关推荐：" + "、".join(rec_names))
            content = "\n".join(lines)
        content = content.replace("导演", "")
        content = content.replace("&", "&amp;")
        content = content.replace("<", "&lt;")
        content = content.replace(">", "&gt;")
        episodes = []
        if real_m3u8:
            episodes.append("正片完整版$" + real_m3u8)
        else:
            script_videos = re.findall(
                r"""["'](https?:\\?/\\?/[^"']+\.(?:m3u8|mp4)[^"']*)["']""",
                html_text,
                re.I
            )
            for idx, sv in enumerate(script_videos, 1):
                clean_url = sv.replace("\\/", "/")
                episodes.append("备用线路%d$%s" % (idx, clean_url))
        for rec_vid, rec_title in recs:
            name = self._clean_ep_name(rec_title)
            if not name:
                continue
            value = rec_vid + "@@@" + name
            episodes.append(name + "$" + value)
        if not episodes:
            return {"list": [], "msg": "播放地址未返回"}
        vod = {
            "vod_id": raw_id,
            "vod_name": vod_name,
            "vod_pic": self._proxy_pic(vod_pic_raw),
            "vod_bg": vod_pic_raw,
            "vod_background": vod_pic_raw,
            "vod_banner": vod_pic_raw,
            "vod_remarks": format_remarks("LissAV", ""),
            "vod_actor": actor_str,
            "vod_director": "",
            "vod_content": content,
            "vod_play_from": "LissAV专线",
            "vod_play_url": "#".join(episodes),
            "style": {"type": "rect", "ratio": 1.78}
        }
        if category:
            vod["type_name"] = category
        return {"list": [vod]}

    def detailContent(self, ids):
        if not ids:
            return {"list": []}
        responses = []
        for video_id in ids:
            responses.append(self._detail(video_id))
        for response in responses:
            if not response.get("list"):
                return {
                    "list": [],
                    "msg": response.get("msg", "详情解析失败")
                }
        merged = []
        for response in responses:
            for item in response["list"]:
                merged.append(item)
        return {"list": merged}

    def _resolve_play_url(self, vod_id):
        res = self._detail(vod_id)
        items = res.get("list") or []
        if not items:
            return ""
        play_url = str(items[0].get("vod_play_url") or "")
        if not play_url:
            return ""
        first = play_url.split("#")[0]
        if "$" not in first:
            return ""
        value = first.split("$", 1)[1].strip()
        if "@@@" in value:
            value = value.split("@@@", 1)[0].strip()
        if value.startswith("http"):
            return value
        return ""

    @staticmethod
    def _has_media_suffix(url):
        path = urllib.parse.urlparse(str(url or "")).path.lower()
        for suffix in (".m3u8", ".mp4", ".flv", ".mkv", ".avi", ".ts", ".mpd"):
            if path.endswith(suffix):
                return True
        return False

    def playerContent(self, flag, id, vipFlags):
        if not isinstance(vipFlags, list):
            vipFlags = []
        raw_id = str(id or "").strip()
        if "@@@" in raw_id:
            raw_id = raw_id.split("@@@", 1)[0].strip()
        headers = {
            "User-Agent": self._ua,
            "Referer": self.siteUrl + "/",
            "Origin": self.siteUrl
        }
        if raw_id.startswith("http") and self._has_media_suffix(raw_id):
            return {"parse": 0, "url": raw_id, "header": headers}
        if raw_id.startswith("vod/"):
            url = self._resolve_play_url(raw_id)
            if not url:
                return {"parse": 0, "msg": "播放地址未返回"}
            result = {"parse": 0, "url": url, "header": headers}
            if not self._has_media_suffix(url):
                result["format"] = "hls"
            return result
        return {"parse": 0, "msg": "无效的播放 ID"}

    def proxy(self, params):
        if not isinstance(params, dict):
            params = {}
        url = str(params.get("url", "") or "").strip()
        if not url.startswith("http"):
            return [400, "text/plain", b"bad url"]
        try:
            resp = self._request(url, headers={
                "User-Agent": self._ua,
                "Referer": self.siteUrl + "/",
                "Accept": "*/*"
            })
        except Exception:
            return [502, "text/plain", b"proxy fetch failed"]
        code = resp.get("code", 0)
        if not 200 <= code < 300:
            return [502, "text/plain", b"proxy upstream error"]
        raw = resp.get("content", b"")
        if isinstance(raw, str):
            raw = raw.encode("utf-8")
        if len(raw) > 20 * 1024 * 1024:
            return [502, "text/plain", b"body over 20MiB"]
        mime = self._mime_of(raw)
        if not mime:
            return [404, "text/plain", b"bad image data"]
        return [200, mime, raw]

    def action(self, action):
        if isinstance(action, dict):
            return {"msg": "ok"}
        if action == "toast":
            return {"msg": "当前有效主站: %s" % self.siteUrl}
        return {"msg": "ok"}

    def liveContent(self, url=""):
        return ""

    def manualVideoCheck(self):
        return False

    def isVideoFormat(self, url):
        path = urllib.parse.urlparse(str(url or "")).path.lower()
        for suffix in (".m3u8", ".mp4", ".flv", ".mkv", ".avi", ".ts", ".mpd"):
            if path.endswith(suffix):
                return True
        return False

    def destroy(self):
        self.options = {}
        return None
