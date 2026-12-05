#!/usr/bin/env python3
"""把 ai/*.png（GPT 原图）逐张测弧、对齐到标准弧位，输出：
  norm/<key>.jpg   1536x1024，拿去当 Muse 首帧（已对好弧，Muse 不改构图时渲染就是准的）
  check/<key>.jpg  带十字和两侧标点的检查图
  check/_sheet.jpg 全部检查图拼成一张总览，按 shots.json 顺序
并打印每张的误差 verify：apex_x / apex_y / L / R（像素，|值|<=6 算准；超过的要重出图或手标）。
用法（项目目录里）: python3 norm_all.py shots.json [--force]"""
import json, os, sys, subprocess
from PIL import Image, ImageDraw
HERE = os.path.dirname(os.path.abspath(__file__))
shots = json.load(open(sys.argv[1])); force = "--force" in sys.argv
os.makedirs("norm", exist_ok=True); os.makedirs("check", exist_ok=True)
bad = []
for r in shots:
    k = r[0]; src = f"ai/{k}.png"
    if not os.path.exists(src): print("缺图", src); bad.append(k); continue
    if not force and os.path.exists(f"norm/{k}.jpg") and os.path.getmtime(f"norm/{k}.jpg") > os.path.getmtime(src): continue
    o = subprocess.run([sys.executable, f"{HERE}/arcfit.py", "norm", src, f"norm/{k}.jpg", f"check/{k}.jpg"], capture_output=True, text=True)
    line = (o.stdout.strip().splitlines() or ["?"])[-1]
    try:
        v = json.loads(line).get("verify", {})
        err = 0 if v.get("manual") else max(abs(v.get(x, 99)) for x in ("apex_x", "apex_y", "L", "R"))
    except Exception: err = 99; v = line
    flag = "手标" if isinstance(v, dict) and v.get("manual") else "OK " if err <= 6 else ("可用" if err <= 35 else "重做")
    if err > 35: bad.append(k)
    print(f"{flag} {k} {v}")
tiles = [Image.open(f"check/{r[0]}.jpg").resize((480, 270)) for r in shots if os.path.exists(f"check/{r[0]}.jpg")]
if tiles:
    cols = 6; rows = (len(tiles) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * 480, rows * 270), (0, 0, 0))
    for i, t in enumerate(tiles):
        ImageDraw.Draw(t).text((8, 6), f"{i:02d}", fill=(255, 255, 0)); sheet.paste(t, ((i % cols) * 480, (i // cols) * 270))
    sheet.save("check/_sheet.jpg", quality=85); print("总览 check/_sheet.jpg")
print("要重做 / 缺图:", bad or "无")
