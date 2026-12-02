# -*- coding: utf-8 -*-
"""探查 cardlist.json 与成卡图目录的对应关系"""
import json, os, re, sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # SV-BYD
JP = os.path.join(ROOT, 'json备份', 'cardlist.json')
IMG = os.path.join(ROOT, 'DIY卡牌介绍')

data = json.load(open(JP, encoding='utf-8'))
cards = data['card_list']
print('卡片总数:', len(cards))
print('字段示例:', sorted(cards[0].keys()))

# 编码分布
for key in ['cardClass','cardRare','cardType']:
    print(key, dict(sorted(Counter(c.get(key) for c in cards).items(), key=lambda x: str(x[0]))))

# 卡名清洗
def norm(s):
    if not s: return ''
    s = s.strip()
    s = re.sub(r'\s+', '', s)
    return s

names = [norm(c.get('cardName')) for c in cards]
print('空卡名数:', sum(1 for n in names if not n))
print('重名数:', len(names)-len(set(names)))
print('卡名样例前20:', names[:20])

# 收集图片
imgs = []
for dirpath, dirs, files in os.walk(IMG):
    for f in files:
        if f.lower().endswith(('.png','.jpg','.jpeg','.webp')):
            rel = os.path.relpath(os.path.join(dirpath, f), IMG).replace('\\','/')
            base = os.path.splitext(f)[0]
            imgs.append((rel, base, dirpath))
print('图片总数:', len(imgs))
# 顶层 vs 子目录
print('顶层图片:', sum(1 for r,b,d in imgs if '/' not in r))
print('子目录图片:', sum(1 for r,b,d in imgs if '/' in r))
# 子目录分布
sub = Counter(r.split('/')[0] for r,b,d in imgs if '/' in r)
print('子目录分布:', sub.most_common())

# 版本后缀清洗: ver0 / ver1 / ver2 / ver1.1 / ver2.1 等
def img_key(base):
    s = base.strip()
    s = re.sub(r'[vV]er[\s]*[\d.]+', '', s)
    s = s.replace(' ','').replace('　','')
    return s

name_set = set(n for n in names if n)
matched = 0
unmatched_imgs = []
for rel, base, d in imgs:
    k = img_key(base)
    if k in name_set:
        matched += 1
    else:
        unmatched_imgs.append((rel, k))
print('图片名可直接匹配卡名:', matched, '/', len(imgs))
print('未匹配图片样例前40:')
for r,k in unmatched_imgs[:40]:
    print('  ', r, '->', k)
