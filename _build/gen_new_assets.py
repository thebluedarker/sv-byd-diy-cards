# -*- coding: utf-8 -*-
"""
为「源图已有、但站点还没生成资源」的图补生成：
  site/images/<fid>.jpg    整张介绍图（1400 宽，用于「原图说明」）
  site/thumbs/<fid>.jpg    缩略图（380 宽）
  site/cardface/<fid>.webp 透明卡面（v8 遮罩裁切）
并把新条目写回 _build/rel_assets.json。

fid 从现有 xNN_0 的最大号往后排，不复用旧号（旧号已被别的卡引用）。
"""
import os, sys, json, glob, re
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
CUT = os.path.join(HERE, 'cardcutter')
sys.path.insert(0, CUT)
import rebuild_alpha_webp as AW

ROOT = os.path.dirname(os.path.dirname(HERE))
SITE = os.path.join(ROOT, 'site')
DATA = os.path.join(SITE, 'data')
IMGDIR = os.path.join(ROOT, 'DIY卡牌介绍')
LIVE = os.path.expandvars(r'%APPDATA%/Godot/app_userdata/欧丝的印卡机/cardlist.json')
MANIFEST = os.path.join(HERE, 'rel_assets.json')

CLASS_MAP = {0: '精灵', 1: '皇家护卫', 2: '巫师', 3: '龙族', 4: '梦魇', 5: '主教', 6: '超越者', 7: '中立'}
RARE_MAP = {0: '铜', 1: '银', 2: '金', 3: '虹'}
TYPE_MAP = {0: '随从', 1: '法术', 2: '护符'}


def num(v, d=-1):
    try:
        return int(float(v))
    except Exception:
        return d


def stem(base):
    b = re.sub(r'[vV]er[\s]*[\d.]+$', '', base).strip()
    b = re.sub(r'[（(][^）)]*[）)]$', '', b).strip()
    return b or base


assets = json.load(open(MANIFEST, encoding='utf-8'))
files = {}
for p in glob.glob(os.path.join(IMGDIR, '**', '*'), recursive=True):
    if os.path.isfile(p) and p.lower().endswith(('.png', '.jpg', '.jpeg', '.webp')):
        files[os.path.relpath(p, IMGDIR).replace('\\', '/')] = p
missing = sorted(set(files) - set(assets))
print('缺资源源图:', len(missing))

live = json.load(open(LIVE, encoding='utf-8'))['card_list']
by_stem = {}
for c in live:
    n = (c.get('cardName') or '').strip()
    if n:
        by_stem.setdefault(stem(n), c)


# 文件名和卡名对不上（卡名带书名号/花名，文件名是简称）时，靠这表指定类型/稀有度，免得裁错边框颜色
MANUAL_META = {
    '始终的愚者ver1': ('随从', '虹'),      # 卡名：始终的《愚者》·琳库鲁
}

def lookup(base):
    m = MANUAL_META.get(stem(base)) or MANUAL_META.get(base)
    if m:
        return m
    c = by_stem.get(stem(base))
    if c is None:
        for n, cc in by_stem.items():
            if n and (n in base or base in n):
                c = cc
                break
    if c is None:
        return '随从', '银'
    return (TYPE_MAP.get(num(c.get('cardType')), '随从'),
            RARE_MAP.get(num(c.get('cardRare')), '银'))


used = [int(m.group(1)) for f in glob.glob(os.path.join(SITE, 'images', 'x*_0.jpg'))
        if (m := re.match(r'x(\d+)_0\.jpg$', os.path.basename(f)))]
nxt = max(used or [0]) + 1

made = 0
for rel in missing:
    src = files[rel]
    base = os.path.splitext(os.path.basename(src))[0]
    kind, rare = lookup(base)
    fid = 'x%02d_0' % nxt
    nxt += 1
    with Image.open(src) as im0:
        pic = im0.convert('RGB')
        w = pic.width
        big = pic.resize((1400, round(pic.height * 1400 / w)), Image.LANCZOS) if w > 1400 else pic
        big.save(os.path.join(SITE, 'images', fid + '.jpg'), 'JPEG', quality=88, optimize=True)
        small = pic.resize((380, round(pic.height * 380 / w)), Image.LANCZOS) if w > 380 else pic
        small.save(os.path.join(SITE, 'thumbs', fid + '.jpg'), 'JPEG', quality=78, optimize=True)
    size = AW.process(src, os.path.join(SITE, 'cardface', fid + '.webp'), kind, rare)
    assets[rel] = {'img': 'images/' + fid + '.jpg', 'thumb': 'thumbs/' + fid + '.jpg',
                   'face': 'cardface/' + fid + '.webp', 'label': base}
    made += 1
    print('  +', rel, '->', kind, rare, fid, size)

json.dump(assets, open(MANIFEST, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
print('补生成', made, '张；清单条目', len(assets))
