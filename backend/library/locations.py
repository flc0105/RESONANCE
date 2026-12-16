"""Explicit filesystem changes and shared library relocation transactions."""
from backend.library.tracks import repository as tracks_repo
from backend.media import lyric_repository

from backend.collections.favorites import repository as favorites_repo
from backend.collections.references import transfer_track_data
import errno
import hashlib
import os
import shutil
import stat
from pathlib import Path
from dataclasses import dataclass
from backend.metadata.album import relocate_meta
from backend.metadata.track import transfer as transfer_track_meta
from backend.media.formats import EXT
from backend.core.identity import ident
from backend.core.text import norm
from backend.library.paths import safe_path
from backend.library.paths import hidden_media_path



class RelocationRecoveryError(RuntimeError):
    """A failed move retained copies that require manual inspection."""


@dataclass
class DirectoryMove:
    library_id: str
    relative: str
    directories: list
    target_library: dict
    target_base: Path
    target_stamp: tuple


def file_stamp(path):
    st = path.lstat()
    if not stat.S_ISREG(st.st_mode):
        raise ValueError(f'不是普通文件：{path}')
    return [st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns]


def location(library_row, relative, *, exists=False):
    base = Path(library_row['path']).resolve(strict=True)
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
    if not p.resolve(strict=exists).is_relative_to(base):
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
    libraries = {r['id']: r for r in library.settings.enabled_libraries() if r['online']}
    for entry in entries:
        if entry['library_id'] not in libraries or entry['target_library_id'] not in libraries:
            raise ValueError('音乐库离线或已移除')
        r, target = libraries[entry['library_id']], libraries[entry['target_library_id']]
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
            if tracks_repo.location_exists(c, tid, target['id'], entry['target']):
                raise ValueError(f'目标索引已存在：{dest}')
        sources.add(source)
        destinations.add(dest)
        result.append((entry, source, dest, target))
    if destinations & sources:
        raise ValueError('整理计划包含交叉移动')
    return result


def relocate_files(library, entries, *, locked=False, tree=None, existing_only=False):
    """Move one confirmed batch, reindex audio and transfer personal references.

    Roll back ordinary filesystem/database failures without overwriting files.
    The original remains until every destination has been staged and indexed.
    """
    if not locked and not library.lock.acquire(blocking=False):
        raise ValueError('音乐库正在更新，请稍后重试')
    staged, removed, created_dirs, removed_dirs = [], [], [], []
    staged_stamps = {}
    moved_audio = 0
    try:
        try:
            with library.database.connect() as c:
                c.execute('BEGIN IMMEDIATE')
                plan = validate_locations(library, entries, c)
                if tree is not None:
                    # Exclusive directory creation prevents merging into another tree.
                    for source, dest, stamp in tree.directories:
                        if directory_stamp(tree.target_base) != tree.target_stamp:
                            raise ValueError('目标目录已变化，请重试')
                        # Revalidate destination containment and symlink policy.
                        location(tree.target_library, dest.relative_to(Path(tree.target_library['path']).resolve()).as_posix())
                        if directory_stamp(source) != stamp:
                            raise ValueError('源目录已变化，请重试')
                        dest.mkdir()
                        created_dirs.append(dest)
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
                album_moves = {}
                metadata_moves = []
                # Artwork and sidecars must be in place before audio indexing.
                for entry, source, dest, target in plan:
                    if source.suffix.lower() not in EXT:
                        continue
                    if entry.get('copy'):
                        raise ValueError('音频必须移动而非复制')
                    old = ident(entry['library_id'], entry['rel'])
                    original = tracks_repo.relocation_source(c, old)
                    if existing_only and original is None:
                        continue
                    track = library.indexer.read_track(dest, target, entry['target'], dest.stat())
                    new = track['id']
                    if original is not None:
                        track['added_at'] = original['added_at']
                        if original['album_id'] and track['album_id']:
                            album_moves.setdefault(original['album_id'],set()).add(track['album_id'])
                    library.indexer.index_track(c, track)
                    offset = lyric_repository.offset_row(c, old)
                    metadata_moves.append((old,new))
                    transfer_track_data(c, old, new, offset[0] if offset else None)
                    tracks_repo.delete(c, old)
                    moved_audio += 1
                favorites_repo.transfer_album_favorites(c, relocate_meta(c, album_moves))
                for old,new in metadata_moves:
                    transfer_track_meta(c,old,new)
                if tree is not None:
                    # Preserve directory metadata before source removal changes its mtime.
                    for source, dest, stamp in reversed(tree.directories):
                        if directory_stamp(source) != stamp:
                            raise ValueError('源目录已变化，请重试')
                        shutil.copystat(source, dest, follow_symlinks=False)
                for entry, source, dest, target in plan:
                    # Creating hard links changes ctime, but not file identity/content.
                    if file_stamp(source)[:4] != entry['stamp'][:4]:
                        raise ValueError(f'源文件在执行期间变化：{source}')
                    if file_stamp(dest)[:4] != staged_stamps[dest]:
                        raise ValueError(f'目标文件在执行期间变化：{dest}')
                    if not entry.get('copy'):
                        source.unlink()
                        removed.append((source, dest))
                if tree is not None:
                    # Remove empty directories deepest first. Keep ignored entries at
                    # their original locations; new visible files still abort the move.
                    retained = set()
                    for source, dest, stamp in reversed(tree.directories):
                        if directory_stamp(source) != stamp:
                            raise ValueError('源目录已变化，请重试')
                        try:
                            source.rmdir()
                        except OSError as exc:
                            if exc.errno not in (errno.ENOTEMPTY, errno.EEXIST):
                                raise
                            remaining = list(source.iterdir())
                            if not remaining or any(not hidden_media_path(p.name) and p not in retained for p in remaining):
                                raise
                            retained.add(source)
                        else:
                            removed_dirs.append((source, dest))
                    # A stale missing track under the old tree remains recoverable,
                    # but it can no longer be advertised as an available file.
                    prefix = tree.relative + '/'
                    tracks_repo.mark_tree_unavailable(c, tree.library_id, prefix)
        except BaseException as exc:
            errors = []
            for source, dest in reversed(removed_dirs):
                try: source.mkdir()
                except OSError as restore: errors.append(f'{source}: {restore}')
            for source, dest in reversed(removed):
                try:
                    if file_stamp(dest)[:4] != staged_stamps[dest]:
                        raise ValueError('目标文件已变化')
                    _stage(dest, source)
                except Exception as restore:
                    errors.append(f'{source} ← {dest}: {restore}')
            for source, dest in removed_dirs:
                try:
                    if source.is_dir(): shutil.copystat(dest, source, follow_symlinks=False)
                except OSError as restore: errors.append(f'{source}: {restore}')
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
                raise RelocationRecoveryError(f'{exc}; 恢复未完成，保留目标文件：'+'; '.join(errors)) from exc
            raise
        if staged or tree:
            library.events.publish(**{'collection.changed': {'relocated': moved_audio}})
        return {'moved': sum(not e.get('copy') for e, *_ in plan), 'copied': sum(bool(e.get('copy')) for e, *_ in plan), 'tracks': moved_audio}
    finally:
        if not locked: library.lock.release()


def directory_stamp(path):
    st = path.lstat()
    if not stat.S_ISDIR(st.st_mode):
        raise ValueError('不是普通目录')
    return st.st_dev, st.st_ino


def _directory(library_row, rel):
    path = location(library_row, rel, exists=True) if rel else Path(library_row['path']).resolve(strict=True)
    directory_stamp(path)
    return path


def _name(value):
    if (not isinstance(value, str) or not value.strip() or value in ('.', '..')
            or hidden_media_path(value) or any(c in value for c in ('/', '\\', '\x00'))):
        raise ValueError('请输入有效的文件或目录名称（不含路径分隔符）')
    return value


def _relative(value):
    if not isinstance(value, str) or '\x00' in value or '\\' in value:
        raise ValueError('无效文件位置')
    return value


def manage_location(library, request):
    """Create a directory, or move one file/tree to an explicit new location."""
    if not isinstance(request,dict) or set(request)-{'action','library_id','path','directory','name','target_library_id','target_path'}:
        raise ValueError('无效文件操作')
    operation = request.get('action')
    if operation not in ('mkdir', 'rename', 'move'):
        raise ValueError('无效文件操作')
    library_id = request.get('library_id')
    if not isinstance(library_id,str) or not library_id:
        raise ValueError('无效音乐库')
    rel = _relative(request.get('path'))
    if not library.lock.acquire(blocking=False):
        raise ValueError('音乐库正在更新，请稍后重试')
    try:
        library_row = library.settings.get_library(library_id)
        if not library_row['online']:
            raise ValueError('音乐库离线')
        if operation == 'mkdir':
            parent = _directory(library_row, rel)
            dest = parent / _name(request.get('name'))
            if os.path.lexists(dest):
                raise ValueError('目标名称已存在')
            try: dest.mkdir()
            except FileExistsError as exc: raise ValueError('目标名称已存在') from exc
            target_rel = dest.relative_to(Path(library_row['path']).resolve()).as_posix()
            library.events.publish(**{'collection.changed': {'directory_created': True}})
            return {'library_id': library_id, 'path': target_rel, 'directory': True}
        source = location(library_row, rel, exists=True)
        directory = stat.S_ISDIR(source.lstat().st_mode)
        if request.get('directory') is not directory:
            raise ValueError('文件类型已变化，请刷新后重试')
        if not directory:
            file_stamp(source)
        if operation == 'rename':
            target = library_row
            dest = source.with_name(_name(request.get('name')))
        else:
            target = library.settings.get_library(request.get('target_library_id'))
            if not target['online']:
                raise ValueError('目标音乐库离线')
            parent = _directory(target, _relative(request.get('target_path')))
            dest = parent / source.name
        if source == dest:
            raise ValueError('源与目标位置相同')
        if directory and dest.is_relative_to(source):
            raise ValueError('不能将目录移动到自身或子目录')
        if os.path.lexists(dest):
            raise ValueError('目标名称已存在')
        if not directory and source.suffix.lower() != dest.suffix.lower() and (source.suffix.lower() in EXT or dest.suffix.lower() in EXT):
            raise ValueError('请保留音频文件扩展名')
        base = Path(library_row['path']).resolve()
        target_base = Path(target['path']).resolve()
        target_rel = dest.relative_to(target_base).as_posix()
        rel = source.relative_to(base).as_posix()
        parent = dest.parent
        parent_stamp = directory_stamp(parent)
        entries, dirs = [], []
        tree = DirectoryMove(library_id, rel, dirs, target, parent, parent_stamp) if directory else None
        def add_file(src, dst):
            entries.append({'library_id':library_id,'rel':src.relative_to(base).as_posix(),
                            'target_library_id':target['id'],'target':dst.relative_to(target_base).as_posix(),
                            'stamp':file_stamp(src),
                            'target_base': '' if parent == target_base else parent.relative_to(target_base).as_posix(),
                            'target_stamp':list(parent_stamp)})
        def add_directory(src, dst):
            dirs.append((src, dst, directory_stamp(src)))
            for child in src.iterdir():
                if hidden_media_path(child.name): continue
                if child.is_symlink():
                    raise ValueError(f'不支持移动包含符号链接的目录：{child.name}')
                if child.is_dir(): add_directory(child, dst/child.name)
                else: add_file(child, dst/child.name)
        if directory:
            add_directory(source, dest)
            # Refuse stale target index records even if the destination is absent.
            prefix = target_rel+'/'
            with library.database.connect() as c:
                if any(not hidden_media_path(row[0]) for row in tracks_repo.indexed_tree_paths(c, target['id'], prefix)):
                    raise ValueError('目标目录存在旧索引记录，请先处理失效曲目')
        else:
            add_file(source, dest)
        result = relocate_files(library, entries, locked=True, tree=tree, existing_only=True)
        return {**result,'library_id':target['id'],'path':target_rel,'directory':directory}
    except FileExistsError as exc:
        raise ValueError('目标名称已存在') from exc
    finally:
        library.lock.release()
