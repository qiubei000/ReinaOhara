// -*- coding: utf-8 -*-
// 91热爆 - TVBox JS 蜘蛛（新版 API）
// 站点：https://91rb.com（2026-11-28 前后改版为 API 驱动站）
// 格式：TVBox JS 蜘蛛标准版（class Spider，与 py 蜘蛛同名同参；
//   配置里加一项 {"key":"91rebao.js","name":"91热爆","type":3,
//   "api":"https://gh-proxy.org/https://raw.githubusercontent.com/qiubei000/ReinaOhara/main/91rebao.js",
//   "searchable":1,"quickSearch":1,"filterable":1}）
//
// 实测 2026-11-29（API 时好时坏，502 与 200 交替出现；以下均为 200 时测得）：
// - 列表/搜索/播放走 /public/* JSON API：
//   列表  GET /public/content?domain=<host>&content_type=video&size=30&page=<N>&sort=<sort>[&cat=<slug>]
//         sort: hot 热门 / latest 最新 / views 最多观看 / fav 最多收藏；cat 取分类 slug
//         返回 {"code":0,"data":{"list":[{id,url,title,cover,cover_fallback,cover_v,
//         duration(秒),categories,cat_id,tags,views,comments,author_name,
//         published_at,video_duration_ms,video_orientation,vip_only}],"total":N}}
//         total：hot 约 278737；latest/views/fav 的 total 上限 10000
//   搜索  GET /public/search?domain=<host>&wd=<词>&size=50&page=<N>
//   详情  /public/view?id=<id> 不稳定（GET 500 "Unexpected non-whitespace
//         character after JSON"、POST 超时），不用它；详情页 HTML 里取数据
//   播放  GET /public/play-url?ref=<token>&domain=<host>[&line=alt]
//         正常 {"code":0,"data":{"play_url":"https://v.xxku.net/hlse/.../master.m3u8",
//         "duration_ms":N,"guest_quota":3,"user_quota":3,"kind":"own",
//         "orientation":"portrait"|"landscape","poster":...,"vip_locked":false}}
//         VIP {"code":40301,"message":"VIP 专属内容","data":{"vip_locked":true,
//         "reason":"vip"}}，无 play_url
//         播放地址是 HLS master m3u8（单清晰度 480p，H.264+AAC），
//         子列表为相对路径 index-v1-a1.m3u8，播放器按标准 HLS 解析
// - 详情页 HTML（GET /videos/<id>/<slug>/，200）：标题在 og:title /
//   <title>（后缀 " - 91热爆"），封面与时长在 JSON-LD VideoObject
//   （thumbnailUrl、duration PT3M47S），播放 token 在 data-play="<数字>"
//   （即 play-url 的 ref 参数，与视频 id 不同），观看数如 "94次播放"
// - 列表页 HTML 也可用（/hot.html 200，30 条），但 API 更干净，优先 API
// - VIP 过滤（沿用旧版要求：只爬 VIP 以外的内容）：列表项 vip_only==1
//   的跳过；标题含 偷拍/厕拍/偷窥/针孔 的跳过；分类排除 偷拍视频(tp)、
//   厕所偷拍(cd)、街头扒衣、街拍抄底；播放时 40301/vip_locked 也返回空地址
// - 游客额度：play-url 返回 guest_quota: 3 / user_quota: 3；
//   detailContent 不调用 play-url（避免打开详情就消耗额度），
//   只有真正点播放时 playerContent 才换一次地址；主线路失败时重试
//   &line=alt 备用线路一次
// - 注意：站上 /public/* API 会间歇性 502（源站读取失败），
//   列表/播放失败时先重试/换节点，不要直接判定爬虫坏了
// - Accept-Language: zh-CN 才能拿到中文标题
var DEFAULT_SITE = 'https://91rb.com';

class Spider {
    constructor() {
        this.site = DEFAULT_SITE;
        this.ua = 'Mozilla/5.0 (Linux; Android 14; Redmi K70) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36';
    }

    getName() {
        return '91热爆';
    }

    async init(cfg) {
        try {
            let ext = cfg;
            if (typeof ext === 'string' && ext.trim().startsWith('{')) {
                ext = JSON.parse(ext);
            }
            if (ext && typeof ext === 'object' && ext.site) {
                this.site = String(ext.site).replace(/\/+$/, '');
            }
        } catch (e) {
            // ext 解析失败就用默认站
        }
        this._host = this.site.replace(/^https?:\/\//, '').split('/')[0];
    }

    // ── HTTP ───────────────────────────────────────────────
    _headers() {
        return {
            'User-Agent': this.ua,
            'Accept-Language': 'zh-CN,zh;q=0.9',
            'Accept': 'application/json, text/html, */*'
        };
    }

    async _getText(url) {
        const headers = this._headers();
        if (typeof fetch === 'function') {
            const res = await fetch(url, { headers });
            if (res.status === 200) return await res.text();
            return '';
        }
        if (typeof req === 'function') {
            // 兼容少数提供 req(url, options) 的运行环境
            const res = await req(url, { headers });
            return (res && (res.content || res.body)) || '';
        }
        return '';
    }

    async _getJson(url) {
        const text = await this._getText(url);
        if (!text) return null;
        try {
            const j = JSON.parse(text);
            if (j && j.code === 0 && j.data) return j.data;
            return null;
        } catch (e) {
            return null;
        }
    }

    _api(path) {
        return this.site + path;
    }

    // ── 小工具 ─────────────────────────────────────────────
    _fmtDur(sec) {
        sec = Number(sec) || 0;
        const h = Math.floor(sec / 3600);
        const m = Math.floor((sec % 3600) / 60);
        const s = sec % 60;
        const p = (n) => (n < 10 ? '0' : '') + n;
        return h > 0 ? h + ':' + p(m) + ':' + p(s) : p(m) + ':' + p(s);
    }

    _parseIsoDur(iso) {
        // PT3M47S / PT1H2M3S
        if (!iso) return 0;
        const m = /PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?/.exec(iso);
        if (!m) return 0;
        return (Number(m[1]) || 0) * 3600 + (Number(m[2]) || 0) * 60 + (Number(m[3]) || 0);
    }

    _clean(s) {
        if (!s) return '';
        return String(s).replace(/<[^>]+>/g, '').replace(/&amp;/g, '&').replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&nbsp;/g, ' ').replace(/\s+/g, ' ').trim();
    }

    _badTitle(title) {
        return /偷拍|厕拍|偷窥|针孔/.test(title || '');
    }

    // ── 列表解析 ───────────────────────────────────────────
    _parseList(items) {
        const out = [];
        for (const it of items || []) {
            if (!it || !it.url) continue;
            if (it.vip_only === 1) continue; // VIP 专享不要
            const title = this._clean(it.title || '');
            if (!title || this._badTitle(title)) continue;
            const pic = it.cover || it.cover_v || it.cover_fallback || '';
            const dur = this._fmtDur(it.duration || Math.round((it.video_duration_ms || 0) / 1000));
            const views = (it.views === undefined || it.views === null) ? '' : String(it.views) + '次';
            const remarks = [dur, views].filter(Boolean).join(' · ');
            out.push({
                vod_id: 'video:' + it.url,
                vod_name: title,
                vod_pic: pic,
                vod_remarks: remarks
            });
        }
        return out;
    }

    // ── 分类 ───────────────────────────────────────────────
    // sort: 首页推荐 hot / 最新上传 latest / 热门视频 views / 收藏最多 fav
    // cat: 分类 slug（排除 tp 偷拍视频、cd 厕所偷拍、街头扒衣、街拍抄底）
    _classes() {
        const sorts = [
            ['hot', '首页推荐', 'hot'],
            ['latest', '最新上传', 'latest'],
            ['views', '热门视频', 'views'],
            ['fav', '收藏最多', 'fav']
        ];
        const cats = [
            ['gouchang', '国产自拍'], ['zm', '中文字幕'], ['dm', '动漫视频'],
            ['om', '欧美自拍'], ['3j', '港台三级'], ['wm', '日本无码'],
            ['ym', '日本有码'], ['rh', '日韩三级'], ['zb', '网红主播'],
            ['bj', '韩国BJ'], ['gm', '国模私拍'], ['hd', '日本高清'],
            ['jvid', 'JVID视频'], ['91porn', '91视频'], ['sm', 'SM重口味'], ['sm2', '亞洲SM'],
            ['cnav', '华语AV'], ['onlyfan', 'OnlyFans'], ['fc2-porn', 'FC2視頻'],
            ['swag', 'SWAG'], ['korea-live', '韩国主播'],
            ['d88b0eb7fb6695a733eaa9bf8beda343', '短视频'],
            ['58ad36b63f0a78230c2aba5ef5aa3c47', '欧美小视频'],
            ['d8e40c9fe93f1ea8eabf80be50d21f0b', '无码短片'],
            ['b9e3c2a70ea261eb3a1265e43fa62127', '日韩自拍'],
            ['cad060f30a4951e086366444cd2d86c6', '印度视频']
        ];
        const list = sorts.map(([tid, name]) => ({ type_id: tid, type_name: name }));
        for (const [slug, name] of cats) {
            list.push({ type_id: 'cat:' + slug, type_name: name });
        }
        return list;
    }

    _sortOf(tid) {
        return { hot: 'hot', latest: 'latest', views: 'views', fav: 'fav' }[tid] || 'hot';
    }

    async _contentList(params) {
        const q = new URLSearchParams(Object.assign(
            { domain: this._host, content_type: 'video', size: '30' }, params));
        const data = await this._getJson(this._api('/public/content?' + q.toString()));
        if (!data) return { list: [], total: 0 };
        return { list: this._parseList(data.list || []), total: Number(data.total) || 0 };
    }

    // ── 首页 / 分类 ────────────────────────────────────────
    async homeContent(filter) {
        return { class: this._classes() };
    }

    async homeVideoContent() {
        const r = await this._contentList({ sort: 'hot', page: '1' });
        return { list: r.list };
    }

    async categoryContent(tid, pg, filter, extend) {
        pg = parseInt(pg) || 1;
        let params;
        if (String(tid).startsWith('cat:')) {
            params = { sort: 'hot', page: String(pg), cat: String(tid).slice(4) };
        } else {
            params = { sort: this._sortOf(tid), page: String(pg) };
        }
        const r = await this._contentList(params);
        const pagecount = r.total > 0 ? Math.ceil(r.total / 30) : 1;
        return { list: r.list, page: pg, pagecount: pagecount, limit: 30, total: r.total };
    }

    // ── 详情 ───────────────────────────────────────────────
    async detailContent(ids) {
        const sid = String((ids && ids[0]) || '');
        const path = sid.startsWith('video:') ? sid.slice(6) : sid;
        const url = this._api(path.startsWith('/') ? path : '/' + path);
        const html = await this._getText(url);
        let title = '';
        let m = /<meta property="og:title" content="([^"]*)"/.exec(html);
        if (m) title = this._clean(m[1]).replace(/ - 91热爆$/, '');
        if (!title) {
            m = /<title>(.*?)<\/title>/.exec(html);
            if (m) title = this._clean(m[1]).replace(/ - 91热爆$/, '');
        }
        if (!title) title = path;
        let pic = '';
        let durSec = 0;
        let uploadDate = '';
        m = /<script type="application\/ld\+json">(.*?)<\/script>/s.exec(html);
        if (m) {
            try {
                const ld = JSON.parse(m[1]);
                if (ld) {
                    if (Array.isArray(ld.thumbnailUrl) && ld.thumbnailUrl[0]) pic = ld.thumbnailUrl[0];
                    if (ld.duration) durSec = this._parseIsoDur(ld.duration);
                    if (ld.uploadDate) uploadDate = String(ld.uploadDate).slice(0, 10);
                }
            } catch (e) { /* 忽略 */ }
        }
        let views = '';
        m = /([\d,]+)\s*次播放/.exec(html);
        if (m) views = m[1].replace(/,/g, '') + '次';
        const dur = durSec ? this._fmtDur(durSec) : '';
        const remarks = [dur, views].filter(Boolean).join(' · ');
        const content = [uploadDate ? '发布 ' + uploadDate : ''].filter(Boolean).join(' · ');
        let token = '';
        m = /data-play="(\d+)"/.exec(html);
        if (m) token = m[1];
        const playFrom = [];
        const playUrl = [];
        if (token) {
            playFrom.push('91热爆');
            playUrl.push('播放$play@@' + token);
        }
        return {
            list: [{
                vod_id: 'video:' + path,
                vod_name: title,
                vod_pic: pic,
                type_name: '视频',
                vod_remarks: remarks,
                vod_content: content,
                vod_play_from: playFrom.join('$$$'),
                vod_play_url: playUrl.join('$$$')
            }]
        };
    }

    // ── 搜索 ───────────────────────────────────────────────
    async searchContent(key, quick, pg) {
        pg = parseInt(pg) || 1;
        key = (key || '').trim();
        if (!key) return { list: [], page: 1, pagecount: 1, limit: 50, total: 0 };
        const q = new URLSearchParams({
            domain: this._host, wd: key, size: '50', page: String(pg)
        });
        const data = await this._getJson(this._api('/public/search?' + q.toString()));
        if (!data) return { list: [], page: 1, pagecount: 1, limit: 50, total: 0 };
        const total = Number(data.total) || 0;
        return {
            list: this._parseList(data.list || []),
            page: pg,
            pagecount: total > 0 ? Math.ceil(total / 50) : 1,
            limit: 50,
            total: total
        };
    }

    // ── 播放 ───────────────────────────────────────────────
    async _playUrl(token, line) {
        let url = this._api('/public/play-url?ref=' + encodeURIComponent(token) +
            '&domain=' + encodeURIComponent(this._host));
        if (line) url += '&line=' + line;
        const text = await this._getText(url);
        if (!text) return null;
        try {
            return JSON.parse(text);
        } catch (e) {
            return null;
        }
    }

    async playerContent(flag, id, vipFlags) {
        const sid = String(id || '');
        const m = /^play@@(\d+)$/.exec(sid);
        if (!m) return { parse: 0, url: '' };
        const token = m[1];
        // 主线路
        let res = await this._playUrl(token, '');
        if (res && res.code === 40301) return { parse: 0, url: '' }; // VIP 专享
        if (!res || res.code !== 0 || !res.data || !res.data.play_url) {
            // 备用线路重试一次
            res = await this._playUrl(token, 'alt');
        }
        if (!res || res.code !== 0 || !res.data || !res.data.play_url) {
            return { parse: 0, url: '' };
        }
        if (res.data.vip_locked) return { parse: 0, url: '' };
        return {
            parse: 0,
            url: res.data.play_url,
            header: { 'User-Agent': this.ua, 'Referer': this.site + '/' }
        };
    }

    isVideoFormat(url) {
        return typeof url === 'string' && url.indexOf('.m3u8') !== -1;
    }

    manualVideoCheck() {
        return false;
    }
}
