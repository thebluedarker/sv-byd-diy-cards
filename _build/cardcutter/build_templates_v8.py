# -*- coding: utf-8 -*-
"""
v8 模板构建：从印卡机工程原始素材合成 1920x1080 介绍图坐标系的最终裁切遮罩。

权威几何（来自 印卡机项目/ui/main.tscn + card_panel.gd）：
  - 介绍图画布固定 1920x1080
  - 卡片面板 Card: (132,211)-(684,944)，即 552x733
  - Edging 素材(1410x1873) scale 0.391 贴 Card 原点 (随从)
    法术: scale 0.391, Card 内偏移 (0,33)；护符: scale 0.373, 偏移 (0,6)
  - cost_cover.png (326x433) / ap_cover.png (326x433) 拉伸至整卡矩形 552x733
  - ap_cover 含完整攻击菱形+生命值盾（此前模板缺角的根源：只用了 edging）

输出: templates12_v8/{kind}_{rare}.png  (L 模式 1920x1080 灰度 alpha 遮罩)
      templates12_v8/meta.json         (期望费用圆参数等)
"""
import os
import json
from collections import deque
from PIL import Image, ImageChops

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.normpath(os.path.join(HERE, '..', '..', '印卡机项目'))
OUT = os.path.join(HERE, 'templates12_v8')

CANVAS = (1920, 1080)
CARD = (132, 211, 684, 944)          # x0,y0,x1,y1
CARD_W, CARD_H = CARD[2] - CARD[0], CARD[3] - CARD[1]   # 552 x 733

EDGING = {
    'unit':   dict(scale=0.391, pos=(0, 0)),
    'spell':  dict(scale=0.391, pos=(0, 33)),
    'amulet': dict(scale=0.373, pos=(0, 6)),
}
RARES = ['brone', 'silver', 'gold', 'legend']


def fill_holes(bin_img):
    """封闭孔洞填充：从边界泛洪外部透明区，未到达的透明区=孔洞，填实。
    bin_img: L 模式 0/255。返回填实后的 L 图（原 solid 不变）。"""
    w, h = bin_img.size
    px = bin_img.load()
    visited = bytearray(w * h)
    q = deque()
    for x in range(w):
        for y in (0, h - 1):
            if px[x, y] == 0 and not visited[y * w + x]:
                visited[y * w + x] = 1
                q.append((x, y))
    for y in range(h):
        for x in (0, w - 1):
            if px[x, y] == 0 and not visited[y * w + x]:
                visited[y * w + x] = 1
                q.append((x, y))
    while q:
        x, y = q.popleft()
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < w and 0 <= ny < h:
                i = ny * w + nx
                if not visited[i] and px[nx, ny] == 0:
                    visited[i] = 1
                    q.append((nx, ny))
    out = bin_img.copy()
    op = out.load()
    for i in range(w * h):
        if not visited[i]:
            op[i % w, i // w] = 255
    return out


def edging_layer(path, scale, pos):
    """卡框层：alpha 灰度 + 内孔填实，缩放后贴到画布。返回 L 图（画布大小）。"""
    a = Image.open(path).getchannel('A')
    # 灰度 alpha，但孔洞（内部透明区）填 255
    solid = a.point(lambda v: 255 if v > 16 else 0)
    filled = fill_holes(solid)
    holes = ImageChops.subtract(filled, solid)          # 孔洞区域
    alpha = ImageChops.lighter(a, holes)                # 孔洞处=255，其余保留原 AA
    w = int(round(a.width * scale))
    h = int(round(a.height * scale))
    alpha = alpha.resize((w, h), Image.LANCZOS)
    layer = Image.new('L', CANVAS, 0)
    layer.paste(alpha, (CARD[0] + pos[0], CARD[1] + pos[1]))
    return layer


def cover_layer(path):
    """覆盖层(326x433) 拉伸至整卡矩形。"""
    a = Image.open(path).getchannel('A')
    a = a.resize((CARD_W, CARD_H), Image.LANCZOS)
    layer = Image.new('L', CANVAS, 0)
    layer.paste(a, (CARD[0], CARD[1]))
    return layer


def circle_from_cost_cover():
    """由 cost_cover alpha 推期望费用圆 (画布坐标, 半径)。"""
    a = Image.open(os.path.join(PROJ, 'img', 'effect', 'cost_cover.png')).getchannel('A')
    a = a.point(lambda v: 255 if v > 128 else 0)
    px = a.load()
    pts = [(x, y) for y in range(a.height) for x in range(a.width) if px[x, y]]
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    cx = (min(xs) + max(xs)) / 2.0
    cy = (min(ys) + max(ys)) / 2.0
    r = ((max(xs) - min(xs)) + (max(ys) - min(ys))) / 4.0
    sx = CARD_W / a.width; sy = CARD_H / a.height
    return (round(CARD[0] + cx * sx, 1), round(CARD[1] + cy * sy, 1), round((r * sx + r * sy) / 2, 1))


def main():
    os.makedirs(OUT, exist_ok=True)
    cost = cover_layer(os.path.join(PROJ, 'img', 'effect', 'cost_cover.png'))
    ap = cover_layer(os.path.join(PROJ, 'img', 'effect', 'ap_cover.png'))
    circle = circle_from_cost_cover()
    print('期望费用圆(画布坐标):', circle)

    # 同形状 edging 只填一次孔（缓存）
    fill_cache = {}
    meta = {}
    for kind, cfg in EDGING.items():
        for rare in RARES:
            name = '%s_%s' % (kind, rare)
            path = os.path.join(PROJ, 'img', 'edging', '%s.png' % name)
            key = kind
            if key not in fill_cache:
                fill_cache[key] = edging_layer(path, cfg['scale'], cfg['pos'])
            layer = fill_cache[key]
            mask = ImageChops.lighter(layer, cost)
            if kind == 'unit':
                mask = ImageChops.lighter(mask, ap)
            mask.save(os.path.join(OUT, name + '.png'))
            meta[name] = dict(mask=name + '.png', circle=list(circle))
            print('已生成', name)
    with open(os.path.join(OUT, 'meta.json'), 'w', encoding='utf-8') as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)
    print('完成 ->', OUT)


if __name__ == '__main__':
    main()
