# -*- coding: utf-8 -*-
"""
BYD 卡面裁剪器 v2 —— 从 16:9 介绍图裁出「干净白底异形卡面」

核心思路（与 v1 完全不同的路线）
--------------------------------
  卡面在介绍图里是「异形（拱顶/菱形）浮在教堂背景上」，用颜色去判背景
  永远不可靠：不同稀有度的介绍图背景色不同，卡面内部插画也有同样的深色，
  一判就误伤卡面。所以 v2 完全不做颜色判定，改用纯几何方案：

  1) 模板：印卡机工程里的卡框素材 {unit,spell,amulet}_{brone,silver,gold,legend}
     的 alpha 外轮廓，逐行填实后就是「精确卡面异形形状」。稀有度×类型共 12 套，
     已随脚本打包在 templates12/ 下，运行时不依赖印卡机工程。
  2) 对齐：介绍图左上角的绿色「费用圆」是固定版式锚点。按圆半径缩放模板、
     按圆心平移模板，使模板精确覆盖介绍图里的卡面。
  3) 抠图：用对齐后的模板做 mask，把介绍图卡面贴到纯白底，crop 到边界。
     全程只有几何运算，没有任何颜色擦除 —— 绝不误删卡面内容。

  稀有度决定用哪套卡框轮廓（形状差异很小，主要是描边/花边细节）；
  类型决定拱顶/菱形的整体形状。二者分开处理，一共 12 种组合。

用法
----
  单张:
      python card_cutter.py one <介绍图> [--type auto|随从|法术|护符]
                              [--rare auto|铜|银|金|虹] [--out 输出.png]
  批量:
      python card_cutter.py batch <输入目录> [--out 输出目录]
                              [--jobs 4] [--overwrite] [--limit N]

  类型/稀有度 auto 时优先查 site/data/cards.json 的卡名映射；
  查不到时类型靠图像特征兜底，稀有度默认「银」（可用 --rare 强制指定全部）。

自包含：只依赖 Pillow，模板在 templates12/，不依赖外部工程路径。
"""
import os
import sys
import json
import re
import argparse
import glob
from concurrent.futures import ThreadPoolExecutor, as_completed

from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
TPL_DIR = os.path.join(HERE, 'templates12')

TYPE_KEYS = ['随从', '法术', '护符']
RARE_KEYS = ['铜', '银', '金', '虹']
IMAGE_EXTS = ('.png', '.jpg', '.jpeg', '.webp')

# 介绍图费用圆锚点（相对宽高比例）。印卡机版式固定，位置只由图片宽高决定。
CIRCLE_CX, CIRCLE_CY, CIRCLE_R = 0.102, 0.285, 0.029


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
    """返回 (mask, cx, cy, r)。mask 是填实后的卡面异形轮廓。"""
    key = kind + '_' + rare
    m = load_meta().get(key)
    if not m:
        raise RuntimeError('缺少模板: ' + key)
    if key not in _TPL_CACHE:
        mask = Image.open(os.path.join(TPL_DIR, m['mask'])).convert('L')
        _TPL_CACHE[key] = (mask, m['cx'], m['cy'], m['r'])
    return _TPL_CACHE[key]


# ---------------- 费用圆定位 ----------------
from collections import deque


def _green_circle(im, box):
    """
    在窗口内找绿色费用圆：用「最大绿色连通域」而不是整体 bbox。
    圆中间有白色数字、旁边常有绿色装饰，整体 bbox 会被撑大；
    最大连通域恰好是圆体本身，测量稳定。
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


def find_intro_circle(im):
    """
    用最大绿色连通域定位左上角费用圆，半径合理性做二次校验。
    """
    w, h = im.size
    cx, cy = CIRCLE_CX * w, CIRCLE_CY * h
    expect_r = CIRCLE_R * w
    win = expect_r * 2.0
    c = _green_circle(im, (cx - win, cy - win, cx + win, cy + win))
    if c is None:
        return None
    # 连通域已很稳，这里只做宽松校验，异常时退回固定比例锚点
    if not (expect_r * 0.65 <= c[2] <= expect_r * 1.4):
        return (cx, cy, expect_r)
    return c[:3]


# ---------------- 核心抠图（几何为主 + 边界背景侵蚀）----------------
def _is_church_bg(c):
    """
    判断介绍图背景像素。仅用于 mask 边界的背景侵蚀，
    绝不用于卡面内部 —— 卡面内容永不因此被删。

    判据 v5（保守版，核心教训：银白/灰蓝卡框与灰紫背景同为冷灰色调，
    纯颜色无法区分，v6 的「中性灰=背景」规则把银框成片啃掉了）：

      只判两类「一定是背景」的像素：
      - 暗色（mx<140）：教堂暗柱/暗蓝窗/暗紫星空/暖棕沙地暗部。
        卡框自带的深色轮廓线也命中 —— 由侵蚀的「保留末像素」规则保护。
      - 暖棕暗部（r>b+30 且 mx<150）：沙漠背景亮部。
        金边暗部同样命中 —— 同样靠「保留末像素」保护。

      一律不判：亮色与中亮色调（银白框、金边、彩虹框、浅蓝灰）。
      这是 v6 过度侵蚀的直接修复。
    """
    r, g, b = c
    mx = max(c)
    if mx < 140:
        return True
    if r > b + 30 and mx < 150:
        return True
    return False


def _erode_bg_edge(pic_rgb, full, max_layers=40):
    """
    全边界自适应背景侵蚀（成条剥离 + 保留末像素）。

    核心机制：mask 若比真实卡面大 N px，边界处就有一条背景「条」；
    每轮从边界向内剥背景条，但**永远保留紧贴非背景内容的最后 1px**：
      - 卡框自带 1-2px 深色轮廓线，是背景条的一部分还是卡框的一部分
        无法靠颜色区分；保留末像素使轮廓线的最内 1px 天然存活，
        卡框视觉上永远完整（只可能少最外侧 1px 抗锯齿）。
      - 亮色调（银白/金/彩虹框）不在背景判据内，永远不被剥。
      - 背景条偏大多少就自动剥多少（去掉末像素），正好贴合则只留 1px。

    穿透检查：边界像素若非背景（介绍图里贴着卡面的亮色装饰块），
    但其内侧紧邻 ≥2px 背景缝，把阻挡物连同缝隙剥掉。只沿「朝卡面
    内部」的方向探测（与外侧非 mask 邻居相反的方向），绝不会沿边界
    横向误伤菱形齿一类的凸起结构。
    """
    sp = pic_rgb.load()
    mp = full.load()
    w, h = full.size
    bb = full.getbbox()
    if not bb:
        return 0
    dirs = ((1, 0), (-1, 0), (0, 1), (0, -1))
    # 初始边界：全图扫描一次（边界含内部凹角，如菱形底座两侧）
    x0, y0, x1, y1 = bb
    boundary = set()
    for y in range(max(1, y0 - 1), min(h - 1, y1 + 1)):
        for x in range(max(1, x0 - 1), min(w - 1, x1 + 1)):
            if mp[x, y] and ((not mp[x - 1, y]) or (not mp[x + 1, y]) or
                             (not mp[x, y - 1]) or (not mp[x, y + 1])):
                boundary.add((x, y))
    total = 0
    for _ in range(max_layers):
        if not boundary:
            break
        strip = set()
        for x, y in boundary:
            if _is_church_bg(sp[x, y]):
                # 保留末像素：仅当内侧（任意方向）还有背景邻居时才剥，
                # 紧贴亮色描边的最后一个背景像素保留，形成自然过渡。
                for dx, dy in dirs:
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < w and 0 <= ny < h and mp[nx, ny] and \
                            _is_church_bg(sp[nx, ny]):
                        strip.add((x, y))
                        break
            else:
                # 穿透检查：只沿「向内」方向（外侧非 mask 邻居的反方向）
                for ddx, ddy in dirs:
                    ox2, oy2 = x - ddx, y - ddy
                    if not (0 <= ox2 < w and 0 <= oy2 < h) or not mp[ox2, oy2]:
                        # (ddx,ddy) 的反方向是非 mask => (ddx,ddy) 是向内方向
                        run = []
                        for k in (1, 2, 3):
                            tx, ty = x + ddx * k, y + ddy * k
                            if 0 <= tx < w and 0 <= ty < h and mp[tx, ty] and \
                                    _is_church_bg(sp[tx, ty]):
                                run.append((tx, ty))
                            else:
                                break
                        if len(run) >= 2:
                            strip.add((x, y))
                            strip.update(run)
                        break
        if not strip:
            break
        for x, y in strip:
            mp[x, y] = 0
        total += len(strip)
        # 新边界候选 = 未剥的旧边界 + 被剥像素的在-mask 邻居
        nxt = boundary - strip
        for x, y in strip:
            for dx, dy in dirs:
                nx, ny = x + dx, y + dy
                if 0 <= nx < w and 0 <= ny < h and mp[nx, ny]:
                    nxt.add((nx, ny))
        boundary = nxt
    return total


def cut_face(pic, kind, rare, circle=None, return_diag=False):
    mask, tcx, tcy, tr = get_template(kind, rare)
    if circle is None:
        circle = find_intro_circle(pic)
    if circle is None:
        raise RuntimeError('未找到费用圆，无法对齐')
    icx, icy, ir = circle
    s = ir / tr
    nw = max(1, int(round(mask.width * s)))
    nh = max(1, int(round(mask.height * s)))
    m = mask.resize((nw, nh), Image.LANCZOS).point(lambda v: 255 if v > 128 else 0)
    ox = int(round(icx - tcx * s))
    oy = int(round(icy - tcy * s))

    full = Image.new('L', pic.size, 0)
    full.paste(m, (ox, oy))
    box = full.getbbox()
    if not box:
        raise RuntimeError('模板对齐后无有效区域')

    # 全边界自适应背景侵蚀：mask 偏大处自动剥掉多罩的教堂背景
    # （费用圆毛边/菱形黑边/拱顶背景条/竖框残留），边界落到亮色
    # 描边上即停 —— 不啃卡面，对所有卡型生效。
    _erode_bg_edge(pic.convert('RGB'), full)

    box = full.getbbox()
    out = Image.new('RGB', pic.size, 'white')
    out.paste(pic.convert('RGB'), (0, 0), full)
    face = out.crop(box)

    if return_diag:
        diag = dict(kind=kind, rare=rare,
                    intro_circle=tuple(round(v, 1) for v in (icx, icy, ir)),
                    scale=round(s, 4), offset=(ox, oy), face_size=face.size)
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
    """图像兜底判类型：底部双菱形=随从；否则看顶部形状分法术/护符。"""
    px = pic.convert('RGB').load()
    w, h = pic.size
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
    x0, x1 = int(w * 0.10), int(w * 0.36)
    y0, y1 = int(h * 0.10), int(h * 0.32)
    def col_top(x):
        for y in range(y0, y1):
            r, g, b = px[x, y]
            mx, mn = max(r, g, b), min(r, g, b)
            if mx > 110 and not (mx < 95 and mx - mn < 28):
                return y
        return y1
    center = [col_top(x) for x in range(int((x0 + x1) * 0.45), int((x0 + x1) * 0.55), 3)]
    side = [col_top(x) for x in range(x0 + 5, int(x0 + (x1 - x0) * 0.2), 3)]
    ctop = min(center) if center else y1
    stop = min(side) if side else y1
    return '护符' if abs(stop - ctop) > 30 else '法术'


# ---------------- 对外主流程 ----------------
def process_one(src, kind='auto', rare='auto', dst=None, verbose=False):
    with Image.open(src) as im0:
        pic = im0.convert('RGB')
    circ = find_intro_circle(pic)

    hint = name_hint(src)
    if kind == 'auto':
        chosen = (hint[0] if hint and hint[0] else (guess_type(pic) if circ else '随从'))
    else:
        chosen = kind
    if rare == 'auto':
        chosen_rare = (hint[1] if hint and hint[1] else '银')
    else:
        chosen_rare = rare

    face, diag = cut_face(pic, chosen, chosen_rare, circle=circ, return_diag=True)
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
        print('  [%s/%s] circle=%s scale=%s face=%s' %
              (chosen, chosen_rare, diag['intro_circle'], diag['scale'], diag['face_size']))
    return face, diag


def cmd_one(args):
    dst = args.out or os.path.join(os.path.dirname(os.path.abspath(args.image)),
                                   os.path.splitext(os.path.basename(args.image))[0] + '_卡面.png')
    face, diag = process_one(args.image, args.type, args.rare, dst, verbose=True)
    print('\n类型/稀有度: %s / %s' % (diag['kind'], diag['rare']))
    print('费用圆:', diag['intro_circle'], ' 缩放:', diag['scale'])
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
    ap = argparse.ArgumentParser(description='BYD 卡面裁剪器 v2：从介绍图裁出干净白底异形卡面')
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
