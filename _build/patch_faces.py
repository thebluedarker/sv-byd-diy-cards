# -*- coding: utf-8 -*-
"""只补生成缺失的 cardface 图片（复用 v3 逻辑），不重复已完成的。"""
import json, os, glob
from PIL import Image
import cut_face_v3 as C

SITE = C.SITE
FACE_DIR = C.FACE_DIR

have = set(os.path.basename(p) for p in glob.glob(os.path.join(FACE_DIR, '*.jpg')))
d = json.load(open(os.path.join(SITE, 'data', 'cards.json'), encoding='utf-8'))

patched = 0
for c in d['cards']:
    declared = c.get('type', '')
    for n, im in enumerate(c['images']):
        dst_name = "%s_%d.jpg" % (c['id'], n)
        if dst_name in have:
            continue
        src = os.path.join(SITE, im['img'])
        dst = os.path.join(FACE_DIR, dst_name)
        try:
            with Image.open(src) as pic0:
                pic = pic0.convert('RGB')
                kind = C.pick_kind(pic, declared)
                face = C.cut_kind(pic, kind)
                face.save(dst, 'JPEG', quality=92, optimize=True)
            patched += 1
        except Exception as e:
            print('PATCH ERROR', src, e)

print('patched', patched)
print('total faces', len(glob.glob(os.path.join(FACE_DIR, '*.jpg'))))
