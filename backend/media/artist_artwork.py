"""Artist identity artwork: original images and rebuildable previews."""
from backend.library.artists import repository as repo
from backend.library.artists.schema import initialize_presentation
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
    def __init__(self, database, artists, data):
        self.database = database
        self.artists = artists
        self.directory = data / 'artist-artwork'
        self.directory.mkdir(exist_ok=True)
        with self.database.connect() as c:
            initialize_presentation(c)
        self.prune()

    @staticmethod
    def presentation(c, artist, key):
        row = repo.presentation_row(c, artist)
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
            repo.clear_stale_presentation(c, artist, key)
            return
        repo.upsert_presentation(c, artist, presentation, key)

    def set_presentation(self, artist, values):
        mode = values.get('mode')
        if mode not in ('banner', 'avatar'):
            raise ValueError('Invalid artist presentation mode')
        for name, maximum in (('x', 100), ('y', 100), ('blur', 64)):
            value = values.get(name)
            if type(value) not in (int, float) or not 0 <= value <= maximum or not math.isfinite(value):
                raise ValueError('Invalid artist presentation ' + name)
        with self.database.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            row = self.artists.require_visible(c, artist)
            key = row['artwork_key']
            if mode == 'banner' and not key:
                raise ValueError('Banner requires custom artist artwork')
            expected = PREFIX + key + '-hero' if key else None
            if values.get('photo') != expected:
                raise ValueError('Artist artwork changed; reopen presentation settings')
            result = {name: values[name] for name in DEFAULT_PRESENTATION}
            repo.upsert_presentation(c, artist, result, key)
        return result

    def orphan_directories(self, c):
        if self.directory.is_symlink() or not self.directory.is_dir():
            return []
        referenced = repo.artwork_keys(c)
        return [path for path in self.directory.iterdir() if not path.is_symlink() and path.is_dir() and (
            (KEY.fullmatch(path.name) and path.name not in referenced) or path.name.startswith('.upload-'))]

    def prune(self):
        # The same SQLite write lock guards publication and pruning, including other workers.
        with self.database.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            for path in self.orphan_directories(c):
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
        with self.database.connect() as c:
            rows = repo.track_artwork(c, track_id)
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
            with self.database.connect() as c:
                c.execute('BEGIN IMMEDIATE')
                self.artists.require_visible(c, artist)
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
                repo.reset_changed_crop(c, artist, key, DEFAULT_PRESENTATION['x'], DEFAULT_PRESENTATION['y'])
                repo.set_artwork(c, artist, key, extension, filename)
        finally:
            self.prune()
        return {'ok': True}

    def delete(self, artist):
        with self.database.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            self.artists.require_visible(c, artist)
            repo.reset_presentation(c, artist, DEFAULT_PRESENTATION['mode'], DEFAULT_PRESENTATION['x'], DEFAULT_PRESENTATION['y'])
            repo.clear_artwork(c, artist)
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
            with self.database.connect() as c:
                c.execute('BEGIN IMMEDIATE')
                row = repo.artwork_extension(c, key)
                if row and not target.is_file():
                    original = folder / ('original.' + row['extension'])
                    if original.is_file():
                        target.parent.mkdir(exist_ok=True)
                        with original.open('rb') as stream:
                            cache_image(stream.read(MAX_BYTES+1),target.parent,max_bytes=MAX_BYTES,max_size=(2560,2560))
        return target

    def original(self, artist):
        with self.database.connect() as c:
            row = self.artists.require_visible(c, artist)
        if not row['artwork_key']:
            raise KeyError('Artist artwork not found')
        return self.directory / row['artwork_key'] / ('original.' + row['extension']), row['filename']
