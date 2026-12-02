# -*- coding: utf-8 -*-
"""
用 v8 裁剪器重做全站 cardface 图片（替换 site/cardface/ 内容）。
类型/稀有度优先取 cards.json 的权威字段；缺失时交给 v8 自动识别。
文件名沿用 <id>_<n>.jpg，不改动 cards.json/cards.js 的 face 路径。
"""
import os, sys, json, glob
from concurrent.futures import ThreadPoolExecutor, as_completed

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import card_cutter as CC

SITE = os.path.normpath(os.path.join(HERE, '..', '..', 'site'))
FACE_DIR = os.path.join(SITE, 'cardface')
os.makedirs(FACE_DIR, exist_ok=True)

VALID_TYPE = set(CC.TYPE_KEYS)     # 随从/法术/护符
VALID_RARE = set(CC.RARE_KEYS)     # 铜/银/金/虹


def load_cards():
    d = json.load(open(os.path.join(SITE, 'data', 'cards.json'), encoding='utf-8'))
    jobs = []
    for c in d['cards']:
        tp = c.get('type') if c.get('type') in VALID_TYPE else 'auto'
        rr = c.get('rare') if c.get('rare') in VALID_RARE else 'auto'
        for n, im in enumerate(c['images']):
            src = os.path.join(SITE, im['img'])
            dst = os.path.join(FACE_DIR, '%s_%d.jpg' % (c['id'], n))
            jobs.append((src, dst, tp, rr))
    return jobs


def work(job):
    src, dst, tp, rr = job
    try:
        CC.process_one(src, tp, rr, dst)
        return ('ok', os.path.basename(dst), '')
    except Exception as e:
        return ('fail', os.path.basename(dst), str(e))


def main():
    jobs = load_cards()
    print('共 %d 张待裁剪' % len(jobs))
    ok = fail = 0
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(work, j) for j in jobs]
        for fut in as_completed(futs):
            st, name, err = fut.result()
            if st == 'ok':
                ok += 1
            else:
                fail += 1
                print('  失败:', name, '->', err)
    total = len(glob.glob(os.path.join(FACE_DIR, '*.jpg')))
    print('\n完成: 成功 %d / 失败 %d' % (ok, fail))
    print('cardface 目录图片总数:', total)


if __name__ == '__main__':
    main()
