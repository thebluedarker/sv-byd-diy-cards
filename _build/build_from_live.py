# -*- coding: utf-8 -*-
"""
用印卡机「实时卡库」(AppData/.../cardlist.json) 重建站点数据。
- 卡牌数据：实时库（424 张，含最新新增）
- 图片：沿用 site/images、site/thumbs、site/cardface 已有资源，按源图相对路径(rel)索引复用，不重做裁图
- 无图的卡：images 留空，前端渲染数据占位卡
输出: site/data/cards.json + cards.js
"""
import json, os, re, html, glob, collections, datetime
from opencc import OpenCC

HERE = os.path.dirname(os.path.abspath(__file__))   # site/_build
SITE = os.path.dirname(HERE)                        # site
ROOT = os.path.dirname(SITE)                        # SV-BYD（DIY卡牌介绍 的上级）
DATA = os.path.join(SITE, 'data')
IMGDIR = os.path.join(ROOT, 'DIY卡牌介绍')
LIVE = os.path.expandvars(r'%APPDATA%/Godot/app_userdata/欧丝的印卡机/cardlist.json')

cc = OpenCC('t2s')
def simp(s): return cc.convert(s or '')

def norm(s):
    s = simp(s or '')
    s = re.sub(r'\s+', '', s)
    for ch in ['·', '•', '・', '‧', '．', '.', '　', ' ']:
        s = s.replace(ch, '')
    return s

def img_key(base):
    s = base.strip()
    s = re.sub(r'[vV]er[\s]*[\d.]+', '', s, flags=re.I)
    s = re.sub(r'[（(].*?[）)]', '', s)
    s = re.sub(r'\d+([.]\d+)?$', '', s)
    return norm(s)

# ---------- BBCode -> HTML ----------
SPLIT_MARK = '\uE100'      # 印卡机「效果分隔线」(res://img/effect/detail_spit.png) 的占位标记

# 排版用的空格一律去掉（印卡机作者靠空格/全角空格对齐，不是正文的一部分）；
# 只有「汉字 ↔ 数字/字母」之间保留一个空格（「吟唱 8」「费用 1」读起来更清楚）。
_CJK = r'\u4e00-\u9fff'
_PUNCT = r'，。、；：！？（）「」『』【】…—·'
def squeeze_seg(p):
    p = re.sub(r'[ \t\u3000\u00a0]+', ' ', p)
    p = re.sub(r'(?<=[%s]) (?=[%s])' % (_CJK, _CJK), '', p)
    p = re.sub(r' (?=[%s])' % _PUNCT, '', p)
    p = re.sub(r'(?<=[%s]) ' % _PUNCT, '', p)
    p = re.sub(r'(?<=[（「『【]) ', '', p)
    p = re.sub(r' (?=[））」』】])', '', p)
    return p

_TAG = re.compile(r'(<[^>]+>)')
_PH = re.compile('\uE200(\\d+)\uE201')

def squeeze_html(s):
    """把标签换成占位符后整体处理空格，避免跨标签的空格被漏掉（「这张 卡牌」）"""
    tags = []
    def keep(m):
        tags.append(m.group(0))
        return '\uE200%d\uE201' % (len(tags) - 1)
    s = re.sub(r'<[^>]+>', keep, s)
    s = re.sub(r' *(\uE200\d+\uE201) *', r'\1', s)     # 标签两侧不留空格
    s = squeeze_seg(s)
    return _PH.sub(lambda m: tags[int(m.group(1))], s)

_HEAD = re.compile(r'^(?:【|〔|[·・•]|（|\()')      # 条目开头：关键词、列表项
# 整行只有一对【关键词】（可能带 _5 这类计数），Tags 已换成占位符，先剥掉再判断
_KW_LINE = re.compile(r'^【[^】]{1,12}】$')
def _kw_only(line):
    return bool(_KW_LINE.match(re.sub(r'<[^>]+>', '', _PH.sub('', line)).strip()))

def unwrap(s):
    """印卡机的文本框会按宽度硬折行，把折行接回去（条目开头与分隔线除外）"""
    lines = s.split('\n')
    out = []
    for ln in lines:
        t = ln.strip()
        keep = (not out or not t or SPLIT_MARK in t or _HEAD.match(t)
                or _kw_only(out[-1])
                or re.search(r'[。！？；：」』）]$', out[-1]) or re.search(r'[。！？；：」』）]$', out[-1].replace('<br>', '')))
        if keep:
            out.append(ln if not t or SPLIT_MARK in t else t)
        else:
            out[-1] = out[-1].rstrip() + t
    return '\n'.join(out)

_TAGRE = re.compile(r'<(/?)(span|strong|em|u)(?:\s[^>]*)?>', re.I)
def balance_tags(s):
    """白色 [color] 的开标签被丢弃后会留下孤立的 </span>；它夹在「】」后面还会让前端
    误判这一行没结束（于是把下一行接上来，如「【吟唱 1】」吞掉后面的【谢幕曲】）。
    这里按栈配平：多余的闭标签去掉，没闭合的补上。"""
    stack, drop = [], []
    for m in _TAGRE.finditer(s):
        name = m.group(2).lower()
        if m.group(1):
            if stack and stack[-1] == name:
                stack.pop()
            else:
                drop.append((m.start(), m.end()))
        else:
            stack.append(name)
    for a, b in sorted(drop, reverse=True):
        s = s[:a] + s[b:]
    if stack:
        s = s + ''.join('</%s>' % t for t in reversed(stack))
    return s

def tidy(s):
    """整理印卡机文本：连续分隔线合并、空行当作分隔线、清掉排版空格与落单闭合标签"""
    if not s:
        return ''
    s = re.sub(r'(?:\s*' + SPLIT_MARK + r'\s*)+', '\n' + SPLIT_MARK + '\n', s)
    s = re.sub(r'\n[ \t\u3000]*\n+', '\n', s)            # 空行只是排版留白，不是分隔线
    s = squeeze_html(s)
    s = unwrap(s)
    s = re.sub(r'\n{2,}', '\n', s)
    s = re.sub(r'\.{2,}', '', s)            # 旧稿遗留的「..」断句符
    s = re.sub(r'。\s*。', '。', s)          # 旧稿里「消失。。」这类重复句号
    s = re.sub(r'\n' + SPLIT_MARK + r'\n+', '\n' + SPLIT_MARK + '\n', s)
    s = re.sub(r'^\s*' + SPLIT_MARK + r'\s*', '', s)
    s = re.sub(r'\s*' + SPLIT_MARK + r'\s*$', '', s)
    s = re.sub(r'(?:</span>|</strong>|</em>|</u>)+\s*$', '', s.strip())  # 白色开标签被丢弃后残留的闭标签
    return balance_tags(s.strip())

def bbcode_to_html(text):
    if not text or not text.strip():
        return ''
    s = html.escape(text)
    # [font size=1] 是作者撑版式用的隐形占位（1px 字，印在卡面上看不见），内容通常是
    # 一串 a 之类的填充字符。站内按正文渲染会变成看得见的乱码，整段连内容一起丢掉。
    s = re.sub(r'\[font[^\]]*size\s*=\s*1\b[^\]]*\].*?\[/font\]', '', s, flags=re.I | re.S)
    s = re.sub(r'\[font[^\]]*\]', '', s, flags=re.I)
    s = re.sub(r'\[/font\]', '', s, flags=re.I)
    # 印卡机用自己的分隔线图片切段，这里要保留成标记，不能当普通插图删掉。
    # 同一张 detail_spit.png 有两种用法：宽度拉满（2350/无尺寸，原生宽度）= 真分隔线；
    # width=1~2 = 作者拿来撑行距的隐形占位，只是排版留白，绝不能当分隔线。
    # 另外有的稿子里图片路径被导出成了字面量 SPLIT（[img width=2380]SPLIT[/img]），同一个意思，一并认。
    def _spit(m):
        attrs = m.group(1) or ''
        w = re.search(r'width\s*=\s*(\d+)', attrs, flags=re.I)
        if w and int(w.group(1)) < 100:
            return '\n'                       # 隐形占位：留一个换行，交给 unwrap 决定是否接回去
        return '\n' + SPLIT_MARK + '\n'       # 真分隔线
    s = re.sub(r'\[img([^\]]*)\]\s*(?:res://img/effect/detail_spit\.png|SPLIT)\s*\[/img\]',
               _spit, s, flags=re.I)
    s = re.sub(r'\[img[^\]]*\][^\[]*\[/img\]', '', s, flags=re.I)
    s = re.sub(r'\[/?img[^\]]*\]', '', s, flags=re.I)
    def color_open(m):
        c = m.group(1).strip().lstrip('#')
        try:
            r, g, b = int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)
            if min(r, g, b) > 190:
                return ''
            return f'<span style="color:#{c}">'
        except Exception:
            return ''
    s = re.sub(r'\[color=([^\]]+)\]', color_open, s, flags=re.I)
    s = re.sub(r'\[/color\]', '</span>', s, flags=re.I)
    s = re.sub(r'\[b\]', '<strong>', s, flags=re.I); s = re.sub(r'\[/b\]', '</strong>', s, flags=re.I)
    s = re.sub(r'\[i\]', '<em>', s, flags=re.I); s = re.sub(r'\[/i\]', '</em>', s, flags=re.I)
    s = re.sub(r'\[u\]', '<u>', s, flags=re.I); s = re.sub(r'\[/u\]', '</u>', s, flags=re.I)
    s = re.sub(r'\[/?[a-z]+(?:=[^\]]*)?\]', '', s, flags=re.I)
    s = s.replace('\r\n', '\n').replace('\r', '\n')
    return tidy(s)

CLASS_MAP = {0: '精灵', 1: '皇家护卫', 2: '巫师', 3: '龙族', 4: '梦魇', 5: '主教', 6: '超越者', 7: '中立'}
RARE_MAP = {0: '铜', 1: '银', 2: '金', 3: '虹'}
TYPE_MAP = {0: '随从', 1: '法术', 2: '护符'}

def num(v, default=-1):
    try:
        return int(float(v))
    except Exception:
        return default

# ---------- 1. 已有图片资源清单：rel -> asset ----------
MANIFEST = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'rel_assets.json')
VERSION_TEXT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'version_text.json')
VERSION_TEXT = json.load(open(VERSION_TEXT_FILE, encoding='utf-8')) if os.path.exists(VERSION_TEXT_FILE) else {}
# 每一版卡图的日期：默认取源 png 的保存时间。18 张多版本卡逐张核对过——卡库里记住的日期
# 都等于最新那张图的 mtime，所以 mtime 可以当「这一稿什么时候画的」用。
# 极少数图被重存过导致 mtime 失真的，在 version_date.json 里按卡名 + 源图 rel 钉死。
VERSION_DATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'version_date.json')
VERSION_DATE = json.load(open(VERSION_DATE_FILE, encoding='utf-8')) if os.path.exists(VERSION_DATE_FILE) else {}
# 源数据里个别卡面字段（如费用）没跟着改版更新，用卡图核对后在这里覆盖，避免每次都手改 json
CARD_OVERRIDE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'card_override.json')
CARD_OVERRIDE = json.load(open(CARD_OVERRIDE_FILE, encoding='utf-8')) if os.path.exists(CARD_OVERRIDE_FILE) else {}

# 上一次构建的快照：用来发现「新稿覆盖旧稿」的情况——同一张卡重新出了卡图、效果文本也跟着改了，
# 旧稿就只剩站点里这一份 json 了。命中就把旧文本存成「上一版」，详情页给一个文本切换按钮。
OLD_CARDS = {}
_prev_json = os.path.join(DATA, 'cards.json')
if os.path.exists(_prev_json):
    try:
        for _pc in json.load(open(_prev_json, encoding='utf-8')).get('cards', []):
            OLD_CARDS[_pc.get('name')] = _pc
    except Exception:
        OLD_CARDS = {}
AUTO_ALT = []

# 「一个卡组共用同一个信仰」的体系：整组卡共用同一个信仰，但信仰仍然按卡面原文显示在每张卡
# 自己的信仰面板里（不额外造一张「信仰卡」，也不把它算成附属卡牌）。
# 这里只记信仰本名（卡面上印的那个名字），详情页据此标注「信仰：汝命当绝」并给出
# 「查看拥有此信仰的其他卡牌」。键是卡图所在的最后一级文件夹名。
SHARED_FAITH = {
    '咒死体系': '汝命当绝',
    '日月信仰': '日与月',
}
# 这两个大类只是归档用的，不再往下分小系列（联动按作品、普通组件按复刻来源，没有“体系”含义）
NO_SUB_SERIES = {'“联动”', '普通组件'}
# 卡牌 id 一旦分配就固定下来（详情深链接 ?card=cXXX 靠它）。按位置编号时，插卡/删卡会让后面所有 id 平移，
# 旧链接就指到别的卡上；所以用一份持久映射：新卡取当前最大号 +1，删掉的号留空不再复用给别的卡。
IDMAP_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'id_map.json')
IDMAP = json.load(open(IDMAP_FILE, encoding='utf-8')) if os.path.exists(IDMAP_FILE) else {}
if os.path.exists(MANIFEST):
    asset = json.load(open(MANIFEST, encoding='utf-8'))
else:
    old = json.load(open(os.path.join(DATA, 'cards.bak.json'), encoding='utf-8'))['cards']
    asset = {}
    for c in old:
        for im in c.get('images', []):
            rel = im.get('rel')
            if rel and rel not in asset:
                asset[rel] = {'img': im.get('img'), 'thumb': im.get('thumb'),
                              'face': im.get('face'), 'label': im.get('label')}
print('已索引图片资源:', len(asset))

# ---------- 2. 原图文件信息（按文件名建立两级索引） ----------
def bare(s):
    s = simp(s or '')
    return re.sub(r'[^\u4e00-\u9fa5A-Za-z0-9]', '', s).lower()

files = {}
for p in glob.glob(os.path.join(IMGDIR, '**', '*'), recursive=True):
    if os.path.isfile(p) and p.lower().endswith(('.png', '.jpg', '.jpeg', '.webp')):
        rel = os.path.relpath(p, IMGDIR).replace('\\', '/')
        base = os.path.splitext(os.path.basename(p))[0]
        files[rel] = {'rel': rel, 'base': base, 'mtime': os.path.getmtime(p),
                      'nkey': img_key(base), 'bkey': bare(base)}

by_norm, by_bare = collections.defaultdict(list), collections.defaultdict(list)
for it in files.values():
    by_norm[it['nkey']].append(it)
    by_bare[it['bkey']].append(it)
print('原图文件:', len(files))

def _ds(s):
    """'2025-11-03' -> timestamp；认不出来返回 None"""
    try:
        return datetime.datetime.strptime((s or '').strip()[:10], '%Y-%m-%d').timestamp()
    except ValueError:
        return None

def vdate(name, rel):
    """这一版卡图的成稿日期：先看 version_date.json 的人工值，再退回源图 mtime"""
    d = (VERSION_DATE.get(name) or {}).get(rel)
    if d:
        return d
    it = files.get(rel)
    if not it:
        return ''
    return datetime.datetime.fromtimestamp(it['mtime']).strftime('%Y-%m-%d')

def tokens(s):
    return [t for t in re.split(r'[·・]', s or '') if t]

# ---------- 3. 读实时卡库，按名称去重 ----------
raw = json.load(open(LIVE, encoding='utf-8'))['card_list']
print('实时库卡数:', len(raw))

uniq = []
seen = set()
DUPS = collections.defaultdict(list)   # key -> 同名的其它 json 记录（作者把旧稿另存成了一条卡）
for c in raw:
    name = (c.get('cardName') or '').strip()
    key = norm(name)
    if not key:
        continue
    if key in seen:
        DUPS[key].append(c)
        continue
    seen.add(key)
    uniq.append((c, name, key))
print('去重后卡数:', len(uniq), '| 同名多条:', sum(len(v) for v in DUPS.values()))

# ---------- 4. 分轮匹配（精确优先，避免互相抢图） ----------
used_rel = set()
match = {}            # key -> [rel...]
match_tier = {}       # key -> 命中层级（供核对）

def take(ck, rels, tier):
    rels = [r for r in rels if r not in used_rel]
    if not rels:
        return False
    for r in rels:
        used_rel.add(r)
    match[ck] = rels
    match_tier[ck] = tier
    return True

# 第0轮：人工核对过的对应（文件名与卡名不一致；已用 OCR 读图内标题 + 效果文字逐张确认）
MANUAL_IMG = {
    '百巧惎': ['族钟会.png'],
    '自我的路标': ['体系与关键字/连结体系/心中的路标.png'],
    '倒转的《厄运之轮》': ['命运之轮.png'],
    '唤灵人偶': ['“联动”/黑魂和老头环/复仇者.png'],
    '抵达彼端的绘者': ['体系与关键字/成全的代价体系/触及彼端的绘者.png'],
    # 卡名带书名号，文件名是简称；两稿都要收（ver1 是新版、始终的愚者 是旧版）
    '始终的《愚者》·琳库鲁': ['始终的愚者ver1.png', '始终的愚者.png'],
    # 旧稿文件名带副标题（葛尔黛），精确名对不上；这张只改过描述、卡图沿用这一张
    '被诞生的渴求': ['“联动”/鸣潮/被诞生的渴求（葛尔黛）.png'],
}
for c, name, key in uniq:
    if name in MANUAL_IMG:
        take(key, [r for r in MANUAL_IMG[name] if r in files], 'manual')

# 第1轮：归一化名完全相同（含 ver 变体，保证同一张卡的多版本都归到它）
# 人工指定过的不再覆盖：卡名归一化会把「（副标题）」「verX」都算同族，会把不该收的稿一起抢进来
for c, name, key in uniq:
    if key in match:
        continue
    take(key, [x['rel'] for x in by_norm.get(key, [])], 'exact')

# 第2轮：去掉全部标点后相同
for c, name, key in uniq:
    if key in match:
        continue
    take(key, [x['rel'] for x in by_bare.get(bare(name), [])], 'bare')

# 第2.5轮：卡名尾部带 ver0/ver1 的，按去掉版本号再比一次
for c, name, key in uniq:
    if key in match:
        continue
    stem = re.sub(r'[vV]er[\s]*[\d.]+$', '', name).strip()
    if stem and bare(stem) != bare(name):
        take(key, [x['rel'] for x in by_bare.get(bare(stem), [])], 'bare-ver')

# 第3轮：词元匹配（图片名 布菈·血罪 -> 卡名 血罪少女·布菈；图片名 睦 -> 卡名 多首的怪物·睦）
for c, name, key in uniq:
    if key in match:
        continue
    ct = tokens(name)
    cand = []
    for it in files.values():
        if it['rel'] in used_rel:
            continue
        it_t = tokens(re.sub(r'[vV]er[\s]*[\d.]+$', '', it['base']))
        if not it_t:
            continue
        if all(any(t == cs or (len(t) >= 2 and t in cs) for cs in ct) for t in it_t):
            cand.append(it['rel'])
    take(key, cand, 'token')

# 第3.5轮：文件名 = 卡名 + 说明后缀（如 桑杨沙BYD描述）
SUFFIX_HINT = ('byd', '描述', '临时', '卡图', 'ver')
for c, name, key in uniq:
    if key in match:
        continue
    bk = bare(name)
    cand = []
    for it in files.values():
        if it['rel'] in used_rel:
            continue
        fb = bare(re.sub(r'[vV]er[\s]*[\d.]+$', '', it['base']))
        if fb.startswith(bk) and 0 < len(fb) - len(bk) <= 8:
            rest = fb[len(bk):]
            if any(h in rest for h in SUFFIX_HINT) or any(ch.isdigit() for ch in rest):
                cand.append(it['rel'])
    take(key, cand, 'prefix')

# 第4轮：相似度（错别字/改名，如 觉迷瞑照 vs 觉迷暝照），要求唯一最优
import difflib
for c, name, key in uniq:
    if key in match:
        continue
    bk = bare(name)
    scored = []
    for it in files.values():
        if it['rel'] in used_rel:
            continue
        r = difflib.SequenceMatcher(None, bk, it['bkey']).ratio()
        if r >= 0.72:
            scored.append((r, it['rel']))
    if not scored:
        continue
    scored.sort(key=lambda x: -x[0])
    best = scored[0][0]
    top = [rel for r, rel in scored if best - r < 0.02]
    if len(top) == 1:
        take(key, top, 'fuzzy')

print('\n--- 非精确匹配（需人工核对）---')
for c, name, key in uniq:
    t = match_tier.get(key)
    if t and t != 'exact':
        print('  [%s] %s  <-  %s' % (t, name, ', '.join(match[key])))

# ---------- 4.5 追加「旧版/额外版本」卡图（文件名为旧名或带版本号，靠 OCR 读图内标题核对过） ----------
EXTRA_VERSIONS = {
    '觉迷暝照': ['体系与关键字/异费体系/觉迷瞑照ver2.5.png',
                 '体系与关键字/异费体系/觉迷瞑照ver2.png'],
    '龙骑士·艾拉': ['普通组件/龙骑士·艾拉v1.5.png'],
    '太阳之枪·璐': ['未完成品/信仰相关/日月信仰/太阳之枪·璐v2.png'],
    '黑夜野兽·格拉迪乌斯': ['“联动”/黑魂和老头环/黑夜君临/黑夜野兽.jpg'],
}
for c, name, key in uniq:
    for r in EXTRA_VERSIONS.get(name, []):
        if r in files and r not in used_rel:
            match.setdefault(key, []).append(r)
            used_rel.add(r)
            print('  [extra] %s  <-  %s' % (name, r))

# ---------- 5. 生成卡牌数据 ----------
DROP_VER = []      # （卡名, [(asset, 原因)])  删掉的旧版卡图

# 效果文本里用『』括起来的是「附属卡牌」：召唤出来的 token、纹章、信仰等。
# 印卡机 json 没有 token 字段，只能从文本引用里认；引用的名字在卡库里存在就是普通卡，不存在就是附属卡牌。
def ref_norm(s):
    return re.sub(r'[\s\u00b7\u2022\u2027\u30fb]', '', s or '')

def ref_kind(n):
    if n.startswith('纹章：') or n.startswith('纹章:'):
        return 'crest'
    if n.startswith('信仰：') or n.startswith('信仰:'):
        return 'faith'
    if n.startswith('激奏'):
        return 'accel'
    if n.startswith('结晶'):
        return 'crystal'
    return 'token'

# 影之诗的关键词（【突进】【吟唱_2】这类），不是卡名，识别卡名引用时要跳过
KW = set('''入场曲 谢幕曲 突进 进化时 守护 屏障 启动 模式 疾驰 吟唱 交战时 超进化时 伪装 潜行 灵气 毁灭
攻击时 瞬念召唤 威慑 连结 虹吸 连击 唤灵 爆能强化 融合 亡者召还 欲望 回溯 魔力增幅时 共生 献祭 葬送
激奏 土之秘术 咏唱 觉醒 渴望 诅咒 必杀 吸血 流放'''.split())

def is_kw(n):
    return re.split(r'[_＿]', n)[0].strip() in KW

def refs_of(htmls, own=''):
    txt = ' '.join(re.sub(r'<[^>]+>', ' ', h or '') for h in htmls)
    own_n = ref_norm(own)
    out, seen = [], set()
    # 『卡名』 是标准写法；印卡机里也有人图省事用【卡名】（和关键词混在一起，靠白名单区分）
    for m in re.finditer(r'『([^』]{1,24})』|【([^】]{1,24})】', txt):
        n = (m.group(1) or m.group(2) or '').strip()
        if not n or n in seen:
            continue
        if m.group(2) and is_kw(n):
            continue
        if ref_norm(n) == own_n:      # 效果里提到自己（「『XX』离场时…」），不是附属卡
            continue
        if n in ('纹章', '信仰', '激奏', '结晶', '随从', '护符', '法术'):
            continue
        seen.add(n)
        out.append(n)
    return out

# 印卡机每个效果框都有独立的显示开关，只有开启的框才会印到卡面上；
# 关掉的框常常是旧版残留文本（作者改稿后没删），显示出来就会重复。—— d1 老数据无该字段，视为开启。
def box_of(cd, field):
    on = cd.get(field + '_check')
    ok = (on is not False) if field == 'd1' else (on is True)
    return bbcode_to_html(cd.get(field + '_edit')) if ok else ''

def slots_of(cd):
    return {'effect': box_of(cd, 'd1'), 'effect2': box_of(cd, 'd2'), 'effect3': box_of(cd, 'd3'),
            'crest': box_of(cd, 'cre'), 'evolve': box_of(cd, 'ev'), 'super': box_of(cd, 'super')}

# 按卡名索引源条目，供 card_override 的 merge 取「同一张卡的早期稿」的文本
SRC_BY_NAME = {ref_norm((x.get('cardName') or '').strip()): x for x in raw}

cards = []
for c, name, key in uniq:
    _ov = CARD_OVERRIDE.get(name, {})
    if _ov.get('skip'):
        print('  [skip] %s（已并进其它卡，不再单独成卡）' % name)
        continue
    # 作者给卡改过名、但 json 里还是旧名：站内按新名显示，旧名照样能搜到。
    # key 仍用旧名，所以 id 不变，旧的深链接不会失效。
    _old_name = name
    if _ov.get('rename'):
        name = _ov['rename']
        print('  [rename] %s → %s' % (_old_name, name))
    imgs = [files[r] for r in match.get(key, []) if r in files]
    imgs.sort(key=lambda x: -x['mtime'])  # 最新版本在前
    assets = []
    for it in imgs:
        a = asset.get(it['rel'])
        if not a:
            continue
        assets.append({'img': a['img'], 'thumb': a['thumb'], 'face': a.get('face') or a['thumb'],
                       'label': a['label'] or it['base'], 'rel': it['rel'],
                       'date': vdate(name, it['rel'])})
    # 作者同一张卡留了好几稿卡图（ver0/ver1/联动），但只想展示其中两版：override 里点名剔除
    _drop = _ov.get('dropRels') or []
    if _drop:
        assets = [a for a in assets if a['rel'] not in _drop]

    # 同名多条（作者把同一张卡的旧稿另存成了一条 json 记录）：卡面时间和哪一稿记的日期最接近，
    # 哪一稿就是卡面上印的正文；其余各带自己的日期，收成可切换的旧版/新版。
    # 已经用 prev / merge / version_text 手工排过版的卡不参与，免得打乱人工核对结果。
    _dups = DUPS.get(key) or []
    _dup_alts = []
    if _dups and not (_ov.get('prev') or _ov.get('merge') or _ov.get('keepAllVersions')
                      or VERSION_TEXT.get(name)):
        _imgt = max([it['mtime'] for it in imgs] or [0])
        _cands = [c] + list(_dups)
        if _ov.get('preferEntry'):
            _cands.sort(key=lambda x: 0 if (x.get('date_string') or '').strip() == _ov['preferEntry'] else 1)
        else:
            _cands.sort(key=lambda x: abs((_ds(x.get('date_string')) or _imgt) - _imgt) if _imgt else 0)
        _prim = _cands[0]
        _dup_alts = [x for x in _cands[1:] if x is not _prim]
        if _prim is not c:
            print('  [同名多条] %s：正文取 %s 那一条（卡面 %s）'
                  % (name, (_prim.get('date_string') or '').strip(),
                     datetime.datetime.fromtimestamp(_imgt).strftime('%Y-%m-%d') if _imgt else '无图'))
            c = _prim

    rel0 = assets[0]['rel'] if assets else ''
    series = rel0.split('/')[0] if '/' in rel0 else '—'
    # 小系列 = 卡图所在文件夹的最后一级（「体系与关键字/AAA关键字/诅咒」→「诅咒」）。
    # 目录只是分组用的（AAA关键字、AAA朴素体系、信仰相关），不单独算系列。
    _dirs = rel0.split('/')[:-1]
    sub_series = _dirs[-1] if len(_dirs) >= 2 else None
    if series in NO_SUB_SERIES:
        sub_series = None

    # 同一张卡的不同稿，作者有时会单独存成一条卡（卡名带 ver0 之类，还自带一份文本）。
    # card_override.json 的 merge 把这些稿并回主卡的某张旧版卡图上：文本取那条稿里开启的槽，卡图按 rel 指定。
    for m in _ov.get('merge') or []:
        src = SRC_BY_NAME.get(ref_norm(m.get('from') or ''))
        tgt = next((a for a in assets if a['rel'] == m.get('rel')), None)
        if not src or not tgt:
            print('  [merge 未生效] %s <- %s' % (name, m))
            continue
        e = slots_of(src)
        if m.get('cost') is not None:
            e['cost'] = m['cost']
        if m.get('label'):
            tgt['label'] = m['label']
        tgt['eff'] = e
        print('  [merge] %s <- %s  → %s' % (name, m.get('from'), tgt['label']))

    # 印卡机每个效果框都有独立的显示开关，只有开启的框才会印到卡面上；
    # 关掉的框常常是旧版残留文本（作者改稿后没删），显示出来就会重复。—— d1 老数据无该字段，视为开启。
    def box(field):
        return box_of(c, field)

    # 卡面页脚的注释（diy 字段）就是作者标的身份：
    #   普通卡     「※卡牌能力为DIY内容。」
    #   附属卡牌   「※本卡牌为附属卡牌。」+ 上面那句
    #   衍生卡牌   「※本卡牌为衍生卡牌。」+ 上面那句
    # 这是库里唯一可靠的 token 标记，不用再靠文本引用去猜。
    diy_note = c.get('diy') or ''
    sub_label = ('附属卡牌' if '本卡牌为附属卡牌' in diy_note
                 else '衍生卡牌' if '本卡牌为衍生卡牌' in diy_note else '')

    effect = box('d1')       # 主效果
    effect2 = box('d2')      # 第二效果框（激奏/结晶/信仰等附加效果常放这里）
    effect3 = box('d3')      # 第三效果框（少数卡用，比如永恒牢笼的【启动】写在第三个框）
    crest = box('cre')       # 纹章
    evolve = box('ev')       # 进化
    sup = box('super')       # 超进化

    # 有的卡把「旧版文本」留在别的槽里存档（比如 你与我：d1 是初版、d2 是当前版），
    # 两个槽都开着就会被当成两段效果平铺。card_override.json 里用 use 指定真正属于当前版的槽。
    _use = _ov.get('use')
    if _use:
        _vals = {'d1': effect, 'd2': effect2, 'd3': effect3}
        _pick = [_vals.get(k) or '' for k in _use]
        effect = _pick[0] if len(_pick) > 0 else ''
        effect2 = _pick[1] if len(_pick) > 1 else ''
        effect3 = _pick[2] if len(_pick) > 2 else ''

    # 老卡图印的可能是旧版文本：按 align_versions.py 人工核对的表，给每个版本挂自己的文本
    for a in assets:
        vt = VERSION_TEXT.get(name, {}).get(a['rel'])
        if not vt:
            continue
        a['eff'] = {
            'effect': bbcode_to_html(vt.get('d1')),
            'effect2': bbcode_to_html(vt.get('d2')),
            'effect3': bbcode_to_html(vt.get('d3')),
            'evolve': bbcode_to_html(vt.get('ev')),
            'super': bbcode_to_html(vt.get('super')),
            'crest': bbcode_to_html(vt.get('cre')),
        }
        if vt.get('cost') is not None:      # 版本之间费用改过（如 你与我 2→1），卡图版本带自己的费用
            a['eff']['cost'] = vt['cost']
        for _k in ('attack', 'defence'):    # 攻防也会跟着改版（如 不为己身的魔女 0/8 → 0/4 → 4/4）
            if vt.get(_k) is not None:
                a['eff'][_k] = str(vt[_k])

    # 每个旧版卡图引用到的衍生物按它自己那版文本算（改版时删掉的 token 不该在新版的「附属卡牌」里出现）
    for a in assets:
        e = a.get('eff')
        if not e:
            continue
        e['refs'] = [{'n': n, 'k': ref_kind(n)}
                     for n in refs_of([e.get(k) or '' for k in
                                       ('effect', 'effect2', 'effect3', 'crest', 'evolve', 'super')], name)]

    # 实时库正文落后于卡面时（作者改了卡、库里的字段没跟上），用 override 的 text 改正文。
    # 只写要改的字段，其余保持库里的值；写法跟 version_text 一样用 BBCode。
    # 必须放在版本去重之前：「新旧版是否同文」要比的是卡面这一版真正的正文。
    _ov_txt = _ov.get('text') or {}
    if _ov_txt:
        _v = {'effect': effect, 'effect2': effect2, 'effect3': effect3,
              'evolve': evolve, 'super': sup, 'crest': crest}
        for _k, _val in _ov_txt.items():
            if _k in _v and _val is not None:
                _v[_k] = bbcode_to_html(_val)
        effect, effect2, effect3 = _v['effect'], _v['effect2'], _v['effect3']
        evolve, sup, crest = _v['evolve'], _v['super'], _v['crest']
        print('  [text] %s：正文按卡面覆盖（%s）'
              % (name, ' / '.join(k for k in _ov_txt if k in _v)))

    # 旧卡图如果读不出它自己那版的效果，留着就只能顶着「最新版」的文字显示，等于张冠李戴。
    # 这种版本直接删掉，只留最新一张 + 真正有自己文本（且确实不同）的旧版。
    cur_fields = {'effect': effect, 'effect2': effect2, 'effect3': effect3,
                  'evolve': evolve, 'super': sup, 'crest': crest}

    def vnum(a):
        m = re.search(r'[vV]er\s*([\d.]+)|[vV](\d+(?:\.\d+)?)', a['label'] or '')
        if not m:
            return 0.0
        try:
            return float((m.group(1) or m.group(2)).rstrip('.'))
        except ValueError:
            return 0.0

    # 排序：文本跟当前启用一致的（没有单独 eff）那张就是最新图，排第一；
    # 其余按版本号从大到小，没写版本号的（初版）垫底。文件 mtime 不可靠，作者改图后会重存。
    assets.sort(key=lambda a: (1 if a.get('eff') else 0, -vnum(a)))

    # 作者点名要保留全部版本（比如想让人看整条改版过程）的卡：同文也不删
    if len(assets) > 1 and not _ov.get('keepAllVersions'):
        keep, dropped = [assets[0]], []
        first = assets[0]
        seen_txt = [first['eff']] if first.get('eff') else [cur_fields]
        for a in assets[1:]:
            e = a.get('eff')
            if not e:
                dropped.append((a, '同文（与当前启用一致）'))
                continue
            if any(all((e.get(k) or '') == (s.get(k) or '') for k in cur_fields) for s in seen_txt):
                dropped.append((a, '同文'))     # 跟当前启用文本、或跟另一张旧版完全一样，切过去看不出区别
                continue
            keep.append(a)
            seen_txt.append(e)
        if dropped:
            DROP_VER.append((name, dropped))
            assets = keep

    # ---------- 版本取舍 ----------
    # 复数版本里作者觉得旧版更好的：旧稿当「当前版」（默认展示、也是对比基准），
    # 实时库那版收成「其他版本1」，更多版本依次叫 其他版本2 / 其他版本3…
    # 卡图始终只有当前这一张，不造假版本图。
    _tf = ('effect', 'effect2', 'effect3', 'evolve', 'super', 'crest')
    others = []

    def _snap(src, conv=False):
        def one(k):
            v = src.get(k)
            if v is None:
                return None
            return bbcode_to_html(v) if conv else v
        return {k: one(k) for k in _tf}

    _cur = {'effect': effect, 'effect2': effect2, 'effect3': effect3,
            'evolve': evolve, 'super': sup, 'crest': crest}

    _prev_list = list(_ov.get('prev') or [])
    if _prev_list:
        others.append({'label': '其他版本1', 'date': _prev_list[0].get('date') or '',
                       'text': dict(_cur)})
        _t0 = _prev_list[0].get('text') or {}
        for k in _tf:
            if _t0.get(k) is not None:
                _cur[k] = bbcode_to_html(_t0.get(k))
        for _i, _pv in enumerate(_prev_list[1:], start=2):
            _pt = _snap(_pv.get('text') or {}, conv=True)
            others.append({'label': '其他版本%d' % _i, 'date': _pv.get('date') or '',
                           'text': {k: (_pt.get(k) if _pt.get(k) is not None else _cur.get(k))
                                    for k in _tf}})
        effect, effect2, effect3 = _cur['effect'], _cur['effect2'], _cur['effect3']
        evolve, sup, crest = _cur['evolve'], _cur['super'], _cur['crest']
    else:
        # 卡图换了、文本也变了 = 新稿覆盖旧稿：旧稿当当前版，新稿收成「其他版本1」
        # 正文已经用 override text 人工定稿的卡不参与（否则会被上一次构建的结果顶回去）
        _oc = OLD_CARDS.get(name)
        if _oc and not _ov_txt:
            _new = dict(_cur)
            if any((_oc.get(k) or '') != (_new.get(k) or '') for k in _tf):
                _oimg = ((_oc.get('images') or [{}])[0] or {}).get('img') or ''
                _nimg = ((assets or [{}])[0] or {}).get('img') or ''
                if _oimg and _oimg != _nimg and os.path.exists(os.path.join(SITE, _oimg)):
                    others.append({'label': '其他版本1', 'date': _oc.get('date') or '',
                                   'text': {k: (_new.get(k) or '') for k in _tf}})
                    _cur = {k: (_oc.get(k) or '') for k in _tf}
                    effect, effect2, effect3 = _cur['effect'], _cur['effect2'], _cur['effect3']
                    evolve, sup, crest = _cur['evolve'], _cur['super'], _cur['crest']
                    AUTO_ALT.append(name)

    # 同名多条里没被选中当正文的那几稿：文本跟已收录的版本不重复才收，各带自己的日期。
    for _x in _dup_alts:
        _xt = slots_of(_x)
        if all((_xt.get(k) or '') == (_cur.get(k) or '') for k in _tf):
            continue
        if any(all((_xt.get(k) or '') == (o['text'].get(k) or '') for k in _tf) for o in others):
            continue
        others.append({'label': '其他版本%d' % (len(others) + 1),
                       'date': (_x.get('date_string') or '').strip(), 'text': _xt})

    # 激奏 / 结晶 / 启动 的费用在印卡机里是图标（crest_1_img = cost_N.png），文本里没有数字。
    # 站上照卡面的样子把数值放到标题旁（「激奏 0」），所以这里单独取出来。
    _icon = os.path.basename(str(c.get('crest_1_img') or ''))
    _m = re.match(r'cost_(\d+)\.png$', _icon, re.I)
    _cre_plain = re.sub(r'<[^>]+>', '', crest or '')
    sub_cost = (int(_m.group(1)) if _m and any(k in _cre_plain for k in ('激奏', '结晶', '启动'))
                else None)

    card = {
        'id': 'c%d' % num(str(c.get('id', '')), 0),
        'name': name,
        'key': key,
        'cls': CLASS_MAP.get(num(c.get('cardClass')), '未知'),
        'cost': _ov.get('cost', num(c.get('cardCost'), 0)),
        'rare': RARE_MAP.get(num(c.get('cardRare')), '未知'),
        'type': TYPE_MAP.get(num(c.get('cardType')), '未知'),
        'trait': (c.get('cardTrait') or '').strip().strip('—-'),
        'attack': _ov.get('attack', (c.get('attackEdit') or '').strip()),
        'defence': _ov.get('defence', (c.get('defenceEdit') or '').strip()),
        'illus': (c.get('illus') or '').strip(),
        'date': _ov.get('date', (c.get('date_string') or '').strip()),
        'effect': effect, 'effect2': effect2, 'effect3': effect3,
        'crest': crest, 'evolve': evolve, 'super': sup,
        'subCost': sub_cost,
        'images': assets,
        'series': series,
        'subSeries': sub_series,
        'hasData': True,
        'isSub': bool(sub_label),
        'subLabel': sub_label,
        'refs': [{'n': n, 'k': ref_kind(n)}
                 for n in refs_of([effect, effect2, effect3, crest, evolve, sup], name)],
    }

    # 共用信仰的体系（咒死体系 / 日月信仰）：整组卡共用同一个信仰，信仰面板照卡面原文展示，
    # 这里只多记一个信仰本名，供详情页标注 + 「查看拥有此信仰的其他卡牌」用。
    _faith = SHARED_FAITH.get(sub_series)
    if _faith:
        card['faithName'] = _faith
    # 复数版本但作者觉得旧版更好：旧稿是当前版，其余版本放这里（其他版本1 / 2 …）
    if others:
        card['others'] = others
    _alt_txt = ''
    if others:
        _alt_txt = ' '.join(re.sub(r'<[^>]+>', '', ' '.join(o['text'].get(k) or '' for k in _tf))
                            for o in others)
    plain = re.sub(r'<[^>]+>', '', ' '.join([effect, effect2, crest, evolve, sup]))
    card['search'] = simp(name + ' ' + card['cls'] + ' ' + card['trait'] + ' ' + plain
                          + ' ' + _alt_txt).lower()
    if name != _old_name:                 # 改过名的卡：旧名记成别名，也能搜到
        card['aliases'] = [_old_name]
        card['search'] += ' ' + simp(_old_name).lower()
    cards.append(card)

# 按职业+费用+卡名排序（前端会再排，这里给个稳定默认）
cls_order = {v: i for i, v in enumerate(CLASS_MAP.values())}
cards.sort(key=lambda c: (cls_order.get(c['cls'], 9), c['cost'], c['name']))
_used_ids = set(IDMAP.values())
_next_id = max([int(v[1:]) for v in IDMAP.values() if re.fullmatch(r'c\d+', v)] or [0]) + 1
for c in cards:
    cid = IDMAP.get(c['key'])
    if not cid:
        while 'c%03d' % _next_id in _used_ids:
            _next_id += 1
        cid = 'c%03d' % _next_id
        IDMAP[c['key']] = cid
        _used_ids.add(cid)
        _next_id += 1
    c['id'] = cid
json.dump(dict(sorted(IDMAP.items(), key=lambda kv: kv[1])), open(IDMAP_FILE, 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)

noimg = [c for c in cards if not c['images']]
unused = sorted(set(asset) - used_rel)

# ---------- 6. 附属卡牌（token / 纹章 / 信仰） ----------
# 引用到的名字如果在卡库里存在，就只记 id 指向那张卡；不存在（作者没单独做卡）就生成一个附属条目，
# 让详情页能列出来。这些条目默认不进图鉴列表，前端勾选「显示附属卡牌」才出现。
by_name = {ref_norm(c['name']): c for c in cards}
by_id = {c['id']: c for c in cards}

def card_refs(c):
    """本体引用的衍生物 + 每个旧版卡图自己那版引用的衍生物（去重，按名字）"""
    out, seen = [], set()
    for r in list(c['refs']) + [r for a in c['images'] for r in ((a.get('eff') or {}).get('refs') or [])]:
        if r['n'] in seen:
            continue
        seen.add(r['n'])
        out.append(r)
    return out

subs, sub_order = {}, []
# 作者有时同一张卡在不同卡上用了不同名字（例：「咏赞礼器」就是卡库里的「癫狂咒器」）。
# 效果文本原样不动（卡面印的就是那几个字），但引用指向卡库里那张卡，不再单独造一个空缺的附属条目。
REF_ALIAS = {}
_refa = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ref_alias.json')
if os.path.exists(_refa):
    REF_ALIAS = {k: v for k, v in json.load(open(_refa, encoding='utf-8')).items()
                 if not k.startswith('_')}
for c in cards:
    for r in card_refs(c):
        # 信仰不是附属卡牌：共用信仰现在按卡面原文显示在信仰面板里，不再单独造条目
        if r['k'] == 'faith':
            continue
        alias = REF_ALIAS.get(r['n'])
        t = by_name.get(ref_norm(alias or r['n']))
        if not t and alias:
            t = by_name.get(ref_norm(r['n']))
        if t and t['id'] != c['id']:
            r['id'] = t['id']
            if alias and ref_norm(t['name']) == ref_norm(alias):
                aka = t.setdefault('aliases', [])
                if r['n'] not in aka:
                    aka.append(r['n'])
                # 搜旧名也要能搜到这张卡
                t['search'] = (t.get('search', '') + ' ' + r['n']).lower()
                r['alias'] = True         # chip 上标注别名，提示点进去的卡名不一样
            continue
        s = subs.get(r['n'])
        if not s:
            s = {'id': '', 'name': r['n'], 'kind': r['k'], 'isSub': True, 'ghost': True,
                 'from': [], 'fromNames': [], 'images': [], 'hasData': False}
            subs[r['n']] = s
            sub_order.append(s)
        if c['id'] not in s['from']:
            s['from'].append(c['id'])
            s['fromNames'].append(c['name'])
# 附属卡的 id 也固定下来：按位置编号的话，新插一张衍生物/纹章就会把后面所有 sXXX 平移，
# 已经分享出去的 ?card=sXXX 会指到别的卡上。这里用 id_map.json 里 sub:<卡名> 的持久映射。
_SUBK = 'sub:'
SUBID = {k[len(_SUBK):]: v for k, v in IDMAP.items() if k.startswith(_SUBK)}
_used_s = {v for v in SUBID.values()}
_next_s = max([int(v[1:]) for v in _used_s if re.fullmatch(r's\d+', v)] or [-1]) + 1
for s in sub_order:
    sid = SUBID.get(s['name'])
    if not sid:
        while 's%03d' % _next_s in _used_s:
            _next_s += 1
        sid = 's%03d' % _next_s
        SUBID[s['name']] = sid
        _used_s.add(sid)
        _next_s += 1
    s['id'] = sid
    s['cls'] = '附属'
    s['type'] = {'token': '衍生物', 'crest': '纹章', 'faith': '信仰',
                 'accel': '激奏', 'crystal': '结晶'}[s['kind']]
    s['search'] = (s['name'] + ' 附属卡牌 ' + s['type'] + ' ' + ' '.join(s['fromNames'])).lower()

# 把附属卡映射一并写回 id_map.json（上一处只写了卡牌，sub 要等这里才全）
for _n, _sid in SUBID.items():
    IDMAP[_SUBK + _n] = _sid
json.dump(dict(sorted(IDMAP.items(), key=lambda kv: kv[1])), open(IDMAP_FILE, 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)

# 影之诗WB官网（简体）里能查到的衍生物：把职业/费用/攻防/能力补上，做成一张「有数据、没成卡图」的卡。
# 数据来自 official/fetch_tokens.py 抓的官网卡牌页，数值按官网卡面读。
OFFICIAL_TOKENS = {}
_otp = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'official_tokens.json')
if os.path.exists(_otp):
    OFFICIAL_TOKENS = json.load(open(_otp, encoding='utf-8'))
for s in sub_order:
    o = OFFICIAL_TOKENS.get(s['name'])
    if not o or s['kind'] != 'token':
        continue
    # 官网抓的数据把稀有度写成「铜卡」，站内其它卡只存「铜」（前端统一补一个「卡」字、
    # 筛选/排序也按单字比对），这里统一去掉后缀，别出现「铜卡卡」
    _rare = (o.get('rare') or '').strip()
    if _rare.endswith('卡'):
        _rare = _rare[:-1]
    s.update({
        'cls': o['cls'], 'type': o['type'], 'rare': _rare, 'cost': o['cost'],
        'attack': o['attack'], 'defence': o['defence'], 'trait': o['trait'],
        'effect': (o['effect'] or '').replace('\n', '<br>'),
        'hasData': True, 'ghost': False, 'source': 'official',
        'officialId': o['officialId'],
        'subLabel': '附属卡牌',
    })
    s['search'] = (s['name'] + ' 附属卡牌 衍生物 ' + s['cls'] + ' ' + ' '.join(s['fromNames'])).lower()

# 官网卡图：official/fetch_token_images.py 从官网接口抓的同名衍生物卡面（images/thumbs/cardface 三份）。
# 有图之后这些条目就跟普通卡一样能看卡面，不再只有占位卡。
OFFICIAL_TOKEN_IMGS = {}
_otip = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'official_token_images.json')
if os.path.exists(_otip):
    OFFICIAL_TOKEN_IMGS = json.load(open(_otip, encoding='utf-8'))
for s in sub_order:
    oi = OFFICIAL_TOKEN_IMGS.get(s['name'])
    if not oi:
        continue
    s['images'] = [{'img': oi['img'], 'thumb': oi['thumb'], 'face': oi['face'],
                    'label': s['name'], 'rel': '#official:' + str(oi.get('officialId') or '')}]
    s['officialId'] = oi.get('officialId') or s.get('officialId')
# 卡的 refs 里指向附属条目的，补上 id（上面循环时 id 还没编）
for c in cards:
    for r in card_refs(c):
        s = subs.get(r['n'])
        if s and not r.get('id'):
            r['id'] = s['id']

# 反向索引：作者标了「本卡牌为附属卡牌」的卡，也记下它被哪些卡引用（详情页要列「出现于」）
for c in cards:
    for r in card_refs(c):
        t = by_id.get(r.get('id') or '')
        if not t or not t.get('isSub') or t['id'] == c['id']:
            continue
        t.setdefault('from', [])
        t.setdefault('fromNames', [])
        if c['id'] not in t['from']:
            t['from'].append(c['id'])
            t['fromNames'].append(c['name'])

out = {
    'meta': {
        'total': len(cards),
        'withData': len(cards),
        'imageOnly': 0,
        'imageCount': sum(len(c['images']) for c in cards),
        'subCount': len(sub_order),
        'subCards': sum(1 for c in cards if c['isSub']),
        'officialTokens': sum(1 for s in sub_order if s.get('source') == 'official'),
        # 「—」= 没有分类（卡图直接放在 DIY卡牌介绍 根目录），排序时放最后
        'series': sorted({c['series'] for c in cards} - {'—'}) + (['—'] if any(c['series'] == '—' for c in cards) else []),
        'classes': list(CLASS_MAP.values()),
        'rares': ['虹', '金', '银', '铜'],
        'types': list(TYPE_MAP.values()),
    },
    'cards': cards,
    'subs': sub_order,
}
json.dump(out, open(os.path.join(DATA, 'cards.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, separators=(',', ':'))
with open(os.path.join(DATA, 'cards.js'), 'w', encoding='utf-8') as f:
    f.write('window.CARD_DATA=')
    json.dump(out, f, ensure_ascii=False, separators=(',', ':'))
    f.write(';')

print('=== 重建完成 ===')
print('卡牌', len(cards), '| 带图', sum(1 for c in cards if c['images']), '| 无图', len(noimg), '| 图片引用', out['meta']['imageCount'])
print('未使用的旧图', len(unused))
if AUTO_ALT:
    print('自动留下上一版文本（新稿覆盖旧稿）:', '、'.join(AUTO_ALT))
if DROP_VER:
    n = sum(len(v) for _, v in DROP_VER)
    print('删掉的旧版卡图 %d 张（%d 张卡）:' % (n, len(DROP_VER)))
    for name, rows in DROP_VER:
        print('  %s  -%d' % (name, len(rows)), ', '.join('%s(%s)' % (a['label'], why) for a, why in rows))
print('无图卡名单:')
for c in noimg:
    print('  -', c['name'], '|', c['cls'], c['type'], c['cost'])
