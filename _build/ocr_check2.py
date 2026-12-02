# -*- coding: utf-8 -*-
"""OCR 提效实验：裁右侧文字栏 + 放大，比较 zh-Hans 与 ja 引擎。"""
import json, os, re, subprocess, sys, difflib, random
from PIL import Image

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMGDIR = os.path.join(BASE, 'DIY卡牌介绍')
DATA = os.path.join(BASE, 'site', 'data', 'cards.json')
BUILD = os.path.join(BASE, '_build')
CROPDIR = os.path.join(BUILD, 'ocr_crops')
os.makedirs(CROPDIR, exist_ok=True)

# 文字栏裁剪框（原图 1920x1080 坐标）
BOX = (700, 190, 1810, 980)
SCALE = 2

def strip_html(s):
    s = s or ''
    s = re.sub(r'<br\s*/?>', '\n', s, flags=re.I)
    s = re.sub(r'<[^>]+>', '', s)
    s = re.sub(r'\[/?[^\]]{0,20}\]', '', s)
    return s

def only_word(s):
    s = (s or '').replace('〇', '零')
    return re.sub(r'[^\u4e00-\u9fa5a-zA-Z0-9]', '', s)

def ratio(a, b):
    a, b = only_word(a), only_word(b)
    return difflib.SequenceMatcher(None, a, b).ratio() if a and b else 0.0

cards = json.load(open(DATA, encoding='utf-8'))['cards']
targets = ['觉迷暝照', '血罪少女·布菈', '多首的怪物·睦', '龙王·普拉顿桑克斯',
           '桑杨沙', '抵达彼端的绘者', '卑微的硕鼠', '永不凋落的长夏']
pool = [c for c in cards if c['images']]
random.seed(7)
sample = []
for n in targets:
    for c in pool:
        if c['name'] == n:
            sample.append(c); break
sample += random.sample([c for c in pool if c not in sample], max(0, 32 - len(sample)))

jobs, texts = [], {}
for c in sample:
    src = os.path.join(IMGDIR, c['images'][0]['rel'].replace('/', os.sep))
    if not os.path.exists(src):
        continue
    im = Image.open(src).convert('RGB')
    box = (BOX[0], BOX[1], min(BOX[2], im.width), min(BOX[3], im.height))
    crop = im.crop(box)
    crop = crop.resize((int(crop.width * SCALE), int(crop.height * SCALE)), Image.LANCZOS)
    out = os.path.join(CROPDIR, c['id'] + '.png')
    crop.save(out)
    jobs.append(c)
    texts[c['id']] = '\n'.join(strip_html(x) for x in
                               [c.get('effect'), c.get('effect2'), c.get('evolve'),
                                c.get('super'), c.get('crest')] if x)

listfile = os.path.join(BUILD, 'ocr_list2.txt')
open(listfile, 'w', encoding='utf-8').write('\n'.join(os.path.join(CROPDIR, c['id'] + '.png') for c in jobs))
print('裁剪 %d 张' % len(jobs))

def run(lang, name):
    out = os.path.join(BUILD, 'ocr_%s.json' % name)
    if os.path.exists(out):
        os.remove(out)
    ps = ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File',
          os.path.join(BUILD, 'ocr_batch.ps1'), '-ListFile', listfile,
          '-OutFile', out, '-Lang', lang]
    r = subprocess.run(ps, capture_output=True, text=True, encoding='utf-8', errors='replace')
    print(name, r.stdout.strip(), r.stderr.strip()[:200])
    d = json.load(open(out, encoding='utf-8-sig'))
    if isinstance(d, dict):
        d = [d]
    return {os.path.basename(o['path']).replace('.png', ''): ''.join(o.get('lines', [])) for o in d}

res = {'zh': run('zh-Hans-CN', 'zh'), 'ja': run('ja', 'ja')}

for lang, m in res.items():
    rs = [ratio(m.get(c['id'], ''), texts[c['id']]) for c in jobs]
    print('%-4s 平均 %.1f%%  >=80%%: %d/%d' % (lang, sum(rs) / len(rs) * 100,
                                               sum(1 for r in rs if r >= .8), len(rs)))

# 逐条对比（按 zh 结果排序）
print('\n%-6s %-20s %-6s %-6s  zh OCR 开头' % ('id', 'name', 'zh%', 'ja%'))
rows = []
for c in jobs:
    rows.append((ratio(res['zh'].get(c['id'], ''), texts[c['id']]),
                 ratio(res['ja'].get(c['id'], ''), texts[c['id']]), c))
rows.sort()
for rz, rj, c in rows:
    print('%-6s %-20s %-6.0f %-6.0f  %s' % (c['id'], c['name'], rz * 100, rj * 100,
                                            res['zh'].get(c['id'], '')[:44]))
