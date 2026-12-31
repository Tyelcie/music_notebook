# 音乐记谱程序

## Windows 播放准备

`uv` 会安装 Python 绑定 `pyfluidsynth`。播放还需要 FluidSynth 原生运行库和钢琴音色库，两者均不随 Git 仓库分发。

1. 把 `Stein Grand Piano.SF2` 放在 `main.py` 旁边。如果系统已经能通过 `PATH` 加载 FluidSynth，可直接运行。
2. 从 [FluidSynth 官方发布页](https://github.com/FluidSynth/fluidsynth/releases/tag/v2.6.4) 下载与 Python 架构匹配的压缩包。Windows x64 版 Python 可用 `fluidsynth-v2.6.4-win10-x64-cpp11.zip`。
3. 在项目根目录创建 `.fluidsynth`，把解压后的整个 `bin` 文件夹放进去。确认 `.fluidsynth/bin/libfluidsynth-3.dll` 和同目录下的其他 DLL 都在。

## 运行

在项目目录运行，参数为 `musics` 目录中的乐谱名称，不带 `.json`：

```powershell
uv run main.py classroom
```

程序读取 `musics/classroom.json`，只生成同名 `.html` 文件，然后播放乐谱。打开 HTML 可阅谱、打印或另存为 PDF，不再输出独立 SVG。
目前使用 C 调、60 BPM，音色库和输出设备沿用 `player.py` 中的设置。

只生成乐谱、不播放时，添加 `--no-play`，无需配置 FluidSynth 运行库和音色库：

```powershell
uv run main.py classroom --no-play
```

可使用 `--title` 单独指定简谱标题，文件名保持不变；省略时以文件名为标题：

```powershell
uv run main.py classroom --title "上课铃"
```

查看命令行帮助：

```powershell
uv run main.py --help
```

目录职责：

```text
main.py                 命令行入口、读取乐谱
player.py               MIDI 转换、时长计算、播放调度
note_notation.py        播放和绘谱共用的数字简谱解析
rendering/
    __init__.py         导出 draw_score
    layout.py           小节宽度计算、自动换行、A4 分页
    svg.py              矢量谱页绘制、HTML 输出
musics/                 JSON 乐谱、HTML 预览
Stein Grand Piano.SF2   钢琴音色库
```

在代码中调用：

```python
from player import get_midi, get_note, play_melody
from rendering import draw_score

# 返回生成的 HTML 路径。
draw_score(sections, output="score.html")
```

打印乐谱：

1. 用浏览器打开生成的 `musics/classroom.html`。
2. 点击“打印 / 另存为 PDF”，选择 A4 纵向、100% 缩放，关闭浏览器页眉页脚。
3. 可以直接打印，或在打印目标中选择另存为 PDF。

谱面预留 15 毫米页边距，根据音符密度在小节线处自动换行，多个声部始终一起换行、换页。
每页重复标题和调号、速度信息，并显示页码。跨行、跨页的延音线分成两端绘制。
较短声部以休止补到全曲结束，最后不足四拍的小节保留实际长度。

HTML 内嵌每页的 SVG 矢量图，保留放大清晰度和打印质量，无需单独的 SVG 文件。
目前仍采用 4/4 拍，支持 0.125 拍的正整数倍和单附点，不支持三连音与复附点。
特别密集的单小节会适当缩小；若缩放后字号低于可读范围，会明确报错。

### 电子书阅读器阅谱

在 HTML 顶部点击“打印 / 另存为 PDF”，在浏览器打印窗口中选择另存为 PDF，再把文件传到支持 PDF 的阅读器。PDF 保留乐谱的分页、歌词和连线位置，可使用阅读器的缩放功能阅谱。

HTML 已内嵌矢量谱页，单独复制这个文件也能离线阅谱、打印，无需携带 JSON 或其他文件。

### 减时线分组

当前 4/4 拍按四分音符一拍自动连接减时线：同一拍内的两个八分音符连一层，四个十六分音符连两层。八分与十六分音符混合时连接共有的层，额外的减时线保留在对应音符下；附点音符也按实际时值判断。

分组依据音符在小节中的拍位，不是每凑够两个或四个就连接。同一拍内不足四个的十六分音符也可以连接；默认在休止符、拍边界和小节线处断开。跨拍音符保持原有时值写法，不为了连线额外拆分。连线仅改变谱面显示，JSON 和播放时值无需修改。

### 前倚音

在主音上添加 `grace` 列表，列表中的音按顺序作为前倚音，画在主音左上方。歌词仍写在主音下方。例如把两个十六分音符和一个八分音符合并为一组：

```json
{"note": ["2"], "beats": 1, "grace": ["2", "3"], "grace_beats": 0.5, "lyric": ["无"]}
```

- `note`：主音，沿用单音或和弦的写法。
- `beats`：整组占用的拍数，也是谱面主音的标称时值，已包含倚音的播放时间。本例仍占一拍，不会改变后续音符的拍位。
- `grace`：前倚音字符串列表，支持升降号和八度后缀，例如 `["#2", "3+"]`；不能包含休止符或和弦。
- `grace_beats`：可选，控制播放时全部倚音共占多少拍，各倚音均分这段时间，其余时间由主音演奏。必须大于零且小于 `beats`。本例实际播放为 `0.25 + 0.25 + 0.5` 拍。

省略 `grace_beats` 时，每个倚音默认占 0.125 拍，全部倚音最多占整组时长的一半。这是程序的试听策略，并非所有风格通用的演奏规则。倚音单音画一层、多个画两层小减时线；小音符的线数不决定实际播放占时。当前支持从主音时间中借时的前倚音，不支持后倚音或从前一个事件借时。

倚音和歌词只出现在主音起始处，主音跨小节或换行延长时不会重复。旧乐谱无需添加这些字段。

### 歌词

每个音符可添加 `lyric` 字符串列表，依次填写第一段、第二段等段落在该音符上的歌词：

```json
{"note": ["6-"], "beats": 0.5, "lyric": ["清", "清"]}
```

各段歌词从上到下排列，居中绘制在对应音符下方。某段没有歌词时用 `""` 占位，例如 `"lyric": ["", "清"]`；没有歌词的音符可省略该字段或使用空列表。一个音符对应多个字时，将这些字写在同一个字符串中。

绘谱会为歌词预留水平间距和行高，并自动调整换行、分页。音符拆分或跨小节延音时，歌词仅显示在起始音符下方。HTML、打印结果和另存的 PDF 均包含歌词。

运行绘谱检查：

```powershell
uv run python -m unittest discover -s tests
```
