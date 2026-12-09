"""Apple Music JP album metadata, using the shared catalog client."""
import json
import re
import time
from urllib.parse import urlencode, urlsplit, urlunsplit, urljoin, parse_qsl
from .meta_fields import mapped_meta, mapped_genres
from ..apple_catalog import AppleCatalog, BASE, API, META_LIMIT


def album_id(value):
    if not isinstance(value, str) or len(value) > 4096:
        raise ValueError('请输入 Apple Music JP 专辑链接或 ID')
    value = value.strip()
    if re.fullmatch(r'[0-9]+', value):
        return value
    u = urlsplit(value)
    m = re.fullmatch(r'/jp/album/(?:[^/]+/)?([0-9]+)/?', u.path)
    if u.scheme != 'https' or u.netloc != 'music.apple.com' or not m:
        raise ValueError('请输入 Apple Music JP 专辑链接或 ID')
    return m.group(1)


def album_url(item):
    aid = str(item['id'])
    url = item['attributes']['url']
    if item['type'] != 'albums' or not isinstance(url,str) or not url.startswith('https://') or album_id(url) != aid:
        raise ValueError('Apple Music 专辑身份不匹配')
    return url


class AppleMetadata:
    def __init__(self):
        self.client = AppleCatalog()

    def search(self, keyword):
        data = self.client.catalog('jp', 'search?' + urlencode({'term': keyword, 'types': 'albums', 'limit': 25, 'l': 'ja'}), time.monotonic()+45)
        hits = []
        seen = set()
        for item in data.get('results', {}).get('albums', {}).get('data', []):
            try:
                url = album_url(item)
                a = item['attributes']
                if item['id'] in seen:
                    continue
                seen.add(item['id'])
                hits.append(dict(url=url, title=a.get('name'), artist=a.get('artistName'), tracks=a.get('trackCount'), date=a.get('releaseDate'), catalog=item['id']))
            except (KeyError, TypeError, ValueError):
                continue
        return hits

    def candidate(self, value, *, raw=None, locale='ja'):
        aid = album_id(value)
        if raw is not None:
            return self.summarize(aid, json.loads(raw), raw)
        deadline = time.monotonic()+90
        path = f'albums/{aid}'
        data = self.client.catalog('jp', path+'?include=tracks&l='+locale, deadline)
        albums = data.get('data', [])
        if len(albums) != 1 or str(albums[0].get('id')) != aid:
            raise ValueError('Apple Music 专辑身份不匹配')
        album = albums[0]
        url = album_url(album)
        a = album['attributes']
        rel = album['relationships']['tracks']
        tracks = rel['data']
        seen = set()
        # The supplied am_meta.py assembles the complete relationship into the original album JSON.
        while rel.get('next'):
            u = urlsplit(urljoin(API, rel['next']))
            if u.scheme != 'https' or u.netloc != urlsplit(API).netloc or u.path != f'/v1/catalog/jp/{path}/tracks':
                raise ValueError('无效 Apple Music 曲目分页地址')
            key = urlunsplit(('', '', u.path, u.query, ''))
            if key in seen or len(seen) >= 100:
                raise ValueError('Apple Music 曲目分页异常')
            seen.add(key)
            query = dict(parse_qsl(u.query)); query['l'] = locale
            page = self.client.catalog('jp', path+'/tracks?' + urlencode(query), deadline)
            tracks.extend(page['data'])
            rel.pop('next', None)
            if page.get('next'):
                rel['next'] = page['next']
        raw = json.dumps(data, ensure_ascii=False, indent=2)+'\n'
        return self.summarize(aid, data, raw)

    def localized_genres(self, value, cache=None, refresh=False, *, cache_only=False):
        """English attributes for the same JP catalog album, separate from full Japanese data."""
        aid = album_id(value)

        def extract(data):
            albums = data['data']
            if len(albums) != 1 or str(albums[0]['id']) != aid or albums[0]['type'] != 'albums':
                raise ValueError('Apple Music 专辑身份不匹配')
            return mapped_genres(albums[0]['attributes'].get('genreNames'))

        if cache is not None and not refresh:
            try:
                return extract(json.loads(cache.load('apple', aid, 'jp', 'en-US', META_LIMIT)[0]))
            except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError):
                pass
        if cache_only:
            raise FileNotFoundError('缺少 Apple 英文专辑分类缓存')
        data = self.client.catalog('jp', f'albums/{aid}?l=en-US', time.monotonic()+45)
        genres = extract(data)
        if genres and cache is not None:
            cache.save('apple', aid, 'jp', 'en-US', json.dumps(data, ensure_ascii=False))
        return genres

    def localized_track_genres(self, value, cache=None, refresh=False, *, cache_only=False):
        """Return English song categories keyed by catalog song ID, not translated title."""
        aid = album_id(value)
        def extract(raw):
            data = json.loads(raw)
            self.summarize(aid, data, raw)
            songs = data['data'][0]['relationships']['tracks']['data']
            ids = [str(t['id']) for t in songs]
            if len(set(ids)) != len(ids):
                raise ValueError('Apple Music 曲目身份重复')
            return {str(t['id']): mapped_genres(t['attributes'].get('genreNames')) for t in songs}
        if cache is not None and not refresh:
            try:
                return extract(cache.load('apple', aid, 'jp', 'en-US', META_LIMIT)[0].decode('utf-8')), 'cache'
            except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError):
                pass
        if cache_only:
            raise FileNotFoundError('缺少完整 Apple 英文曲目分类缓存')
        raw = self.candidate(aid, locale='en-US')['raw']
        result = extract(raw)
        if cache is not None:
            cache.save('apple', aid, 'jp', 'en-US', raw)
        return result, 'online'

    @staticmethod
    def release_type(attributes):
        if attributes.get('isCompilation') is True:
            return 'Compilation'
        title = attributes.get('name')
        if not isinstance(title, str) or not title.strip():
            return None
        suffix = re.search(r'\s[-–—]\s*(Single|EP)\s*$', title, re.IGNORECASE)
        return {'single': 'Single', 'ep': 'EP'}[suffix.group(1).lower()] if suffix else 'Album'

    @staticmethod
    def summarize(aid, data, raw):
        albums = data.get('data', [])
        if len(albums) != 1 or str(albums[0].get('id')) != aid:
            raise ValueError('Apple Music 专辑身份不匹配')
        album = albums[0]
        url = album_url(album)
        a = album['attributes']
        rel = album['relationships']['tracks']
        tracks = rel['data']
        if rel.get('next') or not tracks or len(tracks) != a.get('trackCount') or any(t.get('type') != 'songs' for t in tracks):
            raise ValueError('Apple Music 曲目数据不完整')
        if len(raw.encode('utf-8')) > META_LIMIT:
            raise ValueError('Apple Music 元数据超过 16 MiB')
        notes = a.get('editorialNotes') or {}
        if not isinstance(notes, dict): notes = {}
        meta = mapped_meta(notes.get('standard'), a.get('releaseDate'), notes.get('short'), copyright=a.get('copyright'), record_label=a.get('recordLabel'))
        if (release_type := AppleMetadata.release_type(a)):
            meta['release_type'] = release_type
        genres = mapped_genres(a.get('genreNames'))
        if genres:
            meta['genre'] = genres
        return dict(meta=meta, url=url, title=a.get('name'), artist=a.get('artistName'), date=a.get('releaseDate'), tracks=len(tracks),
                    catalogs=[aid], trackTitles=[t.get('attributes', {}).get('name') or '' for t in tracks],
                    raw=raw, filename=aid+'.json', format='json')
