# -*- coding: utf-8 -*-
import json, re
d = json.load(open('../site/data/cards.json', encoding='utf-8'))
MK = chr(0xE100)
n = 0
for c in d['cards']:
    for f in ('effect', 'effect2', 'evolve', 'super', 'crest'):
        t = re.sub(r'<[^>]+>', '', c.get(f) or '')
        if MK in t:
            parts = t.split(MK)
            for i in range(len(parts) - 1):
                a = parts[i].strip().split('\n')[-1][-22:]
                b = parts[i + 1].strip().split('\n')[0][:24]
                print('%-6s %-12s %-4s %s  ═╪═  %s' % (c['id'], c['name'][:11], f, a, b))
                n += 1
                if n >= 25:
                    raise SystemExit
