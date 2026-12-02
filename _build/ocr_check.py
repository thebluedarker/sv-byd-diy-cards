# -*- coding: utf-8 -*-
"""抽样 OCR 介绍图，与数据库文本比对，评估可用的准确率。"""
import json, os, re, subprocess, sys, difflib, random

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # SV-BYD
IMGDIR = os.path.join(BASE, 'DIY卡牌介绍')
DATA = os.path.join(BASE, 'site', 'data', 'cards.json')
BUILD = os.path.join(BASE, '_build')

def strip_html(s):
    s = s or ''
    s = re.sub(r'<br\s*/?>', '\n', s, flags=re.I)
    s = re.sub(r'<[^>]+>', '', s)
    s = re.sub(r'\[/?[^\]]{0,20}\]', '', s)   # BBCode 残留
    return s

def only_word(s):
    """只保留中日文/字母/数字，用于宽松比对。"""
    s = s or ''
    s = s.replace('〇', '零')
    return re.sub(r'[^\u4e00-\u9fa5a-zA-Z0-9]', '', s)

def ratio(a, b):
    a, b = only_word(a), only_word(b)
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b).ratio()

def join_ocr(lines):
    return ''.join(lines)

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
rest = [c for c in pool if c not in sample]
sample += random.sample(rest, max(0, 32 - len(sample)))

jobs = []
for c in sample:
    rel = c['images'][0]['rel']
    p = os.path.join(IMGDIR, rel.replace('/', os.sep))
    jobs.append((c, p))

listfile = os.path.join(BUILD, 'ocr_list.txt')
outfile = os.path.join(BUILD, 'ocr_out.json')
open(listfile, 'w', encoding='utf-8').write('\n'.join(p for _, p in jobs))

print('OCR %d 张...' % len(jobs))
ps = ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File',
      os.path.join(BUILD, 'ocr_batch.ps1'), '-ListFile', listfile, '-OutFile', outfile]
r = subprocess.run(ps, capture_output=True, text=True, encoding='utf-8', errors='replace')
print(r.stdout.strip(), r.stderr.strip()[:300])
if not os.path.exists(outfile):
    sys.exit('OCR 未产出结果')

ocr = json.load(open(outfile, encoding='utf-8-sig'))
if isinstance(ocr, dict):
    ocr = [ocr]
bypath = {os.path.normpath(o['path']): o.get('lines', []) for o in ocr}

rows = []
for c, p in jobs:
    lines = bypath.get(os.path.normpath(p), [])
    text = join_ocr(lines)
    dbname = c['name']
    dbeff = '\n'.join(strip_html(x) for x in
                      [c.get('effect'), c.get('effect2'), c.get('evolve'),
                       c.get('super'), c.get('crest')] if x)
    # 卡名：取前面几行里最像的
    cand = max(lines[:8], key=lambda l: ratio(l, dbname)) if lines else ''
    rows.append({
        'id': c['id'], 'name': dbname, 'imgs': c['images'][0]['rel'],
        'name_ratio': round(ratio(cand, dbname), 3),
        'eff_ratio': round(ratio(text, dbeff), 3),
        'ocr_head': text[:60],
    })

rows.sort(key=lambda x: x['eff_ratio'])
print('\n%-6s %-22s %-6s %-6s %s' % ('id', 'name', '名%', '效%', 'OCR 开头'))
for x in rows:
    print('%-6s %-22s %-6.0f %-6.0f %s' % (x['id'], x['name'], x['name_ratio'] * 100,
                                           x['eff_ratio'] * 100, x['ocr_head']))

import statistics
print('\n平均: 卡名 %.1f%%  效果 %.1f%%' % (
    statistics.mean(x['name_ratio'] for x in rows) * 100,
    statistics.mean(x['eff_ratio'] for x in rows) * 100))
print('效果>=80%%: %d/%d   卡名>=80%%: %d/%d' % (
    sum(1 for x in rows if x['eff_ratio'] >= .8), len(rows),
    sum(1 for x in rows if x['name_ratio'] >= .8), len(rows)))
