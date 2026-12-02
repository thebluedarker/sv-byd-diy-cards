# -*- coding: utf-8 -*-
import json, re, collections, os
d = json.load(open('../site/data/cards.json', encoding='utf-8'))
MK = chr(0xE100)
head = collections.Counter()
enu = 0
enu_samples = []
for c in d['cards']:
    for f in ('effect', 'effect2', 'evolve', 'super', 'crest'):
        t = re.sub(r'<[^>]+>', '', c.get(f) or '')
        for seg in t.split(MK):
            for ln in seg.split('\n'):
                ln = ln.strip()
                m = re.match(r'^【([^】]{1,10})】', ln)
                if m:
                    head[m.group(1)] += 1
                    if ln[m.end():m.end() + 1] in ('、', '，', '和', '或'):
                        enu += 1
                        enu_samples.append((c['name'], ln[:40]))
print('行首关键词种类:', len(head))
print(', '.join('%s×%d' % (k, v) for k, v in head.most_common()))
print('紧跟顿号等(枚举)的行数:', enu)
for s in enu_samples[:10]:
    print('  ', s)
