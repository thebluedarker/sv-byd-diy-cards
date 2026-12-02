# -*- coding: utf-8 -*-
import json, re, collections
d = json.load(open('../site/data/cards.json', encoding='utf-8'))
MK = chr(0xE100)
HEAD_KEY = ['入场曲','谢幕曲','攻击时','交战时','进化时','超进化时','启动','模式','融合','瞬念召唤','魔力增幅时','土之秘术']
viol = []
for c in d['cards']:
    for f in ('effect', 'effect2', 'evolve', 'super', 'crest'):
        t = re.sub(r'<[^>]+>', '', c.get(f) or '')
        for seg in t.split(MK):
            for ln in seg.split('\n'):
                ln = ln.strip()
                for k in HEAD_KEY:
                    for m in re.finditer('【' + k + '】', ln):
                        if m.start() > 0 and not re.match(r'^[、，和或]', ln[m.end():m.end()+1]):
                            viol.append((c['id'], c['name'], k, ln[max(0, m.start()-14):m.start()+16]))
print('行内出现能力开头（不在行首）:', len(viol))
seen = collections.Counter(v[2] for v in viol)
print(dict(seen))
for v in viol[:15]:
    print('  ', v)
