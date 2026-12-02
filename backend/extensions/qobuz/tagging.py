"""Tag and naming rules from the supplied Qobuz downloader; source audio is never edited."""
import re
import unicodedata
from pathlib import Path
from PIL import Image
from mutagen.flac import FLAC, Picture

def number(v, default=None):
    try:
        return int(str(v).split('/')[0])
    except (ValueError,TypeError):
        return default


def safe_title(title):
    return re.sub(r'[\x00-\x1f\x7f]', ' ', unicodedata.normalize('NFC',str(title)).translate(
        str.maketrans('/\\:*?"<>|','／＼：＊？＂＜＞｜'))).strip().rstrip(' .') or 'Untitled'


def track_path(disc,track,title,multi=False):
    name = f'{track:02d}-{safe_title(title)}.flac'
    return Path(f'CD{disc}',name) if multi else Path(name)


def display_title(obj):
    t=obj.get('title'); v=obj.get('version')
    if not isinstance(t,str): return None
    if not isinstance(v,str) or not v.strip(): return t
    v=v.strip()
    if t.strip()==v or t.rstrip().endswith((f'({v})',f'[{v}]',f' - {v}',f' – {v}')): return t
    return f'{t} ({v})'


def tracks(d): return (d.get('tracks') or {}).get('items') or []


def track_pos(t): return number(t.get('media_number'),1),number(t.get('track_number'))


def relative_path(d,t):
    disc,track=track_pos(t)
    return track_path(disc,track,display_title(t) or 'Untitled',number(d.get('media_count'),1)>1)


PADDING = 8192

TAG_ORDER = (
    'TITLE', 'ARTIST', 'ALBUM', 'ALBUMARTIST', 'TRACKNUMBER',
    'TRACKTOTAL', 'DISCNUMBER', 'DISCTOTAL', 'DATE', 'ALBUMRELEASEDATE',
    'RELEASETYPE', 'GENRE', 'COMPOSER', 'SONGWRITER', 'PERFORMERS',
    'LABEL', 'COPYRIGHT', 'ALBUMCOPYRIGHT', 'ISRC', 'UPC',
    'ALBUMID', 'TRACKID', 'COMMENT',
)


def picture(path):
    if not path or not Path(path).is_file(): return None
    path = Path(path)
    p = Picture()
    with Image.open(path) as im:
        p.mime = Image.MIME.get(im.format, 'application/octet-stream')
        p.width, p.height = im.size
        p.depth = {'1':1,'L':8,'P':8,'RGB':24,'RGBA':32,'CMYK':32}.get(im.mode,24)
    p.type = 3
    p.data = path.read_bytes()
    return p


def pairs(values, order):
    out = []
    for key in order:
        value = values.get(key)
        for v in value if isinstance(value,list) else [value]:
            if isinstance(v,(str,int)) and str(v).strip(): out.append((key,str(v)))
    return out


def vendor_for(flac):
    vendor = flac.tags.vendor if flac.tags is not None else ''
    return vendor if vendor.lower().startswith(('reference libflac','libflac')) else ''


def write_tags(path, entries, art=None):
    """Update tags and artwork using Mutagen; retain other original blocks and ID3."""
    f = FLAC(path)
    keep = vendor_for(f)
    if f.tags is None: f.add_tags()
    f.tags[:] = entries
    f.tags.vendor = keep
    f.clear_pictures()
    if art is not None: f.add_picture(art)
    f.save(padding=lambda _: PADDING)


def name(obj,key):
    return (obj.get(key) or {}).get('name') if isinstance(obj.get(key),dict) else None

def values(d,t):
    disc,track=track_pos(t); performers=t.get('performers')
    return dict(TITLE=display_title(t),ARTIST=name(t,'performer'),ALBUM=display_title(d),ALBUMARTIST=name(d,'artist'),
        TRACKNUMBER=track,TRACKTOTAL=sum(track_pos(x)[0]==disc for x in tracks(d)),DISCNUMBER=disc,DISCTOTAL=d.get('media_count'),
        DATE=t.get('release_date_original'),ALBUMRELEASEDATE=d.get('release_date_original'),RELEASETYPE=d.get('release_type'),
        GENRE=name(d,'genre'),COMPOSER=name(t,'composer'),PERFORMERS=performers,
        LABEL=name(d,'label'),COPYRIGHT=t.get('copyright'),ALBUMCOPYRIGHT=d.get('copyright'),ISRC=t.get('isrc'),UPC=d.get('upc'),
        ALBUMID=str(d['id']),TRACKID=t['id'],COMMENT=f"https://play.qobuz.com/album/{d['id']}")


def inspect_audio(path):
    with path.open('rb') as f:
        if f.read(4) != b'fLaC': raise ValueError('下载内容不是原生 FLAC')
    info = FLAC(path).info
    if not info.sample_rate or not info.total_samples or not info.bits_per_sample:
        raise ValueError('FLAC STREAMINFO 不完整')
    return dict(bits=info.bits_per_sample, rate=info.sample_rate, size=path.stat().st_size, duration=info.length)

def default_folder(album, selected):
    year = re.match(r'^[0-9]{4}', str(album.get('release_date_original') or ''))
    specs = {(row['bits'], row['rate']) for row in selected}
    if len(specs) == 1:
        bits, rate = specs.pop()
        spec = f'{bits}-{rate//1000}'
    else: spec = 'Mixed'
    return safe_title(f"{name(album,'artist') or 'Unknown Artist'} - {display_title(album) or 'Untitled'}" +
                      (f' ({year[0]})' if year else '') + f' [Qobuz] [FLAC {spec}]')
