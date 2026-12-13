"""Artist identity artwork: original images and rebuildable previews."""
import hashlib
import io
import math
import re
import shutil
import tempfile
from pathlib import Path

from PIL import Image
from backend.media.artwork import cache_image

MAX_BYTES = 150 * 1024**2
MAX_PIXELS = 100_000_000

FORMATS = {'JPEG': 'jpg', 'PNG': 'png', 'WEBP': 'webp'}
PREFIX = 'artist-'
KEY = re.compile(r'[0-9a-f]{64}')
DEFAULT_PRESENTATION = dict(mode='avatar', x=50, y=20, blur=36)


class ArtistArtwork:
    def __init__(self, library):
        self.library = library
        self.directory = library.data / 'artist-artwork'
        self.directory.mkdir(exist_ok=True)
        with library.database.connect() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS artist_presentation (
                artist_id INTEGER PRIMARY KEY REFERENCES artists(id) ON DELETE CASCADE,
                mode TEXT NOT NULL, x REAL NOT NULL, y REAL NOT NULL,
                blur REAL NOT NULL, artwork_key TEXT)""")
        self.prune()

    @staticmethod
    def presentation(c, artist, key):
        row = c.execute('SELECT * FROM artist_presentation WHERE artist_id=?', (artist,)).fetchone()
        if not row:
            return DEFAULT_PRESENTATION.copy()
        result = {name: row[name] for name in DEFAULT_PRESENTATION}
        if not key:
            result['mode'] = 'avatar'
        if row['artwork_key'] != key:
            result.update(x=DEFAULT_PRESENTATION['x'], y=DEFAULT_PRESENTATION['y'])
        return result

    @staticmethod
    def inherit_presentation(c, artist, presentation, key):
        if presentation is None:
            # A changed image must not retain another image's crop.
            c.execute('DELETE FROM artist_presentation WHERE artist_id=? AND artwork_key IS NOT ?', (artist,key))
            return
        c.execute('''INSERT INTO artist_presentation(artist_id,mode,x,y,blur,artwork_key)
            VALUES(?,?,?,?,?,?) ON CONFLICT(artist_id) DO UPDATE SET mode=excluded.mode,
            x=excluded.x,y=excluded.y,blur=excluded.blur,artwork_key=excluded.artwork_key''',
            (artist, *(presentation[k] for k in ('mode','x','y','blur')), key))

    def set_presentation(self, artist, values):
        mode = values.get('mode')
        if mode not in ('banner', 'avatar'):
            raise ValueError('Invalid artist presentation mode')
        for name, maximum in (('x', 100), ('y', 100), ('blur', 64)):
            value = values.get(name)
            if type(value) not in (int, float) or not 0 <= value <= maximum or not math.isfinite(value):
                raise ValueError('Invalid artist presentation ' + name)
        with self.library.database.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            row = self.library.artists.require(c, artist)
            key = row['artwork_key']
            if mode == 'banner' and not key:
                raise ValueError('Banner requires custom artist artwork')
            expected = PREFIX + key + '-hero' if key else None
            if values.get('photo') != expected:
                raise ValueError('Artist artwork changed; reopen presentation settings')
            result = {name: values[name] for name in DEFAULT_PRESENTATION}
            c.execute("""INSERT INTO artist_presentation(artist_id,mode,x,y,blur,artwork_key)
                VALUES(?,?,?,?,?,?) ON CONFLICT(artist_id) DO UPDATE SET
                mode=excluded.mode,x=excluded.x,y=excluded.y,blur=excluded.blur,artwork_key=excluded.artwork_key""",
                (artist, result['mode'], result['x'], result['y'], result['blur'], key))
        return result

    def prune(self):
        # The same SQLite write lock guards publication and pruning, including other workers.
        with self.library.database.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            referenced = {r[0] for r in c.execute('SELECT DISTINCT artwork_key FROM artists WHERE artwork_key IS NOT NULL')}
            for path in self.directory.iterdir():
                if path.is_dir() and not path.is_symlink() and (
                    (KEY.fullmatch(path.name) and path.name not in referenced)
                    or path.name.startswith('.upload-')
                ):
                    shutil.rmtree(path)

    def decorate(self, rows, hero=False):
        for row in rows:
            key = row.pop('artwork_key')
            row['pinned'] = bool(row['pinned'])
            row['custom_avatar'] = bool(key)
            if hero:
                row['photo'] = PREFIX + key + '-hero' if key else None
            if key and self.preview_path(PREFIX + key).is_file():
                row['cover'] = PREFIX + key
        return rows

    def track_cover(self, track_id):
        """Return the first available custom identity preview, never album fallback."""
        with self.library.database.connect() as c:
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
            with self.library.database.connect() as c:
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
                c.execute('UPDATE artist_presentation SET x=?,y=?,artwork_key=? WHERE artist_id=? AND artwork_key IS NOT ?',
                          (DEFAULT_PRESENTATION['x'], DEFAULT_PRESENTATION['y'], key, artist, key))
                c.execute('UPDATE artists SET artwork_key=?,extension=?,filename=? WHERE id=?', (key,extension,filename,artist))
        finally:
            self.prune()
        return {'ok': True}

    def delete(self, artist):
        with self.library.database.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            self.library.artists.require(c, artist)
            c.execute('UPDATE artist_presentation SET mode=?,x=?,y=?,artwork_key=NULL WHERE artist_id=?',
                      (DEFAULT_PRESENTATION['mode'], DEFAULT_PRESENTATION['x'], DEFAULT_PRESENTATION['y'], artist))
            c.execute('UPDATE artists SET artwork_key=NULL,extension=NULL,filename=NULL WHERE id=?', (artist,))
        self.prune()
        return {'ok': True}

    def preview_path(self, cover):
        key = cover.removeprefix(PREFIX)
        hero = key.endswith('-hero')
        if hero: key = key.removesuffix('-hero')
        if not cover.startswith(PREFIX) or not KEY.fullmatch(key):
            raise KeyError('Artwork not found')
        folder = self.directory / key
        if not hero:
            return folder / (key + '.jpg')
        target = folder / 'hero' / (key + '.jpg')
        if not target.is_file():
            with self.library.database.connect() as c:
                c.execute('BEGIN IMMEDIATE')
                row = c.execute('SELECT extension FROM artists WHERE artwork_key=? LIMIT 1',(key,)).fetchone()
                if row and not target.is_file():
                    original = folder / ('original.' + row['extension'])
                    if original.is_file():
                        target.parent.mkdir(exist_ok=True)
                        with original.open('rb') as stream:
                            cache_image(stream.read(MAX_BYTES+1),target.parent,max_bytes=MAX_BYTES,max_size=(2560,2560))
        return target

    def original(self, artist):
        with self.library.database.connect() as c:
            row = self.library.artists.require(c, artist)
        if not row['artwork_key']:
            raise KeyError('Artist artwork not found')
        return self.directory / row['artwork_key'] / ('original.' + row['extension']), row['filename']
