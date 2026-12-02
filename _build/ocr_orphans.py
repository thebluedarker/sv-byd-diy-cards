# -*- coding: utf-8 -*-
"""对未被引用的孤儿介绍图做 OCR：读卡名 + 读文字栏，并与现有 420 卡比名。"""
import json, os, re, subprocess, difflib, glob
from PIL import Image

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMGDIR = os.path.join(BASE, 'DIY卡牌介绍')
DATA = os.path.join(BASE, 'site', 'data', 'cards.json')
BUILD = os.path.join(BASE, '_build')
TMP = os.path.join(BUILD, 'ocr_orphan')
os.makedirs(TMP, exist_ok=True)

cards = json.load(open(DATA, encoding='utf-8'))['cards']
used = {im['rel'] for c in cards for im in c.get('images', []) if im.get('rel')}
allfiles = set()
for p in glob.glob(os.path.join(IMGDIR, '**', '*'), recursive=True):
    if os.path.isfile(p) and p.lower().endswith(('.png', '.jpg', '.jpeg', '.webp')):
        allfiles.add(os.path.relpath(p, IMGDIR).replace('\\', '/'))
orphans = sorted(allfiles - used)
print('孤儿图 %d 张' % len(orphans))

def only_word(s):
    s = (s or '').replace('〇', '零')
    return re.sub(r'[^\u4e00-\u9fa5a-zA-Z0-9]', '', s)

def raw(s):
    return re.sub(r'\s+', '', s or '')

# 准备两张 OCR 任务：整图（读标题）、文字栏放大 2x（读正文）
full_list, panel_list = [], []
meta = {}
for i, rel in enumerate(orphans):
    src = os.path.join(IMGDIR, rel.replace('/', os.sep))
    meta[i] = rel
    full_list.append(src)
    im = Image.open(src).convert('RGB')
    box = (700, 190, min(1810, im.width), min(980, im.height))
    c = im.crop(box)
    c = c.resize((c.width * 2, c.height * 2), Image.LANCZOS)
    p = os.path.join(TMP, '%02d_panel.png' % i)
    c.save(p)
    panel_list.append(p)

def ocr(paths, tag):
    lf = os.path.join(BUILD, 'lst_%s.txt' % tag)
    of = os.path.join(BUILD, 'out_%s.json' % tag)
    open(lf, 'w', encoding='utf-8').write('\n'.join(paths))
    if os.path.exists(of):
        os.remove(of)
    subprocess.run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File',
                    os.path.join(BUILD, 'ocr_batch.ps1'), '-ListFile', lf, '-OutFile', of],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
    d = json.load(open(of, encoding='utf-8-sig'))
    if isinstance(d, dict):
        d = [d]
    return [o.get('lines', []) for o in d]

print('OCR 整图（读标题）...')
full = ocr(full_list, 'full')
print('OCR 文字栏（读正文）...')
panel = ocr(panel_list, 'panel')

names = [c['name'] for c in cards]
out = []
for i, rel in enumerate(orphans):
    lines = full[i] if i < len(full) else []
    title = raw(lines[0]) if lines else ''
    title = re.sub(r'^[\d\W]+', '', title)[:16]
    # 与现有卡名比相似度，找最接近的
    best, bs = '', 0.0
    for c in cards:
        r = difflib.SequenceMatcher(None, only_word(title), only_word(c['name'])).ratio()
        if r > bs:
            bs, best = r, c['name']
    body = raw(''.join(panel[i])) if i < len(panel) else ''
    out.append({'rel': rel, 'title': title, 'best_card': best,
                'sim': round(bs, 3), 'body_head': body[:50]})

out.sort(key=lambda x: -x['sim'])
print('\n%-28s %-16s %-18s %-5s %s' % ('文件', 'OCR标题', '最像现有卡', '相似', '正文开头'))
for o in out:
    print('%-28s %-16s %-18s %-5.2f %s' % (os.path.basename(o['rel'])[:26], o['title'],
                                           o['best_card'][:16], o['sim'], o['body_head']))

json.dump(out, open(os.path.join(BUILD, 'orphan_ocr.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)
hi = [o for o in out if o['sim'] >= .75]
print('\n疑似「其实是已有卡」的图: %d 张' % len(hi))
for o in hi:
    print('  %s  ->  %s (%.2f)' % (o['rel'], o['best_card'], o['sim']))
print('\n真正无对应卡: %d 张' % (len(out) - len(hi)))
