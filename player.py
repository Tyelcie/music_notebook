"""音符转 MIDI、时长计算和多声部播放。"""
from ctypes import CFUNCTYPE, c_char_p, c_int, c_void_p, cast
import math
from numbers import Real
import os
from pathlib import Path
import re
import time

from note_notation import normalize_grace, normalize_notes, normalize_sections, parse_note

PROJECT_DIR = Path(__file__).resolve().parent

# C 大调第四八度：音名、简谱数字、MIDI 编号。
NOTE_TABLE = [
    ["C4", "1", 60],
    ["D4", "2", 62],
    ["E4", "3", 64],
    ["F4", "4", 65],
    ["G4", "5", 67],
    ["A4", "6", 69],
    ["B4", "7", 71],
]

# 每个位置对应一个半音，同一位置的音名是等音。
KEY_NAMES = [
    ["C"], ["C#", "Db"], ["D"], ["D#", "Eb"],
    ["E"], ["F"], ["F#", "Gb"], ["G"],
    ["G#", "Ab"], ["A"], ["A#", "Bb"], ["B"],
]


def get_midi(name, key="C", octave=4):
    """按大调首调简谱数字返回 MIDI 编号。

    name 为 1～7 的字符串，不再接受英文唱名。
    开头的 #（♯）升半音，b（♭）降半音，相对于当前调的音级计算。
    末尾每个 + 升一个八度，每个 - 降一个八度，不允许混用。
    key 为主音音名，例如 C、D、F#、Bb；暂不处理小调。
    octave 指主音的八度，音级从主音向上排列。
    例如 D 调第四八度的 1 为 62，7 为 73。
    休止符 0 没有 MIDI 编号，请通过 get_note 处理。
    """
    if not isinstance(name, str) or not isinstance(key, str):
        raise ValueError("音符和调名必须是字符串。")
    if not isinstance(octave, int) or isinstance(octave, bool):
        raise ValueError("八度必须是整数。")

    number, accidental, octave_shift = parse_note(name)
    if number == 0:
        raise ValueError("休止符 0 没有 MIDI 编号，请使用 get_note('0')。")
    semitone_offset = {"": 0, "#": 1, "b": -1}[accidental]
    octave += octave_shift
    offsets = {row[1]: row[2] - 60 for row in NOTE_TABLE}

    key = key.strip().replace("♯", "#").replace("♭", "b").capitalize()
    key_offsets = {alias: index for index, aliases in enumerate(KEY_NAMES) for alias in aliases}
    key_offsets.update({"B#": 12, "Cb": -1, "E#": 5, "Fb": 4})
    if key not in key_offsets:
        raise ValueError("不支持该调名，请使用 C、D、F#、Bb 等主音音名。")

    midi = 12 * (octave + 1) + key_offsets[key] + offsets[str(number)] + semitone_offset
    if not 0 <= midi <= 127:
        raise ValueError("计算出的 MIDI 编号超出 0～127，请调整八度。")
    return midi


def get_note(names, key="C", bpm=120, beats=1, octave=4):
    """返回（MIDI 编号列表，持续秒数），列表中的音符同时发声。

    names 可以是数字字符串，或数字字符串列表、元组；0 或空列表表示休止。
    支持升降号前缀和八度后缀，例如 #2、b2、#2++。
    bpm 为每分钟拍数，beats 为持续拍数，默认按四分音符为一拍。
    例如 get_note(["1", "3", "1+"], bpm=120) 返回 ([60, 64, 72], 0.5)。
    本函数只转换数据，不负责实际播放或等待。
    """
    for label, value in (("BPM", bpm), ("拍数", beats)):
        if isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value) or value <= 0:
            raise ValueError(f"{label}必须是大于零的有限数值。")
    names = normalize_notes(names)

    midi_values = [get_midi(name, key, octave) for name in names]
    seconds = 60.0 / bpm * beats
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("播放时长超出有效范围，请调整 BPM 或拍数。")
    return midi_values, seconds


def get_event_notes(item, key="C", bpm=120):
    """展开一个事件的播放顺序，前倚音均分占时并从主音总时长中扣除。"""
    notes, duration = get_note(item["note"], key=key, bpm=bpm, beats=item["beats"])
    grace, occupied = normalize_grace(item)
    if not grace:
        return [(notes, duration)]
    grace_seconds = 60.0 / bpm * float(occupied)
    sequence = [([get_midi(note, key)], grace_seconds / len(grace)) for note in grace]
    sequence.append((notes, duration - grace_seconds))
    return sequence


def _load_fluidsynth():
    """仅播放时加载 FluidSynth，优先使用项目内的 Windows 运行库。"""
    bin_dir = PROJECT_DIR / ".fluidsynth" / "bin"
    use_local = os.name == "nt" and bin_dir.is_dir()
    if use_local:
        # pyFluidSynth 用 ctypes.util.find_library 搜索 PATH。
        original_path = os.environ.get("PATH", "")
        os.environ["PATH"] = f"{bin_dir}{os.pathsep}{original_path}"
    try:
        import fluidsynth
    except (ImportError, OSError) as error:
        raise RuntimeError(
            "无法加载 FluidSynth，请按 README.md 安装与 Python 位数匹配的运行库。"
            f"（{error}）"
        ) from error
    finally:
        if use_local:
            os.environ["PATH"] = original_path
    return fluidsynth


def _start_audio_driver(fluidsynth, fs):
    """仅在启动期间过滤常见采样率的协商信息，不接管警告和错误。"""
    log_type = CFUNCTYPE(None, c_int, c_char_p, c_void_p)
    set_log = fluidsynth.cfunc(
        "fluid_set_log_function", c_void_p,
        ("level", c_int, 1), ("fun", c_void_p, 1), ("data", c_void_p, 1),
    )
    if set_log is None:
        return fluidsynth.new_fluid_audio_driver(fs.settings, fs.synth)

    messages = []
    callback = log_type(lambda level, message, data: messages.append((level, message)))
    # 本程序使用默认日志处理器，用户数据为空；回调在初始化结束前保持引用。
    previous = set_log(3, cast(callback, c_void_p), None)
    driver = None
    try:
        driver = fluidsynth.new_fluid_audio_driver(fs.settings, fs.synth)
        return driver
    finally:
        set_log(3, previous, None)
        if previous:
            emit = log_type(previous)
            index = 0
            while index < len(messages):
                level, message = messages[index]
                # 只识别紧邻的两条信息；格式改变、匹配失败或启动失败时原样保留。
                if (driver and message == b"wasapi: requested mode cannot be fully satisfied."
                        and index + 1 < len(messages)):
                    next_message = messages[index + 1][1] or b""
                    if (next_message.startswith(b"wasapi: closest match:")
                            and re.search(rb"\brate=(?:44100|48000)(?:\s|$)", next_message)):
                        index += 2
                        continue
                emit(level, message, None)
                index += 1


def play_melody(melody, key = 'C', bpm = 60):
    """同时播放具名声部列表，例如 [{'旋律': [...]}, {'伴奏': [...]}]。"""
    sections = normalize_sections(melody)
    fluidsynth = _load_fluidsynth()
    fs = fluidsynth.Synth(samplerate=48000)
    try:
        # 只启动默认音频输出；直接调用 noteon 不需要外部 MIDI 输入设备。
        fs.setting("audio.driver", "wasapi")
        fs.setting("audio.wasapi.device", "default")
        fs.setting("audio.sample-format", "float")
        fs.audio_driver = _start_audio_driver(fluidsynth, fs)
        if not fs.audio_driver:
            raise RuntimeError("无法启动默认音频输出，请检查 Windows 声音设置中的输出设备。")
        soundfont = PROJECT_DIR / "Stein Grand Piano.SF2"
        sfid = fs.sfload(str(soundfont))
        if sfid < 0:
            raise RuntimeError(f"无法加载钢琴音色库：{soundfont}")
        # 每个声部使用独立通道，跳过通用 MIDI 的打击乐通道 9。
        channels = [channel for channel in range(16) if channel != 9]
        if len(sections) > len(channels):
            raise ValueError("当前最多支持 15 个旋律声部。")

        events = []
        total_duration = 0.0
        for channel, (name, section) in zip(channels, sections):
            if fs.program_select(channel, sfid, 0, 0) != 0:
                raise RuntimeError(f"声部“{name}”（通道 {channel}）的音色选择失败。")
            position = 0.0
            for item in section:
                sequence = get_event_notes(item, key=key, bpm=bpm)
                strength = item.get('strength', 100)
                if not 0 <= strength <= 100:
                    raise ValueError("力度必须在 0～100 之间。")
                velocity = round(127 * strength / 100)
                for notes, duration in sequence:
                    end = position + duration
                    if velocity > 0:
                        for note in set(notes):
                            # 同一时刻先松键（0），再按键（1），保证重复音重新触发。
                            events.append((position, 1, channel, note, velocity))
                            events.append((end, 0, channel, note, 0))
                    position = end
            total_duration = max(total_duration, position)

        # 按共同的起点计时，两个声部可以具有不同的节奏和总长度。
        started_at = time.perf_counter()
        for position, action, channel, note, velocity in sorted(events):
            delay = started_at + position - time.perf_counter()
            if delay > 0:
                time.sleep(delay)
            if action == 1:
                fs.noteon(channel, note, velocity)
            else:
                fs.noteoff(channel, note)

        # 保留乐谱末尾的休止，以及松键后的余音。
        delay = started_at + total_duration - time.perf_counter()
        if delay > 0:
            time.sleep(delay)
        time.sleep(1.0)
    finally:
        fs.delete()

