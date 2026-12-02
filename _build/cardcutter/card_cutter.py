# -*- coding: utf-8 -*-
"""
BYD 卡面裁剪器 v8 —— 纯几何裁剪（权威版式参数，无任何颜色判断）

v7 及之前的问题
----------------
  模板只由印卡机「卡框素材 (edging)」的轮廓构成，但介绍图里的攻击菱形、
  生命值盾、费用圆是三个独立覆盖层素材 (ap_cover / cost_cover)，位置由
  main.tscn 场景配置决定 —— 与卡框素材上的装饰缺口不一致，导致盾牌右尖、
  菱形左尖被模板边界切掉，只能靠颜色侵蚀打补丁，越打越复杂。

v8 方案：直接从印卡机工程场景配置取权威几何
--------------------------------------------
  main.tscn / card_panel.gd 明确定义（1920x1080 画布）：
    - 卡片面板 Card: (132,211)-(684,944)，552x733
    - edging 素材 1410x1873，scale 0.391 贴 Card 原点（法术 0.391+(0,33)、
      护符 0.373+(0,6)）
    - cost_cover (326x433) / ap_cover (326x433) 拉伸至整卡矩形
  build_templates_v8.py 据此合成 12 套 1920x1080 灰度 alpha 遮罩
  （卡框 alpha ∪ 内孔填实 ∪ 费用圆 ∪ 攻防菱形），模板边界即素材自带
  抗锯齿边缘，裁出的卡面边缘平滑无毛刺。

  裁剪流程：遮罩按图片尺寸等比缩放 -> 贴到图片坐标 -> （可选）按检测到的
  绿色费用圆做平移微调 -> 白底合成 -> 裁到边界。
  全程零颜色判断、零侵蚀 —— 不误删卡面，也不留背景。

用法
----
  单张:
      python card_cutter.py one <介绍图> [--type auto|随从|法术|护符]
                              [--rare auto|铜|银|金|虹] [--out 输出.png]
  批量:
      python card_cutter.py batch <输入目录> [--out 输出目录]
                              [--jobs 4] [--overwrite] [--limit N]

自包含：只依赖 Pillow，遮罩在 templates12_v8/。
"""
import os
import sys
import json
import re
import argparse
import glob
from concurrent.futures import ThreadPoolExecutor, as_completed

from PIL import Image, ImageChops, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
TPL_DIR = os.path.join(HERE, 'templates12_v8')

TYPE_KEYS = ['随从', '法术', '护符']
RARE_KEYS = ['铜', '银', '金', '虹']
IMAGE_EXTS = ('.png', '.jpg', '.jpeg', '.webp')

# 中文 -> 素材命名映射
_KIND_EN = {'随从': 'unit', '法术': 'spell', '护符': 'amulet'}
_RARE_EN = {'铜': 'brone', '银': 'silver', '金': 'gold', '虹': 'legend'}

# 权威版式（1920x1080 画布）：卡片面板与期望费用圆（由 cost_cover 推得）
CANVAS_W, CANVAS_H = 1920, 1080
CARD = (132, 211, 684, 944)
SHIFT_TOL = 14   # 费用圆检测偏移超过该像素则不信任检测，保持默认对齐


# ---------------- 模板 ----------------
_TPL_META = None
_TPL_CACHE = {}


def load_meta():
    global _TPL_META
    if _TPL_META is None:
        with open(os.path.join(TPL_DIR, 'meta.json'), encoding='utf-8') as f:
            _TPL_META = json.load(f)
    return _TPL_META


def get_template(kind, rare):
    """返回 (mask, cx, cy, r)。mask 为 1920x1080 画布坐标系灰度 alpha。"""
    key = _KIND_EN[kind] + '_' + _RARE_EN[rare]
    m = load_meta().get(key)
    if not m:
        raise RuntimeError('缺少模板: ' + key)
    if key not in _TPL_CACHE:
        mask = Image.open(os.path.join(TPL_DIR, m['mask'])).convert('L')
        cx, cy, r = m['circle']
        _TPL_CACHE[key] = (mask, cx, cy, r)
    return _TPL_CACHE[key]


# ---------------- 费用圆定位（仅用于平移微调） ----------------
from collections import deque


def _green_circle(im, box):
    """
    在窗口内找绿色费用圆：用「最大绿色连通域」而不是整体 bbox。
    返回 (cx, cy, r, 像素数)。
    """
    px = im.convert('RGB').load()
    x0, y0, x1, y1 = [int(v) for v in box]
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(im.width, x1), min(im.height, y1)
    green = set()
    for y in range(y0, y1, 2):
        for x in range(x0, x1, 2):
            r, g, b = px[x, y]
            if g > 90 and r < 130 and b < 130 and g > r * 1.3 and g > b * 1.3:
                green.add((x, y))
    if not green:
        return None
    best = []
    seen = set()
    for seed in green:
        if seed in seen:
            continue
        q = deque([seed]); seen.add(seed); comp = []
        while q:
            x, y = q.popleft(); comp.append((x, y))
            for dx, dy in ((2, 0), (-2, 0), (0, 2), (0, -2)):
                nb = (x + dx, y + dy)
                if nb in green and nb not in seen:
                    seen.add(nb); q.append(nb)
        if len(comp) > len(best):
            best = comp
    if not best:
        return None
    xs = [p[0] for p in best]; ys = [p[1] for p in best]
    return ((min(xs) + max(xs)) / 2.0,
            (min(ys) + max(ys)) / 2.0,
            ((max(xs) - min(xs)) + (max(ys) - min(ys))) / 4.0,
            len(best))


def find_intro_circle(im, expected=None):
    """定位费用圆。expected=(cx,cy,r) 时在期望位置附近小窗口搜索。"""
    if expected:
        ecx, ecy, er = expected
        win = er * 1.2
        c = _green_circle(im, (ecx - win, ecy - win, ecx + win, ecy + win))
        if c is not None and abs(c[0] - ecx) <= SHIFT_TOL and abs(c[1] - ecy) <= SHIFT_TOL:
            return c[:3]
        return (ecx, ecy, er)
    # 无期望值时的全图兜底（旧接口兼容）
    w, h = im.size
    cx, cy = 0.102 * w, 0.285 * h
    win = 0.029 * w * 2.0
    c = _green_circle(im, (cx - win, cy - win, cx + win, cy + win))
    return c[:3] if c else None


# ---------------- 核心抠图（纯几何） ----------------
def cut_face(pic, kind, rare, return_diag=False):
    mask, ecx, ecy, er = get_template(kind, rare)
    w, h = pic.size

    # 1) 遮罩缩放到图片尺寸（非 1920x1080 时按宽高比缩放）
    if (w, h) == (CANVAS_W, CANVAS_H):
        m = mask
        scale = 1.0
    else:
        m = mask.resize((w, h), Image.LANCZOS)
        scale = w / float(CANVAS_W)

    # 2) 平移微调：检测费用圆，与期望位置偏差在容差内则整体平移遮罩
    shift = (0, 0)
    ecx_s = ecx * scale
    ecy_s = ecy * scale
    det = find_intro_circle(pic, expected=(ecx_s, ecy_s, er * scale))
    if det is not None:
        dx = int(round(det[0] - ecx_s))
        dy = int(round(det[1] - ecy_s))
        if abs(dx) <= SHIFT_TOL and abs(dy) <= SHIFT_TOL and (dx or dy):
            base = m
            m = Image.new('L', (w, h), 0)
            m.paste(base, (dx, dy))
            shift = (dx, dy)

    # 3) 白底合成（灰度 alpha 贴图，边缘保留素材抗锯齿）
    box = m.getbbox()
    if not box:
        raise RuntimeError('遮罩无有效区域')
    out = Image.new('RGB', (w, h), 'white')
    out.paste(pic.convert('RGB'), (0, 0), m)
    face = out.crop(box)

    if return_diag:
        diag = dict(kind=kind, rare=rare, shift=shift, face_size=face.size)
        return face, diag
    return face


# ---------------- 类型 / 稀有度 识别 ----------------
def _norm_name(s):
    s = (s or '').strip()
    s = re.sub(r'[vV]er[\s]*[\d.]+', '', s)
    s = re.sub(r'[（(].*?[）)]', '', s)
    s = re.sub(r'\s+', '', s).replace('　', '')
    return s


_NAME_INFO = None


def build_name_map():
    """卡名 -> (类型, 稀有度)，来自 site/data/cards.json。"""
    global _NAME_INFO
    if _NAME_INFO is not None:
        return _NAME_INFO
    _NAME_INFO = {}
    for cand in [os.path.join(HERE, '..', '..', 'site', 'data', 'cards.json'),
                 os.path.join(HERE, '..', 'site', 'data', 'cards.json')]:
        if os.path.exists(cand):
            try:
                d = json.load(open(cand, encoding='utf-8'))
                for c in d.get('cards', []):
                    nm = _norm_name(c.get('name'))
                    tp, rr = c.get('type'), c.get('rare')
                    if nm and tp in TYPE_KEYS and rr in RARE_KEYS:
                        _NAME_INFO[nm] = (tp, rr)
                break
            except Exception:
                pass
    return _NAME_INFO


def name_hint(path):
    base = os.path.splitext(os.path.basename(path))[0]
    key = _norm_name(base)
    m = build_name_map()
    if key in m:
        return m[key]
    for nm, info in m.items():
        if len(nm) >= 3 and nm in key:
            return info
    tp = None
    if '法术' in base: tp = '法术'
    elif '护符' in base: tp = '护符'
    elif '随从' in base: tp = '随从'
    return (tp, None)


def guess_type(pic):
    """图像兜底判类型（比例不变，任意尺寸可用）。
    """
    px = pic.convert('RGB').load()
    w, h = pic.size
    sc = w / 1920.0
    bx0, bx1 = int(w * 0.065), int(w * 0.36)
    by0, by1 = int(h * 0.19), int(h * 0.88)
    bw, bh = bx1 - bx0, by1 - by0
    zones = {
        'atk': (bx0, by1 - int(bh * 0.20), bx0 + int(bw * 0.28), by1),
        'hp': (bx1 - int(bw * 0.28), by1 - int(bh * 0.20), bx1, by1),
    }
    ratio = {}
    for k, (x0, y0, x1, y1) in zones.items():
        blue = red = tot = 0
        for y in range(y0, y1, 2):
            for x in range(x0, x1, 2):
                r, g, b = px[x, y]
                tot += 1
                if b > 120 and b > r * 1.6 and b > g * 1.4 and r < 80:
                    blue += 1
                if r > 130 and r > g * 1.7 and r > b * 1.5 and g < 80:
                    red += 1
        ratio[k] = (blue / tot if tot else 0, red / tot if tot else 0)
    if ratio['atk'][0] > 0.15 and ratio['hp'][1] > 0.15:
        return '随从'

    # 护符尖顶检验：护符框拱线上方有超出拱线的尖顶装饰，法术没有。
    # 中央区命中率高且显著高于两侧（排除均匀亮背景）。
    # 实测 223 张已知类型卡准确率 98.7%。
    def hit_ratio(xa, xb, ya, yb):
        hit = tot = 0
        for y in range(int(ya * sc), min(int(yb * sc), h)):
            for x in range(int(xa * sc), int(xb * sc)):
                r, g, b = px[x, y]
                tot += 1
                if (r + g + b) / 3 > 110 and r >= b - 25:
                    hit += 1
        return hit / tot if tot else 0

    c = hit_ratio(380, 436, 203, 240)
    s = (hit_ratio(355, 375, 203, 240) + hit_ratio(445, 465, 203, 240)) / 2
    return '护符' if (c > 0.10 and c > s + 0.15) else '法术'


def guess_rare(pic, kind):
    """框色判稀有度（兜底，用于 cards.json 缺失的卡）。

    原理：采样卡框描边带（遮罩边界内侧环带）的高亮像素，
      - warm（暖色 r>b+25 且 r>150）占比 >0.6：铜或金，按暖像素红绿差细分
      - 否则 purple（紫光泽 b>g+12 且 r>g 且 b>140）占比 >0.14：虹
      - 其余：银
    采样基底用 4 种稀有度遮罩的交集，保证任何稀有度都落在卡框上。
    """
    inter = None
    for r in RARE_KEYS:
        m = get_template(kind, r)[0]
        m = m.resize(pic.size, Image.LANCZOS) if m.size != pic.size else m
        inter = m if inter is None else ImageChops.darker(inter, m)
    er = inter.point(lambda v: 255 if v > 128 else 0).filter(ImageFilter.MinFilter(13))
    band = ImageChops.subtract(inter.point(lambda v: 255 if v > 128 else 0), er)
    bb = band.getbbox()
    if not bb:
        return '银'
    band = band.crop(bb)
    rgb = pic.convert('RGB').crop(bb)

    rgba = rgb.copy()
    rgba.putalpha(band)
    warm = purple = n = 0
    sr = sg = sb = 0
    for pr, pg, pb, pa in rgba.getdata():
        if pa < 128:
            continue
        lum = (pr + pg + pb) / 3
        if lum <= 110:
            continue
        n += 1
        if pr > pb + 25 and pr > 150:
            warm += 1
            sr += pr; sg += pg; sb += pb
        elif pb > pg + 12 and pr > pg and pb > 140:
            purple += 1
    if not n:
        return '银'
    fw = warm / n
    fp = purple / n
    if fw > 0.6:
        # 铜：红绿差大 (H≈28°)；金：偏黄 (H≈45°)
        if warm:
            mr, mg, mb = sr / warm, sg / warm, sb / warm
            return '铜' if (mr - mg) > (mr - mb) * 0.38 else '金'
        return '铜'
    return '虹' if fp > 0.14 else '银'


# ---------------- 对外主流程 ----------------
def process_one(src, kind='auto', rare='auto', dst=None, verbose=False):
    with Image.open(src) as im0:
        pic = im0.convert('RGB')

    hint = name_hint(src)
    if kind == 'auto':
        chosen = (hint[0] if hint and hint[0] else guess_type(pic))
    else:
        chosen = kind
    if rare == 'auto':
        if hint and hint[1]:
            chosen_rare = hint[1]
        else:
            chosen_rare = guess_rare(pic, chosen)
    else:
        chosen_rare = rare

    face, diag = cut_face(pic, chosen, chosen_rare, return_diag=True)
    if dst:
        os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
        ext = os.path.splitext(dst)[1].lower()
        if ext in ('.jpg', '.jpeg'):
            face.save(dst, 'JPEG', quality=95, optimize=True)
        else:
            face.save(dst)
    diag['src'] = src
    diag['dst'] = dst
    if verbose:
        print('  [%s/%s] shift=%s face=%s' %
              (chosen, chosen_rare, diag['shift'], diag['face_size']))
    return face, diag


def cmd_one(args):
    dst = args.out or os.path.join(os.path.dirname(os.path.abspath(args.image)),
                                   os.path.splitext(os.path.basename(args.image))[0] + '_卡面.png')
    face, diag = process_one(args.image, args.type, args.rare, dst, verbose=True)
    print('\n类型/稀有度: %s / %s' % (diag['kind'], diag['rare']))
    print('平移微调:', diag['shift'])
    print('输出:', dst, ' 尺寸:', face.size)


def cmd_batch(args):
    files = []
    for ext in IMAGE_EXTS:
        files += glob.glob(os.path.join(args.input, '**', '*' + ext), recursive=True)
    files = sorted(set(files))
    if args.limit:
        files = files[:args.limit]
    print('找到 %d 张介绍图' % len(files))
    os.makedirs(args.out, exist_ok=True)

    ok = fail = skip = 0
    def work(src):
        rel = os.path.relpath(src, args.input)
        base = os.path.splitext(rel)[0].replace('\\', '/').replace('/', '__')
        dst = os.path.join(args.out, base + '.png')
        if os.path.exists(dst) and not args.overwrite:
            return ('skip', rel, '')
        try:
            process_one(src, args.type, args.rare, dst)
            return ('ok', rel, '')
        except Exception as e:
            return ('fail', rel, str(e))

    with ThreadPoolExecutor(max_workers=args.jobs) as ex:
        futs = [ex.submit(work, f) for f in files]
        for fut in as_completed(futs):
            st, rel, err = fut.result()
            if st == 'ok': ok += 1
            elif st == 'skip': skip += 1
            else:
                fail += 1
                print('  失败:', rel, '->', err)
    print('\n完成: 成功 %d / 跳过 %d / 失败 %d' % (ok, skip, fail))
    print('输出目录:', os.path.abspath(args.out))


def main():
    ap = argparse.ArgumentParser(description='BYD 卡面裁剪器 v8：纯几何裁剪')
    sub = ap.add_subparsers(dest='cmd')

    p1 = sub.add_parser('one', help='单张调试')
    p1.add_argument('image')
    p1.add_argument('--type', default='auto', choices=['auto'] + TYPE_KEYS)
    p1.add_argument('--rare', default='auto', choices=['auto'] + RARE_KEYS)
    p1.add_argument('--out', default=None)
    p1.set_defaults(func=cmd_one)

    p2 = sub.add_parser('batch', help='批量裁剪')
    p2.add_argument('input')
    p2.add_argument('--out', default='cardface_new')
    p2.add_argument('--type', default='auto', choices=['auto'] + TYPE_KEYS)
    p2.add_argument('--rare', default='auto', choices=['auto'] + RARE_KEYS)
    p2.add_argument('--jobs', type=int, default=4)
    p2.add_argument('--overwrite', action='store_true')
    p2.add_argument('--limit', type=int, default=0)
    p2.set_defaults(func=cmd_batch)

    args = ap.parse_args()
    if not getattr(args, 'cmd', None):
        ap.print_help()
        return
    args.func(args)


if __name__ == '__main__':
    main()
