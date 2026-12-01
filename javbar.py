# Javbar FongMi 蜘蛛 v1.0.3（Kavi，2026-12-02）
try:
    from base.spider import BaseSpider
except ImportError:
    try:
        from base import BaseSpider
    except ImportError:
        try:
            import sys
            sys.path.append('base')
            from spider import BaseSpider
        except ImportError:
            class BaseSpider(object):
                def __init__(self):
                    pass
                def fetch(self, url, headers=None):
                    return ''
                def post(self, url, data=None, headers=None):
                    return ''
import re
import json
import gzip
import ssl
import urllib.request
import urllib.parse
import urllib.error
import http.cookiejar
try:
    import requests
except Exception:
    requests = None


class Spider(BaseSpider):
    def __init__(self):
        super(Spider, self).__init__()
        self.host = 'https://javbar.com'
        self.ua = 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36'
        self.headers = {
            'User-Agent': self.ua,
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'ja-JP,ja;q=0.9,en;q=0.8',
        }
        self._sess = None
        self._opener = None

    def getName(self):
        return 'Javbar'

    def init(self, extend=""):
        self.extend = extend or ''
        self._sess = None
        self._opener = None

    def _session(self):
        if self._sess is None and requests is not None:
            try:
                s = requests.Session()
                s.headers.update({'User-Agent': self.ua, 'Accept-Language': 'ja-JP,ja;q=0.9,en;q=0.8'})
                self._sess = s
            except Exception:
                self._sess = False
        if self._sess is False:
            return None
        return self._sess

    def _get_opener(self):
        if self._opener is None:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            jar = http.cookiejar.CookieJar()
            self._opener = urllib.request.build_opener(
                urllib.request.HTTPCookieProcessor(jar),
                urllib.request.HTTPSHandler(context=ctx),
            )
            self._opener.addheaders = [('User-Agent', self.ua)]
        return self._opener

    def _get(self, url, headers=None):
        h = dict(self.headers)
        if headers:
            h.update(headers)
        sess = None
        try:
            sess = self._session()
        except Exception:
            sess = None
        if sess is not None:
            for _ in range(2):
                try:
                    r = sess.get(url, headers=h, timeout=20)
                    if r.status_code == 200:
                        return r.text
                except Exception:
                    continue
            return ''
        req = urllib.request.Request(url, headers=h, method='GET')
        try:
            with self._get_opener().open(req, timeout=20) as r:
                raw = r.read()
        except Exception:
            return ''
        try:
            return gzip.decompress(raw).decode('utf-8', 'ignore')
        except Exception:
            return raw.decode('utf-8', 'ignore')

    def _post(self, url, data, headers=None):
        h = dict(self.headers)
        if headers:
            h.update(headers)
        sess = None
        try:
            sess = self._session()
        except Exception:
            sess = None
        if sess is not None:
            for _ in range(2):
                try:
                    r = sess.post(url, data=data, headers=h, timeout=20)
                    if r.status_code == 200:
                        return r.text
                except Exception:
                    continue
            return ''
        h['Content-Type'] = 'application/x-www-form-urlencoded'
        body = urllib.parse.urlencode(data).encode('utf-8')
        req = urllib.request.Request(url, data=body, headers=h, method='POST')
        try:
            with self._get_opener().open(req, timeout=20) as r:
                raw = r.read()
        except Exception:
            return ''
        try:
            return gzip.decompress(raw).decode('utf-8', 'ignore')
        except Exception:
            return raw.decode('utf-8', 'ignore')

    def _parse_list(self, html):
        items = []
        for block in re.split(r'<div class="tray-item">', html)[1:]:
            m = re.search(r'href="(/videos/[^"]+\.html)"', block)
            if not m:
                continue
            href = m.group(1)
            mm = re.match(r'/videos/([^/]+)/(\d+)\.html', href)
            if not mm:
                continue
            vid = '%s/%s' % (mm.group(1), mm.group(2))
            cover = ''
            dm = re.search(r'data-src="([^"]+)"', block)
            if dm:
                cover = dm.group(1)
            else:
                sm = re.search(r'<img[^>]*src="([^"]+)"', block)
                if sm:
                    cover = sm.group(1)
            if 'blank.gif' in cover:
                cover = ''
            if cover and 'dmm.co.jp' in cover and 'images.x6av.com' not in cover:
                cover = 'https://images.x6av.com/getimages.php?src=' + cover
            title = ''
            tm = re.search(r'<div class="tray-item-title">(.*?)</div>', block, re.S)
            if tm:
                title = re.sub(r'<[^>]+>', '', tm.group(1)).strip()
            if not title:
                am = re.search(r'alt="([^"]*)"', block)
                if am:
                    title = am.group(1).strip()
            remarks = ''
            q = re.search(r'<span class="tray-item-quality">([^<]+)</span>', block)
            if q:
                remarks = q.group(1)
            dm2 = re.search(r'<div class="tray-film-views">(.*?)</div>', block, re.S)
            if dm2 and dm2.group(1).strip():
                remarks = (remarks + ' ' + dm2.group(1).strip()).strip() if remarks else dm2.group(1).strip()
            items.append({
                'vod_id': vid,
                'vod_name': title,
                'vod_pic': cover,
                'vod_remarks': remarks,
            })
        return items

    def homeContent(self, filter):
        classes = [
            {'type_id': 'popular', 'type_name': '人気'},
            {'type_id': 'censored', 'type_name': 'モザあり'},
            {'type_id': 'uncensored', 'type_name': '無修正エロ'},
            {'type_id': 'engsub', 'type_name': 'Engsub'},
            {'type_id': 'virtual', 'type_name': 'VR'},
        ]
        html = self._get(self.host + '/')
        vods = self._parse_list(html)
        return {'class': classes, 'list': vods}

    def homeVideoContent(self):
        html = self._get(self.host + '/')
        return {'list': self._parse_list(html)}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg)
        totals = {'censored': 76597, 'uncensored': 38302, 'engsub': 3060, 'virtual': 5390}
        if tid == 'popular':
            if pg <= 1:
                url = self.host + '/label/popular.html'
            else:
                url = self.host + '/label/popular/page/%d.html' % pg
            pagecount = 100
        else:
            if pg <= 1:
                url = self.host + '/category/%s.html' % tid
            else:
                url = self.host + '/category/%s-%d.html' % (tid, pg)
            pagecount = totals.get(tid, 1) // 20 + 1
        html = self._get(url)
        return {'list': self._parse_list(html), 'page': pg, 'pagecount': pagecount, 'limit': 20, 'total': pagecount * 20}

    def _urlget_embed(self, num, sid, nid, referer):
        resp = self._post(self.host + '/api.php/post/urlget/',
                          {'ids': num, 'flag': 'player', 'sid': sid, 'nid': nid},
                          headers={'Referer': referer, 'X-Requested-With': 'XMLHttpRequest'})
        try:
            d = json.loads(resp)
            pm = re.search(r'src="([^"]+)"', d.get('player', ''))
            if pm:
                return pm.group(1)
        except Exception:
            pass
        return ''

    def detailContent(self, ids):
        vid = ids[0]
        cat, num = vid.split('/', 1)
        url = self.host + '/videos/%s/%s.html' % (cat, num)
        html = self._get(url)
        title = ''
        m = re.search(r'<h1 class="film-info-title"[^>]*>(.*?)</h1>', html, re.S)
        if m:
            title = re.sub(r'<[^>]+>', '', m.group(1)).strip()
        cover = ''
        m = re.search(r"background: url\((https://images\.x6av\.com[^)]+)\)", html)
        if m:
            cover = m.group(1)
        if not cover:
            m = re.search(r'<img[^>]*class="tray-item-thumbnail"[^>]*src="([^"]+)"', html)
            if m:
                cover = m.group(1)
        actor = ''
        m = re.search(r'出演者:</div>(.*?)</div>', html, re.S)
        if m:
            actor = ', '.join(re.findall(r'class="info-actor"[^>]*>([^<]+)</a>', m.group(1)))
        area = ''
        m = re.search(r'メーカー:</div>(.*?)</div>', html, re.S)
        if m:
            mm = re.search(r'class="info-area"[^>]*>([^<]+)</a>', m.group(1))
            if mm:
                area = mm.group(1)
        tags = ''
        m = re.search(r'ジャンル:</div>(.*?)</div>', html, re.S)
        if m:
            tags = ', '.join(re.findall(r'class="info-tag"[^>]*>([^<]+)</a>', m.group(1)))
        pubdate = ''
        m = re.search(r'発売日:</div><span class="info-normal">([^<]+)</span>', html)
        if m:
            pubdate = m.group(1)
        code = ''
        m = re.search(r'品番:</div><span class="info-normal">([^<]+)</span>', html)
        if m:
            code = m.group(1).upper()
        content = ''
        m = re.search(r'<div class="film-info-description">(.*?)</div>', html, re.S)
        if m:
            content = re.sub(r'<[^>]+>', '', m.group(1)).strip()
        servers = []
        for bm in re.finditer(r'<button[^>]*id="playerserver"[^>]*>', html):
            tag = bm.group(0)
            sid = re.search(r'data-sid="(\d+)"', tag)
            nid = re.search(r'data-nid="(\d+)"', tag)
            label = re.search(r'([^<]+)</button>', html[bm.end():bm.end()+60])
            if sid and nid:
                servers.append((sid.group(1), nid.group(1), label.group(1).strip() if label else 'Server'))
        if not servers:
            servers = [('1', '1', 'SV Server'), ('1', '2', 'ST Server')]
        play_from = []
        play_url = []
        for sid, nid, name in servers:
            embed = self._urlget_embed(num, sid, nid, url)
            if embed:
                play_from.append(name)
                play_url.append(embed)
        vod = {
            'vod_id': vid,
            'vod_name': title,
            'vod_pic': cover,
            'vod_actor': actor,
            'vod_area': area,
            'vod_year': pubdate,
            'vod_remarks': code,
            'vod_content': content,
            'type_name': tags,
            'vod_play_from': '$$$'.join(play_from),
            'vod_play_url': '#'.join(play_url),
        }
        return {'list': [vod]}

    def searchContent(self, key, quick, pg):
        pg = int(pg)
        q = urllib.parse.quote(key)
        url = self.host + '/search.html?wd=%s&page=%d' % (q, pg)
        html = self._get(url)
        return {'list': self._parse_list(html), 'page': pg, 'pagecount': 9999, 'limit': 20, 'total': 9999 * 20}

    def playerContent(self, flag, id, vipFlags):
        embed = id
        if 'streamtape.com/e/' in embed:
            try:
                html = self._get(embed, headers={'Referer': 'https://javbar.com/'})
                m = re.search(r'id="(?:ideoolink|botlink|robotlink)"[^>]*>([^<]*get_video[^<]*)</(?:div|span)>', html)
                if m:
                    raw = m.group(1).strip()
                    url = 'https://' + raw.lstrip('/')
                    if 'get_video?id=' in url and 'token=' in url:
                        return {'parse': 0, 'playUrl': '', 'url': url, 'header': {'Referer': embed, 'User-Agent': self.ua}}
            except Exception:
                pass
            return {'parse': 1, 'playUrl': '', 'url': embed, 'header': {'Referer': 'https://javbar.com/', 'User-Agent': self.ua}}
        if 'play.javideo.net/embed/' in embed:
            uuid = embed.rstrip('/').split('/')[-1]
            try:
                tok = self._get('https://play.javideo.net/api/playlist-token/' + urllib.parse.quote(uuid),
                                headers={'Referer': embed, 'Accept': 'application/json'})
                d = json.loads(tok)
                t = d.get('t', '')
                if t:
                    return {'parse': 0, 'playUrl': '', 'url': 'https://play.javideo.net/v/' + t, 'header': {'Referer': embed, 'User-Agent': self.ua}}
            except Exception:
                pass
            return {'parse': 1, 'playUrl': '', 'url': embed, 'header': {'Referer': 'https://javbar.com/', 'User-Agent': self.ua}}
        return {'parse': 1, 'playUrl': '', 'url': embed, 'header': {'Referer': 'https://javbar.com/', 'User-Agent': self.ua}}

    def isVideoFormat(self, url):
        if 'play.javideo.net/v/' in url:
            return True
        return url.endswith('.m3u8') or url.endswith('.mp4') or '.m3u8?' in url or '.mp4?' in url

    def localProxy(self, param):
        return [200, 'video/MP2T', '', '']
