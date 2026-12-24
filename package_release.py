"""Build the public release from an explicit allowlist; never package user data."""
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile
from feedback import VERSION

ROOT = Path(__file__).resolve().parent
FILES = (
    "README.md", "north.py", "launcher.py", "feedback.py", "updater.py", "migrate.py",
    "启动North.command", "迁入旧版数据.command", "启动North.bat", "迁入旧版数据.bat",
    "启动North.sh", "迁入旧版数据.sh", "web/index.html", "web/app.js",
    "web/coach.js", "vocabulary.py", "web/vocabulary.js", "progress_sync.py", "web/sync.js", "web/feedback.js", "web/update.js", "web/days.json", "web/style.css",
    "docs/vocabulary.png", "docs/feedback.png", "docs/training.png", "docs/coach.png", "tests/__init__.py",
    "tests/browser.mjs", "tests/fixture.py", "tests/test_feedback.py", "tests/test_north.py",
    "tests/test_vocabulary.py", "tests/vocabulary.mjs", "tests/test_sync.py", "tests/sync-browser.mjs", "tests/test_updater.py", "tests/test_platforms.py", "package_release.py"
)


def build(root, output):
    with ZipFile(output,"w",ZIP_DEFLATED) as archive:
        for path in FILES:
            src = root/path
            if src.is_symlink():
                raise ValueError(path)
            archive.write(src, "North/"+path)


if __name__ == "__main__":
    output = ROOT / f"North-v{VERSION}.zip"
    build(ROOT, output)
    print(output)
