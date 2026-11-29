# -*- coding: utf-8 -*-
"""
51吃瓜 v3 候选版（未推 GitHub，仅供研究/测试）

针对“手机上一直空白、连诊断卡都不出”的重写。结论见 research_notes/51cg-deep-study-20261128/report.md。
相对之前版本的关键改动：
1. 不再覆写 __init__（实例化阶段不做任何 ssl/opener 构造，排除实例化失败导致整站空白）。
2. 主通道改用 requests（AVDB 在她手机上就是用 requests 跑通的；FongMi 自己的
   base/spider.fetch 和下载 .py 文件的 app.py 也都是 requests），verify=False。
3. 五路并行竞速（ThreadPoolExecutor，wowxxx 在她手机上就是这么并行取详情的）：
   51cg1.com / www.51cg61.cc / t0.51cg61.cc 三个站名各一路 requests，
   一路 妻社式 opener（CERT_NONE + cookie 罐，懒加载），
   一路 DoH-IP：先用 DoH（dns.google / 1.1.1.1 / 8.8.8.8）拿到 51cg1.com 的真实 IP，
   再直连 IP + Host 头，彻底绕开本机 DNS 解析——因为实测证明：DNS 解析一旦挂起，
   任何 socket 超时/时限都拦不住它，调用会被壳子 30 秒超时杀掉，诊断卡也出不来。
4. 全程总时限 25 秒（FongMi VOD 调用超时是 30 秒，见报告），超时必返回诊断卡。
5. 诊断卡标题带【v3】标记，并记录每路的失败原因；如果她看到的卡没有 v3，
   说明手机上跑的还不是这个文件。
解析/详情/播放逻辑与之前实测通过的版本一致。
"""
import re
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

from base.spider import Spider as BaseSpider

_VERSION = 'v3'
_DIAG = {'fetch': '', 'parse': ''}


class Spider(BaseSpider):
    HOSTS = ['https://51cg1.com', 'https://www.51cg61.cc', 'https://t0.51cg61.cc']
    UA = ('Mozilla/5.0 (Linux; Android 14; Redmi K70) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36')
    # 总时限：必须小于 FongMi 的 30 秒 VOD 调用超时，超时必返回诊断卡
    DEADLINE = 25
    ATTEMPT_TIMEOUT = 12

    CATS = [
        ('home', '首页推荐', '/'),
        ('mrds', '每日大赛', '/category/mrds/'),
        ('whhj', '网黄合集', '/category/whhj/'),
        ('mrdg', '吃瓜榜单', '/category/mrdg/'),
        ('qghj', '瓜友点播', '/category/qghj/'),
        ('rdsj', '热门大瓜', '/category/rdsj/'),
        ('bkdg', '必看大瓜', '/category/bkdg/'),
        ('ysyl', '成人视频', '/category/ysyl/'),
        ('lldd', '伦理道德', '/category/lldd/'),
        ('gcjq', '国产视频', '/category/gcjq/'),
        ('thjx', '探花精选', '/category/thjx/'),
        ('xsxy', '学生校园', '/category/xsxy/'),
        ('whhl', '网红黑料', '/category/whhl/'),
        ('snsn', '骚男骚女', '/category/snsn/'),
        ('whmx', '明星爆料', '/category/whmx/'),
        ('hwcg', '海外吃瓜', '/category/hwcg/'),
        ('rrcg', '人人吃瓜', '/category/rrcg/'),
        ('ldcg', '领导干部', '/category/ldcg/'),
        ('jpll', '软萌甜妹', '/category/jpll/'),
        ('sjb', '竞技吃瓜', '/category/sjb/'),
        ('qubk', '吃瓜看戏', '/category/qubk/'),
        ('dcbq', '擦边撩骚', '/category/dcbq/'),
        ('zzs', '性爱技巧', '/category/zzs/'),
        ('cgxw', '吃瓜新闻', '/category/cgxw/'),
        ('51djc', '51原创短剧', '/category/51djc/'),
        ('yczq', '原创博主', '/category/yczq/'),
    ]

    def getName(self):
        return '51吃瓜'

    def init(self, extend):
        pass

    # -- 传输层 --
    def _req(self, url, host_header=None, timeout=12):
        """requests 取一次；成功返回 (text, None)，失败返回 (None, 原因)。"""
        try:
            import requests
        except Exception as e:
            return None, 'no requests: %s' % e
        try:
            try:
                import urllib3
                urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
            except Exception:
                pass
            h = {'User-Agent': self.UA, 'Accept-Encoding': 'gzip'}
            if host_header:
                h['Host'] = host_header
            else:
                h['Referer'] = self.HOSTS[0] + '/'
            r = requests.get(url, headers=h, timeout=timeout, verify=False)
            if r.status_code == 200 and r.content:
                r.encoding = 'utf-8'
                return r.text, None
            return None, 'HTTP %s' % r.status_code
        except Exception as e:
            return None, '%s: %s' % (type(e).__name__, str(e)[:100])

    def _gunzip(self, raw):
        if not raw:
            return b''
        if raw[:2] != b'\x1f\x8b':
            return raw
        try:
            import gzip
            return gzip.decompress(raw)
        except Exception:
            pass
        try:
            import zlib
            d = zlib.decompressobj(31)
            out = d.decompress(raw)
            out += d.flush()
            return out
        except Exception:
            return b''

    def _opener(self):
        """妻社式 opener，懒加载：任何一步抛错都由调用方接住，不影响实例化。"""
        if getattr(self, '_op', None) is None:
            import http.cookiejar
            import ssl
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            cj = http.cookiejar.CookieJar()
            self._op = urllib.request.build_opener(
                urllib.request.HTTPCookieProcessor(cj),
                urllib.request.HTTPSHandler(context=ctx))
        return self._op

    def _opener_fetch(self, url, timeout=12):
        try:
            op = self._opener()
            req = urllib.request.Request(url, headers={
                'User-Agent': self.UA,
                'Accept-Encoding': 'gzip',
                'Referer': self.HOSTS[0] + '/',
            }, method='GET')
            with op.open(req, timeout=timeout) as r:
                raw = r.read()
                enc = (r.headers.get('Content-Encoding') or '').lower()
                if raw[:2] == b'\x1f\x8b' or enc == 'gzip':
                    raw = self._gunzip(raw)
                return raw.decode('utf-8', 'ignore'), None
        except Exception as e:
            part = getattr(e, 'partial', None)
            if part:
                try:
                    body = self._gunzip(part).decode('utf-8', 'ignore')
                    if body:
                        return body, None
                except Exception:
                    pass
            return None, '%s: %s' % (type(e).__name__, str(e)[:100])

    def _doh_ips(self, domain):
        """用 DoH 拿域名的 A 记录；返回 IP 列表（可能为空）。"""
        try:
            import requests
        except Exception:
            return []
        queries = [
            ('https://dns.google/resolve?name=%s&type=A' % domain, None),
            ('https://1.1.1.1/dns-query?name=%s&type=A' % domain,
             {'Host': 'cloudflare-dns.com', 'Accept': 'application/dns-json'}),
            ('https://8.8.8.8/resolve?name=%s&type=A' % domain,
             {'Host': 'dns.google'}),
        ]
        for url, extra in queries:
            try:
                h = {'User-Agent': self.UA}
                if extra:
                    h.update(extra)
                r = requests.get(url, headers=h, timeout=8, verify=False)
                data = r.json()
                ips = [a.get('data') for a in data.get('Answer', [])
                       if a.get('type') == 1 and a.get('data')]
                if ips:
                    return ips
            except Exception:
                continue
        return []

    def _doh_fetch(self, path):
        """DoH 解析 51cg1.com 再直连 IP + Host 头，绕开本机 DNS。"""
        ips = self._doh_ips('51cg1.com')
        if not ips:
            return None, 'DoH 无结果'
        errs = []
        for ip in ips[:2]:
            body, err = self._req('https://%s%s' % (ip, path),
                                  host_header='51cg1.com',
                                  timeout=self.ATTEMPT_TIMEOUT)
            if body:
                return body, None
            errs.append('%s: %s' % (ip, err))
        return None, 'DoH-IP: ' + '; '.join(errs)

    def _http(self, path, marker='<article'):
        """五路并行竞速；返回 (html, host)，失败返回 ('', HOSTS[0])。

        marker 是正文里必须出现的子串（列表页用 <article，详情页用 post-content），
        只有带 marker 的响应才算成功，避免把错误页/拦截页当成正文。
        """
        if path.startswith('http'):
            urls = [path]
        else:
            urls = [h + path for h in self.HOSTS]
        notes = []
        start = time.monotonic()

        def remain():
            return max(0.0, self.DEADLINE - (time.monotonic() - start))

        jobs = []
        for url in urls:
            jobs.append(('req:' + url,
                         lambda u=url: self._req(u, timeout=min(self.ATTEMPT_TIMEOUT, max(1, int(remain()))))))
        jobs.append(('opener:' + urls[0],
                     lambda: self._opener_fetch(urls[0], timeout=min(self.ATTEMPT_TIMEOUT, max(1, int(remain()))))))
        jobs.append(('doh-ip', lambda: self._doh_fetch(path)))

        ex = ThreadPoolExecutor(max_workers=len(jobs))
        futs = {ex.submit(fn): label for label, fn in jobs}
        try:
            for fut in as_completed(futs, timeout=max(1.0, remain())):
                label = futs[fut]
                try:
                    body, err = fut.result()
                except Exception as e:
                    body, err = None, '%s: %s' % (type(e).__name__, str(e)[:100])
                if body and (marker is None or marker in body):
                    notes.append('%s: OK %d bytes' % (label, len(body)))
                    _DIAG['fetch'] = ' | '.join(notes)
                    try:
                        ex.shutdown(wait=False, cancel_futures=True)
                    except Exception:
                        pass
                    return body, self.HOSTS[0]
                notes.append('%s: %s' % (label, err or '空内容/无标记'))
        except Exception as e:
            notes.append('竞速截止: %s: %s' % (type(e).__name__, str(e)[:80]))
        try:
            ex.shutdown(wait=False, cancel_futures=True)
        except Exception:
            pass
        _DIAG['fetch'] = ' | '.join(notes)
        return '', self.HOSTS[0]

    def _diag_item(self, where):
        txt = '版本: %s\n位置: %s\n拉取: %s\n解析: %s' % (
            _VERSION, where, _DIAG.get('fetch', ''), _DIAG.get('parse', ''))
        _DIAG['text'] = txt
        short = _DIAG.get('fetch', '')[:60]
        return [{'vod_id': 'diag', 'vod_name': '【%s】诊断：列表为空（点开看原因）' % _VERSION,
                 'vod_pic': '', 'vod_remarks': short}]

    @staticmethod
    def _clean(s):
        if not s:
            return ''
        s = re.sub(r'<[^>]+>', ' ', s)
        s = (s.replace('&nbsp;', ' ').replace('&amp;', '&').replace('&#58;', ':')
             .replace('&quot;', '"').replace('&#39;', "'").replace('&lt;', '<')
             .replace('&gt;', '>'))
        return re.sub(r'\s+', ' ', s).strip()

    # -- 列表 --
    def _parse_list(self, html):
        items = []
        seen = set()
        if isinstance(html, bytes):
            html = html.decode('utf-8', 'ignore')
        if not isinstance(html, str):
            _DIAG['parse'] = '页面不是文本：%s' % type(html).__name__
            return items
        arts = re.findall(r'<article.*?</article>', html, re.S)
        for art in arts:
            m = re.search(r'href="/archives/(\d+)/"', art)
            if not m:
                continue
            pid = m.group(1)
            if pid in seen:
                continue
            seen.add(pid)
            t = re.search(r'<h2[^>]*class="post-card-title"[^>]*>(.*?)</h2>', art, re.S)
            title = self._clean(t.group(1)) if t else ''
            if not title:
                continue
            pic = ''
            pm = re.search(r'x-bg-loader-url="([^"]+)"', art)
            if pm:
                pic = pm.group(1)
            if not pic:
                im = re.search(r'<img[^>]*src="([^"]+)"', art)
                if im:
                    pic = im.group(1)
            meta = re.search(r'<span itemprop="datePublished"[^>]*>([^<]+)</span>', art)
            date = meta.group(1).strip() if meta else ''
            cats = re.findall(r'<span>([^<]{2,12})</span>', art)
            remarks = ' · '.join([x for x in [date, ' '.join(cats[:2])] if x])
            if 'post-card-info--hot' in art:
                remarks = ('热门 · ' + remarks) if remarks else '热门'
            items.append({
                'vod_id': 'post:' + pid,
                'vod_name': title,
                'vod_pic': pic,
                'vod_remarks': remarks,
            })
        _DIAG['parse'] = 'html %d bytes, article %d 个, 解析出 %d 条' % (
            len(html), len(arts), len(items))
        return items

    def homeContent(self, filter):
        return {'class': [{'type_id': t, 'type_name': n} for t, n, _ in self.CATS]}

    def homeVideoContent(self):
        try:
            html, _ = self._http('/')
            items = self._parse_list(html)
        except Exception as e:
            _DIAG['parse'] = 'homeVideoContent 异常：%s: %s' % (type(e).__name__, str(e)[:200])
            return {'list': self._diag_item('homeVideoContent /')}
        if not items:
            return {'list': self._diag_item('homeVideoContent /')}
        return {'list': items}

    def _list_path(self, tid, pg):
        for t, _, path in self.CATS:
            if t == tid:
                if pg <= 1:
                    return path
                if t == 'home':
                    return '/page/%d/' % pg
                return path.rstrip('/') + '/%d/' % pg
        return '/'

    def categoryContent(self, tid, pg, filter, extend):
        try:
            html, _ = self._http(self._list_path(tid, pg))
            items = self._parse_list(html)
        except Exception as e:
            _DIAG['parse'] = 'categoryContent 异常：%s: %s' % (type(e).__name__, str(e)[:200])
            return {'list': self._diag_item('categoryContent %s p%d' % (tid, pg)),
                    'page': pg, 'pagecount': 1, 'limit': 90, 'total': 1}
        if not items:
            return {'list': self._diag_item('categoryContent %s p%d' % (tid, pg)),
                    'page': pg, 'pagecount': 1, 'limit': 90, 'total': 1}
        return {'list': items, 'page': pg,
                'pagecount': 9999, 'limit': 90, 'total': 999999}

    def searchContent(self, key, quick, pg):
        try:
            q = urllib.parse.quote(key)
            path = '/search/%s/' % q if pg <= 1 else '/search/%s/%d/' % (q, pg)
            html, _ = self._http(path)
            items = self._parse_list(html)
        except Exception as e:
            _DIAG['parse'] = 'searchContent 异常：%s: %s' % (type(e).__name__, str(e)[:200])
            return {'list': self._diag_item('searchContent %s' % key), 'page': pg,
                    'pagecount': 1, 'limit': 90, 'total': 1}
        if not items:
            return {'list': self._diag_item('searchContent %s' % key), 'page': pg,
                    'pagecount': 1, 'limit': 90, 'total': 1}
        return {'list': items, 'page': pg,
                'pagecount': 9999, 'limit': 90, 'total': 999999}

    # -- 详情 --
    def _video_urls(self, html):
        """返回 (主 m3u8, h265 m3u8)，都没有返回 (None, None)"""
        main = None
        m = re.search(r'"video":\{"url":"([^"]+)"', html)
        if m:
            main = m.group(1).replace('\\/', '/')
        h265 = None
        m2 = re.search(r'"video_h265":\{"url":"([^"]+)"', html)
        if m2:
            h265 = m2.group(1).replace('\\/', '/')
        return main, h265

    def _post_body(self, html):
        """正文 div（平衡匹配），拿不到返回 ''"""
        m = re.search(r'<div[^>]*class="post-content[^"]*"[^>]*>', html)
        if not m:
            return ''
        return self._balanced_div(html, m.end())

    @staticmethod
    def _balanced_div(html, start):
        """从 start（某 div 的 > 之后）取到与之配对的 </div> 之前的内容"""
        depth = 1
        tag_re = re.compile(r'<(/?)div\b[^>]*>', re.I)
        for tm in tag_re.finditer(html, start):
            if tm.group(1) == '/':
                depth -= 1
                if depth == 0:
                    return html[start:tm.start()]
            else:
                depth += 1
        return html[start:]

    def _strip_ads(self, body):
        """去掉正文里的广告按钮区 txt-apps（平衡匹配，只删这一块）"""
        m = re.search(r'<div[^>]*class="txt-apps"[^>]*>', body)
        if not m:
            return body
        inner = self._balanced_div(body, m.end())
        return body[:m.start()] + body[m.end() + len(inner) + len('</div>'):]

    def _content_links(self, body, self_pid):
        """正文里的 /archives/ 链接（合集帖用），返回 [(id, 标题)]"""
        out = []
        seen = set()
        for u, t in re.findall(r'<a[^>]*href="/archives/(\d+)/"[^>]*>(.*?)</a>', body, re.S):
            if u in seen or u == self_pid:
                continue
            title = self._clean(t)
            title = title.replace('｜点击查看详情 →', '').replace('｜点击查看详情', '')
            title = title.replace('👉', '').replace('👈', '').replace(' 相关文章', '').strip()
            if len(title) < 10:
                continue
            if title.startswith(('上一篇', '下一篇')):
                continue
            seen.add(u)
            out.append((u, title))
        return out

    def _content_images(self, body):
        """正文图片（pic.ksfwni.cn），排除主题/插件图"""
        imgs = []
        seen = set()
        for src in re.findall(r'<img[^>]+src="(https://pic\.ksfwni\.cn[^"]+)"', body):
            if src in seen:
                continue
            seen.add(src)
            imgs.append(src)
        return imgs

    def detailContent(self, ids):
        if ids[0] == 'diag':
            return {'list': [{'vod_id': 'diag', 'vod_name': '诊断结果',
                              'vod_content': _DIAG.get('text', '无诊断信息'),
                              'vod_play_from': '诊断',
                              'vod_play_url': '说明$diagplay'}]}
        pid = ids[0].split(':', 1)[1] if ':' in ids[0] else ids[0]
        html, host = self._http('/archives/%s/' % pid, marker='post-content')
        if not html:
            return {'list': []}
        m = re.search(r'<title>(.*?)</title>', html, re.S)
        title = self._clean(m.group(1)).split(' | ')[0] if m else ''
        main, h265 = self._video_urls(html)
        body = self._strip_ads(self._post_body(html))
        links = self._content_links(body, pid) if not main else []
        imgs = self._content_images(body)
        content = self._clean(body)[:300]
        vod = {'vod_id': 'post:' + pid, 'vod_name': title, 'vod_content': content}
        pm = re.search(r'x-bg-loader-url="([^"]+)"', html)
        if pm:
            vod['vod_pic'] = pm.group(1)
        sources = []
        urls = []
        if main:
            sources.append('在线播放')
            eps = ['在线播放$play@@' + pid]
            if h265 and h265 != main:
                eps.append('H265$play@@%s@@h265' % pid)
            urls.append('#'.join(eps))
        if links:
            sources.append('合集选集')
            eps = ['%s$post:%s' % (t[:30], u) for u, t in links]
            urls.append('#'.join(eps))
        if imgs:
            sources.append('图片')
            chunks = [imgs[i:i + 20] for i in range(0, len(imgs), 20)]
            eps = ['图集%d$pics://%s' % (i + 1, '&&'.join(c)) for i, c in enumerate(chunks)]
            urls.append('#'.join(eps))
            sources.append('单张')
            urls.append('#'.join(['图%d$%s' % (i + 1, u) for i, u in enumerate(imgs)]))
        if not sources:
            sources.append('正文')
            urls.append('全文$play@@' + pid)
        vod['vod_play_from'] = '$$$'.join(sources)
        vod['vod_play_url'] = '$$$'.join(urls)
        return {'list': [vod]}

    # -- 播放 --
    def playerContent(self, flag, id, vipFlags):
        if id == 'diagplay':
            return {'parse': 0, 'url': '', 'header': {}}
        pid = id
        h265 = False
        if id.startswith('play@@'):
            parts = id.split('@@')
            pid = parts[1]
            h265 = len(parts) > 2 and parts[2] == 'h265'
        elif id.startswith('post:'):
            pid = id.split(':', 1)[1]
        html, host = self._http('/archives/%s/' % pid, marker='post-content')
        main, h265_url = self._video_urls(html)
        url = h265_url if (h265 and h265_url) else main
        if not url:
            return {'parse': 0, 'url': '', 'header': {}}
        return {'parse': 0, 'url': url,
                'header': {'User-Agent': self.UA, 'Referer': host + '/'}}

    def isVideoFormat(self, url):
        u = url.lower()
        return (u.endswith('.m3u8') or u.endswith('.mp4') or u.endswith('.mkv')
                or u.endswith('.ts') or u.endswith('.jpg') or u.endswith('.jpeg')
                or u.endswith('.png') or u.endswith('.webp') or u.endswith('.gif')
                or u.startswith('pics://'))

    def manualVideoCheck(self):
        return False
