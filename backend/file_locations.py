"""Explicit, confirmed file relocation; shared by tools that change library paths."""
import errno
import hashlib
import os
import shutil
import stat
from pathlib import Path
from .library import EXT, ident, norm, safe_path
from .media_paths import hidden_media_path


def file_stamp(path):
    st = path.lstat()
    if not stat.S_ISREG(st.st_mode):
        raise ValueError(f'不是普通文件：{path}')
    return [st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns]


def location(root, relative, *, exists=False):
    base = Path(root['path']).resolve(strict=True)
    rel = Path(relative)
    if not relative or rel.is_absolute() or '..' in rel.parts or rel == Path('.') or hidden_media_path(rel):
        raise ValueError('无效文件位置')
    p = base
    for part in rel.parts:
        p = p / part
        if p.is_symlink():
            raise ValueError(f'不支持符号链接：{p}')
    if exists:
        return safe_path(base, rel)
    if not p.resolve().is_relative_to(base):
        raise ValueError('目标超出音乐库')
    return p


def _hash(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.digest()


def _stage(source, dest, *, copy_only=False):
    """Create a non-overwriting destination, retaining the source until commit."""
    if not copy_only:
        try:
            os.link(source, dest, follow_symlinks=False)
            return
        except OSError as exc:
            if exc.errno not in (errno.EXDEV, errno.EPERM, errno.EACCES, errno.ENOTSUP, errno.EMLINK, errno.ENOSYS):
                raise
    created = False
    try:
        with source.open('rb') as src, dest.open('xb') as dst:
            created = True
            shutil.copyfileobj(src, dst, 1024 * 1024)
            dst.flush()
            os.fsync(dst.fileno())
        shutil.copystat(source, dest, follow_symlinks=False)
        if _hash(source) != _hash(dest):
            raise ValueError(f'文件复制校验失败：{source}')
    except BaseException:
        if created:
            dest.unlink(missing_ok=True)
        raise


def same_location(source, dest):
    """Recognize one directory entry, not separate hard links to the same inode."""
    if source == dest:
        return True
    if not dest.exists() or not source.samefile(dest) or not source.parent.samefile(dest.parent):
        return False
    if source.name == dest.name:
        return True
    # A filesystem can resolve case/Unicode aliases to a single directory entry.
    # If both spellings are actually listed, they are separate entries.
    if norm(source.name) != norm(dest.name):
        return False
    names = {p.name for p in source.parent.iterdir()}
    return not (source.name in names and dest.name in names)


def validate_locations(library, entries, c=None):
    """Validate an immutable plan without writing. Return resolved paths."""
    result = []
    destinations = set()
    sources = set()
    roots = {r['id']: r for r in library.roots() if r['online']}
    for entry in entries:
        if entry['root'] not in roots or entry['target_root'] not in roots:
            raise ValueError('音乐库离线或已移除')
        r, target = roots[entry['root']], roots[entry['target_root']]
        if 'target_base' in entry:
            directory = safe_path(target['path'], entry['target_base'])
            st = directory.stat()
            if not directory.is_dir() or [st.st_dev, st.st_ino] != entry['target_stamp']:
                raise ValueError('目标目录已变化，请重新预览')
        source = location(r, entry['rel'], exists=True)
        dest = location(target, entry['target'], exists=False)
        if file_stamp(source) != entry['stamp']:
            raise ValueError(f'源文件已变化，请重新预览：{source}')
        unchanged = same_location(source, dest)
        if 'unchanged' in entry and entry['unchanged'] != unchanged:
            raise ValueError(f'源文件与目标位置关系已变化，请重新预览：{dest}')
        if unchanged:
            continue
        if dest in destinations or source in sources or os.path.lexists(dest):
            raise ValueError(f'目标冲突或重复源文件：{dest}')
        for parent in dest.parents:
            if parent.exists() and not parent.is_dir():
                raise ValueError(f'目标上级不是目录：{parent}')
        if c is not None and source.suffix.lower() in EXT:
            tid = ident(target['id'], entry['target'])
            if c.execute('SELECT 1 FROM tracks WHERE id=? OR (root=? AND rel=?)',
                         (tid, target['id'], entry['target'])).fetchone():
                raise ValueError(f'目标索引已存在：{dest}')
        sources.add(source)
        destinations.add(dest)
        result.append((entry, source, dest, target))
    if destinations & sources:
        raise ValueError('整理计划包含交叉移动')
    return result


def relocate_files(library, entries):
    """Move one confirmed batch, reindex audio and transfer personal references.

    Roll back ordinary filesystem/database failures without overwriting files.
    The original remains until every destination has been staged and indexed.
    """
    if not library.lock.acquire(blocking=False):
        raise ValueError('音乐库正在更新，请稍后重试')
    staged, removed, created_dirs = [], [], []
    staged_stamps = {}
    moved_audio = 0
    try:
        try:
            with library.db() as c:
                c.execute('BEGIN IMMEDIATE')
                plan = validate_locations(library, entries, c)
                for entry, source, dest, target in plan:
                    # Recheck immediately before creating destination directories.
                    validate_locations(library,[entry],c)
                    missing = []
                    parent = dest.parent
                    while not parent.exists():
                        missing.append(parent)
                        parent = parent.parent
                    for parent in reversed(missing):
                        parent.mkdir()
                        created_dirs.append(parent)
                    _stage(source, dest, copy_only=bool(entry.get('copy')))
                    staged.append((source, dest))
                    staged_stamps[dest] = file_stamp(dest)[:4]
                # Artwork and sidecars must be in place before audio indexing.
                for entry, source, dest, target in plan:
                    if source.suffix.lower() not in EXT:
                        continue
                    if entry.get('copy'):
                        raise ValueError('音频必须移动而非复制')
                    old = ident(entry['root'], entry['rel'])
                    track = library.read_track(dest, target, entry['target'], dest.stat())
                    new = track['id']
                    original = c.execute('SELECT added_at FROM tracks WHERE id=?', (old,)).fetchone()
                    if original is not None: track['added_at'] = original['added_at']
                    library.index_track(c, track)
                    offset = c.execute('SELECT offset_ms FROM lyric_offsets WHERE track_id=?', (old,)).fetchone()
                    library.collections.transfer_track_data(c, old, new, offset[0] if offset else None)
                    c.execute('DELETE FROM tracks WHERE id=?', (old,))
                    moved_audio += 1
                for entry, source, dest, target in plan:
                    # Creating hard links changes ctime, but not file identity/content.
                    if file_stamp(source)[:4] != entry['stamp'][:4]:
                        raise ValueError(f'源文件在执行期间变化：{source}')
                    if file_stamp(dest)[:4] != staged_stamps[dest]:
                        raise ValueError(f'目标文件在执行期间变化：{dest}')
                    if not entry.get('copy'):
                        source.unlink()
                        removed.append((source, dest))
        except BaseException as exc:
            errors = []
            for source, dest in reversed(removed):
                try:
                    if file_stamp(dest)[:4] != staged_stamps[dest]:
                        raise ValueError('目标文件已变化')
                    _stage(dest, source)
                except Exception as restore:
                    errors.append(f'{source} ← {dest}: {restore}')
            for source, dest in reversed(staged):
                try:
                    # Never remove the only remaining copy when recovery fails.
                    if not source.exists() or any(str(source) in e for e in errors):
                        continue
                    if file_stamp(dest)[:4] != staged_stamps.get(dest):
                        raise ValueError(f'目标文件已变化，保留：{dest}')
                    dest.unlink()
                except (OSError, ValueError) as cleanup:
                    errors.append(str(cleanup))
            for parent in reversed(created_dirs):
                try: parent.rmdir()
                except OSError: pass
            if errors:
                raise RuntimeError(f'{exc}; 恢复未完成，保留目标文件：'+'; '.join(errors)) from exc
            raise
        if staged:
            library.events.publish(**{'collection.changed': {'relocated': moved_audio}})
        return {'moved': sum(not e.get('copy') for e, *_ in plan), 'copied': sum(bool(e.get('copy')) for e, *_ in plan), 'tracks': moved_audio}
    finally:
        library.lock.release()
