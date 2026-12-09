"""Online metadata editing and source profile, independent of directory organization."""
import json
from collections import defaultdict
from threading import RLock
from ...library import atomic_json, norm
from ...sources import MORA_TRACK as TRACK, MORA_PRODUCT as PRODUCT
from ...album_meta import links_for, save_identifiers
from ...track_meta import album_rows, isrc_tags
from ..catalog.context import qobuz_tag_id
from ..catalog.metadata import OnlineMetadata
from ..catalog.qobuz import QobuzMetadata
from ..catalog.track_credits import match as match_track_metadata, TRACK_FIELDS, TRACK_VALUE_PROVIDERS
from ..catalog.identifiers import product_ref, CATALOG_PROVIDERS

CAPABILITIES = {'album': {'description': ['qobuz', 'apple', 'mora'], 'release_date': ['apple', 'qobuz', 'mora'], 'copyright': ['apple'], 'genre': ['apple'], 'record_label': ['mora'], 'release_type': ['apple']}, 'track': {'composer': ['mora'], 'lyricist': ['mora'], 'arranger': ['mora'], 'producer': ['mora'], 'release_date': ['apple'], 'genre': ['apple'], 'copyright': ['mora'], 'isrc': ['apple']}}
DEFAULT_PROFILE = {'album': {'description': ['qobuz', 'apple', 'mora'], 'release_date': ['apple'], 'copyright': ['apple'], 'genre': ['apple'], 'record_label': ['mora'], 'release_type': ['apple']}, 'track': {'composer': ['mora'], 'lyricist': ['mora'], 'arranger': ['mora'], 'producer': ['mora'], 'release_date': ['apple'], 'genre': ['apple'], 'copyright': ['mora'], 'isrc': ['apple']}}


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
                        'metadata.context': self.metadata_context, 'metadata.associate': self.associate_metadata, 'metadata.search': self.search_metadata, 'metadata.fetch': self.fetch_metadata, 'metadata.batch': self.batch_metadata,
                        'metadata.fill.list': self.fill_list, 'metadata.fill.preview': self.fill_preview, 'metadata.fill.apply': self.fill_apply,
                        'qobuz.settings.get': qobuz.connection.get_settings, 'qobuz.settings.save': qobuz.connection.save_settings,
                        'qobuz.settings.discover': qobuz.connection.discover, 'qobuz.settings.test': qobuz.connection.test_connection}

    def close(self):
        pass  # Registry drains synchronous requests before closing.

    def get_settings(self, params):
        with self.lock:
            profile = json.loads(self.settings_path.read_text(encoding='utf-8'))
            # Fixed fields are policy, not user-selectable preferences.
            for scope, fields in CAPABILITIES.items():
                for key, allowed in fields.items():
                    if len(allowed) == 1:
                        profile[scope][key] = list(allowed)
            validate_profile(profile)
        return {'profile': profile, 'capabilities': CAPABILITIES, 'defaults': DEFAULT_PROFILE}

    def save_settings(self, params):
        profile = validate_profile(params.get('profile'))
        with self.lock:
            atomic_json(self.settings_path, profile)
        return self.get_settings({})

    def providers(self, params):
        field = params.get('field')
        if field == 'identifiers':
            return list(CATALOG_PROVIDERS)
        scope, key = ('track', TRACK_FIELDS[field]) if isinstance(field,str) and field in TRACK_FIELDS else ('album', field)
        if not isinstance(key,str) or key not in CAPABILITIES[scope]:
            raise ValueError('无效元数据字段')
        return list(CATALOG_PROVIDERS)

    def check_provider(self, params):
        if params.get('provider') not in self.providers(params):
            raise ValueError('请选择元数据来源')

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
        if params.get('field') != 'identifiers':
            field = params['field']
            scope, key = ('track', TRACK_FIELDS[field]) if field in TRACK_FIELDS else ('album', field)
            result['preferredProvider'] = self.get_settings({})['profile'][scope][key][0]
        if qobuz_ids[0] and len(set(qobuz_ids))==1: result['qobuzId']=qobuz_ids[0]
        return result

    def associate_metadata(self, params):
        changes = params.get('links')
        if not isinstance(changes, dict) or not changes or set(changes) - set(self.providers({'field': 'identifiers'})):
            raise ValueError('无效平台商品关联')
        album_id = params.get('albumId')
        if not isinstance(album_id, str) or not album_id:
            raise ValueError('请选择专辑')
        links = save_identifiers(self.library, album_id, changes)
        return {'association': True, 'links': {provider: links.get(provider) for provider in changes}}

    def search_metadata(self,params):
        self.check_provider(params)
        self.metadata_context(params)
        return self.metadata.search(params)

    def fetch_metadata(self,params):
        self.check_provider(params)
        return self._fetch(params, self.metadata_context(params))

    def _fetch(self, params, local, candidate=None, *, cache_only=False):
        result = self.metadata.candidate(params, local) if candidate is None else self.metadata.with_genres(dict(candidate, meta=dict(candidate['meta'])), params, **({'cache_only': True} if cache_only else {}))
        if params.get('field') == 'identifiers':
            result['productRef'] = product_ref(params['provider'], result['url'])
        field = TRACK_FIELDS.get(params.get('field')) if isinstance(params.get('field'), str) else None
        if field:
            genres = None
            if field == 'genre' and params['provider'] == 'apple':
                try:
                    genres, origin = self.metadata.apple.localized_track_genres(result['url'], self.metadata.cache, params.get('refresh') is True, **({'cache_only': True} if cache_only else {}))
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
            result['trackFieldSupported']=params['provider'] in TRACK_VALUE_PROVIDERS[field]
        return result


    def batch_metadata(self, params, *, cache_only=False, cached_candidates=None, profile=None, only_fields=None):
        """Read confirmed products only; return candidates without saving overlays."""
        scope = params.get('scope')
        if scope not in ('album', 'track'):
            raise ValueError('无效元数据获取范围')
        local = self.metadata_context(dict(params, field='identifiers'))
        profile = profile if profile is not None else self.get_settings({})['profile']
        fields = (list(profile['album'].items()) if scope == 'album' else
                  [(action, profile['track'][key]) for action, key in TRACK_FIELDS.items()])
        if only_fields is not None:
            fields = [(f, p) for f, p in fields if f in only_fields]
        pending = params.get('pendingLinks', {})
        if not isinstance(pending, dict) or set(pending) - set(CATALOG_PROVIDERS):
            raise ValueError('无效平台商品关联')
        refs = dict(local['links'])
        for provider, value in pending.items():
            refs[provider] = product_ref(provider, value) if value is not None else None
        tagged_isrc = {}
        if scope == 'track':
            with self.library.db() as c:
                rows = album_rows(c, params['albumId'])
                tagged_isrc = {r['id']: isrc_tags(r) for r in rows}
        needed = dict.fromkeys(p for field, providers in fields for p in providers
                               if field != 'isrc' or not all(tagged_isrc.values()))
        unlinked = [p for p in needed if not refs.get(p)]
        if not cache_only and unlinked and len(unlinked) == len(needed):
            return dict(results={}, missing={}, missingProviders=unlinked)
        resolved, failures = {}, {}
        errors = (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError)

        def resolve(provider):
            if provider in failures:
                raise ValueError(failures[provider])
            if provider in resolved:
                return resolved[provider]
            try:
                if not refs.get(provider):
                    raise ValueError('未关联平台商品')
                if cache_only:
                    if provider not in (cached_candidates or {}):
                        raise ValueError('没有可用的元数据缓存')
                    candidate = cached_candidates[provider]
                else:
                    candidate = self.metadata.candidate(dict(provider=provider, field='identifiers', url=refs[provider]), local)
                resolved[provider] = candidate
                return candidate
            except errors as exc:
                failures[provider] = str(exc)
                raise

        results, missing, attempts = {}, {}, defaultdict(list)

        def note(field, provider, reason):
            if cache_only:
                attempts[field].append(dict(provider=provider, reason=reason))

        for field, providers in fields:
            if field == 'isrc' and tagged_isrc and all(tagged_isrc.values()):
                results[field] = dict(source='tag', trackCredits=[dict(id=tid, matched=True, isrc=values, source='tag') for tid, values in tagged_isrc.items()])
                continue
            for provider in providers:
                if not refs.get(provider):
                    missing[field] = f'{provider}：未关联平台商品'
                    note(field, provider, '未关联商品')
                    # Skip unavailable platforms and try the next configured source.
                    continue
                if cache_only and provider not in (cached_candidates or {}):
                    missing[field] = f'{provider}：没有可用的元数据缓存'
                    note(field, provider, '缺少可用缓存')
                    continue
                try:
                    candidate = resolve(provider)
                    data = self._fetch(dict(albumId=params['albumId'], field=field, provider=provider, url=candidate['url']), local, candidate, **({'cache_only': True} if cache_only else {}))
                    key = TRACK_FIELDS.get(field)
                    if key:
                        credits = data['trackCredits']
                        if key == 'isrc':
                            credits = [dict(row, matched=True, isrc=tagged_isrc[row['id']], source='tag') if tagged_isrc.get(row['id']) else row for row in credits]
                        results[field] = dict(source=provider, productRef=data['url'], trackCredits=credits)
                        missing.pop(field, None)
                        break
                    elif data['meta'].get(field):
                        results[field] = dict(source=provider, productRef=data['url'], meta={field: data['meta'][field]})
                        missing.pop(field, None)
                        break
                    note(field, provider, '未提供此字段')
                except errors as exc:
                    note(field, provider, str(exc))
                    missing[field] = f'{provider}：{exc}'
                    break  # Only a confirmed product with an absent field permits fallback.
            else:
                missing.setdefault(field, '未提供此字段')
        if scope == 'track' and 'isrc' not in results and any(tagged_isrc.values()):
            results['isrc'] = dict(source='tag', trackCredits=[dict(id=tid, matched=bool(values), isrc=values, source='tag') for tid, values in tagged_isrc.items()])
        return dict(results=results, missing=missing, **({'missingAttempts': dict(attempts)} if cache_only else {}))

    def fill_list(self, params):
        from .batch_fill import list_albums
        return list_albums(self, params)

    def fill_preview(self, params):
        from .batch_fill import preview
        return preview(self, params)

    def fill_apply(self, params):
        from .batch_fill import apply
        return apply(self, params)
