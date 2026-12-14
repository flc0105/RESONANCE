"""Read-only audio facts shared by the indexer and file-based tools."""
import json
import re
import unicodedata
from dataclasses import dataclass
from typing import TypedDict
from mutagen.flac import FLAC
from backend.media.audio_formats import probe_audio
import subprocess


def _tag_key(value):
    return unicodedata.normalize('NFC', str(value)).casefold()


def tag_fields(pairs, *, canonical=False):
    """Group original tag values without dropping duplicates or changing values."""
    fields = {}
    for key, value in pairs:
        key = _tag_key(key) if canonical else key.casefold()
        fields.setdefault(key, []).append(value)
    return fields


def row_tag_fields(row, *, canonical=False):
    return tag_fields(json.loads(row['tags'] or '[]'), canonical=canonical)

def number(s):
    m = re.match(r'\s*(\d+)', str(s or ''))
    return int(m.group(1)) if m else 0


class TrackFields(TypedDict):
    title: str
    artist: str
    date: str
    disc: int
    track: int
    duration: float
    codec: str
    bits: int
    rate: int
    channels: int
    bitrate: int
    tags: str


@dataclass
class AudioInfo:
    fields: dict[str, list[str]]
    track: TrackFields

    def first(self, *keys, default=''):
        return first_value(self.fields, *keys, default=default)


def first_value(fields, *keys, default=''):
    return next((fields[k][0] for k in keys if fields.get(k) and fields[k][0]), default)


def read_audio(a, p, size):
    """Project loaded audio into standard track fields and preserve original tags."""
    tags=a.tags or []; raw=[]; fields={}
    if isinstance(a,FLAC):
        raw = [[k, str(v)] for k, v in tags]
        fields = tag_fields(raw, canonical=True)
    else:
        aliases={'©nam':'title','©ART':'artist','aART':'albumartist','©alb':'album','©day':'date','trkn':'tracknumber','disk':'discnumber','TIT2':'title','TPE1':'artist','TPE2':'albumartist','TALB':'album','TDRC':'date','TRCK':'tracknumber','TPOS':'discnumber','COMM':'comment','©cmt':'comment'}
        if hasattr(tags,'items'):
            for k,v in tags.items():
                if k=='covr' or str(k).startswith('APIC'): continue
                values=getattr(v,'text',v); values=values if isinstance(values,list) else [values]
                for val in values:
                    if isinstance(val,bytes): continue
                    val='/'.join(map(str,val)) if isinstance(val,tuple) else str(val)
                    raw.append([str(k),val]); fields.setdefault(_tag_key(aliases.get(k,k)),[]).append(val)
    info=a.info; bits=int(getattr(info,'bits_per_sample',0) or 0); rate=int(getattr(info,'sample_rate',0) or 0)
    # Mutagen's actual FLAC parser identifies the stream even without FFprobe.
    # No extension- or tag-name-based codec inference.
    codec='FLAC' if isinstance(a, FLAC) else ''
    try:
        spec=None if isinstance(a, FLAC) else probe_audio(p)
        if spec:
            codec,bits,rate=spec['codec'],spec['bits'],spec['rate']
    except (OSError, ValueError, KeyError, IndexError, subprocess.SubprocessError):
        spec=None
    duration=float(getattr(info,'length',0) or 0); bitrate=int(getattr(info,'bitrate',0) or (size*8/duration if duration else 0))
    def get(*keys, default=''):
        return first_value(fields, *keys, default=default)
    return AudioInfo(fields, dict(title=get('title',default=p.stem),
                     artist=' / '.join(fields.get('artist', [])) or 'Unknown Artist',
                     date=get('date','year','originaldate'),disc=number(get('discnumber','disc')),
                     track=number(get('tracknumber','track')),duration=duration,codec=codec,bits=bits,
                     rate=rate,channels=spec['channels'] if spec else int(getattr(info,'channels',0) or 0),bitrate=spec['bitrate'] if spec else bitrate,
                     tags=json.dumps(raw,ensure_ascii=False)))
