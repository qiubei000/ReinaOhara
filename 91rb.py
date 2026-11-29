# -*- coding: utf-8 -*-
# 91热爆 - FongMi Python 蜘蛛（新版 API）
# 站点：https://91rb.com（2026-11-28 前后改版为 API 驱动站，旧版 KVS 抓法已失效）
# 配置里加一项 {"key":"91rb.py","name":"91热爆(py)","type":3,
#   "api":"https://gh-proxy.org/https://raw.githubusercontent.com/qiubei000/ReinaOhara/main/91rb.py",
#   "searchable":1,"quickSearch":1,"filterable":1}
# 蝴蝶影视请用同站的 91rebao.js（export default 模块格式）；FongMi py 版用这个 .py
#
# 实测 2026-11-29（API 时好时坏，502 与 200 交替出现；以下均为 200 时测得）：
# - 列表/搜索/播放走 /public/* JSON API：
#   列表  GET /public/content?domain=<host>&content_type=video&size=30&page=<N>&sort=<sort>[&cat=<slug>]
#         sort: hot 热门 / latest 最新 / views 最多观看 / fav 最多收藏；cat 取分类 slug
#         返回 {"code":0,"data":{"list":[{id,url,title,cover,cover_fallback,cover_v,
#         duration(秒),categories,cat_id,tags,views,comments,author_name,
#         published_at,video_duration_ms,video_orientation,vip_only}],"total":N}}
#         total：hot 约 278737；latest/views/fav 的 total 上限 10000
#   搜索  GET /public/search?domain=<host>&wd=<词>&size=50&page=<N>
#   详情  /public/view?id=<id> 不稳定（GET 500、POST 超时），不用它；详情页 HTML 里取数据
#   播放  GET /public/play-url?ref=<token>&domain=<host>[&line=alt]
#         正常 {"code":0,"data":{"play_url":"https://v.xxku.net/hlse/.../master.m3u8",
#         "duration_ms":N,"guest_quota":3,"user_quota":3,"kind":"own",
#         "orientation":"portrait"|"landscape","poster":...,"vip_locked":false}}
#         VIP {"code":40301,"message":"VIP 专属内容","data":{"vip_locked":true,
#         "reason":"vip"}}，无 play_url
#         播放地址是 HLS master m3u8（单清晰度 480p，H.264+AAC），
#         子列表为相对路径 index-v1-a1.m3u8，播放器按标准 HLS 解析
# - 详情页 HTML（GET /videos/<id>/<slug>/，200）：标题在 og:title /
#   <title>（后缀 " - 91热爆"），封面与时长在 JSON-LD VideoObject
#   （thumbnailUrl、duration PT3M47S），播放 token 在 data-play="<数字>"
#   （即 play-url 的 ref 参数，与视频 id 不同），观看数如 "94次播放"
# - VIP 过滤（只爬 VIP 以外的内容）：列表项 vip_only==1 的跳过；
#   标题含 偷拍/厕拍/偷窥/针孔 的跳过；分类排除 偷拍视频(tp)、
#   厕所偷拍(cd)、街头扒衣、街拍抄底；播放时 40301/vip_locked 也返回空地址
# - 游客额度：play-url 返回 guest_quota: 3 / user_quota: 3；
#   detailContent 不调用 play-url（避免打开详情就消耗额度），
#   只有真正点播放时 playerContent 才换一次地址；主线路失败时重试
#   &line=alt 备用线路一次
# - 注意：站上 /public/* API 会间歇性 502（源站读取失败），
#   列表/播放失败时先重试/换节点，不要直接判定爬虫坏了
# - Accept-Language: zh-CN 才能拿到中文标题
# - 传输：本机用 requests（91porn 的教训：CERT_NONE 自建 opener 在个别站上
#   TLS 握手会超时，requests 在这站上实测正常）
import json
import re
from urllib.parse import quote, urlencode

import requests

try:
    from base.spider import Spider as BaseSpider
except Exception:
    BaseSpider = object


class Spider(BaseSpider):
    def getName(self):
        return '91热爆'

    def init(self, extend):
        self.site = 'https://91rb.com'
        try:
            ext = json.loads(extend) if isinstance(extend, str) and extend.strip().startswith('{') else {}
            if isinstance(ext, dict) and ext.get('site'):
                self.site = str(ext['site']).rstrip('/')
        except Exception:
            pass
        self.host = self.site.replace('https://', '').replace('http://', '').split('/')[0]
        self.ua = ('Mozilla/5.0 (Linux; Android 14; Redmi K70) AppleWebKit/537.36 '
                   '(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36')
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': self.ua,
            'Accept-Language': 'zh-CN,zh;q=0.9',
            'Accept': 'application/json, text/html, */*',
        })

    # ── HTTP ───────────────────────────────────────────────
    def _get_text(self, url):
        try:
            r = self.session.get(url, timeout=15)
            if r.status_code == 200:
                return r.text
        except Exception:
            pass
        return ''

    def _get_json(self, url):
        text = self._get_text(url)
        if not text:
            return None
        try:
            j = json.loads(text)
            if isinstance(j, dict) and j.get('code') == 0 and j.get('data'):
                return j['data']
        except Exception:
            pass
        return None

    # ── 小工具 ─────────────────────────────────────────────
    @staticmethod
    def _fmt_dur(sec):
        try:
            sec = int(sec)
        except Exception:
            sec = 0
        h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
        return '%d:%02d:%02d' % (h, m, s) if h else '%02d:%02d' % (m, s)

    @staticmethod
    def _parse_iso_dur(iso):
        if not iso:
            return 0
        m = re.match(r'PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?', iso)
        if not m:
            return 0
        return (int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60
                + int(m.group(3) or 0))

    @staticmethod
    def _clean(s):
        if not s:
            return ''
        s = re.sub(r'<[^>]+>', '', str(s))
        s = s.replace('&amp;', '&').replace('&quot;', '"').replace('&#39;', "'")
        return re.sub(r'\s+', ' ', s.replace('&nbsp;', ' ')).strip()

    @staticmethod
    def _bad_title(title):
        return bool(re.search(r'偷拍|厕拍|偷窥|针孔', title or ''))

    # 封面走 images.weserv.nl 代理并缩到指定宽：站上原图在
    # imga.yunimg.org / img.qb88.com，单张 45~75KB，手机上 VPN 慢时
    # 一页 30 张要很久才刷出来（实测 weserv w=400 只要约 11KB）。
    # 相对路径（如 /images/bg/...webp）壳子加载不了，直接丢掉。
    @staticmethod
    def _pic(url, w=400):
        if not url or not str(url).startswith('http'):
            return ''
        u = str(url).split('://', 1)[1]
        return 'https://images.weserv.nl/?url=%s&w=%d' % (u, w)

    # ── 列表解析 ───────────────────────────────────────────
    def _parse_list(self, items):
        out = []
        for it in items or []:
            if not isinstance(it, dict) or not it.get('url'):
                continue
            if it.get('vip_only') == 1:
                continue  # VIP 专享不要
            title = self._clean(it.get('title') or '')
            if not title or self._bad_title(title):
                continue
            pic = self._pic(it.get('cover') or it.get('cover_v') or it.get('cover_fallback') or '', 400)
            dur = self._fmt_dur(it.get('duration') or int((it.get('video_duration_ms') or 0) / 1000))
            views = '' if it.get('views') is None else '%s次' % it.get('views')
            remarks = ' · '.join([x for x in (dur, views) if x])
            out.append({
                'vod_id': 'video:' + it['url'],
                'vod_name': title,
                'vod_pic': pic,
                'vod_remarks': remarks,
            })
        return out

    # ── 分类 ───────────────────────────────────────────────
    def _classes(self):
        sorts = [('hot', '首页推荐'), ('latest', '最新上传'),
                 ('views', '热门视频'), ('fav', '收藏最多')]
        cats = [
            ('gouchang', '国产自拍'), ('zm', '中文字幕'), ('dm', '动漫视频'),
            ('om', '欧美自拍'), ('3j', '港台三级'), ('wm', '日本无码'),
            ('ym', '日本有码'), ('rh', '日韩三级'), ('zb', '网红主播'),
            ('bj', '韩国BJ'), ('gm', '国模私拍'), ('hd', '日本高清'),
            ('jvid', 'JVID视频'), ('91porn', '91视频'), ('sm', 'SM重口味'),
            ('sm2', '亞洲SM'), ('cnav', '华语AV'), ('onlyfan', 'OnlyFans'),
            ('fc2-porn', 'FC2視頻'), ('swag', 'SWAG'), ('korea-live', '韩国主播'),
            ('d88b0eb7fb6695a733eaa9bf8beda343', '短视频'),
            ('58ad36b63f0a78230c2aba5ef5aa3c47', '欧美小视频'),
            ('d8e40c9fe93f1ea8eabf80be50d21f0b', '无码短片'),
            ('b9e3c2a70ea261eb3a1265e43fa62127', '日韩自拍'),
            ('cad060f30a4951e086366444cd2d86c6', '印度视频'),
        ]
        out = [{'type_id': tid, 'type_name': name} for tid, name in sorts]
        out += [{'type_id': 'cat:' + slug, 'type_name': name} for slug, name in cats]
        return out

    @staticmethod
    def _sort_of(tid):
        return {'hot': 'hot', 'latest': 'latest', 'views': 'views', 'fav': 'fav'}.get(tid, 'hot')

    def _content_list(self, params):
        q = {'domain': self.host, 'content_type': 'video', 'size': '30'}
        q.update(params)
        data = self._get_json(self.site + '/public/content?' + urlencode(q))
        if not data:
            return [], 0
        return self._parse_list(data.get('list') or []), int(data.get('total') or 0)

    # ── 首页 / 分类 ────────────────────────────────────────
    def homeContent(self, filter):
        return {'class': self._classes()}

    def homeVideoContent(self):
        lst, _ = self._content_list({'sort': 'hot', 'page': '1'})
        return {'list': lst}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if str(tid).startswith('cat:'):
            params = {'sort': 'hot', 'page': str(pg), 'cat': str(tid)[4:]}
        else:
            params = {'sort': self._sort_of(tid), 'page': str(pg)}
        lst, total = self._content_list(params)
        pagecount = (total + 29) // 30 if total > 0 else 1
        return {'list': lst, 'page': pg, 'pagecount': pagecount,
                'limit': 30, 'total': total}

    # ── 详情 ───────────────────────────────────────────────
    def detailContent(self, ids):
        sid = str((ids or [''])[0])
        path = sid[6:] if sid.startswith('video:') else sid
        url = self.site + (path if path.startswith('/') else '/' + path)
        html = self._get_text(url)
        title = ''
        m = re.search(r'<meta property="og:title" content="([^"]*)"', html)
        if m:
            title = self._clean(m.group(1)).replace(' - 91热爆', '')
        if not title:
            m = re.search(r'<title>(.*?)</title>', html, re.S)
            if m:
                title = self._clean(m.group(1)).replace(' - 91热爆', '')
        if not title:
            title = path
        pic, dur_sec, upload_date = '', 0, ''
        m = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
        if m:
            try:
                ld = json.loads(m.group(1))
                if isinstance(ld, dict):
                    thumbs = ld.get('thumbnailUrl') or []
                    if isinstance(thumbs, list) and thumbs:
                        pic = thumbs[0]
                    dur_sec = self._parse_iso_dur(ld.get('duration') or '')
                    if ld.get('uploadDate'):
                        upload_date = str(ld['uploadDate'])[:10]
            except Exception:
                pass
        views = ''
        m = re.search(r'([\d,]+)\s*次播放', html)
        if m:
            views = m.group(1).replace(',', '') + '次'
        dur = self._fmt_dur(dur_sec) if dur_sec else ''
        remarks = ' · '.join([x for x in (dur, views) if x])
        content = ('发布 ' + upload_date) if upload_date else ''
        token = ''
        m = re.search(r'data-play="(\d+)"', html)
        if m:
            token = m.group(1)
        play_from, play_url = [], []
        if token:
            play_from.append('91热爆')
            play_url.append('播放$play@@' + token)
        return {'list': [{
            'vod_id': 'video:' + path,
            'vod_name': title,
            'vod_pic': self._pic(pic, 800),
            'type_name': '视频',
            'vod_remarks': remarks,
            'vod_content': content,
            'vod_play_from': '$$$'.join(play_from),
            'vod_play_url': '$$$'.join(play_url),
        }]}

    # ── 搜索 ───────────────────────────────────────────────
    def searchContent(self, key, quick, pg):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        key = (key or '').strip()
        if not key:
            return {'list': [], 'page': 1, 'pagecount': 1, 'limit': 50, 'total': 0}
        q = {'domain': self.host, 'wd': key, 'size': '50', 'page': str(pg)}
        data = self._get_json(self.site + '/public/search?' + urlencode(q))
        if not data:
            return {'list': [], 'page': 1, 'pagecount': 1, 'limit': 50, 'total': 0}
        total = int(data.get('total') or 0)
        return {'list': self._parse_list(data.get('list') or []), 'page': pg,
                'pagecount': (total + 49) // 50 if total > 0 else 1,
                'limit': 50, 'total': total}

    # ── 播放 ───────────────────────────────────────────────
    def _play_url(self, token, line=''):
        url = (self.site + '/public/play-url?ref=' + quote(token)
               + '&domain=' + quote(self.host))
        if line:
            url += '&line=' + line
        text = self._get_text(url)
        if not text:
            return None
        try:
            return json.loads(text)
        except Exception:
            return None

    def playerContent(self, flag, id, vipFlags):
        m = re.match(r'^play@@(\d+)$', str(id or ''))
        if not m:
            return {'parse': 0, 'url': ''}
        token = m.group(1)
        res = self._play_url(token)
        if res and res.get('code') == 40301:
            return {'parse': 0, 'url': ''}  # VIP 专享
        if not res or res.get('code') != 0 or not (res.get('data') or {}).get('play_url'):
            res = self._play_url(token, 'alt')  # 备用线路重试一次
        if not res or res.get('code') != 0 or not (res.get('data') or {}).get('play_url'):
            return {'parse': 0, 'url': ''}
        if (res.get('data') or {}).get('vip_locked'):
            return {'parse': 0, 'url': ''}
        return {'parse': 0, 'url': res['data']['play_url'],
                'header': {'User-Agent': self.ua, 'Referer': self.site + '/'}}

    def isVideoFormat(self, url):
        return isinstance(url, str) and '.m3u8' in url

    def manualVideoCheck(self):
        return False
