"""Library settings, library path resolution and atomic configuration changes."""
from backend.library.tracks import repository as tracks_repo
from backend.library import repository as library_repo
from backend.library.artists import repository as artist_repo
import json
import logging
from pathlib import Path
from backend.core.identity import ident
from backend.core.json_store import atomic_json
from backend.library.paths import safe_path
from backend.media.streaming import settings as streaming_settings
from backend.library.artists.rules import ArtistRules, name_key
from backend.library.indexes.composers import service as composer_index
from backend.library.indexes.genres import repository as genre_repo
from backend.media.lyrics_contract import DEFAULT_LYRIC_PRIORITY, normalize_lyric_priority


def _lyrics_config(value, *, allow_legacy=False):
    if not isinstance(value, dict): raise ValueError('Invalid lyrics settings')
    extra=set(value)-{'directory','priority'}
    if extra and (not allow_legacy or extra-{'sidecar','metadata'}): raise ValueError('Invalid lyrics settings')
    directory = str(value.get('directory', '')).strip()
    if directory:
        p = Path(directory).expanduser()
        if not p.is_absolute(): raise ValueError('Lyrics directory must be absolute')
        directory = str(p.resolve())
    priority = value.get('priority')
    if isinstance(priority, list):
        priority = normalize_lyric_priority(priority)
    elif priority is None:
        priority = list(DEFAULT_LYRIC_PRIORITY)
    elif allow_legacy and priority in ('sidecar','directory'):
        local = ['directory_lrc', 'sidecar_lrc'] if priority == 'directory' else ['sidecar_lrc', 'directory_lrc']
        priority = local + ['metadata']
    else:
        raise ValueError('Invalid lyrics priority')
    return {'directory': directory, 'priority': priority}


def read_config(config_file):
    cfg=json.loads(config_file.read_text(encoding='utf-8')) if config_file.exists() else {'lyrics':{'directory':'','priority':DEFAULT_LYRIC_PRIORITY}}
    if not isinstance(cfg,dict) or set(cfg)-{'lyrics','artwork','streaming','artist_rules'}: raise ValueError('Invalid persisted settings fields')
    cfg['lyrics']=_lyrics_config(cfg.get('lyrics') or {}, allow_legacy=True)
    cfg['artwork']={'priority':'embedded' if (cfg.get('artwork') or {}).get('priority')=='embedded' else 'directory'}
    cfg['streaming']=streaming_settings(cfg.get('streaming'))
    cfg['artist_rules']=ArtistRules(cfg.get('artist_rules')).config
    return cfg

class LibrarySettings:
    def __init__(self, data, config, database, artists, lock, events):
        self.data = data
        self.database = database
        self.artists = artists
        self.lock = lock
        self.events = events
        self.on_libraries_changed = None
        self.config_file = Path(config).resolve()

    def config(self):
        cfg=read_config(self.config_file)
        with self.database.connect() as c:
            cfg['libraries']=library_repo.rows(c)
        return cfg

    def enabled_libraries(self, c=None):
        if c is None:
            with self.database.connect() as conn: return self.enabled_libraries(conn)
        return [dict(r, online=Path(r['path']).is_dir()) for r in library_repo.rows(c) if r['enabled']]

    @staticmethod
    def _save_libraries(c, libraries):
        changed=library_repo.replace(c,libraries)
        tracks_repo.mark_removed_libraries(c)
        for r in libraries:
            rid=r['id']
            if rid in changed and r['enabled'] and not Path(r['path']).is_dir():
                tracks_repo.mark_library_offline(c,rid)
        if changed:
            genre_repo.invalidate_libraries(c,changed)

    def _normalize_libraries(self, value):
        if not isinstance(value,list): raise ValueError('libraries must be a list')
        libraries=[]; seen=set()
        for r in value:
            if not isinstance(r,dict) or set(r)-{'id','name','path','enabled','created_at'} or not isinstance(r.get('path'),str) or not r['path'].strip(): raise ValueError('Invalid library')
            p=Path(r['path']).expanduser()
            if not p.is_absolute(): raise ValueError('Use absolute paths')
            p=str(p.resolve())
            if 'name' in r and not isinstance(r['name'],str): raise ValueError('Invalid library name')
            name=(r.get('name') or Path(p).name or p).strip()
            if not name: raise ValueError('Invalid library name')
            if p in seen: raise ValueError('Duplicate library path')
            if Path(p)==self.data or self.data.is_relative_to(Path(p)) or Path(p).is_relative_to(self.data) or self.config_file.is_relative_to(Path(p)): raise ValueError('Library and application data must be separate')
            if any(Path(p).is_relative_to(Path(q)) or Path(q).is_relative_to(Path(p)) for q in seen): raise ValueError('Music libraries must not overlap')
            enabled=r.get('enabled',True)
            if type(enabled) is not bool: raise ValueError('Invalid library enabled state')
            libraries.append({'id':ident(p),'name':name,'path':p,'enabled':enabled}); seen.add(p)
        return libraries

    def _normalize_lyrics(self, value):
        return _lyrics_config(value)

    def _normalize_artwork(self, value):
        if not isinstance(value,dict) or value.get('priority') not in ('directory','embedded'): raise ValueError('Invalid artwork priority')
        return {'priority':value['priority']}

    def set_config(self, v):
        if not isinstance(v,dict) or set(v)-{'libraries','lyrics','artwork','streaming','artist_rules','artist_merge'} or not isinstance(v.get('libraries'),list): raise ValueError('libraries must be a list')
        with self.lock:
            current=self.config()
            out={'libraries':self._normalize_libraries(v['libraries']), 'lyrics':self._normalize_lyrics(v.get('lyrics',{})),
                 'artwork':self._normalize_artwork(v.get('artwork',current['artwork'])),
                 'streaming':streaming_settings(v.get('streaming',current['streaming'])),
                 'artist_rules':ArtistRules(v.get('artist_rules',current['artist_rules'])).config}
            return self._save_config(out,v.get('artist_merge'),update_libraries=True,update_artists=True,previous=current)

    def patch_config(self, v):
        """Update one business section against the latest committed config under the library lock."""
        sections={'libraries','lyrics','artwork','streaming','artist_rules'}
        if not isinstance(v,dict) or len(sections.intersection(v))!=1 or set(v)-sections-{'artist_merge'}:
            raise ValueError('Specify exactly one settings section')
        section=next(iter(sections.intersection(v)))
        if 'artist_merge' in v and section!='artist_rules': raise ValueError('Invalid artist merge confirmation')
        if not self.lock.acquire(blocking=False): raise ValueError('Wait for current library operation')
        try:
            current=self.config(); out=dict(current); value=v[section]
            if section=='libraries': out[section]=self._normalize_libraries(value)
            elif section in ('lyrics','artwork','streaming'):
                if not isinstance(value,dict) or not value or set(value)-set(current[section]):
                    raise ValueError('Invalid '+section+' settings')
                merged={**current[section],**value}
                normalize={'lyrics':self._normalize_lyrics,'artwork':self._normalize_artwork,'streaming':streaming_settings}[section]
                out[section]=normalize(merged)
            else:
                if not isinstance(value,dict) or len(value)!=1 or set(value)-{'separators','protected_names','aliases'}:
                    raise ValueError('Specify exactly one artist rule field')
                out[section]=ArtistRules({**current[section],**value}).config
            return self._save_config(out,v.get('artist_merge'),update_libraries=section=='libraries',update_artists=section=='artist_rules',previous=current)
        finally:
            self.lock.release()

    def _save_config(self,out,confirmation,*,update_libraries,update_artists,previous):
        rules_changed=update_artists and out['artist_rules']!=self.artists.rules.config
        if not update_libraries and not rules_changed:
            atomic_json(self.config_file,{k:v for k,v in out.items() if k!='libraries'})
            return out
        rules=ArtistRules(out['artist_rules'])
        with self.database.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            if rules_changed:
                plan,pending=self.artists.confirm_plan(c,rules,confirmation)
                if pending:
                    c.rollback()
                    return pending
                self.artists.apply_rules(c,rules,plan)
            if update_libraries:
                self._save_libraries(c,out['libraries'])
                out['libraries']=library_repo.rows(c)
            # A libraries-only save never writes JSON. Membership and availability share one transaction.
            if not rules_changed and update_libraries and all(out[k]==read_config(self.config_file).get(k) for k in out if k!='libraries'):
                c.commit()
            else:
                self._commit_config(c,out)
        if rules_changed: self.artists.rules=rules
        if update_libraries:
            # Commit first; keep lifecycle effects ordered with other settings writes.
            enabled=[r['id'] for r in out['libraries'] if r['enabled']]
            try:
                if self.on_libraries_changed is not None:
                    self.on_libraries_changed(enabled)
            except Exception:
                logging.getLogger(__name__).exception('Library settings committed; Native playback reconciliation failed')
            try:
                self.events.publish(**{'collection.changed': {'libraries':True}})
            except Exception:
                logging.getLogger(__name__).exception('Library settings committed; collection notification failed')
            old_paths={r['path'] for r in previous['libraries']}
            return dict(out,new_library_ids=[r['id'] for r in out['libraries'] if r['enabled'] and r['path'] not in old_paths])
        return out

    def _commit_config(self, c, config):
        previous = self.config_file.read_bytes() if self.config_file.exists() else None
        atomic_json(self.config_file, {k:v for k,v in config.items() if k!='libraries'})
        try:
            c.commit()
        except BaseException:
            if previous is None:
                self.config_file.unlink()
            else:
                atomic_json(self.config_file,json.loads(previous))
            raise

    def set_artist_aliases(self, identity, aliases, confirmed_merges=None):
        if not isinstance(aliases,list) or any(not isinstance(v,str) or not v.strip() for v in aliases):
            raise ValueError('Invalid artist aliases')
        aliases=list(dict.fromkeys(v.strip() for v in aliases))
        if not self.lock.acquire(blocking=False): raise ValueError('Wait for current library operation')
        try:
            config=self.config()
            with self.database.connect() as c:
                c.execute('BEGIN IMMEDIATE')
                artist=self.artists.require_visible(c,identity)
                name=artist['name']
                current=self.artists.rules
                composer_index.refresh(c,self.artists)
                if current.canonical(name)!=name or not (artist_repo.facets(c,'all',identity) or artist_repo.facets(c,'composer',identity)):
                    raise KeyError('Artist not found')
                other={alias:target for alias,target in current.aliases.items() if target!=name}
                conflicts={name_key(alias):target for alias,target in other.items()}
                for alias in aliases:
                    key=name_key(alias)
                    if alias==name: raise ValueError('别名不能与艺术家名称相同')
                    if key in conflicts:
                        raise ValueError(f'别名 {alias} 已归属于 {conflicts[key]}')
                    if key in {name_key(target) for target in other.values()} and not any(name_key(r[0])==key for r in artist_repo.names(c)):
                        raise ValueError(f'名称 {alias} 仍是其他别名的归并目标')
                rules=ArtistRules(dict(config['artist_rules'],aliases={**other,**dict.fromkeys(aliases,name)}))
                if rules.config!=current.config:
                    plan,pending=self.artists.confirm_plan(c,rules,confirmed_merges)
                    if pending:
                        c.rollback()
                        return pending
                    self.artists.apply_rules(c,rules,plan)
                    composer_index.refresh(c,self.artists,rules)
                    config['artist_rules']=rules.config
                    self._commit_config(c,config)
                active=bool(artist_repo.facets(c,'all',identity) or artist_repo.facets(c,'composer',identity))
            self.artists.rules=rules
            return {'aliases':rules.aliases_for(name),'active':active}
        finally:
            self.lock.release()

    def get_library(self, library_id):
        r=next((r for r in self.enabled_libraries() if r['id']==library_id),None)
        if not r: raise KeyError('Unknown library')
        return r

    def path(self,t): return safe_path(self.get_library(t['library_id'])['path'],t['rel'])
