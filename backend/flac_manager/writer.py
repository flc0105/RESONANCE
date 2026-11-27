"""Mutagen-based metadata edits. The raw reader is used only for verification."""
import base64
import hashlib
import io
import json
import os
import shutil
import tempfile
from dataclasses import dataclass
from PIL import Image
from mutagen import MutagenError
from mutagen.flac import FLAC, Picture
from .reader import Conflict, MAX_BLOCK, MAX_METADATA, read, tags, picture, stat_key, digest

@dataclass
class SavePlan:
    changes: dict
    expected: list
    padding: int
    metadata_size: int
    @property
    def signature(self):
        return digest(json.dumps(self.expected,separators=(',',':')).encode())
    def __len__(self): return self.metadata_size

def validate_rows(rows):
    if not isinstance(rows,list) or len(rows)>100000: raise ValueError('Invalid tag rows')
    for row in rows:
        if not isinstance(row,list) or len(row)!=2: raise ValueError('Invalid tag row')
        k,v=row
        if not isinstance(k,str) or not k or any(not 32<=ord(c)<=125 or c=='=' for c in k): raise ValueError('Invalid Vorbis field name: '+str(k))
        if not isinstance(v,str): raise ValueError('Expected text value')

def make_picture(change,old=None):
    if not isinstance(change,dict): raise ValueError('Invalid picture change')
    if old is not None: meta,image=picture(old)
    else: meta=dict(type=3,description='',colors=0); image=None
    if 'data' in change:
        image=base64.b64decode(change['data'],validate=True)
        if len(image)>MAX_BLOCK-1024: raise ValueError('Image is too large')
        with Image.open(io.BytesIO(image)) as im:
            if im.format not in ('JPEG','PNG'): raise ValueError('Only JPEG and PNG are supported')
            if im.width*im.height>50_000_000: raise ValueError('Image dimensions too large')
            im.verify()
        with Image.open(io.BytesIO(image)) as im:
            # Indexed PNGs have palette-dependent bit depth; use PNG IHDR for encoded depth.
            if im.format=='PNG':
                bits=image[24]; typ=image[25]; depth=bits*{0:1,2:3,3:1,4:2,6:4}[typ]; colors=len(im.getpalette() or [])//3 if typ==3 else 0
            else: depth=8*len(im.getbands()); colors=0
            meta.update(mime=Image.MIME[im.format],width=im.width,height=im.height,depth=depth,colors=colors)
    if image is None: raise ValueError('Choose an image')
    for key in ('type','width','height','depth','colors','description'):
        if key in change: meta[key]=change[key]
    nums=[meta[k] for k in ('type','width','height','depth','colors')]
    if any(type(n)!=int or not 0<=n<=0xffffffff for n in nums) or nums[0]>20: raise ValueError('Invalid picture attributes')
    if not isinstance(meta['description'],str): raise ValueError('Invalid picture description')
    pic=Picture()
    for key in ('type','mime','width','height','depth','colors'): setattr(pic,key,meta[key])
    pic.desc=meta['description']; pic.data=image
    return pic


def apply_changes(audio,s,changes):
    """Use Mutagen objects, never reserialize FLAC headers or write source data."""
    if [b.code for b in audio.metadata_blocks]!=[b.code for b in s.blocks]: raise ValueError('Mutagen block layout differs from raw inspection')
    original_vendor,original_rows=tags(s); diff={}
    original=list(audio.metadata_blocks); changed=set()
    if 'tags' in changes or 'vendor' in changes:
        rows=changes.get('tags',original_rows); vendor=changes.get('vendor',original_vendor)
        validate_rows(rows)
        if not isinstance(vendor,str): raise ValueError('Expected vendor text')
        if rows!=original_rows or vendor!=original_vendor:
            if audio.tags is None:
                audio.add_tags()
                audio.metadata_blocks.remove(audio.tags)
                audio.metadata_blocks.insert(1,audio.tags)
            else: changed.add(id(audio.tags))
            audio.tags.clear(); audio.tags.extend(tuple(row) for row in rows); audio.tags.vendor=vendor
            if rows!=original_rows: diff['tags']={'before':original_rows,'after':rows}
            if vendor!=original_vendor: diff['vendor']={'before':original_vendor,'after':vendor}
    pads=[(i,len(b.data)) for i,b in enumerate(s.blocks) if b.code==1]
    length=sum(n for _,n in pads)
    if 'padding' in changes:
        p=changes['padding']
        if not isinstance(p,dict): raise ValueError('Invalid padding change')
        idx=p.get('index'); n=p.get('length')
        if type(n)!=int or not 0<=n<=MAX_BLOCK: raise ValueError('Invalid padding length')
        if idx is None:
            if pads: raise ValueError('Select an existing padding block')
            length=n; diff['padding']={'before':None,'after':n}
        else:
            if type(idx)!=int or not 0<=idx<len(s.blocks) or s.blocks[idx].code!=1: raise ValueError('Invalid padding block')
            before=len(s.blocks[idx].data); length+=n-before
            if n!=before: diff['padding']={'index':idx,'before':before,'after':n}
    if 'picture' in changes:
        ch=changes['picture']
        if not isinstance(ch,dict): raise ValueError('Invalid picture change')
        idx=ch.get('index'); old=None
        if idx is not None:
            if type(idx)!=int or not 0<=idx<len(s.blocks) or s.blocks[idx].code!=6: raise ValueError('Invalid picture block')
            old=s.blocks[idx]
        pic=make_picture(ch,old.data if old else None); data=pic.write()
        if old is None or old.data!=data:
            if old is None:
                pos=next((i for i,b in enumerate(audio.metadata_blocks) if b.code==1),len(audio.metadata_blocks)); audio.metadata_blocks.insert(pos,pic)
            else:
                obj=original[idx]; pos=next(i for i,b in enumerate(audio.metadata_blocks) if b is obj); audio.metadata_blocks[pos]=pic; changed.add(id(obj))
            diff['picture']={'before':picture(old.data)[0] if old else None,'after':picture(data)[0]}
    if not diff: return [],length,diff
    if length>MAX_BLOCK: raise ValueError('Combined padding exceeds FLAC block limit; edit outside this tool')
    # Mutagen always writes a single final padding block. Make any layout change visible in preview.
    if len(pads)!=1 or pads[0][0]!=len(s.blocks)-1:
        diff['padding_layout']={'before':[{'index':i,'length':n} for i,n in pads],'after':[{'index':sum(b.code!=1 for b in audio.metadata_blocks),'length':length}]}
    # Reject any unexpected payload changes introduced by the library, except explicitly previewed padding.
    for b,raw in zip(original,s.blocks):
        if b.code!=1 and id(b) not in changed and b.write()!=raw.data:
            raise ValueError(f'Mutagen would change unedited block {raw.code} at offset {raw.offset}; save refused')
    expected=[]
    for b in audio.metadata_blocks:
        if b.code==1: continue
        data=b.write()
        if len(data)>MAX_BLOCK: raise ValueError('Metadata block exceeds FLAC size limit')
        expected.append((b.code,len(data),digest(data)))
    expected.append((1,length,digest(b'\0'*length)))
    return expected,length,diff

def plan(s,changes):
    if not isinstance(changes,dict) or set(changes)-{'tags','vendor','padding','picture'}: raise ValueError('Unknown edit operation')
    # Load only the original metadata into memory. No save() or temporary file during preview.
    with s.path.open('rb') as f:
        prefix=f.read(s.audio_offset)
    if digest(prefix)!=s.metadata_hash or stat_key(s.path.stat())!=stat_key(s.stat): raise Conflict('File changed; reload')
    try:
        audio=FLAC(io.BytesIO(prefix)); expected,length,diff=apply_changes(audio,s,changes)
    except MutagenError as e: raise ValueError(f'Mutagen cannot prepare edit: {e}') from e
    size=4+sum(4+n for _,n,_ in expected)
    if size>MAX_METADATA: raise ValueError('Metadata exceeds limit')
    return SavePlan(changes,expected,length,size),diff

def frame_hash(path,offset):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        f.seek(offset)
        while chunk:=f.read(1024*1024): h.update(chunk)
    return h.hexdigest()


def stage(s,metadata):
    # Only called by confirmed save. Mutagen edits a complete temporary copy, not the source.
    if s.stat.st_nlink>1: raise ValueError('Hard-linked files require separate handling')
    fd,name=tempfile.mkstemp(prefix='.resonance-flac-',suffix='.tmp',dir=s.path.parent)
    try:
        h=hashlib.sha256()
        with os.fdopen(fd,'wb') as out,s.path.open('rb') as src:
            if stat_key(os.fstat(src.fileno()))!=stat_key(s.stat): raise Conflict('File changed; reload')
            prefix=src.read(s.audio_offset)
            if digest(prefix)!=s.metadata_hash: raise Conflict('Metadata changed; reload')
            out.write(prefix)
            while chunk:=src.read(1024*1024): h.update(chunk); out.write(chunk)
            if stat_key(os.fstat(src.fileno()))!=stat_key(s.stat): raise Conflict('File changed during copy')
        try:
            audio=FLAC(name); expected,length,_=apply_changes(audio,s,metadata.changes)
            if expected!=metadata.expected or length!=metadata.padding: raise Conflict('Save plan changed; preview again')
            audio.save(padding=lambda _: length)
        except MutagenError as e: raise ValueError(f'Mutagen save failed: {e}') from e
        with open(name,'rb+') as f: os.fsync(f.fileno())
        candidate=read(name)
        actual=[(b.code,len(b.data),digest(b.data)) for b in candidate.blocks]
        if actual!=metadata.expected or candidate.audio_offset!=len(metadata) or candidate.blocks[0].data!=s.blocks[0].data or frame_hash(name,candidate.audio_offset)!=h.hexdigest(): raise ValueError('Temporary file verification failed')
        if read(s.path).token!=s.token: raise Conflict('File changed during verification')
        shutil.copymode(s.path,name)
        if hasattr(os,'listxattr'):
            for k in os.listxattr(s.path): os.setxattr(name,k,os.getxattr(s.path,k))
        return name,h.hexdigest()
    except BaseException:
        try: os.unlink(name)
        except OSError: pass
        raise
