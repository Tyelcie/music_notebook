"""生成分页简谱的 SVG 总览，以及可按 A4 打印的 HTML。"""

from html import escape
from pathlib import Path

from .layout import (DOTTED_BASES, GRACE_SIZE, LYRIC_SIZE, MARGIN, NOTE_SIZE, PAGE_HEIGHT, PAGE_WIDTH,
                     grace_geometry, layout_score, shared_underline_count, underline_count)


def _number(value):
    return f"{float(value):.3f}".rstrip("0").rstrip(".")


class Svg:
    """按布局坐标写入矢量图元，所有可见文本都进行转义。"""

    def __init__(self):
        self.parts = []

    def text(self, x, y, value, size=NOTE_SIZE, anchor="middle", kind="", color="#202733"):
        self.parts.append(f'<text class="{kind}" x="{_number(x)}" y="{_number(y)}" '
                          f'font-size="{size}" text-anchor="{anchor}" fill="{color}">{escape(str(value))}</text>')

    def line(self, x1, y1, x2, y2, kind="", color="#202733", stroke_width=1.2):
        self.parts.append(f'<line class="{kind}" x1="{_number(x1)}" y1="{_number(y1)}" '
                          f'x2="{_number(x2)}" y2="{_number(y2)}" stroke="{color}" stroke-width="{stroke_width}"/>')

    def dot(self, x, y, kind):
        self.parts.append(f'<circle class="{kind}" cx="{_number(x)}" cy="{_number(y)}" r="1.8"/>')

    def tie(self, x1, x2, y, kind="tie"):
        self.parts.append(f'<path class="{kind}" d="M {_number(x1)} {_number(y)} '
                          f'Q {_number((x1 + x2) / 2)} {_number(y - 15)} {_number(x2)} {_number(y)}" '
                          'fill="none" stroke="#202733" stroke-width="1.2"/>')


def _draw_grace(svg, segment, x, y):
    """把前倚音画在主音左上方，小音符共用减时线并用弧线引向主音。"""
    offsets, baseline, _, _ = grace_geometry(segment)
    grace_y = y + baseline
    levels = 2 if len(segment.grace) > 1 else 1
    svg.parts.append('<g class="grace">')
    for offset, (number, accidental, octave) in zip(offsets, segment.grace):
        grace_x = x + offset
        svg.text(grace_x, grace_y, number, GRACE_SIZE, kind="grace-note")
        if accidental:
            svg.text(grace_x - 12, grace_y - 2, "♯" if accidental == "#" else "♭",
                     11, kind="grace-accidental")
        for dot in range(abs(octave)):
            dot_y = grace_y - 18 - 5 * dot if octave > 0 else grace_y + 11 + levels * 3 + 5 * dot
            svg.dot(grace_x, dot_y, "grace-octave-dot")
    for level in range(levels):
        svg.line(x + offsets[0] - 5, grace_y + 4 + level * 3,
                 x + offsets[-1] + 5, grace_y + 4 + level * 3, "grace-underline", stroke_width=1)
    lower = max((max(0, -n[2]) for n in segment.grace), default=0)
    start_x = x + (offsets[0] + offsets[-1]) / 2
    start_y = grace_y + 4 + (levels - 1) * 3
    if lower:
        # 低八度点位于减时线下方，连接线下移以避开它们。
        start_y = grace_y + 11 + levels * 3 + 5 * (lower - 1) + 4
    end_x = x - (28 if any(n[1] for n in segment.chord) else 10)
    end_y = y - 13
    # 从最下层减时线的中点向下引出，转过四分之一圆后水平指向主音。
    radius = min(end_x - start_x, end_y - start_y)
    svg.parts.append(f'<path class="grace-slur" d="M {_number(start_x)} {_number(start_y)} '
                     f'V {_number(end_y - radius)} '
                     f'A {_number(radius)} {_number(radius)} 0 0 0 '
                     f'{_number(start_x + radius)} {_number(end_y)} H {_number(end_x)}" '
                     'fill="none" stroke="#202733" stroke-width="1" stroke-linecap="round"/>')
    svg.parts.append('</g>')


def _draw_system(svg, system, final=False):
    svg.parts.append(f'<g class="system" data-start="{system.start}" data-end="{system.end}" '
                     f'transform="translate({_number(MARGIN)} {_number(system.y)}) scale({_number(system.scale)})">')
    for measure, left, width in zip(system.measures, system.positions, system.widths):
        svg.text(left + 5, 13, measure.index + 1, 10, "start", "measure-number", "#68717d")
    for voice_index, voice in enumerate(system.voices):
        svg.parts.append(f'<g class="voice" data-index="{voice_index}">')
        for row, name in enumerate(voice.name_lines):
            svg.text(0, voice.baselines[0] + row * 17, name, 13, "start", "voice-label")
        for x in system.positions:
            svg.line(x, voice.top + 14, x, voice.bottom - 4, "barline", "#68717d")
        if final:
            # 终止小节线左细右粗，整体放在谱行边界以内。
            svg.line(system.width - 7, voice.top + 14, system.width - 7,
                     voice.bottom - 4, "final-barline thin")
            svg.line(system.width - 2, voice.top + 14, system.width - 2,
                     voice.bottom - 4, "final-barline thick", stroke_width=3.6)
        else:
            svg.line(system.width, voice.top + 14, system.width,
                     voice.bottom - 4, "barline", "#68717d")
        previous = None
        for measure in system.measures:
            for segment in measure.voices[voice_index]:
                x = system.x_at(segment.start)
                svg.parts.append(f'<g class="event" data-start="{segment.start}" data-duration="{segment.duration}">')
                if segment.tie_from:
                    if previous is None:
                        svg.tie(system.label_width + 2, x, voice.tie_y, "tie tie-in")
                    else:
                        svg.tie(system.x_at(previous.last_symbol), x, voice.tie_y)
                if segment.tie_to and segment.end == system.end:
                    svg.tie(system.x_at(segment.last_symbol), system.width - 2, voice.tie_y, "tie tie-out")
                if segment.grace:
                    _draw_grace(svg, segment, x, voice.baselines[0])
                lines = underline_count(segment.duration)
                shared_lines = shared_underline_count(previous, segment)
                for row, (number, accidental, octave) in enumerate(segment.chord or ((0, "", 0),)):
                    y = voice.baselines[row]
                    svg.text(x, y, number, kind="note")
                    if segment.duration in DOTTED_BASES:
                        svg.dot(x + 16, y - 8, "duration-dot")
                    if accidental:
                        svg.text(x - 17, y - 3, "♯" if accidental == "#" else "♭", 17, kind="accidental")
                    for dot in range(abs(octave)):
                        dot_y = y - 27 - dot * 6 if octave > 0 else y + 13 + lines * 4 + dot * 6
                        svg.dot(x, dot_y, "octave-dot")
                    for level in range(lines):
                        svg.line(x - 8, y + 5 + level * 4, x + 8, y + 5 + level * 4, "underline")
                    # 只连接相邻和弦共有的行，单独的减时线仍保留原长。
                    if shared_lines and row < len(previous.chord):
                        for level in range(shared_lines):
                            beam_y = y + 5 + level * 4
                            svg.line(system.x_at(previous.start) + 8, beam_y,
                                     x - 8, beam_y, "underline beam")
                    for beat in range(1, int(segment.duration)):
                        next_x = system.x_at(segment.start + beat)
                        if segment.chord:
                            svg.line(next_x - 7, y - 8, next_x + 7, y - 8, "duration-line")
                        else:
                            svg.text(next_x, y, 0, kind="note")
                for row, lyric in enumerate(segment.lyrics):
                    if lyric:
                        svg.text(x, voice.lyric_baselines[row], lyric, LYRIC_SIZE, kind="lyric")
                svg.parts.append("</g>")
                previous = segment
        svg.parts.append("</g>")
    # 多声部共用的起始线，明确每组声部一起读取。
    svg.line(system.label_width, system.voices[0].top + 14,
             system.label_width, system.voices[-1].bottom - 4, "system-line")
    svg.parts.append("</g>")


def _page_content(layout, page_index, key, bpm):
    svg = Svg()
    svg.parts.append(f'<rect width="{_number(PAGE_WIDTH)}" height="{_number(PAGE_HEIGHT)}" fill="white"/>')
    svg.parts.append('<g fill="#202733" font-family="Microsoft YaHei, Noto Sans CJK SC, sans-serif">')
    for index, title in enumerate(layout.title_lines):
        svg.text(PAGE_WIDTH / 2, MARGIN + 24 + index * 32, title, 24, kind="score-title")
    svg.text(MARGIN, layout.body_top - 20, f"1 = {key}    4/4    每分钟 {bpm} 拍", 13, "start", "score-info")
    for system in layout.pages[page_index]:
        _draw_system(svg, system, final=system.end == layout.total)
    svg.text(PAGE_WIDTH / 2, PAGE_HEIGHT - MARGIN / 2,
             f"第 {page_index + 1} 页 / 共 {len(layout.pages)} 页", 11, kind="page-number", color="#68717d")
    svg.parts.append("</g>")
    return "\n".join(svg.parts)


def _page_svg(content):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="210mm" height="297mm" '
            f'viewBox="0 0 {_number(PAGE_WIDTH)} {_number(PAGE_HEIGHT)}">\n{content}\n</svg>')


def _print_html(pages, title):
    sheets = "\n".join(f'<section class="page" aria-label="第 {i + 1} 页">{_page_svg(content)}</section>'
                       for i, content in enumerate(pages))
    return f'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(str(title))} — 简谱打印</title>
<style>
@page {{ size: A4 portrait; margin: 0; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: #e9edf1; font-family: "Microsoft YaHei", sans-serif; }}
.toolbar {{ padding: 16px; text-align: center; color: #303945; }}
.toolbar button {{ padding: 8px 20px; cursor: pointer; font: inherit; }}
.toolbar p {{ margin: 10px 0 0; font-size: 14px; }}
.page {{ width: 210mm; height: 297mm; margin: 20px auto; background: white;
         box-shadow: 0 2px 14px #0002; break-inside: avoid; break-after: page; }}
.page:last-child {{ break-after: auto; }}
.page svg {{ display: block; width: 100%; height: 100%; }}
@media print {{
  html, body {{ margin: 0; padding: 0; background: white; }}
  .toolbar {{ display: none; }}
  .page {{ margin: 0; box-shadow: none; }}
}}
</style>
</head>
<body>
<div class="toolbar">
  <button type="button" onclick="window.print()">打印 / 另存为 PDF</button>
  <p>A4 纵向 · 共 {len(pages)} 页。打印时使用 100% 缩放并关闭浏览器页眉页脚，谱面已预留 15 毫米页边距。</p>
</div>
{sheets}
</body>
</html>
'''


def draw_score(playbook, output="score.svg", key="C", bpm=60, title="简谱预览"):
    """按 A4 宽度自动换行、分页，返回 SVG 总览路径，同时生成同名打印 HTML。

    保持 4/4 拍；支持 0.125 拍的正整数倍、单附点、和弦、休止及跨行延音。
    SVG 总览纵向展示所有页面；打印请打开同名 HTML，每张纸对应一个页面。
    """
    output = Path(output)
    if output.suffix.lower() != ".svg":
        raise ValueError("绘谱输出文件必须使用 .svg 扩展名。")
    layout = layout_score(playbook, title)
    pages = [_page_content(layout, i, key, bpm) for i in range(len(layout.pages))]
    # SVG 没有通用的多页打印语义，总览与打印文档共用相同的页面图元。
    overview = [f'<svg xmlns="http://www.w3.org/2000/svg" width="210mm" height="{297 * len(pages)}mm" '
                f'viewBox="0 0 {_number(PAGE_WIDTH)} {_number(PAGE_HEIGHT * len(pages))}">']
    for index, content in enumerate(pages):
        overview.append(f'<g class="page" data-page="{index + 1}" transform="translate(0 {_number(index * PAGE_HEIGHT)})">{content}</g>')
    overview.append("</svg>")
    output.write_text("\n".join(overview), encoding="utf-8")
    output.with_suffix(".html").write_text(_print_html(pages, title), encoding="utf-8")
    return output
