# -*- coding: utf-8 -*-
"""
用 v8 遮罩把卡面输出为「透明背景 WebP」(RGBA)，供深色主题下卡牌悬浮显示。

与 card_cutter.cut_face 的唯一区别：不合成白底，而是把遮罩当作 alpha，
裁到遮罩 bbox。输出 <id>_<n>.webp，并更新 cards.json / cards.js 的 face 字段。
"""
import os, sys, json, glob
from concurrent.futures import ThreadPoolExecutor, as_completed

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import card_cutter as CC

SITE = os.path.normpath(os.path.join(HERE, '..', '..', 'site'))
FACE_DIR = os.path.join(SITE, 'cardface')
os.makedirs(FACE_DIR, exist_ok=True)

VALID_TYPE = set(CC.TYPE_KEYS)
VALID_RARE = set(CC.RARE_KEYS)


def cut_alpha(pic, kind, rare):
    """返回透明背景 RGBA 卡面（裁到卡面 bbox）。逻辑对齐 card_cutter.cut_face。"""
    mask, ecx, ecy, er = CC.get_template(kind, rare)
    w, h = pic.size
    if (w, h) == (CC.CANVAS_W, CC.CANVAS_H):
        m = mask
        scale = 1.0
    else:
        m = mask.resize((w, h), Image.LANCZOS)
        scale = w / float(CC.CANVAS_W)

    # 费用圆平移微调（与 v8 一致）
    ecx_s, ecy_s = ecx * scale, ecy * scale
    det = CC.find_intro_circle(pic, expected=(ecx_s, ecy_s, er * scale))
    if det is not None:
        dx = int(round(det[0] - ecx_s)); dy = int(round(det[1] - ecy_s))
        if abs(dx) <= CC.SHIFT_TOL and abs(dy) <= CC.SHIFT_TOL and (dx or dy):
            base = m
            m = Image.new('L', (w, h), 0)
            m.paste(base, (dx, dy))

    box = m.getbbox()
    if not box:
        raise RuntimeError('遮罩无有效区域')
    rgba = pic.convert('RGBA')
    rgba.putalpha(m)
    return rgba.crop(box)


def process(src, dst, kind, rare):
    with Image.open(src) as im0:
        pic = im0.convert('RGB')
    if kind == 'auto':
        hint = CC.name_hint(src)
        kind = hint[0] if (hint and hint[0]) else CC.guess_type(pic)
    if rare == 'auto':
        hint = CC.name_hint(src)
        rare = hint[1] if (hint and hint[1]) else CC.guess_rare(pic, kind)
    face = cut_alpha(pic, kind, rare)
    face.save(dst, 'WEBP', quality=88, method=6)
    return face.size


def main():
    d = json.load(open(os.path.join(SITE, 'data', 'cards.json'), encoding='utf-8'))
    jobs = []
    for c in d['cards']:
        tp = c.get('type') if c.get('type') in VALID_TYPE else 'auto'
        rr = c.get('rare') if c.get('rare') in VALID_RARE else 'auto'
        for n, im in enumerate(c['images']):
            src = os.path.join(SITE, im['img'])
            dst = os.path.join(FACE_DIR, '%s_%d.webp' % (c['id'], n))
            jobs.append((src, dst, tp, rr))
    print('待生成 %d 张透明卡面' % len(jobs))

    ok = fail = 0
    def work(j):
        try:
            process(*j); return ('ok', j[1], '')
        except Exception as e:
            return ('fail', j[1], str(e))

    with ThreadPoolExecutor(max_workers=4) as ex:
        for fut in as_completed([ex.submit(work, j) for j in jobs]):
            st, name, err = fut.result()
            if st == 'ok':
                ok += 1
            else:
                fail += 1
                print('  失败:', os.path.basename(name), err)
    print('完成 成功%d 失败%d' % (ok, fail))
    print('webp 总数', len(glob.glob(os.path.join(FACE_DIR, '*.webp'))))


if __name__ == '__main__':
    main()
