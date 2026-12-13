"""Unavailable track cleanup and transactional record merging."""

from backend.collections.favorites import repository as favorites_repo
from backend.collections.references import PersonalReferences
from backend.library.tracks.repository import RELATED_COUNT
from backend.collections.playlists import repository as playlist_repo
import os, stat
from pathlib import Path
from backend.core.text import norm
from backend.core.identity import ident
from backend.library.paths import safe_path
from backend.metadata import album as album_meta, track as track_meta


class TrackMaintenance:
    def __init__(self, library):
        self.library = library

    def _unavailable_roots(self):
        roots={}
        for root in self.library.settings.config()['roots']:
            try: online=Path(root['path']).is_dir()
            except OSError: online=None
            roots[ident(root['path'])]=(root['path'],online)
        return roots

    @staticmethod
    def _unavailable_reason(row, roots):
        root=roots.get(row['root'])
        if root is None: return 'removed'
        path,online=root
        if online is None: return 'unknown'
        if not online: return 'offline'
        try: safe_path(path,row['rel'])
        except FileNotFoundError: return 'missing'
        except (OSError,ValueError,RuntimeError): return 'unknown'
        return 'present'

    def _unavailable_reasons(self, rows):
        roots=self._unavailable_roots()
        reasons={r['id']:self._unavailable_reason(r,roots) for r in rows}
        # Do not treat a root that disappeared during the check as missing files.
        current=self._unavailable_roots()
        for row in rows:
            root=row['root']
            if root in roots and roots[root]!=current.get(root): reasons[row['id']]='unknown'
        return reasons

    def unavailable_tracks(self, q='', limit=50, offset=0, personal='all'):
        if personal not in ('all','personal','empty'): raise ValueError('Invalid personal data filter')
        present='tracks.id IN ('+PersonalReferences.unavailable_personal_ids_sql()+')'
        where='available=0'; args=[]
        if q:
            where+=" AND instr(search,?)>0"; args.append(norm(q))
        with self.library.database.connect() as c:
            c.execute('BEGIN')
            counts=c.execute('SELECT count(*) AS total, coalesce(sum('+present+'),0) AS personal FROM tracks WHERE '+where,args).fetchone()
            if personal!='all': where+=' AND '+('NOT ' if personal=='empty' else '')+'('+present+')'
            total=counts['total'] if personal=='all' else counts['personal'] if personal=='personal' else counts['total']-counts['personal']
            rows=c.execute('SELECT tracks.*, '+RELATED_COUNT+', ('+present+') AS has_personal_data FROM tracks WHERE '+where+
                           ' ORDER BY albumartist COLLATE NOCASE,album COLLATE NOCASE,disc,track,rel,id LIMIT ? OFFSET ?',args+[limit,offset]).fetchall()
            items=self.library.tracks.public_tracks(c,rows)
        reasons=self._unavailable_reasons(rows)
        return {'items':[dict(r,has_personal_data=bool(r['has_personal_data']),unavailable_reason=reasons[r['id']]) for r in items],
                'total':total,'counts':{'all':counts['total'],'personal':counts['personal'],'empty':counts['total']-counts['personal']}}

    def _removal_plan(self,c,ids,safe_only):
        if ids is not None and (not isinstance(ids,list) or not ids or any(not isinstance(i,str) or not i for i in ids)):
            raise ValueError('Invalid track selection')
        if type(safe_only) is not bool or (ids is None and not safe_only): raise ValueError('Invalid removal scope')
        selected=set(ids) if ids is not None else None
        present='tracks.id IN ('+PersonalReferences.unavailable_personal_ids_sql()+')'
        track_present='tracks.id IN ('+PersonalReferences.personal_track_ids_sql()+')'
        rows=[r for r in c.execute('SELECT id,root,rel,album_id,album,albumartist,size,mtime,('+present+') AS personal,('+track_present+') AS track_personal FROM tracks WHERE available=0 ORDER BY id') if selected is None or r['id'] in selected]
        if selected is not None and selected!={r['id'] for r in rows}: raise ValueError('曲目状态已变化，请重新选择')
        reasons=self._unavailable_reasons(rows)
        eligible=[r for r in rows if not safe_only or reasons[r['id']] in ('missing','removed')]
        ids=[r['id'] for r in eligible]
        selected_ids=set(ids)
        albums=[]
        for aid in sorted({r['album_id'] for r in eligible if r['album_id']}):
            members={r[0] for r in c.execute('SELECT id FROM tracks WHERE album_id=?',(aid,))}
            if not members<=selected_ids:
                continue
            data=album_meta.snapshot(c,aid)
            row=next(r for r in eligible if r['album_id']==aid)
            albums.append(dict(id=aid,album=row['album'],artist=row['albumartist'],tracks=len(members),**data))
        signature=ident([dict(r) for r in eligible],[(i,reasons[i]) for i in ids],albums,
                        PersonalReferences.track_data_snapshot(c,ids),safe_only)
        return {'ids':ids, 'personal':sum(r['personal'] for r in eligible),
                'albums':albums,'signature':signature,'track_personal':sum(r['track_personal'] for r in eligible),
                'protected':len(rows)-len(eligible),'offline':sum(reasons[r['id']]=='offline' for r in eligible),
                'uncertain':sum(reasons[r['id']] in ('unknown','present') for r in eligible),'safe_only':safe_only}

    def removal_preview(self,ids=None):
        with self.library.database.connect() as c:
            c.execute('BEGIN')
            return self._removal_plan(c,ids,ids is None)

    def remove_unavailable(self,ids,safe_only=False,personal=None,signature=None):
        if not isinstance(ids,list) or not ids or type(personal) is not int: raise ValueError('Invalid removal preview')
        if not self.library.lock.acquire(blocking=False): raise ValueError('音乐库正在更新，请稍后重试')
        try:
            with self.library.database.connect() as c:
                c.execute('BEGIN IMMEDIATE')
                plan=self._removal_plan(c,ids,safe_only)
                if plan['protected'] or plan['personal']!=personal or plan['signature']!=signature: raise ValueError('曲目状态或个人数据已变化，请重新预览')
                PersonalReferences.remove_track_data(c,plan['ids'])
                c.executemany('DELETE FROM tracks WHERE id=?',((id,) for id in plan['ids']))
                album_ids=[a['id'] for a in plan['albums']]
                favorites_repo.remove_album_data(c,album_ids)
                c.executemany('DELETE FROM album_meta WHERE album_id=?',((aid,) for aid in album_ids))
            self.library.events.publish(**{'collection.changed': {'removed':len(plan['ids'])}})
            return {'removed':len(plan['ids'])}
        finally: self.library.lock.release()

    def _merge_summary(self, c, id):
        row=c.execute('SELECT * FROM tracks WHERE id=?',(id,)).fetchone()
        if row is None: raise KeyError('Track not found')
        t=self.library.tracks.public(row)
        t['saved_track_meta']=track_meta.saved(c,id)
        t['track_meta']=track_meta.effective(row,t['saved_track_meta'],self.library.artists.rules.protected)
        t['favorite']=bool(c.execute('SELECT 1 FROM favorites WHERE track_id=?',(id,)).fetchone())
        t['plays']=c.execute('SELECT count(*) FROM play_events WHERE track_id=? AND counted_at IS NOT NULL',(id,)).fetchone()[0]
        t['playlists']=[dict(r) for r in playlist_repo.track_memberships(c,id)]
        offset=c.execute('SELECT offset_ms FROM lyric_offsets WHERE track_id=?',(id,)).fetchone()
        t['offset_ms']=offset[0] if offset else None
        root=next((r for r in self.library.settings.config()['roots'] if ident(r['path'])==t['root']),None)
        t['root_name']=root['name'] if root else t['root']
        return t

    def _same_indexed_file(self, old, source_path, target):
        # A case/Unicode spelling change can leave an old path readable on
        # case-insensitive or normalization-insensitive filesystems.
        if (target['id']==old['id'] or target['available']!=1 or
                target['root']!=old['root'] or norm(target['rel'])!=norm(old['rel'])):
            return False
        try:
            p=self.library.settings.path(target)
            return source_path.is_file() and p.is_file() and source_path.samefile(p)
        except (KeyError,OSError,ValueError,RuntimeError):
            return False

    def _merge_files(self, c, old, target=None):
        # Merge records, not files. A readable source is protected unless the
        # selected available index identifies the same physical file.
        if old['available']!=0: raise ValueError('只能合并失效曲目')
        aliases=[]
        try: source_path=self.library.settings.path(old)
        except (KeyError,OSError,ValueError): pass
        else:
            if source_path.exists():
                if target is not None:
                    if not self._same_indexed_file(old,source_path,target):
                        raise ValueError('原文件仍存在，只能合并到同一文件的可用记录')
                else:
                    alias_ids=[row['id'] for row in c.execute(
                        'SELECT id,root,rel,available FROM tracks WHERE root=? AND available=1 AND id<>?',(old['root'],old['id']))
                        if self._same_indexed_file(old,source_path,row)]
                    aliases=[self.library.tracks.public(c.execute('SELECT * FROM tracks WHERE id=?',(id,)).fetchone()) for id in alias_ids]
                    if not aliases:
                        raise ValueError('原文件仍存在，但没有对应的可用索引，请检查完整重扫的扫描日志')
        if target is not None:
            if target['id']==old['id'] or target['available']!=1: raise ValueError('请选择可用的目标曲目')
            try: p=self.library.settings.path(target)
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
            album['remaining']=c.execute('SELECT count(*) FROM tracks WHERE album_id=? AND id<>?',(a,old['id'])).fetchone()[0]
            album['has_data']=bool(album['source']['meta'] or album['source']['favorite'] is not None)
            album['can_merge']=bool(a and b and not album['remaining'])
            result['album_plan']=album
        result['signature']=ident(old,new,result,PersonalReferences.track_data_snapshot(c,[old['id'],new['id']]))
        return result

    def merge_preview(self, id, target=None):
        with self.library.database.connect() as c:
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
        if not self.library.lock.acquire(blocking=False): raise ValueError('音乐库正在更新，请稍后重试')
        try:
            with self.library.database.connect() as c:
                c.execute('BEGIN IMMEDIATE')
                old=self._merge_summary(c,id); new=self._merge_summary(c,target)
                self._merge_files(c,old,new)
                plan=self._track_merge_plan(c,old,new)
                if plan['signature']!=signature:
                    raise ValueError('曲目或专辑资料已变化，请重新预览')
                album=plan.get('album_plan')
                merge_album=album_choice=='merge'
                if album_choice not in (None,'keep','merge') or (merge_album and (not album or not album['can_merge'])):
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
                PersonalReferences.transfer_track_data(c,id,target,offset)
                c.execute('UPDATE tracks SET added_at=min(added_at,?) WHERE id=?',(old['added_at'],target))
                c.execute('DELETE FROM tracks WHERE id=?',(id,))
                if merge_album:
                    album_meta.merge_track_album(c,album,album_metadata_choice)
                    favorites_repo.transfer_album_favorites(c,{old['album_id']:new['album_id']})
                elif album and not album['remaining'] and not album['has_data']:
                    # No standard album data to retain after the last record is merged.
                    c.execute('DELETE FROM album_meta WHERE album_id=?',(old['album_id'],))
                track_meta.transfer(c,id,target,metadata_choice if metadata_preview is not None else None)
                result=self._merge_summary(c,target)
            self.library.events.publish(**{'collection.changed': {'source':id,'target':target}})
            return result
        finally: self.library.lock.release()
