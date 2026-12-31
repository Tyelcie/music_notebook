import argparse
from pathlib import Path
import json
import sys


class ChineseArgumentParser(argparse.ArgumentParser):
    """提供中文命令行帮助和参数错误信息。"""

    def format_usage(self):
        return super().format_usage().replace("usage:", "用法：", 1)

    def format_help(self):
        return super().format_help().replace("usage:", "用法：", 1)

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(2, "错误：命令行参数无效，请指定一个乐谱名称，或使用 --help 查看用法。\n")


def main(argv=None):
    parser = ChineseArgumentParser(
        description="读取 JSON 乐谱，生成可打印或另存为 PDF 的 HTML，默认播放。",
        add_help=False,
    )
    parser.add_argument("name", metavar="乐谱名称", help="JSON 文件名，不含扩展名，例如 classroom")
    parser.add_argument("--title", metavar="音乐名", help="简谱标题，省略时使用文件名")
    parser.add_argument("--no-play", action="store_true", help="只生成 HTML 乐谱，不播放")
    parser.add_argument("-h", "--help", action="help", help="显示帮助并退出")
    parser._positionals.title = "位置参数"
    parser._optionals.title = "选项"
    args = parser.parse_args(argv)

    music_path = Path(__file__).resolve().parent / 'musics' / f'{args.name}.json'
    try:
        with music_path.open('r', encoding='utf-8') as file:
            sections = json.load(file)
    except FileNotFoundError:
        parser.exit(1, f"错误：找不到乐谱文件：{music_path}\n")
    except json.JSONDecodeError as error:
        parser.exit(1, f"错误：乐谱 JSON 格式无效，第 {error.lineno} 行，第 {error.colno} 列。\n")
    except (OSError, UnicodeError):
        parser.exit(1, f"错误：无法读取乐谱文件，请检查权限及 UTF-8 编码：{music_path}\n")

    from rendering import draw_score

    output = music_path.with_suffix('.html')
    draw_score(sections, output=output, key="C", bpm=60,
               title=args.title if args.title is not None else args.name)
    print(f"简谱已生成：{output}")
    if args.no_play:
        return

    # 仅在需要播放时加载播放模块。
    from player import play_melody

    print("正在播放", flush=True)
    try:
        play_melody(melody=sections, key='C')
    except RuntimeError as error:
        parser.exit(1, f"播放失败：{error}\n")
    print("播放结束")


if __name__ == "__main__":
    main()
