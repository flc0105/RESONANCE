"""Native FLAC metadata reader. No Mutagen serialization or source writes."""
from dataclasses import dataclass
import hashlib
import io
import os
import struct
from pathlib import Path
from PIL import Image
from mutagen.flac import CueSheet
from mutagen import MutagenError

NAMES = {0:'STREAMINFO',1:'PADDING',2:'APPLICATION',3:'SEEKTABLE',4:'VORBIS COMMENT',5:'CUESHEET',6:'PICTURE'}
MAX_METADATA = 64 * 1024 * 1024
MAX_BLOCK = 0xffffff

class Conflict(ValueError):
    pass

def digest(data): return hashlib.sha256(data).hexdigest()
def stat_key(st): return (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)

def exact(f,n):
    data=f.read(n)
    if len(data)!=n: raise ValueError('FLAC metadata truncated')
    return data

@dataclass(frozen=True)
class Block:
    code:int
    data:bytes
    offset:int=0
    last:bool=False

    @property
    def length(self): return len(self.data)

@dataclass
class Snapshot:
    path:Path
    stat:os.stat_result
    blocks:list
    audio_offset:int
    token:str
    metadata_hash:str

@dataclass(frozen=True)
class MetadataBlock:
    code:int
    length:int
    data:bytes
    offset:int
    last:bool


def metadata_blocks(f, size, payload_codes=None):
    if exact(f,4)!=b'fLaC': raise ValueError('Only native FLAC (fLaC at offset 0) is supported')
    for _ in range(4096):
        offset=f.tell(); header=exact(f,4); code=header[0]&127; last=bool(header[0]&128); n=int.from_bytes(header[1:],'big')
        if code==127 or offset+4+n>MAX_METADATA or offset+4+n>size: raise ValueError('Invalid or oversized FLAC metadata')
        if payload_codes is None or code in payload_codes: data=exact(f,n)
        else: f.seek(n,os.SEEK_CUR); data=b''
        yield MetadataBlock(code,n,data,offset,last)
        if last: return
    raise ValueError('Too many FLAC metadata blocks')


def read_metadata(path, payload_codes):
    """Read selected metadata payloads and all headers; skip other payloads by seeking."""
    path=Path(path)
    with path.open('rb') as f:
        st=os.fstat(f.fileno()); blocks=list(metadata_blocks(f,st.st_size,payload_codes))
        if stat_key(os.fstat(f.fileno()))!=stat_key(st) or stat_key(path.stat())!=stat_key(st): raise Conflict('File changed while reading; reload')
    return blocks


def read(path):
    path=Path(path)
    with path.open('rb') as f:
        st=os.fstat(f.fileno()); h=hashlib.sha256(b'fLaC'); blocks=[]
        for b in metadata_blocks(f,st.st_size):
            h.update(bytes([b.code | (128 if b.last else 0)])+b.length.to_bytes(3,'big')); h.update(b.data)
            blocks.append(Block(b.code,b.data,b.offset,b.last))
        if blocks[0].code!=0 or len(blocks[0].data)!=34 or sum(b.code==0 for b in blocks)!=1: raise ValueError('Invalid STREAMINFO')
        if sum(b.code==4 for b in blocks)>1: raise ValueError('Multiple VORBIS COMMENT blocks are not supported for editing')
        offset=f.tell()
        if stat_key(os.fstat(f.fileno()))!=stat_key(st) or stat_key(path.stat())!=stat_key(st): raise Conflict('File changed while reading; reload')
    md=h.hexdigest(); token=digest(repr(stat_key(st)).encode()+bytes.fromhex(md))
    return Snapshot(path,st,blocks,offset,token,md)

def comments(data):
    f=io.BytesIO(data)
    def text(): return exact(f,int.from_bytes(exact(f,4),'little')).decode('utf-8')
    vendor=text(); count=int.from_bytes(exact(f,4),'little')
    if count>100000: raise ValueError('Too many tag rows')
    rows=[]
    for _ in range(count):
        k,sep,v=text().partition('=')
        if not sep: raise ValueError('Invalid Vorbis comment row')
        rows.append([k,v])
    if f.read(1): raise ValueError('Unexpected trailing Vorbis comment bytes')
    return vendor,rows

def tags(s):
    b=next((b for b in s.blocks if b.code==4),None)
    return comments(b.data) if b else ('',[])

def streaminfo(b):
    d=b.data; packed=int.from_bytes(d[10:18],'big'); rate=packed>>44; samples=packed&((1<<36)-1)
    return dict(min_blocksize=int.from_bytes(d[:2],'big'),max_blocksize=int.from_bytes(d[2:4],'big'),min_framesize=int.from_bytes(d[4:7],'big'),max_framesize=int.from_bytes(d[7:10],'big'),sample_rate=rate,channels=((packed>>41)&7)+1,bits_per_sample=((packed>>36)&31)+1,total_samples=samples,duration=samples/rate if rate else 0,audio_md5=d[18:34].hex())

def picture(data):
    f=io.BytesIO(data)
    def u(): return int.from_bytes(exact(f,4),'big')
    kind=u(); mime=exact(f,u()).decode('ascii'); desc=exact(f,u()).decode('utf-8'); w,h,depth,colors=(u() for _ in range(4)); image=exact(f,u())
    if f.read(1): raise ValueError('Unexpected trailing picture data')
    return dict(type=kind,mime=mime,description=desc,width=w,height=h,depth=depth,colors=colors,size=len(image),sha256=digest(image)),image

def block_summary(b,i):
    detail={}
    if b.code==0: detail=streaminfo(b)
    elif b.code==1: detail={'padding_bytes':len(b.data)}
    elif b.code==2: detail={'application_id_hex':b.data[:4].hex()}
    elif b.code==3:
        detail={'seekpoints':len(b.data)//18,'trailing_bytes':len(b.data)%18,'first_points':[{'sample':int.from_bytes(b.data[j:j+8],'big'),'offset':int.from_bytes(b.data[j+8:j+16],'big'),'samples':int.from_bytes(b.data[j+16:j+18],'big')} for j in range(0,min(len(b.data)//18,20)*18,18)]}
    elif b.code==4:
        vendor,rows=comments(b.data); detail={'vendor':vendor,'tag_count':len(rows)}
    elif b.code==5:
        try:
            cue=CueSheet(b.data)
            detail={'catalog':cue.media_catalog_number.decode('ascii','replace'),'lead_in':cue.lead_in_samples,'is_cd':cue.compact_disc,'track_count':len(cue.tracks),'tracks':[{'number':t.track_number,'sample_offset':t.start_offset,'isrc':t.isrc.decode('ascii','replace'),'type':t.type,'pre_emphasis':t.pre_emphasis,'indexes':[{'number':i.index_number,'sample_offset':i.index_offset} for i in t.indexes]} for t in cue.tracks]}
        except (MutagenError,ValueError,struct.error) as exc:
            detail={'parse_error':str(exc),'prefix_hex':b.data[:64].hex()}
    elif b.code==6:
        detail,image=picture(b.data)
        try:
            with Image.open(io.BytesIO(image)) as im:
                detail['image_width']=im.width; detail['image_height']=im.height; detail['image_format']=im.format; detail['image_mode']=im.mode
        except (OSError,ValueError,Image.DecompressionBombError): pass
    else: detail={'prefix_hex':b.data[:64].hex()}
    return dict(index=i,code=b.code,name=NAMES.get(b.code,'UNKNOWN'),offset=b.offset,length=len(b.data),last=b.last,sha256=digest(b.data),detail=detail)


def track_snapshot(library,id):
    t=library.track(id)
    if not t['available'] or t['codec']!='FLAC': raise ValueError('Select an available FLAC track')
    return t,read(library.path(t))


