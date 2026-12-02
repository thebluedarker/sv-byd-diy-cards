# -*- coding: utf-8 -*-
"""
基于印卡机卡框素材，从16:9介绍图中抠出竖版卡面（白底、完整不规则轮廓）。

核心：介绍图卡面本身就是用印卡机 edging 卡框素材渲染的，形状完全一致。
因此直接用卡框素材的 alpha 作为 mask 形状来源，不靠参数猜测收缩量。

三类卡框轮廓不同：
  unit   随从：拱顶 + 左上费用圆 + 底部左右双菱形(攻击/生命)
  spell  法术：平顶 + 左上费用圆 + 底部单菱形
  amulet 护符：中央尖顶拱 + 左上费用圆 + 底部单菱形

mask 生成：卡框 alpha 是镂空边框(内部插画区透明、四角透明)。
  从图像外围 floodfill 背景=128，再取反(非128→255) => 被边框包围的封闭区
  (插画区) + 费用圆 + 菱形 全部填实，四角及拱顶两侧凹陷保持透明。

对齐：自动检测"绿色费用圆"的圆心与半径(模板 + 介绍图都检测)，
  以圆心重合、半径比确定缩放与平移。不做任何 ADJ 收缩 / ERODE 腐蚀，
  避免菱形尖角被切(旧版过度裁剪的根因)。

输出 site/cardface/<id>_<n>.jpg，更新 cards.json/cards.js 的 face 字段。
"""
import json, os, glob
from PIL import Image, ImageDraw

SITE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'site')
FACE_DIR = os.path.join(SITE, 'cardface')
BUILD = os.path.dirname(os.path.abspath(__file__))
EDGING = os.path.join(os.path.dirname(SITE), '印卡机项目', 'img', 'edging')
os.makedirs(FACE_DIR, exist_ok=True)

TYPE_MAP = {'随从': 'unit', '法术': 'spell', '护符': 'amulet'}


def find_green_circle(im):
    """
    返回介绍图费用圆的 (cx, cy, r)。

    费用圆由印卡机布局固定：位置/半径只取决于图片宽高，与卡图内容无关。
    不能用绿色像素 bbox 求半径(插画里的绿色会误检导致 bbox 变大、mask 放大)。
    颜色只用来确认圆的存在，尺寸用固定布局值。
      1400x788 -> 圆心(143,224) 半径40
      1270x715 -> 按比例 (130,203) 半径36
    """
    px = im.convert('RGB').load()
    w, h = im.size
    # 只在费用圆的小邻域内确认绿色存在(排除插画绿色)
    base_cx, base_cy, base_r = 143.0, 224.0, 40.0
    sw, sh = w / 1400.0, h / 788.0
    ex, ey, er = base_cx * sw, base_cy * sh, base_r * sw
    g = 0
    x0, x1 = max(0, int(ex - er)), min(w, int(ex + er))
    y0, y1 = max(0, int(ey - er)), min(h, int(ey + er))
    for y in range(y0, y1, 2):
        for x in range(x0, x1, 2):
            r, gg, b = px[x, y]
            if gg > 105 and r < 100 and b < 100 and gg > r * 1.45 and gg > b * 1.45:
                g += 1
    if g < 5:
        return None
    return (ex, ey, er)


def build_solid_mask(kind):
    """从 legend 卡框 alpha 生成实心卡面 mask（白=卡面，黑=背景）。"""
    src = os.path.join(EDGING, '%s_legend.png' % kind)
    im = Image.open(src).convert('RGBA')
    a = im.getchannel('A')
    w, h = a.size
    binim = a.point(lambda v: 255 if v > 40 else 0)
    # 从外围多个种子灌充背景为 128
    seeds = [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1),
             (w // 2, 0), (w // 2, h - 1), (0, h // 2), (w - 1, h // 2)]
    for sx, sy in seeds:
        if binim.getpixel((sx, sy)) == 0:
            ImageDraw.floodfill(binim, (sx, sy), 128, thresh=10)
    out = Image.new('L', (w, h), 0)
    op = out.load(); bp = binim.load()
    for y in range(h):
        for x in range(w):
            if bp[x, y] != 128:
                op[x, y] = 255
    return out


# 卡框模板费用圆：从 legend 素材实测得到（模板是独立素材，不套介绍图布局公式）
TPL_CIRCLE = {
    'unit':   (166.0, 250.0, 142.0),
    'spell':  (166.0, 167.0, 141.5),
    'amulet': (176.0, 250.0, 149.0),
}

MASK = {k: build_solid_mask(k) for k in ('unit', 'spell', 'amulet')}


def edge_score(pic, kind):
    """未知类型时评分：mask 边界内侧像素越亮(越像卡面描边)越贴合。"""
    M = MASK[kind]
    tc = TPL_CIRCLE[kind]
    ic = find_green_circle(pic)
    if not ic or not tc:
        return -1
    w, h = pic.size
    s = ic[2] / tc[2]
    nw, nh = int(M.width * s), int(M.height * s)
    m = M.resize((nw, nh), Image.LANCZOS).point(lambda v: 255 if v > 128 else 0)
    ox = int(ic[0] - tc[0] * s); oy = int(ic[1] - tc[1] * s)
    full = Image.new('L', (w, h), 0); full.paste(m, (ox, oy))
    px = pic.convert('RGB').load(); mp = full.load()
    dark = total = 0; step = 4
    for y in range(0, h, step):
        for x in range(0, w, step):
            if mp[x, y] > 128:
                nb = False
                for dx, dy in [(step, 0), (0, step), (-step, 0), (0, -step)]:
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < w and 0 <= ny < h and mp[nx, ny] < 128:
                        nb = True; break
                if nb:
                    rr, gg, bb = px[x, y]
                    dark += (rr + gg + bb) / 3; total += 1
    return dark / total if total else -1


def pick_kind(pic, declared):
    if declared in TYPE_MAP:
        return TYPE_MAP[declared]
    scores = {k: edge_score(pic, k) for k in MASK}
    return max(scores, key=scores.get)


def cut_kind(pic, kind):
    """按类型抠图，返回裁好的卡面图。"""
    M = MASK[kind]
    tc = TPL_CIRCLE[kind]
    ic = find_green_circle(pic)
    w, h = pic.size
    if ic:
        s = ic[2] / tc[2]
        cx, cy = ic[0], ic[1]
    else:
        # 兜底：按宽度比例
        scale_w = w / 1400.0
        s = scale_w
        cx, cy = 143 * scale_w, 224 * scale_w
    nw, nh = max(1, int(M.width * s)), max(1, int(M.height * s))
    m = M.resize((nw, nh), Image.LANCZOS).point(lambda v: 255 if v > 128 else 0)
    ox = int(cx - tc[0] * s); oy = int(cy - tc[1] * s)
    full = Image.new('L', (w, h), 0); full.paste(m, (ox, oy))
    box = full.getbbox()   # PIL 内置，远快于逐像素循环
    if not box:
        return pic.copy()
    out = Image.new('RGB', (w, h), 'white')
    out.paste(pic, (0, 0), full)
    return out.crop(box)


def add_face(card):
    out = []
    declared = card.get('type', '')
    for n, im in enumerate(card['images']):
        src = os.path.join(SITE, im['img'])
        dst_name = "%s_%d.jpg" % (card['id'], n)
        dst = os.path.join(FACE_DIR, dst_name)
        try:
            with Image.open(src) as pic0:
                pic = pic0.convert('RGB')
                kind = pick_kind(pic, declared)
                face = cut_kind(pic, kind)
                face.save(dst, 'JPEG', quality=92, optimize=True)
        except Exception as e:
            print('CUT ERROR', src, e)
        out.append('cardface/' + dst_name)
    return out


def process(path, is_js):
    if is_js:
        s = open(path, encoding='utf-8').read()
        d = json.loads(s[len('window.CARD_DATA='):].rstrip(';'))
    else:
        d = json.load(open(path, encoding='utf-8'))
    n = 0
    for c in d['cards']:
        faces = add_face(c)
        for im, f in zip(c['images'], faces):
            im['face'] = f
        n += 1
    with open(path, 'w', encoding='utf-8') as f:
        if is_js:
            f.write('window.CARD_DATA=')
        json.dump(d, f, ensure_ascii=False, separators=(',', ':'))
        if is_js:
            f.write(';')
    return n


if __name__ == '__main__':
    print('TPL circles:', TPL_CIRCLE)
    print('json cards:', process(os.path.join(SITE, 'data', 'cards.json'), False))
    print('js cards:', process(os.path.join(SITE, 'data', 'cards.js'), True))
    print('face images:', len(glob.glob(os.path.join(FACE_DIR, '*.jpg'))))
