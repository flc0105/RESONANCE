"""Online metadata editing and source profile, independent of directory organization."""
import json
from collections import defaultdict
from threading import RLock
from ...library import atomic_json, norm
from ...sources import MORA_TRACK as TRACK, MORA_PRODUCT as PRODUCT
from ...album_meta import links_for
from ...track_meta import album_rows
from ..catalog.context import qobuz_tag_id
from ..catalog.metadata import OnlineMetadata
from ..catalog.qobuz import QobuzMetadata
from ..catalog.track_credits import match as match_track_metadata, TRACK_FIELDS, PROVIDERS

CAPABILITIES = {'album': {'description': ['qobuz', 'apple', 'mora'], 'release_date': ['apple', 'qobuz', 'mora'], 'copyright': ['apple', 'qobuz', 'mora'], 'genre': ['apple', 'qobuz']}, 'track': {k: list(v) for k,v in PROVIDERS.items()}}
DEFAULT_PROFILE = {'album': {'description': ['qobuz', 'apple', 'mora'], 'release_date': ['apple'], 'copyright': ['apple'], 'genre': ['apple']}, 'track': {'composer': ['mora'], 'lyricist': ['mora'], 'genre': ['apple']}}


def validate_profile(profile):
    if not isinstance(profile, dict) or set(profile) != set(CAPABILITIES):
        raise ValueError('无效来源获取规范')
    for scope, fields in CAPABILITIES.items():
        values = profile[scope]
        if not isinstance(values, dict) or set(values) != set(fields):
            raise ValueError('无效来源获取规范字段')
        for key, allowed in fields.items():
            providers = values[key]
            if not isinstance(providers, list) or not providers or any(not isinstance(v, str) or v not in allowed for v in providers) or len(set(providers)) != len(providers):
                raise ValueError('无效来源获取规范来源')
    return profile


class MetadataManager:
    def __init__(self, library):
        self.library = library
        self.lock = RLock()
        self.settings_path = library.data / 'extensions' / 'metadata-manager' / 'settings.json'
        if not self.settings_path.exists():
            atomic_json(self.settings_path, DEFAULT_PROFILE)
        qobuz = QobuzMetadata(library.data)
        self.metadata = OnlineMetadata(library.data, qobuz)
        self.actions = {'settings.get': self.get_settings, 'settings.save': self.save_settings,
                        'metadata.context': self.metadata_context, 'metadata.search': self.search_metadata, 'metadata.fetch': self.fetch_metadata,
                        'qobuz.settings.get': qobuz.connection.get_settings, 'qobuz.settings.save': qobuz.connection.save_settings,
                        'qobuz.settings.discover': qobuz.connection.discover, 'qobuz.settings.test': qobuz.connection.test_connection}

    def close(self):
        pass  # Registry drains synchronous requests before closing.

    def get_settings(self, params):
        with self.lock:
            profile = validate_profile(json.loads(self.settings_path.read_text(encoding='utf-8')))
        return {'profile': profile, 'capabilities': CAPABILITIES, 'defaults': DEFAULT_PROFILE}

    def save_settings(self, params):
        profile = validate_profile(params.get('profile'))
        with self.lock:
            atomic_json(self.settings_path, profile)
        return self.get_settings({})

    def providers(self, params):
        field = params.get('field')
        if field == 'identifiers':
            return ['apple', 'mora', 'qobuz']
        scope, key = ('track', TRACK_FIELDS[field]) if isinstance(field,str) and field in TRACK_FIELDS else ('album', field)
        if not isinstance(key,str) or key not in CAPABILITIES[scope]:
            raise ValueError('无效元数据字段')
        return self.get_settings({})['profile'][scope][key]

    def check_provider(self, params):
        if params.get('provider') not in self.providers(params):
            raise ValueError('来源不符合获取规范')

    def metadata_context(self,params):
        album_id=params.get('albumId')
        if not isinstance(album_id,str) or not album_id:
            raise ValueError('请选择专辑')
        with self.library.db() as c:
            links=links_for(c,album_id)
            rows=c.execute('SELECT albumartist,album,tags FROM tracks WHERE album_id=? AND available=1 ORDER BY disc,track,rel',(album_id,)).fetchall()
        if not rows: raise KeyError('专辑不存在')
        catalogs,ids=set(),set()
        qobuz_ids=[]
        for row in rows:
            fields=defaultdict(list)
            for key,value in json.loads(row['tags'] or '[]'):
                fields[norm(key)].append(value)
                if norm(key)==PRODUCT and value: catalogs.add(value)
                if norm(key)==TRACK and value: ids.add(value)
            qobuz_ids.append(qobuz_tag_id(fields))
        result=dict(artist=rows[0]['albumartist'],album=rows[0]['album'],catalogs=sorted(catalogs),trackIds=sorted(ids),links=links,providers=self.providers(params))
        if qobuz_ids[0] and len(set(qobuz_ids))==1: result['qobuzId']=qobuz_ids[0]
        return result

    def search_metadata(self,params):
        self.check_provider(params)
        self.metadata_context(params)
        return self.metadata.search(params)

    def fetch_metadata(self,params):
        self.check_provider(params)
        result=self.metadata.candidate(params,self.metadata_context(params))
        field = TRACK_FIELDS.get(params.get('field')) if isinstance(params.get('field'), str) else None
        if field:
            genres = None
            if field == 'genre':
                try:
                    genres, origin = self.metadata.apple.localized_track_genres(result['url'], self.metadata.cache, params.get('refresh') is True)
                    if origin == 'online':
                        result['cacheOrigin'] = 'online'
                except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
                    raise ValueError(f'Apple Music 英文曲目分类获取失败：{exc}') from None
            with self.library.db() as c:
                rows=album_rows(c,params.get('albumId'))
                ids={}
                for row in rows:
                    fields=defaultdict(list)
                    for key,value in json.loads(row['tags'] or '[]'):
                        fields[norm(key)].append(value)
                    ids[row['id']]=qobuz_tag_id(fields)
                result['trackCredits']=match_track_metadata(params['provider'],result,rows,self.library.artists.rules.protected,ids,field=field,localized_genres=genres)
                result['trackField']=params['field']
        return result

