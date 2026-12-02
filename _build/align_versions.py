# -*- coding: utf-8 -*-
"""
多版本卡：给每张卡图指定它印的是哪几段文本。

做法：先用 OCR 读卡图文本区（_scratch/ocr_align/），再把 OCR 结果与实时库里
{d1,d2,ev,super,cre} 各候选（启用版/关闭版）逐字段比对，人工确认后写成本表。
表里没有列出的版本，一律沿用站点当前（最新）文本。

字段含义（对应印卡机的文本框）：
  d1 = 主效果框1   d2 = 主效果框2   ev = 进化   super = 超进化/爆能强化   cre = 纹章/信仰

输出 _build/version_text.json: {卡名: {rel: {field: 原 BBCode}}}
"""
import json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SITE = os.path.join(ROOT, 'site')
LIVE = os.path.expandvars(r'%APPDATA%/Godot/app_userdata/欧丝的印卡机/cardlist.json')
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'version_text.json')

# (卡 id, 卡图 rel) -> 该版本印出的文本框
MANUAL = {
    # 不知夏：ver4/ver4.1 是「获得纹章 + 回合结束加身材」那版，ver3/ver2/最旧版本的措辞库里没有留档
    ('不知夏', '“联动”/鸣潮/不知夏ver4.1.png'): ['d2', 'cre'],
    ('不知夏', '“联动”/鸣潮/不知夏ver4.png'): ['d2', 'cre'],
    # 枯荣的回轮：ver2.1 用「超进化」那套纹章文本；最旧版是被换成随从加身材的旧稿
    ('枯荣的回轮', '未完成品/枯荣的回轮ver2.1.png'): ['d1', 'super'],
    ('枯荣的回轮', '未完成品/枯荣的回轮.png'): ['d2'],
    # 予取予求的荷官 ver2：多印了超进化与纹章
    ('予取予求的荷官', '予取予求的荷官ver2.png'): ['d1', 'd2', 'super', 'cre'],
    # 剑之魔法少女：最新图是旧爆能强化稿，库里留在关闭的超进化框
    ('剑之魔法少女', '剑之魔法少女.png'): ['d2', 'super'],
    # 觉迷暝照：最新图是「守护者巨像获得屏障」那版，留在关闭的超进化框
    ('觉迷暝照', '体系与关键字/异费体系/觉迷瞑照.png'): ['super'],
    # 普拉顿桑克斯：ver2 是「1回合攻击2次 + 5点伤害」，最旧版是「受伤变3点 + 5点伤害」
    ('龙王·普拉顿桑克斯', '“联动”/黑魂和老头环/普拉顿桑克斯ver2.png'): ['ev'],
    ('龙王·普拉顿桑克斯', '“联动”/黑魂和老头环/普拉顿桑克斯.png'): ['d2'],
    # 畸变血肉：最新图多印了纹章「不会被能力破坏」
    ('畸变血肉', '未完成品/畸变血肉.png'): ['d1', 'cre'],
    # 同余：最新图是「原始费用乘积」的旧措辞
    ('同余', '同余.png'): ['d2'],
    # 以终为始：最旧版是「使随从消失并记录」的旧稿
    ('以终为始', '以终为始.png'): ['d2'],
    # 通往自由之桥：最新图是【启动】交换伪装那版
    ('通往自由之桥', '通往自由之桥.png'): ['d2'],
    # 灭烛见真火：最新图是不含「双方战场均有随从」限制的旧稿
    ('灭烛见真火', '“联动”/白银之城/灭烛见真火.png'): ['d2'],
    # 幽鬼 ver2：多印了【进化时】破坏其他随从
    ('幽鬼', '幽鬼ver2.png'): ['d1', 'ev', 'cre'],
    # 不见春 ver2：纹章里多一段【吟唱 10】的主战者回复改 0
    ('不见春', '“联动”/鸣潮/不见春ver2.png'): ['d1', 'ev', 'cre'],
    # 渐染悲凉的故人：最新图印的是「原始费用最高」的措辞（留在关闭框）
    ('渐染悲凉的故人', '渐染悲凉的故人（临时卡图）.png'): ['d2'],
}


def main():
    cards_list = json.load(open(os.path.join(SITE, 'data', 'cards.json'), encoding='utf-8'))['cards']
    site = {c['name']: c for c in cards_list}
    live = json.load(open(LIVE, encoding='utf-8'))['card_list']
    by_name = {(x.get('cardName') or '').strip(): x for x in live}

    out, missing = {}, []
    for (name, rel), fields in MANUAL.items():
        x = by_name.get(name)
        card = site.get(name)
        if not x or not card:
            missing.append((name, rel, 'card not found'))
            continue
        rels = {im['rel'] for im in card['images']}
        if rel not in rels:
            missing.append((name, rel, 'rel not in cards.json'))
            continue
        texts = {}
        for f in fields:
            raw = x.get(f + '_edit') or ''
            if not re.sub(r'\s', '', re.sub(r'\[/?[a-zA-Z]+[^\]]*\]', '', raw)):
                missing.append((name, rel, f'empty {f}'))
                continue
            texts[f] = raw
        if texts:
            out.setdefault(name, {})[rel] = texts

    cards = {c['id']: c for c in cards_list}

    json.dump(out, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'cards={len(out)} images={sum(len(v) for v in out.values())}')
    for name, rs in out.items():
        print(' ', name, '|',
              ' ; '.join(f'{rel.split("/")[-1]}={"+".join(f)}' for rel, f in rs.items()))
    if missing:
        print('WARN:', missing)


if __name__ == '__main__':
    main()
