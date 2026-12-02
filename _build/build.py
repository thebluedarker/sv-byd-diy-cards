# -*- coding: utf-8 -*-
"""
构建超凡世界 DIY 卡牌网页数据
- 读取 cardlist.json (373 张结构化卡)
- 扫描 DIY卡牌介绍/ 下全部成卡图 (559 张)
- 合并为统一卡库，清洗 BBCode，生成缩略图
输出: SV-BYD/site/data/cards.json + site/thumbs/* + site/images/*
"""
import json, os, re, html, shutil
from collections import defaultdict
from opencc import OpenCC
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # SV-BYD
JP = os.path.join(ROOT, 'json备份', 'cardlist.json')
IMGDIR = os.path.join(ROOT, 'DIY卡牌介绍')
SITE = os.path.join(ROOT, 'site')
DATA_DIR = os.path.join(SITE, 'data')
THUMB_DIR = os.path.join(SITE, 'thumbs')
IMAGE_DIR = os.path.join(SITE, 'images')
for d in (SITE, DATA_DIR, THUMB_DIR, IMAGE_DIR):
    os.makedirs(d, exist_ok=True)

cc = OpenCC('t2s')
def simp(s): return cc.convert(s or '')

def norm(s):
    """卡名归一化：去空白、繁转简、去标点间隔符"""
    s = simp(s or '')
    s = re.sub(r'\s+', '', s).replace('　', '')
    for ch in ['·', '•', '・', '‧', '．', '.', '　', ' ']:
        s = s.replace(ch, '')
    return s

def img_key(base):
    """图片文件名 -> 匹配用 key"""
    s = base.strip()
    s = re.sub(r'[vV]er[\s]*[\d.]+', '', s, flags=re.I)   # ver1.2
    s = re.sub(r'[（(].*?[）)]', '', s)                     # 括号注释
    s = re.sub(r'\d+([.]\d+)?$', '', s)                    # 末尾版本号 2 / 1.1
    return norm(s)

# ---------- BBCode -> HTML ----------
def bbcode_to_html(text):
    if not text or not text.strip():
        return ''
    s = html.escape(text)
    # 带参数 font: 只取内容
    s = re.sub(r'\[font[^\]]*\]', '', s, flags=re.I)
    s = re.sub(r'\[/font\]', '', s, flags=re.I)
    # img 标签（效果插图，本地无资源）→ 去掉
    s = re.sub(r'\[img[^\]]*\][^\[]*\[/img\]', '', s, flags=re.I)
    s = re.sub(r'\[/?img[^\]]*\]', '', s, flags=re.I)
    # color：卡图内文字多为浅白色（印在深色卡面上），网页白底会看不清，故过滤掉过亮的颜色
    def color_open(m):
        c = m.group(1).strip().lstrip('#')
        try:
            r, g, b = int(c[0:2],16), int(c[2:4],16), int(c[4:6],16)
            if min(r,g,b) > 190:  # 近白色，忽略
                return ''
            return f'<span style="color:#{c}">'
        except Exception:
            return ''
    s = re.sub(r'\[color=([^\]]+)\]', color_open, s, flags=re.I)
    s = re.sub(r'\[/color\]', '</span>', s, flags=re.I)
    # bold / italic / underline
    s = re.sub(r'\[b\]', '<strong>', s, flags=re.I); s = re.sub(r'\[/b\]', '</strong>', s, flags=re.I)
    s = re.sub(r'\[i\]', '<em>', s, flags=re.I); s = re.sub(r'\[/i\]', '</em>', s, flags=re.I)
    s = re.sub(r'\[u\]', '<u>', s, flags=re.I); s = re.sub(r'\[/u\]', '</u>', s, flags=re.I)
    # size / other
    s = re.sub(r'\[/?[a-z]+(?:=[^\]]*)?\]', '', s, flags=re.I)
    s = s.replace('\r\n', '\n').replace('\r', '\n')
    # 合并空行
    s = re.sub(r'\n{3,}', '\n\n', s)
    return s.strip()

CLASS_MAP = {0:'精灵',1:'皇家护卫',2:'巫师',3:'龙族',4:'梦魇',5:'主教',6:'超越者',7:'中立'}
RARE_MAP = {0:'铜',1:'银',2:'金',3:'虹'}
TYPE_MAP = {0:'随从',1:'法术',2:'护符'}

# ---------- 读取 json 卡 ----------
raw = json.load(open(JP, encoding='utf-8'))['card_list']
cards_by_key = defaultdict(list)
card_list = []
for idx, c in enumerate(raw):
    name = (c.get('cardName') or '').strip()
    key = norm(name)
    images = []
    card = {
        'id': f'j{idx}',
        'name': name,
        'key': key,
        'cls': CLASS_MAP.get(int(c.get('cardClass', -1)), '未知'),
        'cost': int(float(c.get('cardCost') or 0)),
        'rare': RARE_MAP.get(int(c.get('cardRare', -1)), '未知'),
        'type': TYPE_MAP.get(int(c.get('cardType', -1)), '未知'),
        'trait': (c.get('cardTrait') or '').strip().strip('—-'),
        'attack': (c.get('attackEdit') or '').strip(),
        'defence': (c.get('defenceEdit') or '').strip(),
        'illus': (c.get('illus') or '').strip(),
        'date': (c.get('date_string') or '').strip(),
        'effect': bbcode_to_html(c.get('d1_edit')),
        'effect2': bbcode_to_html(c.get('d2_edit')),
        'crest': bbcode_to_html(c.get('cre_edit')),
        'evolve': bbcode_to_html(c.get('ev_edit')),
        'super': bbcode_to_html(c.get('super_edit')),
        'images': images,
        'series': 'json',
        'hasData': True,
    }
    # 效果纯文本（搜索用）
    plain = re.sub(r'<[^>]+>', '', card['effect'] + ' ' + card['effect2'] + ' ' + card['crest'])
    card['search'] = simp(name + ' ' + card['cls'] + ' ' + card['trait'] + ' ' + plain).lower()
    card_list.append(card)
    if key:
        cards_by_key[key].append(card)

# ---------- 扫描图片 ----------
imgs = []
for dirpath, dirs, files in os.walk(IMGDIR):
    for f in files:
        if f.lower().endswith(('.png', '.jpg', '.jpeg', '.webp')):
            full = os.path.join(dirpath, f)
            rel = os.path.relpath(full, IMGDIR).replace('\\', '/')
            base = os.path.splitext(f)[0]
            top = rel.split('/')[0] if '/' in rel else '（顶层）'
            imgs.append({'full': full, 'rel': rel, 'base': base, 'top': top, 'key': img_key(base)})

# 图片 -> 卡 匹配（两轮：直接 key，再宽松 key）
used_img = set()
for i, im in enumerate(imgs):
    candidates = cards_by_key.get(im['key'], [])
    if candidates:
        card = candidates[0]
    else:
        loose = norm(im['base'])
        candidates = cards_by_key.get(loose, [])
        if candidates:
            card = candidates[0]
        else:
            continue
    card['images'].append(im)
    used_img.add(i)

# 未匹配的图片 -> 独立卡（保留目录分类）
extra_count = 0
for i, im in enumerate(imgs):
    if i in used_img:
        continue
    extra_count += 1
    name = re.sub(r'[vV]er[\s]*[\d.]+', '', im['base']).strip()
    series = im['top']
    card = {
        'id': f'i{extra_count}',
        'name': name,
        'key': norm(name),
        'cls': '未知', 'cost': None, 'rare': '未知', 'type': '未知',
        'trait': '', 'attack': '', 'defence': '', 'illus': '', 'date': '',
        'effect': '', 'effect2': '', 'crest': '', 'evolve': '', 'super': '',
        'series': series, 'hasData': False,
        'images': [im],
        'search': simp(name + ' ' + series).lower(),
    }
    card_list.append(card)

# ---------- 生成缩略图 + 复制原图 ----------
def make_assets(card):
    out = []
    for n, im in enumerate(card['images']):
        fid = f"{card['id']}_{n}"
        ext = os.path.splitext(im['full'])[1].lower()
        if ext not in ('.png', '.jpg', '.jpeg', '.webp'):
            ext = '.png'
        outname = fid + ext
        thumbname = fid + '.jpg'
        outpath = os.path.join(IMAGE_DIR, outname)
        thumbpath = os.path.join(THUMB_DIR, thumbname)
        try:
            with Image.open(im['full']) as picture:
                picture = picture.convert('RGB')
                # 原图统一输出为 JPEG（扩展名与内容一致），宽度上限 1400
                if picture.width > 1400:
                    h = round(picture.height * 1400 / picture.width)
                    big = picture.resize((1400, h), Image.LANCZOS)
                else:
                    big = picture
                big.save(outpath, 'JPEG', quality=88, optimize=True)
                outname = fid + '.jpg'
                # 缩略图宽 380
                if picture.width > 380:
                    h = round(picture.height * 380 / picture.width)
                    small = picture.resize((380, h), Image.LANCZOS)
                else:
                    small = picture
                small.save(thumbpath, 'JPEG', quality=78, optimize=True)
            out.append({'img': 'images/' + outname, 'thumb': 'thumbs/' + thumbname, 'label': im['base'], 'rel': im['rel']})
        except Exception as e:
            print('IMAGE ERROR', im['full'], e)
    return out

for c in card_list:
    c['images'] = make_assets(c)
    # 去掉内部字段
    for im in c.get('_rawimgs', []):
        pass

# 清理：把 images 里的内部路径字段去掉（已转 asset）
for c in card_list:
    for im in c['images']:
        im.pop('full', None); im.pop('key', None); im.pop('top', None); im.pop('base', None)

# 排序：有数据的在前，按职业+费用+卡名
card_list.sort(key=lambda c: (not c['hasData'], c['cls'], c['cost'] if c['cost'] is not None else 99, c['name']))

out = {
    'meta': {
        'total': len(card_list),
        'withData': sum(1 for c in card_list if c['hasData']),
        'imageOnly': sum(1 for c in card_list if not c['hasData']),
        'imageCount': sum(len(c['images']) for c in card_list),
        'series': sorted({c['series'] for c in card_list}),
        'classes': [v for v in CLASS_MAP.values()],
        'rares': ['虹', '金', '银', '铜'],
        'types': list(TYPE_MAP.values()),
    },
    'cards': card_list,
}
json.dump(out, open(os.path.join(DATA_DIR, 'cards.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
with open(os.path.join(DATA_DIR, 'cards.js'), 'w', encoding='utf-8') as f:
    f.write('window.CARD_DATA=')
    json.dump(out, f, ensure_ascii=False, separators=(',', ':'))
    f.write(';')
print('构建完成:', out['meta'])
print('json卡数:', len(raw), '| 图片数:', len(imgs), '| 匹配上的图片:', len(used_img), '| 独立图片卡:', extra_count)
