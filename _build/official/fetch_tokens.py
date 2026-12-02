# -*- coding: utf-8 -*-
"""从影之诗WB官网（简体）抓取附属卡牌数据：先按名字搜索拿 card_id，再抓详情页。"""
import os, re, sys, json, time, subprocess, urllib.parse

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = "https://shadowverse-wb.com/chs/deck/cardslist/"
OUT = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(OUT, "pages")
os.makedirs(CACHE, exist_ok=True)

NAMES = """妖精 骑士 闪耀的金币 铁甲骑士 智慧光辉 守护者巨像 飞龙 大洋虎鲸 龙之启示 怨灵 蝙蝠 心中的恶兽
骸骨士兵 腐臭的僵尸 咆哮狼人 圣骑兵 圣炎猛虎 神圣猎鹰 咏赞礼器 改良型·悬丝傀儡 悬丝傀儡 空转的轮回
暴虐的巨像 世界驱逐者 正义暴君 幻境粉碎者 妖花捕食者""".split()


def fetch(url, path):
    if os.path.exists(path) and os.path.getsize(path) > 5000:
        return open(path, encoding="utf-8", errors="ignore").read()
    subprocess.run([CHROME, "--headless=new", "--disable-gpu",
                    "--virtual-time-budget=6000", "--dump-dom", url],
                   stdout=open(path, "wb"), stderr=subprocess.DEVNULL, timeout=90)
    for _ in range(20):
        if os.path.exists(path) and os.path.getsize(path) > 5000:
            break
        time.sleep(0.3)
    return open(path, encoding="utf-8", errors="ignore").read()


def search(name):
    url = BASE + "?free_word=" + urllib.parse.quote(name) + "&include_token=1"
    safe = re.sub(r"[^\w\u4e00-\u9fff]", "_", name)
    html = fetch(url, os.path.join(CACHE, "s_" + safe + ".html"))
    items = re.findall(r'data-card_id="(\d+)".*?alt="([^"]*)"', html, re.S)
    exact = [i for i, n in items if n == name]
    return exact[0] if exact else (items[0][0] if items else None)


def detail(cid, name):
    url = BASE + "card/?card_id=" + cid
    safe = re.sub(r"[^\w\u4e00-\u9fff]", "_", name)
    return fetch(url, os.path.join(CACHE, "c_" + safe + ".html"))


def parse(html, name):
    def grab(pat, s=html):
        m = re.search(pat, s, re.S)
        return re.sub(r"\s+", " ", m.group(1)).strip() if m else ""
    out = {"name": name}
    out["cls"] = grab(r'<span class="index">职业:\s*</span><span class="text">([^<]*)</span>')
    out["rare"] = grab(r'<span class="index">稀有度:\s*</span><span class="text">([^<]*)</span>')
    out["trait"] = grab(r'<span class="index">类型:\s*</span><span class="text">([^<]*)</span>')
    # 技能正文：保留【】与换行
    m = re.search(r'<div class="skill skill-desc-text">(.*?)</div>', html, re.S)
    if m:
        t = m.group(1)
        t = re.sub(r"<br\s*/?>", "\n", t)
        t = re.sub(r"<[^>]+>", "", t)
        out["skill"] = re.sub(r"[ \t]+", " ", t).strip()
    # 图片（正面）
    imgs = re.findall(r'upload[s]?/card_image/chs/card/([0-9a-f]+\.png)', html)
    out["imgs"] = list(dict.fromkeys(imgs))
    return out


def main():
    res = {}
    for name in NAMES:
        cid = search(name)
        if not cid:
            print("MISS", name, flush=True)
            res[name] = {"name": name, "miss": True}
            continue
        html = detail(cid, name)
        d = parse(html, name)
        d["id"] = cid
        res[name] = d
        print("OK", name, cid, d.get("cls"), d.get("trait"), d.get("rare"), flush=True)
    json.dump(res, open(os.path.join(OUT, "tokens_official.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
