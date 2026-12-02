#Javbar FongMi 蜘蛛 v1.0.8（Kavi，2026-12-02）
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
                    def init(self, extend=""):
                        pass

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
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self.host = 'https://javbar.com'
        self.ua = 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36'
        self.headers = {
            'User-Agent': self.ua,
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'ja-JP,ja;q=0.9,en;q=0.8',
            'Accept-Encoding': 'gzip, deflate',
            'Connection': 'keep-alive',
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
                s.headers.update({
                    'User-Agent': self.ua,
                    'Accept-Language': 'ja-JP,ja;q=0.9,en;q=0.8',
                })
                self._sess = s
            except Exception:
                self._sess = False
        if self._sess is False:
            return None
        return self._sess

    def _get_opener(self):
        if self._opener is None:
            try:
                ctx = ssl.create_default_context()
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
                jar = http.cookiejar.CookieJar()
                self._opener = urllib.request.build_opener(
                    urllib.request.HTTPCookieProcessor(jar),
                    urllib.request.HTTPSHandler(context=ctx),
                )
                self._opener.addheaders = [('User-Agent', self.ua)]
            except Exception:
                self._opener = urllib.request.build_opener()
                self._opener.addheaders = [('User-Agent', self.ua)]
        return self._opener

    def _get(self, url, headers=None):
        h = dict(self.headers)
        if headers:
            h.update(headers)
        try:
            sess = self._session()
            if sess is not None:
                for _ in range(2):
                    try:
                        r = sess.get(url, headers=h, timeout=20)
                        if r.status_code == 200:
                            return r.text
                    except Exception:
                        continue
                return ''
        except Exception:
            pass
        try:
            req = urllib.request.Request(url, headers=h, method='GET')
            with self._get_opener().open(req, timeout=20) as r:
                raw = r.read()
            try:
                return gzip.decompress(raw).decode('utf-8', 'ignore')
            except Exception:
                return raw.decode('utf-8', 'ignore')
        except Exception:
            return ''

    def _post(self, url, data, headers=None):
        h = dict(self.headers)
        if headers:
            h.update(headers)
        try:
            sess = self._session()
            if sess is not None:
                for _ in range(2):
                    try:
                        r = sess.post(url, data=data, headers=h, timeout=20)
                        if r.status_code == 200:
                            return r.text
                    except Exception:
                        continue
                return ''
        except Exception:
            pass
        try:
            h['Content-Type'] = 'application/x-www-form-urlencoded'
            body = urllib.parse.urlencode(data).encode('utf-8')
            req = urllib.request.Request(url, data=body, headers=h, method='POST')
            with self._get_opener().open(req, timeout=20) as r:
                raw = r.read()
            try:
                return gzip.decompress(raw).decode('utf-8', 'ignore')
            except Exception:
                return raw.decode('utf-8', 'ignore')
        except Exception:
            return ''

    def _parse_list(self, html):
        items = []
        if not html:
            return items
        try:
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
                    'vod_name': title or vid,
                    'vod_pic': cover,
                    'vod_remarks': remarks,
                })
        except Exception:
            pass
        return items

    def homeContent(self, filter):
        classes = [
            {'type_id': 'popular', 'type_name': '人気'},
            {'type_id': 'censored', 'type_name': 'モザあり'},
            {'type_id': 'uncensored', 'type_name': '無修正エロ'},
            {'type_id': 'engsub', 'type_name': 'Engsub'},
            {'type_id': 'virtual', 'type_name': 'VR'},
        ]
        try:
            html = self._get(self.host + '/')
            vods = self._parse_list(html)
        except Exception:
            vods = []
        return {'class': classes, 'list': vods}

    def homeVideoContent(self):
        try:
            html = self._get(self.host + '/')
            return {'list': self._parse_list(html)}
        except Exception:
            return {'list': []}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        totals = {'censored': 76597, 'uncensored': 38302, 'engsub': 3060, 'virtual': 5390}
        try:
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
            return {
                'list': self._parse_list(html),
                'page': pg,
                'pagecount': pagecount,
                'limit': 20,
                'total': pagecount * 20
            }
        except Exception:
            return {'list': [], 'page': pg, 'pagecount': 1, 'limit': 20, 'total': 0}

    def _urlget_embed(self, num, sid, nid, referer):
        try:
            resp = self._post(
                self.host + '/api.php/post/urlget/',
                {'ids': num, 'flag': 'player', 'sid': sid, 'nid': nid},
                headers={'Referer': referer, 'X-Requested-With': 'XMLHttpRequest'}
            )
            d = json.loads(resp)
            pm = re.search(r'src="([^"]+)"', d.get('player', ''))
            if pm:
                return pm.group(1)
        except Exception:
            pass
        return ''

    def detailContent(self, ids):
        try:
            vid = ids[0]
            if '/' not in vid:
                return {'list': []}
            cat, num = vid.split('/', 1)
            url = self.host + '/videos/%s/%s.html' % (cat, num)
            html = self._get(url)
            if not html:
                return {'list': []}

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
                label = re.search(r'([^<]+)</button>', html[bm.end():bm.end() + 60])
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
                    play_url.append('正片$' + embed)

            vod = {
                'vod_id': vid,
                'vod_name': title or vid,
                'vod_pic': cover,
                'vod_actor': actor,
                'vod_area': area,
                'vod_year': pubdate,
                'vod_remarks': code,
                'vod_content': content,
                'type_name': tags,
                'vod_play_from': '$$$'.join(play_from) if play_from else 'Server',
                'vod_play_url': '#'.join(play_url) if play_url else '',
            }
            return {'list': [vod]}
        except Exception:
            return {'list': []}

    def searchContent(self, key, quick, pg):
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        try:
            q = urllib.parse.quote(key)
            url = self.host + '/search.html?wd=%s&page=%d' % (q, pg)
            html = self._get(url)
            return {
                'list': self._parse_list(html),
                'page': pg,
                'pagecount': 9999,
                'limit': 20,
                'total': 9999 * 20
            }
        except Exception:
            return {'list': [], 'page': pg, 'pagecount': 1, 'limit': 20, 'total': 0}

    def playerContent(self, flag, id, vipFlags):
        embed = (id or '').strip()
        base_header = {
            'User-Agent': self.ua,
            'Referer': 'https://javbar.com/',
            'Accept': '*/*',
            'Accept-Language': 'ja-JP,ja;q=0.9,en;q=0.8',
        }
        try:
            if 'streamtape.com/e/' in embed or 'streamtape.com/v/' in embed or 'streamtape.to/' in embed:
                html = self._get(embed, headers={
                    'Referer': 'https://javbar.com/',
                    'User-Agent': self.ua,
                }) or ''
                url = ''
                paths = []
                for m in re.finditer(
                    r"""\(['"]([^'"]*get_video\?id=[^'"]+)['"]\)\.substring\((\d+)\)""",
                    html
                ):
                    s, n = m.group(1), int(m.group(2))
                    path = s[n:]
                    ctx = html[max(0, m.start() - 90):m.start()]
                    paths.append((path, 'botlink' in ctx))
                paths.sort(key=lambda x: (0 if x[1] else 1, 0 if x[0].startswith('/get_video') else 1))
                for path, _ in paths:
                    if 'get_video?id=' not in path or 'token=' not in path:
                        continue
                    path = path.strip()
                    if path.startswith('m/'):
                        url = 'https://streamtape.com/' + path[2:]
                    elif path.startswith('/'):
                        url = 'https://streamtape.com' + path
                    elif path.startswith('get_video'):
                        url = 'https://streamtape.com/' + path
                    else:
                        idx = path.find('get_video?')
                        if idx >= 0:
                            url = 'https://streamtape.com/' + path[idx:]
                        else:
                            continue
                    break
                if not url:
                    for pat in (
                        r'id="botlink"[^>]*>([^<]*get_video[^<]*)',
                        r'id="robotlink"[^>]*>([^<]*get_video[^<]*)',
                        r'id="ideoolink"[^>]*>([^<]*get_video[^<]*)',
                    ):
                        m = re.search(pat, html)
                        if m:
                            raw = m.group(1).strip().strip('"\'')
                            if raw.startswith('//'):
                                url = 'https:' + raw
                            elif raw.startswith('/'):
                                url = 'https://streamtape.com' + raw
                            else:
                                url = 'https://streamtape.com/' + raw.lstrip('/')
                            break
                if url and 'get_video?id=' in url and 'token=' in url:
                    url = url.replace('streamtape.com/streamtape.com/', 'streamtape.com/')
                    if 'stream=' not in url:
                        url = url + ('&' if '?' in url else '?') + 'stream=1'
                    return {
                        'parse': 0,
                        'playUrl': '',
                        'url': url,
                        'header': {
                            'User-Agent': self.ua,
                            'Referer': embed,
                        }
                    }
                return {
                    'parse': 1,
                    'playUrl': '',
                    'url': embed,
                    'header': base_header,
                }

            if 'play.javideo.net/embed/' in embed:
                uuid = embed.rstrip('/').split('/')[-1]
                if uuid:
                    try:
                        tok_headers = {
                            'User-Agent': self.ua,
                            'Referer': embed,
                            'Origin': 'https://play.javideo.net',
                            'Accept': 'application/json, text/plain, */*',
                            'Accept-Language': 'en-US,en;q=0.9,ja;q=0.8',
                            'Sec-Fetch-Dest': 'empty',
                            'Sec-Fetch-Mode': 'cors',
                            'Sec-Fetch-Site': 'same-origin',
                        }
                        tok = self._get(
                            'https://play.javideo.net/api/playlist-token/' + urllib.parse.quote(uuid),
                            headers=tok_headers
                        )
                        if tok and tok.strip().startswith('{'):
                            d = json.loads(tok)
                            t = (d.get('t') or '').strip()
                            if t:
                                play = 'https://play.javideo.net/v/' + t
                                return {
                                    'parse': 0,
                                    'playUrl': '',
                                    'url': play,
                                    'header': {
                                        'User-Agent': self.ua,
                                        'Referer': embed,
                                        'Origin': 'https://play.javideo.net',
                                    }
                                }
                    except Exception:
                        pass
                return {
                    'parse': 1,
                    'playUrl': '',
                    'url': embed,
                    'header': {
                        'User-Agent': self.ua,
                        'Referer': 'https://javbar.com/',
                        'Origin': 'https://play.javideo.net',
                    }
                }

            if self.isVideoFormat(embed):
                return {
                    'parse': 0,
                    'playUrl': '',
                    'url': embed,
                    'header': base_header,
                }
            return {
                'parse': 1,
                'playUrl': '',
                'url': embed,
                'header': base_header,
            }
        except Exception:
            return {
                'parse': 1,
                'playUrl': '',
                'url': embed,
                'header': base_header,
            }

    def isVideoFormat(self, url):
        if not url:
            return False
        if 'play.javideo.net/v/' in url:
            return True
        return url.endswith('.m3u8') or url.endswith('.mp4') or '.m3u8?' in url or '.mp4?' in url

    def localProxy(self, param):
        return [200, 'video/MP2T', {}, '']
