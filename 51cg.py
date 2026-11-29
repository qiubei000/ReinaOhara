# -*- coding: utf-8 -*-
"""
51吃瓜 最小探针（临时替换 51cg.py，只为定位故障，不含任何列表/解析逻辑）

只做一件事：用 requests 连一次首页 https://51cg1.com/（5 秒超时），
把结果当成一张卡片返回。
- 卡片出现且写着 200 + 字节数：FongMi 能连上这个站，问题在慢或在解析。
- 卡片出现且写着失败原因：按卡片上的原因分流。
- 卡片不出现：调用在 5 秒内就被杀了，或文件没加载（卡片标题带【探针】标记，
  没看到【探针】就是文件没换过来）。

正式版 v3 保存在 git commit d6747c2d 和 ~/workspace/51cg-v3-candidate.py，
探针测完就恢复。
"""
import time

from base.spider import Spider as BaseSpider


class Spider(BaseSpider):
    UA = ('Mozilla/5.0 (Linux; Android 14; Redmi K70) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36')

    def getName(self):
        return '51吃瓜'

    def init(self, extend):
        pass

    def _probe(self):
        """一次 requests 直连，返回 (标题, 详情文本)。"""
        t0 = time.monotonic()
        try:
            import requests
        except Exception as e:
            return ('【探针】requests 导入失败', 'requests 导入失败：%s: %s'
                    % (type(e).__name__, str(e)[:200]))
        try:
            try:
                import urllib3
                urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
            except Exception:
                pass
            r = requests.get('https://51cg1.com/', headers={
                'User-Agent': self.UA,
                'Accept-Encoding': 'gzip',
            }, timeout=5, verify=False)
            el = time.monotonic() - t0
            body = r.content or b''
            return ('【探针】首页 %s，%d 字节，%.1f 秒'
                    % (r.status_code, len(body), el),
                    'URL: https://51cg1.com/\n状态: %s\n字节: %d\n用时: %.1f 秒\n'
                    'Content-Type: %s\n'
                    % (r.status_code, len(body), el,
                       r.headers.get('Content-Type', '')))
        except Exception as e:
            el = time.monotonic() - t0
            return ('【探针】连不上：%s' % type(e).__name__,
                    'URL: https://51cg1.com/\n错误: %s: %s\n用时: %.1f 秒\n'
                    '（超时=站太慢或被拦；NameResolution/gaierror=DNS问题；'
                    'SSLError=证书问题）'
                    % (type(e).__name__, str(e)[:200], el))

    def _card(self):
        title, text = self._probe()
        return {'list': [{'vod_id': 'probe', 'vod_name': title,
                          'vod_pic': '', 'vod_remarks': '点开看详情'}]}, text

    def homeContent(self, filter):
        return {'class': [{'type_id': 'home', 'type_name': '首页推荐'},
                         {'type_id': 'mrds', 'type_name': '每日大赛'}]}

    def homeVideoContent(self):
        res, _ = self._card()
        return res

    def categoryContent(self, tid, pg, filter, extend):
        res, _ = self._card()
        res.update({'page': pg, 'pagecount': 1, 'limit': 90, 'total': 1})
        return res

    def searchContent(self, key, quick, pg):
        res, _ = self._card()
        res.update({'page': pg, 'pagecount': 1, 'limit': 90, 'total': 1})
        return res

    def detailContent(self, ids):
        if ids[0] == 'probe':
            _, text = self._card()
            return {'list': [{'vod_id': 'probe', 'vod_name': '探针结果',
                              'vod_content': text,
                              'vod_play_from': '探针',
                              'vod_play_url': '说明$probeplay'}]}
        return {'list': []}

    def playerContent(self, flag, id, vipFlags):
        return {'parse': 0, 'url': '', 'header': {}}

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        return False
