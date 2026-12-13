"""Create a source-only RESONANCE project snapshot (Python 3.10+)."""
import os
import re
import unicodedata
import zipfile
from pathlib import Path, PurePosixPath
from datetime import datetime

BASE_DIR = Path(__file__).resolve().parent
TARGET_DIRS = ("backend", "frontend", "tests", "tools", "contracts")
TARGET_FILES = (
    "README.md", "README-MAC.md", "TEST-REPORT.md", "CHANGELOG.md",
    "requirements.txt", "config.example.json", ".gitignore", ".env.example",
    ".env.sample", ".env.template", "setup.sh", "setup-mac.sh", "start.sh",
    "dev.py", "zip_project.py",
)
REQUIRED_DIRS = {"backend", "frontend"}
REQUIRED_FILES = {"requirements.txt", "README.md"}

IGNORE_DIR_NAMES = frozenset({
    '__pycache__', 'pycache', '.venv', 'venv', 'node_modules', '.git',
    '.idea', '.vscode', '.vite', '.pytest_cache', '.mypy_cache', '.ruff_cache',
    '.tox', '.nox', '.cache', '__macosx', 'backups',
})
IGNORE_FILE_NAMES = frozenset({'.ds_store', 'thumbs.db', 'desktop.ini', 'nohup.out', '.silverbullet.auth.json'})
IGNORE_SUFFIXES = frozenset({'.pyc', '.pyo', '.bak', '.swp', '.swo', '.db', '.sqlite', '.sqlite3', '.pem', '.key', '.p12', '.pfx'})
ENV_EXAMPLES = frozenset({'.env.example', '.env.sample', '.env.template'})
ARCHIVE_SUFFIXES = ('.zip', '.tar', '.tar.gz', '.tgz', '.tar.bz2', '.tbz2', '.tar.xz', '.txz', '.7z', '.rar')
LOG_PATTERN = re.compile(r'\.log(?:\.\d+)?(?:\.gz)?$', re.IGNORECASE)
IGNORE_PATHS = {PurePosixPath(p) for p in (
    'data', 'frontend/dist', 'frontend/coverage', 'backend/data', 'backend/runtime',
    'backend/config.json', 'backend/cache', 'backend/artwork', 'backend/logs',
)}
ARCHIVE_INPUT_ROOTS = {PurePosixPath(p) for p in ('tests', 'backend/tests', 'frontend/tests')}
def canonical(value):
    return unicodedata.normalize('NFC', str(value)).casefold()


def is_within(relative, roots):
    return any(relative == root or root in relative.parents for root in roots)


def protected(relative, is_dir=False):
    rel = PurePosixPath(canonical(relative.as_posix()))
    if is_within(rel, IGNORE_PATHS):
        return True
    if any(part in IGNORE_DIR_NAMES for part in rel.parts):
        return True
    if is_dir:
        return False
    name = rel.name
    return (name in IGNORE_FILE_NAMES or rel.suffix in IGNORE_SUFFIXES
            or name.endswith(('~', '-wal', '-shm', '-journal')) or bool(LOG_PATTERN.search(name))
            or ((name == '.env' or name.startswith('.env.')) and name not in ENV_EXAMPLES)
            or (name.endswith(ARCHIVE_SUFFIXES) and not is_within(rel, ARCHIVE_INPUT_ROOTS)))


def format_size(size_bytes: int) -> str:
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 ** 2:
        return f"{size_bytes / 1024:.2f} KB"
    elif size_bytes < 1024 ** 3:
        return f"{size_bytes / 1024 ** 2:.2f} MB"
    return f"{size_bytes / 1024 ** 3:.2f} GB"


def should_ignore(path: Path) -> bool:
    relative = PurePosixPath(path.relative_to(BASE_DIR).as_posix())
    # Do not follow symlinks, including symlinked ancestor directories.
    if path.is_symlink() or any(parent.is_symlink() for parent in path.parents if parent != BASE_DIR and BASE_DIR in parent.parents):
        return True
    if protected(relative, path.is_dir()):
        return True
    return not (path.is_file() or path.is_dir())


def iter_project_files():
    for name in TARGET_FILES:
        path = BASE_DIR / name
        if path.is_file() and not should_ignore(path):
            yield path
        elif name in REQUIRED_FILES:
            print(f"警告：根目录文件不存在或被忽略：{path}")

    for name in TARGET_DIRS:
        root = BASE_DIR / name
        if not root.is_dir() or should_ignore(root):
            if name in REQUIRED_DIRS:
                print(f"警告：目录不存在或被忽略：{root}")
            continue
        for current_root, dirs, files in os.walk(root, followlinks=False):
            current = Path(current_root)
            dirs[:] = sorted(d for d in dirs if not should_ignore(current / d))
            for name in sorted(files):
                path = current / name
                if path.is_file() and not should_ignore(path):
                    yield path


def zip_project():
    if not all((BASE_DIR / p).is_file() and not should_ignore(BASE_DIR / p)
               for p in ("backend/app.py", "frontend/src/app/App.vue", "frontend/package.json")):
        raise ValueError(f"Not a RESONANCE project root: {BASE_DIR}")
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    zip_path = BASE_DIR / f"resonance_project_{timestamp}.zip"
    files = list(iter_project_files())
    archive = zipfile.ZipFile(zip_path, "x", zipfile.ZIP_DEFLATED, strict_timestamps=False)
    try:
        with archive as zipf:
            for path in files:
                zipf.write(path, path.relative_to(BASE_DIR).as_posix())
        with zipfile.ZipFile(zip_path) as zipf:
            if zipf.testzip() is not None:
                raise ValueError("ZIP CRC check failed")
    except BaseException:
        zip_path.unlink(missing_ok=True)
        raise

    print("压缩完成")
    print(f"源码文件数量：{len(files)}")
    print(f"ZIP 文件路径：{zip_path}")
    print(f"ZIP 文件大小：{format_size(zip_path.stat().st_size)}")
    return zip_path


if __name__ == "__main__":
    zip_project()
