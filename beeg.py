#Beeg FongMi 蜘蛛 v1.0.1（Kavi，2026-12-03）

import gzip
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
    SITE_NAME = 'Beeg'
    STORE = 'https://store.externulls.com'
    UA = ('Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36')
    TIMEOUT = 10
    PER_PAGE = 20

    def getName(self):
        return self.SITE_NAME

    def init(self, extend=""):
        self.extend = extend or ''
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(),
            urllib.request.HTTPSHandler(context=ctx))
        opener.addheaders = [('User-Agent', self.UA),
                             ('Accept', 'application/json, text/plain, */*'),
                             ('Accept-Encoding', 'gzip'),
                             ('Referer', 'https://beeg.com/')]
        self._opener = opener
        return

    def _get(self, url):
        last = None
        for _ in range(2):
            try:
                resp = self._opener.open(url, timeout=self.TIMEOUT)
                raw = resp.read()
                if resp.headers.get('Content-Encoding') == 'gzip':
                    raw = gzip.decompress(raw)
                return raw
            except Exception as e:
                last = e
        try:
            import requests
            r = requests.get(url, headers={'User-Agent': self.UA,
                                           'Referer': 'https://beeg.com/'},
                             timeout=self.TIMEOUT)
            return r.content
        except Exception:
            raise last

    def _get_json(self, url):
        return json.loads(self._get(url).decode('utf-8', 'ignore'))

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

    def _vod(self, item):
        f = item.get('file') or {}
        try:
            vid = int(f.get('id'))
        except Exception:
            return None
        title = ''
        for row in f.get('data') or []:
            if row.get('cd_column') == 'sf_name':
                title = row.get('cd_value') or ''
                break
        if not title:
            title = 'Beeg %d' % vid
        facts = item.get('fc_facts') or []
        fact = facts[0] if facts else {}
        thumbs = fact.get('fc_thumbs') or []
        pic = ''
        if thumbs:
            pic = 'https://thumbs.externulls.com/videos/%d/%s.jpg' % (vid, thumbs[0])
        views = fact.get('fc_st_views') or 0
        likes = fact.get('reactions_count') or 0
        dur = self._dur(f.get('fl_duration'))
        tags = []
        for t in item.get('tags') or []:
            n = t.get('tg_name')
            if n:
                tags.append(n)
        vod = {
            'vod_id': str(vid),
            'vod_name': title,
            'vod_pic': pic,
            'vod_remarks': dur,
            'vod_content': ' / '.join(tags[:8]),
        }
        vod['vod_year'] = ''
        vod['vod_actor'] = tags[0] if tags else ''
        vod['vod_tag'] = ' / '.join(tags)
        vod['_views'] = views
        vod['_likes'] = likes
        vod['_dur'] = dur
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
            out.append({k: val for k, val in v.items() if not k.startswith('_')})
        return out

    def _list(self, slug, pg):
        p = self._pg(pg)
        off = (p - 1) * self.PER_PAGE
        url = '%s/tag/videos/%s?limit=%d&offset=%d' % (
            self.STORE, urllib.parse.quote(slug.lower()), self.PER_PAGE, off)
        try:
            data = self._get_json(url)
        except Exception:
            return [], p
        if not isinstance(data, list):
            return [], p
        vods = []
        for item in data:
            v = self._vod(item)
            if v:
                vods.append(v)
        return self._clean(vods), p

    def _variants(self, vid):
        path = self._get('%s/video/play_url/%d' % (self.STORE, vid)).decode('utf-8', 'ignore').strip()
        if not path or path.startswith('{'):
            return []
        master = self._get('https://video.beeg.com/' + path).decode('utf-8', 'ignore')
        found = []
        for m in re.finditer(r'RESOLUTION=\d+x(\d+)[^\n]*\n(//[^\s]+\.m3u8)', master):
            try:
                h = int(m.group(1))
            except Exception:
                continue
            found.append((h, 'https:' + m.group(2)))
        found.sort(key=lambda x: -x[0])
        out = []
        seen = set()
        for h, url in found:
            if h in seen:
                continue
            seen.add(h)
            out.append(('%dp' % h, url))
        return out

    def homeContent(self, filter):
        classes = [{'type_id': 'index', 'type_name': '最新'}]
        try:
            recs = self._get_json('%s/tag/recommends?slug=index' % self.STORE)
            if isinstance(recs, list):
                for r in recs[:19]:
                    slug = (r.get('tg_slug') or '').strip().lower()
                    name = r.get('tg_name') or ''
                    if slug and name:
                        classes.append({'type_id': slug, 'type_name': name})
        except Exception:
            pass
        if len(classes) < 3:
            classes = [{'type_id': 'index', 'type_name': '最新'},
                       {'type_id': 'anal', 'type_name': 'Anal'},
                       {'type_id': 'comatozze', 'type_name': 'Comatozze'}]
        return {'class': classes, 'filters': {}}

    def homeVideoContent(self):
        vods, _ = self._list('index', 1)
        return {'list': vods}

    def categoryContent(self, tid, pg, filter, extend):
        vods, p = self._list(tid or 'index', pg)
        pagecount = p + 1 if len(vods) >= self.PER_PAGE else p
        return {'list': vods, 'page': p, 'pagecount': pagecount, 'limit': 90, 'total': 999999}

    def searchContent(self, key, quick, pg="1"):
        slug = (key or '').strip().lower().replace(' ', '')
        if not slug:
            return {'list': []}
        vods, _ = self._list(slug, pg)
        return {'list': vods}

    def detailContent(self, ids):
        try:
            vid = int(str(ids[0]).lstrip('-'))
        except Exception:
            return {'list': []}
        try:
            item = self._get_json('%s/facts/file/%d' % (self.STORE, vid))
        except Exception:
            return {'list': []}
        v = self._vod(item)
        if not v:
            return {'list': []}
        v['vod_remarks'] = (v.get('_dur') or '') + ('  %s次播放' % v.get('_views') if v.get('_views') else '')
        try:
            variants = self._variants(vid)
        except Exception:
            variants = []
        if variants:
            v['vod_play_from'] = '$$$'.join([label for label, _ in variants])
            v['vod_play_url'] = '$$$'.join(['%d$%s' % (vid, url) for _, url in variants])
        else:
            v['vod_play_from'] = 'Beeg'
            v['vod_play_url'] = str(vid) + '$' + str(vid)
        out = {k: val for k, val in v.items() if not k.startswith('_')}
        return {'list': [out]}

    def playerContent(self, flag, id, vipFlags):
        sid = str(id)
        if sid.startswith('http'):
            return {'parse': 0, 'url': sid,
                    'header': json.dumps({'User-Agent': self.UA,
                                          'Referer': 'https://beeg.com/'}, ensure_ascii=False)}
        try:
            vid = int(sid.lstrip('-'))
        except Exception:
            return {'parse': 0, 'url': '', 'header': ''}
        try:
            raw = self._get('%s/video/play_url/%d' % (self.STORE, vid))
            path = raw.decode('utf-8', 'ignore').strip()
        except Exception:
            return {'parse': 0, 'url': '', 'header': ''}
        if not path or path.startswith('{'):
            return {'parse': 0, 'url': '', 'header': ''}
        url = 'https://video.beeg.com/' + path
        return {'parse': 0, 'url': url,
                'header': json.dumps({'User-Agent': self.UA,
                                      'Referer': 'https://beeg.com/'}, ensure_ascii=False)}
