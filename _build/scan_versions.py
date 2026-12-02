# -*- coding: utf-8 -*-
import json, re, os, collections
d = json.load(open('../site/data/cards.json', encoding='utf-8'))
cards = d['cards']
multi = [c for c in cards if len(c.get('images') or []) > 1]
print('多图卡:', len(multi), ' 总图:', sum(len(c['images']) for c in multi))
miss = []
for c in multi:
    rows = []
    for im in c['images']:
        rows.append((im.get('label'), im.get('rel'), '有' if im.get('eff') else '—'))
    if any(r[2] == '—' for r in rows):
        miss.append((c['id'], c['name'], rows))
print('存在「没有自己版本文本」的卡:', len(miss))
for cid, name, rows in miss:
    print('  %s %s' % (cid, name))
    for lab, rel, has in rows:
        print('      [%s] %s  %s' % (has, lab, rel))
