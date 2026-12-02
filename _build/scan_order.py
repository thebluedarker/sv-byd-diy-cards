# -*- coding: utf-8 -*-
import json, re, os
p = os.path.expandvars(r'%APPDATA%/Godot/app_userdata/欧丝的印卡机/cardlist.json')
raw = json.load(open(p, encoding='utf-8'))['card_list']
want = {'剑之魔法少女', '绝望奇美拉', '夜空下的泡沫'}
for c in raw:
    n = c.get('cardName', '').strip()
    if n in want:
        print('=====', n)
        for k in ('d1', 'd2', 'ev', 'super', 'cre'):
            chk = c.get(k + '_check', True if k == 'd1' else False)
            v = c.get(k + '_edit', '') or ''
            if v:
                v = re.sub(r'\[/?colou?r[^\]]*\]', '', v)
                v = re.sub(r'\[/?font[^\]]*\]', '', v)
                print(' [%s] check=%s\n   %s' % (k, chk, v.replace('\n', '\n   ')))
