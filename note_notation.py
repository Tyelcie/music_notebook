"""播放和绘谱共用的数字简谱解析。"""

import re
from fractions import Fraction


def normalize_sections(sections):
    """将具名声部列表转换为（声部名称，音符列表），保留原有顺序。"""
    if not isinstance(sections, (list, tuple)):
        raise ValueError("乐谱必须是声部列表，每个声部使用一个名称与音符列表的键值对。")
    result = []
    for section in sections:
        if not isinstance(section, dict) or len(section) != 1:
            raise ValueError("每个声部必须是仅含一个键值对的字典，例如 {'旋律': [...]}。")
        name, notes = next(iter(section.items()))
        if not isinstance(name, str) or not name.strip():
            raise ValueError("声部名称必须是非空字符串。")
        if not isinstance(notes, (list, tuple)):
            raise ValueError(f"声部“{name}”的内容必须是音符列表。")
        result.append((name, notes))
    return result


def parse_note(name):
    """返回（简谱数字、升降号、八度偏移）；0 表示休止。"""
    if not isinstance(name, str):
        raise ValueError("音符必须是数字字符串，例如 '1'、'#2++' 或 '0'。")
    name = name.strip().replace("♯", "#").replace("♭", "b")
    if name == "0":
        return 0, "", 0
    match = re.fullmatch(r"([#b]?)([1-7])(\+*|-*)", name)
    if match is None:
        raise ValueError("音符格式无效，请使用 1～7、#2、b7- 等数字字符串；休止用 0，八度的 + 和 - 不可混用。")
    accidental, number, suffix = match.groups()
    return int(number), accidental, suffix.count("+") - suffix.count("-")


def normalize_notes(names):
    """统一单音与和弦输入，独立休止符转换为空列表。"""
    if isinstance(names, str):
        names = [names]
    elif not isinstance(names, (list, tuple)):
        raise ValueError("音符必须是数字字符串，或数字字符串组成的列表、元组。")
    parsed = [parse_note(name) for name in names]
    if any(number == 0 for number, _, _ in parsed):
        if len(parsed) != 1:
            raise ValueError("休止符 0 必须单独使用，不能与其他音符组成和弦。")
        return []
    return list(names)


def normalize_grace(item):
    """读取前倚音及其播放占时；占时包含在主音的总拍数内。"""
    grace = item.get("grace", [])
    if not isinstance(grace, list) or any(not isinstance(note, str) for note in grace):
        raise ValueError("grace 必须是按演奏顺序排列的音符字符串列表。")
    for note in grace:
        if parse_note(note)[0] == 0:
            raise ValueError("前倚音不能使用休止符 0。")
    if not grace:
        if "grace_beats" in item:
            raise ValueError("grace_beats 必须与非空的 grace 列表一起使用。")
        return (), Fraction(0)
    if not normalize_notes(item["note"]):
        raise ValueError("前倚音必须依附有音高的主音，不能依附休止符。")
    try:
        duration = Fraction(str(item["beats"]))
        occupied = (Fraction(str(item["grace_beats"])) if "grace_beats" in item
                    else min(Fraction(len(grace), 8), duration / 2))
    except (ValueError, TypeError, ZeroDivisionError, KeyError) as error:
        raise ValueError("倚音及主音的拍数必须是有效数值。") from error
    if not 0 < occupied < duration:
        raise ValueError("grace_beats 必须大于零且小于主音的 beats，给主音留出演奏时间。")
    return tuple(grace), occupied
