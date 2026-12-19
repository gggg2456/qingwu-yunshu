# -*- coding: utf-8 -*-
"""把 assets/raw-portraits/ 的照片压缩成 assets/portraits/，并生成 data/portraits.json。

用法：python tools/build_portraits.py
依赖：Pillow（本地已有）。
"""

import json
import os
import sys
import time

from PIL import Image, ImageDraw, ImageFont

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "assets", "raw-portraits")
OUT = os.path.join(ROOT, "assets", "portraits")
MAPPING = os.path.join(ROOT, "data", "portraits.json")

# 文件名排序后依次映射；qingwu_publish 单独做文字标识，xiaowu 复用一张通用头像
MAP_FILE = os.path.join(ROOT, "data", "portraits.map.json")

ORDER = [
    "shen_tingsong", "zhou_yuan", "lin_liang", "cen_officer", "song_bo",
    "villager_01", "villager_02", "villager_03", "villager_04",
    "noodle_customer_01", "noodle_customer_02",
]
SIZE = 320
QUALITY = 82


def load_map():
    """data/portraits.map.json: {"0c64...": "shen_tingsong", ...}（哈希前缀或全名均可）。"""
    if not os.path.exists(MAP_FILE):
        return {}
    import json as _json
    raw = _json.load(open(MAP_FILE, encoding="utf-8"))
    mapping = raw.get("map") if isinstance(raw, dict) and "map" in raw else raw
    out = {}
    for key, value in (mapping or {}).items():
        out[str(key).split(".")[0][:8]] = value
    return out


def make_icon(path):
    """蓝绿圆形客服耳麦图标（仅当 xiaowu_avatar 没有对应照片时生成）。"""
    img = Image.new("RGB", (SIZE, SIZE), (18, 60, 56))
    draw = ImageDraw.Draw(img)
    draw.ellipse((40, 40, SIZE - 40, SIZE - 40), fill=(38, 140, 128))
    draw.ellipse((SIZE // 2 - 54, SIZE // 2 - 54, SIZE // 2 + 54, SIZE // 2 + 54), outline=(236, 246, 242), width=10)
    draw.arc((SIZE // 2 - 70, SIZE // 2 - 70, SIZE // 2 + 70, SIZE // 2 + 70), 200, 340, fill=(236, 246, 242), width=12)
    draw.ellipse((SIZE // 2 - 74, SIZE // 2 - 6, SIZE // 2 - 54, SIZE // 2 + 34), fill=(236, 246, 242))
    draw.ellipse((SIZE // 2 + 54, SIZE // 2 - 6, SIZE // 2 + 74, SIZE // 2 + 34), fill=(236, 246, 242))
    img.save(path, "JPEG", quality=QUALITY)


def crop_square(img):
    w, h = img.size
    side = min(w, h)
    left = (w - side) // 2
    top = max(0, (h - side) // 2 - int(side * 0.04))
    return img.crop((left, top, left + side, top + side))


def make_logo(path):
    img = Image.new("RGB", (SIZE, SIZE), (23, 40, 34))
    draw = ImageDraw.Draw(img)
    font = None
    for candidate in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf"):
        if os.path.exists(candidate):
            try:
                font = ImageFont.truetype(candidate, 64)
                break
            except Exception:
                font = None
    text = "青梧发布"
    if font is None:
        draw.text((40, SIZE // 2 - 20), text, fill=(232, 226, 212))
    else:
        box = draw.textbbox((0, 0), text, font=font)
        draw.text(((SIZE - (box[2] - box[0])) // 2, (SIZE - (box[3] - box[1])) // 2 - 10),
                  text, font=font, fill=(232, 226, 212))
    img.save(path, "JPEG", quality=QUALITY)



CURATED = os.path.join(ROOT, "assets", "portraits")
PHOTO_IDS = ["shen_tingsong", "zhou_yuan", "lin_liang", "cen_officer", "song_bo",
             "villager_01", "villager_03", "villager_04",
             "noodle_customer_01", "noodle_customer_02"]


def curated():
    """以人工整理后的 assets/portraits/ 为唯一来源：按 ID 文件名匹配，不排序、不猜哈希。"""
    names = {}
    for name in sorted(os.listdir(CURATED)):
        if not name.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
            continue
        stem, ext = os.path.splitext(name)
        clean = stem.strip()
        if clean != stem:
            os.replace(os.path.join(CURATED, name), os.path.join(CURATED, clean + ext))
            name = clean + ext
        names[clean] = name

    portraits = {}
    for pid in PHOTO_IDS:
        if pid not in names:
            raise SystemExit("assets/portraits/ 缺少按 ID 命名的文件：" + pid)
        path = os.path.join(CURATED, names[pid])
        with Image.open(path) as img:
            w, h = img.size
            if max(w, h) > SIZE:
                img = img.convert("RGB").resize(
                    (SIZE, int(round(h * SIZE / w))) if w >= h else (int(round(w * SIZE / h)), SIZE),
                    Image.LANCZOS)
                img.save(path, "JPEG", quality=QUALITY, optimize=True)
        portraits[pid] = {"file": "assets/portraits/" + names[pid], "size": SIZE}

    for pid in ("xiaowu_avatar", "qingwu_publish"):
        if pid in names:
            portraits[pid] = {"file": "assets/portraits/" + names[pid],
                              "kind": "icon" if pid == "xiaowu_avatar" else "logo", "size": SIZE}
        elif pid == "xiaowu_avatar":
            make_icon(os.path.join(CURATED, pid + ".jpg"))
            portraits[pid] = {"file": "assets/portraits/" + pid + ".jpg", "kind": "icon", "size": SIZE}
        else:
            make_logo(os.path.join(CURATED, pid + ".jpg"))
            portraits[pid] = {"file": "assets/portraits/" + pid + ".jpg", "kind": "logo", "size": SIZE}

    portraits["villager_02"] = dict(portraits["villager_03"], duplicate_of="villager_03")
    portraits["shen_tingsong"]["eyes"] = {"left": [38, 44], "right": [62, 44]}

    doc = {
        "version": 3,
        "generatedAt": __import__("time").strftime("%Y-%m-%dT%H:%M:%S%z"),
        "note": "以 assets/portraits 的人工命名文件为准；villager_02 暂用 villager_03 兜底。",
        "portraits": portraits,
    }
    with open(MAPPING, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print("curated portraits:", len(portraits))
    for pid in sorted(portraits):
        print(" ", pid, portraits[pid]["file"], portraits[pid].get("duplicate_of", ""))


def main():
    os.makedirs(OUT, exist_ok=True)
    raws = sorted(name for name in os.listdir(RAW) if name.lower().endswith((".jpg", ".jpeg", ".png", ".webp")))
    if not raws:
        raise SystemExit("assets/raw-portraits/ 里没有图片")
    by_stem = {os.path.splitext(name)[0]: name for name in raws}
    assignments = {}
    for pid in ORDER:
        if pid in by_stem:
            assignments[pid] = by_stem[pid]
        elif ("qingwu_publish" == pid or "xiaowu_avatar" == pid) and pid in by_stem:
            assignments[pid] = by_stem[pid]

    missing = [pid for pid in ORDER if pid not in assignments and pid not in ("qingwu_publish", "xiaowu_avatar")]
    if missing:
        print("缺少按 ID 命名的原图：", "、".join(missing))
    print("按 ID 匹配：", len(assignments), "个")

    portraits = {}
    for pid, raw_name in assignments.items():
        with Image.open(os.path.join(RAW, raw_name)) as img:
            img = img.convert("RGB")
            img = crop_square(img).resize((SIZE, SIZE), Image.LANCZOS)
            out_name = pid + ".jpg"
            img.save(os.path.join(OUT, out_name), "JPEG", quality=QUALITY, optimize=True)
        portraits[pid] = {
            "file": "assets/portraits/" + out_name,
            "source": "assets/raw-portraits/" + raw_name,
            "size": SIZE,
        }

    # 公众号标识：有照片就用照片；没有才生成深绿底文字 logo
    if "qingwu_publish" not in portraits:
        logo = "qingwu_publish.jpg"
        make_logo(os.path.join(OUT, logo))
        portraits["qingwu_publish"] = {"file": "assets/portraits/" + logo, "kind": "logo", "size": SIZE}

    # 小吴：有图就用图；没有才生成客服耳麦图标
    if "xiaowu_avatar" not in portraits:
        icon = "xiaowu_avatar.jpg"
        make_icon(os.path.join(OUT, icon))
        portraits["xiaowu_avatar"] = {"file": "assets/portraits/" + icon, "kind": "icon", "size": SIZE}

    # villager_02 暂缺：用 villager_03 兜底并标注
    if "villager_03" in portraits and "villager_02" not in portraits:
        portraits["villager_02"] = dict(portraits["villager_03"], duplicate_of="villager_03")

    # 沈听松遗像：瞳孔极轻微跟随
    if "shen_tingsong" in portraits:
        portraits["shen_tingsong"]["eyes"] = {"left": [38, 44], "right": [62, 44]}

    doc = {
        "version": 1,
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "note": "本地虚拟人像映射；文件由 tools/build_portraits.py 从 assets/raw-portraits 压缩生成。",
        "portraits": portraits,
    }
    with open(MAPPING, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    print("portraits:", len(portraits), "→", ", ".join(sorted(portraits)))
    print("output:", OUT)


if __name__ == "__main__":
    if "--curated" in sys.argv[1:]:
        curated()
    else:
        main()
