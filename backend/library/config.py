"""Library settings, root resolution and atomic configuration changes."""
from backend.library.tracks import repository as tracks_repo
from backend.library.artists import repository as artist_repo
import json
from pathlib import Path
from backend.core.identity import ident
from backend.core.json_store import atomic_json
from backend.library.paths import safe_path
from backend.media.streaming import settings as streaming_settings
from backend.library.artists.rules import ArtistRules, name_key
from backend.library.indexes.composers import service as composer_index


def read_config(config_file):
    cfg=json.loads(config_file.read_text(encoding='utf-8')) if config_file.exists() else {'roots':[], 'lyrics':{'sidecar':True,'directory':'','priority':'sidecar'}}
    cfg['artwork']={'priority':'embedded' if (cfg.get('artwork') or {}).get('priority')=='embedded' else 'directory'}
    cfg['streaming']=streaming_settings(cfg.get('streaming'))
    cfg['artist_rules']=ArtistRules(cfg.get('artist_rules')).config
    return cfg

class LibrarySettings:
    def __init__(self, data, config, database, artists, lock):
        self.data = data
        self.database = database
        self.artists = artists
        self.lock = lock
        self.config_file = Path(config).resolve()

    def config(self):
        return read_config(self.config_file)

    def roots(self):
        return [dict(r, id=ident(r['path']), online=Path(r['path']).is_dir()) for r in self.config().get('roots',[])]

    def _normalize_roots(self, value):
        if not isinstance(value,list): raise ValueError('roots must be a list')
        roots=[]; seen=set()
        for r in value:
            if not isinstance(r,dict) or not isinstance(r.get('path'),str) or not r['path'].strip(): raise ValueError('Invalid root')
            p=Path(r['path']).expanduser()
            if not p.is_absolute(): raise ValueError('Use absolute paths')
            p=str(p.resolve()); name=str(r.get('name') or Path(p).name or p).strip()
            if p in seen: continue
            if Path(p)==self.data or self.data.is_relative_to(Path(p)) or Path(p).is_relative_to(self.data) or self.config_file.is_relative_to(Path(p)): raise ValueError('Library and application data must be separate')
            if any(Path(p).is_relative_to(Path(q)) or Path(q).is_relative_to(Path(p)) for q in seen): raise ValueError('Music roots must not overlap')
            roots.append({'name':name,'path':p}); seen.add(p)
        return roots

    def _normalize_lyrics(self, value):
        if not isinstance(value,dict): raise ValueError('Invalid lyrics settings')
        l=value; directory=str(l.get('directory','')).strip()
        if directory:
            p=Path(directory).expanduser()
            if not p.is_absolute(): raise ValueError('Lyrics directory must be absolute')
            directory=str(p.resolve())
        return {'sidecar':bool(l.get('sidecar',True)), 'directory':directory,'priority':'directory' if l.get('priority')=='directory' else 'sidecar'}

    def _normalize_artwork(self, value):
        if not isinstance(value,dict) or value.get('priority') not in ('directory','embedded'): raise ValueError('Invalid artwork priority')
        return {'priority':value['priority']}

    def set_config(self, v):
        if not isinstance(v,dict) or not isinstance(v.get('roots'),list): raise ValueError('roots must be a list')
        with self.lock:
            current=self.config()
            out={'roots':self._normalize_roots(v['roots']), 'lyrics':self._normalize_lyrics(v.get('lyrics',{})),
                 'artwork':self._normalize_artwork(v.get('artwork',current['artwork'])),
                 'streaming':streaming_settings(v.get('streaming',current['streaming'])),
                 'artist_rules':ArtistRules(v.get('artist_rules',current['artist_rules'])).config}
            return self._save_config(out,v.get('artist_merge'),update_roots=True,update_artists=True)

    def patch_config(self, v):
        """Update one business section against the latest committed config under the library lock."""
        sections={'roots','lyrics','artwork','streaming','artist_rules'}
        if not isinstance(v,dict) or len(sections.intersection(v))!=1 or set(v)-sections-{'artist_merge'}:
            raise ValueError('Specify exactly one settings section')
        section=next(iter(sections.intersection(v)))
        if 'artist_merge' in v and section!='artist_rules': raise ValueError('Invalid artist merge confirmation')
        if not self.lock.acquire(blocking=False): raise ValueError('Wait for current library operation')
        try:
            current=self.config(); out=dict(current); value=v[section]
            if section=='roots': out[section]=self._normalize_roots(value)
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
            return self._save_config(out,v.get('artist_merge'),update_roots=section=='roots',update_artists=section=='artist_rules')
        finally:
            self.lock.release()

    def _save_config(self,out,confirmation,*,update_roots,update_artists):
        rules_changed=update_artists and out['artist_rules']!=self.artists.rules.config
        if not update_roots and not rules_changed:
            atomic_json(self.config_file,out)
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
            if update_roots: tracks_repo.apply_configured_roots(c,[ident(r['path']) for r in out['roots']])
            self._commit_config(c,out)
        if rules_changed: self.artists.rules=rules
        return out

    def _commit_config(self, c, config):
        previous = self.config_file.read_bytes() if self.config_file.exists() else None
        atomic_json(self.config_file, config)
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
                artist=self.artists.require(c,identity)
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

    def get_root(self, root):
        r=next((r for r in self.roots() if r['id']==root),None)
        if not r: raise KeyError('Unknown root')
        return r

    def path(self,t): return safe_path(self.get_root(t['root'])['path'],t['rel'])
