"""One-time import from a pre-updater installation. Never modify the source."""
from pathlib import Path
import argparse
import sqlite3
import shutil
import sys
import tempfile

from updater import backup


def migrate(old, root):
    source = old / "data"
    original = source / "north.sqlite3"
    target = root / "data"
    if not original.is_file() or original.is_symlink() or source.is_symlink():
        raise ValueError("请选择含 data/north.sqlite3 的旧版程序目录。")
    if target.exists():
        raise ValueError("新版目录已有 data，未覆盖。请解压到空文件夹，并在首次启动前迁入。")
    with tempfile.TemporaryDirectory(dir=root) as folder:
        dest = Path(folder)/"data"
        dest.mkdir(mode=0o700)
        backup(original,dest/"north.sqlite3")
        for name in ("exports","backups"):
            parent = source/name
            if parent.is_dir() and not parent.is_symlink():
                (dest/name).mkdir()
                for path in parent.iterdir():
                    if path.is_file() and not path.is_symlink() and path.suffix in (".md",".sqlite3"):
                        shutil.copy2(path,dest/name/path.name)
        dest.rename(target)


def choose_folder():
    try:
        import tkinter
        from tkinter.filedialog import askdirectory
        window = tkinter.Tk()
        window.withdraw()
        try:
            folder = askdirectory(title="请先关闭新旧 North，再选择旧版程序目录", mustexist=True)
        finally:
            window.destroy()
    except ImportError:
        folder = input("请输入旧版 North 目录：").strip().strip('"')
    if not folder:
        sys.exit("未选择目录，已取消迁入。")
    return folder


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="复制旧版 North 数据到全新的安装目录")
    parser.add_argument("folder", nargs="?")
    args = parser.parse_args()
    try:
        migrate(Path(args.folder or choose_folder()).expanduser().resolve(), Path(__file__).resolve().parent)
    except (OSError, ValueError, sqlite3.Error) as exc:
        sys.exit(str(exc))
    print("已复制数据库和导出文件，原目录保持不变。")
