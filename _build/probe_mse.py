# -*- coding: utf-8 -*-
"""探查：解析全部 .mse-set，统计能补上多少缺数据/缺图的卡。仅探查，不改数据。"""
import os, json, zipfile, re, collections

ROOT = r'D:/游戏相关/影之诗DIY'
SITE = r'D:/游戏相关/影之诗DIY/SV-BYD/site'


def parse_set(path):
    """解析 MSE 的 set 文件，返回 card 字典列表。"""
    try:
        z = zipfile.ZipFile(path)
        raw = z.read('set')
    except Exception:
        return []
    txt = raw.decode('utf-8', errors='replace').lstrip('\ufeff')
    cards, cur, lastkey, lastindent = [], None, None, 0
    for line in txt.splitlines():
        if line.strip() == 'card:':
            if cur:
                cards.append(cur)
            cur = {}
            lastkey, lastindent = None, 0
            continue
        if cur is None:
            continue
        stripped = line.lstrip('\t')
        indent = len(line) - len(stripped)
        if ':' in stripped:
            k, v = stripped.split(':', 1)
            key = k.strip().lower()
            if indent <= 1:
                cur[key] = v.strip()
                lastkey, lastindent = key, indent
                continue
        if lastkey and indent > lastindent:
            # 多行值续接
            cur[lastkey] = (cur.get(lastkey, '') + '\n' + stripped.strip()).strip('\n')
    if cur:
        cards.append(cur)
    return cards


def clean(s):
    """去掉 MSE 的 BBCode/sym 标记，保留纯文本。"""
    if not s:
        return ''
    s = re.sub(r'<sym>\s*([^<]*)</sym>', r'\1', s)
    s = re.sub(r'<[^>]+>', '', s)
    s = s.replace('&lt;', '<').replace('&gt;', '>').replace('&amp;', '&')
    return s.strip()


def main():
    sets = []
    for dp, dns, fns in os.walk(ROOT):
        if '.godot' in dp or 'node_modules' in dp:
            continue
        for fn in fns:
            if fn.lower().endswith('.mse-set'):
                sets.append(os.path.join(dp, fn))

    index = {}
    for p in sets:
        for c in parse_set(p):
            name = clean(c.get('name', '')).strip()
            if not name:
                continue
            rec = index.setdefault(name, {'paths': [], 'cards': []})
            rec['paths'].append(os.path.relpath(p, ROOT))
            rec['cards'].append(c)

    print('mse-set 文件数', len(sets))
    print('去重卡名数', len(index))

    d = json.load(open(os.path.join(SITE, 'data', 'cards.json'), encoding='utf-8'))
    cards = d['cards']
    noimg = [c for c in cards if not c.get('images')]
    nodata = [c for c in cards if c.get('images') and not c.get('hasData')]

    hit_noimg = [c for c in noimg if c['name'].strip() in index]
    hit_nodata = [c for c in nodata if c['name'].strip() in index]
    print('无图卡 %d，其中 mse 有同名卡 %d' % (len(noimg), len(hit_noimg)))
    print('有图无数据卡 %d，其中 mse 有同名卡 %d' % (len(nodata), len(hit_nodata)))

    print('\n--- 有图无数据 且 mse 命中（前 8）---')
    for c in hit_nodata[:8]:
        m = index[c['name'].strip()]['cards'][0]
        print(c['name'], '| mse type', clean(m.get('type', '')), '| mana', clean(m.get('mana', '')),
              '| rare', clean(m.get('byd rarity', '')), '| class', clean(m.get('byd class', '')))

    print('\n--- 无图 且 mse 命中（前 8）---')
    for c in hit_noimg[:8]:
        m = index[c['name'].strip()]['cards'][0]
        print(c['name'], '| image字段', m.get('image'), '| mse type', clean(m.get('type', '')))

    # mse 里带内嵌图片的卡数量
    withimg = sum(1 for n, r in index.items() if any(x.get('image') for x in r['cards']))
    print('\nmse 中带 image 字段的卡名数', withimg)

    json.dump({'names': sorted(index.keys())}, open(os.path.join(ROOT, 'SV-BYD', '_build', 'mse_names.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main()
