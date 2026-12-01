"""Artist overrides: original images and rebuildable previews owned by artist mappings."""
import hashlib
import io
import re
import shutil
import tempfile
from pathlib import Path

from PIL import Image
from .artwork import MAX_BYTES, cache_image

FORMATS = {'JPEG': 'jpg', 'PNG': 'png', 'WEBP': 'webp'}
PREFIX = 'artist-'
KEY = re.compile(r'[0-9a-f]{64}')


class ArtistArtwork:
    def __init__(self, library):
        self.library = library
        self.directory = library.data / 'artist-artwork'
        self.directory.mkdir(exist_ok=True)
        with library.db() as c:
            c.execute('''CREATE TABLE IF NOT EXISTS artist_artwork(
                artist TEXT PRIMARY KEY, artwork_key TEXT NOT NULL,
                extension TEXT NOT NULL, filename TEXT NOT NULL)''')
            c.execute('CREATE INDEX IF NOT EXISTS ix_artist_artwork_key ON artist_artwork(artwork_key)')
        self.prune()

    def prune(self):
        # The same SQLite write lock guards publication and pruning, including other workers.
        with self.library.db() as c:
            c.execute('BEGIN IMMEDIATE')
            referenced = {r[0] for r in c.execute('SELECT DISTINCT artwork_key FROM artist_artwork')}
            for path in self.directory.iterdir():
                if path.is_dir() and not path.is_symlink() and (
                    (KEY.fullmatch(path.name) and path.name not in referenced)
                    or path.name.startswith('.upload-')
                ):
                    shutil.rmtree(path)

    def decorate(self, c, rows):
        overrides = {r['artist']: r['artwork_key'] for r in c.execute('SELECT artist,artwork_key FROM artist_artwork')}
        for row in rows:
            key = overrides.get(row['name'])
            row['custom_avatar'] = bool(key)
            if key and self.preview_path(PREFIX + key).is_file():
                row['cover'] = PREFIX + key
        return rows

    @staticmethod
    def _artist(c, artist):
        if not isinstance(artist, str) or not artist.strip():
            raise ValueError('Invalid artist')
        if not c.execute('SELECT 1 FROM tracks WHERE artist=? LIMIT 1', (artist,)).fetchone():
            raise KeyError('Artist not found')

    def replace(self, artist, raw, filename):
        if not raw or len(raw) > MAX_BYTES:
            raise ValueError('Image must be at most 32 MiB')
        try:
            with Image.open(io.BytesIO(raw)) as image:
                extension = FORMATS.get(image.format)
                if not extension or image.width * image.height > 50_000_000 or getattr(image, 'n_frames', 1) != 1:
                    raise ValueError('Use a static JPEG, PNG or WebP image up to 50 megapixels')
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
                self._artist(c, artist)
                target = self.directory / key
                if not target.exists():
                    with tempfile.TemporaryDirectory(prefix='.upload-', dir=self.directory) as staging:
                        stage = Path(staging)
                        if cache_image(raw, stage) != key:
                            raise ValueError('Unable to decode image')
                        (stage / ('original.' + extension)).write_bytes(raw)
                        stage.rename(target)
                elif not (target / ('original.' + extension)).is_file() or not (target / (key + '.jpg')).is_file():
                    # Repair missing files using the supplied identical original.
                    if cache_image(raw, target) != key:
                        raise ValueError('Unable to decode image')
                    (target / ('original.' + extension)).write_bytes(raw)
                c.execute('''INSERT INTO artist_artwork(artist,artwork_key,extension,filename) VALUES(?,?,?,?)
                    ON CONFLICT(artist) DO UPDATE SET artwork_key=excluded.artwork_key,
                    extension=excluded.extension, filename=excluded.filename''', (artist,key,extension,filename))
        finally:
            self.prune()
        return {'ok': True}

    def delete(self, artist):
        with self.library.db() as c:
            c.execute('BEGIN IMMEDIATE')
            self._artist(c, artist)
            c.execute('DELETE FROM artist_artwork WHERE artist=?', (artist,))
        self.prune()
        return {'ok': True}

    def preview_path(self, cover):
        key = cover.removeprefix(PREFIX)
        if not cover.startswith(PREFIX) or not KEY.fullmatch(key):
            raise KeyError('Artwork not found')
        return self.directory / key / (key + '.jpg')

    def original(self, artist):
        with self.library.db() as c:
            row = c.execute('SELECT artwork_key,extension,filename FROM artist_artwork WHERE artist=?', (artist,)).fetchone()
        if not row:
            raise KeyError('Artist artwork not found')
        return self.directory / row['artwork_key'] / ('original.' + row['extension']), row['filename']
