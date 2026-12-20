"""Unavailable track cleanup and transactional record merging."""
from backend.metadata import lifecycle as metadata, read as metadata_read

from backend.collections.favorites import repository as favorites_repo
from backend.collections import reference_repository as references
from backend.collections.references import transfer_track_data
from backend.library.tracks import repository as repo
from backend.library import repository as library_repo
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

    def _album_personal_state(self, c, album_id, unavailable_rows):
        snapshot=album_meta.snapshot(c,album_id)
        album_has_data=bool(snapshot['meta'] or snapshot['identifiers'] or
                            snapshot['favorite'] is not None or metadata.protect_album(c,album_id))
        return album_has_data,repo.personal_track_count(c,[row['id'] for row in unavailable_rows])

    def album_locations(self, c, album_ids, *, available_only=False):
        ids=list(dict.fromkeys(album_ids))
        result={album_id:[] for album_id in ids}
        if not ids:
            return result
        libraries={row['id']:row for row in library_repo.rows(c)}
        seen={album_id:set() for album_id in ids}
        for row in repo.album_location_rows(c,ids,available_only=available_only):
            library=libraries.get(row['library_id'])
            relative=Path(str(row['rel']).replace('\\','/')).parent.as_posix()
            if relative=='.':
                relative=''
            library_root=str(Path(library['path']).expanduser()) if library else ''
            path=str(Path(library_root)/relative) if library_root and relative else library_root or relative or str(row['rel'])
            key=(row['library_id'],path)
            if key in seen[row['album_id']]:
                continue
            seen[row['album_id']].add(key)
            result[row['album_id']].append(dict(
                library_id=row['library_id'],
                library_name=library['name'] if library else row['library_id'],
                library_root=library_root,
                relative_path=relative,
                path=path))
        for album_id in result:
            result[album_id].sort(key=lambda item:(item['library_name'].casefold(),item['path'].casefold()))
        return result

    def album_search_targets(self, q='', limit=50, offset=0):
        with self.database.connect() as c:
            c.execute('BEGIN')
            result=self.tracks.albums.album_page(c,q=q,limit=limit,offset=offset)
            locations=self.album_locations(c,[row['id'] for row in result['items']],available_only=True)
            return dict(result,items=[dict(row,locations=locations.get(row['id'],[])) for row in result['items']])

    def unavailable_tracks(self, q='', limit=50, offset=0, personal='all', album_id=None, unassigned=False):
        if personal not in ('all','personal','empty'): raise ValueError('Invalid personal data filter')
        if album_id is not None and (not isinstance(album_id,str) or not album_id): raise ValueError('Invalid album filter')
        if type(unassigned) is not bool or (album_id is not None and unassigned): raise ValueError('Invalid album filter')
        with self.database.connect() as c:
            c.execute('BEGIN')
            counts=repo.unavailable_counts(c, q, album_id, unassigned)
            total=counts['total'] if personal=='all' else counts['personal'] if personal=='personal' else counts['total']-counts['personal']
            rows=repo.unavailable_page(c, q, personal, limit, offset, album_id, unassigned)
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

    def _with_location(self, c, track):
        library_row=next((r for r in library_repo.rows(c) if r['id']==track['library_id']),None)
        track['library_name']=library_row['name'] if library_row else track['library_id']
        track['path']=str(Path(library_row['path'])/track['rel']) if library_row else ''
        return track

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
        return self._with_location(c,t)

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
                    aliases=[self._with_location(c,self.tracks.public(repo.get(c,id))) for id in alias_ids]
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
            album['has_data']=bool(album['source']['meta'] or album['source']['identifiers']
                                   or album['source']['favorite'] is not None or not album['can_remove'])
            album['can_merge']=bool(a and b and not album['remaining'] and not album['has_hidden_conflict'])
            result['album_plan']=album
        result['signature']=ident(old,new,result,references.track_data_snapshot(c,[old['id'],new['id']]),
                                  metadata.album_transfer_snapshot(c, [a,b]))
        return result

    @staticmethod
    def _album_position_conflict(source, target):
        return any(source[key] and target[key] and source[key] != target[key]
                   for key in ('disc', 'track'))

    @classmethod
    def _auto_album_target(cls, source, candidates):
        title, artist = norm(source['title'] or ''), norm(source['artist'] or '')
        if not title or not artist:
            return None
        matches = [row for row in candidates
                   if norm(row['title'] or '') == title and norm(row['artist'] or '') == artist]
        positioned = [row for row in matches
                      if row['disc'] == source['disc'] and row['track'] == source['track']]
        if len(positioned) == 1:
            return positioned[0]
        if len(matches) == 1 and not cls._album_position_conflict(source, matches[0]):
            return matches[0]
        return None

    @staticmethod
    def _album_track_display(row):
        return {key: row[key] for key in ('id', 'title', 'artist', 'disc', 'track', 'duration')}

    def _album_merge_plan(self, c, source_album, target_album, mappings=None):
        if not isinstance(source_album, str) or not source_album or not isinstance(target_album, str) or not target_album:
            raise ValueError('无效专辑')
        source_rows = repo.unavailable_album_rows(c, source_album)
        if not source_rows:
            raise ValueError('源专辑没有失效曲目')
        album_has_data,source_personal_tracks=self._album_personal_state(c,source_album,source_rows)
        if not album_has_data and not source_personal_tracks:
            raise ValueError('源专辑没有需要迁移的个人数据，请使用清理')
        target_rows = repo.available_album_rows(c, target_album)
        if not target_rows:
            raise ValueError('目标专辑没有可用曲目')
        target_personal_tracks=repo.personal_track_count(c,[row['id'] for row in target_rows])
        locations=self.album_locations(c,[source_album,target_album],available_only=False)
        target_locations=self.album_locations(c,[target_album],available_only=True).get(target_album,[])
        total_source = repo.album_member_count(c, source_album)
        available_source = repo.album_available_member_count(c, source_album)
        source_info = dict(source_rows[0])
        target_info = dict(target_rows[0])
        source_snapshot = album_meta.snapshot(c, source_album)
        target_snapshot = album_meta.snapshot(c, target_album)
        source_album_info = dict(id=source_album, album=source_info['album'], artist=source_info['albumartist'],
            source=source_info['source'], total_tracks=total_source, unavailable_tracks=len(source_rows),
            available_tracks=available_source, cover=source_info['cover'],
            meta=source_snapshot['meta'], sources=source_snapshot['sources'],
            identifiers=source_snapshot['identifiers'], favorite=source_snapshot['favorite'],
            personal_tracks=source_personal_tracks,
            hidden=metadata.protect_album(c,source_album),
            locations=locations.get(source_album,[]))
        target_album_info = dict(id=target_album, album=target_info['album'], artist=target_info['albumartist'],
            source=target_info['source'], tracks=len(target_rows), cover=target_info['cover'],
            meta=target_snapshot['meta'], sources=target_snapshot['sources'],
            identifiers=target_snapshot['identifiers'], favorite=target_snapshot['favorite'],
            personal_tracks=target_personal_tracks,hidden=metadata.protect_album(c,target_album),locations=target_locations)

        overrides = {}
        if mappings is not None:
            if not isinstance(mappings, list) or len(mappings) > len(source_rows):
                raise ValueError('无效曲目匹配')
            for item in mappings:
                if (not isinstance(item, dict) or set(item) != {'source_id', 'target_id'}
                        or not isinstance(item['source_id'], str) or not item['source_id']
                        or item['source_id'] in overrides
                        or item['target_id'] is not None and not isinstance(item['target_id'], str)):
                    raise ValueError('无效曲目匹配')
                overrides[item['source_id']] = item['target_id'] or None
        source_by_id = {row['id']: row for row in source_rows}
        target_by_id = {row['id']: row for row in target_rows}
        if set(overrides)-source_by_id.keys():
            raise ValueError('源曲目已变化，请重新预览')
        used = set()
        for target_id in overrides.values():
            if target_id is None:
                continue
            if target_id not in target_by_id or target_id in used:
                raise ValueError('目标曲目无效或重复')
            used.add(target_id)

        pairs, source_tracks, unmatched = [], [], []
        unavailable_reasons = self._unavailable_reasons(source_rows)
        available_targets = [dict(row) for row in target_rows]
        for source_row in source_rows:
            source = dict(source_row)
            if source['id'] in overrides:
                target_id = overrides[source['id']]
                target = target_by_id.get(target_id) if target_id else None
                auto = False
            else:
                candidates = [row for row in available_targets if row['id'] not in used]
                target = self._auto_album_target(source, candidates)
                target_id = target['id'] if target else None
                auto = target is not None
            if target is not None:
                if target_id in used and source['id'] not in overrides:
                    target = None
                    target_id = None
                else:
                    used.add(target_id)
            source_item = self._album_track_display(source)
            source_item.update(target_id=target_id, auto_matched=auto)
            if target is None:
                source_item.update(metadata_conflicts=[], offset_conflict=False, hidden_conflict=False, blocked_reason=None)
                source_tracks.append(source_item)
                unmatched.append(source_item)
                continue
            old = self._merge_summary(c, source['id'])
            new = self._merge_summary(c, target['id'])
            reason = unavailable_reasons[source['id']]
            blocked_reason = {
                'offline': '源音乐库暂时离线，无法安全迁移',
                'unknown': '无法确认源文件状态，无法安全迁移',
                'present': '原文件仍然存在，无法作为失效曲目迁移',
            }.get(reason)
            if blocked_reason is None:
                try:
                    self._merge_files(c, old, new)
                except (KeyError, OSError, ValueError, RuntimeError) as error:
                    blocked_reason = str(error)
            conflicts = track_meta.metadata_conflicts(old['saved_track_meta'], new['saved_track_meta'])
            hidden_conflict = False
            try:
                track_meta.transfer_values(old['saved_track_meta'], new['saved_track_meta'], 'source')
            except ValueError as error:
                hidden_conflict = '未启用' in str(error)
            pair = {
                'source': self._album_track_display(old),
                'target': self._album_track_display(new),
                'metadata_conflicts': conflicts,
                'offset_conflict': old['offset_ms'] is not None and new['offset_ms'] is not None and old['offset_ms'] != new['offset_ms'],
                'source_offset': old['offset_ms'], 'target_offset': new['offset_ms'],
                'hidden_conflict': hidden_conflict, 'blocked_reason': blocked_reason,
                'auto_matched': auto,
            }
            pairs.append(pair)
            source_item.update(metadata_conflicts=conflicts, offset_conflict=pair['offset_conflict'],
                hidden_conflict=hidden_conflict, blocked_reason=blocked_reason)
            source_tracks.append(source_item)

        transferable = [pair for pair in pairs if not pair['blocked_reason'] and not pair['hidden_conflict']]
        remaining = 0 if source_album == target_album else total_source-len(transferable)
        album_plan = None
        album_has_data = bool(source_snapshot['meta'] or source_snapshot['identifiers'] or
                              source_snapshot['favorite'] is not None or metadata.protect_album(c, source_album))
        if source_album != target_album and remaining == 0:
            album_plan = album_meta.merge_plan(c, source_album, target_album)
            album_plan['has_data'] = album_has_data
        track_ids = [pair[side]['id'] for pair in pairs for side in ('source', 'target')]
        signature = ident(source_album, target_album, mappings or [],
            [(pair['source']['id'], pair['target']['id'], pair['metadata_conflicts'],
              pair['source_offset'], pair['target_offset'], pair['blocked_reason'], pair['hidden_conflict']) for pair in pairs],
            [(row['id'], row['album_id'], row['available'], row['size'], row['mtime'], unavailable_reasons[row['id']]) for row in source_rows],
            [(row['id'], row['album_id'], row['available'], row['size'], row['mtime']) for row in target_rows],
            references.track_data_snapshot(c, track_ids), metadata.album_transfer_snapshot(c, [source_album, target_album]),
            total_source)
        return dict(kind='tracks', source=source_album_info, target=target_album_info,
            source_tracks=source_tracks, target_tracks=[self._album_track_display(dict(row)) for row in target_rows],
            pairs=pairs, unmatched=unmatched, remaining=remaining, matched=len(transferable),
            blocked=sum(bool(pair['blocked_reason'] or pair['hidden_conflict']) for pair in pairs),
            album_plan=album_plan, album_has_data=album_has_data,
            album_data_blocked=bool(album_plan and album_plan['has_hidden_conflict']),
            can_transfer=bool(transferable), signature=signature)

    def album_target_candidates(self, source_album):
        with self.database.connect() as c:
            c.execute('BEGIN')
            source_rows = repo.unavailable_album_rows(c, source_album)
            if not source_rows:
                raise ValueError('源专辑没有失效曲目')
            source = source_rows[0]
            album_has_data,source_personal_tracks=self._album_personal_state(c,source_album,source_rows)
            if not album_has_data and not source_personal_tracks:
                raise ValueError('源专辑没有需要迁移的个人数据，请使用清理')
            album_key, artist_key = norm(source['album'] or ''), norm(source['albumartist'] or '')
            candidate_ids=repo.available_album_ids_for_tracks(c,source_rows)
            candidate_ids.update(repo.available_album_ids_for_name(c,source['album'],source['albumartist']))
            groups = [dict(row) for row in repo.available_album_groups(c,candidate_ids)]
            locations=self.album_locations(c,candidate_ids,available_only=True)
            candidates = []
            for group in groups:
                target_rows = repo.available_album_rows(c, group['id'])
                used = set()
                matched = positioned = 0
                for old in source_rows:
                    available = [row for row in target_rows if row['id'] not in used]
                    target = self._auto_album_target(old, available)
                    if target is None:
                        continue
                    used.add(target['id'])
                    matched += 1
                    if old['disc'] == target['disc'] and old['track'] == target['track']:
                        positioned += 1
                artist_match = bool(artist_key and norm(group['albumartist'] or '') == artist_key)
                identity_match = bool(album_key and norm(group['album'] or '') == album_key
                                       and (not artist_key or artist_match))
                candidates.append(dict(group, matched_tracks=matched, positioned_matches=positioned,
                                        match_ratio=matched / len(source_rows), album_identity_match=identity_match,
                                        albumartist_match=artist_match,locations=locations.get(group['id'],[])))
            candidates.sort(key=lambda row: (-row['matched_tracks'], -row['positioned_matches'],
                                             -int(row['album_identity_match']), -int(row['albumartist_match']),
                                             norm(row['source'] or ''), row['id']))
            suggested = None
            def confident(row):
                return row['album_identity_match'] or (
                    row['albumartist_match'] and row['matched_tracks'] >= 2 and row['match_ratio'] >= 0.5)
            if len(candidates) == 1 and confident(candidates[0]):
                suggested = candidates[0]['id']
            elif len(candidates) > 1:
                best = (candidates[0]['matched_tracks'], candidates[0]['positioned_matches'],
                        int(candidates[0]['album_identity_match']), int(candidates[0]['albumartist_match']))
                second = (candidates[1]['matched_tracks'], candidates[1]['positioned_matches'],
                          int(candidates[1]['album_identity_match']), int(candidates[1]['albumartist_match']))
                if best > second and confident(candidates[0]):
                    suggested = candidates[0]['id']
            return {'items': candidates[:12], 'suggested_target_id': suggested}

    def album_merge_preview(self, source_album, target_album, mappings=None):
        with self.database.connect() as c:
            c.execute('BEGIN')
            return self._album_merge_plan(c, source_album, target_album, mappings)

    def merge_album_tracks(self, source_album, target_album, mappings, choices, signature,
                           album_metadata_choice=None, album_identifier_choices=None):
        if not isinstance(choices, dict):
            raise ValueError('无效曲目合并选择')
        if not self.lock.acquire(blocking=False):
            raise ValueError('音乐库正在更新，请稍后重试')
        try:
            with self.database.connect() as c:
                c.execute('BEGIN IMMEDIATE')
                plan = self._album_merge_plan(c, source_album, target_album, mappings)
                if plan['signature'] != signature:
                    raise ValueError('专辑曲目或个人资料已变化，请重新预览')
                all_pair_ids={pair['source']['id'] for pair in plan['pairs']}
                if set(choices)-all_pair_ids:
                    raise ValueError('曲目合并选择与预览不一致')
                pairs = [pair for pair in plan['pairs'] if not pair['blocked_reason'] and not pair['hidden_conflict']]
                if not pairs:
                    raise ValueError('没有可以安全迁移的匹配曲目')
                for pair in pairs:
                    source_id = pair['source']['id']
                    choice = choices.get(source_id, {})
                    if not isinstance(choice, dict):
                        raise ValueError('无效曲目合并选择')
                    if pair['metadata_conflicts'] and choice.get('metadata_choice') not in ('source', 'target'):
                        raise ValueError('请为冲突曲目选择保留的元数据')
                    if pair['offset_conflict'] and choice.get('offset_choice') not in ('source', 'target'):
                        raise ValueError('请为冲突曲目选择保留的歌词偏移')
                    if choice.get('metadata_choice') not in (None, 'source', 'target') or choice.get('offset_choice') not in (None, 'source', 'target'):
                        raise ValueError('无效曲目合并选择')
                album_plan = plan['album_plan']
                transfer_album = bool(album_plan and album_plan['has_data'] and not album_plan['has_hidden_conflict'])
                if transfer_album:
                    album_meta.merge_values(album_plan, album_metadata_choice)
                    album_meta.merge_identifiers(album_plan, album_identifier_choices)
                moved = 0
                for pair in pairs:
                    source_id, target_id = pair['source']['id'], pair['target']['id']
                    old, new = self._merge_summary(c, source_id), self._merge_summary(c, target_id)
                    self._merge_files(c, old, new)
                    choice = choices.get(source_id, {})
                    a, b = old['offset_ms'], new['offset_ms']
                    offset = a if choice.get('offset_choice') == 'source' else b if choice.get('offset_choice') == 'target' else a if a is not None else b
                    transfer_track_data(c, source_id, target_id, offset)
                    repo.preserve_added_at(c, target_id, old['added_at'])
                    repo.delete(c, source_id)
                    track_meta.transfer(c, source_id, target_id, choice.get('metadata_choice'))
                    moved += 1
                remaining = repo.album_member_count(c, source_album)
                album_transferred = False
                album_data_pending = False
                if source_album != target_album and remaining == 0 and plan['album_has_data']:
                    if transfer_album:
                        album_meta.transfer(c, source_album, target_album, album_metadata_choice, album_identifier_choices)
                        favorites_repo.transfer_album_favorites(c, {source_album: target_album})
                        album_transferred = True
                    else:
                        album_data_pending = True
            result = dict(source=source_album, target=target_album, moved_tracks=moved,
                remaining_tracks=remaining, album_data_transferred=album_transferred,
                album_data_pending=album_data_pending)
            self.events.publish(**{'collection.changed': result})
            return result
        finally:
            self.lock.release()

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

    def merge_tracks(self, id, target, offsets, offset_choice=None, metadata_choice=None, metadata_preview=None, signature=None, album_choice=None, album_metadata_choice=None, album_identifier_choices=None):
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
                    album_meta.merge_track_album(c,album,album_metadata_choice,album_identifier_choices)
                    favorites_repo.transfer_album_favorites(c,{old['album_id']:new['album_id']})
                elif album and not album['remaining']:
                    metadata.remove_albums(c, [old['album_id']])
                    favorites_repo.remove_album_data(c,[old['album_id']])
                track_meta.transfer(c,id,target,metadata_choice if metadata_preview is not None else None)
                result=self._merge_summary(c,target)
            self.events.publish(**{'collection.changed': {'source':id,'target':target}})
            return result
        finally: self.lock.release()
