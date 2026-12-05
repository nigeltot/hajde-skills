"""弧线检测 + 标准化：每张图找穹顶上沿曲线 y(x)，算仿射使弧顶->(960,540)、两侧在 x=0/1920 处出画于 y=EDGE。
用法: arcfit.py fit <img> [--json]      打印参数
      arcfit.py norm <img> <out3x2.jpg> <check.jpg>   出 Muse 用 1536x1024 标准化图 + 带标线检查图"""
import sys, json
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
W, H, CX, CY, EDGE = 1920, 1080, 960, 540, 864

MANUAL = {}
try:
    import os as _os
    MANUAL = json.load(open(_os.environ.get("ARC_MANUAL", "manual_arc.json")))   # 项目目录里的手标点（可选）
except Exception: pass

def curve_manual(img, pts):
    w, h = img.size; sc = w / 512
    pts = np.array(pts, float); xs = (np.arange(512) + 0.5) * sc
    c = np.polyfit(pts[:, 0], pts[:, 1], 4); ys = np.polyval(c, xs)
    j = int(np.argmin(ys))
    return dict(c=[0, 0, 0, 0], ys=ys.tolist(), apex_x=float(xs[j]), apex_y=float(ys[j]), w=w, h=h, inliers=1.0, resid=0.0, sc=sc, manual=True)

def curve(img, key=None):
    if key in MANUAL: return curve_manual(img, MANUAL[key])
    w, h = img.size
    k = 512 / w
    a = np.asarray(img.convert("RGB").resize((512, int(h * k))).filter(ImageFilter.GaussianBlur(1.5)), dtype=np.float32)
    hh = a.shape[0]
    g = np.abs(a[3:] - a[:-3]).sum(-1)               # 纵向差
    top = int(hh * 0.12)
    noise = np.median(g[top:int(hh * 0.3)], axis=0)
    thr = np.maximum(36, noise * 5)
    ys = np.full(512, np.nan)
    for x in range(512):
        col = g[top:, x] > thr[x]
        run = col[:-2] & col[1:-1] & col[2:]
        if run.any(): ys[x] = np.argmax(run) + top + 1.5
    # 全分辨率细化：粗位置 ±10px 内找纵向梯度最大处
    F = np.asarray(img.convert("L").filter(ImageFilter.GaussianBlur(1.2)), dtype=np.float32)
    sc0 = 1 / k
    for x in range(512):
        if np.isnan(ys[x]): continue
        X = int((x + 0.5) * sc0); Y = int(ys[x] * sc0)
        y0, y1 = max(2, Y - 8), min(h - 3, Y + 18)
        if y1 <= y0: continue
        cols = F[y0 - 2:y1 + 3, max(0, X - 2):X + 3].mean(1)
        gg = np.abs(cols[4:] - cols[:-4])
        ys[x] = (y0 + np.argmax(gg)) * k
    xs = np.arange(512)
    ok = ~np.isnan(ys)
    # 鲁棒拟合 y = c0 + c2*(x-x0)^2 + c4*(x-x0)^4 + c1*(x-x0)
    xn = (xs - 256) / 256
    m = ok.copy()
    for it in range(6):
        A = np.stack([np.ones_like(xn), xn, xn**2, xn**4], 1)
        c, *_ = np.linalg.lstsq(A[m], ys[m], rcond=None)
        r = ys - A @ c
        s = np.nanmedian(np.abs(r[m])) * 2.5 + 2
        m = ok & (np.abs(r) < s)
    fx = lambda X: (np.stack([np.ones_like(X), X, X**2, X**4], 1) @ c)
    fine = np.linspace(-1, 1, 2001); fy = fx(fine)
    i = np.argmin(fy)
    inl = m.mean()
    res = float(np.median(np.abs((ys - fx(xn))[m])))
    sc = 1 / k
    # 平滑后的实测曲线（离群列用拟合补）
    yr = np.where(m, ys, fx(xn))
    from numpy.lib.stride_tricks import sliding_window_view as sw
    ysm = np.median(sw(np.pad(yr, 4, mode="edge"), 9), axis=1)
    j = int(np.argmin(ysm[40:-40])) + 40
    near = (np.abs(xs - j) <= 6)
    return dict(c=c.tolist(), ys=(ysm * sc).tolist(), apex_x=float((j + 0.5) * sc), apex_y=float(np.median(ysm[near]) * sc), w=w, h=h,
                inliers=round(float(inl), 3), resid=round(res * sc, 2), sc=sc)

def yat(p, xi):
    ys = np.asarray(p["ys"]); xs = (np.arange(len(ys)) + 0.5) * p["sc"]
    return np.interp(xi, xs, ys)

def solve(p, vh=H):
    """返回 sx, sy（源像素->输出像素），保证铺满且弧顶 (CX,CY)、两侧出画 y=EDGE。"""
    ax, ay, w, h = p["apex_x"], p["apex_y"], p["w"], p["h"]
    smin = max(CX / ax, CX / (w - ax), CY / ay)
    def f(sx):
        hw = CX / sx
        return (yat(p, ax - hw) + yat(p, ax + hw)) / 2 - ay
    def asym(sx):
        hw = CX / sx
        return float(yat(p, ax + hw) - yat(p, ax - hw))
    sx = smin
    if f(sx) * sx > EDGE - CY:
        lo, hi = smin, smin * 4
        for _ in range(60):
            mid = (lo + hi) / 2
            if f(mid) * mid > EDGE - CY: lo = mid
            else: hi = mid
        sx = hi
    sy = (EDGE - CY) / max(f(sx), 1e-3)
    sy = max(sy, (vh - CY) / (h - ay))
    return dict(k=0.0, sx=float(sx), sy=float(sy), ratio=round(float(sy / sx), 3), asym_out=round(asym(sx) * sy, 1),
                zoom=round(float(sx / smin), 3))

def render(img, p, s, ow=W, oh=H, oy0=0, z=1.0):
    """输出 (u,v) -> 源 (ax+(u-CX)/sx, ay+(v-cy)/(sy*(1+k*(u-CX)/CX)))；k 让左右两侧纵向比例不同，弧顶不动。"""
    sx, sy, k = s["sx"] * z, s["sy"] * z, s.get("k", 0.0)
    syt = s.get("syt", s["sx"]) * z      # 弧顶以上不拉伸（与横向同比例），只拉弧下
    P = 48
    img = Image.fromarray(np.pad(np.asarray(img), ((P, P), (P, P), (0, 0)), mode="edge"))
    ax, ay = p["apex_x"] + P, p["apex_y"] + P
    cy = CY + oy0
    n = 48; mesh = []
    for i in range(n):
        u0, u1 = ow * i // n, ow * (i + 1) // n
        def X(u): return ax + (u - CX) / sx
        def Y(u, v): return ay + (v - cy) / (sy * (1 + k * (u - CX) / CX)) if v >= cy else ay + (v - cy) / syt
        mesh.append(((u0, 0, u1, cy), (X(u0), Y(u0, 0), X(u0), Y(u0, cy), X(u1), Y(u1, cy), X(u1), Y(u1, 0))))
        mesh.append(((u0, cy, u1, oh), (X(u0), Y(u0, cy), X(u0), Y(u0, oh), X(u1), Y(u1, oh), X(u1), Y(u1, cy))))
    return img.transform((ow, oh), Image.MESH, mesh, resample=Image.BICUBIC)

def grid(fr, oy0=0):
    d = ImageDraw.Draw(fr)
    d.line((0, CY + oy0, fr.size[0], CY + oy0), fill=(255, 0, 255), width=2)
    d.line((CX, 0, CX, fr.size[1]), fill=(255, 0, 255), width=2)
    for x in (0, fr.size[0] - 1):
        d.ellipse((x - 14, EDGE + oy0 - 14, x + 14, EDGE + oy0 + 14), outline=(0, 255, 0), width=4)
    d.ellipse((CX - 14, CY + oy0 - 14, CX + 14, CY + oy0 + 14), outline=(0, 255, 0), width=4)
    return fr

def align(img, vh=H, key=None):
    p = curve(img, key); s2 = solve(p, vh=vh)
    if p.get("manual"):
        s2["ratio"] = round(s2["sy"] / s2["sx"], 3)
        return p, s2, {"manual": True}, 0
    def meas(s2):
        q = curve(render(img, p, s2)); hw = 12
        return dict(apex_x=round(q["apex_x"]-CX,1), apex_y=round(q["apex_y"]-CY,1), L=round(float(yat(q, hw))-EDGE,1), R=round(float(yat(q, W-hw))-EDGE,1))
    p = dict(p); sgn = 1.0
    v = meas(s2)
    for it in range(8):
        if max(abs(v["apex_x"]), abs(v["apex_y"]), abs(v["L"]), abs(v["R"])) < 4: break
        p["apex_x"] += v["apex_x"] / s2["sx"]; p["apex_y"] += v["apex_y"] / s2["sy"]
        mean = (v["L"] + v["R"]) / 2 - v["apex_y"]
        if not np.isfinite(mean) or EDGE - CY + mean < 50: break
        s2["sy"] *= (EDGE - CY) / (EDGE - CY + mean)
        s2["sy"] = max(s2["sy"], (vh - CY) / (p["h"] - p["apex_y"]))
        # 割线法解 k：asym(k) = R-L -> 0
        a0 = v["R"] - v["L"]; t0 = s2.get("k", 0.0); t1 = t0 + 0.01
        s2["k"] = t1; a1 = (lambda q: q["R"] - q["L"])(meas(s2))
        slope = (a1 - a0) / (t1 - t0) if abs(a1 - a0) > 1e-6 else 0
        s2["k"] = float(np.clip(t0 - a0 / slope, -0.25, 0.25)) if slope else t0
        v2 = meas(s2)
        v = v2
    s2["ratio"] = round(s2["sy"] / s2["sx"], 3)
    fr = np.asarray(render(img, p, s2, W, vh + (vh - H), vh - H))
    corner = int((fr.sum(-1) == 0).sum())
    return p, s2, v, corner

if __name__ == "__main__":
    cmd, f = sys.argv[1], sys.argv[2]
    img = Image.open(f).convert("RGB")
    if cmd == "norm":
        # Muse 用 3:2：标准帧 1920x1080 上下各补 100 -> 1920x1280，再缩到 1536x1024
        p, s2, v, corner = align(img, H + 100, f.split('/')[-1][:-4])
        big = render(img, p, s2, W, H + 200, 100)
        big.resize((1536, 1024), Image.LANCZOS).save(sys.argv[3], quality=95)
        grid(render(img, p, s2).copy()).resize((960, 540)).save(sys.argv[4], quality=80)
        print(json.dumps({"key": f.split("/")[-1][:-4], "ratio": s2["ratio"], "zoom": s2["zoom"], "k": round(s2["k"],3), "resid": p["resid"], "inl": p["inliers"], "corner": corner, "verify": v}))
    elif cmd == "params":
        # 视频首帧 -> 标准帧参数（渲染用）
        p, s2, v, corner = align(img, H)
        out = dict(apex_x=p["apex_x"], apex_y=p["apex_y"], w=p["w"], h=p["h"], sx=s2["sx"], sy=s2["sy"], k=s2["k"], verify=v, corner=corner)
        json.dump(out, open(sys.argv[3], "w")); print(json.dumps(out))
        if len(sys.argv) > 4: grid(render(img, p, s2).copy()).resize((960, 540)).save(sys.argv[4], quality=80)
