# -*- coding: utf-8 -*-
"""确认编码映射 + 图片模糊匹配潜力"""
import json, os, re
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JP = os.path.join(ROOT, 'json备份', 'cardlist.json')
IMG = os.path.join(ROOT, 'DIY卡牌介绍')
cards = json.load(open(JP, encoding='utf-8'))['card_list']

def norm(s):
    return re.sub(r'\s+','', (s or '').strip()).replace('　','')

# 各编码样本
for key in ['cardClass','cardRare','cardType']:
    print('====', key)
    g = defaultdict(list)
    for c in cards: g[c.get(key)].append(norm(c.get('cardName')))
    for k in sorted(g, key=lambda x: (x is None, x)):
        print(f'  {k}: ({len(g[k])})', '、'.join(g[k][:8]))

# 尝试繁简转换匹配
try:
    from opencc import OpenCC
    cc = OpenCC('t2s')
    def simp(s): return cc.convert(s)
    print('\nopencc available')
except Exception as e:
    def simp(s): return s
    print('\nopencc NOT available:', e)

def img_key(base):
    s = base.strip()
    s = re.sub(r'[vV]er[\s]*[\d.]+', '', s)
    s = re.sub(r'[（(].*?[）)]', '', s)  # 去括号注释
    return simp(s.replace(' ','').replace('　',''))

name_keys = defaultdict(list)
for c in cards:
    name_keys[simp(norm(c.get('cardName')))].append(c)

imgs=[]
for dirpath, dirs, files in os.walk(IMG):
    for f in files:
        if f.lower().endswith(('.png','.jpg','.jpeg','.webp')):
            rel = os.path.relpath(os.path.join(dirpath,f), IMG).replace('\\','/')
            imgs.append((rel, os.path.splitext(f)[0]))

still_unmatched=[]
for rel, base in imgs:
    k = img_key(base)
    if k not in name_keys:
        still_unmatched.append((rel,k))

print('\n图片匹配情况(带繁简+去括号+去版本):', len(imgs)-len(still_unmatched), '/', len(imgs))
print('仍未匹配:', len(still_unmatched))
for rel,k in still_unmatched:
    print('   ', rel, '|', k)
