# -*- coding: utf-8 -*-
"""从影之诗WB官网（简体）补齐附属卡牌（token）的图与数据。

官网接口（无需浏览器）：
  GET /web/CardList/cardList?free_word=<名字>&include_token=1   按名字搜，Header 带 Lang: chs
  GET /web/CardList/card?card_id=<id>                          卡详情（含 card_image_hash / evo）
  GET /uploads/card_image/chs/card/<hash>.png                   卡图（需 Referer 等浏览器头）

产出：
  _build/official_token_images.json   name -> {officialId, img, thumb, face}
  site/images|thumbs|cardface/tk<id>.webp
"""
import json, os, re, sys, time, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))        # site/_build/official
BUILD = os.path.dirname(HERE)                            # site/_build
ROOT = os.path.dirname(os.path.dirname(BUILD))           # SV-BYD
SITE = os.path.join(ROOT, 'site')
RAW = os.path.join(ROOT, '_scratch', 'official', 'raw')   # 官网原图缓存，不进仓库
os.makedirs(RAW, exist_ok=True)

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
BASE = 'https://shadowverse-wb.com'

# 作者用的名字和官网不一样、但确认是同一张卡的，在这里登记：站内名 -> 官网名。
# 只登记作者点名确认过的；没确认的一律不套（比如「飞龙」官网没有对应卡，不套「巨翼飞龙」）。
ALIAS = {
    '大洋虎鲸': '大海虎鲸',   # 90041130 龙 2 费 2/2【突进】
}

CLASS = {1: '精灵', 2: '皇家护卫', 3: '巫师', 4: '龙族', 5: '梦魇', 6: '主教', 7: '超越者', 8: '中立'}
RARE = {1: '铜卡', 2: '银卡', 3: '金卡', 4: '虹卡'}
TYPE = {1: '随从', 2: '法术', 3: '护符', 4: '纹章'}


def get(url, headers=None, binary=False, retry=3):
    h = {'User-Agent': UA, 'Lang': 'chs', 'Accept-Language': 'zh-CN,zh;q=0.9'}
    if headers:
        h.update(headers)
    for i in range(retry):
        try:
            req = urllib.request.Request(url, headers=h)
            with urllib.request.urlopen(req, timeout=30) as r:
                data = r.read()
            return data if binary else json.loads(data.decode('utf-8'))
        except Exception as e:
            if i == retry - 1:
                print('  ! 请求失败', url, e, flush=True)
                return None
            time.sleep(1.2)


def search(name):
    q = urllib.parse.quote(name)
    d = get(f'{BASE}/web/CardList/cardList?free_word={q}&include_token=1')
    if not d:
        return []
    det = (d.get('data') or {}).get('card_details') or {}
    out = []
    for cid, v in det.items():
        c = v.get('common') or {}
        if c.get('name') == name:
            out.append((int(cid), c))
    out.sort(key=lambda x: (0 if x[1].get('is_token') else 1, x[0]))
    return out


def detail(cid):
    d = get(f'{BASE}/web/CardList/card?card_id={cid}')
    if not d:
        return None
    return (d.get('data') or {}).get('card_details', {}).get(str(cid))


def img_url(h):
    return f'{BASE}/uploads/card_image/chs/card/{h}.png'


def download(h, path):
    if os.path.exists(path) and os.path.getsize(path) > 10000:
        return True
    data = get(img_url(h), headers={
        'Referer': BASE + '/chs/deck/cardslist/',
        'Sec-Fetch-Dest': 'image', 'Sec-Fetch-Mode': 'no-cors', 'Sec-Fetch-Site': 'same-origin',
        'Accept': 'image/avif,image/webp,image/apng,image/*,*/*;q=0.8',
    }, binary=True)
    if not data or len(data) < 10000:
        return False
    open(path, 'wb').write(data)
    return True


def plain_skill(t):
    """官网技能文本 -> 站内 HTML：关键词加【】，<hr> 当换行。"""
    if not t:
        return ''
    t = re.sub(r'<color=Keyword>(.*?)</color>', r'【\1】', t)
    t = re.sub(r'<color=[^>]*>(.*?)</color>', r'\1', t)
    t = re.sub(r'<hr\s*/?>', '\n', t)
    t = re.sub(r'<br\s*/?>', '\n', t)
    t = re.sub(r'<[^>]+>', '', t)
    lines = [re.sub(r'[ \t]+', ' ', s).strip() for s in t.split('\n')]
    out = '<br>'.join([s for s in lines])
    # 官网有的技能整段就写成「【<color=Keyword>突进</color>】」，替换后成了「【【突进】】」，收一层
    while '【【' in out:
        out = out.replace('【【', '【').replace('】】', '】')
    return out


def make_assets(cid, png, name):
    from PIL import Image
    im = Image.open(png).convert('RGBA')
    tag = 'tk%d' % cid
    out = {}
    # 整图（详情页「原图说明」用）：保持官方原尺寸
    p = f'images/{tag}.webp'
    im.save(os.path.join(SITE, p), 'WEBP', quality=92, method=6)
    out['img'] = p
    # 缩略图
    w = 300
    th = im.resize((w, round(im.size[1] * w / im.size[0])), Image.LANCZOS)
    p = f'thumbs/{tag}.webp'
    th.save(os.path.join(SITE, p), 'WEBP', quality=88, method=6)
    out['thumb'] = p
    # 竖版卡面
    w = 385
    fc = im.resize((w, round(im.size[1] * w / im.size[0])), Image.LANCZOS)
    p = f'cardface/{tag}.webp'
    fc.save(os.path.join(SITE, p), 'WEBP', quality=90, method=6)
    out['face'] = p
    return out


def main():
    names = sys.argv[1:]
    if not names:
        # 站点里所有 kind=token 的附属卡牌
        d = json.load(open(os.path.join(SITE, 'data', 'cards.json'), encoding='utf-8'))
        names = [s['name'] for s in d.get('subs', []) if s.get('kind') == 'token']
    old = {}
    p = os.path.join(BUILD, 'official_tokens.json')
    if os.path.exists(p):
        old = json.load(open(p, encoding='utf-8'))
    imgs = {}
    ip = os.path.join(BUILD, 'official_token_images.json')
    if os.path.exists(ip):
        imgs = json.load(open(ip, encoding='utf-8'))

    for name in names:
        hits = search(ALIAS.get(name, name))
        if not hits:
            print('MISS  %s' % name, flush=True)
            continue
        cid, c = hits[0]
        # 已经有数据且 id 一致就不用再拉详情
        o = old.get(name) if old.get(name, {}).get('officialId') == str(cid) else None
        det = detail(cid) if not o else None
        if det:
            evo = det.get('evo') or {}
            base = det.get('common') or {}
        else:
            base, evo = c, {}
        hash_main = base.get('card_image_hash') or c.get('card_image_hash')
        raw = os.path.join(RAW, '%d.png' % cid)
        if not hash_main or not download(hash_main, raw):
            print('NOIMG %s (%s)' % (name, cid), flush=True)
            continue
        a = make_assets(cid, raw, name)
        imgs[name] = dict(a, officialId=str(cid), name=name,
                          evoHash=(evo.get('card_image_hash') or ''))
        # 顺带补数据（已有的不覆盖作者校对过的数值）
        if name not in old or not old[name].get('officialId'):
            tribes = det.get('tribe_names') if det else None
            traits = []
            for t in (base.get('tribes') or []):
                if isinstance(tribes, dict):
                    traits.append(tribes.get(str(t), ''))
            old[name] = {
                'name': name, 'officialId': str(cid),
                'cls': CLASS.get(base.get('class'), ''),
                'rare': RARE.get(base.get('rarity'), ''),
                'trait': '、'.join([t for t in traits if t and t != '-']),
                'type': TYPE.get(base.get('type'), '随从'),
                'cost': base.get('cost'), 'attack': base.get('atk'), 'defence': base.get('life'),
                'effect': plain_skill(base.get('skill_text')),
            }
            print('DATA  %s %s %s/%s %s' % (name, cid, old[name]['cost'], old[name]['attack'], old[name]['defence']), flush=True)
        print('OK    %s -> %s' % (name, cid), flush=True)

    json.dump(imgs, open(ip, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    json.dump(old, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('图片 %d / 数据 %d' % (len(imgs), len(old)))


if __name__ == '__main__':
    main()
