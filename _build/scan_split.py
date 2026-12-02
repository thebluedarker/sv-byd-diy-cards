# -*- coding: utf-8 -*-
import json, re, collections
d = json.load(open('../site/data/cards.json', encoding='utf-8'))
MK = chr(0xE100)

HEADERS = set('入场曲 谢幕曲 攻击时 交战时 进化时 超进化时 启动 模式 融合 瞬念召唤 魔力增幅时 土之秘术'.split())
HEAD_RE = re.compile(r'^【([^】]{1,10})】')
KW_RE = re.compile(r'^(?:【[^】]{1,10}】)+[。]?$')
END = re.compile(r'[。！？；：」』）!?;:)\]】]$')

def is_header(ln):
    m = HEAD_RE.match(ln)
    if not m:
        return False
    k = m.group(1)
    base = re.sub(r'_\d+$', '', k)          # 吟唱_5 / 爆能强化_4 / 激奏_1
    if base in HEADERS or base.startswith('吟唱') or base.startswith('爆能强化') or base.startswith('激奏') \
       or base.startswith('亡者召还') or base.startswith('诅咒') or base.startswith('咏唱'):
        nxt = ln[m.end():m.end() + 1]
        return nxt not in ('、', '，', '和', '或')
    return False

stat = collections.Counter()
samples_split = []
samples_after = []
for c in d['cards']:
    for f in ('effect', 'effect2', 'evolve', 'super', 'crest'):
        t = re.sub(r'<[^>]+>', '', c.get(f) or '')
        for seg in t.split(MK):
            lines = [l.strip() for l in seg.split('\n') if l.strip()]
            blocks = [[lines[0]]] if lines else []
            for i in range(1, len(lines)):
                ln, prev = lines[i], lines[i - 1]
                if is_header(ln):
                    blocks.append([ln])
                    stat['header'] += 1
                    if END.search(prev):
                        stat['header_after_end'] += 1
                    else:
                        stat['header_after_unfinished'] += 1
                        if len(samples_after) < 12:
                            samples_after.append((c['name'], prev[-22:], ln[:26]))
                elif KW_RE.match(ln) and not KW_RE.match(prev) and END.search(prev):
                    blocks.append([ln])
                    stat['kwline'] += 1
                    if len(samples_split) < 12:
                        samples_split.append((c['name'], prev[-16:], ln[:26]))
                else:
                    blocks[-1].append(ln)
print(stat)
print('--- 关键词单独成行（前句已收句）---')
for s in samples_split:
    print('  ', s)
print('--- 头部行前面没有收句（可能要小心）---')
for s in samples_after:
    print('  ', s)
