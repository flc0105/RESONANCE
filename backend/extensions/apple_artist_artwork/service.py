"""Apple Music artist artwork: explicit lookup, preview and original-byte publication."""
import io
import json
import re
import secrets
import time
from collections import OrderedDict
from threading import Lock
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit, urlunsplit

from PIL import Image
from backend.media.artist_artwork import MAX_BYTES, MAX_PIXELS

from ..apple_catalog import AppleCatalog, BASE, Page, country_code, fetch
SUFFIX = re.compile(r'/(?:\{w\}|\d+)x(?:\{h\}|\d+)[a-zA-Z0-9_-]*\.(?:jpg|jpeg|png|webp|avif)$', re.I)
PREVIEW_TTL = 900


def cdn_url(url):
    u = urlsplit(url)
    if (u.scheme != 'https' or not re.fullmatch(r'is\d+(?:-ssl)?\.mzstatic\.com', u.hostname or '')
            or u.username is not None or u.password is not None or u.port not in (None, 443)
            or not u.path.startswith('/image/thumb/') or not SUFFIX.search(u.path)):
        raise ValueError('Unsupported Apple artwork URL')
    return u


def image_url(url, width, height, suffix='bb-100.png'):
    u = cdn_url(url)
    return urlunsplit(('https', u.netloc, SUFFIX.sub(f'/{width}x{height}{suffix}', u.path), '', ''))


def target_url(url):
    u = urlsplit(url)
    m = re.fullmatch(r'/([a-z]{2})/(artist|album)/(?:[^/]+/)?([0-9]+)/?', u.path)
    if u.scheme != 'https' or u.netloc != 'music.apple.com' or not m:
        raise ValueError('Use an Apple Music artist, album or artwork URL')
    return m.groups()


def artwork(url, name, width=None, height=None, source='catalog'):
    cdn_url(url)
    if width is not None or height is not None:
        if type(width) is not int or type(height) is not int or min(width, height) <= 0:
            raise ValueError('Invalid Apple artwork dimensions')
    return dict(url=url, name=name or '', width=width, height=height, source=source)


def catalog_art(data, country, kind, aid):
    matches = [a for a in data.get('data', []) if str(a.get('id')) == aid and a.get('type') == kind + 's']
    if len(matches) != 1:
        raise ValueError('Apple Music resource identity mismatch')
    attr = matches[0]['attributes']
    if attr.get('url') and target_url(attr['url']) != (country, kind, aid):
        raise ValueError('Apple Music storefront mismatch')
    art = attr['artwork']
    return artwork(art['url'], attr.get('name'), int(art['width']), int(art['height']))


def ld_nodes(value):
    if isinstance(value, list):
        for v in value:
            yield from ld_nodes(v)
    elif isinstance(value, dict):
        yield value
        for key in ('@graph', 'mainEntity'):
            yield from ld_nodes(value.get(key))


def ld_images(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for v in value:
            yield from ld_images(v)
    elif isinstance(value, dict):
        for key in ('contentUrl', 'url', '@id'):
            if isinstance(value.get(key), str):
                yield value[key]


def public_art(html, country, kind, aid):
    page = Page(html)
    expected = (country, kind, aid)
    if page.canonical and target_url(page.canonical) != expected:
        raise ValueError('Apple Music page identity mismatch')
    types = {'MusicAlbum'} if kind == 'album' else {'MusicGroup', 'MusicArtist', 'Person'}
    for root in page.ld:
        for node in ld_nodes(root):
            node_types = node.get('@type', [])
            if isinstance(node_types, str):
                node_types = [node_types]
            if not types.intersection(node_types):
                continue
            ident = node.get('url') or node.get('@id')
            if not isinstance(ident, str):
                continue
            try:
                if target_url(ident) != expected:
                    continue
            except ValueError:
                continue
            for url in ld_images(node.get('image')):
                try:
                    return artwork(url, node.get('name'), source='public')
                except ValueError:
                    continue
    return artwork(page.og, '', source='public')


class AppleArtistArtwork(AppleCatalog):
    def __init__(self, library):
        super().__init__()
        self.library = library
        self.actions = {'artist.search': self.search, 'artist.preview': self.preview, 'artist.apply': self.apply}
        self.apply_lock = Lock()
        self.previews = OrderedDict()

    def close(self):
        with self.lock:
            self.previews.clear()
            self.token = ''

    def search(self, params):
        term = params.get('term')
        if not isinstance(term, str) or not term.strip() or len(term) > 512:
            raise ValueError('Enter an artist name')
        country = country_code(params.get('country', 'jp'))
        hits, seen = [], set()
        def append(aid, name, genre, url, preview=None):
            aid = str(aid)
            if not re.fullmatch('[0-9]+', aid) or not isinstance(name, str) or not name or aid in seen:
                return
            if target_url(url) != (country, 'artist', aid):
                return
            seen.add(aid)
            hits.append(dict(id=aid, name=name, genre=genre, url=url, thumbnail=preview))
        try:
            data = self.catalog(country, 'search?' + urlencode({'term': term.strip(), 'types': 'artists', 'limit': 15}), time.monotonic()+45)
            for item in data.get('results', {}).get('artists', {}).get('data', []):
                if item.get('type') != 'artists':
                    continue
                aid, attr = str(item.get('id', '')), item.get('attributes', {})
                url = attr.get('url') or f'{BASE}/{country}/artist/-/{aid}'
                preview = None
                try:
                    preview = image_url(attr['artwork']['url'], 96, 96, 'bb.jpg')
                except (KeyError, ValueError, TypeError):
                    pass
                try:
                    append(aid, attr.get('name'), ', '.join(attr.get('genreNames') or []), url, preview)
                except (ValueError, TypeError):
                    continue
        except (ValueError, KeyError, TypeError, HTTPError, AttributeError):
            pass
        if not hits:
            try:
                raw, _ = fetch('https://itunes.apple.com/search?' + urlencode({'term': term.strip(), 'country': country, 'media': 'music', 'entity': 'musicArtist', 'attribute': 'artistTerm', 'limit': 15}), deadline=time.monotonic()+20)
                for item in json.loads(raw).get('results', []):
                    if item.get('wrapperType') == 'artist':
                        aid = str(item.get('artistId', ''))
                        try:
                            append(aid, item.get('artistName'), item.get('primaryGenreName', ''), f'{BASE}/{country}/artist/-/{aid}')
                        except (ValueError, TypeError):
                            continue
            except (ValueError, HTTPError, AttributeError, TypeError) as e:
                raise ValueError('Apple Music search unavailable') from e
        return hits[:15]

    def resolve(self, target):
        if urlsplit(target).hostname and re.fullmatch(r'is\d+(?:-ssl)?\.mzstatic\.com', urlsplit(target).hostname):
            u = cdn_url(target)
            m = re.search(r'/(\d+)x(\d+)[a-zA-Z0-9_-]*\.[a-z]+$', u.path, re.I)
            if not m:
                raise ValueError('CDN URL must contain explicit dimensions')
            return artwork(target, 'Apple Music', *map(int, m.groups()), source='direct')
        country, kind, aid = target_url(target)
        try:
            return catalog_art(self.catalog(country, f'{kind}s/{aid}', time.monotonic()+45), country, kind, aid)
        except (ValueError, KeyError, TypeError, HTTPError, AttributeError):
            try:
                raw, final = fetch(f'{BASE}/{country}/{kind}/-/{aid}', redirect=True, deadline=time.monotonic()+20)
                if target_url(final) != (country, kind, aid):
                    raise ValueError('Apple Music resource identity mismatch')
                return public_art(raw.decode('utf-8', errors='replace'), country, kind, aid)
            except (ValueError, HTTPError, TypeError) as e:
                raise ValueError('Apple Music artwork unavailable') from e

    def local_artist(self, artist):
        with self.library.database.connect() as c:
            return int(self.library.artists.require(c, artist)['id'])

    def preview(self, params):
        artist = self.local_artist(params.get('artistId'))
        target = params.get('url')
        if not isinstance(target, str) or len(target) > 4096:
            raise ValueError('Invalid Apple Music URL')
        art = self.resolve(target.strip())
        w, h = art['width'], art['height']
        scale = min(1, 640 / max(w, h)) if w and h else 1
        preview = image_url(art['url'], max(1, round(w*scale)) if w else 640, max(1, round(h*scale)) if h else 640, 'bb.jpg')
        handle = None
        if w and h and w*h <= MAX_PIXELS:
            handle = secrets.token_urlsafe(24)
            with self.lock:
                now = time.monotonic()
                for key in list(self.previews):
                    if self.previews[key][0] <= now:
                        del self.previews[key]
                self.previews[handle] = (now+PREVIEW_TTL, artist, art)
                while len(self.previews) > 64:
                    self.previews.popitem(last=False)
        return dict(previewId=handle, name=art['name'], width=w, height=h, source=art['source'], image=preview)

    def apply(self, params):
        artist = self.local_artist(params.get('artistId'))
        handle = params.get('previewId')
        if not isinstance(handle, str):
            raise ValueError('Select and preview artwork first')
        if not self.apply_lock.acquire(blocking=False):
            raise ValueError('Another artwork is being saved')
        try:
            with self.lock:
                item = self.previews.get(handle)
            if not item or item[0] <= time.monotonic() or item[1] != artist:
                raise ValueError('Artwork preview expired; select again')
            art = item[2]
            w, h = art['width'], art['height']
            deadline = time.monotonic()+90
            for suffix in ('bb-100.png', 'bb.png'):
                try:
                    raw, _ = fetch(image_url(art['url'], w, h, suffix), limit=MAX_BYTES, deadline=deadline,
                                   headers={'Accept': 'image/png,image/*;q=0.8'})
                    if not raw.startswith(b'\x89PNG\r\n\x1a\n'):
                        raise ValueError('Apple CDN did not return PNG')
                    with Image.open(io.BytesIO(raw)) as im:
                        if im.format != 'PNG' or im.size != (w, h):
                            raise ValueError('Apple CDN dimensions do not match requested size')
                        if getattr(im, 'n_frames', 1) != 1:
                            raise ValueError('Animated artwork is unsupported')
                        im.verify()
                    break
                except (ValueError, HTTPError, OSError, SyntaxError, Image.DecompressionBombError):
                    continue
            else:
                raise ValueError('Unable to download verified full-size PNG')
            result = self.library.artist_artwork.replace(artist, raw, (art['name'] or 'Apple Music') + '.png')
            with self.lock:
                self.previews.pop(handle, None)
            return result
        finally:
            self.apply_lock.release()


create = AppleArtistArtwork
