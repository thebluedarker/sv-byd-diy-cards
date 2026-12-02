# -*- coding: utf-8 -*-
import json, os, re
p = os.path.expandvars(r'%APPDATA%/Godot/app_userdata/欧丝的印卡机/cardlist.json')
raw = json.load(open(p, encoding='utf-8'))['card_list']
want = ['不知夏', '永火恒燃', '此间亦远方', '长拥挚爱入梦', '勿洛·恐惧化身', '遗世独立的魔女', '昨夜群星', '终将远去的青鸟']
def clean(v):
    v = re.sub(r'\[img[^\]]*\]res://img/effect/detail_spit\.png\[/img\]', '╪', v)
    v = re.sub(r'\[/?colou?r[^\]]*\]', '', v)
    v = re.sub(r'\[/?font[^\]]*\]', '', v)
    return v.strip()
for c in raw:
    n = c.get('cardName', '').strip()
    if n in want:
        print('=====', n)
        for k in ('d1', 'd2', 'ev', 'super', 'cre'):
            chk = c.get(k + '_check', True if k == 'd1' else False)
            v = clean(c.get(k + '_edit', '') or '')
            if v:
                print('  [%s %s] %s' % (k, 'ON ' if chk else 'off', v.replace('\n', ' / ')[:160]))
        print('  imgs:', c.get('card_img', ''))
