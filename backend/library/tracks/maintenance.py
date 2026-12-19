"""Unavailable track cleanup and transactional record merging."""
from backend.metadata import lifecycle as metadata, read as metadata_read

from backend.collections.favorites import repository as favorites_repo
from backend.collections import reference_repository as references
from backend.collections.references import transfer_track_data
from backend.library.tracks import repository as repo
from backend.collections.listening import repository as listening_repo
from backend.media import lyric_repository
from backend.collections.playlists import repository as playlist_repo
import os, stat
from pathlib import Path
from backend.core.text import norm
from backend.core.identity import ident
from backend.library.paths import safe_path
from backend.metadata import album as album_meta, track as track_meta


class TrackMaintenance:
    def __init__(self, database, settings, tracks, artists, lock, events):
        self.database = database
        self.settings = settings
        self.tracks = tracks
        self.artists = artists
        self.lock = lock
        self.events = events

    def _unavailable_libraries(self):
        libraries={}
        for library_row in self.settings.config()['libraries']:
            try: online=Path(library_row['path']).is_dir()
            except OSError: online=None
            libraries[library_row['id']]=(library_row['path'],online)
        return libraries

    @staticmethod
    def _unavailable_reason(row, libraries):
        library_row=libraries.get(row['library_id'])
        if library_row is None: return 'removed'
        path,online=library_row
        if online is None: return 'unknown'
        if not online: return 'offline'
        try: safe_path(path,row['rel'])
        except FileNotFoundError: return 'missing'
        except (OSError,ValueError,RuntimeError): return 'unknown'
        return 'present'

    def _unavailable_reasons(self, rows):
        libraries=self._unavailable_libraries()
        reasons={r['id']:self._unavailable_reason(r,libraries) for r in rows}
        # Do not treat a library that disappeared during the check as missing files.
        current=self._unavailable_libraries()
        for row in rows:
            library_row=row['library_id']
            if library_row in libraries and libraries[library_row]!=current.get(library_row): reasons[row['id']]='unknown'
        return reasons

    def unavailable_tracks(self, q='', limit=50, offset=0, personal='all'):
        if personal not in ('all','personal','empty'): raise ValueError('Invalid personal data filter')
        with self.database.connect() as c:
            c.execute('BEGIN')
            counts=repo.unavailable_counts(c, q)
            total=counts['total'] if personal=='all' else counts['personal'] if personal=='personal' else counts['total']-counts['personal']
            rows=repo.unavailable_page(c, q, personal, limit, offset)
            items=self.tracks.public_tracks(c,rows)
        reasons=self._unavailable_reasons(rows)
        return {'items':[dict(r,has_personal_data=bool(r['has_personal_data']),unavailable_reason=reasons[r['id']]) for r in items],
                'total':total,'counts':{'all':counts['total'],'personal':counts['personal'],'empty':counts['total']-counts['personal']}}

    def _removal_plan(self,c,ids,safe_only):
        if ids is not None and (not isinstance(ids,list) or (not ids and not safe_only) or any(not isinstance(i,str) or not i for i in ids)):
            raise ValueError('Invalid track selection')
        if type(safe_only) is not bool or (ids is None and not safe_only): raise ValueError('Invalid removal scope')
        selected=set(ids) if ids is not None else None
        rows=[r for r in repo.unavailable_candidates(c) if selected is None or r['id'] in selected]
        if selected is not None and selected!={r['id'] for r in rows}: raise ValueError('曲目状态已变化，请重新选择')
        reasons=self._unavailable_reasons(rows)
        eligible=[r for r in rows if not safe_only or reasons[r['id']] in ('missing','removed')]
        protected = metadata.track_protected_ids(c, (r['id'] for r in eligible))
        selected_candidates = {r['id'] for r in eligible}
        for aid in {r['album_id'] for r in eligible if r['album_id']}:
            if metadata.protect_album(c, aid):
                members = repo.album_member_ids(c, aid)
                if members <= selected_candidates:
                    protected.update(members)
        if protected and not safe_only:
            raise ValueError('所选记录中存在受保护的元数据')
        eligible = [r for r in eligible if r['id'] not in protected]
        ids=[r['id'] for r in eligible]
        selected_ids=set(ids)
        albums=[]
        for aid in sorted({r['album_id'] for r in eligible if r['album_id']}):
            members=repo.album_member_ids(c, aid)
            if not members<=selected_ids:
                continue
            data=dict(metadata_read.album(c,aid),favorite=favorites_repo.album_favorite(c,aid))
            row=next(r for r in eligible if r['album_id']==aid)
            albums.append(dict(id=aid,album=row['album'],artist=row['albumartist'],tracks=len(members),**data))
        # Only the global cleanup includes already-orphaned album records.
        # A selected-track removal must never remove unrelated album data.
        orphan_albums=[]
        if safe_only:
            for aid in sorted(metadata.orphan_album_ids(c)|favorites_repo.orphan_album_ids(c)):
                if metadata.protect_album(c, aid):
                    continue
                orphan_albums.append(dict(id=aid, **metadata_read.album(c,aid), favorite=favorites_repo.album_favorite(c,aid)))
        signature=ident([dict(r) for r in eligible],[(i,reasons[i]) for i in ids],albums,orphan_albums,
                        references.track_data_snapshot(c,ids),
                        metadata.album_snapshot(c, [item['id'] for item in albums + orphan_albums]),safe_only)
        return {'ids':ids, 'personal':sum(r['personal'] for r in eligible),
                'albums':albums,'orphan_albums':orphan_albums,'signature':signature,'track_personal':sum(r['track_personal'] for r in eligible),
                'protected':len(rows)-len(eligible),'offline':sum(reasons[r['id']]=='offline' for r in eligible),
                'uncertain':sum(reasons[r['id']] in ('unknown','present') for r in eligible),'safe_only':safe_only}

    def removal_preview(self,ids=None):
        with self.database.connect() as c:
            c.execute('BEGIN')
            return self._removal_plan(c,ids,ids is None)

    def remove_unavailable(self,ids,safe_only=False,personal=None,signature=None):
        if not isinstance(ids,list) or (not ids and not safe_only) or type(personal) is not int: raise ValueError('Invalid removal preview')
        if not self.lock.acquire(blocking=False): raise ValueError('音乐库正在更新，请稍后重试')
        try:
            with self.database.connect() as c:
                c.execute('BEGIN IMMEDIATE')
                plan=self._removal_plan(c,ids,safe_only)
                if plan['protected'] or plan['personal']!=personal or plan['signature']!=signature: raise ValueError('曲目状态或个人数据已变化，请重新预览')
                if not plan['ids'] and not plan['orphan_albums']: raise ValueError('没有符合清理条件的记录')
                references.remove_track_data(c,plan['ids'])
                repo.delete_many(c, plan['ids'])
                album_ids=[a['id'] for a in plan['albums']+plan['orphan_albums']]
                favorites_repo.remove_album_data(c,album_ids)
                metadata.remove_albums(c, album_ids)
            result={'removed':len(plan['ids']),'albums_removed':len(plan['orphan_albums'])}
            self.events.publish(**{'collection.changed': result})
            return result
        finally: self.lock.release()

    def _merge_summary(self, c, id):
        row=repo.maintenance_track(c, id)
        if row is None: raise KeyError('Track not found')
        t=self.tracks.public(row)
        t['saved_track_meta']=metadata_read.track(c,id)
        t['track_meta']=t['saved_track_meta']
        t['favorite']=favorites_repo.is_favorite(c, id)
        t['plays']=listening_repo.count(c, id)
        t['playlists']=[dict(r) for r in playlist_repo.track_memberships(c,id)]
        offset=lyric_repository.offset_row(c, id)
        t['offset_ms']=offset[0] if offset else None
        library_row=next((r for r in self.settings.config()['libraries'] if ident(r['path'])==t['library_id']),None)
        t['library_name']=library_row['name'] if library_row else t['library_id']
        return t

    def _same_indexed_file(self, old, source_path, target):
        # A case/Unicode spelling change can leave an old path readable on
        # case-insensitive or normalization-insensitive filesystems.
        if (target['id']==old['id'] or target['available']!=1 or
                target['library_id']!=old['library_id'] or norm(target['rel'])!=norm(old['rel'])):
            return False
        try:
            p=self.settings.path(target)
            return source_path.is_file() and p.is_file() and source_path.samefile(p)
        except (KeyError,OSError,ValueError,RuntimeError):
            return False

    def _merge_files(self, c, old, target=None):
        # Merge records, not files. A readable source is protected unless the
        # selected available index identifies the same physical file.
        if old['available']!=0: raise ValueError('只能合并失效曲目')
        aliases=[]
        try: source_path=self.settings.path(old)
        except (KeyError,OSError,ValueError): pass
        else:
            if source_path.exists():
                if target is not None:
                    if not self._same_indexed_file(old,source_path,target):
                        raise ValueError('原文件仍存在，只能合并到同一文件的可用记录')
                else:
                    alias_ids=[row['id'] for row in repo.available_alias_candidates(c, old['library_id'], old['id'])
                        if self._same_indexed_file(old,source_path,row)]
                    aliases=[self.tracks.public(repo.get(c, id)) for id in alias_ids]
                    if not aliases:
                        raise ValueError('原文件仍存在，但没有对应的可用索引，请检查完整重扫的扫描日志')
        if target is not None:
            if target['id']==old['id'] or target['available']!=1: raise ValueError('请选择可用的目标曲目')
            try: p=self.settings.path(target)
            except (KeyError,OSError,ValueError): raise ValueError('目标文件不可用') from None
            if not p.is_file(): raise ValueError('目标文件不可用')
            with p.open('rb') as f:
                st=os.fstat(f.fileno())
                if not stat.S_ISREG(st.st_mode) or st.st_size==0: raise ValueError('目标文件不可用')
                if (st.st_size,st.st_mtime_ns)!=(target['size'],target['mtime']): raise ValueError('目标文件已变化，请先刷新索引')
        return aliases

    def _track_merge_plan(self,c,old,new):
        a,b=old['album_id'],new['album_id']
        result={'metadata_conflicts':track_meta.metadata_conflicts(old['saved_track_meta'],new['saved_track_meta'])}
        if a!=b:
            album=album_meta.merge_plan(c,a,b)
            album['source_id']=a;album['target_id']=b
            album['remaining']=repo.remaining_album_members(c, a, old['id'])
            album['can_remove']=not metadata.protect_album(c,a)
            album['has_data']=bool(album['source']['meta'] or album['source']['favorite'] is not None or not album['can_remove'])
            album['can_merge']=bool(a and b and not album['remaining'])
            result['album_plan']=album
        result['signature']=ident(old,new,result,references.track_data_snapshot(c,[old['id'],new['id']]),
                                  metadata.album_snapshot(c, [a,b]))
        return result

    def merge_preview(self, id, target=None):
        with self.database.connect() as c:
            c.execute('BEGIN')
            old=self._merge_summary(c,id)
            new=self._merge_summary(c,target) if target else None
            aliases=self._merge_files(c,old,new)
            result={'source':old,'target':new}
            if new is not None:
                result.update(self._track_merge_plan(c,old,new))
            if aliases: result['same_file_targets']=aliases
            return result

    def merge_tracks(self, id, target, offsets, offset_choice=None, metadata_choice=None, metadata_preview=None, signature=None, album_choice=None, album_metadata_choice=None):
        if not isinstance(target,str) or not target or target==id: raise ValueError('Invalid target track')
        if not isinstance(offsets,list) or len(offsets)!=2 or any(v is not None and type(v) is not int for v in offsets): raise ValueError('Invalid preview offsets')
        if not self.lock.acquire(blocking=False): raise ValueError('音乐库正在更新，请稍后重试')
        try:
            with self.database.connect() as c:
                c.execute('BEGIN IMMEDIATE')
                old=self._merge_summary(c,id); new=self._merge_summary(c,target)
                self._merge_files(c,old,new)
                plan=self._track_merge_plan(c,old,new)
                if plan['signature']!=signature:
                    raise ValueError('曲目或专辑资料已变化，请重新预览')
                album=plan.get('album_plan')
                merge_album=album_choice=='merge'
                if album_choice not in (None,'remove','merge') or (album_choice is not None and (not album or album['remaining'])) or (merge_album and not album['can_merge']):
                    raise ValueError('请选择有效的专辑资料处理方式')
                if album and not album['remaining'] and album['has_data'] and album_choice is None:
                    raise ValueError('请选择如何处理旧专辑资料')
                if merge_album:
                    album_meta.merge_values(album,album_metadata_choice)
                a,b=old['offset_ms'],new['offset_ms']
                if offsets!=[a,b]: raise ValueError('歌词偏移已变化，请重新预览')
                if a is not None and b is not None and a!=b:
                    if offset_choice not in ('source','target'): raise ValueError('请选择保留的歌词偏移')
                    offset=a if offset_choice=='source' else b
                else: offset=a if a is not None else b
                overlays=[old['saved_track_meta'],new['saved_track_meta']]
                if (metadata_preview is not None or any(v['meta'] for v in overlays)) and metadata_preview!=overlays:
                    raise ValueError('曲目元数据已变化，请重新预览')
                transfer_track_data(c,id,target,offset)
                repo.preserve_added_at(c, target, old['added_at'])
                repo.delete(c, id)
                if merge_album:
                    album_meta.merge_track_album(c,album,album_metadata_choice)
                    favorites_repo.transfer_album_favorites(c,{old['album_id']:new['album_id']})
                elif album and not album['remaining']:
                    metadata.remove_albums(c, [old['album_id']])
                    favorites_repo.remove_album_data(c,[old['album_id']])
                track_meta.transfer(c,id,target,metadata_choice if metadata_preview is not None else None)
                result=self._merge_summary(c,target)
            self.events.publish(**{'collection.changed': {'source':id,'target':target}})
            return result
        finally: self.lock.release()
