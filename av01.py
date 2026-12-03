#AV01 FongMi 蜘蛛 v1.0.1（Kavi，2026-12-03）

import gzip
import json
import re
import ssl
import time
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
    SITE_NAME = 'AV01'
    BASE = 'https://www.av01.media'
    ALT = 'https://customers.iw01.xyz'
    GEO = 'https://files.iw01.xyz/edge/geo.js?json'
    STATIC = 'https://static.av01.tv'
    UA = ('Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36')
    TIMEOUT = 10
    PER_PAGE = 20

    def getName(self):
        return self.SITE_NAME

    def init(self, extend=""):
        self.extend = extend or ''
        self._geo_cache = None
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(),
            urllib.request.HTTPSHandler(context=ctx))
        opener.addheaders = [('User-Agent', self.UA),
                             ('Accept', 'application/json, text/plain, */*'),
                             ('Accept-Encoding', 'gzip'),
                             ('Referer', self.BASE + '/')]
        self._opener = opener
        return

    def _get(self, url, data=None, extra=None):
        headers = {'User-Agent': self.UA, 'Referer': self.BASE + '/'}
        if extra:
            headers.update(extra)
        last = None
        for _ in range(2):
            try:
                req = urllib.request.Request(url, data=data, headers=headers)
                resp = self._opener.open(req, timeout=self.TIMEOUT)
                raw = resp.read()
                if resp.headers.get('Content-Encoding') == 'gzip':
                    raw = gzip.decompress(raw)
                return raw
            except Exception as e:
                last = e
        try:
            import requests
            r = requests.get(url, headers=headers, timeout=self.TIMEOUT) if data is None else requests.post(url, data=data, headers=headers, timeout=self.TIMEOUT)
            return r.content
        except Exception:
            raise last

    def _get_json(self, url):
        return json.loads(self._get(url).decode('utf-8', 'ignore'))

    def _post_json(self, url, obj):
        data = json.dumps(obj).encode('utf-8')
        raw = self._get(url, data=data, extra={'Content-Type': 'application/json'})
        return json.loads(raw.decode('utf-8', 'ignore'))

    def _pg(self, pg):
        try:
            p = int(pg)
        except Exception:
            p = 1
        return p if p > 0 else 1

    def _dur(self, sec):
        try:
            s = int(sec)
        except Exception:
            return ''
        h, r = divmod(s, 3600)
        m, s2 = divmod(r, 60)
        if h:
            return '%d:%02d:%02d' % (h, m, s2)
        return '%d:%02d' % (m, s2)

    def _cn(self, item):
        tr = item.get('name_translations') or item.get('title_translations') or {}
        return tr.get('cn') or item.get('name') or item.get('title') or ''

    def _geo(self):
        now = int(time.time())
        if self._geo_cache:
            data, _ = self._geo_cache
            try:
                if now < int(data.get('expires', 0)) - 120:
                    return data
            except Exception:
                pass
        data = self._get_json(self.GEO)
        self._geo_cache = (data, now)
        return data

    def _cover_url(self, vid):
        try:
            g = self._geo()
            tok = g.get('access_token') or ''
            if tok:
                return '%s/media/videos/tmb/%s/1.jpg/format=jpeg/wlv=800?access_token=%s' % (
                    self.STATIC, vid, urllib.parse.quote(tok))
        except Exception:
            pass
        return '%s/media/videos/tmb/%s/1.jpg' % (self.STATIC, vid)

    def _cdn_token(self, vid):
        g = self._geo()
        q = urllib.parse.urlencode({'token_v2': g.get('token_v2', ''),
                                    'expires': g.get('expires', ''),
                                    'ip': g.get('ip', ''),
                                    'comp': 'true'})
        data = self._get_json('%s/api/v1/videos/%s/cdn-access?%s' % (self.ALT, vid, q))
        tok = data.get('access_token') or ''
        if not tok:
            raise ValueError('no cdn token')
        return tok

    def _variants(self, vid):
        tok = self._cdn_token(vid)
        master = self._get('%s/api/v1/videos/%s/manifest/master.m3u8' % (self.BASE, vid)).decode('utf-8', 'ignore')
        found = []
        for m in re.finditer(r'RESOLUTION=\d+x(\d+)[^\n]*\n([^\s#]+\.m3u8)', master):
            try:
                h = int(m.group(1))
            except Exception:
                continue
            fn = m.group(2).strip()
            if fn.startswith('http'):
                url = fn
            else:
                url = '%s/api/v1/videos/%s/manifest/%s?access_token=%s' % (
                    self.ALT, vid, fn, urllib.parse.quote(tok))
            found.append((h, url))
        found.sort(key=lambda x: -x[0])
        out = []
        seen = set()
        for h, url in found:
            if h in seen:
                continue
            seen.add(h)
            out.append(('%dp' % h, url))
        return out

    def _vod(self, item):
        try:
            vid = int(item.get('id'))
        except Exception:
            return None
        title = self._cn(item)
        if not title:
            title = item.get('dvd_id') or 'AV01 %d' % vid
        dur = self._dur(item.get('duration'))
        dvd = item.get('dvd_id') or ''
        remarks = dur
        if dvd:
            remarks = (remarks + ' ' + dvd).strip()
        actresses = []
        for a in item.get('actresses') or []:
            n = self._cn(a)
            if n:
                actresses.append(n)
        tags = []
        for t in item.get('tags') or []:
            n = self._cn(t)
            if n:
                tags.append(n)
        maker = self._cn(item.get('maker') and {'name_translations': item.get('maker_translations'), 'name': item.get('maker')} or {}) if item.get('maker') else ''
        vod = {
            'vod_id': str(vid),
            'vod_name': title,
            'vod_pic': self._cover_url(vid),
            'vod_remarks': remarks,
            'vod_content': ' / '.join(tags[:10]),
            'vod_actor': ' / '.join(actresses),
            'vod_director': self._cn({'name_translations': item.get('director_translations'), 'name': item.get('director')}) if item.get('director') else '',
            'vod_year': str(item.get('published_time') or '')[:4],
            'vod_tag': ' / '.join(tags),
        }
        if maker:
            vod['vod_area'] = maker
        return vod

    def _clean(self, vods):
        out = []
        seen = set()
        for v in vods:
            if not v:
                continue
            if v['vod_id'] in seen:
                continue
            seen.add(v['vod_id'])
            out.append(v)
        return out

    def _list(self, path, pg):
        p = self._pg(pg)
        url = '%s/api/v1/%s?page=%d&limit=%d' % (self.BASE, path, p, self.PER_PAGE)
        data = self._get_json(url)
        items = data.get('videos') or []
        pginfo = data.get('pagination') or {}
        try:
            total_pages = int(pginfo.get('totalPages') or p)
        except Exception:
            total_pages = p
        vods = self._clean([self._vod(it) for it in items])
        return vods, p, total_pages

    def homeContent(self, filter):
        classes = [{'type_id': 'latest', 'type_name': '最新'},
                   {'type_id': 'hottest', 'type_name': '最热'}]
        try:
            data = self._get_json('%s/api/v1/tags/by-video-count?page=1&limit=18' % self.BASE)
            for t in data.get('tags') or []:
                try:
                    tid = int(t.get('id'))
                except Exception:
                    continue
                name = self._cn(t)
                if name:
                    classes.append({'type_id': 'tag:%d' % tid, 'type_name': name})
        except Exception:
            pass
        return {'class': classes, 'filters': {}}

    def homeVideoContent(self):
        vods, _, _ = self._list('videos/types/latest', 1)
        return {'list': vods}

    def categoryContent(self, tid, pg, filter, extend):
        tid = (tid or 'latest').strip()
        if tid == 'latest':
            path = 'videos/types/latest'
        elif tid == 'hottest':
            path = 'videos/types/hottest'
        elif tid.startswith('tag:'):
            path = 'videos/tag/%s' % tid[4:]
        elif tid.startswith('actress:'):
            path = 'videos/actress/%s' % tid[8:]
        elif tid.startswith('maker:'):
            path = 'videos/maker/%s' % tid[6:]
        elif tid.startswith('director:'):
            path = 'videos/director/%s' % tid[9:]
        elif tid.startswith('team:'):
            path = 'videos/team/%s' % tid[5:]
        else:
            path = 'videos/types/latest'
        try:
            vods, p, total_pages = self._list(path, pg)
        except Exception:
            return {'list': [], 'page': self._pg(pg), 'pagecount': self._pg(pg), 'limit': 90, 'total': 0}
        return {'list': vods, 'page': p, 'pagecount': total_pages, 'limit': 90, 'total': 999999}

    def searchContent(self, key, quick, pg="1"):
        key = (key or '').strip()
        if not key:
            return {'list': []}
        p = self._pg(pg)
        try:
            data = self._post_json('%s/api/v1/videos/search?lang=cn' % self.BASE,
                                   {'query': key, 'pagination': {'page': p, 'limit': self.PER_PAGE}})
        except Exception:
            return {'list': []}
        items = data.get('videos') or []
        return {'list': self._clean([self._vod(it) for it in items])}

    def detailContent(self, ids):
        try:
            vid = int(str(ids[0]))
        except Exception:
            return {'list': []}
        try:
            item = self._get_json('%s/api/v1/videos/%d' % (self.BASE, vid))
        except Exception:
            return {'list': []}
        v = self._vod(item)
        if not v:
            return {'list': []}
        try:
            variants = self._variants(vid)
        except Exception:
            variants = []
        ep = item.get('dvd_id') or v.get('vod_name') or str(vid)
        if variants:
            v['vod_play_from'] = '$$$'.join([label for label, _ in variants])
            v['vod_play_url'] = '$$$'.join(['%s$%s' % (ep, url) for _, url in variants])
        else:
            v['vod_play_from'] = 'AV01'
            v['vod_play_url'] = '%s$%s' % (ep, vid)
        return {'list': [v]}

    def playerContent(self, flag, id, vipFlags):
        sid = str(id)
        if sid.startswith('http'):
            return {'parse': 0, 'url': sid,
                    'header': json.dumps({'User-Agent': self.UA,
                                          'Referer': self.BASE + '/'}, ensure_ascii=False)}
        try:
            vid = int(sid)
        except Exception:
            return {'parse': 0, 'url': '', 'header': ''}
        try:
            variants = self._variants(vid)
        except Exception:
            return {'parse': 0, 'url': '', 'header': ''}
        if not variants:
            return {'parse': 0, 'url': '', 'header': ''}
        pick = variants[1] if len(variants) > 1 else variants[0]
        return {'parse': 0, 'url': pick[1],
                'header': json.dumps({'User-Agent': self.UA,
                                      'Referer': self.BASE + '/'}, ensure_ascii=False)}
