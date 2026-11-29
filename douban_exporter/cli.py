from __future__ import annotations

import argparse
import getpass
import os
import stat
import sys
from pathlib import Path
from typing import Optional, Sequence

from .client import DoubanClient
from .errors import ExporterError
from .exporter import export_watched_movies


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="douban-exporter",
        description="将当前豆瓣账号的“看过”记录导出为 AIO Life Excel 文件。",
    )
    parser.add_argument(
        "--cookie-file",
        type=Path,
        help="从本地文件读取 Cookie；文件应只包含 Cookie 请求头的值。",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PROJECT_ROOT / "output",
        help="Excel 输出目录，默认是项目下的 output。",
    )
    parser.add_argument(
        "--no-resume",
        action="store_true",
        help="忽略尚未完成的本地断点，从第一页重新读取。",
    )
    parser.add_argument(
        "--pages",
        type=int,
        help="仅导出前 N 页；测试时可用 --pages 1（每页约 15 条）。",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    client: Optional[DoubanClient] = None
    cookie = ""

    try:
        if args.pages is not None and args.pages < 1:
            raise ExporterError("--pages 必须是大于 0 的整数")
        cookie = _read_cookie(args.cookie_file)
        client = DoubanClient(cookie)
        output_path = export_watched_movies(
            client=client,
            output_dir=args.output_dir.expanduser().resolve(),
            cache_dir=PROJECT_ROOT / ".cache",
            # 限页模式用于快速验证，必须从第一页开始，不能混入旧断点。
            resume=not args.no_resume and args.pages is None,
            page_limit=args.pages,
            progress=print,
        )
        print(f"Excel 文件：{output_path}")
        return 0
    except KeyboardInterrupt:
        print("\n已取消；已完成分页的断点会保留，下次可继续。", file=sys.stderr)
        return 130
    except ExporterError as exc:
        print(f"导出失败：{exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"本地文件操作失败：{exc}", file=sys.stderr)
        return 1
    finally:
        cookie = ""
        if client is not None:
            client.close()


def _read_cookie(cookie_file: Optional[Path]) -> str:
    if cookie_file is None:
        try:
            return getpass.getpass("请粘贴豆瓣 Cookie（输入不会显示）：")
        except (EOFError, KeyboardInterrupt):
            raise ExporterError("当前终端无法安全读取 Cookie，请使用 --cookie-file")

    resolved_path = cookie_file.expanduser().resolve()
    file_stat = resolved_path.stat()
    if os.name != "nt" and file_stat.st_mode & (stat.S_IRWXG | stat.S_IRWXO):
        print(
            "警告：Cookie 文件可被其他用户读取，建议执行 chmod 600。",
            file=sys.stderr,
        )
    if file_stat.st_size > 65536:
        raise ExporterError("Cookie 文件长度异常")
    return resolved_path.read_text(encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
