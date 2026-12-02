# -*- coding: utf-8 -*-
import json, re
d = json.load(open('../site/data/cards.json', encoding='utf-8'))
MK = chr(0xE100)
HEAD_KEY = ['入场曲','谢幕曲','攻击时','交战时','进化时','超进化时','启动','模式','融合','瞬念召唤','魔力增幅时','土之秘术','信仰','结晶','纹章']
HEAD_PFX = ['吟唱','咏唱','爆能强化','激奏','亡者召还','诅咒']
HEAD_RE = re.compile(r'^【([^】]{1,10})】')
END = re.compile(r'[。！？；：」』）!?;:)\]】]$')
def head(ln):
    m = HEAD_RE.match(ln)
    if not m: return False
    k = re.sub(r'_\d+$', '', m.group(1))
    if not (k in HEAD_KEY or any(k.startswith(p) for p in HEAD_PFX)): return False
    return not re.match(r'^[、，和或]', ln[m.end():])
n = 0
for c in d['cards']:
    for f in ('effect', 'effect2', 'evolve', 'super', 'crest'):
        t = re.sub(r'<[^>]+>', '', c.get(f) or '')
        for seg in t.split(MK):
            lines = [l.strip() for l in seg.split('\n') if l.strip()]
            for i in range(1, len(lines)):
                if head(lines[i]) and END.search(lines[i-1]):
                    print('%s [%s] %s ⟶ %s' % (c['id'], c['name'], lines[i-1][-18:], lines[i][:30]))
                    n += 1
                    break
        if n >= 12: break
    if n >= 12: break
