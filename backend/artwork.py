"""Artwork selection and cache fingerprints; never writes to music directories."""
import hashlib
import io
import json
import os
import tempfile
from pathlib import Path

from mutagen.flac import FLAC
from mutagen.mp4 import MP4
from PIL import Image, ImageOps

MAX_BYTES = 32 * 1024**2
NAMES = ('cover.jpg', 'Cover.jpg', 'cover.jpeg', 'cover.png', 'folder.jpg', 'folder.png', 'front.jpg')
# Bump when artwork selection semantics change.
ARTWORK_POLICY_VERSION = 1


def folder_candidates(path):
    for name in NAMES:
        f = path.parent / name
        try:
            if not f.is_symlink() and f.is_file():
                st = f.stat()
                if 0 < st.st_size <= MAX_BYTES:
                    yield f, (name, st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_ino)
        except OSError:
            continue


def cached_candidates(path, memo=None):
    if memo is None:
        return tuple(folder_candidates(path))
    key = ('candidates', path.parent)
    if key not in memo:
        memo[key] = tuple(folder_candidates(path))
    return memo[key]


def index_stamp(path, priority, memo=None):
    key = ('stamp', path.parent, priority)
    if memo is not None and key in memo:
        return memo[key]
    signatures = [sig for _, sig in cached_candidates(path, memo)]
    stamp = hashlib.sha256(json.dumps([ARTWORK_POLICY_VERSION, priority, signatures]).encode()).hexdigest()
    if memo is not None:
        memo[key] = stamp
    return stamp


def embedded_candidates(audio):
    if isinstance(audio, FLAC):
        for pic in sorted(audio.pictures, key=lambda p: p.type != 3):
            yield pic.data
    elif isinstance(audio, MP4):
        for pic in (audio.tags or {}).get('covr', []):
            yield bytes(pic)
    elif audio.tags and hasattr(audio.tags, 'getall'):
        for pic in sorted(audio.tags.getall('APIC'), key=lambda p: p.type != 3):
            yield pic.data


def cache_image(raw, directory, *, max_bytes=MAX_BYTES, max_size=(640, 640)):
    if not raw or len(raw) > max_bytes:
        return ''
    key = hashlib.sha256(raw).hexdigest()
    target = directory / (key + '.jpg')
    if target.is_file():
        return key
    tmp = None
    try:
        with Image.open(io.BytesIO(raw)) as image:
            image = ImageOps.exif_transpose(image)
            image.thumbnail(max_size)
            with tempfile.NamedTemporaryFile(dir=directory, prefix='.art-', delete=False) as out:
                tmp = Path(out.name)
                image.convert('RGB').save(out, 'JPEG', quality=88)
            os.replace(tmp, target)
        return key
    except (OSError, ValueError, Image.DecompressionBombError):
        return ''
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def select_cover(audio, path, directory, priority='directory', memo=None):
    def external():
        for f, sig in cached_candidates(path, memo):
            cache_key = (str(f), sig)
            if memo is not None and cache_key in memo:
                key = memo[cache_key]
            else:
                try:
                    with f.open('rb') as stream:
                        key = cache_image(stream.read(MAX_BYTES + 1), directory)
                except OSError:
                    key = ''
                if memo is not None:
                    memo[cache_key] = key
            if key:
                return key
        return ''

    def embedded():
        for raw in embedded_candidates(audio):
            key = cache_image(raw, directory)
            if key:
                return key
        return ''

    order = (embedded, external) if priority == 'embedded' else (external, embedded)
    return order[0]() or order[1]()
