#!/usr/bin/env python3
"""从 shots.json 生成每一刀的 GPT 生图提示词 + Muse 图生视频提示词，写到 prompts.md（可直接复制粘贴）。
用法（在项目目录里）: python3 prompts.py shots.json [城市英文名]
shots.json 每行: [key, 主体(英文), 上半部背景(英文), 配色(英文), Muse 动作(中文), 可选: 弧上方允许出现的东西(英文)]
最后一行是落版：主体写“a grassy dome hilltop with one tiny person standing on the apex”，背景写城市地标黄昏全景。"""
import json, sys

ARC = ("fills the entire lower half of the frame like a planet horizon. Its curved top edge is one smooth symmetric arc spanning the FULL width of the frame: "
       "it leaves the frame at the left edge at about 80% of the image height (low, near the bottom), rises smoothly to its highest point exactly at the horizontal center, "
       "where the apex sits exactly at the vertical middle of the image (50% height), then descends and leaves the frame at the right edge at exactly the same 80% height. "
       "Perfectly symmetric and centered, the arc must touch both side edges.")

def gpt_prompt(row, city):
    key, subj, bg, col, _motion = row[:5]
    above = row[5] if len(row) > 5 else None
    top = (f"The upper half is mostly {bg}; {above}; keep the area just above the apex readable for a title." if above
           else f"The upper half is clean, uncluttered {bg}, with nothing in it, leaving empty space above the apex for a title.")
    p = (f"Please generate one image (wide landscape 3:2). Photorealistic cinematic still, {city}. Strict composition: one enormous dome-shaped subject, {subj}, {ARC} "
         f"{top} Premium commercial photography, crisp sharp detail on the dome edge; the arc outline must be one clean smooth continuous curve (not ragged or bumpy), "
         f"symmetric left and right, {col} palette. No text, no letters, no logo, no watermark, no frame border.")
    if "person" not in subj: p += " No people."
    return p

def muse_prompt(row):
    return ("用这张图作首帧生成视频：镜头完全固定，构图和下方穹顶的位置、大小和原图一模一样，主体不要旋转、不要移动，"
            f"不要加任何原图没有的东西；只加很轻的自然动作——{row[4]}。最短时长、原图横版比例、无文字无水印。")

if __name__ == "__main__":
    shots = json.load(open(sys.argv[1])); city = sys.argv[2] if len(sys.argv) > 2 else "the city"
    out = [f"# {city} 圆弧宣传片 · 逐刀提示词（{len(shots)} 刀）\n",
           "GPT：每刀新开一次对话或同一对话逐条发，出图后下载存成 `ai/<key>.png`。\n",
           "Muse：先跑 `norm_all.py`，把 `norm/<key>.jpg` 作为首帧上传，再发下面的 Muse 提示词，下载视频存成 `muse/<key>.mp4`。\n"]
    for i, r in enumerate(shots):
        out += [f"\n## {i:02d} `{r[0]}`\n", "**GPT 生图：**\n", "```", gpt_prompt(r, city), "```",
                "**Muse 图生视频：**\n", "```", muse_prompt(r), "```"]
    open("prompts.md", "w").write("\n".join(out) + "\n")
    print("写好 prompts.md：", len(shots), "刀")
