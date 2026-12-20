"""Track read service and metadata projection."""
import json
from pathlib import Path
from backend.library.sources import source_id
from mutagen import MutagenError
from mutagen.flac import FLAC
from backend.metadata.read import album as get_meta, tracks as get_track_meta
from backend.library.fields.values import Album, Track
from backend.library.fields.contract import ALBUM_FACTS
from backend.library.fields.projection import album_details, track_details
from backend.library.artists.rules import name_key
from backend.library.indexes.composers import service as composer_index
from backend.core.text import norm
from backend.library.tracks import repository as repo
from backend.library import repository as library_repo


class TrackService:
    def __init__(self,database,artists,settings,albums,resolve_selection):
        self.resolve_selection = resolve_selection
        self.database=database
        self.artists=artists
        self.settings=settings
        self.albums=albums

    def public(self,row, raw=False):
        d=dict(row); d.pop('search',None); d.pop('lyrics_artist',None); d.pop('index_stamp',None)
        d['lossless']=None
        t=d.pop('tags',None)
        if raw: d['tags']=json.loads(t or '[]')
        d["source_id"] = source_id(d.get("source"))
        return d


    def public_tracks(self,c,rows,raw=False):
        rows=list(rows)
        credits=self.artists.credits(c,rows)
        metadata=get_track_meta(c,rows)
        items = [dict(self.public(row,raw),track_meta=metadata[row['id']],**credits[row['id']]) for row in rows]
        if raw:
            albums = {aid: Album(get_meta(c, aid), list(repo.album_tag_rows(c, aid)))
                      for aid in {r['album_id'] for r in rows}}
            for row, item in zip(rows,items):
                track = Track(row, item['track_meta'], albums[row['album_id']],
                              self.artists.rules.protected, raw=item['tags'])
                item.update(track_details(track))
        return items


    def artist_credits(self, ids):
        if not isinstance(ids,list) or not 1<=len(ids)<=500 or any(not isinstance(t,str) or not t or len(t)>128 for t in ids):
            raise ValueError('Invalid track IDs')
        with self.database.connect() as c:
            c.execute('BEGIN')
            rows=repo.credits_rows(c,ids)
            credits=self.artists.credits(c,rows)
            return [dict(id=row['id'],album_id=row['album_id'],**credits[row['id']]) for row in rows]


    def track(self,id,raw=False):
        with self.database.connect() as c:
            c.execute('BEGIN IMMEDIATE' if raw else 'BEGIN')
            row=repo.get(c,id)
            if not row: raise KeyError('Track not found')
            result=self.public_tracks(c,[row],raw)[0]
            if raw and row['available'] and result['credits'].get('composer'):
                composer_index.refresh(c,self.artists)
                result['composer_links']=self._composer_links(c,id,result['credits'].get('composer'))
        if raw and result['codec']=='FLAC' and result['available']:
            # Read only the stored FLAC metadata; no PCM decoding or source writes.
            try:
                audio=FLAC(self.settings.path(result))
                result['audio_md5']=f'{audio.info.md5_signature:032x}'
                result['vendor']=audio.tags.vendor if audio.tags is not None else ''
            except (OSError, ValueError, KeyError, MutagenError):
                pass  # Keep the indexed information usable when the file is unavailable.
        return result


    def _composer_links(self,c,id,names):
        # Credits can name a composer whose indexed works belong to other tracks.
        # Prefer the current track's identity, then an existing visible composer page.
        canonical = [(name,self.artists.rules.canonical(name)) for name in names]
        local = {}
        for row in repo.composer_identities(c,id):
            local.setdefault(name_key(row['name']),[]).append(row)
        missing = {name_key(name) for _,name in canonical} - local.keys()
        other = {}
        if missing:
            for row in repo.visible_composer_identities(c):
                key = name_key(row['name'])
                if key in missing:
                    other.setdefault(key,[]).append(row)
        links = []
        for text,name in canonical:
            key = name_key(name)
            candidates = local.get(key) or other.get(key,[])
            match = next((row for row in candidates if row['name']==name),None)
            if match is None and len(candidates)==1:
                match = candidates[0]
            if match is not None:
                links.append({'text':text,'id':match['id']})
        return links


    @staticmethod
    def _with_locations(c,items):
        libraries={item['id']:item for item in library_repo.rows(c)}
        for item in items:
            library=libraries.get(item['library_id'])
            item['library_name']=library['name'] if library else item['library_id']
            item['path']=str(Path(library['path'])/item['rel']) if library else ''
        return items

    def related_tracks(self,id):
        with self.database.connect() as c:
            row=repo.related_identity(c,id)
            if not row: raise KeyError('Track not found')
            if not (row['artist'] or '').strip() or not (row['title'] or '').strip(): return []
            result=[dict(item) for item in repo.related(c,row,id)]
            self._with_locations(c,result)
        return result


    def tracks(self,q='',album='',artist_id='',source='',library_id='',folder=None,limit=100,offset=0,favorite=False,sort='',composer_id=''):
        with self.database.connect() as c:
            c.execute('BEGIN IMMEDIATE' if composer_id else 'BEGIN')
            if composer_id: composer_index.refresh(c,self.artists)
            if q: self.artists.register_search(c,norm(q.strip() or q),norm)
            total,rows=repo.listing(c,q,album,artist_id,source,library_id,folder,favorite,composer_id,sort,limit,offset)
            summary=self.albums.album_page(c,album_id=album)['items'] if album else []
            if album and not summary and repo.album_exists(c,album) and not repo.accessible_album_exists(c,album): raise KeyError('Album not found')
            album_metadata=get_meta(c,album) if album else None
            if album:
                record = Album(album_metadata, list(repo.album_tag_rows(c, album)))
                effective = album_details(record)
                facts = {path:record.get(path) for path in sorted(ALBUM_FACTS)}
            artist_name=self.artists.require_visible(c,artist_id)['name'] if artist_id else ''
            composer_name=self.artists.require_visible(c,composer_id)['name'] if composer_id else ''
            items=self.public_tracks(c,rows)
            if q: self._with_locations(c,items)
        result={'items':items,'total':total}
        if album:
            result['facts']=facts
            result['year']=summary[0]['year'] if summary else ''
            result['album_summary']={'count':summary[0]['count'],'duration':summary[0]['duration']} if summary else None
            result['album_meta']=album_metadata
            result['effective_album_meta']=effective
        if artist_id: result['artist_name']=artist_name
        if composer_id: result['composer_name']=composer_name
        return result


    def random_tracks(self, selection, exclude, recent, limit):
        """Bounded sample from the same available-track filters as library browsing."""
        if not isinstance(selection,dict) or set(selection)-{'q','artist_id','composer_id','source','favorite','playlist','browse_field','browse_value'}:
            raise ValueError('Invalid random selection')
        if any(not isinstance(v,str) for k,v in selection.items() if k!='favorite') or type(selection.get('favorite',False)) is not bool:
            raise ValueError('Invalid random selection')
        if ('browse_field' in selection) != ('browse_value' in selection):
            raise ValueError('Invalid browse selection')
        if type(limit) is not int or not 1<=limit<=100:
            raise ValueError('Invalid random limit')
        for ids in (exclude,recent):
            if not isinstance(ids,list) or len(ids)>201 or any(not isinstance(i,str) or not i for i in ids):
                raise ValueError('Invalid random exclusions')
        filters = dict(selection)
        condition = None
        if 'browse_field' in filters:
            condition = self.resolve_selection(filters.pop('browse_field'), filters.pop('browse_value'))
        with self.database.connect() as c:
            refresh = selection.get('composer_id') or (condition and condition.needs_refresh)
            c.execute('BEGIN IMMEDIATE' if refresh else 'BEGIN')
            if selection.get('composer_id'): composer_index.refresh(c,self.artists)
            q=selection.get('q','')
            if q: self.artists.register_search(c,norm(q.strip() or q),norm)
            members = condition.members(c, self.artists.rules.protected) if condition else None
            total,rows=repo.random_candidates(c,filters,exclude,recent,limit,members=members)
            items=self.public_tracks(c,rows)
        return {'items':items,'total':total}
