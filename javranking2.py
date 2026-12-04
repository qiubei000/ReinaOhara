#javranking2 FongMi 蜘蛛 v1.0.2（Kavi，2026-12-04）

import gzip
import hashlib
import html as html_mod
import http.client
import http.cookiejar
import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zlib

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


class Spider(BaseSpider):
    SITE_NAME = 'javranking2'
    BASE = 'https://javranking.cc'
    LOCALE = '/zh-hans'
    UA = ('Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36')
    TIMEOUT = 15
    PER_PAGE = 20
    CLASSES = [('javranking-hottest-top250-weekly', '本周热播'),
               ('curated-ltx-ai-uncensored', 'LTX破解精选TOP250'),
               ('javdb-top250', 'JAVDB TOP250'),
               ('javdb-uncensored-top250', 'JAVDB无码TOP250'),
               ('javdb-fc2-top250', 'JAVDB FC2 TOP250'),
               ('javlibrary-top250', 'JavLibrary TOP250'),
               ('dmm-weekly', 'DMM本周热销'),
               ('dmm-monthly-2026-11', 'DMM月榜2026-11'),
               ('javlibrary-monthly-2026-11', 'JavLibrary月榜2026-11'),
               ('javdb-censored-monthly-2026-11', 'JAVDB有码月榜2026-11'),
               ('javdb-uncensored-monthly-2026-11', 'JAVDB无码月榜2026-11'),
               ('javdb-top250-2025', 'JAVDB TOP250 2025'),
               ('javdb-top250-2024', 'JAVDB TOP250 2024'),
               ('most-awarded-videos', '全站神作总榜')]
    PIKPAK_CLIENT = 'YUMx5nI8ZU8Ap8pm'
    PIKPAK_SALTS = ['fyZ4+p77W1U4zcWBUwefAIFhFxvADWtT1wzolCxhg9q7etmGUjXr',
                    'uSUX02HYJ1IkyLdhINEFcCf7l2',
                    'iWt97bqD/qvjIaPXB2Ja5rsBWtQtBZZmaHH2rMR41',
                    '3binT1s/5a1pu3fGsN',
                    '8YCCU+AIr7pg+yd7CkQEY16lDMwi8Rh4WNp5',
                    'DYS3StqnAEKdGddRP8CJrxUSFh',
                    'crquW+4',
                    'ryKqvW9B9hly+JAymXCIfag5Z',
                    'Hr08T/NDTX1oSJfHk90c',
                    'i']

    def getName(self):
        return self.SITE_NAME

    def init(self, extend=""):
        self.extend = extend or ''
        self._index = None
        return

    def _get_session(self):
        if hasattr(self, '_session'):
            return self._session
        try:
            import requests
            self._session = requests.Session()
        except Exception:
            self._session = None
        return self._session

    def _get_opener(self):
        if hasattr(self, '_opener'):
            return self._opener
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        jar = http.cookiejar.CookieJar()
        self._jar = jar
        self._opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(jar),
            urllib.request.HTTPSHandler(context=ctx))
        return self._opener

    def _gunzip(self, raw):
        if not raw:
            return b''
        if raw[:2] == b'\x1f\x8b':
            try:
                return gzip.decompress(raw)
            except Exception:
                return raw
        return raw

    def _get(self, url, referer=''):
        headers = {'User-Agent': self.UA,
                   'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                   'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
                   'Accept-Encoding': 'gzip, deflate',
                   'Referer': referer or self.BASE + '/'}
        net = getattr(self, 'net', None)
        if net is not None and hasattr(net, 'req'):
            try:
                resp = net.req(url, {'headers': headers,
                                     'timeout': self.TIMEOUT * 1000,
                                     'buffer': 3})
            except Exception:
                resp = None
            if resp is not None:
                code = int(resp.get('code') or 0)
                if code not in (403, 429, 451):
                    raw = resp.get('content') or b''
                    if isinstance(raw, str):
                        raw = raw.encode('utf-8', 'ignore')
                    head = {str(k).lower(): v for k, v in (resp.get('headers') or {}).items()}
                    enc = str(head.get('content-encoding') or '').lower()
                    try:
                        if 'gzip' in enc:
                            raw = gzip.decompress(raw)
                        elif 'deflate' in enc:
                            raw = zlib.decompress(raw)
                    except Exception:
                        pass
                    return raw.decode('utf-8', 'ignore')
        sess = self._get_session()
        if sess is not None:
            for _ in range(2):
                try:
                    r = sess.get(url, headers=headers, timeout=self.TIMEOUT)
                    if r.status_code == 200:
                        return r.content.decode('utf-8', 'ignore')
                except Exception:
                    pass
        best = b''
        for _ in range(3):
            try:
                req = urllib.request.Request(url, headers=headers)
                opener = self._get_opener()
                with opener.open(req, timeout=self.TIMEOUT) as resp:
                    return self._gunzip(resp.read()).decode('utf-8', 'ignore')
            except Exception as e:
                partial = getattr(e, 'partial', None)
                if partial and len(partial) > len(best):
                    best = partial
                time.sleep(0.5)
        return self._gunzip(best).decode('utf-8', 'ignore')

    def _clean(self, s):
        if not s:
            return ''
        s = re.sub(r'<[^>]+>', ' ', s)
        s = html_mod.unescape(s)
        s = re.sub(r'\s+', ' ', s)
        return s.strip()

    def _page_no(self, pg):
        try:
            n = int(str(pg).strip())
        except Exception:
            n = 1
        if n < 1:
            n = 1
        return n

    def _cards(self, html):
        out = []
        if not html:
            return out
        arts = re.findall(r'<article class="video-card".*?</article>', html, re.S)
        for a in arts:
            m = re.search(r'href="/zh-hans/videos/(\d+)/"', a)
            if not m:
                continue
            vid = m.group(1)
            img = re.search(r'<img src="([^"]+)"', a)
            pic = img.group(1) if img else ''
            if pic.startswith('/'):
                pic = self.BASE + pic
            code = re.search(r'data-video-card-code>([^<]+)<', a)
            code = code.group(1).strip() if code else ''
            title = re.search(r'data-video-card-title[^>]*>([^<]+)<', a)
            title = html_mod.unescape(title.group(1).strip()) if title else ''
            name = (code + ' ' + title).strip() if code else title
            score = re.search(r'data-video-card-score-value>(\d+)<', a)
            score = score.group(1) if score else ''
            date = re.search(r'datetime="([^"]+)"', a)
            date = date.group(1) if date else ''
            rank = re.search(r'video-card__rank"[^>]*>(\d+)<', a)
            rank = rank.group(1).lstrip('0') or '0' if rank else ''
            ltx = 'LTX去码' if 'video-card__badge--ltx' in a else ''
            remarks = []
            if rank:
                remarks.append('#' + rank)
            if score:
                remarks.append(score + '分')
            if date:
                remarks.append(date)
            if ltx:
                remarks.append(ltx)
            ab = re.search(r'data-video-card-actors>(.*?)</p>', a, re.S)
            actors = []
            if ab:
                actors = [self._clean(x) for x in re.findall(r'<a[^>]*>([^<]+)</a>', ab.group(1))]
                actors = [x for x in actors if x]
            out.append({'vod_id': vid, 'vod_name': name, 'vod_pic': pic,
                        'vod_remarks': ' · '.join(remarks),
                        'vod_actor': ' / '.join(actors), 'vod_year': date[:4] if date else ''})
        return out

    def _list_url(self, url, pg):
        html = self._get(url)
        vods = self._cards(html)
        pages = re.findall(r'[?&]page=(\d+)', html or '')
        pagecount = 1
        if pages:
            try:
                pagecount = max(int(x) for x in pages)
            except Exception:
                pagecount = 1
        return {'list': vods, 'page': pg, 'pagecount': pagecount,
                'limit': self.PER_PAGE, 'total': 999999}

    def homeContent(self, filter):
        classes = [{'type_id': tid, 'type_name': name} for tid, name in self.CLASSES]
        return {'class': classes, 'filters': {}}

    def homeVideoContent(self):
        url = self.BASE + self.LOCALE + '/rankings/javranking-hottest-top250-weekly/?page=1'
        return self._list_url(url, 1)

    def categoryContent(self, tid, pg, filter, extend):
        pg = self._page_no(pg)
        tid = str(tid or '').strip()
        if tid == 'most-awarded-videos':
            url = self.BASE + self.LOCALE + '/most-awarded-videos/?page=' + str(pg)
        else:
            url = self.BASE + self.LOCALE + '/rankings/' + tid + '/?page=' + str(pg)
        return self._list_url(url, pg)

    def detailContent(self, ids):
        vid = str(ids[0]) if isinstance(ids, (list, tuple)) else str(ids)
        vid = re.sub(r'\D', '', vid) or vid
        url = self.BASE + self.LOCALE + '/videos/' + vid + '/'
        html = self._get(url)
        vod = {'vod_id': vid, 'vod_name': '',
               'vod_pic': 'https://static.javranking.cc/video/cover/' + vid + '.webp',
               'vod_remarks': '', 'vod_actor': '', 'vod_director': '', 'vod_year': '',
               'vod_play_from': '', 'vod_play_url': '', 'vod_content': ''}
        if not html:
            return {'list': [vod]}
        title = re.search(r'<title>(.*?)</title>', html, re.S)
        title = self._clean(title.group(1)) if title else ''
        code = re.search(r'\[([A-Za-z0-9\-]+)\]', title)
        code = code.group(1) if code else ''
        name = title
        m = re.search(r'\]\s*(.+?)\s*-\s*【', title)
        if m:
            name = m.group(1).strip()
        if code:
            name = code + ' ' + name if not name.startswith(code) else name
        vod['vod_name'] = name
        score = re.search(r'(\d+(?:\.\d+)?)分', title)
        score = score.group(1) if score else ''
        rows = {}
        for label, dd in re.findall(r'<dt>([^<]+)</dt>\s*<dd[^>]*>(.*?)</dd>', html, re.S):
            rows[html_mod.unescape(label.strip())] = dd
        maker = ''
        if '片商' in rows:
            maker = self._clean(rows['片商'])
        director = ''
        if '导演' in rows:
            director = self._clean(rows['导演'])
        actors = ''
        if '演员' in rows:
            al = [self._clean(x) for x in re.findall(r'<a[^>]*>([^<]+)</a>', rows['演员'])]
            actors = ' / '.join([x for x in al if x])
        tags = ''
        if '分类' in rows:
            tm = re.search(r'title="([^"]+)"', rows['分类'])
            if tm:
                tags = tm.group(1).strip()
            else:
                tl = [self._clean(x) for x in re.findall(r'<a[^>]*>([^<]+)</a>', rows['分类'])]
                tags = ', '.join([x for x in tl if x])
        dd_text = ''
        year = ''
        if '日期' in rows or '日期&时长' in rows:
            dd_text = self._clean(rows.get('日期&时长') or rows.get('日期') or '')
            ym = re.search(r'(\d{4})年(\d{1,2})月(\d{1,2})日', dd_text)
            if ym:
                year = '%s-%02d-%02d' % (ym.group(1), int(ym.group(2)), int(ym.group(3)))
        vod['vod_actor'] = actors
        vod['vod_director'] = director
        vod['vod_year'] = year
        desc = re.search(r'<meta name="description" content="([^"]+)"', html)
        desc = html_mod.unescape(desc.group(1)) if desc else ''
        rank_txt = []
        rm = re.search(r'荣获\s*(.+?)\s*第\s*(\d+)\s*名', desc)
        if rm:
            rank_txt.append('#' + rm.group(2) + ' ' + rm.group(1).strip())
        wm = re.search(r'位列第\s*(\d+)\s*名', desc)
        if wm:
            rank_txt.append('全站#' + wm.group(1))
        remarks = []
        if score:
            remarks.append(score + '分')
        if rank_txt:
            remarks.append(rank_txt[0])
        vod['vod_remarks'] = ' · '.join(remarks)
        parts = []
        if code:
            parts.append('番号：' + code)
        if actors:
            parts.append('主演：' + actors)
        if maker:
            parts.append('片商：' + maker)
        if director:
            parts.append('导演：' + director)
        if dd_text:
            parts.append('日期时长：' + dd_text)
        if tags:
            parts.append('分类：' + tags)
        if rank_txt:
            parts.append('排名：' + '；'.join(rank_txt))
        if score:
            parts.append('评分：' + score + '分')
        if desc:
            parts.append(desc)
        vod['vod_content'] = '\n'.join(parts)
        trailer = re.search(r'<source src="(https://static\.javranking\.cc/video/preview/\d+\.mp4)"', html)
        pik = re.search(r'https://mypikpak\.com/s/([A-Za-z0-9_-]+)', html)
        stills = []
        seen = set()
        for u in re.findall(r'https://c0\.jdbstatic\.com/samples/[^"]+\.jpg', html):
            if u not in seen:
                seen.add(u)
                stills.append(u)
        play_from = []
        play_url = []
        if trailer:
            play_from.append('预告片')
            play_url.append('预告片$' + trailer.group(1))
        if pik:
            play_from.append('去码正片')
            play_url.append('原画$pikpak://' + pik.group(1) + '/orig#高清$pikpak://' + pik.group(1) + '/t1080')
        if stills:
            play_from.append('剧照')
            play_url.append('图集$pics://' + '#'.join(stills))
            play_from.append('单张')
            play_url.append('#'.join('剧照%d$%s' % (i + 1, u) for i, u in enumerate(stills)))
        vod['vod_play_from'] = '$$$'.join(play_from)
        vod['vod_play_url'] = '$$$'.join(play_url)
        return {'list': [vod]}

    def _index_load(self):
        if self._index is not None:
            return self._index
        try:
            raw = self._get(self.BASE + self.LOCALE + '/search-index.json')
            data = json.loads(raw)
            vids = data.get('videos') or []
            self._index = vids if isinstance(vids, list) else []
        except Exception:
            self._index = []
        return self._index

    def searchContent(self, key, quick, pg):
        pg = self._page_no(pg)
        key = (key or '').strip()
        if not key:
            return {'list': [], 'page': pg, 'pagecount': 1, 'limit': self.PER_PAGE, 'total': 0}
        kl = key.lower()
        rows = self._index_load()
        hits = []
        for r in rows:
            if not isinstance(r, list) or len(r) < 10:
                continue
            code = str(r[1] or '')
            title = str(r[2] or '')
            score = r[3] if isinstance(r[3], (int, float)) else 0
            actors = []
            try:
                actors = [str(a[1]) for a in (r[9] or []) if isinstance(a, list) and len(a) > 1]
            except Exception:
                actors = []
            if kl in code.lower() or kl in title.lower() or any(kl in a.lower() for a in actors):
                hits.append((score, r))
        hits.sort(key=lambda x: x[0], reverse=True)
        total = len(hits)
        pagecount = (total + self.PER_PAGE - 1) // self.PER_PAGE if total else 1
        start = (pg - 1) * self.PER_PAGE
        out = []
        for score, r in hits[start:start + self.PER_PAGE]:
            vid = str(r[0])
            code = str(r[1] or '')
            title = str(r[2] or '')
            date = str(r[6] or '')
            cover = r[5] if len(r) > 5 else ''
            if isinstance(cover, str) and cover.startswith('http'):
                pic = cover
            else:
                pic = 'https://static.javranking.cc/video/cover/' + vid + '.webp'
            actors = []
            try:
                actors = [str(a[1]) for a in (r[9] or []) if isinstance(a, list) and len(a) > 1]
            except Exception:
                actors = []
            name = (code + ' ' + title).strip() if code else title
            remarks = []
            if score:
                remarks.append(str(score) + '分')
            if date:
                remarks.append(date)
            out.append({'vod_id': vid, 'vod_name': name, 'vod_pic': pic,
                        'vod_remarks': ' · '.join(remarks),
                        'vod_actor': ' / '.join(actors), 'vod_year': date[:4] if date else ''})
        return {'list': out, 'page': pg, 'pagecount': pagecount,
                'limit': self.PER_PAGE, 'total': total}

    def _md5(self, s):
        return hashlib.md5(s.encode()).hexdigest()

    def _pikpak_sign(self, dev, ts):
        s = self.PIKPAK_CLIENT + 'undefined' + 'drive.mypikpak.com' + dev + ts
        for salt in self.PIKPAK_SALTS:
            s = self._md5(s + salt)
        return '1.' + s

    def _pikpak_headers(self, dev):
        return {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) HeadlessChrome/158.0.0.0 Safari/537.36',
                'Content-Type': 'application/json',
                'Referer': 'https://mypikpak.com/',
                'X-Device-Id': dev,
                'X-Device-Name': 'PC-Chrome',
                'X-Device-Model': 'chrome/158.0.0.0',
                'X-Provider-Name': 'NONE',
                'X-Platform-Version': '1',
                'X-Client-Id': self.PIKPAK_CLIENT,
                'X-Protocol-Version': '301',
                'X-Net-Work-Type': 'NONE',
                'X-Os-Version': 'Linux x86_64',
                'X-Device-Sign': 'wdi10.' + dev + 'x' * 32,
                'X-Sdk-Version': '8.1.4',
                'X-Client-Version': '1.0.0',
                'Accept-Language': 'en'}

    def _pikpak_post(self, url, obj, headers):
        body = json.dumps(obj).encode('utf-8')
        sess = self._get_session()
        if sess is not None:
            try:
                r = sess.post(url, data=body, headers=headers, timeout=self.TIMEOUT)
                if r.status_code == 200:
                    return r.json()
            except Exception:
                pass
        try:
            req = urllib.request.Request(url, data=body, headers=headers)
            with self._get_opener().open(req, timeout=self.TIMEOUT) as resp:
                return json.loads(resp.read().decode('utf-8', 'ignore'))
        except Exception:
            return {}

    def _pikpak_get(self, url, headers):
        sess = self._get_session()
        if sess is not None:
            try:
                r = sess.get(url, headers=headers, timeout=self.TIMEOUT)
                if r.status_code == 200:
                    return r.json()
            except Exception:
                pass
        try:
            req = urllib.request.Request(url, headers=headers)
            with self._get_opener().open(req, timeout=self.TIMEOUT) as resp:
                return json.loads(resp.read().decode('utf-8', 'ignore'))
        except Exception:
            return {}

    def _pikpak_url(self, share_id, kind):
        html = self._get('https://mypikpak.com/s/' + share_id, referer='https://mypikpak.com/')
        if not html:
            return ''
        m = re.search(r'<script type="application/json" data-nuxt-data="nuxt-app"[^>]*>(.*?)</script>', html, re.S)
        if not m:
            return ''
        try:
            data = json.loads(m.group(1))
        except Exception:
            return ''
        share = None
        for e in data:
            if isinstance(e, dict) and 'pass_code_token' in e:
                share = e
                break
        if not share:
            return ''
        try:
            pct = data[share['pass_code_token']]
            files = data[share['files']]
            fo = data[files[0]]
            file_id = data[fo['id']]
        except Exception:
            return ''
        dev = uuid.uuid4().hex
        ts = str(int(time.time() * 1000))
        headers = self._pikpak_headers(dev)
        body = {'client_id': self.PIKPAK_CLIENT,
                'action': 'POST:/config/v1/activity_operation',
                'device_id': dev,
                'meta': {'captcha_sign': self._pikpak_sign(dev, ts),
                         'client_version': 'undefined',
                         'package_name': 'drive.mypikpak.com',
                         'user_id': '',
                         'timestamp': ts}}
        init = self._pikpak_post('https://user.mypikpak.com/v1/shield/captcha/init', body, headers)
        tok = init.get('captcha_token') or ''
        if not tok:
            return ''
        headers2 = dict(headers)
        headers2['X-Captcha-Token'] = tok
        headers2['X-User-Id'] = ''
        url = ('https://api-drive.mypikpak.com/drive/v1/share/file_info?share_id=' + share_id +
               '&file_id=' + file_id + '&pass_code_token=' + urllib.parse.quote(pct))
        info = self._pikpak_get(url, headers2)
        try:
            medias = info['file_info']['medias']
        except Exception:
            return ''
        want = 'Original' if kind == 'orig' else '1080P'
        for media in medias:
            if media.get('media_name') == want:
                try:
                    return media['link']['url']
                except Exception:
                    return ''
        return ''

    def playerContent(self, flag, id, vipFlags):
        if isinstance(id, str) and id.startswith('pikpak://'):
            rest = id[len('pikpak://'):]
            if '/' in rest:
                sid, kind = rest.rsplit('/', 1)
            else:
                sid, kind = rest, 'orig'
            url = self._pikpak_url(sid, kind)
            if url:
                return {'parse': 0, 'url': url,
                        'header': {'User-Agent': self.UA, 'Referer': 'https://mypikpak.com/'}}
            return {'parse': 0, 'url': '', 'header': {'User-Agent': self.UA}}
        return {'parse': 0, 'url': id,
                'header': {'User-Agent': self.UA, 'Referer': self.BASE + '/'}}
