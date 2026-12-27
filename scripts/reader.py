"""Open a local Markdown file with the operating system's file association."""
import os
from pathlib import Path
import subprocess
import sys


def open_markdown(path: Path) -> None:
    path = path.absolute()
    if path.suffix.lower() != ".md" or not path.is_file() or path.is_symlink():
        raise ValueError("需要本地 Markdown 文件")
    _open(path, "Markdown 默认阅读器")


def open_folder(path: Path) -> None:
    if not path.is_dir() or path.resolve() != path:
        raise ValueError("需要本地笔记目录")
    _open(path, "文件管理器")


def _open(path, application):
    if sys.platform == "win32":
        try:
            os.startfile(str(path))
        except OSError as exc:
            raise RuntimeError(f"无法打开 {path}，请检查系统的{application}") from exc
    else:
        command = "open" if sys.platform == "darwin" else "xdg-open"
        try:
            result = subprocess.run([command, str(path)], timeout=12, check=False)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(f"{application}没有及时响应，请检查文件关联") from exc
        if result.returncode:
            raise RuntimeError(f"请先设置系统的{application}")
