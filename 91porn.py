# 91porn FongMi 蜘蛛 v1.0.0（Kavi，2026-12-01）

import re
import urllib.parse
import html as _html

import requests

from base.spider import Spider as BaseSpider


class Spider(BaseSpider):
    HOST = 'https://91porn.com'
    UA = ('Mozilla/5.0 (Linux; Android 14; Redmi K70) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36')
    TIMEOUT = 8

    # (tid, 显示名, category 参数)；topm 是 top&m=-1（上月排行）
    CLASSES = [
        ('hot', '热门', 'hot'),
        ('ori', '91原创', 'ori'),
        ('top', '本月排行', 'top'),
        ('hd', 'HD', 'hd'),
        ('rf', '推荐', 'rf'),
        ('tf', '收藏', 'tf'),
        ('long', '10分钟', 'long'),
        ('longer', '20分钟', 'longer'),
        ('md', '热议', 'md'),
        ('mf', '最多收藏', 'mf'),
        ('topm', '上月排行', 'top&m=-1'),
        ('today', '今日热门', None),
    ]
    _CAT = {t: c for t, _n, c in CLASSES}

    def getName(self):
        return '91porn'

    def init(self, extend):
        self._cookie = ''
        try:
            import json
            ext = extend
            if isinstance(ext, str):
                ext = json.loads(ext) if ext.strip().startswith('{') else {}
            if isinstance(ext, dict):
                self._cookie = str(ext.get('cookie') or '').strip()
            elif isinstance(ext, str) and 'CLIPSHARE' in ext:
                self._cookie = ext.strip()
        except Exception:
            self._cookie = ''
        self._sess = None

    # ── HTTP（requests 会话；cookie 由本地配置 ext 提供）──
    def _session(self):
        if self._sess is None:
            s = requests.Session()
            s.headers.update({'User-Agent': self.UA,
                              'Accept-Language': 'zh-CN,zh;q=0.9'})
            if self._cookie:
                s.headers.update({'Cookie': self._cookie})
            self._sess = s
        return self._sess

    def _http(self, url):
        for _ in range(2):
            try:
                r = self._session().get(url, timeout=self.TIMEOUT)
                if r.status_code == 200:
                    return r.text, r.url
            except Exception:
                continue
        return '', url

    @staticmethod
    def _clean(s):
        if not s:
            return ''
        s = re.sub(r'<[^>]+>', '', s)
        s = _html.unescape(_html.unescape(s))
        return re.sub(r'\s+', ' ', s).strip()

    # ── 列表解析（两种卡片布局：index/search 用 video-title，v.php 用 <bdi>）──
    _KEY = re.compile(r'view_video\.php\?viewkey=([0-9a-f]+)')

    def _parse_list(self, html):
        out, seen = [], set()
        keys = list(self._KEY.finditer(html))
        for i, m in enumerate(keys):
            key = m.group(1)
            if key in seen:
                continue
            seen.add(key)
            end = keys[i + 1].start() if i + 1 < len(keys) else len(html)
            seg = html[m.start():min(end, m.start() + 4000)]
            pic = ''
            pm = re.search(r'src="(https?://[^"]*?/thumb/\d+\.jpg)"', seg)
            if pm:
                pic = pm.group(1)
            dur = ''
            dm = re.search(r'<span class="duration">([^<]+)</span>', seg)
            if dm:
                dur = self._clean(dm.group(1))
            title = ''
            tm = re.search(r'<bdi>(.*?)</bdi>', seg, re.S)
            if not tm:
                tm = re.search(r'<span class="video-title[^>]*>(.*?)</span>',
                               seg, re.S)
            if tm:
                title = self._clean(tm.group(1))
            if not title:
                continue
            views = ''
            vm = re.search(
                r'<span class="info">(?:热度:|Views:)</span>\s*([\d,]+)', seg)
            if vm:
                views = vm.group(1).replace(',', '')
            new_only = False
            if not self._cookie:
                # 年龄格式：中文 "41 小时 前 <br />" / "3 天 前 <br />"，英文 "40 h <br />"
                hm = re.search(r'(\d+)\s*(?:小时|h)\s*(?:前\s*)?<br', seg)
                if hm and int(hm.group(1)) < 72:
                    new_only = True
            remarks = ' · '.join(x for x in
                                 [dur, views + '次' if views else '',
                                  '新片需登录' if new_only else ''] if x)
            out.append({'vod_id': 'video:' + key, 'vod_name': title,
                        'vod_pic': pic, 'vod_remarks': remarks})
        return out

    # ── 首页 / 分类 ───────────────────────────────────────────
    def homeContent(self, filter):
        return {'class': [{'type_id': t, 'type_name': n}
                          for t, n, _c in self.CLASSES]}

    def homeVideoContent(self):
        # 首页 index.php 全是 3 天内新片（游客不可播），首页推荐改用 Hot 分类
        html, _u = self._http(self.HOST +
                              '/v.php?category=hot&viewtype=basic&page=1')
        return {'list': self._parse_list(html)}

    def _list_url(self, tid, pg):
        if tid == 'today':
            return self.HOST + '/index.php'
        cat = self._CAT.get(tid, 'hot')
        return ('%s/v.php?category=%s&viewtype=basic&page=%d'
                % (self.HOST, cat, pg))

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg) if str(pg).isdigit() else 1
        if tid not in self._CAT:
            return {'list': [], 'page': pg, 'pagecount': 1,
                    'limit': 90, 'total': 0}
        html, _u = self._http(self._list_url(tid, pg))
        return {'list': self._parse_list(html), 'page': pg,
                'pagecount': 9999, 'limit': 90, 'total': 999999}

    # ── 详情 ──────────────────────────────────────────────────
    _STRENCODE = re.compile(r'strencode2\("([^"]+)"\)')

    def _play_url(self, html):
        m = self._STRENCODE.search(html)
        if not m:
            return ''
        dec = urllib.parse.unquote(m.group(1))
        sm = re.search(r"<source src='([^']+)'", dec)
        return sm.group(1) if sm else ''

    # 作者：详情页的作者栏（中文“作者:”或英文“From:”，每次请求随机一种），
    # 名字是 CSS 混淆的：<style>.xxx::before{content:attr(data-A)
    # attr(data-B)}</style>，真名拆成几段放在 span 的 data-* 属性里（class 名
    # 和 attr 名每次请求都随机）。整页只有一条 ::before 规则（但位置不定，
    # 有时在作者栏旁，有时在页尾），也只有一个 uprofile 链接：规则全页搜，
    # span 以 uprofile 为锚点找，按 content 规则的顺序拼出名字。游客时属性
    # 里是“登录可见”/“Log in to view”（有时截断成“in to vi..”），返回
    # “登录后可见”；登录后属性里应为真名。页里还有一段 title loader 脚本
    # （2026-11-04/05），id/at/k 为空时不生效；若某视频的标题/作者改走
    # 该脚本的编码下发，静态解析拿不到，需另解。
    _AUTHOR_RULE = re.compile(
        r'::before\s*\{\s*content\s*:\s*((?:attr\(data-[a-z0-9]+\)\s*)+)\}')
    _AUTHOR_ATTR = re.compile(r'attr\((data-[a-z0-9]+)\)')

    def _author(self, html):
        try:
            # 全页只有一条规则，位置不定，全页搜
            rm = self._AUTHOR_RULE.search(html)
            if not rm:
                return ''
            attrs = self._AUTHOR_ATTR.findall(rm.group(1))
            if not attrs:
                return ''
            i = html.find('uprofile.php?UID=')
            if i < 0:
                return ''
            win = html[max(0, i - 2500):i + 800]
            tm = re.search(r'<[^>]*' + re.escape(attrs[0]) +
                           r'="[^"]*"[^>]*>', win)
            if not tm:
                tm = re.search(r'<[^>]*' + re.escape(attrs[0]) +
                               r'="[^"]*"[^>]*>', html)
            if not tm:
                return ''
            tag = tm.group(0)
            vals = []
            for a in attrs:
                vm = re.search(re.escape(a) + r'="([^"]*)"', tag)
                if vm:
                    vals.append(vm.group(1))
            name = self._clean(' '.join(vals))
            if not name:
                return ''
            compact = name.replace(' ', '')
            if '登录' in compact or 'login' in compact.lower():
                return '登录后可见'
            return name
        except Exception:
            return ''

    def _detail_url(self, key):
        return self.HOST + '/view_video.php?viewkey=' + key

    def _key_of(self, sid):
        sid = str(sid or '')
        if sid.startswith('video:'):
            return sid.split(':', 1)[1]
        return sid

    def detailContent(self, ids):
        key = self._key_of(ids[0] if ids else '')
        html, _u = self._http(self._detail_url(key))
        title = key
        tm = re.search(r'<h4 class="login_register_header" align=left>(.*?)</h4>',
                       html, re.S)
        if tm:
            title = self._clean(tm.group(1)) or key
        pic = ''
        pm = re.search(r"poster[:=]'([^']+/thumb/\d+\.jpg)'", html)
        if pm:
            pic = pm.group(1)
        info = re.findall(r'<span class="video-info-span">([^<]*)</span>', html)
        # 顺序：时长、热度、留言、收藏、积分
        dur = self._clean(info[0]) if len(info) > 0 else ''
        views = self._clean(info[1]) if len(info) > 1 else ''
        comments = self._clean(info[2]) if len(info) > 2 else ''
        favs = self._clean(info[3]) if len(info) > 3 else ''
        play_url = self._play_url(html)
        play_from, play_url_list = [], []
        if play_url:
            play_from.append('91porn')
            play_url_list.append('播放$play@@' + key)
            remarks = ' · '.join(x for x in
                                 [dur, views + '次' if views else ''] if x)
        else:
            # 无 strencode 播放块：3 天内新片且未登录（或 cookie 已失效），不绕过
            remarks = ' · '.join(x for x in
                                 [dur, '新片需登录（3天后游客可看）'] if x)
        content = ' · '.join(x for x in
                             ['热度 ' + views if views else '',
                              '收藏 ' + favs if favs else '',
                              '留言 ' + comments if comments else ''] if x)
        author = self._author(html)
        return {'list': [{'vod_id': 'video:' + key, 'vod_name': title,
                          'vod_pic': pic, 'type_name': '视频',
                          'vod_actor': author,
                          'vod_remarks': remarks,
                          'vod_content': content,
                          'vod_play_from': '$$$'.join(play_from),
                          'vod_play_url': '$$$'.join(play_url_list)}]}

    # ── 搜索（12 条/页，无有效分页）──────────────────────────
    def searchContent(self, key, quick, pg):
        pg = int(pg) if str(pg).isdigit() else 1
        key = (key or '').strip()
        q = urllib.parse.urlencode(
            {'viewtype': 'basic', 'page': 1, 'search_type': 'videos',
             'search_id': key, 'search_key': '', 'min_duration': 0})
        html, _u = self._http(self.HOST + '/search_result.php?' + q)
        items = self._parse_list(html)
        return {'list': items, 'page': 1,
                'pagecount': 1, 'limit': 90, 'total': len(items)}

    # ── 播放（每次重新拉详情页取新鲜签名链接，并跟随 302 到最终 mp4）──
    def _resolve(self, url, referer):
        try:
            r = self._session().get(
                url, headers={'Referer': referer, 'Range': 'bytes=0-0'},
                timeout=self.TIMEOUT)
            if '.mp4' in r.url:
                return r.url
        except Exception:
            pass
        return url

    def playerContent(self, flag, id, vipFlags):
        sid = str(id or '')
        m = re.match(r'play@@([0-9a-f]+)$', sid)
        if not m:
            return {'parse': 0, 'url': ''}
        key = m.group(1)
        url = self._detail_url(key)
        html, _u = self._http(url)
        src = self._play_url(html)
        if not src:
            return {'parse': 0, 'url': ''}
        final = self._resolve(src, url)
        return {'parse': 0, 'url': final,
                'header': {'User-Agent': self.UA, 'Referer': url}}

    def isVideoFormat(self, url):
        return isinstance(url, str) and url.startswith('http') and (
            '.m3u8' in url or '.mp4' in url)

    def manualVideoCheck(self):
        return False
