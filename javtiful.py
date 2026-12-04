#Javtiful FongMi 蜘蛛 v1.0.1（Kavi，2026-12-04）

import gzip
import html
import http.client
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
    SITE_NAME = 'Javtiful'
    HOST = 'https://javtiful.com'
    UA = ('Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36')
    TIMEOUT = 15
    PER_PAGE = 23

    def getName(self):
        return self.SITE_NAME

    def init(self, extend=''):
        self.extend = extend or ''
        self._opener = None
        return

    def _opener_get(self):
        if self._opener is not None:
            return self._opener
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(),
            urllib.request.HTTPSHandler(context=ctx))
        opener.addheaders = [('User-Agent', self.UA),
                             ('Accept', 'text/html,application/json,*/*'),
                             ('Accept-Encoding', 'gzip'),
                             ('Referer', self.HOST + '/main')]
        self._opener = opener
        return opener

    def _decode(self, raw, encoding):
        if encoding == 'gzip' or raw[:2] == b'\x1f\x8b':
            try:
                return gzip.decompress(raw)
            except Exception:
                try:
                    return zlib.decompressobj(31).decompress(raw)
                except Exception:
                    return raw
        return raw

    def _fetch(self, url, data=None, headers=None):
        last = None
        best = b''
        if data is None:
            net = getattr(self, 'net', None)
            if net is not None and hasattr(net, 'req'):
                try:
                    h = {'User-Agent': self.UA, 'Referer': self.HOST + '/main',
                         'Accept': 'text/html,application/json,*/*', 'Accept-Encoding': 'gzip'}
                    if headers:
                        h.update(headers)
                    resp = net.req(url, {'headers': h, 'timeout': self.TIMEOUT * 1000, 'buffer': 3})
                    if resp is not None:
                        code = int(resp.get('code') or 0)
                        raw = resp.get('content') or b''
                        if isinstance(raw, str):
                            raw = raw.encode('utf-8', 'ignore')
                        if code == 200 and raw:
                            head = resp.get('headers') or {}
                            enc = ''
                            for k, v in head.items():
                                if str(k).lower() == 'content-encoding':
                                    enc = str(v).lower()
                            return self._decode(raw, enc)
                except Exception:
                    pass
        for attempt in range(4):
            try:
                req = urllib.request.Request(url, data=data)
                if headers:
                    for k, v in headers.items():
                        req.add_header(k, v)
                resp = self._opener_get().open(req, timeout=self.TIMEOUT)
                raw = resp.read()
                out = self._decode(raw, resp.headers.get('Content-Encoding'))
                if len(out) > len(best):
                    best = out
                if b'</html>' in out or not out.lstrip().startswith(b'<'):
                    return out
            except http.client.IncompleteRead as e:
                last = e
                if e.partial:
                    try:
                        out = self._decode(e.partial, 'gzip')
                    except Exception:
                        out = b''
                    if len(out) > len(best):
                        best = out
                    if b'</html>' in out:
                        return out
            except Exception as e:
                last = e
            time.sleep(0.5)
        if best.lstrip().startswith(b'<') and b'</html>' not in best:
            try:
                import requests
                h = {'User-Agent': self.UA, 'Referer': self.HOST + '/main'}
                if headers:
                    h.update(headers)
                if data is None:
                    r = requests.get(url, headers=h, timeout=self.TIMEOUT)
                else:
                    r = requests.post(url, data=data, headers=h, timeout=self.TIMEOUT)
                if len(r.content) > len(best):
                    return r.content
            except Exception:
                pass
        if best:
            return best
        try:
            import requests
            h = {'User-Agent': self.UA, 'Referer': self.HOST + '/main'}
            if headers:
                h.update(headers)
            if data is None:
                r = requests.get(url, headers=h, timeout=self.TIMEOUT)
            else:
                r = requests.post(url, data=data, headers=h, timeout=self.TIMEOUT)
            return r.content
        except Exception:
            if best:
                return best
            raise last

    def _text(self, url, data=None, headers=None):
        return self._fetch(url, data=data, headers=headers).decode('utf-8', 'ignore')

    def _pg(self, pg):
        try:
            p = int(pg)
        except Exception:
            p = 1
        return p if p > 0 else 1

    def _abs(self, path):
        if not path:
            return ''
        if path.startswith('http'):
            return path
        return self.HOST + path

    def _clean(self, s):
        return html.unescape(re.sub(r'<[^>]+>', '', s or '')).strip()

    def _code(self, slug):
        return re.sub(r'-reducing-mosaic$', '', slug or '')

    def _cards(self, text):
        out = []
        for block in re.findall(r'<article class="video-card">(.*?)</article>', text, re.S):
            m = re.search(r'href="(/video/(\d+)/([^"]+))"', block)
            if not m:
                continue
            vid = m.group(2) + '/' + m.group(3)
            tm = re.search(r'class="video-card__title"[^>]*title="([^"]+)"', block)
            if tm:
                title = html.unescape(tm.group(1))
            else:
                tm = re.search(r'class="video-card__title"[^>]*>([^<]+)<', block)
                title = html.unescape(tm.group(1).strip()) if tm else vid
            pm = re.search(r'data-front-lazy-src="([^"]+)"', block)
            pic = self._abs(pm.group(1)) if pm else ''
            if 'video-thumb-placeholder' in pic:
                pic = ''
            dm = re.search(r'class="video-card__details">(?:<strong>[^<]*</strong>)?([^<]*)<', block)
            dur = dm.group(1).strip() if dm else ''
            ty = re.search(r'class="video-card__type">([^<]+)<', block)
            typ = ty.group(1).strip() if ty else ''
            mm = re.search(r'class="video-card__meta">([^<]+)<', block)
            meta = mm.group(1).strip() if mm else ''
            remarks = ' · '.join([x for x in [typ, dur, meta] if x])
            out.append({'vod_id': vid, 'vod_name': title, 'vod_pic': pic,
                        'vod_remarks': remarks})
        return out

    def _has_next(self, text):
        return re.search(r'pagination__link" href="[^#][^"]*"[^>]*>Next<', text) is not None

    def _pagecount(self, text):
        pages = [int(x) for x in re.findall(r'\?page=(\d+)', text)]
        return max(pages) if pages else 1

    def _folders(self, text, kind):
        out = []
        if kind == 'cat':
            blocks = re.findall(r'<a class="category-card" href="(/category/([^"]+))"(.*?)</a>', text, re.S)
            for href, slug, inner in blocks:
                nm = re.search(r'category-card__name">([^<]+)<', inner)
                ct = re.search(r'category-card__count">([^<]+)<', inner)
                im = re.search(r'<img[^>]*src="([^"]+)"', inner)
                name = nm.group(1).strip() if nm else slug
                pic = self._abs(im.group(1)) if im else ''
                remarks = ct.group(1).strip() if ct else ''
                out.append({'vod_id': 'cat:' + slug, 'vod_name': name,
                            'vod_pic': pic, 'vod_remarks': remarks})
            return out
        prefix = 'channel:' if kind == 'channel' else 'actress:'
        for inner in re.findall(r'<article class="directory-card[^>]*>(.*?)</article>', text, re.S):
            hm = re.search(r'href="/(channel|actress)/([^"]+)"', inner)
            if not hm:
                continue
            slug = hm.group(2)
            nm = re.search(r'directory-card__name">([^<]+)<', inner)
            ct = re.search(r'directory-card__count">([^<]+)<', inner)
            im = re.search(r'<img[^>]*src="([^"]+)"', inner)
            name = nm.group(1).strip() if nm else slug
            pic = self._abs(im.group(1)) if im else ''
            remarks = ct.group(1).strip() if ct else ''
            out.append({'vod_id': prefix + slug, 'vod_name': name,
                        'vod_pic': pic, 'vod_remarks': remarks})
        return out

    def _list_url(self, tid, pg):
        if tid == 'latest':
            return self.HOST + '/main'
        if tid == 'censored':
            return self.HOST + '/censored?page=' + str(pg)
        if tid == 'uncensored':
            return self.HOST + '/uncensored?page=' + str(pg)
        if tid == 'reducing':
            return self.HOST + '/reducing-mosaic?page=' + str(pg)
        if tid.startswith('cat:'):
            return self.HOST + '/category/' + tid[4:] + '?page=' + str(pg)
        if tid.startswith('channel:'):
            return self.HOST + '/channel/' + tid[8:] + '?page=' + str(pg)
        if tid.startswith('actress:'):
            return self.HOST + '/actress/' + tid[8:] + '?page=' + str(pg)
        return ''

    def homeContent(self, filter, pg):
        classes = [{'type_id': 'latest', 'type_name': '最新'},
                   {'type_id': 'censored', 'type_name': '有码'},
                   {'type_id': 'uncensored', 'type_name': '无码'},
                   {'type_id': 'reducing', 'type_name': '减码'},
                   {'type_id': 'cats', 'type_name': '分类'},
                   {'type_id': 'channels', 'type_name': '频道'},
                   {'type_id': 'actresses', 'type_name': '女优'}]
        try:
            text = self._text(self.HOST + '/main')
            videos = self._cards(text)
        except Exception:
            videos = []
        return {'class': classes, 'list': videos}

    def homeVideoContent(self):
        try:
            text = self._text(self.HOST + '/main')
            videos = self._cards(text)
        except Exception:
            videos = []
        return {'list': videos}

    def categoryContent(self, tid, pg, filter, extend):
        p = self._pg(pg)
        if tid == 'cats':
            try:
                text = self._text(self.HOST + '/categories')
                videos = self._folders(text, 'cat')
            except Exception:
                videos = []
            return {'list': videos, 'page': p, 'pagecount': 1, 'limit': 90, 'total': len(videos)}
        if tid == 'channels':
            try:
                text = self._text(self.HOST + '/channels?page=' + str(p))
                videos = self._folders(text, 'channel')
                pagecount = self._pagecount(text)
            except Exception:
                videos = []
                pagecount = 1
            return {'list': videos, 'page': p, 'pagecount': pagecount, 'limit': 90, 'total': len(videos)}
        if tid == 'actresses':
            try:
                text = self._text(self.HOST + '/actresses?page=' + str(p))
                videos = self._folders(text, 'actress')
                pagecount = self._pagecount(text)
            except Exception:
                videos = []
                pagecount = 1
            return {'list': videos, 'page': p, 'pagecount': pagecount, 'limit': 90, 'total': len(videos)}
        url = self._list_url(tid, p)
        if not url:
            return {'list': [], 'page': p, 'pagecount': 1, 'limit': 90, 'total': 0}
        text = ''
        try:
            text = self._text(url)
            videos = self._cards(text)
            pagecount = self._pagecount(text)
        except Exception:
            videos = []
            pagecount = 1
        if tid == 'latest' and p > 1:
            videos = []
            pagecount = 1
        if len(videos) >= self.PER_PAGE and self._has_next(text) and pagecount <= p + 1:
            pagecount = 9999
        return {'list': videos, 'page': p, 'pagecount': pagecount, 'limit': 90, 'total': 999999}

    def _folder_detail(self, tid):
        base = tid.split(':', 1)[1]
        if tid.startswith('cat:'):
            url = self.HOST + '/category/' + base + '?page=1'
        elif tid.startswith('channel:'):
            url = self.HOST + '/channel/' + base + '?page=1'
        else:
            url = self.HOST + '/actress/' + base + '?page=1'
        text = self._text(url)
        videos = self._cards(text)
        eps = []
        for v in videos:
            slug = v['vod_id'].split('/', 1)[1]
            eps.append(self._code(slug) + '$' + v['vod_id'])
        pic = videos[0]['vod_pic'] if videos else ''
        name = base.replace('-', ' ').title()
        return {'vod_id': tid, 'vod_name': name, 'vod_pic': pic,
                'vod_play_from': '视频列表', 'vod_play_url': '#'.join(eps)}

    def detailContent(self, ids):
        vid = ids[0]
        if vid.startswith('cat:') or vid.startswith('channel:') or vid.startswith('actress:'):
            try:
                return {'list': [self._folder_detail(vid)]}
            except Exception:
                return {'list': []}
        url = self.HOST + '/video/' + vid
        try:
            text = self._text(url)
        except Exception:
            return {'list': []}
        tm = re.search(r'<h1 id="watch-video-title">([^<]+)</h1>', text)
        title = html.unescape(tm.group(1).strip()) if tm else vid
        pm = re.search(r'"videoPoster":"([^"]+)"', text)
        if not pm:
            pm = re.search(r'<video[^>]*poster="([^"]+)"', text)
        pic = self._abs(pm.group(1)) if pm else ''
        vm = re.search(r'class="watch-stats">\s*<span>([^<]+)</span>', text)
        views = vm.group(1).strip() if vm else ''
        dm = re.search(r'Added on (\d{4}-\d{2}-\d{2})', text)
        date = dm.group(1) if dm else ''
        actors = [self._clean(x) for x in re.findall(r'class="watch-actor-card"[^>]*>\s*<img[^>]*>\s*<span>([^<]+)</span>', text)]
        cats = []
        for href, name in re.findall(r'href="/category/([^"]+)"[^>]*>([^<]+)<', text):
            name = self._clean(name)
            if name and name not in cats:
                cats.append(name)
        chs = []
        for href, name in re.findall(r'href="/channel/([^"]+)"[^>]*>([^<]+)<', text):
            name = self._clean(name)
            if name and name not in chs:
                chs.append(name)
        des = re.search(r'name="description" content="([^"]*)"', text)
        desc = html.unescape(des.group(1)) if des else ''
        slug = vid.split('/', 1)[1] if '/' in vid else vid
        code = self._code(slug)
        remarks = ' · '.join([x for x in [views, date] if x])
        content = desc
        extra = ' · '.join([x for x in [' / '.join(cats), ' / '.join(chs)] if x])
        if extra:
            content = (content + '\n' + extra) if content else extra
        return {'list': [{'vod_id': vid, 'vod_name': title, 'vod_pic': pic,
                          'vod_actor': ' / '.join(actors), 'vod_remarks': remarks,
                          'vod_content': content,
                          'vod_play_from': '正片',
                          'vod_play_url': code + '$' + vid}]}

    def searchContent(self, key, quick, pg):
        p = self._pg(pg)
        url = self.HOST + '/search?q=' + urllib.parse.quote(key) + '&page=' + str(p)
        text = ''
        try:
            text = self._text(url)
            videos = self._cards(text)
            pagecount = self._pagecount(text)
        except Exception:
            videos = []
            pagecount = 1
        if len(videos) >= self.PER_PAGE and self._has_next(text) and pagecount <= p + 1:
            pagecount = 9999
        return {'list': videos, 'page': p, 'pagecount': pagecount, 'limit': 90, 'total': 999999}

    def _play_sources(self, vid):
        url = self.HOST + '/video/' + vid
        text = self._text(url)
        em = re.search(r'"playback":\s*\{\s*"endpoint":\s*"([^"]+)"', text)
        if not em:
            return '', []
        endpoint = em.group(1)
        ticket = ''
        for _ in range(2):
            if ticket:
                post_url = self.HOST + '/playback/token=' + urllib.parse.quote(ticket)
                data = ('ticket=' + urllib.parse.quote(ticket)).encode('utf-8')
            else:
                post_url = self.HOST + endpoint
                data = b''
            headers = {'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8',
                       'Accept': 'application/json',
                       'X-Requested-With': 'XMLHttpRequest',
                       'Referer': url}
            try:
                raw = self._fetch(post_url, data=data, headers=headers)
                d = json.loads(raw.decode('utf-8', 'ignore'))
            except Exception:
                return url, []
            if d.get('success') and isinstance(d.get('sources'), list) and d.get('sources'):
                return url, d['sources']
            if d.get('renewTicket'):
                ticket = str(d['renewTicket'])
                continue
            return url, []
        return url, []

    def playerContent(self, flag, id, vipFlags):
        if isinstance(id, str) and id.startswith('http'):
            return {'parse': 0, 'url': id,
                    'header': json.dumps({'User-Agent': self.UA})}
        vid = id[6:] if isinstance(id, str) and id.startswith('video:') else id
        sources = []
        url = ''
        for _ in range(2):
            try:
                url, sources = self._play_sources(vid)
            except Exception:
                sources = []
            if sources:
                break
        play = ''
        for s in sources:
            if (s.get('type') or '') == 'video/mp4' and s.get('src'):
                play = s['src']
                break
        if not play and sources and sources[0].get('src'):
            play = sources[0]['src']
        if play:
            play = self._abs(play)
        return {'parse': 0, 'url': play,
                'header': json.dumps({'User-Agent': self.UA, 'Referer': url})}
