# -*- coding: utf-8 -*-
"""妻社 7she9.com — FongMi Python spider.

原理（2026-12-01 实测）：
- 站点是 uni-app H5 单页应用，接口全部走同源明文 JSON：GET /api/...，
  无登录、无加密、无签名、无 Cloudflare，游客直接调。
- 分类来自 /api/qsconfig/init 的 homeTabs（动态取，失败用内置 fallback）；
  视频总表用 threadList content_type=video；版块用 fid（= source_fid）。
- 详情 /api/qsthread/detail：attachData 里 viewType=video 的附件是视频，
  带 aid / url（直链 .mov）/ play_alts（m3u8）；viewType=image 的是图片。
- 播放走 /api/qsvideo/m3u8?id=<aid>&r=<时间戳>：服务器现转 HLS，
  返回真 manifest，分片在 7she1.com 带 sig 参数；失效时调
  /api/qsvideo/refresh 刷新一次，再不行退到 videoPlay 的 defurl / 直链。
- 封面是相对路径 /uploads/...，前面拼站址就是真 JPEG；无需解密，
  所以不需要像含羞草那样起本机转播服务。
"""
import json
import re
import ssl
import time
import urllib.parse
import urllib.request
import http.cookiejar

try:
    import requests
except ImportError:  # pragma: no cover
    requests = None

try:
    from base.spider import Spider
except ImportError:  # pragma: no cover
    class Spider(object):
        pass

_SITE = "https://www.7she9.com"
_UA = ("Mozilla/5.0 (Linux; Android 14; Redmi K70) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36")
_PAGE_LEN = 10

# config 拉不到时的内置分类：(type_id, type_name)
_FALLBACK_TABS = [
    ("tab:recommend", "推荐"),
    ("tab:circle", "妻社圈"),
    ("tab:tree", "妻社树洞"),
    ("tab:bang", "母狗公示榜"),
    ("video", "全部视频"),
]


def _abs_url(url):
    """相对地址拼站址；// 开头补 https:；绝对地址原样返回。"""
    if not url:
        return ""
    u = str(url).strip()
    if not u:
        return ""
    if u.startswith("//"):
        return "https:" + u
    if u.startswith("http://") or u.startswith("https://"):
        return u
    if u.startswith("/"):
        return _SITE + u
    return _SITE + "/" + u


def _fmt_num(n):
    try:
        n = int(n)
    except Exception:
        return ""
    if n >= 10000:
        return "%.1f万" % (n / 10000.0)
    return str(n)


class Spider(Spider):
    def getName(self):
        return "妻社"

    def init(self, extend=""):
        self._opener = None
        self._sess = None
        self._cfg = None
        return {"code": 0, "msg": "init ok"}

    # ---- 网络 ----
    def _opener_get(self):
        if self._opener is None:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            cj = http.cookiejar.CookieJar()
            handlers = [
                urllib.request.HTTPCookieProcessor(cj),
                urllib.request.HTTPSHandler(context=ctx),
            ]
            self._opener = urllib.request.build_opener(*handlers)
        return self._opener

    def _get(self, path, params=None, timeout=20):
        """GET JSON；成功 code==1 返回 data，失败返回 {}。"""
        url = _SITE + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        headers = {"User-Agent": _UA, "Content-Type": "application/json"}
        # requests 优先（个别 host 上 urllib 会 TLS 失败），urllib 兜底
        if requests is not None:
            try:
                r = requests.get(url, headers=headers, timeout=timeout)
                if r.status_code == 200:
                    d = r.json()
                    if isinstance(d, dict) and d.get("code") == 1:
                        return d.get("data") or {}
                    return {}
            except Exception:
                pass
        try:
            req = urllib.request.Request(url, headers=headers, method="GET")
            with self._opener_get().open(req, timeout=timeout) as resp:
                raw = resp.read()
            d = json.loads(raw.decode("utf-8", "ignore"))
            if isinstance(d, dict) and d.get("code") == 1:
                return d.get("data") or {}
            return {}
        except Exception:
            return {}

    def _post(self, path, body, timeout=20):
        url = _SITE + path
        headers = {"User-Agent": _UA, "Content-Type": "application/json"}
        data = json.dumps(body).encode("utf-8")
        if requests is not None:
            try:
                r = requests.post(url, json=body, headers=headers, timeout=timeout)
                if r.status_code == 200:
                    d = r.json()
                    if isinstance(d, dict) and d.get("code") == 1:
                        return d.get("data") or {}
                    return {}
            except Exception:
                pass
        try:
            req = urllib.request.Request(url, data=data, headers=headers, method="POST")
            with self._opener_get().open(req, timeout=timeout) as resp:
                raw = resp.read()
            d = json.loads(raw.decode("utf-8", "ignore"))
            if isinstance(d, dict) and d.get("code") == 1:
                return d.get("data") or {}
            return {}
        except Exception:
            return {}

    def _config(self):
        if self._cfg is None:
            self._cfg = self._get("/api/qsconfig/init", {"r": int(time.time() * 1000)})
        return self._cfg or {}

    # ---- 列表项 ----
    def _vod(self, t):
        tid = t.get("id")
        name = (t.get("subject") or "").strip()
        if not tid or not name:
            return None
        remarks = []
        if t.get("content_type") == "video":
            remarks.append("视频")
        see = _fmt_num(t.get("views"))
        if see:
            remarks.append("浏览 " + see)
        likes = _fmt_num(t.get("likes"))
        if likes:
            remarks.append("赞 " + likes)
        return {
            "vod_id": str(tid),
            "vod_name": name,
            "vod_pic": _abs_url(t.get("cover") or ""),
            "vod_remarks": " · ".join(remarks),
        }

    def _list(self, items):
        out = []
        seen = set()
        for t in items or []:
            item = self._vod(t)
            if item and item["vod_id"] not in seen:
                seen.add(item["vod_id"])
                out.append(item)
        return out

    def _page(self, data, pg):
        """hasMore 只有 true/false，用 pg+1 / pg 当 pagecount。"""
        has_more = bool(data.get("hasMore"))
        return {
            "list": self._list(data.get("list") or []),
            "page": pg,
            "pagecount": pg + 1 if has_more else pg,
            "limit": 90,
            "total": 0,
        }

    # ---- TVBox 接口 ----
    def homeContent(self, filter):
        classes = []
        cfg = self._config()
        tabs = cfg.get("homeTabs") or []
        for tb in tabs:
            mark = (tb.get("mark") or "").strip()
            name = (tb.get("name") or "").strip()
            if not mark or not name:
                continue
            if mark == "follow":
                continue  # 关注要登录，游客看不到
            classes.append({"type_id": "tab:" + mark, "type_name": name})
        classes.append({"type_id": "video", "type_name": "全部视频"})
        for g in cfg.get("navGridVideo") or []:
            title = (g.get("title") or "").strip()
            fid = 0
            page_url = g.get("page_url") or ""
            m = re.search(r"[?&]fid=(\d+)", page_url)
            if m:
                fid = int(m.group(1))
            elif g.get("source_fid"):
                try:
                    fid = int(g.get("source_fid"))
                except Exception:
                    fid = 0
            if title and fid:
                classes.append({"type_id": "fid:%d" % fid, "type_name": title})
        if not classes:
            classes = [{"type_id": tid, "type_name": name} for tid, name in _FALLBACK_TABS]
        # 首页 list 留空：避免播放器把首页内容另起一个“推荐”页，和分类重复
        return {"class": classes, "list": [], "filters": {}}

    def homeVideoContent(self):
        return {"list": []}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        tid = str(tid)
        if tid == "video":
            data = self._get("/api/qsthread/lists",
                             {"page": pg, "pageSize": _PAGE_LEN, "content_type": "video"})
        elif tid.startswith("tab:"):
            data = self._get("/api/qsthread/lists",
                             {"page": pg, "pageSize": _PAGE_LEN, "tab": tid[4:]})
        elif tid.startswith("fid:"):
            try:
                fid = int(tid[4:])
            except Exception:
                fid = 0
            data = self._get("/api/qsthread/lists",
                             {"page": pg, "pageSize": _PAGE_LEN, "fid": fid})
        else:
            data = self._get("/api/qsthread/lists",
                             {"page": pg, "pageSize": _PAGE_LEN, "tab": "recommend"})
        return self._page(data, pg)

    def detailContent(self, ids):
        try:
            tid = int(str(ids[0]).strip())
        except Exception:
            return {"list": []}
        d = self._get("/api/qsthread/detail", {"id": tid})
        if not d:
            return {"list": []}
        name = (d.get("subject") or "").strip()
        if not name:
            return {"list": []}
        atts = ((d.get("attachData") or {}).get("data") or [])
        videos = [a for a in atts if a.get("viewType") == "video"]
        images = [a for a in atts if a.get("viewType") == "image"]
        remarks = []
        see = _fmt_num(d.get("views"))
        if see:
            remarks.append("浏览 " + see)
        likes = _fmt_num(d.get("likes"))
        if likes:
            remarks.append("赞 " + likes)
        rep = _fmt_num(d.get("replies"))
        if rep:
            remarks.append("评 " + rep)
        if d.get("dateline_text"):
            remarks.append(str(d.get("dateline_text")))
        author = (d.get("author") or {}).get("username") or ""
        play_from = []
        play_url = []
        if videos:
            eps = []
            dead = False
            for i, a in enumerate(videos):
                try:
                    aid = int(a.get("aid") or 0)
                except Exception:
                    continue
                if not aid:
                    continue
                # 站方自己会标失效链接：link_status=fail 就是死链，
                # 点开前先标出来，别让播放器拿到死链报网络错误
                label = "视频%d" % (i + 1)
                try:
                    vp = self._get("/api/qsvideo/play", {"id": aid})
                    if vp and vp.get("link_status") == "fail":
                        label += "（已失效）"
                        dead = True
                except Exception:
                    pass
                eps.append("%s$%d:%d" % (label, tid, aid))
            if dead:
                remarks.append("视频已失效·站方修复中")
            if eps:
                play_from.append("妻社视频")
                play_url.append("#".join(eps))
        if images:
            urls = []
            for a in images:
                u = _abs_url(a.get("url") or a.get("thumb") or "")
                if u and u not in urls:
                    urls.append(u)
            if urls:
                pics = []
                for i in range(0, len(urls), 20):
                    pics.append("pics://" + "|".join(urls[i:i + 20]))
                play_from.append("图片")
                play_url.append("#".join(pics))
                # WebHomeTV 兜底：单张直链
                play_from.append("单张")
                play_url.append("#".join(
                    "%s$%s" % ("图%d" % (i + 1), u) for i, u in enumerate(urls)))
        vod = {
            "vod_id": str(tid),
            "vod_name": name,
            "vod_pic": _abs_url(d.get("cover") or ""),
            "type_name": (d.get("forum_name") or "").strip(),
            "vod_remarks": " · ".join(remarks),
            "vod_actor": author,
            "vod_director": "",
            "vod_content": (d.get("content") or "").strip(),
            "vod_play_from": "$$$".join(play_from),
            "vod_play_url": "$$$".join(play_url),
        }
        return {"list": [vod]}

    def _m3u8_url(self, aid):
        return "%s/api/qsvideo/m3u8?id=%d&r=%d" % (_SITE, aid, int(time.time() * 1000))

    def playerContent(self, flag, id, vipFlags):
        # 剧集 id 形如 <tid>:<aid>（detailContent 里拼的），老格式只有 aid 也兼容
        try:
            tail = str(id).strip().split("$")[-1]
            if ":" in tail:
                tid_s, aid_s = tail.split(":", 1)
                tid = int(tid_s)
                aid = int(aid_s)
            else:
                tid = 0
                aid = int(tail)
        except Exception:
            return {"parse": 1, "url": "", "header": ""}
        header = json.dumps({"User-Agent": _UA})
        # 先验 m3u8 端点是否活着（现转 HLS）；410/404 是站方判死刑，
        # 刷新一次、等 5 秒再试，修不好就别给播放器死链
        for attempt in range(2):
            url = self._m3u8_url(aid)
            try:
                if requests is not None:
                    r = requests.get(url, headers={"User-Agent": _UA}, timeout=20)
                    ok = r.status_code == 200 and "#EXTM3U" in r.text
                else:
                    req = urllib.request.Request(url, headers={"User-Agent": _UA})
                    with self._opener_get().open(req, timeout=20) as resp:
                        ok = resp.status == 200 and b"#EXTM3U" in resp.read()
                if ok:
                    return {"parse": 0, "url": url, "header": header}
            except Exception:
                pass
            if attempt == 0:
                self._post("/api/qsvideo/refresh", {"id": aid}, timeout=30)
                time.sleep(5)
        # 兜底：只有站方说链接没坏才给直链；fail 的给网页，不报假网络错
        d = self._get("/api/qsvideo/play", {"id": aid})
        if d.get("link_status") == "ok":
            for key in ("url", "defurl"):
                u = (d.get(key) or "").strip()
                if u.startswith("http"):
                    return {"parse": 0, "url": u, "header": header}
        page = (_SITE + "/#/pages/post/view?id=%d" % tid) if tid else _SITE
        return {"parse": 1, "url": page, "header": ""}

    def searchContent(self, key, quick, pg):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if pg < 1:
            pg = 1
        key = (key or "").strip()
        if not key:
            return {"list": []}
        data = self._get("/api/qsthread/search",
                         {"keyword": key, "page": pg, "pageSize": _PAGE_LEN})
        return self._page(data, pg)

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        return False

    def localProxy(self, param):
        return [200, "video/MP2T", None, ""]


# ---------------------------------------------------------------- 本地自测
if __name__ == "__main__":
    import sys
    sp = Spider()
    print("init:", sp.init())
    hc = sp.homeContent(None)
    print("home classes:", len(hc["class"]), "|",
          "、".join(c["type_name"] for c in hc["class"][:8]))
    cat = sp.categoryContent("video", 1, None, None)
    print("全部视频 p1:", len(cat["list"]), "条 | pagecount:", cat["pagecount"])
    if cat["list"]:
        v = cat["list"][0]
        print("  首条:", v["vod_name"][:30], "|", v["vod_remarks"], "| 封面:", v["vod_pic"][:70])
        det = sp.detailContent([v["vod_id"]])
        d0 = det["list"][0] if det["list"] else {}
        print("详情:", (d0.get("vod_name") or "")[:30], "| play_from:", d0.get("vod_play_from"),
              "| 剧集:", (d0.get("vod_play_url") or "")[:60])
        pc = sp.playerContent("", (d0.get("vod_play_url") or "").split("$$$")[0].split("#")[0].split("$")[-1], None)
        print("播放 parse:", pc.get("parse"), "| url 前90:", (pc.get("url") or "")[:90])
        if pc.get("url", "").startswith(_SITE + "/api/qsvideo/m3u8"):
            import urllib.request as _u2
            import re as _re
            # 站方挡 Python-urllib 默认 UA，自测必须带手机 UA
            try:
                _req = _u2.Request(pc["url"], headers={"User-Agent": _UA})
                with _u2.urlopen(_req, timeout=25) as resp:
                    pl = resp.read().decode("utf-8", "ignore")
                infs = _re.findall(r"#EXTINF:([\d.]+)", pl)
                print("m3u8:", resp.status, "| 段数:", len(infs),
                      "| 总时长:", round(sum(float(x) for x in infs), 1), "秒")
                m = _re.search(r"(https://7she1\.com\S+)", pl)
                if m:
                    _req2 = _u2.Request(m.group(1), headers={"User-Agent": _UA})
                    with _u2.urlopen(_req2, timeout=30) as resp2:
                        seg = resp2.read()
                    print("分片:", resp2.status, len(seg), "bytes |",
                          resp2.headers.get("Content-Type"))
            except Exception as e:
                print("m3u8 验证失败:", type(e).__name__, str(e)[:100])
        # 封面取回验证
        try:
            import urllib.request as _u3
            _req3 = _u3.Request(v["vod_pic"], headers={"User-Agent": _UA})
            with _u3.urlopen(_req3, timeout=25) as resp:
                body = resp.read()
            print("封面:", resp.status, len(body), "bytes |",
                  resp.headers.get("Content-Type"), "| JPEG头:", body[:2] == b"\xff\xd8")
        except Exception as e:
            print("封面失败:", type(e).__name__, str(e)[:100])
    cat2 = sp.categoryContent("tab:recommend", 1, None, None)
    print("推荐 p1:", len(cat2["list"]), "条")
    sr = sp.searchContent("夫妻", False, 1)
    print("搜索 夫妻:", len(sr["list"]), "条 | pagecount:", sr.get("pagecount"))
    # 死链视频：站方判 need_repair 的老片，详情要标已失效，播放不给死链
    det_dead = sp.detailContent(["5627"])
    dd = det_dead["list"][0] if det_dead["list"] else {}
    print("死链详情 remarks:", dd.get("vod_remarks"), "| 剧集:", (dd.get("vod_play_url") or "").split("$$$")[0][:40])
    pc_dead = sp.playerContent("", "5627:12281", None)
    print("死链播放 parse:", pc_dead.get("parse"), "| url:", (pc_dead.get("url") or "")[:80])
