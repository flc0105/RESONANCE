"""Library record cleanup and unreferenced media maintenance."""
from contextlib import contextmanager
import hashlib
import os
import re
import shutil
from pathlib import Path
from backend.core.identity import ident
from backend.core.text import norm
from backend.library.artists import repository as artist_repo
from backend.library.artists.rules import name_key, parse_artist_id
from backend.library.indexes.composers import service as composer_index
from backend.library.tracks import repository as tracks_repo
from backend.collections import reference_repository as references
from backend.library.fields.values import Track
from backend.metadata import read
from backend.metadata import album as album_meta, lifecycle as metadata


class LibraryMaintenance:
    def __init__(self,database,artists,artwork,cover_dir,waveforms,lock,events,track_maintenance):
        self.database=database
        self.artists=artists
        self.artwork=artwork
        self.cover_dir=cover_dir
        self.waveforms=waveforms
        self.lock=lock
        self.events=events
        self.track_maintenance=track_maintenance

    @contextmanager
    def _exclusive(self):
        if not self.lock.acquire(blocking=False):
            raise ValueError('音乐库正在更新，请稍后重试')
        try:
            with self.database.connect() as c:
                c.execute('BEGIN IMMEDIATE')
                yield c
        finally:
            self.lock.release()

    def _people(self,c):
        composer_index.refresh(c,self.artists)
        rules=self.artists.rules
        aliases={name_key(n) for n in (*rules.aliases,*rules.aliases.values())}
        # Composer discovery indexes available tracks only. Offline/invalid records
        # still protect any matching saved identity, even with ambiguous spellings.
        offline=set()
        cursor=tracks_repo.unavailable_composer_rows(c)
        while rows:=cursor.fetchmany(500):
            saved = read.tracks(c, rows)
            for row in rows:
                track = Track(row, saved[row['id']], protected=rules.protected)
                for name in track.get('track.effective.composer') or ():
                    offline.update((name_key(name),name_key(rules.canonical(name))))
        result=[]
        for row in artist_repo.orphan_identities(c):
            item=dict(row)
            key=name_key(item['name'])
            item['protected_reason']='alias' if key in aliases else 'track' if key in offline else None
            item['personal']=bool(item['pinned'] or item['composer_pinned'] or item['artwork_key'] or item['has_presentation'])
            result.append(item)
        return result

    def _public_people(self,rows):
        items=[]
        for row in rows:
            item={key:row[key] for key in ('id','name','pinned','composer_pinned','has_presentation','personal','protected_reason','artwork_key')}
            items.append(item)
        return self.artwork.decorate(items)

    def people(self,q='',filter='all',limit=100,offset=0):
        if filter not in ('all','clean','personal','protected'):
            raise ValueError('无效人物筛选')
        with self._exclusive() as c:
            rows=[r for r in self._people(c) if norm(q) in norm(r['name'])]
            groups={
                'all':rows,
                'clean':[r for r in rows if not r['personal'] and not r['protected_reason']],
                'personal':[r for r in rows if r['personal'] and not r['protected_reason']],
                'protected':[r for r in rows if r['protected_reason']],
            }
            selected=groups[filter]
            return dict(items=self._public_people(selected[offset:offset+limit]),total=len(selected),counts={k:len(v) for k,v in groups.items()})

    def _people_plan(self,c,ids):
        rows=self._people(c)
        if ids is None:
            selected=[r for r in rows if not r['personal'] and not r['protected_reason']]
        else:
            if not isinstance(ids,list) or not ids:
                raise ValueError('请选择人物')
            wanted={parse_artist_id(i) for i in ids}
            selected=[r for r in rows if r['id'] in wanted and not r['protected_reason']]
            if wanted!={r['id'] for r in selected}:
                raise ValueError('人物关联已变化，请重新选择')
        return dict(ids=[r['id'] for r in selected],items=self._public_people(selected),signature=ident(selected))

    def people_preview(self,ids=None):
        with self._exclusive() as c:
            return self._people_plan(c,ids)

    def remove_people(self,ids,signature):
        if not isinstance(ids,list) or not ids:
            raise ValueError('请选择人物')
        with self._exclusive() as c:
            plan=self._people_plan(c,ids)
            if signature!=plan['signature']:
                raise ValueError('人物资料已变化，请重新预览')
            artist_repo.remove_identities(c,plan['ids'])
        self.events.publish(**{'collection.changed':{'people_removed':len(plan['ids'])}})
        # Files are handled only after the identity transaction commits.
        # They may also be reclaimed from the cache tab if this cleanup fails.
        warning=None
        try:
            self.artwork.prune()
        except (OSError,ValueError) as e:
            warning=str(e)
        return dict(removed=len(plan['ids']),warning=warning)

    @staticmethod
    def _album_saved_state(c, album_id, personal_ids=None):
        snapshot=album_meta.snapshot(c,album_id)
        hidden=metadata.protect_album(c,album_id)
        has_data = (album_id in personal_ids if personal_ids is not None
                    else references.album_has_personal_data(c, album_id))
        return dict(metadata_count=len(snapshot['meta']),
            favorite=snapshot['favorite'] is not None,hidden=hidden,has_data=has_data)

    def albums(self,q='',personal='all',limit=100,offset=0):
        if personal not in ('all','personal','empty'):
            raise ValueError('无效个人数据筛选')
        with self._exclusive() as c:
            rows=tracks_repo.unavailable_album_groups(c,q).fetchall()
            album_ids=[row['album_id'] for row in rows]
            locations=self.track_maintenance.album_locations(c,album_ids,available_only=False)
            personal_album_ids=references.album_personal_ids(c,album_ids)
            items=[]
            for row in rows:
                item=dict(id=row['album_id'],album=row['album'] or '',
                    artist=row['albumartist'] or '',source=row['source'] or '',cover=row['cover'] or '',
                    total_tracks=row['total_tracks'],unavailable_tracks=row['unavailable_tracks'],
                    available_tracks=row['available_tracks'],filtered_unavailable_tracks=row['filtered_unavailable_tracks'],
                    personal_tracks=row['personal_tracks'],locations=locations.get(row['album_id'],[]))
                item.update(self._album_saved_state(c,item['id'],personal_album_ids))
                item['has_personal_data']=bool(item['has_data'] or item['personal_tracks'])
                items.append(item)
            items.sort(key=lambda row:(norm(row['artist']),norm(row['album']),row['id']))
            counts={'all':len(items),
                    'personal':sum(item['has_personal_data'] for item in items),
                    'empty':sum(not item['has_personal_data'] for item in items)}
            selected=items if personal=='all' else (
                [item for item in items if item['has_personal_data']] if personal=='personal' else
                [item for item in items if not item['has_personal_data']])
            unassigned_counts=tracks_repo.unavailable_counts(c,q,unassigned=True)
            unassigned_total=(unassigned_counts['total'] if personal=='all' else
                              unassigned_counts['personal'] if personal=='personal' else
                              unassigned_counts['total']-unassigned_counts['personal'])
            return dict(items=selected[offset:offset+limit],total=len(selected),counts=counts,
                unassigned={'total':unassigned_total,'counts':{
                    'all':unassigned_counts['total'],'personal':unassigned_counts['personal'],
                    'empty':unassigned_counts['total']-unassigned_counts['personal']}})

    def album_tracks(self,album_id,q='',personal='all',limit=100,offset=0):
        return self.track_maintenance.unavailable_tracks(q,limit,offset,personal,album_id=album_id)

    def unassigned_tracks(self,q='',personal='all',limit=100,offset=0):
        return self.track_maintenance.unavailable_tracks(q,limit,offset,personal,unassigned=True)

    def album_target_candidates(self,old):
        return self.track_maintenance.album_target_candidates(old)

    def album_search_targets(self,q='',limit=50,offset=0):
        return self.track_maintenance.album_search_targets(q,limit,offset)

    def album_transfer_preview(self,old,target,mappings=None):
        return self.track_maintenance.album_merge_preview(old,target,mappings)

    def transfer_album_data(self,old,target,signature,metadata_choice=None,
                            mappings=None,choices=None):
        return self.track_maintenance.merge_album_tracks(old,target,mappings,choices or {},signature,
            metadata_choice)

    @staticmethod
    def _cache_files(root,extension,referenced):
        if root.is_symlink() or root.parent.is_symlink():
            raise ValueError('缓存目录不可用')
        if not root.exists():
            return []
        pattern=re.compile(r'[0-9a-f]{64}\.'+extension)
        return [p for p in root.iterdir() if pattern.fullmatch(p.name) and not p.is_symlink() and p.is_file() and p.stem not in referenced]

    def _cache_paths(self,c):
        references=list(tracks_repo.media_references(c))
        return {
            'artwork':self.artwork.orphan_directories(c),
            'cover':self._cache_files(self.cover_dir,'jpg',{r['cover'] for r in references}),
            'waveform':self._cache_files(self.waveforms.root,'json',{hashlib.sha256(r['id'].encode()).hexdigest() for r in references}),
        }

    @staticmethod
    def _size(paths):
        count=size=0
        for path in paths:
            if path.is_symlink():
                continue
            files=(path,) if path.is_file() else (Path(p)/f for p,dirs,names in os.walk(path,followlinks=False) for f in names)
            for file in files:
                if not file.is_symlink() and file.is_file():
                    count+=1
                    size+=file.stat().st_size
        return dict(count=count,bytes=size)

    def cache_status(self):
        with self._exclusive() as c:
            return {key:self._size(paths) for key,paths in self._cache_paths(c).items()}

    def clean_cache(self,categories):
        if not isinstance(categories,list) or not categories or any(k not in ('artwork','cover','waveform') for k in categories):
            raise ValueError('请选择缓存类型')
        wave_locked='waveform' in categories
        if wave_locked and not self.waveforms.lock.acquire(blocking=False):
            raise ValueError('波形正在生成，请稍后重试')
        try:
            with self._exclusive() as c:
                groups=self._cache_paths(c)
                removed={};errors=[]
                for key in dict.fromkeys(categories):
                    paths=groups[key]
                    before=self._size(paths)
                    for path in paths:
                        try:
                            if path.is_symlink(): continue
                            if key=='artwork': shutil.rmtree(path)
                            else: path.unlink(missing_ok=True)
                        except OSError:
                            errors.append(key)
                    after=self._size(paths)
                    removed[key]={k:before[k]-after[k] for k in before}
                return dict(removed=removed,errors=sorted(set(errors)),remaining={key:self._size(paths) for key,paths in groups.items()})
        finally:
            if wave_locked: self.waveforms.lock.release()
