"""Track read service and metadata projection."""
import json
from mutagen import MutagenError
from mutagen.flac import FLAC
from backend.metadata.repository import get_meta
from backend.metadata import track as track_meta, effective as effective_metadata
from backend.library.indexes.composers import service as composer_index
from backend.library.search_filter import metadata_search_filter
from backend.library.tracks import repository as repo


class TrackService:
    def __init__(self,database,artists,settings,albums):
        self.database=database
        self.artists=artists
        self.settings=settings
        self.albums=albums

    def public(self,row, raw=False):
        d=dict(row); d.pop('search',None); d.pop('lyrics_artist',None); d.pop('index_stamp',None)
        t=d.pop('tags',None)
        if raw: d['tags']=json.loads(t or '[]')
        return d


    def public_tracks(self,c,rows,raw=False):
        rows=list(rows)
        credits=self.artists.credits(c,rows)
        metadata=track_meta.for_rows(c,rows,self.artists.rules.protected)
        items = [dict(self.public(row,raw),track_meta=metadata[row['id']],**credits[row['id']]) for row in rows]
        if raw:
            albums = {aid:get_meta(c,aid) for aid in {r['album_id'] for r in rows}}
            for row, item in zip(rows,items):
                item['credits'] = effective_metadata.credits(row, metadata[row['id']], albums[row['album_id']])
        return items


    def artist_credits(self, ids):
        if not isinstance(ids,list) or not 1<=len(ids)<=500 or any(not isinstance(t,str) or not t or len(t)>128 for t in ids):
            raise ValueError('Invalid track IDs')
        with self.database.connect() as c:
            c.execute('BEGIN')
            rows=repo.credits_rows(c,ids)
            credits=self.artists.credits(c,rows)
            return [dict(id=row['id'],**credits[row['id']]) for row in rows]


    def track(self,id,raw=False):
        with self.database.connect() as c:
            c.execute('BEGIN IMMEDIATE' if raw else 'BEGIN')
            row=repo.get(c,id)
            if not row: raise KeyError('Track not found')
            result=self.public_tracks(c,[row],raw)[0]
            if raw and row['available'] and result['credits']['composer']:
                composer_index.refresh(c,self.artists)
                identities={track_meta.name_key(r['name']):r['id'] for r in repo.composer_identities(c,id)}
                result['composer_links']=[{'text':name,'id':identities[track_meta.name_key(self.artists.rules.canonical(name))]} for name in result['credits']['composer'] if track_meta.name_key(self.artists.rules.canonical(name)) in identities]
        if raw and result['codec']=='FLAC' and result['available']:
            # Read only the stored FLAC metadata; no PCM decoding or source writes.
            try:
                audio=FLAC(self.settings.path(result))
                result['audio_md5']=f'{audio.info.md5_signature:032x}'
                result['vendor']=audio.tags.vendor if audio.tags is not None else ''
            except (OSError, ValueError, KeyError, MutagenError):
                pass  # Keep the indexed information usable when the file is unavailable.
        return result


    def related_tracks(self,id):
        with self.database.connect() as c:
            row=repo.related_identity(c,id)
            if not row: raise KeyError('Track not found')
            if not (row['artist'] or '').strip() or not (row['title'] or '').strip(): return []
            rows=repo.related(c,row,id)
        return [dict(x) for x in rows]


    def track_filters(self,c,q='',album='',artist_id='',source='',root='',folder=None,favorite=False,composer_id=''):
        predicate = metadata_search_filter(self.artists,c,q) if q else None
        return repo.track_filters(predicate,album,artist_id,source,root,folder,favorite,composer_id)


    def tracks(self,q='',album='',artist_id='',source='',root='',folder=None,limit=100,offset=0,favorite=False,sort='',composer_id=''):
        with self.database.connect() as c:
            c.execute('BEGIN IMMEDIATE' if composer_id else 'BEGIN')
            if composer_id: composer_index.refresh(c,self.artists)
            clauses,args=self.track_filters(c,q,album,artist_id,source,root,folder,favorite,composer_id)
            where=' AND '.join(clauses)
            total=repo.count(c,where,args)
            order=repo.track_order(sort,folder=folder is not None)
            rows=repo.page(c,where,order,args,limit,offset)
            summary=self.albums.album_page(c,'available=1 AND album_id=?',[album])['items'] if album else []
            album_metadata=get_meta(c,album) if album else None
            album_effective=effective_metadata.album(c,album,overlay=album_metadata) if album else None
            artist_name=self.artists.require(c,artist_id)['name'] if artist_id else ''
            composer_name=self.artists.require(c,composer_id)['name'] if composer_id else ''
            items=self.public_tracks(c,rows)
        result={'items':items,'total':total}
        if album:
            result['year']=summary[0]['year'] if summary else ''
            result['album_summary']={'count':summary[0]['count'],'duration':summary[0]['duration']} if summary else None
            result['album_meta']=album_metadata
            result['effective_album_meta']=album_effective
        if artist_id: result['artist_name']=artist_name
        if composer_id: result['composer_name']=composer_name
        return result


    def random_tracks(self, selection, exclude, recent, limit):
        """Bounded sample from the same available-track filters as library browsing."""
        if not isinstance(selection,dict) or set(selection)-{'q','artist_id','composer_id','source','favorite','playlist'}:
            raise ValueError('Invalid random selection')
        if any(not isinstance(v,str) for k,v in selection.items() if k!='favorite') or type(selection.get('favorite',False)) is not bool:
            raise ValueError('Invalid random selection')
        if type(limit) is not int or not 1<=limit<=100:
            raise ValueError('Invalid random limit')
        for ids in (exclude,recent):
            if not isinstance(ids,list) or len(ids)>201 or any(not isinstance(i,str) or not i for i in ids):
                raise ValueError('Invalid random exclusions')
        playlist=selection.get('playlist')
        with self.database.connect() as c:
            c.execute('BEGIN IMMEDIATE' if selection.get('composer_id') else 'BEGIN')
            if selection.get('composer_id'): composer_index.refresh(c,self.artists)
            clauses,args=self.track_filters(c,composer_id=selection.get('composer_id',''),q=selection.get('q',''),artist_id=selection.get('artist_id',''),source=selection.get('source',''),favorite=selection.get('favorite',False))
            if selection.get('favorite'): clauses.append('available=1')
            if playlist: clauses.append('EXISTS (SELECT 1 FROM playlist_items i WHERE i.playlist_id=? AND i.track_id=tracks.id)'); args.append(playlist)
            where=' AND '.join(clauses)
            if playlist and not repo.playlist_exists(c,playlist):
                raise KeyError('Playlist not found')
            total=repo.count(c,where,args)
            if exclude:
                where+=' AND id NOT IN ('+','.join('?' for _ in exclude)+')'; args+=exclude
            # Prefer tracks outside recent history; relax only if there are no fresh candidates.
            sql='SELECT tracks.* FROM tracks WHERE '+where
            order=' ORDER BY RANDOM() LIMIT ?'
            for history in (recent,recent[-20:],[]) if recent else ([],):
                rows=repo.random_page(c,sql,history,order,args,limit)
                if rows: break
            items=self.public_tracks(c,rows)
        return {'items':items,'total':total}
