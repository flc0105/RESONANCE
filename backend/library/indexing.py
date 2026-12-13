"""Read audio facts and persist track membership in the caller’s transaction."""
from mutagen import File
from backend.core.text import norm
from backend.core.identity import ident
from backend.media.audio_info import read_audio
from backend.library.sources import detect_source, SOURCE_POLICY_VERSION
from backend.media.artwork import index_stamp, select_cover


def scan_stamp(path, priority, memo=None): return f"{SOURCE_POLICY_VERSION}:{index_stamp(path,priority,memo)}"


class TrackIndexer:
    def __init__(self, library):
        self.library = library

    def cover(self, audio, p, priority=None, memo=None):
        return select_cover(audio,p,self.library.art,priority or self.library.settings.config()['artwork']['priority'],memo)

    def read_track(self, p, r, rel, st, priority=None, stamp=None, memo=None):
        priority=priority or self.library.settings.config()['artwork']['priority']
        stamp=stamp if stamp is not None else scan_stamp(p,priority)
        a=File(p)
        if a is None or not getattr(a,'info',None): raise ValueError('Unsupported audio')
        audio=read_audio(a,p,st.st_size); fields=audio.fields; get=audio.first
        artist=audio.track['artist']; title=audio.track['title']; date=audio.track['date']
        album=get('album'); aa=get('albumartist','album artist',default=artist)
        source=detect_source(fields,rel)
        release=get('musicbrainz_albumid','albumid','album_id','upc','barcode')
        # Metadata-driven grouping, no required directory naming. Missing album becomes a single.
        album_id=ident(r['id'],norm(aa),norm(album),source,release) if album else ident(r['id'],rel)
        album=album or title
        return dict(id=ident(r['id'],rel),root=r['id'],rel=rel,size=st.st_size,mtime=st.st_mtime_ns,**audio.track,album=album,albumartist=aa,cover=self.cover(a,p,priority,memo),index_stamp=stamp,album_id=album_id,source=source or 'Unknown',search=norm(' '.join([title,artist,album,aa,date,rel,source])),lyrics_artist=get('artist',default=artist),available=1)

    def index_track(self, c, track):
        """Shared library write path for scanning and explicit metadata editing."""
        # A failed track write must not leave a partially updated membership.
        if not c.in_transaction: c.execute('BEGIN')
        c.execute('SAVEPOINT index_track')
        try:
            keys=list(track)
            updates=','.join(f"{k}=excluded.{k}" for k in keys if k not in ('id','added_at'))
            c.execute(f"INSERT INTO tracks({','.join(keys)}) VALUES({','.join('?'*len(keys))}) ON CONFLICT(id) DO UPDATE SET {updates}",[track[k] for k in keys])
            self.library.artists.replace_track(c, track)
        except Exception:
            c.execute('ROLLBACK TO index_track')
            raise
        finally:
            c.execute('RELEASE index_track')
