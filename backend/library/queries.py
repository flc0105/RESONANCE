"""Library read models, projections and indexed queries."""
import json, re
from pathlib import PurePosixPath
from mutagen import MutagenError
from mutagen.flac import FLAC
from backend.core.text import norm
from backend.library.indexes.artists import ArtistRules, parse_artist_id, name_key
from backend.metadata.album import get_meta
from backend.metadata import track as track_meta, effective as effective_metadata
from backend.library.indexes import genres as genre_index, composers as composer_index


def album_year_key(raw_tags, date, rel):
    """Rank a display year without changing stored dates or album identities."""
    def year(value):
        match = re.match(r'^([0-9]{4})(?=$|[-/. T])', str(value or '').strip())
        return match[1] if match and match[1] != '0000' else ''

    fields = {}
    aliases = {'©day': 'date', 'tdrc': 'date', 'tyer': 'year', 'tdor': 'originaldate'}
    for key, value in json.loads(raw_tags or '[]'):
        key = norm(key)
        fields.setdefault(aliases.get(key, key), []).append(value)
    for rank, key in enumerate(('year', 'date', 'originaldate')):
        for value in fields.get(key, []):
            if result := year(value):
                return str(rank) + result
    if result := year(date):
        return '3' + result
    # Same closest-directory fallback as source detection; never inspect filenames.
    for part in reversed(PurePosixPath(rel).parts[:-1]):
        for result in re.findall(r'\(([0-9]{4})\)', part):
            if result != '0000':
                return '4' + result
    return None


class LibraryQueries:
    def __init__(self, library):
        self.library = library

    def public(self,row, raw=False):
        d=dict(row); d.pop('search',None); d.pop('lyrics_artist',None); d.pop('index_stamp',None)
        t=d.pop('tags',None)
        if raw: d['tags']=json.loads(t or '[]')
        return d

    def public_tracks(self,c,rows,raw=False):
        rows=list(rows)
        credits=self.library.artists.credits(c,rows)
        metadata=track_meta.for_rows(c,rows,self.library.artists.rules.protected)
        items = [dict(self.public(row,raw),track_meta=metadata[row['id']],**credits[row['id']]) for row in rows]
        if raw:
            albums = {aid:get_meta(c,aid) for aid in {r['album_id'] for r in rows}}
            for row, item in zip(rows,items):
                item['credits'] = effective_metadata.credits(row, metadata[row['id']], albums[row['album_id']])
        return items

    def artist_credits(self, ids):
        if not isinstance(ids,list) or not 1<=len(ids)<=500 or any(not isinstance(t,str) or not t or len(t)>128 for t in ids):
            raise ValueError('Invalid track IDs')
        with self.library.database.connect() as c:
            c.execute('BEGIN')
            rows=c.execute('SELECT id,artist,albumartist,tags FROM tracks WHERE id IN ('+','.join('?' for _ in ids)+')',ids).fetchall()
            credits=self.library.artists.credits(c,rows)
            return [dict(id=row['id'],**credits[row['id']]) for row in rows]

    def track(self,id,raw=False):
        with self.library.database.connect() as c:
            c.execute('BEGIN IMMEDIATE' if raw else 'BEGIN')
            row=c.execute('SELECT * FROM tracks WHERE id=?',(id,)).fetchone()
            if not row: raise KeyError('Track not found')
            result=self.public_tracks(c,[row],raw)[0]
            if raw and row['available'] and result['credits']['composer']:
                composer_index.refresh(c,self.library.artists)
                identities={track_meta.name_key(r['name']):r['id'] for r in c.execute('SELECT a.id,a.name FROM artists a JOIN track_composers m ON m.artist_id=a.id WHERE m.track_id=?',(id,))}
                result['composer_links']=[{'text':name,'id':identities[track_meta.name_key(self.library.artists.rules.canonical(name))]} for name in result['credits']['composer'] if track_meta.name_key(self.library.artists.rules.canonical(name)) in identities]
        if raw and result['codec']=='FLAC' and result['available']:
            # Read only the stored FLAC metadata; no PCM decoding or source writes.
            try:
                audio=FLAC(self.library.settings.path(result))
                result['audio_md5']=f'{audio.info.md5_signature:032x}'
                result['vendor']=audio.tags.vendor if audio.tags is not None else ''
            except (OSError, ValueError, KeyError, MutagenError):
                pass  # Keep the indexed information usable when the file is unavailable.
        return result

    # Exact stored artist/title equality; no album, source or checksum constraint.
    # The covering index keeps this lookup independent of the displayed page.
    RELATED_COUNT = """(SELECT count(*) FROM tracks other
        WHERE other.available=1 AND other.artist=tracks.artist AND other.title=tracks.title
        AND other.id<>tracks.id AND trim(tracks.artist)<>'' AND trim(tracks.title)<>'') AS related_count"""

    def related_tracks(self,id):
        with self.library.database.connect() as c:
            row=c.execute('SELECT artist,title FROM tracks WHERE id=?',(id,)).fetchone()
            if not row: raise KeyError('Track not found')
            if not (row['artist'] or '').strip() or not (row['title'] or '').strip(): return []
            rows=c.execute("""SELECT id,album_id,album,albumartist,artist,title,source,cover,codec,bits,rate,disc,track,rel
                FROM tracks WHERE available=1 AND artist=? AND title=? AND id<>?
                ORDER BY albumartist COLLATE NOCASE,album COLLATE NOCASE,album_id,disc,track,rel,id""",
                (row['artist'],row['title'],id)).fetchall()
        return [dict(x) for x in rows]

    def metadata_search_filter(self,c,q):
        self.library.artists.register_search(c,norm(q.strip() or q),norm)
        primary=self.library.artists.member_match('primary_track_artists')
        performer=self.library.artists.member_match('track_artists')
        return f"(search LIKE ? ESCAPE '\\' OR {primary} OR {performer})", '%'+norm(q).replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%'

    def track_filters(self,c,q='',album='',artist_id='',source='',root='',folder=None,favorite=False,composer_id=''):
        clauses=[] if favorite else ['available=1']; args=[]
        if favorite: clauses.append('EXISTS (SELECT 1 FROM favorites f WHERE f.track_id=tracks.id)')
        if q:
            clause,pattern=self.metadata_search_filter(c,q)
            clauses.append(clause); args.append(pattern)
        if artist_id:
            clauses.append('id IN (SELECT track_id FROM track_artists WHERE artist_id=?)'); args.append(parse_artist_id(artist_id))
        if composer_id:
            clauses.append('id IN (SELECT track_id FROM track_composers WHERE artist_id=?)'); args.append(parse_artist_id(composer_id))
        for col,val in [('album_id',album),('source',source),('root',root)]:
            if val: clauses.append(col+'=?'); args.append(val)
        if folder is not None:
            clauses.append("rel LIKE ? ESCAPE '\\'"); args.append((folder.rstrip('/')+'/').replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%' if folder else '%')
        return clauses,args

    @staticmethod
    def track_order(sort='', *, folder=False):
        """Shared stable ordering for track listings and collection exports."""
        order='rel COLLATE NOCASE' if folder else 'albumartist COLLATE NOCASE,album COLLATE NOCASE,disc,track,rel'
        sorts={'artist':'artist COLLATE NOCASE,title COLLATE NOCASE',
               'title':'title COLLATE NOCASE,artist COLLATE NOCASE',
               'plays':'(SELECT count(*) FROM play_events e WHERE e.track_id=tracks.id AND e.counted_at IS NOT NULL) DESC',
               'recent':'added_at DESC',
               'favorite_added':'(SELECT f.added FROM favorites f WHERE f.track_id=tracks.id) DESC'}
        if sort in sorts: order=sorts[sort]+','+order
        return order+',id'

    def tracks(self,q='',album='',artist_id='',source='',root='',folder=None,limit=100,offset=0,favorite=False,sort='',composer_id=''):
        with self.library.database.connect() as c:
            c.execute('BEGIN IMMEDIATE' if composer_id else 'BEGIN')
            if composer_id: composer_index.refresh(c,self.library.artists)
            clauses,args=self.track_filters(c,q,album,artist_id,source,root,folder,favorite,composer_id)
            where=' AND '.join(clauses)
            total=c.execute('SELECT count(*) FROM tracks WHERE '+where,args).fetchone()[0]
            order=self.track_order(sort,folder=folder is not None)
            rows=c.execute('SELECT tracks.*, '+self.RELATED_COUNT+' FROM tracks WHERE '+where+' ORDER BY '+order+' LIMIT ? OFFSET ?',args+[limit,offset]).fetchall()
            summary=self.album_page(c,'available=1 AND album_id=?',[album])['items'] if album else []
            album_metadata=get_meta(c,album) if album else None
            album_effective=effective_metadata.album(c,album,overlay=album_metadata) if album else None
            artist_name=self.library.artists.require(c,artist_id)['name'] if artist_id else ''
            composer_name=self.library.artists.require(c,composer_id)['name'] if composer_id else ''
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

    def genres(self, key=None, scope='albums', limit=100, offset=0, sort=''):
        if scope not in ('albums','tracks'):
            raise ValueError('Invalid genre scope')
        with self.library.database.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            genre_index.refresh(c, self.library.artists.rules.protected)
            listing = genre_index.list_genres(c)
            if key is None:
                return listing
            genre = next((g for g in listing if g['id']==key), None)
            if genre is None:
                raise KeyError('Genre not found')
            if scope == 'albums':
                result = self.album_page(c, 'available=1 AND album_id IN (SELECT album_id FROM album_genres WHERE genre_key=?)', [key], limit, offset, sort)
            else:
                where = 'available=1 AND id IN (SELECT track_id FROM track_genres WHERE genre_key=?)'
                rows = c.execute('SELECT tracks.*, '+self.RELATED_COUNT+' FROM tracks WHERE '+where+' ORDER BY '+self.track_order(sort)+' LIMIT ? OFFSET ?', (key,limit,offset)).fetchall()
                result = {'items':self.public_tracks(c,rows), 'total':genre['tracks']}
            return dict(result, genre=genre)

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
        with self.library.database.connect() as c:
            c.execute('BEGIN IMMEDIATE' if selection.get('composer_id') else 'BEGIN')
            if selection.get('composer_id'): composer_index.refresh(c,self.library.artists)
            clauses,args=self.track_filters(c,composer_id=selection.get('composer_id',''),q=selection.get('q',''),artist_id=selection.get('artist_id',''),source=selection.get('source',''),favorite=selection.get('favorite',False))
            if selection.get('favorite'): clauses.append('available=1')
            if playlist: clauses.append('EXISTS (SELECT 1 FROM playlist_items i WHERE i.playlist_id=? AND i.track_id=tracks.id)'); args.append(playlist)
            where=' AND '.join(clauses)
            if playlist and not c.execute('SELECT 1 FROM playlists WHERE id=?',(playlist,)).fetchone():
                raise KeyError('Playlist not found')
            total=c.execute('SELECT count(*) FROM tracks WHERE '+where,args).fetchone()[0]
            if exclude:
                where+=' AND id NOT IN ('+','.join('?' for _ in exclude)+')'; args+=exclude
            # Prefer tracks outside recent history; relax only if there are no fresh candidates.
            sql='SELECT tracks.* FROM tracks WHERE '+where
            order=' ORDER BY RANDOM() LIMIT ?'
            for history in (recent,recent[-20:],[]) if recent else ([],):
                rows=c.execute(sql+(' AND id NOT IN ('+','.join('?' for _ in history)+')' if history else '')+order,args+history+[limit]).fetchall()
                if rows: break
            items=self.public_tracks(c,rows)
        return {'items':items,'total':total}

    def album_years(self,c,ids):
        if not ids: return {}
        c.create_function('album_year_key',3,album_year_key,deterministic=True)
        placeholders=','.join('?'*len(ids))
        return {row['album_id']:(row['year_key'] or '')[1:] for row in c.execute(
            f"SELECT album_id,min(album_year_key(tags,date,rel)) AS year_key FROM tracks WHERE available=1 AND album_id IN ({placeholders}) GROUP BY album_id",ids)}

    def album_page(self,c,where,args,limit=None,offset=0,sort=''):
        orders={'':'albumartist COLLATE NOCASE,album COLLATE NOCASE,id','album':'album COLLATE NOCASE,albumartist COLLATE NOCASE,id',
                'recent':'added_at DESC,albumartist COLLATE NOCASE,album COLLATE NOCASE,id'}
        if sort not in orders: raise ValueError('Invalid album sort')
        total=c.execute('SELECT count(DISTINCT album_id) FROM tracks WHERE '+where,args).fetchone()[0]
        rows=c.execute('SELECT album_id AS id,album,albumartist,date,source,(SELECT a.added_at FROM albums a WHERE a.id=tracks.album_id) AS added_at,(SELECT a.first_added_at FROM albums a WHERE a.id=tracks.album_id) AS first_added_at,max(cover) AS cover,max(bits) AS bits,max(rate) AS rate,min(codec) AS codec,count(*) AS count,sum(duration) AS duration FROM tracks WHERE '+where+' GROUP BY album_id ORDER BY '+orders[sort]+(' LIMIT ? OFFSET ?' if limit is not None else ''),args+([limit,offset] if limit is not None else [])).fetchall()
        # Include all tracks of each displayed album, not just search matches.
        ids=[row['id'] for row in rows]; years={}
        credits={}
        for i in range(0,len(ids),400):
            years.update(self.album_years(c,ids[i:i+400]))
            batch=rows[i:i+400]
            representatives=c.execute('''WITH selected(album_id,albumartist) AS (VALUES '''+','.join('(?,?)' for _ in batch)+''')
                SELECT t.id,t.album_id,t.artist,t.albumartist,t.tags FROM selected s JOIN tracks t ON t.id=(
                    SELECT min(id) FROM tracks WHERE available=1 AND album_id=s.album_id AND albumartist IS s.albumartist)''',[v for row in batch for v in (row['id'],row['albumartist'])]).fetchall()
            resolved=self.library.artists.credits(c,representatives)
            credits.update((row['album_id'],resolved[row['id']]['albumartist_links']) for row in representatives)
        items=[dict(row,year=years.get(row['id'],''),albumartist_links=credits.get(row['id'],[])) for row in rows]
        return {'items':items,'total':total}

    def albums(self,q='',limit=100,offset=0,sort='',favorite=False):
        with self.library.database.connect() as c:
            c.execute('BEGIN')
            where='available=1'; args=[]
            if favorite: where+=' AND EXISTS (SELECT 1 FROM album_favorites f WHERE f.album_id=tracks.album_id)'
            if q:
                clause,pattern=self.metadata_search_filter(c,q)
                where+=' AND '+clause; args.append(pattern)
            return self.album_page(c,where,args,limit,offset,sort=sort)

    def global_search(self, q, category='all', limit=100, offset=0):
        """Search indexed, available metadata without inheriting list filters."""
        categories=('artists','albums','tracks')
        if category not in ('all',*categories): raise ValueError('Invalid search category')
        if not isinstance(q,str) or len(q)>512: raise ValueError('Invalid search query')
        if type(limit) is not int or not 1<=limit<=500 or type(offset) is not int or not 0<=offset<=2**31-1:
            raise ValueError('Invalid search pagination')
        keyword=norm(q.strip())
        wanted=categories if category=='all' else (category,)
        if not keyword:
            result={kind:{'items':[],'total':0} for kind in wanted}
        else:
            from backend.library.search import GlobalSearch
            with self.library.database.connect() as c:
                c.execute('BEGIN')
                search=GlobalSearch(self.library,c,keyword,norm)
                result={kind:search.page(kind,{'artists':6,'albums':6,'tracks':10}[kind] if category=='all' else limit,
                                         0 if category=='all' else offset) for kind in wanted}
        return result if category=='all' else result[category]

    def artist_detail(self,identity,role='artist'):
        composer=role=='composer'
        identity=parse_artist_id(identity)
        with self.library.database.connect() as c:
            c.execute('BEGIN IMMEDIATE' if composer else 'BEGIN')
            if composer: composer_index.refresh(c,self.library.artists)
            self.library.artists.require(c,identity)
            rows=self.library.artists.facets(c,'composer' if composer else 'all',identity)
            if composer:
                for row in rows: row['cover']=None
            if not rows: raise KeyError('Artist not found')
            presentation=self.library.artist_artwork.presentation(c,identity,rows[0]['artwork_key'])
            artist=self.library.artist_artwork.decorate(rows,hero=True)[0]
            artist['presentation']=presentation
            artist['aliases']=self.library.artists.rules.aliases_for(artist['name'])
            main='SELECT t.album_id FROM primary_track_artists m JOIN tracks t ON t.id=m.track_id WHERE m.artist_id=? AND t.available=1 AND t.album_id IS NOT NULL'
            guest='SELECT t.album_id FROM track_artists m JOIN tracks t ON t.id=m.track_id WHERE m.artist_id=? AND t.available=1 AND t.album_id IS NOT NULL'
            if composer:
                main='SELECT t.album_id FROM track_composers m JOIN tracks t ON t.id=m.track_id WHERE m.artist_id=? AND t.available=1 AND t.album_id IS NOT NULL'
            primary=self.album_page(c,'available=1 AND album_id IN ('+main+')',[identity])['items']
            if not composer and primary:
                release_types=dict(c.execute(
                    "SELECT album_id,json_extract(meta,'$.release_type') FROM album_meta WHERE album_id IN ("+main+')',(identity,)))
                for album in primary: album['release_type']=release_types.get(album['id'])
            appearances=[] if composer else self.album_page(c,'available=1 AND album_id IN ('+guest+') AND album_id NOT IN ('+main+')',[identity,identity])['items']
            # Detail playback and track links still use Track Artist, not discovery scope.
            membership='track_composers' if composer else 'track_artists'
            track_where=f'available=1 AND id IN (SELECT track_id FROM {membership} WHERE artist_id=?)'
            artist['count']=c.execute('SELECT count(*) FROM tracks WHERE '+track_where,(identity,)).fetchone()[0]
            where=track_where+' AND EXISTS (SELECT 1 FROM favorites f WHERE f.track_id=tracks.id)'
            favorite_count=c.execute('SELECT count(*) FROM tracks WHERE '+where,(identity,)).fetchone()[0]
            favorites=c.execute('SELECT tracks.*, '+self.RELATED_COUNT+' FROM tracks WHERE '+where+' ORDER BY (SELECT count(*) FROM play_events e WHERE e.track_id=tracks.id AND e.counted_at IS NOT NULL) DESC,albumartist COLLATE NOCASE,album COLLATE NOCASE,disc,track,rel,id LIMIT 6',(identity,)).fetchall()
            return dict(artist=artist,primary=primary,appearances=appearances,favorites=self.public_tracks(c,favorites),favorite_count=favorite_count)

    def facets(self,field,scope='primary',q='',pinned=False,sort=''):
        assert field in ('artist','composer','source')
        if field=='artist' and scope not in ('primary','all'):
            raise ValueError('Invalid artist scope')
        with self.library.database.connect() as c:
            if field in ('artist','composer'):
                if field=='composer':
                    c.execute('BEGIN IMMEDIATE')
                    composer_index.refresh(c,self.library.artists)
                    scope='composer'
                rows=self.library.artists.facets(c,scope,pinned=pinned,sort=sort)
                if field=='composer':
                    for row in rows: row['cover']=None
                if q:
                    normalize=name_key if field=='composer' else norm
                    _,rank=self.library.artists.rules.search_rankers(normalize(q.strip() or q),normalize)
                    rows=[row for row in rows if rank(row['name'])<ArtistRules.NO_MATCH]
                return self.library.artist_artwork.decorate(rows)
            return [dict(x) for x in c.execute('SELECT source AS name,count(*) AS count,max(cover) AS cover FROM tracks WHERE available=1 GROUP BY source ORDER BY source COLLATE NOCASE')]

    def stats(self):
        with self.library.database.connect() as c:
            c.execute('BEGIN')
            d=dict(c.execute('SELECT count(*) AS tracks,(SELECT count(*) FROM albums WHERE added_at IS NOT NULL) AS albums,sum(duration) AS duration FROM tracks WHERE available=1').fetchone())
            d['artists']=self.library.artists.count(c)
            d['created_at']=c.execute('SELECT created_at FROM library WHERE id=1').fetchone()[0]
        return dict(d,roots=self.library.settings.roots())
