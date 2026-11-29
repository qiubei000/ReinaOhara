// -*- coding: utf-8 -*-
// 91热爆 - BieCuiLe（别催了）drpy3 源（export default 增强式）
// 站点：https://91rb.com（2026-11-28 前后改版为 API 驱动站）
// 格式：drpy3 ESM 单文件，export default { meta, init, home, homeVod,
//   category, detail, search, play }；钩子签名按 drpy3 源写作指南
//   （hjdhnx/drpy3）：首参一律 ctx，网络走 await ctx.req()，
//   返回 TVBox 形态。BieCuiLe 只认这种格式（class Spider 会报
//   "不是可识别的 JS 源（没有 export default 的 home / category 等函数）"）。
// 配置里加一项 {"key":"91rebao.js","name":"91热爆","type":3,
//   "api":"https://gh-proxy.org/https://raw.githubusercontent.com/qiubei000/ReinaOhara/main/91rebao.js",
//   "searchable":1,"quickSearch":1,"filterable":1}
// FongMi py 版不能加载 .js 文件——FongMi 请用同站的 91rb.py（py 蜘蛛）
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
//   详情  /public/view?id=<id> 不稳定（GET 500、POST 超时），不用它；详情页 HTML 里取数据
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
// - VIP 过滤（只爬 VIP 以外的内容）：列表项 vip_only==1 的跳过；
//   标题含 偷拍/厕拍/偷窥/针孔 的跳过；分类排除 偷拍视频(tp)、
//   厕所偷拍(cd)、街头扒衣、街拍抄底；播放时 40301/vip_locked 也返回空地址
// - 游客额度：play-url 返回 guest_quota: 3 / user_quota: 3；
//   detail 不调用 play-url（避免打开详情就消耗额度），
//   只有真正点播放时 play 才换一次地址；主线路失败时重试
//   &line=alt 备用线路一次
// - 注意：站上 /public/* API 会间歇性 502（源站读取失败），
//   列表/播放失败时先重试/换节点，不要直接判定爬虫坏了
// - Accept-Language: zh-CN 才能拿到中文标题
var DEFAULT_SITE = 'https://91rb.com';
var SITE = DEFAULT_SITE;
var HOST = '91rb.com';
var UA = 'Mozilla/5.0 (Linux; Android 14; Redmi K70) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36';

// ── HTTP（优先 ctx.req，兜底全局 fetch）──────────────────
function headers() {
    return {
        'User-Agent': UA,
        'Accept-Language': 'zh-CN,zh;q=0.9',
        'Accept': 'application/json, text/html, */*'
    };
}

async function getText(ctx, url) {
    var h = headers();
    try {
        if (ctx && typeof ctx.req === 'function') {
            var res = await ctx.req(url, { method: 'GET', headers: h, timeout: 15000 });
            if (res) {
                if (typeof res.content === 'string') return res.content;
                if (res.content) return String(res.content);
            }
            return '';
        }
    } catch (e) { /* 掉到 fetch 兜底 */ }
    if (typeof fetch === 'function') {
        var r2 = await fetch(url, { headers: h });
        if (r2.status === 200) return await r2.text();
        return '';
    }
    return '';
}

async function getJson(ctx, url) {
    var text = await getText(ctx, url);
    if (!text) return null;
    try {
        var j = JSON.parse(text);
        if (j && j.code === 0 && j.data) return j.data;
        return null;
    } catch (e) {
        return null;
    }
}

// ── 小工具 ─────────────────────────────────────────────
function fmtDur(sec) {
    sec = Number(sec) || 0;
    var h = Math.floor(sec / 3600);
    var m = Math.floor((sec % 3600) / 60);
    var s = sec % 60;
    var p = function (n) { return (n < 10 ? '0' : '') + n; };
    return h > 0 ? h + ':' + p(m) + ':' + p(s) : p(m) + ':' + p(s);
}

function parseIsoDur(iso) {
    if (!iso) return 0;
    var m = /PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?/.exec(iso);
    if (!m) return 0;
    return (Number(m[1]) || 0) * 3600 + (Number(m[2]) || 0) * 60 + (Number(m[3]) || 0);
}

function clean(s) {
    if (!s) return '';
    return String(s).replace(/<[^>]+>/g, '').replace(/&amp;/g, '&').replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&nbsp;/g, ' ').replace(/\s+/g, ' ').trim();
}

function badTitle(title) {
    return /偷拍|厕拍|偷窥|针孔/.test(title || '');
}

// 封面走 images.weserv.nl 代理并缩到指定宽：站上原图在
// imga.yunimg.org / img.qb88.com，单张 45~75KB，手机上 VPN 慢时
// 一页 30 张要很久才刷出来（实测 weserv w=400 只要约 11KB）。
// 相对路径（如 /images/bg/...webp）壳子加载不了，直接丢掉。
function picUrl(u, w) {
    if (!u || String(u).indexOf('http') !== 0) return '';
    var host = String(u).split('://')[1];
    return 'https://images.weserv.nl/?url=' + host + '&w=' + (w || 400);
}

// ── 列表解析 ───────────────────────────────────────────
function parseList(items) {
    var out = [];
    for (var i = 0; i < (items || []).length; i++) {
        var it = items[i];
        if (!it || !it.url) continue;
        if (it.vip_only === 1) continue; // VIP 专享不要
        var title = clean(it.title || '');
        if (!title || badTitle(title)) continue;
        var pic = picUrl(it.cover || it.cover_v || it.cover_fallback || '', 400);
        var dur = fmtDur(it.duration || Math.round((it.video_duration_ms || 0) / 1000));
        var views = (it.views === undefined || it.views === null) ? '' : String(it.views) + '次';
        var remarks = [dur, views].filter(Boolean).join(' · ');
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
function classes() {
    var sorts = [
        ['hot', '首页推荐'], ['latest', '最新上传'],
        ['views', '热门视频'], ['fav', '收藏最多']
    ];
    var cats = [
        ['gouchang', '国产自拍'], ['zm', '中文字幕'], ['dm', '动漫视频'],
        ['om', '欧美自拍'], ['3j', '港台三级'], ['wm', '日本无码'],
        ['ym', '日本有码'], ['rh', '日韩三级'], ['zb', '网红主播'],
        ['bj', '韩国BJ'], ['gm', '国模私拍'], ['hd', '日本高清'],
        ['jvid', 'JVID视频'], ['91porn', '91视频'], ['sm', 'SM重口味'],
        ['sm2', '亞洲SM'], ['cnav', '华语AV'], ['onlyfan', 'OnlyFans'],
        ['fc2-porn', 'FC2視頻'], ['swag', 'SWAG'], ['korea-live', '韩国主播'],
        ['d88b0eb7fb6695a733eaa9bf8beda343', '短视频'],
        ['58ad36b63f0a78230c2aba5ef5aa3c47', '欧美小视频'],
        ['d8e40c9fe93f1ea8eabf80be50d21f0b', '无码短片'],
        ['b9e3c2a70ea261eb3a1265e43fa62127', '日韩自拍'],
        ['cad060f30a4951e086366444cd2d86c6', '印度视频']
    ];
    var list = sorts.map(function (x) { return { type_id: x[0], type_name: x[1] }; });
    for (var i = 0; i < cats.length; i++) {
        list.push({ type_id: 'cat:' + cats[i][0], type_name: cats[i][1] });
    }
    return list;
}

function sortOf(tid) {
    return { hot: 'hot', latest: 'latest', views: 'views', fav: 'fav' }[tid] || 'hot';
}

async function contentList(ctx, params) {
    var q = new URLSearchParams(Object.assign(
        { domain: HOST, content_type: 'video', size: '30' }, params));
    var data = await getJson(ctx, SITE + '/public/content?' + q.toString());
    if (!data) return { list: [], total: 0 };
    return { list: parseList(data.list || []), total: Number(data.total) || 0 };
}

// ── 播放 ───────────────────────────────────────────────
async function playUrl(ctx, token, line) {
    var url = SITE + '/public/play-url?ref=' + encodeURIComponent(token) +
        '&domain=' + encodeURIComponent(HOST);
    if (line) url += '&line=' + line;
    var text = await getText(ctx, url);
    if (!text) return null;
    try {
        return JSON.parse(text);
    } catch (e) {
        return null;
    }
}

// ── 对外接口（export default，drpy3 增强式）──────────────
export default {
    meta: {
        title: '91热爆',
        host: 'https://91rb.com',
        searchable: 2,
        filterable: 1,
        quickSearch: 0
    },

    async init(ctx, ext) {
        try {
            var e = ext;
            if (typeof e === 'string' && e.trim().startsWith('{')) {
                e = JSON.parse(e);
            }
            if (e && typeof e === 'object' && e.site) {
                SITE = String(e.site).replace(/\/+$/, '');
                HOST = SITE.replace(/^https?:\/\//, '').split('/')[0];
            }
        } catch (err) {
            // ext 解析失败就用默认站
        }
    },

    async home(ctx, filter) {
        return { class: classes() };
    },

    async homeVod(ctx) {
        var r = await contentList(ctx, { sort: 'hot', page: '1' });
        return { list: r.list };
    },

    async category(ctx, tid, pg, filter, extend) {
        pg = parseInt(pg) || 1;
        var params;
        if (String(tid).startsWith('cat:')) {
            params = { sort: 'hot', page: String(pg), cat: String(tid).slice(4) };
        } else {
            params = { sort: sortOf(tid), page: String(pg) };
        }
        var r = await contentList(ctx, params);
        var pagecount = r.total > 0 ? Math.ceil(r.total / 30) : 1;
        return { list: r.list, page: pg, pagecount: pagecount, limit: 30, total: r.total };
    },

    async detail(ctx, id, fullId) {
        var raw = String(fullId || id || '');
        var path = raw.startsWith('video:') ? raw.slice(6) : raw;
        var url = SITE + (path.startsWith('/') ? path : '/' + path);
        var html = await getText(ctx, url);
        var title = '';
        var m = /<meta property="og:title" content="([^"]*)"/.exec(html);
        if (m) title = clean(m[1]).replace(/ - 91热爆$/, '');
        if (!title) {
            m = /<title>(.*?)<\/title>/.exec(html);
            if (m) title = clean(m[1]).replace(/ - 91热爆$/, '');
        }
        if (!title) title = path;
        var pic = '';
        var durSec = 0;
        var uploadDate = '';
        m = /<script type="application\/ld\+json">(.*?)<\/script>/s.exec(html);
        if (m) {
            try {
                var ld = JSON.parse(m[1]);
                if (ld) {
                    if (Array.isArray(ld.thumbnailUrl) && ld.thumbnailUrl[0]) pic = ld.thumbnailUrl[0];
                    if (ld.duration) durSec = parseIsoDur(ld.duration);
                    if (ld.uploadDate) uploadDate = String(ld.uploadDate).slice(0, 10);
                }
            } catch (e) { /* 忽略 */ }
        }
        var views = '';
        m = /([\d,]+)\s*次播放/.exec(html);
        if (m) views = m[1].replace(/,/g, '') + '次';
        var dur = durSec ? fmtDur(durSec) : '';
        var remarks = [dur, views].filter(Boolean).join(' · ');
        var content = [uploadDate ? '发布 ' + uploadDate : ''].filter(Boolean).join(' · ');
        var token = '';
        m = /data-play="(\d+)"/.exec(html);
        if (m) token = m[1];
        var playFrom = [];
        var playUrlList = [];
        if (token) {
            playFrom.push('91热爆');
            playUrlList.push('播放$play@@' + token);
        }
        return {
            list: [{
                vod_id: raw || ('video:' + path),
                vod_name: title,
                vod_pic: picUrl(pic, 800),
                type_name: '视频',
                vod_remarks: remarks,
                vod_content: content,
                vod_play_from: playFrom.join('$$$'),
                vod_play_url: playUrlList.join('$$$')
            }]
        };
    },

    async search(ctx, wd, quick, pg) {
        pg = parseInt(pg) || 1;
        wd = (wd || '').trim();
        if (!wd) return { list: [], page: 1, pagecount: 1, limit: 50, total: 0 };
        var q = new URLSearchParams({
            domain: HOST, wd: wd, size: '50', page: String(pg)
        });
        var data = await getJson(ctx, SITE + '/public/search?' + q.toString());
        if (!data) return { list: [], page: 1, pagecount: 1, limit: 50, total: 0 };
        var total = Number(data.total) || 0;
        return {
            list: parseList(data.list || []),
            page: pg,
            pagecount: total > 0 ? Math.ceil(total / 50) : 1,
            limit: 50,
            total: total
        };
    },

    async play(ctx, flag, id, flags) {
        var sid = String(id || '');
        var m = /^play@@(\d+)$/.exec(sid);
        if (!m) return { parse: 0, jx: 0, url: '' };
        var token = m[1];
        var res = await playUrl(ctx, token, '');
        if (res && res.code === 40301) return { parse: 0, jx: 0, url: '' }; // VIP 专享
        if (!res || res.code !== 0 || !res.data || !res.data.play_url) {
            res = await playUrl(ctx, token, 'alt'); // 备用线路重试一次
        }
        if (!res || res.code !== 0 || !res.data || !res.data.play_url) {
            return { parse: 0, jx: 0, url: '' };
        }
        if (res.data.vip_locked) return { parse: 0, jx: 0, url: '' };
        return {
            parse: 0,
            jx: 0,
            url: res.data.play_url,
            header: { 'User-Agent': UA, 'Referer': SITE + '/' }
        };
    }
};
