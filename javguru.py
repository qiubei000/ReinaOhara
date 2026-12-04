#Jav Guru FongMi 蜘蛛 v1.0.0（Kavi，2026-12-04）

import base64
import gzip
import html as _html
import http.cookiejar
import json
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request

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
    SITE_NAME = 'Jav Guru'
    BASE = 'https://jav.guru'
    UA = ('Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36')
    TIMEOUT = 10

    def getName(self):
        return self.SITE_NAME

    def init(self, extend=""):
        self.extend = extend or ''
        self._opener = None
        return

    def _get_opener(self):
        if self._opener is None:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            jar = http.cookiejar.CookieJar()
            opener = urllib.request.build_opener(
                urllib.request.HTTPCookieProcessor(jar),
                urllib.request.HTTPSHandler(context=ctx))
            opener.addheaders = [('User-Agent', self.UA),
                                 ('Accept', 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8'),
                                 ('Accept-Language', 'en-US,en;q=0.9'),
                                 ('Accept-Encoding', 'gzip')]
            self._opener = opener
        return self._opener

    def _get(self, url, referer=None, tries=2):
        headers = {'User-Agent': self.UA}
        if referer:
            headers['Referer'] = referer
        last = None
        for _ in range(tries):
            try:
                req = urllib.request.Request(url, headers=headers)
                resp = self._get_opener().open(req, timeout=self.TIMEOUT)
                raw = resp.read()
                if resp.headers.get('Content-Encoding') == 'gzip':
                    raw = gzip.decompress(raw)
                return raw.decode('utf-8', 'ignore')
            except Exception as e:
                last = e
        try:
            import requests
            r = requests.get(url, headers=headers, timeout=self.TIMEOUT)
            return r.text
        except Exception:
            raise last

    def _clean(self, s):
        return _html.unescape(re.sub(r'\s+', ' ', s or '')).strip()

    def _parse_list(self, html):
        out = []
        for block in html.split('<div class="inside-article">')[1:]:
            m = re.search(r'<div class="imgg">\s*<a href="([^"]+)">\s*<img[^>]*src="([^"]+)"[^>]*alt="([^"]*)"', block)
            if not m:
                continue
            url, pic, title = m.group(1), m.group(2), self._clean(m.group(3))
            if not title:
                m2 = re.search(r'<h2>\s*<a[^>]*>([^<]+)</a>', block)
                title = self._clean(m2.group(1)) if m2 else ''
            if not url or not title:
                continue
            dm = re.search(r'<div class="date">\s*([^<]+?)\s*</div>', block)
            out.append({'vod_id': url, 'vod_name': title, 'vod_pic': pic,
                        'vod_remarks': self._clean(dm.group(1)) if dm else ''})
        return out

    def _page_count(self, html):
        m = re.search(r"Page \d+ of ([\d,]+)", html)
        if m:
            try:
                return int(m.group(1).replace(',', ''))
            except Exception:
                pass
        return 1

    def _list_url(self, tid, pg):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        if tid == 'latest':
            base = self.BASE + '/'
        elif tid == 'trending':
            base = self.BASE + '/category/jav/'
            if pg > 1:
                base += 'page/%d/' % pg
            return base + '?orderby=likes-today&order=DESC'
        else:
            base = self.BASE + '/' + str(tid).strip('/') + '/'
        if pg > 1:
            base += 'page/%d/' % pg
        return base

    def homeContent(self, filter):
        classes = [
            ('latest', '最新'),
            ('category/jav/', 'JAV'),
            ('category/decensored/', '无码'),
            ('category/english-subbed/', '字幕'),
            ('category/amateur/', '素人'),
            ('category/idol/', '偶像'),
            ('category/FC2/', 'FC2'),
            ('category/4k/', '4K'),
            ('trending', '本日热门'),
        ]
        return {'class': [{'type_id': t, 'type_name': n} for t, n in classes]}

    def homeVideoContent(self):
        try:
            html = self._get(self._list_url('latest', 1))
            vlist = self._parse_list(html)
        except Exception:
            vlist = []
        return {'list': vlist}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        try:
            html = self._get(self._list_url(tid, pg))
            vlist = self._parse_list(html)
            total = self._page_count(html)
        except Exception:
            vlist = []
            total = 1
        return {'list': vlist, 'page': pg, 'pagecount': total, 'limit': 24, 'total': total * 24}

    def searchContent(self, key, quick, pg='1'):
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        url = self.BASE + '/?s=' + urllib.parse.quote(key) + '&paged=%d' % pg
        try:
            html = self._get(url)
            vlist = self._parse_list(html)
            total = self._page_count(html)
        except Exception:
            vlist = []
            total = 1
        return {'list': vlist, 'page': pg, 'pagecount': total, 'limit': 24, 'total': total * 24}

    def detailContent(self, ids):
        url = ids[0]
        try:
            html = self._get(url)
        except Exception:
            return {'list': []}
        v = {'vod_id': url, 'vod_pic': '', 'vod_name': '', 'vod_content': '',
             'vod_play_from': '', 'vod_play_url': ''}
        m = re.search(r'<h1 class="titl">(.*?)</h1>', html, re.S)
        if m:
            v['vod_name'] = self._clean(m.group(1))
        m = re.search(r'<div class="large-screenimg">\s*<img[^>]*src="([^"]+)"', html)
        if m:
            v['vod_pic'] = m.group(1)
        meta = {}
        for label in ['Code', 'Release Date', 'Category', 'Director', 'Studio', 'Label', 'Tags', 'Actor', 'Actress']:
            mm = re.search(re.escape(label) + r':.*?</strong>(.*?)</li>', html, re.S)
            if mm:
                meta[label] = self._clean(re.sub(r'<[^>]+>', ' ', mm.group(1)))
        parts = []
        if meta.get('Code'):
            parts.append('番号：' + meta['Code'])
        if meta.get('Release Date'):
            parts.append('发售：' + meta['Release Date'])
        if meta.get('Studio'):
            parts.append('片商：' + meta['Studio'])
        if meta.get('Label'):
            parts.append('厂牌：' + meta['Label'])
        if meta.get('Director'):
            parts.append('导演：' + meta['Director'])
        if meta.get('Actress'):
            parts.append('女优：' + meta['Actress'])
        if meta.get('Actor'):
            parts.append('男优：' + meta['Actor'])
        if meta.get('Category'):
            parts.append('分类：' + meta['Category'])
        if meta.get('Tags'):
            parts.append('标签：' + meta['Tags'])
        v['vod_content'] = '\n'.join(parts)
        if meta.get('Code'):
            v['vod_remarks'] = meta['Code']
        if meta.get('Actress'):
            v['vod_actor'] = meta['Actress']
        if meta.get('Director'):
            v['vod_director'] = meta['Director']
        if meta.get('Release Date'):
            ym = re.search(r'(\d{4})', meta['Release Date'])
            if ym:
                v['vod_year'] = ym.group(1)
        streams = []
        for bm in re.finditer(r'<a id="wp-btn-iframe"[^>]*data-localize="([^"]+)"[^>]*>([^<]+)</a>', html):
            loc, name = bm.group(1), self._clean(bm.group(2))
            sm = re.search(r'var ' + re.escape(loc) + r' = \{[^}]*"iframe_url":"([^"]+)"', html)
            if not sm:
                continue
            try:
                surl = base64.b64decode(sm.group(1)).decode('utf-8', 'ignore')
            except Exception:
                continue
            if surl.startswith('http'):
                streams.append((name, surl))
        play_from = []
        play_url = []
        for name, surl in streams:
            play_from.append(name)
            play_url.append('正片$' + surl + '|' + url + '|' + name)
        if v['vod_pic']:
            play_from.append('单张')
            play_url.append('封面$img:' + v['vod_pic'])
        v['vod_play_from'] = '$$$'.join(play_from)
        v['vod_play_url'] = '#'.join(play_url)
        return {'list': [v]}

    def _stream_url(self, html, name):
        for bm in re.finditer(r'<a id="wp-btn-iframe"[^>]*data-localize="([^"]+)"[^>]*>([^<]+)</a>', html):
            if self._clean(bm.group(2)) != name:
                continue
            sm = re.search(r'var ' + re.escape(bm.group(1)) + r' = \{[^}]*"iframe_url":"([^"]+)"', html)
            if sm:
                try:
                    surl = base64.b64decode(sm.group(1)).decode('utf-8', 'ignore')
                except Exception:
                    return ''
                return surl if surl.startswith('http') else ''
        return ''

    def _resolve_embed(self, surl, durl):
        try:
            html = self._get(surl, referer=durl or self.BASE + '/')
        except Exception:
            return None
        m = re.search(r"window\.cfg = \{(.*?)\};", html, re.S)
        if not m:
            return None
        cfg = m.group(1)
        cid = re.search(r"cid:\s*'([^']+)'", cfg)
        base = re.search(r"base:\s*'([^']+)'", cfg)
        rtype = re.search(r"rtype:\s*'([^']+)'", cfg)
        keys = re.findall(r"'(data-[^']+)'", cfg)
        if not (cid and base and rtype and keys):
            return None
        div = re.search(r'<div id="%s"[^>]*>' % re.escape(cid.group(1)), html)
        if not div:
            return None
        tag = div.group(0)
        token = ''
        for k in keys:
            mm = re.search(re.escape(k) + r'="([^"]+)"', tag)
            if not mm:
                return None
            token += mm.group(1)
        xr = base.group(1) + '?' + rtype.group(1) + 'r=' + token[::-1]
        final = None
        try:
            req = urllib.request.Request(xr, headers={'User-Agent': self.UA, 'Referer': surl})
            resp = self._get_opener().open(req, timeout=self.TIMEOUT)
            final = resp.geturl()
            resp.read()
        except urllib.error.HTTPError as e:
            try:
                final = e.geturl()
            except Exception:
                final = None
            try:
                e.read()
            except Exception:
                pass
        except Exception:
            final = None
        if not final or final == xr or urllib.parse.urlparse(final).netloc == urllib.parse.urlparse(self.BASE).netloc:
            try:
                import requests
                rr = requests.get(xr, headers={'User-Agent': self.UA, 'Referer': surl}, timeout=self.TIMEOUT, stream=True)
                final = rr.url
                rr.close()
            except Exception:
                return None
        if not final or final == xr or urllib.parse.urlparse(final).netloc == urllib.parse.urlparse(self.BASE).netloc:
            return None
        host = urllib.parse.urlparse(final).netloc
        return (final, host)

    def playerContent(self, flag, id, vipFlags=None):
        sid = str(id)
        if sid.startswith('img:'):
            return {'parse': 0, 'url': sid[4:],
                    'header': json.dumps({'User-Agent': self.UA}, ensure_ascii=False)}
        try:
            parts = sid.split('|')
            surl = parts[0]
            durl = parts[1] if len(parts) > 1 else ''
            name = parts[2] if len(parts) > 2 else ''
        except Exception:
            return {'parse': 0, 'url': '', 'header': ''}
        embed = self._resolve_embed(surl, durl)
        if not embed and durl and name:
            try:
                html = self._get(durl)
                surl2 = self._stream_url(html, name)
                if surl2:
                    embed = self._resolve_embed(surl2, durl)
            except Exception:
                pass
        if not embed:
            return {'parse': 0, 'url': '', 'header': ''}
        url, host = embed
        return {'parse': 1, 'url': url,
                'header': json.dumps({'User-Agent': self.UA, 'Referer': self.BASE + '/'}, ensure_ascii=False)}
