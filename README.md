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

程序读取 `musics/classroom.json`，生成 `musics/classroom.svg` 和 `musics/classroom.html`，然后播放乐谱。
目前使用 C 调、60 BPM，音色库和输出设备沿用 `player.py` 中的设置。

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
    svg.py              SVG 绘制、打印 HTML 输出
musics/                 JSON 乐谱、SVG 总览和打印 HTML
Stein Grand Piano.SF2   钢琴音色库
```

在代码中调用：

```python
from player import get_midi, get_note, play_melody
from rendering import draw_score
```

打印乐谱：

1. 用浏览器打开生成的 `musics/classroom.html`。
2. 点击“打印 / 另存为 PDF”，选择 A4 纵向、100% 缩放，关闭浏览器页眉页脚。
3. 可以直接打印，或在打印目标中选择另存为 PDF。

谱面预留 15 毫米页边距，根据音符密度在小节线处自动换行，多个声部始终一起换行、换页。
每页重复标题和调号、速度信息，并显示页码。跨行、跨页的延音线分成两端绘制。
较短声部以休止补到全曲结束，最后不足四拍的小节保留实际长度。

SVG 是所有页面纵向拼接的矢量总览；需要多页打印时请使用 HTML。
目前仍采用 4/4 拍，支持 0.125 拍的正整数倍和单附点，不支持三连音与复附点。
特别密集的单小节会适当缩小；若缩放后字号低于可读范围，会明确报错。

运行绘谱检查：

```powershell
uv run python -m unittest discover -s tests
```
