# JAVHD FongMi 蜘蛛 v1.0.3（Kavi，2026-12-02）

import gzip
import json
import re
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
    SITE_NAME = 'JAVHD'
    HOSTS = ['https://javhd.com',
             'https://www.javhd.com']
    UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/120.0 Safari/537.36')
    CATS = [
        ('latest', '最新视频'),
        ('popular', '最受欢迎'),
        ('top', '最高评分'),
        ('all', '全部视频'),
        ('asian', '亚洲'),
        ('uncensored', '无码'),
        ('blowjob', '口交'),
        ('hardcore', '重口味'),
        ('missionary', '传教士式'),
        ('handjob', '手交'),
        ('doggystyle', '后入式'),
        ('fingering', '指交'),
        ('riding', '骑乘'),
        ('brunette', '黑发'),
        ('japanese', '日本'),
        ('masturbation', '自慰'),
        ('lingerie', '内衣'),
        ('cunnilingus', '口交'),
        ('small-tits', '小胸'),
        ('big-tits', '巨乳'),
        ('hairy-pussy', '毛茸茸的阴部'),
        ('creampie', '内射'),
        ('reverse-cowgirl', '反向女牛仔'),
        ('toys', '玩具'),
        ('shaved-pussy', '剃毛小穴'),
        ('masturbating', '自慰'),
        ('natural-tits', '天然巨乳'),
        ('cumshot', '射精'),
        ('kissing', '亲吻'),
        ('teen', '年轻女孩'),
        ('on-her-knees', '跪姿'),
        ('cum-in-pussy', '内射'),
        ('sucking', '口交'),
        ('vibrator', '震动棒'),
    ]
    PER_PAGE = 36

    def getName(self):
        return self.SITE_NAME

    def init(self, extend=""):
        self.extend = extend or ''
        self._host_ok = None
        self._cache = {}
        self._next = {}
        host = ''
        if self.extend:
            try:
                cfg = json.loads(self.extend) if isinstance(
                    self.extend, str) else dict(self.extend)
                if isinstance(cfg, dict) and cfg.get('host'):
                    host = str(cfg['host']).rstrip('/')
            except Exception:
                if self.extend.strip().startswith('http'):
                    host = self.extend.strip().rstrip('/')
        if host:
            self.HOSTS = [host] + [h for h in self.HOSTS if h != host]

    def __init__(self):
        self.extend = ''
        self._host_ok = None
        self._cache = {}
        self._next = {}

    def _gunzip(self, raw):
        if not raw:
            return b''
        if raw[:2] != b'\x1f\x8b':
            return raw
        try:
            return gzip.decompress(raw)
        except Exception:
            pass
        import zlib
        try:
            d = zlib.decompressobj(31)
            out = d.decompress(raw)
            out += d.flush()
            return out
        except Exception:
            return b''

    def _http(self, url, timeout=20, xhr=False, headers=None):
        h = {'User-Agent': self.UA,
             'Accept-Encoding': 'gzip',
             'Referer': (self._host_ok or self.HOSTS[0]) + '/zh/'}
        if xhr:
            h['X-Requested-With'] = 'XMLHttpRequest'
            h['Accept'] = 'application/json, text/javascript, */*; q=0.01'
        if headers:
            h.update(headers)
        for _ in range(2):
            try:
                req = urllib.request.Request(url, headers=h)
                try:
                    with urllib.request.urlopen(req, timeout=timeout) as r:
                        raw = r.read()
                except Exception as e:
                    raw = getattr(e, 'partial', None) or b''
                if raw:
                    txt = self._gunzip(raw).decode('utf-8', 'ignore')
                    if txt:
                        return txt
            except Exception:
                time.sleep(0.5)
                continue
        return ''

    def _get(self, path, xhr=False):
        if path.startswith('http'):
            txt = self._http(path, xhr=xhr)
            return txt
        hosts = ([self._host_ok] if self._host_ok else []) + \
                [h for h in self.HOSTS if h != self._host_ok]
        for host in hosts:
            txt = self._http(host + path, xhr=xhr)
            if txt:
                self._host_ok = host
                return txt
            time.sleep(0.3)
        return ''

    def _parse_fragment(self, txt):
        if not txt:
            return [], 1, 0, '', None
        try:
            d = json.loads(txt)
        except Exception:
            return [], 1, 0, '', None
        tpl = d.get('template') or ''
        pp = d.get('pagination_params') or {}
        total = int(d.get('results_count') or 0)
        pages = int(pp.get('total_pages') or 1)
        per_page = int(d.get('per_page') or pp.get('per_page') or 0) or None
        nxt = pp.get('next') or ''
        items = []
        for m in re.finditer(r'<thumb-component\b.*?</thumb-component>',
                             tpl, re.S):
            tag = m.group(0)
            attrs = dict(re.findall(
                r'([\w-]+)="([^"]*)"', tag))
            cid = attrs.get('video-id') or ''
            if not cid:
                continue
            link = attrs.get('link-content') or ''
            pid = ''
            mm = re.search(r'-(\d+)\s*$', link)
            if mm:
                pid = mm.group(1)
            pic = attrs.get('url-thumb') or ''
            name = attrs.get('title') or ''
            label = attrs.get('has-label') or ''
            remarks = label if label in ('premium', 'premiumFree') else ''
            views = attrs.get('views') or ''
            if views and not remarks:
                remarks = views + ' 观看'
            self._cache[cid] = {'player_id': pid, 'link': link,
                                'title': name, 'pic': pic,
                                'remarks': remarks}
            items.append({'vod_id': 'fr@@{}@@{}'.format(
                              cid, urllib.parse.quote(link, safe='')),
                          'vod_name': name,
                          'vod_pic': pic, 'vod_remarks': remarks,
                          'vod_actor': '', 'vod_content': ''})
        return items, pages, total, nxt, per_page

    def _player_id_from_page(self, cid, link=None):
        cached = self._cache.get(cid) or {}
        link = link or cached.get('link') or ''
        url = link if link else '/zh/id/{}/'.format(cid)
        html = self._get(url, xhr=False)
        if not html:
            return ''
        m = re.search(r'player_api\?videoId=(\d+)', html)
        if m:
            return m.group(1)
        m = re.search(r'cms_id=(\d+)', html)
        if m:
            return m.group(1)
        return ''

    def _resolve_player_id(self, cid, link=None):
        cached = self._cache.get(cid) or {}
        pid = cached.get('player_id') or ''
        if pid:
            return pid
        pid = self._player_id_from_page(cid, link=link)
        if pid:
            self._cache[cid] = dict(cached, player_id=pid)
        return pid

    def homeContent(self, filter):
        return {'class': [{'type_id': i, 'type_name': n}
                          for i, n in self.CATS],
                'filters': {}}

    def homeVideoContent(self):
        txt = self._get('/zh/japanese-porn-videos', xhr=True)
        items, pages, total, nxt, per_page = self._parse_fragment(txt)
        return {'list': items}

    def _list_url(self, tid, pg):
        if tid == 'latest':
            base = '/zh/japanese-porn-videos'
            if pg <= 1:
                return base
            return base + '/justadded/all/{}'.format(pg)
        if tid in ('popular', 'top'):
            return ('/zh/japanese-porn-videos/{}/all/{}'.format(
                tid, pg if pg > 1 else 1))
        if tid == 'all':
            base = '/zh/japanese-porn-videos'
        else:
            base = '/zh/japanese-porn-videos/category/' + tid
        if pg <= 1:
            return base
        return base + '/justadded/all/{}'.format(pg)

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg) if str(pg).isdigit() else 1
        tid = str(tid)
        txt = self._get(self._list_url(tid, pg), xhr=True)
        items, pages, total, nxt, per_page = self._parse_fragment(txt)
        return {'page': pg, 'pagecount': pages,
                'limit': per_page or self.PER_PAGE,
                'total': total, 'list': items}

    def detailContent(self, ids):
        if isinstance(ids, (list, tuple)):
            raw = str(ids[0]) if ids else ''
        else:
            raw = str(ids or '').split(',')[0].strip()
        if not raw:
            return {'list': []}
        cid, pid, link = '', '', ''
        if raw.startswith('fr@@'):
            parts = raw.split('@@')
            cid = parts[1] if len(parts) > 1 else ''
            link = urllib.parse.unquote(parts[2]) if len(parts) > 2 else ''
        elif raw.startswith('cb@@'):
            parts = raw.split('@@')
            cid = parts[1] if len(parts) > 1 else ''
            pid = parts[2] if len(parts) > 2 else ''
        else:
            cid = raw
        if not cid:
            return {'list': []}
        cached = self._cache.get(cid) or {}
        if link:
            cached = dict(cached, link=link)
            self._cache[cid] = cached
        if not pid:
            pid = self._resolve_player_id(cid, link or None)
        name = cached.get('title') or cid
        pic = cached.get('pic') or ''
        remarks = cached.get('remarks') or ''
        if pid:
            play = '第1集$play@@{}@@{}'.format(pid, cid)
        else:
            play = '第1集$play@@cid:{}'.format(cid)
        return {'list': [{'vod_id': raw, 'vod_name': name,
                          'vod_pic': pic, 'vod_remarks': remarks,
                          'vod_actor': '', 'vod_content': '',
                          'vod_play_from': 'JAVHD',
                          'vod_play_url': play}]}

    def searchContent(self, key, quick, pg="1"):
        pg = int(pg) if str(pg).isdigit() else 1
        q = urllib.parse.quote(key or '')
        if pg > 1:
            return {'list': []}
        txt = self._get('/zh/search?q=' + q, xhr=True)
        items, pages, total, nxt, per_page = self._parse_fragment(txt)
        return {'page': pg, 'pagecount': pages,
                'limit': per_page or self.PER_PAGE,
                'total': total, 'list': items}

    def playerContent(self, flag, id, vipFlags):
        raw = str(id or '')
        pid, cid = '', ''
        m = re.match(r'play@@(\d+)@@(\d+)', raw)
        if m:
            pid, cid = m.group(1), m.group(2)
        else:
            m = re.match(r'play@@cid:(\d+)', raw)
            if m:
                cid = m.group(1)
            else:
                m = re.match(r'play@@(\d+)', raw)
                if m:
                    pid = m.group(1)
                elif raw.isdigit():
                    pid = raw
        if not pid and cid:
            pid = self._resolve_player_id(cid)
        url = ''
        if pid:
            txt = self._get('/zh/player_api?videoId={}'.format(pid),
                            xhr=True)
            try:
                d = json.loads(txt) if txt else {}
            except Exception:
                d = {}
            if not isinstance(d, dict):
                d = {}
            srcs = d.get('sources') or []
            best = None
            for s in srcs:
                src = s.get('src') or ''
                if not src:
                    continue
                res = int(s.get('res') or 0)
                if best is None or res > best[0]:
                    best = (res, src)
            if best:
                url = best[1]
        host = self._host_ok or self.HOSTS[0]
        header = {'User-Agent': self.UA, 'Referer': host + '/zh/'}
        if url and (url.endswith('.mp4') or '.mp4?' in url
                    or url.endswith('.m3u8') or '.m3u8?' in url):
            return {'parse': 0, 'url': url, 'header': header}
        cached = self._cache.get(cid) or {}
        link = cached.get('link') or ''
        if link.startswith('/'):
            fallback = host + link
        elif link:
            fallback = link
        else:
            fallback = '{}/zh/id/{}/'.format(host, cid or '')
        return {'parse': 1, 'url': fallback, 'header': header}

    def localProxy(self, params):
        try:
            if isinstance(params, dict) and params.get('type') == 'pic':
                url = params.get('url', '') or ''
                if url:
                    req = urllib.request.Request(
                        url, headers={'User-Agent': self.UA,
                                      'Referer': self._host_ok or
                                      self.HOSTS[0] + '/zh/'})
                    with urllib.request.urlopen(req, timeout=15) as r:
                        data = r.read()
                        if r.status == 200 and data:
                            mime = (r.headers.get('Content-Type')
                                    or 'image/jpeg').split(';')[0]
                            return [200, mime, data, '']
        except Exception:
            pass
        return [200, 'text/plain; charset=utf-8', b'', '']

    def isVideoFormat(self, url):
        u = (url or '').lower()
        return (u.endswith('.m3u8') or '.m3u8?' in u
                or u.endswith('.mp4') or '.mp4?' in u)
