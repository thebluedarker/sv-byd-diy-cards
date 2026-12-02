# -*- coding: utf-8 -*-
import json, re
d = json.load(open('../site/data/cards.json', encoding='utf-8'))
hits = []
for c in d['cards']:
    for f in ('effect', 'effect2', 'evolve', 'super', 'crest'):
        t = re.sub(r'<[^>]+>', '', c.get(f) or '')
        for m in re.finditer(r'。[^。\n]{0,6}【', t):
            s = t[m.start():m.start() + 30]
            if '】' in s:
                hits.append((c['id'], c['name'], f, s))
print('「。」后紧跟【】的片段:', len(hits))
for h in hits[:20]:
    print('  ', h)
