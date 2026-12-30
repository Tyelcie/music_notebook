"""简谱时值拆分、按小节换行和 A4 分页，不依赖音频设备。"""

from dataclasses import dataclass
from fractions import Fraction
from math import sqrt
import unicodedata

from note_notation import normalize_notes, normalize_sections, parse_note


PX_PER_MM = 96 / 25.4
PAGE_WIDTH = 210 * PX_PER_MM
PAGE_HEIGHT = 297 * PX_PER_MM
MARGIN = 15 * PX_PER_MM
NOTE_SIZE = 22
BAR_BEATS = Fraction(4)
DOTTED_BASES = {
    Fraction(3, 2): Fraction(1),
    Fraction(3, 4): Fraction(1, 2),
    Fraction(3, 8): Fraction(1, 4),
}
LENGTHS = sorted({Fraction(1, 8), Fraction(1, 4), Fraction(1, 2),
                  Fraction(1), Fraction(2), Fraction(3), Fraction(4),
                  *DOTTED_BASES}, reverse=True)


@dataclass(frozen=True)
class Segment:
    """一个小节内可直接记写的音符或和弦。"""

    start: Fraction
    duration: Fraction
    chord: tuple
    tie_from: bool = False
    tie_to: bool = False

    @property
    def end(self):
        return self.start + self.duration

    @property
    def last_symbol(self):
        return self.start + max(0, int(self.duration) - 1)


@dataclass
class Measure:
    """所有声部共享的小节列坐标，确保同一拍上下对齐。"""

    index: int
    start: Fraction
    end: Fraction
    voices: list
    columns: dict
    width: float


@dataclass
class VoiceLayout:
    name_lines: list
    top: float
    baselines: list
    bottom: float
    tie_y: float


@dataclass
class System:
    """一起换行的一组声部。坐标先在局部计算，再整体平移、缩放。"""

    measures: list
    positions: list
    widths: list
    voices: list
    label_width: float
    width: float
    height: float
    scale: float = 1
    y: float = 0

    @property
    def start(self):
        return self.measures[0].start

    @property
    def end(self):
        return self.measures[-1].end

    def x_at(self, position):
        for measure, left, width in zip(self.measures, self.positions, self.widths):
            if measure.start <= position < measure.end:
                return left + measure.columns[position] * width / measure.width
        raise ValueError("音符位置不在当前谱行内。")


@dataclass
class ScoreLayout:
    pages: list
    title_lines: list
    body_top: float
    total: Fraction


def text_width(text, size):
    """估算中英文混排宽度，按宽字符预留空间。"""
    return sum(size if unicodedata.east_asian_width(c) in "WF" else size * 0.62 for c in text)


def wrap_text(text, size, width):
    lines, current = [], ""
    for char in str(text):
        if char == "\n":
            lines.append(current)
            current = ""
        else:
            if current and text_width(current + char, size) > width:
                lines.append(current)
                current = ""
            current += char
    lines.append(current)
    return lines


def underline_count(duration):
    base = DOTTED_BASES.get(duration, duration)
    return {Fraction(1, 2): 1, Fraction(1, 4): 2, Fraction(1, 8): 3}.get(base, 0)


def split_event(start, duration, chord):
    """保持准确拍数，只在小节边界或必要的时值拆分处连接延音线。"""
    segments = []
    remaining = duration
    while remaining:
        available = min(remaining, BAR_BEATS - start % BAR_BEATS)
        length = next(value for value in LENGTHS if value <= available)
        segments.append(Segment(start, length, chord,
                                bool(chord and segments), bool(chord and remaining > length)))
        start += length
        remaining -= length
    return segments


def _read_voices(sections):
    voices, total = [], Fraction(0)
    for name, notes in sections:
        position, segments = Fraction(0), []
        for item in notes:
            try:
                duration = Fraction(str(item["beats"]))
            except (ValueError, TypeError, ZeroDivisionError, KeyError) as error:
                raise ValueError(f"声部“{name}”的拍数无效。") from error
            if duration <= 0 or (duration * 8).denominator != 1:
                raise ValueError("绘谱时值必须是 0.125 拍的正整数倍，例如 1.5、0.75 或 0.375 拍。")
            chord = tuple(sorted((parse_note(n) for n in normalize_notes(item["note"])),
                                 key=lambda n: (n[2], n[0]), reverse=True))
            segments.extend(split_event(position, duration, chord))
            position += duration
        voices.append(segments)
        total = max(total, position)
    if not voices or not total:
        raise ValueError("乐谱至少需要一个有时值的声部。")
    # 较短的声部以休止补到全曲末尾，所有声部共用相同的小节边界。
    for voice in voices:
        end = voice[-1].end if voice else Fraction(0)
        voice.extend(split_event(end, total - end, ()))
    return voices, total


def _measure(index, voices, total):
    start = index * BAR_BEATS
    end = min(start + BAR_BEATS, total)
    # 列保存符号左右宽度；密集音符按实际占位留白，不把整首谱等比例拉长。
    bounds = {}
    for voice in voices:
        for segment in voice:
            left = 25 if any(n[1] for n in segment.chord) else 8
            right = 22 if segment.duration in DOTTED_BASES else 8
            old = bounds.get(segment.start, (0, 0))
            bounds[segment.start] = (max(left, old[0]), max(right, old[1]))
            for beat in range(1, int(segment.duration)):
                position = segment.start + beat
                old = bounds.get(position, (0, 0))
                bounds[position] = (max(8, old[0]), max(8, old[1]))
    columns = {}
    previous = None
    for position in sorted(bounds):
        left, right = bounds[position]
        if previous is None:
            x = 16 + left
        else:
            gap = max(bounds[previous][1] + left + 10, 31 * sqrt(float(position - previous)))
            x = columns[previous] + gap
        columns[position] = x
        previous = position
    width = columns[previous] + max(bounds[previous][1] + 16, 25 * sqrt(float(end - previous)))
    return Measure(index, start, end, voices, columns, max(66, width))


def _voice_layouts(measures, names, label_width):
    layouts, top = [], 28
    for index, name in enumerate(names):
        segments = [segment for measure in measures for segment in measure.voices[index]]
        rows = max((max(1, len(s.chord)) for s in segments), default=1)
        above, below = [22] * rows, [8] * rows
        for segment in segments:
            for row, (_, _, octave) in enumerate(segment.chord or ((0, "", 0),)):
                lines = underline_count(segment.duration)
                if octave > 0:
                    above[row] = max(above[row], 29 + 6 * (octave - 1))
                below[row] = max(below[row], 7 + lines * 4)
                if octave < 0:
                    below[row] = max(below[row], 15 + lines * 4 + 6 * (-octave - 1))
        baselines, cursor = [], top + 23
        for upper, lower in zip(above, below):
            baseline = cursor + upper
            baselines.append(baseline)
            cursor = baseline + lower + 12
        name_lines = wrap_text(name, 13, label_width - 18)
        bottom = max(cursor, baselines[0] + (len(name_lines) - 1) * 17 + 10)
        layouts.append(VoiceLayout(name_lines, top, baselines, bottom, top + 17))
        top = bottom + 18
    return layouts, top - 8


def layout_score(playbook, title):
    """先测量小节宽度，再换行，最后把完整谱行放进 A4 页面。"""
    sections = normalize_sections(playbook)
    voices, total = _read_voices(sections)
    names = [name for name, _ in sections]
    count = (total.numerator + 4 * total.denominator - 1) // (4 * total.denominator)
    buckets = [[[] for _ in voices] for _ in range(count)]
    for voice_index, voice in enumerate(voices):
        for segment in voice:
            buckets[int(segment.start // BAR_BEATS)][voice_index].append(segment)
    measures = [_measure(i, buckets[i], total) for i in range(count)]
    content_width = PAGE_WIDTH - 2 * MARGIN
    label_width = max(52, min(140, max(text_width(name, 13) for name in names) + 22))
    available = content_width - label_width
    lines, current, used = [], [], 0
    for measure in measures:
        if current and used + measure.width > available:
            lines.append(current)
            current, used = [], 0
        current.append(measure)
        used += measure.width
    if current:
        lines.append(current)

    # 尽量避免最后只剩一个很短的小节，适度调整倒数两行的分配。
    if len(lines) > 1:
        previous, last = lines[-2], lines[-1]
        while len(previous) > 1 and sum(m.width for m in last) < available * 0.35:
            candidate = previous[-1]
            if candidate.width + sum(m.width for m in last) > available:
                break
            last.insert(0, previous.pop())

    title_lines = wrap_text(title, 24, content_width)
    body_top = MARGIN + 32 * len(title_lines) + 42
    body_bottom = PAGE_HEIGHT - MARGIN - 22
    body_height = body_bottom - body_top
    if body_height < 180:
        raise ValueError("标题过长，A4 页面没有足够空间绘制乐谱。")

    pages, page, y = [], [], body_top
    for index, line in enumerate(lines):
        natural = sum(m.width for m in line)
        # 普通谱行两端对齐，最后一行保留较自然的间距。
        target = max(natural, available if index < len(lines) - 1 else min(available, natural * 1.15))
        widths = [m.width * target / natural for m in line]
        positions, x = [], label_width
        for width in widths:
            positions.append(x)
            x += width
        voice_layouts, height = _voice_layouts(line, names, label_width)
        scale = min(1, content_width / x, body_height / height)
        if NOTE_SIZE * scale < 10:
            raise ValueError("单个小节或声部组过密，缩放后无法清晰打印，请减少同一小节的符号或同时显示的声部。")
        system = System(line, positions, widths, voice_layouts, label_width, x, height, scale)
        if page and y + height * scale > body_bottom:
            pages.append(page)
            page, y = [], body_top
        system.y = y
        page.append(system)
        y += height * scale + 26
    if page:
        pages.append(page)
    return ScoreLayout(pages, title_lines, body_top, total)
