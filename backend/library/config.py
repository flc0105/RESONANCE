"""Library settings, root resolution and atomic configuration changes."""
import json
from pathlib import Path
from backend.core.identity import ident
from backend.core.json_store import atomic_json
from backend.library.paths import safe_path
from backend.media.streaming import settings as streaming_settings
from backend.library.indexes.artists import ArtistRules, name_key
from backend.library.indexes import composers as composer_index


class LibrarySettings:
    def __init__(self, library, config):
        self.library = library
        self.config_file = Path(config).resolve()

    def config(self):
        cfg=json.loads(self.config_file.read_text(encoding='utf-8')) if self.config_file.exists() else {'roots':[], 'lyrics':{'sidecar':True,'directory':'','priority':'sidecar'}}
        cfg['artwork']={'priority':'embedded' if (cfg.get('artwork') or {}).get('priority')=='embedded' else 'directory'}
        cfg['streaming']=streaming_settings(cfg.get('streaming'))
        cfg['artist_rules']=ArtistRules(cfg.get('artist_rules')).config
        return cfg

    def roots(self):
        return [dict(r, id=ident(r['path']), online=Path(r['path']).is_dir()) for r in self.config().get('roots',[])]

    def set_config(self, v):
        if not isinstance(v,dict) or not isinstance(v.get('roots'),list): raise ValueError('roots must be a list')
        roots=[]; seen=set()
        for r in v['roots']:
            if not isinstance(r,dict) or not isinstance(r.get('path'),str) or not r['path'].strip(): raise ValueError('Invalid root')
            p=Path(r['path']).expanduser()
            if not p.is_absolute(): raise ValueError('Use absolute paths')
            p=str(p.resolve()); name=str(r.get('name') or Path(p).name or p).strip()
            if p in seen: continue
            if Path(p)==self.library.data or self.library.data.is_relative_to(Path(p)) or Path(p).is_relative_to(self.library.data) or self.config_file.is_relative_to(Path(p)): raise ValueError('Library and application data must be separate')
            if any(Path(p).is_relative_to(Path(q)) or Path(q).is_relative_to(Path(p)) for q in seen): raise ValueError('Music roots must not overlap')
            roots.append({'name':name,'path':p}); seen.add(p)
        l=v.get('lyrics',{}); directory=str(l.get('directory','')).strip()
        if directory:
            p=Path(directory).expanduser()
            if not p.is_absolute(): raise ValueError('Lyrics directory must be absolute')
            directory=str(p.resolve())
        artwork=v.get('artwork',self.config()['artwork'])
        if not isinstance(artwork,dict) or artwork.get('priority') not in ('directory','embedded'): raise ValueError('Invalid artwork priority')
        out={'streaming':streaming_settings(v.get('streaming',self.config()['streaming'])),'artwork':{'priority':artwork['priority']},'roots':roots,'lyrics':{'sidecar':bool(l.get('sidecar',True)), 'directory':directory,'priority':'directory' if l.get('priority')=='directory' else 'sidecar'}}
        rules=ArtistRules(v.get('artist_rules',self.config()['artist_rules']))
        out['artist_rules']=rules.config
        with self.library.lock:
            ids=[ident(r['path']) for r in roots]
            with self.library.database.connect() as c:
                c.execute('BEGIN IMMEDIATE')
                if rules.config != self.library.artists.rules.config:
                    plan, pending = self.library.artists.confirm_plan(c,rules,v.get('artist_merge'))
                    if pending:
                        c.rollback()
                        return pending
                    self.library.artists.apply_rules(c,rules,plan)
                if ids: c.execute('UPDATE tracks SET available=0 WHERE root NOT IN ('+','.join('?'*len(ids))+')',ids)
                else: c.execute('UPDATE tracks SET available=0')
                self._commit_config(c,out)
            self.library.artists.rules=rules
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
        if not self.library.lock.acquire(blocking=False): raise ValueError('Wait for current library operation')
        try:
            config=self.config()
            with self.library.database.connect() as c:
                c.execute('BEGIN IMMEDIATE')
                artist=self.library.artists.require(c,identity)
                name=artist['name']
                current=self.library.artists.rules
                composer_index.refresh(c,self.library.artists)
                if current.canonical(name)!=name or not (self.library.artists.facets(c,'all',identity) or self.library.artists.facets(c,'composer',identity)):
                    raise KeyError('Artist not found')
                other={alias:target for alias,target in current.aliases.items() if target!=name}
                conflicts={name_key(alias):target for alias,target in other.items()}
                for alias in aliases:
                    key=name_key(alias)
                    if alias==name: raise ValueError('别名不能与艺术家名称相同')
                    if key in conflicts:
                        raise ValueError(f'别名 {alias} 已归属于 {conflicts[key]}')
                    if key in {name_key(target) for target in other.values()} and not any(name_key(r[0])==key for r in c.execute('SELECT name FROM artists')):
                        raise ValueError(f'名称 {alias} 仍是其他别名的归并目标')
                rules=ArtistRules(dict(config['artist_rules'],aliases={**other,**dict.fromkeys(aliases,name)}))
                if rules.config!=current.config:
                    plan,pending=self.library.artists.confirm_plan(c,rules,confirmed_merges)
                    if pending:
                        c.rollback()
                        return pending
                    self.library.artists.apply_rules(c,rules,plan)
                    composer_index.refresh(c,self.library.artists,rules)
                    config['artist_rules']=rules.config
                    self._commit_config(c,config)
                active=bool(self.library.artists.facets(c,'all',identity) or self.library.artists.facets(c,'composer',identity))
            self.library.artists.rules=rules
            return {'aliases':rules.aliases_for(name),'active':active}
        finally:
            self.library.lock.release()

    def get_root(self, root):
        r=next((r for r in self.roots() if r['id']==root),None)
        if not r: raise KeyError('Unknown root')
        return r

    def path(self,t): return safe_path(self.get_root(t['root'])['path'],t['rel'])
