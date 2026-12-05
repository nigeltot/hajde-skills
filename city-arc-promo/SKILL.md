---
name: city-arc-promo
description: 做“圆弧视觉语法”城市 / 地区宣传片：34 刀快切，每刀画面下半部是同一条圆弧（弧顶在画面正中、两端在左右边出画），按鼓点越切越快，叠 There’s / more to / discover / 城市名，落版是城市宏伟地标黄昏 + 弧顶小人。用户说“给 XX 城市做一条圆弧宣传片 / 城市宣传片 / 像广东那条一样的片子”时使用。只需要 ChatGPT（出图）+ Muse（图生视频）+ 本机 Python / ffmpeg。
---

# 圆弧城市宣传片（city-arc-promo）

成片样例：广东宣传片 v6d（21 秒，抖音 7715734482224958774）。本 skill 就是那条片子的完整做法，换城市只换清单和配乐。

**一句话用法**：在 Claude Code 里说“用 city-arc-promo 给 <城市> 做一条圆弧宣传片”。Claude 按下面 7 步走；新人自己做也照这 7 步，每步都有现成脚本。

## 0. 准备（一次）

- Python 3.9+：`pip install numpy pillow librosa`；装好 `ffmpeg`。
- 账号：ChatGPT（能出图）、Muse（muse.ai，网页里能“用图片生成视频”）。Muse 免费额度约 **24 小时 28 条**，34 刀要分两天或补别的工具（见第 4 步）。
- 新建项目目录（别放 iCloud 同步目录，抽帧很多）：
  ```
  <项目>/shots.json   ai/   muse/   music/
  ```
  脚本都在本 skill 的 `scripts/`，下面用 `$S` 指这个目录，命令都在项目目录里跑。

## 1. 列 34 刀清单 `shots.json`（最关键，决定片子好不好）

每行：`[key, 主体(英文), 上半部背景(英文), 配色(英文), Muse 动作(中文), 可选: 弧上方允许的东西(英文)]`。完整范例：`examples/guangdong_shots.json`。

硬规则（都是返工换来的）：
1. **每一刀都要一眼认出是这个城市**：地标、名小吃、名工艺、标志性建筑细部。去掉文件名还认得出吗？普通绿山、月亮、荷叶、沙滩、溶洞、海豚、火龙这类“泛”画面一律不要。
2. **主体要能长成“穹顶”**：建筑屋顶 / 穹顶、碗沿、点心顶、圆形工艺品、树冠、桥拱都行。
3. **前 12 刀放大气的**（地标、大场景），后面快切段放小吃和工艺，**吃的和不吃的交替**，相邻两刀底色一深一浅、颜色别撞。
4. **别让 3 刀以上同类连着**（连着都是暗底、都是“龙 + 多彩”会在快切里糊成一团）。
5. 弧上方可以有东西（雕像、塔尖、飘色人物），写在第 6 列；不写就是空天空 / 纯色背景留给字。
6. **第 34 刀落版**：城市最宏伟的地标黄昏全景，前景是草坡穹顶，弧顶站一个小人背影；地标放画面一侧，中间留天空放城市名。范例 `n33_spring_bamboo`。
7. 同一城市做第二版时，素材（含背景里的地标）不和上一版重复。

列完先给用户过目再出图。

## 2. GPT 出图

```
python3 $S/prompts.py shots.json "Chengdu, China"
```
生成 `prompts.md`：每刀一段 GPT 提示词 + 一段 Muse 提示词。把 GPT 提示词逐条发给 ChatGPT，出图下载成 `ai/<key>.png`。

## 3. 对弧 + 自查

```
python3 $S/norm_all.py shots.json
```
- 每张自动测弧、对齐，输出 `norm/<key>.jpg`（Muse 首帧）和 `check/_sheet.jpg`（总览）。
- 打印 `OK`（误差 ≤6 像素）/ `可用`（≤35，两端略偏，快切看不出）/ `重做`。
- 看总览：弧不圆、弧被雕像或楼挡住测歪、主体认不出 → 改提示词重出。实在测不准的（雕像、海平线干扰），在项目里建 `manual_arc.json` 手标弧线点（格式见 `examples/guangdong_manual_arc.json`，坐标是原图缩到 512 宽后的像素），再跑一次。
- 拼总览自查一次“全是这个城市、没有撞脸”，再进第 4 步。

## 4. Muse 图生视频

- 在 Muse 新开一个旁聊，逐刀：上传 `norm/<key>.jpg` → 粘贴 `prompts.md` 里这刀的 Muse 提示词 → 下载视频存成 `muse/<key>.mp4`。
- Muse 出 1152×768、10 秒；渲染只取开头 6.5 秒里的一段。
- 主体被改了构图（多出湖面、倒影、镜头移动）就重来，提示词里加“画面里不要出现 XX”。
- **额度用完**：①等 24 小时；②用其他图生视频（如 Seedance，输入同一张 `norm/<key>.jpg`，镜头锁死）；③快切段（半拍一刀约 0.28 秒）可以不要视频，`render.py` 发现没有 `muse/<key>.mp4` 会自动用 `norm/<key>.jpg` 静帧加轻推顶上，肉眼看不出。慢段（前 3 刀）和落版尽量要视频。

## 5. 配乐卡点

挑一首**有渐强的鼓曲**（战鼓、电影预告鼓，100–120 BPM 最好），正文段约 17 秒越来越密，结尾有一记重击。广东版用 Pixabay「War Drums」173853。
```
python3 $S/timeline.py analyze music/song.mp3          # 看 BPM 和最强起音
python3 $S/timeline.py build music/song.mp3 --start 37.13 --land 79.34
```
- `--start`：正文从曲子的哪个拍点开始；`--land`：落版那一记重击在曲子里的秒数。
- 默认节奏：2 拍 ×3 → 1 拍 ×18 → 半拍 ×12 → 落版 4.5 秒，共 34 刀；8–16 秒自动渐强 3.5 dB；落版前 0.3 秒柔和压低 7 dB；重击压 2.5 dB；整体 -14 LUFS。
- 140 BPM 以上用 `--pattern "4x3,2x9,1x9,0.5x11,1.5x1"`，否则半拍一刀太短看不清。
- **不要在落版前做硬静音**（试过 0.24 秒静音，听着像音频断了）。

## 6. 渲染

```
python3 $S/render.py --city Chengdu --still 2,9.5,12.5,16,19.5   # 先出 5 张静帧看字和弧位（work/still/）
python3 $S/render.py --city Chengdu --threads 4                   # 出 out.mp4（1920×1080 25fps）
```
- 每刀用切入帧重新测弧，测不准自动退回“固定映射”（norm 图本来就对好弧，Muse 不改构图时固定映射就是准的）。`work/pcheck/` 有每刀对弧检查图。
- 字：0–11 刀无字，12–14 刀 There’s，15–20 刀 more to，21–32 刀 discover（越来越大），落版城市名淡入；字色沿用上一刀，只有看不清才换黑 / 白。
- 整片渲染 CPU 要十几分钟，电脑吃力就放云主机跑（把项目目录和 `$S` 一起传上去）。

## 7. 出片前自查

- 抽每刀中间帧拼一张图：有没有认不出的、相邻撞色撞类的。
- 量响度：`ffmpeg -i out.mp4 -af ebur128 -f null -`，Integrated 约 -14 LUFS。
- 听 15–17 秒：渐强到落版是否连贯，重击是否落在切到落版那一帧。
- 发布：横屏 16:9；封面用落版城市名那一帧；配乐若用参考片原声要先确认授权。

## 文件

- `scripts/prompts.py` 出提示词；`scripts/arcfit.py` 测弧 / 对齐核心；`scripts/norm_all.py` 批量对弧 + 总览；`scripts/timeline.py` 拍点切点 + 音轨；`scripts/render.py` 渲染。
- `fonts/Newsreader.ttf`（OFL 字体）。
- `examples/guangdong_shots.json` 广东 34 刀清单；`examples/guangdong_manual_arc.json` 手标范例。
