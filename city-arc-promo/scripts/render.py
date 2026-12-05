#!/usr/bin/env python3
"""圆弧城市宣传片渲染（1920x1080 25fps）。每刀用切入帧测弧，把弧顶放到 (960,540)、两端在 y=864 出画；刀内绕弧顶轻推；
按 timeline.json 的 txt 叠 There’s / more to / discover / 城市名；最后 0.9 秒压暗收尾。
用法（项目目录里）:
  python3 render.py --city Shanghai                 出 out.mp4
  python3 render.py --city Shanghai --still 3,9.5,16.8 --grid   只出几帧检查（work/still/）
读: shots.json、timeline.json（timeline.py 生成）、muse/<key>.mp4（没有就用 norm/<key>.jpg 静帧顶上并提醒）
写: work/vf/<key>/ 抽帧、work/params/ 每刀对弧参数、work/pcheck/ 每刀对弧检查图"""
import json, sys, os, subprocess, argparse, glob
import numpy as np
from PIL import Image, ImageDraw, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import arcfit
ap = argparse.ArgumentParser()
ap.add_argument("--city", required=True, help="落版大字，如 Guangdong / Shanghai / Chengdu")
ap.add_argument("--out", default="out.mp4"); ap.add_argument("--tl", default="timeline.json"); ap.add_argument("--shots", default="shots.json")
ap.add_argument("--still", default=None); ap.add_argument("--grid", action="store_true")
ap.add_argument("--off", type=int, default=6, help="每刀从 Muse 视频第几帧开始（跳过开头静止）")
ap.add_argument("--threads", default="2")
A = ap.parse_args()
W, H, FPS, CX, CY = 1920, 1080, 25, 960, 540
TL = json.load(open(A.tl)); SEGS = TL["segs"]; END = SEGS[-1]["b"]
KEYS = [s[0] for s in json.load(open(A.shots))]
if len(KEYS) != len(SEGS): sys.exit(f"shots.json {len(KEYS)} 刀，timeline.json {len(SEGS)} 刀，不一致")
FONT = os.path.join(HERE, "..", "fonts", "Newsreader.ttf"); _fc = {}
def font(px):
    if px not in _fc:
        f = ImageFont.truetype(FONT, px)
        try: f.set_variation_by_axes([500, min(72, max(6, px * 0.75))])
        except Exception: pass
        _fc[px] = f
    return _fc[px]
WORD = {"theres": "There’s", "moreto": "more to", "discover": "discover", "city": A.city, "guangdong": A.city}

def frames(key):
    d = f"work/vf/{key}"
    if not glob.glob(f"{d}/*.jpg"):
        os.makedirs(d, exist_ok=True)
        if os.path.exists(f"muse/{key}.mp4"):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"muse/{key}.mp4", "-t", "6.5", "-vf", "fps=25", "-q:v", "2", f"{d}/%04d.jpg"], check=True)
        elif os.path.exists(f"norm/{key}.jpg"):
            print("提醒：没有 muse/%s.mp4，用静帧顶上" % key, flush=True)
            Image.open(f"norm/{key}.jpg").convert("RGB").resize((1152, 768)).save(f"{d}/0001.jpg", quality=95)
        else: sys.exit(f"缺 muse/{key}.mp4 和 norm/{key}.jpg")
    return sorted(glob.glob(f"{d}/*.jpg"))

def params(key, off):
    pf = f"work/params/{key}.json"
    if not os.path.exists(pf):
        os.makedirs("work/params", exist_ok=True); os.makedirs("work/pcheck", exist_ok=True)
        fs = frames(key); img = Image.open(fs[min(off, len(fs) - 1)]).convert("RGB")
        w, h = img.size; f = w / 1920.0          # Muse 帧 = 标准帧上下各补 100 后整体缩放，所以“固定映射”通常就对
        fixed = (dict(apex_x=960 * f, apex_y=640 * f, w=w, h=h), dict(sx=1 / f, sy=1 / f, syt=1 / f, k=0.0))
        mode = "fixed"; v = {}
        if key not in arcfit.MANUAL:
            try:
                p, s2, v, _ = arcfit.align(img, H)
                if max(abs(v[x]) for x in ("apex_x", "apex_y", "L", "R")) <= 6 and 0.7 < s2["sy"] / s2["sx"] < 1.6: mode = "auto"
            except Exception as e: v = {"err": str(e)}
        if mode == "fixed": p, s2 = fixed; v = {"mode": "fixed"}
        json.dump(dict(p={k: p[k] for k in p if k not in ("c", "ys")}, s=s2, v=v, mode=mode), open(pf, "w"))
        arcfit.grid(arcfit.render(img, p, s2).copy()).resize((960, 540)).save(f"work/pcheck/{key}.jpg", quality=80)
        print("对弧", key, mode, v, flush=True)
    d = json.load(open(pf)); return d["p"], d["s"]

def seg_at(t):
    for s in SEGS:
        if s["a"] <= t < s["b"]: return s
    return SEGS[-1]

_tcol = {}
def text_layer(frame, word, px, alpha, seg_i=None):
    if not word or alpha <= 0: return frame
    f = font(px); txt = WORD[word]; d = ImageDraw.Draw(frame)
    bb = d.textbbox((0, 0), txt, font=f, anchor="ls"); tw = bb[2] - bb[0]
    base = CY - int(px * 0.42) - 14 - (80 if word in ("guangdong", "city") else 0); x = CX - tw // 2 - bb[0]
    region = np.asarray(frame.crop((max(0, CX - tw // 2 - 20), base - px, min(W, CX + tw // 2 + 20), base + 6)).convert("L"), dtype=np.float32)
    lum = region.mean() / 255
    W_, B_ = (250, 247, 240), (24, 22, 20)
    if seg_i is not None and seg_i in _tcol: col = _tcol[seg_i]
    else:
        prev = _tcol.get((seg_i or 0) - 1)
        # 沿用上一刀的字色，除非在这刀上看不清（白字要背景够暗，黑字要背景够亮）
        if prev == W_ and lum < 0.62: col = W_
        elif prev == B_ and lum > 0.45: col = B_
        else: col = W_ if lum < 0.55 else B_
        if seg_i is not None: _tcol[seg_i] = col
    lay = Image.new("RGBA", frame.size, (0, 0, 0, 0))
    ImageDraw.Draw(lay).text((x, base), txt, font=f, fill=col + (int(255 * alpha),), anchor="ls")
    out = frame.convert("RGBA"); out.alpha_composite(lay); return out.convert("RGB")

def word_px(seg):
    w = seg["txt"]
    if w == "theres": return 52
    if w == "moreto": return 54
    if w == "discover":
        ds = [x["i"] for x in SEGS if x["txt"] == "discover"]
        return int(62 + (ds.index(seg["i"])) / max(1, len(ds) - 1) * 48)
    if w in ("guangdong", "city"): return 86
    return 0

_cache = {}
def render_frame(t):
    seg = seg_at(t); key = KEYS[seg["i"]]
    off = A.off
    p, s = params(key, off)
    fs = frames(key)
    k = off + int(round((t - seg["a"]) * FPS))
    img = Image.open(fs[min(k, len(fs) - 1)]).convert("RGB")
    pr = (t - seg["a"]) / max(seg["d"], 1e-6)
    push = 0.03 if seg["d"] > 0.5 else 0.012
    if seg["i"] == len(SEGS) - 1: push = 0.05
    ease = 1 - (1 - pr) ** 2 if seg["d"] > 1 else pr
    fr = arcfit.render(img, p, s, z=1 + push * ease)
    alpha = 1.0
    if seg["txt"] in ("guangdong", "city"): alpha = min(1.0, max(0.0, (t - seg["a"] - 0.2) / 0.4))
    fr = text_layer(fr, seg["txt"], word_px(seg), alpha, seg["i"])
    if t > END - 0.9:
        g = max(0.0, (END - t) / 0.9); fr = Image.fromarray((np.asarray(fr, dtype=np.float32) * g).astype(np.uint8))
    if A.grid:
        fr = arcfit.grid(fr); ImageDraw.Draw(fr).text((20, 20), f"#{seg['i']} {key} t={t:.2f}", fill=(255, 255, 0), font=font(36))
    return fr


if A.still:
    os.makedirs("work/still", exist_ok=True)
    for ts in A.still.split(","):
        t = float(ts); render_frame(t).save(f"work/still/f_{t:06.3f}.jpg", quality=90)
    print("写好 work/still/"); sys.exit(0)

N = int(round(END * FPS)); md = N / FPS; tmp = "work/_aud.wav"
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", TL["audio"], "-t", f"{md:.3f}", "-af", f"apad,afade=t=out:st={max(0, md - 0.3):.3f}:d=0.3", "-ar", "48000", tmp], check=True)
cmd = ["ffmpeg", "-y", "-loglevel", "warning", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", tmp,
       "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "256k", "-t", f"{md:.3f}",
       "-c:v", "libx264", "-preset", "medium", "-threads", A.threads, "-crf", "15", "-pix_fmt", "yuv420p", "-movflags", "+faststart", A.out]
pr = subprocess.Popen(cmd, stdin=subprocess.PIPE)
for n in range(N):
    pr.stdin.write(np.asarray(render_frame(n / FPS + 1e-4), dtype=np.uint8).tobytes())
    if n % 50 == 0: print(f"帧 {n}/{N}", flush=True)
pr.stdin.close(); pr.wait(); print("完成", A.out)
