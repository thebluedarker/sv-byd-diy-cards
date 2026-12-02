# -*- coding: utf-8 -*-
"""把 cards.json / cards.js 的 face 字段从 .jpg 改为 .webp（仅当 webp 文件存在）。"""
import os, json, glob

SITE = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'site'))
FACE_DIR = os.path.join(SITE, 'cardface')
have = set(os.path.basename(p) for p in glob.glob(os.path.join(FACE_DIR, '*.webp')))


def fix(d):
    n = 0
    for c in d['cards']:
        for im in c['images']:
            f = im.get('face', '')
            if not f:
                continue
            base = os.path.basename(f)
            webp = os.path.splitext(base)[0] + '.webp'
            if webp in have and f != 'cardface/' + webp:
                im['face'] = 'cardface/' + webp
                n += 1
    return n


# json
p = os.path.join(SITE, 'data', 'cards.json')
d = json.load(open(p, encoding='utf-8'))
n1 = fix(d)
json.dump(d, open(p, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))

# js
p2 = os.path.join(SITE, 'data', 'cards.js')
s = open(p2, encoding='utf-8').read()
d2 = json.loads(s[len('window.CARD_DATA='):].rstrip(';'))
n2 = fix(d2)
with open(p2, 'w', encoding='utf-8') as f:
    f.write('window.CARD_DATA=')
    json.dump(d2, f, ensure_ascii=False, separators=(',', ':'))
    f.write(';')

print('json 更新', n1, '条；js 更新', n2, '条；可用 webp', len(have))
