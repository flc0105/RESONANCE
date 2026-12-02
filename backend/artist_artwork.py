"""Artist identity artwork: original images and rebuildable previews."""
import hashlib
import io
import re
import shutil
import tempfile
from pathlib import Path

from PIL import Image
from .artwork import cache_image

MAX_BYTES = 150 * 1024**2
MAX_PIXELS = 100_000_000

FORMATS = {'JPEG': 'jpg', 'PNG': 'png', 'WEBP': 'webp'}
PREFIX = 'artist-'
KEY = re.compile(r'[0-9a-f]{64}')


class ArtistArtwork:
    def __init__(self, library):
        self.library = library
        self.directory = library.data / 'artist-artwork'
        self.directory.mkdir(exist_ok=True)
        self.prune()

    def prune(self):
        # The same SQLite write lock guards publication and pruning, including other workers.
        with self.library.db() as c:
            c.execute('BEGIN IMMEDIATE')
            referenced = {r[0] for r in c.execute('SELECT DISTINCT artwork_key FROM artists WHERE artwork_key IS NOT NULL')}
            for path in self.directory.iterdir():
                if path.is_dir() and not path.is_symlink() and (
                    (KEY.fullmatch(path.name) and path.name not in referenced)
                    or path.name.startswith('.upload-')
                ):
                    shutil.rmtree(path)

    def decorate(self, rows):
        for row in rows:
            key = row.pop('artwork_key')
            row['pinned'] = bool(row['pinned'])
            row['custom_avatar'] = bool(key)
            if key and self.preview_path(PREFIX + key).is_file():
                row['cover'] = PREFIX + key
        return rows

    def track_cover(self, track_id):
        """Return the first available custom identity preview, never album fallback."""
        with self.library.db() as c:
            rows = c.execute("""SELECT a.artwork_key FROM track_artists m
                JOIN artists a ON a.id=m.artist_id
                WHERE m.track_id=? AND a.artwork_key IS NOT NULL
                ORDER BY a.id""", (track_id,)).fetchall()
        for row in rows:
            cover = PREFIX + row['artwork_key']
            if self.preview_path(cover).is_file():
                return cover
        return None

    def replace(self, artist, raw, filename):
        if not raw or len(raw) > MAX_BYTES:
            raise ValueError('Image must be at most 150 MiB')
        try:
            with Image.open(io.BytesIO(raw)) as image:
                extension = FORMATS.get(image.format)
                if not extension or image.width * image.height > MAX_PIXELS or getattr(image, 'n_frames', 1) != 1:
                    raise ValueError('Use a static JPEG, PNG or WebP image up to 100 megapixels')
                image.verify()
        except (OSError, Image.DecompressionBombError) as e:
            raise ValueError('Invalid image') from e
        key = hashlib.sha256(raw).hexdigest()
        filename = Path(str(filename or 'avatar').replace('\\', '/')).name
        stem = ''.join(ch for ch in Path(filename).stem if ch.isprintable()).strip()[:180] or 'avatar'
        filename = stem + '.' + extension
        try:
            with self.library.db() as c:
                c.execute('BEGIN IMMEDIATE')
                self.library.artists.require(c, artist)
                target = self.directory / key
                if not target.exists():
                    with tempfile.TemporaryDirectory(prefix='.upload-', dir=self.directory) as staging:
                        stage = Path(staging)
                        if cache_image(raw, stage, max_bytes=MAX_BYTES) != key:
                            raise ValueError('Unable to decode image')
                        (stage / ('original.' + extension)).write_bytes(raw)
                        stage.rename(target)
                elif not (target / ('original.' + extension)).is_file() or not (target / (key + '.jpg')).is_file():
                    # Repair missing files using the supplied identical original.
                    if cache_image(raw, target, max_bytes=MAX_BYTES) != key:
                        raise ValueError('Unable to decode image')
                    (target / ('original.' + extension)).write_bytes(raw)
                c.execute('UPDATE artists SET artwork_key=?,extension=?,filename=? WHERE id=?', (key,extension,filename,artist))
        finally:
            self.prune()
        return {'ok': True}

    def delete(self, artist):
        with self.library.db() as c:
            c.execute('BEGIN IMMEDIATE')
            self.library.artists.require(c, artist)
            c.execute('UPDATE artists SET artwork_key=NULL,extension=NULL,filename=NULL WHERE id=?', (artist,))
        self.prune()
        return {'ok': True}

    def preview_path(self, cover):
        key = cover.removeprefix(PREFIX)
        if not cover.startswith(PREFIX) or not KEY.fullmatch(key):
            raise KeyError('Artwork not found')
        return self.directory / key / (key + '.jpg')

    def original(self, artist):
        with self.library.db() as c:
            row = self.library.artists.require(c, artist)
        if not row['artwork_key']:
            raise KeyError('Artist artwork not found')
        return self.directory / row['artwork_key'] / ('original.' + row['extension']), row['filename']
