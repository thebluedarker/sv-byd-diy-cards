# -*- coding: utf-8 -*-
"""
为「源图存在但从未生成站点资源」的少量图片补生成：
  site/images/<id>_0.jpg   原图 1400 宽
  site/thumbs/<id>_0.jpg   缩略图 380 宽
  site/cardface/<id>_0.webp 透明卡面（v8 遮罩）
并输出 _build/rel_assets.json 清单（rel -> 资源路径），供 build_from_live 复用。
"""
import os, sys, json, glob
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
CUT = os.path.join(HERE, 'cardcutter')
sys.path.insert(0, CUT)
import rebuild_alpha_webp as AW

ROOT = os.path.dirname(os.path.dirname(HERE))   # SV-BYD
SITE = os.path.join(ROOT, 'site')
DATA = os.path.join(SITE, 'data')
IMGDIR = os.path.join(ROOT, 'DIY卡牌介绍')
LIVE = os.path.expandvars(r'%APPDATA%/Godot/app_userdata/欧丝的印卡机/cardlist.json')

CLASS_MAP = {0: '精灵', 1: '皇家护卫', 2: '巫师', 3: '龙族', 4: '梦魇', 5: '主教', 6: '超越者', 7: '中立'}
RARE_MAP = {0: '铜', 1: '银', 2: '金', 3: '虹'}
TYPE_MAP = {0: '随从', 1: '法术', 2: '护符'}

def num(v, d=-1):
    try:
        return int(float(v))
    except Exception:
        return d

# 1) 已有资源清单（来自备份数据）
bak = json.load(open(os.path.join(DATA, 'cards.bak.json'), encoding='utf-8'))['cards']
assets = {}
for c in bak:
    for im in c.get('images', []):
        rel = im.get('rel')
        if rel and rel not in assets:
            assets[rel] = {'img': im.get('img'), 'thumb': im.get('thumb'),
                           'face': im.get('face'), 'label': im.get('label')}

# 2) 找出没有资源的源图
files = {}
for p in glob.glob(os.path.join(IMGDIR, '**', '*'), recursive=True):
    if os.path.isfile(p) and p.lower().endswith(('.png', '.jpg', '.jpeg', '.webp')):
        rel = os.path.relpath(p, IMGDIR).replace('\\', '/')
        files[rel] = p

missing = sorted(set(files) - set(assets))
print('缺资源源图:', len(missing))

# 3) 用实时库卡名找类型/稀有度（按包含关系兜底）
live = json.load(open(LIVE, encoding='utf-8'))['card_list']
def lookup(base):
    for c in live:
        n = (c.get('cardName') or '').strip()
        if n and (n in base or base in n):
            return TYPE_MAP.get(num(c.get('cardType')), '随从'), RARE_MAP.get(num(c.get('cardRare')), '银')
    return '随从', '银'

made = 0
for i, rel in enumerate(missing, 1):
    src = files[rel]
    base = os.path.splitext(os.path.basename(src))[0]
    kind, rare = lookup(base)
    fid = 'x%02d_0' % i
    # 原图 + 缩略图
    with Image.open(src) as im0:
        pic = im0.convert('RGB')
        w = pic.width
        big = pic.resize((1400, round(pic.height * 1400 / w)), Image.LANCZOS) if w > 1400 else pic
        big.save(os.path.join(SITE, 'images', fid + '.jpg'), 'JPEG', quality=88, optimize=True)
        small = pic.resize((380, round(pic.height * 380 / w)), Image.LANCZOS) if w > 380 else pic
        small.save(os.path.join(SITE, 'thumbs', fid + '.jpg'), 'JPEG', quality=78, optimize=True)
    # 透明卡面
    AW.process(src, os.path.join(SITE, 'cardface', fid + '.webp'), kind, rare)
    assets[rel] = {'img': 'images/' + fid + '.jpg', 'thumb': 'thumbs/' + fid + '.jpg',
                   'face': 'cardface/' + fid + '.webp', 'label': base}
    print('  +', rel, '->', kind, rare, fid)
    made += 1

json.dump(assets, open(os.path.join(HERE, 'rel_assets.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, indent=0)
print('补生成', made, '张；清单条目', len(assets))
