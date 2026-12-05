#!/usr/bin/env python3
"""配乐卡点：先分析，再按拍点排 34 刀的切点并合成音轨。需要 librosa（pip install librosa）。
1) 分析：python3 timeline.py analyze music/song.mp3
   打印 BPM、最强的 20 个起音点（时间 + 强度）。挑两个时间：
   --start = 正文从曲子哪里开始（选一段鼓开始密起来的拍点，后面要有约 17 秒的渐强）
   --land  = 落版那一下重击在曲子里的时间（通常是结尾大鼓 / 收束点）
2) 生成：python3 timeline.py build music/song.mp3 --start 37.13 --land 79.34 [--shots shots.json]
   输出 timeline.json + music/mix.wav（-14 LUFS）。
默认节奏 = 前 3 刀各 2 拍、18 刀各 1 拍、12 刀各半拍、第 34 刀落版 4.5 秒（适合 100–120 BPM 的鼓曲）。
140 BPM 以上的曲子用 --pattern "4x3,2x9,1x9,0.5x11,1.5x1" 这类更慢的拍数，半拍一刀短于 0.25 秒就看不清。
规则（实测）：落版前不要做硬静音，听着像断了；只做 0.3 秒柔和压低（--duck）。"""
import argparse, json, os, subprocess, sys
import numpy as np

def analyze(path):
    import librosa
    y, sr = librosa.load(path, sr=22050, mono=True)
    oenv = librosa.onset.onset_strength(y=y, sr=sr)
    tempo, beats = librosa.beat.beat_track(onset_envelope=oenv, sr=sr, tightness=200)
    on = librosa.onset.onset_detect(onset_envelope=oenv, sr=sr)
    ot = librosa.frames_to_time(on, sr=sr); st = oenv[on] / (np.percentile(oenv, 99) + 1e-9)
    return dict(tempo=float(np.atleast_1d(tempo)[0]), beats=[float(x) for x in librosa.frames_to_time(beats, sr=sr)],
                onsets=[[float(a), float(b)] for a, b in zip(ot, st)], dur=len(y) / sr)

def words(i, n):
    # 34 刀默认：0–11 无字，12–14 There's，15–20 more to，21–32 discover，最后一刀城市名
    if i == n - 1: return "city"
    f = i / (n - 1)
    return None if f < 12 / 33 else "theres" if f < 15 / 33 else "moreto" if f < 21 / 33 else "discover"

def parse_pattern(s):
    out = []
    for part in s.split(","):
        m, c = part.split("x"); out += [float(m)] * int(c)
    return out

def build(a):
    an = analyze(a.music); b = np.array(an["beats"])
    mults = parse_pattern(a.pattern); n = len(mults) + 1
    if a.shots:
        ns = len(json.load(open(a.shots)))
        if ns != n: sys.exit(f"shots.json 有 {ns} 刀，节奏模式给了 {n} 刀（含落版），改 --pattern 让两边一致")
    k = int(np.argmin(abs(b - a.start))); pos = float(k)
    def at(p):
        i = int(np.floor(p)); f = p - i
        if i + 1 >= len(b): sys.exit("--start 太靠后，曲子剩下的拍子不够排完正文")
        return float(b[i] + f * (b[i + 1] - b[i]))
    cuts = [at(pos)]
    for m in mults: pos += m; cuts.append(at(pos))
    on = np.array([o for o in an["onsets"] if o[1] > 0.3])
    best = (-1, 0.0)                         # 整条网格平移到起音最集中的相位
    for off in np.arange(-0.30, 0.301, 0.005):
        sc = sum(on[abs(on[:, 0] - (t + off)) <= 0.035, 1].sum() for t in cuts[:-1])
        if sc > best[0]: best = (sc, float(off))
    cuts = [c + best[1] for c in cuts[:-1]] + [cuts[-1]]
    s0 = cuts[0]; rel = [c - s0 for c in cuts]; pre = rel[-1]; L = a.land_len
    segs = [dict(i=i, a=round(rel[i], 3), b=round(rel[i + 1], 3), d=round(rel[i + 1] - rel[i], 3), txt=words(i, n)) for i in range(len(mults))]
    segs.append(dict(i=len(mults), a=round(pre, 3), b=round(pre + L, 3), d=L, txt="city"))
    r0, r1, rdb = [float(x) for x in a.ramp.split(",")]
    dd, ddb = [float(x) for x in a.duck.split(",")]; g0 = pre - dd
    fc = (f"[0:a]atrim={s0:.3f}:{s0 + pre:.3f},asetpts=N/SR/TB,afade=t=in:d=0.05[p];"
          f"[0:a]atrim={a.land:.3f}:{a.land + L:.3f},asetpts=N/SR/TB,afade=t=out:st={L - 0.35:.3f}:d=0.35,volume={a.land_db}dB[l];"
          f"[p][l]acrossfade=d=0.012:c1=tri:c2=tri,"
          f"volume='pow(10,({rdb}/20)*min(1,max(0,(t-{r0})/{r1 - r0})))':eval=frame,"
          f"volume='if(between(t,{g0:.3f},{pre:.3f}),pow(10,({ddb}/20)*(0.5-0.5*cos(PI*(t-{g0:.3f})/{dd}))),1)':eval=frame[a]")
    os.makedirs("music", exist_ok=True); tmp = "music/_raw.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", a.music, "-filter_complex", fc, "-map", "[a]", "-ar", "48000", tmp], check=True)
    m = subprocess.run(["ffmpeg", "-hide_banner", "-i", tmp, "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
    I = float(m.split("Integrated loudness:")[1].split("I:")[1].split("LUFS")[0])
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmp, "-af", f"volume={-14 - I:.2f}dB,alimiter=limit=0.87:level=false", "-ar", "48000", "music/mix.wav"], check=True)
    os.remove(tmp)
    json.dump(dict(fps=25, audio="music/mix.wav", segs=segs, bpm=round(an["tempo"], 1)), open("timeline.json", "w"), indent=1)
    short = [s["i"] for s in segs if s["d"] < 0.22]
    print(f"BPM {an['tempo']:.1f}，正文 {pre:.2f} 秒 + 落版 {L} 秒 = {pre + L:.2f} 秒，{n} 刀；相位平移 {best[1] * 1000:.0f} ms")
    if short: print("提醒：这些刀短于 0.22 秒，可能看不清：", short)
    print("写好 timeline.json、music/mix.wav")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["analyze", "build"]); ap.add_argument("music")
    ap.add_argument("--start", type=float); ap.add_argument("--land", type=float); ap.add_argument("--shots", default="shots.json")
    ap.add_argument("--pattern", default="2x3,1x18,0.5x12"); ap.add_argument("--land-len", type=float, default=4.5)
    ap.add_argument("--ramp", default="8,16,3.5", help="起秒,止秒,dB：正文线性渐强")
    ap.add_argument("--duck", default="0.3,-7", help="秒,dB：落版前柔和压低（不静音）")
    ap.add_argument("--land-db", type=float, default=-2.5, help="落版重击的增益，太炸就再压")
    a = ap.parse_args()
    if a.cmd == "analyze":
        an = analyze(a.music)
        print(f"BPM {an['tempo']:.1f}，时长 {an['dur']:.1f} 秒，拍点 {len(an['beats'])} 个")
        print("最强起音（秒, 强度）：")
        for t, s in sorted(an["onsets"], key=lambda o: -o[1])[:20]: print(f"  {t:7.2f}  {s:.2f}")
    else:
        if a.start is None or a.land is None: sys.exit("build 要 --start 和 --land")
        if not os.path.exists(a.shots): a.shots = None
        build(a)
