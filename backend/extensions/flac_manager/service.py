"""Library-scoped manager. Read operations never write music files."""
import hashlib
import hmac
import json
import os
import secrets
import shutil
import subprocess
from backend.media.flac.reader import read, tags, streaminfo, block_summary, picture, Conflict, stat_key, digest, track_snapshot
from .writer import plan,stage,frame_hash,validate_editable
from backend.media.artwork import folder_candidates
from backend.library.paths import hidden_media_path
from PIL import Image
from io import BytesIO

class Manager:
    def __init__(self,lib): self.lib=lib; self.secret=secrets.token_bytes(32)
    def snapshot(self,id):
        t, snapshot = track_snapshot(self.lib,id)
        validate_editable(snapshot)
        return t, snapshot
    def files(self,scope,id=None,album=None,library_id=None,folder=None):
        if scope=='track': rows=[self.lib.tracks.track(id)]
        elif scope in ('album','folder'):
            if scope=='album' and not album or scope=='folder' and (not library_id or folder is None): raise ValueError('Missing selection')
            args={'album':album} if scope=='album' else {'library_id':library_id,'folder':folder}
            rows=[]; offset=0
            while True:
                p=self.lib.tracks.tracks(**args,limit=1000,offset=offset); rows+=p['items']; offset+=len(p['items'])
                if offset>=p['total'] or not p['items']: break
        else: raise ValueError('Invalid scope')
        return [dict(id=t['id'],rel=t['rel'],title=t['title'],source=t['source'],bits=t['bits'],rate=t['rate']) for t in rows if t['codec']=='FLAC' and t['available'] and not hidden_media_path(t['rel'])]
    def inspect(self,id):
        t,s=self.snapshot(id); vendor,rows=tags(s); info=streaminfo(s.blocks[0]); duration=info['duration']
        return dict(id=id,rel=t['rel'],source=t['source'],token=s.token,tags=rows,vendor=vendor,blocks=[block_summary(b,i) for i,b in enumerate(s.blocks)],info=dict(info,size=s.stat.st_size,audio_offset=s.audio_offset,bitrate=round((s.stat.st_size-s.audio_offset)*8/duration) if duration else 0,metadata_sha256=s.metadata_hash))
    def image(self,id,index,token):
        _,s=self.snapshot(id)
        if token!=s.token: raise Conflict('File changed; reload')
        if not 0<=index<len(s.blocks) or s.blocks[index].code!=6: raise ValueError('Invalid picture block')
        return picture(s.blocks[index].data)
    def directory_artwork(self,id,token):
        _,s=self.snapshot(id)
        if token!=s.token: raise Conflict('File changed; reload')
        for path,_ in folder_candidates(s.path):
            try:
                with path.open('rb') as f: data=f.read(32*1024*1024+1)
                if len(data)>32*1024*1024: continue
                with Image.open(BytesIO(data)) as im:
                    if im.format not in ('JPEG','PNG','GIF','WEBP'): continue
                    detail=dict(name=path.name,mime=Image.MIME[im.format],width=im.width,height=im.height,size=len(data),sha256=digest(data))
                    im.verify()
                return detail,data
            except (OSError,ValueError,Image.DecompressionBombError): continue
        return None,None
    def checksums(self,id,token,verify=False):
        _,s=self.snapshot(id)
        if s.token!=token: raise Conflict('File changed; reload')
        h=hashlib.md5(); audio=hashlib.sha256()
        with s.path.open('rb') as f:
            remaining=s.audio_offset
            while remaining:
                chunk=f.read(min(remaining,1024*1024))
                if not chunk: raise Conflict('File changed')
                remaining-=len(chunk); h.update(chunk)
            while chunk:=f.read(1024*1024): h.update(chunk); audio.update(chunk)
        out={'file_md5':h.hexdigest(),'audio_frame_sha256':audio.hexdigest()}
        if verify:
            info=streaminfo(s.blocks[0]); executable=shutil.which('flac')
            if executable:
                result=subprocess.run([executable,'-t','--silent',str(s.path)],capture_output=True,timeout=300)
                out['verification']={'status':('failed' if result.returncode else 'no_stored_md5' if info['audio_md5']=='0'*32 else 'verified'),'method':'flac -t','detail':result.stderr.decode('utf-8','replace')[-1000:]}
            else:
                ff=shutil.which('ffmpeg'); fmt={8:'s8',16:'s16le',24:'s24le',32:'s32le'}.get(info['bits_per_sample'])
                if ff and fmt:
                    # FFmpeg hash muxer hashes the decoded signed, interleaved PCM bytes.
                    codec='pcm_'+fmt
                    result=subprocess.run([ff,'-nostdin','-v','error','-xerror','-i',str(s.path),'-map','0:a:0','-c:a',codec,'-f','hash','-hash','md5','-'],capture_output=True,timeout=300)
                    computed=result.stdout.decode('ascii','replace').strip().partition('=')[2].lower(); expected=info['audio_md5']
                    out['verification']={'status':'failed' if result.returncode or len(computed)!=32 else 'no_stored_md5' if expected=='0'*32 else 'verified' if computed==expected else 'failed','method':'FFmpeg decoded PCM MD5','computed':computed,'detail':result.stderr.decode('utf-8','replace')[-1000:]}
                else: out['verification']={'status':'unavailable','detail':'Install flac CLI (or FFmpeg for 8/16/24/32-bit PCM).'}
        if read(s.path).token!=s.token: raise Conflict('File changed during checksum; reload')
        return out
    def plans(self,edits):
        if not isinstance(edits,list) or not 1<=len(edits)<=100: raise ValueError('Choose 1–100 files per save')
        seen=set(); paths=set(); result=[]; total_bytes=0
        for e in edits:
            id=e.get('id')
            if id in seen: raise ValueError('Duplicate track')
            seen.add(id); t,s=self.snapshot(id)
            if s.path in paths: raise ValueError('Duplicate file')
            paths.add(s.path)
            if s.token!=e.get('token'): raise Conflict(f'{t["rel"]}: file changed; reload')
            metadata,diff=plan(s,e.get('changes'))
            if diff:
                if s.stat.st_nlink>1: raise ValueError(f'{t["rel"]}: hard-linked file requires separate handling')
                total_bytes+=len(metadata)+s.audio_offset
                if total_bytes>256*1024*1024: raise ValueError('Batch metadata exceeds 256 MiB; select fewer files')
                result.append((t,s,metadata,diff))
        if not result: raise ValueError('No changes to save')
        return result
    def signature(self,plans):
        data=json.dumps([(t['id'],s.token,meta.signature) for t,s,meta,_ in plans],separators=(',',':')).encode()
        return hmac.new(self.secret,data,hashlib.sha256).hexdigest()
    def preview(self,edits):
        plans=self.plans(edits)
        return {'token':self.signature(plans),'files':[dict(id=t['id'],rel=t['rel'],diff=diff,before_size=s.stat.st_size,after_size=s.stat.st_size-s.audio_offset+len(meta),before_audio_offset=s.audio_offset,after_audio_offset=len(meta)) for t,s,meta,diff in plans]}
    def save(self,edits,token,confirmed):
        if confirmed is not True or not isinstance(token,str): raise ValueError('Explicit confirmation and preview required')
        if not self.lib.lock.acquire(blocking=False): raise Conflict('Library busy; retry after scan or save')
        staged=[]; saved=[]; warnings=[]; failure=None
        try:
            plans=self.plans(edits)
            if not hmac.compare_digest(self.signature(plans),token): raise Conflict('Preview changed; preview again')
            for t,s,meta,_ in plans:
                name,hash_value=stage(s,meta); staged.append((t,s,name,hash_value))
            # All candidate files must pass verification before replacing the first source.
            for t,s,_,_ in staged:
                if read(s.path).token!=s.token: raise Conflict(f'{t["rel"]}: file changed')
            for t,s,name,hash_value in staged:
                try:
                    if read(s.path).token!=s.token: raise Conflict('File changed')
                    os.replace(name,s.path)
                    saved.append({'id':t['id'],'rel':t['rel'],'audio_frame_sha256':hash_value})
                except (OSError,ValueError) as e:
                    failure=f'{t["rel"]}: {e}'; break
                try:
                    row=self.lib.indexer.read_track(s.path,self.lib.settings.get_library(t['library_id']),t['rel'],s.path.stat())
                    with self.lib.database.connect() as c: self.lib.indexer.index_track(c,row)
                except Exception as e:
                    warnings.append(f'{t["rel"]}: saved, index refresh failed; rescan ({e})')
            return {'saved':saved,'failure':failure,'warnings':warnings,'not_saved':[t['id'] for t,_,_,_ in staged if t['id'] not in {r['id'] for r in saved}]}
        finally:
            for _,_,name,_ in staged:
                try: os.unlink(name)
                except FileNotFoundError: pass
            self.lib.lock.release()


def create(library):
    from .actions import FlacManager
    return FlacManager(library)
