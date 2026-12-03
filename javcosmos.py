#javcosmos FongMi 蜘蛛 v1.0.0（Kavi，2026-12-03）

import gzip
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
    SITE_NAME = 'javcosmos'
    BASE = 'https://javcosmos.com'
    UA = ('Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36')
    TIMEOUT = 10
    GENRES = [('4025', '单体作品'), ('5001', '中出'), ('2001', '巨乳'),
              ('1039', '人妻・主妇'), ('1014', '熟女'), ('4024', '素人'),
              ('5002', '口交'), ('1027', '美少女'), ('6012', '4小时以上'),
              ('4106', '骑乘位'), ('1031', '痴女'), ('5022', '3P・4P')]
    ACTRESSES = [('356', '蓮実クレア'), ('409', 'AIKA'), ('24', '美園和花'),
                 ('467', '吉根ゆりあ'), ('395', '百永さりな'),
                 ('1061', '向井藍'), ('89', '辻井ほのか'), ('81', '小花のん')]
    MAKERS = [('1', 'MOODYZ'), ('220161', 'PRESTIGE'),
              ('108', 'S1 NO.1 STYLE'), ('14', 'Madonna'),
              ('2387', 'SOD Create'), ('16', 'KMP')]
    CARD_RE = re.compile(r'(<a class="work-card[^"]*"[^>]*href="/work/(\d+)[^"]*"[^>]*>)(.*?)</a>', re.S)
    IMG_RE = re.compile(r'<img[^>]+src="([^"]+)"')

    def getName(self):
        return self.SITE_NAME

    def init(self, extend=""):
        self.extend = extend or ''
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

    def _get(self, url, referer=''):
        headers = {'User-Agent': self.UA,
                   'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                   'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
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
                        return r.text
                except Exception:
                    pass
        try:
            req = urllib.request.Request(url, headers=headers)
            with self._get_opener().open(req, timeout=self.TIMEOUT) as resp:
                raw = resp.read()
            return raw.decode('utf-8', 'ignore')
        except http.client.IncompleteRead as e:
            return (e.partial or b'').decode('utf-8', 'ignore')
        except urllib.error.HTTPError as e:
            try:
                return e.read().decode('utf-8', 'ignore')
            except Exception:
                return ''
        except Exception:
            return ''

    def _post_json(self, url, obj, referer='', save_key=False):
        body = json.dumps(obj).encode('utf-8')
        headers = {'User-Agent': self.UA,
                   'Content-Type': 'application/json',
                   'Accept': 'application/json',
                   'Referer': referer or self.BASE + '/'}
        sess = self._get_session()
        if sess is not None:
            try:
                r = sess.post(url, data=body, headers=headers, timeout=self.TIMEOUT)
                if r.status_code == 200:
                    if save_key:
                        self._video_key = sess.cookies.get('site_video_key') or ''
                    return r.json()
                return {}
            except Exception:
                pass
        try:
            req = urllib.request.Request(url, data=body, headers=headers)
            with self._get_opener().open(req, timeout=self.TIMEOUT) as resp:
                data = json.loads(resp.read().decode('utf-8', 'ignore'))
            if save_key:
                key = ''
                for c in getattr(self, '_jar', []):
                    if c.name == 'site_video_key':
                        key = c.value
                self._video_key = key
            return data
        except Exception:
            return {}

    def _pg(self, pg):
        try:
            p = int(pg)
        except Exception:
            p = 1
        return p if p > 0 else 1

    def _clean(self, s):
        s = re.sub(r'<[^>]+>', ' ', s or '')
        s = html_mod.unescape(s)
        return re.sub(r'\s+', ' ', s).strip()

    def _cards(self, html):
        out = []
        seen = set()
        for m in self.CARD_RE.finditer(html or ''):
            wid = m.group(2)
            if wid in seen:
                continue
            seen.add(wid)
            inner = m.group(3)
            playable = 'data-work-playable="true"' in m.group(1)
            pic = ''
            im = self.IMG_RE.search(inner)
            if im:
                pic = html_mod.unescape(im.group(1))
            code = ''
            am = re.search(r'alt="([^"]+?)\s*封面"', inner)
            if am:
                code = am.group(1).strip()
            title = ''
            hm = re.search(r'<h3[^>]*>(.*?)</h3>', inner, re.S)
            if hm:
                title = self._clean(hm.group(1))
            date = ''
            actor = ''
            bm = re.search(r'<div class="work-card-bottom">(.*?)</div>', inner, re.S)
            if bm:
                parts = [self._clean(x) for x in re.findall(r'<span[^>]*>(.*?)</span>', bm.group(1), re.S)]
                for p in parts:
                    if re.match(r'^\d{4}-\d{2}-\d{2}$', p):
                        date = p
                    elif p and not actor:
                        actor = p
            name = (code + ' ' + title).strip() if code else title
            remarks = date
            if playable:
                remarks = (remarks + ' 有资源').strip()
            if '中文字幕' in inner:
                remarks = (remarks + ' 中文字幕').strip()
            out.append({'vod_id': wid, 'vod_name': name or wid,
                        'vod_pic': pic, 'vod_remarks': remarks,
                        'vod_actor': actor, 'vod_year': date[:4]})
        return out

    def _page_url(self, base, pg):
        if pg <= 1:
            return base
        sep = '&' if '?' in base else '?'
        return base + sep + 'page=' + str(pg)

    def _list(self, base, pg, per_page):
        p = self._pg(pg)
        if base.endswith('/works') and p > 1:
            return {'list': [], 'page': p, 'pagecount': 1, 'limit': 90, 'total': 24}
        vods = self._cards(self._get(self._page_url(base, p)))
        if len(vods) >= per_page:
            return {'list': vods, 'page': p, 'pagecount': p + 1, 'limit': 90, 'total': 999999}
        return {'list': vods, 'page': p, 'pagecount': p, 'limit': 90,
                'total': (p - 1) * per_page + len(vods)}

    def _dd(self, html, label):
        m = re.search(r'<dt>' + re.escape(label) + r'</dt>\s*<dd>(.*?)</dd>', html, re.S)
        if not m:
            return ''
        return self._clean(m.group(1))

    def _dd_list(self, html, label):
        m = re.search(r'<dt>' + re.escape(label) + r'</dt>\s*<dd>(.*?)</dd>', html, re.S)
        if not m:
            return []
        return [self._clean(x) for x in re.findall(r'>([^<>]+)</', m.group(1)) if self._clean(x)]

    def _session_url(self, wid, code, variant):
        body = {'workId': wid, 'code': code}
        if variant == 'standard':
            body['variant'] = 'standard'
        data = self._post_json(self.BASE + '/api/video/sessions', body,
                               self.BASE + '/work/' + str(wid), save_key=True)
        if not data.get('success'):
            return ''
        url = data.get('playlistUrl') or ''
        if url.startswith('/'):
            return self.BASE + url
        return url

    def _code_of(self, wid):
        html = self._get(self.BASE + '/work/' + str(wid))
        tm = re.search(r'<title>([^<]+)</title>', html or '')
        if not tm:
            return ''
        parts = [p.strip() for p in self._clean(tm.group(1)).split('·')]
        return parts[0] if parts else ''

    def homeContent(self, filter):
        classes = [{'type_id': 'discover', 'type_name': '最新发售'},
                   {'type_id': 'discover_old', 'type_name': '最旧'},
                   {'type_id': 'upcoming', 'type_name': '即将发售'},
                   {'type_id': 'ltx', 'type_name': 'LTX专区'},
                   {'type_id': 'works', 'type_name': '推荐作品'}]
        for gid, name in self.GENRES:
            classes.append({'type_id': 'genre:' + gid, 'type_name': name})
        for aid, name in self.ACTRESSES:
            classes.append({'type_id': 'actress:' + aid, 'type_name': name})
        for mid, name in self.MAKERS:
            classes.append({'type_id': 'maker:' + mid, 'type_name': name})
        return {'class': classes, 'filters': {}}

    def homeVideoContent(self):
        return {'list': self._list(self.BASE + '/discover?playable=1', 1, 48)['list']}

    def categoryContent(self, tid, pg, filter, extend):
        tid = (tid or 'discover').strip()
        if tid == 'discover':
            return self._list(self.BASE + '/discover?playable=1', pg, 48)
        if tid == 'discover_old':
            return self._list(self.BASE + '/discover?sort=oldest&playable=1', pg, 48)
        if tid == 'upcoming':
            return self._list(self.BASE + '/discover?view=upcoming', pg, 48)
        if tid == 'ltx':
            return self._list(self.BASE + '/zones/ltx?playable=1', pg, 24)
        if tid == 'works':
            return self._list(self.BASE + '/works', pg, 24)
        if tid.startswith('genre:'):
            return self._list(self.BASE + '/genre/' + tid[6:] + '?playable=1', pg, 48)
        if tid.startswith('actress:'):
            return self._list(self.BASE + '/actress/' + tid[8:], pg, 24)
        if tid.startswith('maker:'):
            return self._list(self.BASE + '/maker/' + tid[6:] + '?playable=1', pg, 48)
        return self._list(self.BASE + '/discover?playable=1', pg, 48)

    def searchContent(self, key, quick, pg="1"):
        key = (key or '').strip()
        if not key:
            return {'list': []}
        html = self._get(self.BASE + '/search?q=' + urllib.parse.quote(key))
        vods = self._cards(html)
        if vods:
            return {'list': vods}
        m = re.search(r'NEXT_REDIRECT;replace;(/actress/\d+|/maker/\d+|/work/\d+);', html or '')
        if m:
            path = m.group(1)
            if path.startswith('/work/'):
                return self.detailContent([path.split('/')[2]])
            per = 24 if path.startswith('/actress/') else 48
            return {'list': self._list(self.BASE + path, 1, per)['list']}
        m = re.search(r'href[\\]*":[\\]*/actress/(\d+)', html or '')
        if m:
            return {'list': self._list(self.BASE + '/actress/' + m.group(1), 1, 24)['list']}
        m = re.search(r'href[\\]*":[\\]*/maker/(\d+)', html or '')
        if m:
            return {'list': self._list(self.BASE + '/maker/' + m.group(1) + '?playable=1', 1, 48)['list']}
        return {'list': []}

    def detailContent(self, ids):
        try:
            wid = int(str(ids[0]))
        except Exception:
            return {'list': []}
        html = self._get(self.BASE + '/work/' + str(wid))
        if not html or '<title>' not in html:
            return {'list': []}
        tm = re.search(r'<title>([^<]+)</title>', html)
        title = self._clean(tm.group(1)) if tm else ''
        parts = [p.strip() for p in title.split('·')]
        code = parts[0] if parts else ''
        cn = parts[1] if len(parts) > 1 else ''
        if not code:
            return {'list': []}
        pic = ''
        cm = re.search(r'<img[^>]*alt="[^"]*封面"[^>]*src="([^"]+)"', html)
        if cm:
            pic = html_mod.unescape(cm.group(1))
        if not pic:
            im = re.search(r'<img[^>]+src="(https?://[^"]+)"', html)
            if im:
                pic = html_mod.unescape(im.group(1))
        stills = []
        seen = set()
        for m in re.finditer(r'(https?://[^"\'\s\\]+?jp-(\d+)\.jpg)', html):
            url = html_mod.unescape(m.group(1))
            if url not in seen:
                seen.add(url)
                stills.append((int(m.group(2)), url))
        stills.sort()
        still_urls = [u for _, u in stills]
        date = self._dd(html, '发售日期')
        dur = self._dd(html, '时长')
        maker = self._dd(html, '制作片商')
        genres = self._dd_list(html, '类别')
        actors = [a for a in self._dd_list(html, '出演者') if a not in ('♀︎', '♂︎')]
        director = self._dd(html, '导演')
        jp = ''
        jm = re.search(r'<p class="work-title-original"[^>]*>(.*?)</p>', html, re.S)
        if jm:
            jp = self._clean(jm.group(1)).replace('日文原名', '', 1).strip()
        sub = bool(re.search(r'standardSubtitle.{0,40}?\.vtt', html))
        pm = re.search(r'playSnapshot[\\]*":\{[\\]*"state[\\]*":[\\]*"ready[\\]*",[\\]*"count[\\]*":[\\]*"(\d+)', html)
        playable = bool(pm and int(pm.group(1)) > 0)
        name = (code + ' ' + cn).strip() if cn else code
        remarks = ' '.join([x for x in [date, dur] if x])
        if sub:
            remarks = (remarks + ' 中文字幕').strip()
        vod = {'vod_id': str(wid), 'vod_name': name, 'vod_pic': pic,
               'vod_remarks': remarks, 'vod_actor': ' / '.join(actors),
               'vod_director': director, 'vod_area': maker,
               'vod_year': date[:4], 'vod_tag': ' / '.join(genres),
               'vod_content': jp or cn}
        sources = []
        urls = []
        if playable:
            sources.append('标准')
            urls.append(code + '$play:' + str(wid) + ':' + code + ':standard')
            sources.append('无码泄露')
            urls.append(code + '$play:' + str(wid) + ':' + code + ':leak')
        if still_urls:
            sources.append('剧照')
            chunks = []
            for i in range(0, len(still_urls), 20):
                part = still_urls[i:i + 20]
                chunks.append('图集' + str(i // 20 + 1) + '$pics://' + ','.join(part))
            urls.append('#'.join(chunks))
            sources.append('单张')
            urls.append('#'.join(['图' + str(i + 1) + '$' + u for i, u in enumerate(still_urls)]))
        if sources:
            vod['vod_play_from'] = '$$$'.join(sources)
            vod['vod_play_url'] = '$$$'.join(urls)
        return {'list': [vod]}

    def _play_header(self, wid):
        head = {'User-Agent': self.UA,
                'Referer': self.BASE + '/work/' + str(wid)}
        key = getattr(self, '_video_key', '') or ''
        if key:
            head['Cookie'] = 'site_video_key=' + key
        return json.dumps(head, ensure_ascii=False)

    def playerContent(self, flag, id, vipFlags):
        sid = str(id or '')
        if sid.startswith('play:'):
            parts = sid.split(':')
            if len(parts) != 4:
                return {'parse': 0, 'url': '', 'header': ''}
            try:
                wid = int(parts[1])
            except Exception:
                return {'parse': 0, 'url': '', 'header': ''}
            url = self._session_url(wid, parts[2], parts[3])
            if not url:
                return {'parse': 0, 'url': '', 'header': ''}
            return {'parse': 0, 'url': url, 'header': self._play_header(wid)}
        if sid.startswith('/api/video/media/stream?'):
            head = {'User-Agent': self.UA, 'Referer': self.BASE + '/'}
            key = getattr(self, '_video_key', '') or ''
            if key:
                head['Cookie'] = 'site_video_key=' + key
            return {'parse': 0, 'url': self.BASE + sid,
                    'header': json.dumps(head, ensure_ascii=False)}
        if sid.startswith('pics://') or sid.startswith('http'):
            return {'parse': 0, 'url': sid,
                    'header': json.dumps({'User-Agent': self.UA,
                                          'Referer': self.BASE + '/'},
                                         ensure_ascii=False)}
        try:
            wid = int(sid)
        except Exception:
            return {'parse': 0, 'url': '', 'header': ''}
        code = self._code_of(wid)
        url = self._session_url(wid, code, 'standard')
        if not url:
            return {'parse': 0, 'url': '', 'header': ''}
        return {'parse': 0, 'url': url, 'header': self._play_header(wid)}
