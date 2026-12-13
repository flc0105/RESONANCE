"""Bounded, read-only streaming preparation. One worker per server process.

Only generated audio and JSON descriptors are written under data/cache/audio.
"""
import hashlib
import json
import mimetypes
import os
import re
import shutil
import subprocess
import threading
import time

PROFILES = {
    'original': ('Original', None, None, None),
    'flac96': ('Hi-Res 96 · FLAC 24/96', 24, 96000, None),
    'flac48': ('Hi-Res 48 · FLAC 24/48', 24, 48000, None),
    'flac44': ('CD Quality · FLAC 16/44.1', 16, 44100, None),
    'aac320': ('AAC 320', None, None, 320000),
    'aac256': ('AAC 256', None, None, 256000),
    'aac128': ('AAC 128', None, None, 128000),
}
POLICY = 1
KEY = re.compile(r'[0-9a-f]{64}\Z')
LOSSLESS = {'flac', 'alac', 'wavpack', 'ape', 'tta'}

def settings(value=None):
    v = value or {}
    if not isinstance(v, dict): raise ValueError('Invalid streaming settings')
    out = dict(default_quality=v.get('default_quality', 'original'), max_cache_mib=v.get('max_cache_mib', 512), ttl_hours=v.get('ttl_hours', 24), prefetch=v.get('prefetch', True), auto_clean=v.get('auto_clean', True))
    if out['default_quality'] not in PROFILES: raise ValueError('Unknown default quality')
    for key, lo, hi in [('max_cache_mib', 128, 10240), ('ttl_hours', 1, 168)]:
        if type(out[key]) is not int or not lo <= out[key] <= hi: raise ValueError('Invalid '+key)
    for key in ('prefetch','auto_clean'):
        if type(out[key]) is not bool: raise ValueError('Invalid '+key)
    return out

def mime(codec, path):
    return {'FLAC':'audio/flac','AAC':'audio/mp4' if path.suffix.lower() in ('.m4a','.mp4') else 'audio/aac','ALAC':'audio/mp4','MP3':'audio/mpeg','WAV':'audio/wav','OGG':'audio/ogg','OPUS':'audio/ogg','VORBIS':'audio/ogg'}.get(codec, mimetypes.guess_type(path.name)[0] or 'application/octet-stream')

def fingerprint(path):
    s=path.stat(); return [s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns]

def indexed_spec(t,path):
    return {**{k:t.get(k) for k in ('codec','bits','rate','channels','bitrate','duration')}, 'size':path.stat().st_size,'mime':mime(t['codec'],path),'basis':'library-index'}

def probe(path):
    exe=shutil.which('ffprobe')
    if not exe: raise RuntimeError('FFprobe 未安装')
    result=subprocess.run([exe,'-v','error','-select_streams','a:0','-show_streams','-show_format','-of','json',str(path)],capture_output=True,timeout=30,check=True)
    raw=json.loads(result.stdout); a=raw['streams'][0]; f=raw['format']
    def integer(*vals):
        for v in vals:
            try:
                n=int(v)
                if n>0:return n
            except (ValueError,TypeError): pass
        return 0
    duration=float(a.get('duration') or f.get('duration') or 0)
    size=path.stat().st_size; codec=a['codec_name']; bits=integer(a.get('bits_per_raw_sample'),a.get('bits_per_sample'))
    return dict(codec=codec.upper(), codec_id=codec, profile=a.get('profile',''),bits=bits,rate=integer(a.get('sample_rate')),channels=integer(a.get('channels')),bitrate=integer(a.get('bit_rate'), round(size*8/duration) if duration>0 else 0),duration=duration,size=size,mime=mime(codec.upper(),path),basis='ffprobe')

def plan(spec,profile,path):
    _,bits,rate,bitrate=PROFILES[profile]; codec=spec.get('codec_id',spec['codec'].lower()); sr=spec['rate']; b=spec['bits']; channels=spec['channels']
    if profile=='original':return None,'Original · Direct Play'
    if not sr or not channels:raise ValueError('无法确认音源采样率或声道')
    if bitrate:
        if codec=='aac' and spec.get('profile')=='LC' and 0<spec['bitrate']<=bitrate and sr<=48000 and channels<=2 and path.suffix.lower() in ('.m4a','.mp4','.aac'):
            return None,'AAC 原规格已在上限内 · Direct Play'
        # AAC supports discrete rates; choose the highest allowed rate no higher than input.
        allowed=[r for r in (96000,88200,64000,48000,44100,32000,24000,22050,16000,12000,11025,8000,7350) if r<=min(sr,48000)]
        if not allowed:raise ValueError('音源采样率超出 AAC 编码支持范围')
        return ['-c:a','aac','-profile:a','aac_low','-b:a',str(bitrate),'-ar',str(allowed[0]),'-ac',str(min(channels,2)),'-movflags','+faststart','-f','mp4'],'AAC-LC Encoding'
    if codec not in LOSSLESS and not codec.startswith('pcm_'):
        return None,'有损音源保留原编码 · 不转换为 FLAC'
    if not b:raise ValueError('无法确认无损音源位深')
    if b<=bits and sr<=rate and codec=='flac':return None,'FLAC 原规格已在上限内 · Direct Play'
    target_bits=min(b,bits); target_rate=min(sr,rate)
    if target_bits<=16:
        fmt='s16'; raw_bits=16
    else:
        fmt='s32'; raw_bits=24
    # FLAC encoder stores 16/24-bit PCM; do not inflate lower-depth sources.
    if target_bits not in (16,24):raise ValueError('该位深暂不支持无升位深 FLAC 转码，请使用 Original')
    args=['-c:a','flac','-sample_fmt',fmt,'-bits_per_raw_sample',str(raw_bits),'-compression_level','3','-ar',str(target_rate)]
    if b>target_bits:
        args+=['-af',f'aresample={target_rate}:osf={fmt}:output_sample_bits={target_bits}:dither_method=triangular']
    return args+['-f','flac'],'FLAC Resampling / Format Conversion'

class Streaming:
    def __init__(self,data,tracks,settings):
        self.tracks=tracks; self.settings=settings; self.root=data/'cache'/'audio'
        if self.root.parent.is_symlink() or self.root.is_symlink():raise ValueError('Audio cache directory cannot be a symlink')
        self.root.mkdir(parents=True,exist_ok=True)
        self.cv=threading.Condition(threading.RLock());self.jobs={};self.leases={};self.closed=False;self.worker=None
        for p in self.root.iterdir():
            if re.fullmatch(r'[0-9a-f]{64}(?:\.json)?\.part',p.name) and p.is_file() and not p.is_symlink():p.unlink(missing_ok=True)
        for p in self.root.iterdir():
            if p.suffix in ('.flac','.m4a') and KEY.fullmatch(p.stem) and not self._read(p.stem):p.unlink(missing_ok=True)
        self.worker=threading.Thread(target=self._work,daemon=True,name='audio-transcoder');self.worker.start()
    def config(self):return self.settings.config()['streaming']
    def capabilities(self):return dict(ffmpeg=bool(shutil.which('ffmpeg')),ffprobe=bool(shutil.which('ffprobe')),profiles=[dict(value=k,label=v[0]) for k,v in PROFILES.items()])
    def direct(self,t,p,profile,spec,reason):
        return dict(state='ready',track_id=t['id'],quality=profile,source=spec,stream=spec,mode='direct',reason=reason,url='/api/stream/'+t['id'],cache_hit=False)
    def _touch(self,key,lease=True):
        if lease:self.leases[key]=time.monotonic()+180
        meta=self.root/(key+'.json')
        if meta.is_file() and not meta.is_symlink():os.utime(meta,None)
    def _read(self,key):
        try:
            meta=self.root/(key+'.json')
            if meta.is_symlink():return None
            d=json.loads(meta.read_text()); suffix=d['suffix']
            if suffix not in ('.flac','.m4a'):return None
            p=self.root/(key+suffix)
            if p.is_symlink() or not p.is_file() or p.stat().st_size!=d['stream']['size']:return None
            return d
        except (OSError,ValueError,KeyError,TypeError):return None
    def _files(self):
        for p in self.root.glob('*.json'):
            if KEY.fullmatch(p.stem):
                d=self._read(p.stem)
                if d:yield p.stem,p,d
    def _cleanup(self,all_unused=False):
        cfg=self.config(); now=time.time(); mono=time.monotonic();self.leases={k:v for k,v in self.leases.items() if v>mono}; files=sorted(self._files(),key=lambda v:v[1].stat().st_mtime); total=sum(d['stream']['size'] for _,_,d in files)
        for k,p,d in files:
            if k in self.leases or self.jobs.get(k,{}).get('state') in ('queued','running'):continue
            if all_unused or total>cfg['max_cache_mib']*1024**2 or (cfg['auto_clean'] and now-p.stat().st_mtime>cfg['ttl_hours']*3600):
                (self.root/(k+d['suffix'])).unlink(missing_ok=True);p.unlink(missing_ok=True);total-=d['stream']['size'];self.jobs.pop(k,None)
        # Drop old errors/completed in-memory entries; disk metadata remains authoritative.
        for k,j in list(self.jobs.items()):
            if j['state'] not in ('queued','running') and mono-j.get('finished',mono)>300:self.jobs.pop(k,None)
    def stats(self,clear=False):
        with self.cv:
            self._cleanup(clear); files=list(self._files());return dict(bytes=sum(d['stream']['size'] for _,_,d in files),files=len(files),protected=sum(k in self.leases for k,_,_ in files),running=sum(j['state']=='running' for j in self.jobs.values()),queued=sum(j['state']=='queued' for j in self.jobs.values()),**self.capabilities())
    def prepare(self,track_id,profile,foreground=True):
        if not isinstance(profile,str) or profile not in PROFILES:raise ValueError('Unknown quality profile')
        if not isinstance(track_id,str):raise ValueError('Invalid track ID')
        t=self.tracks.track(track_id)
        if not t['available']:raise FileNotFoundError('Track offline')
        p=self.settings.path(t); fp=fingerprint(p)
        if profile=='original':
            spec=indexed_spec(t,p)
            if shutil.which('ffprobe'):
                try:spec=probe(p)
                except (OSError,ValueError,KeyError,IndexError,subprocess.SubprocessError):pass
            return self.direct(t,p,profile,spec,'Original · Direct Play')
        if not all(self.capabilities()[k] for k in ('ffmpeg','ffprobe')):raise ValueError('请安装 FFmpeg 和 FFprobe 后再使用转码音质')
        # Probe original format before choosing a cap, not from filename or requested profile.
        try:spec=probe(p)
        except (OSError,ValueError,KeyError,IndexError,subprocess.SubprocessError) as exc:raise ValueError('FFprobe 无法读取音源规格') from exc
        args,reason=plan(spec,profile,p)
        if args is None:return self.direct(t,p,profile,spec,reason)
        key=hashlib.sha256(json.dumps([POLICY,str(p),fp,profile],separators=(',',':')).encode()).hexdigest()
        with self.cv:
            if foreground:self._touch(key)
            cached=self._read(key)
            if cached:return dict(cached,state='ready',cache_hit=True)
            j=self.jobs.get(key)
            if j and j['state'] in ('queued','running'):
                if foreground:j['foreground']=True
                self.cv.notify_all();return self._public(j)
            if not foreground:
                # At most one waiting speculative job; latest queue prediction wins.
                for k,old in list(self.jobs.items()):
                    if old['state']=='queued' and not old['foreground']:self.jobs.pop(k)
            if sum(x['state']=='queued' for x in self.jobs.values())>=12:raise ValueError('转码队列已满，请稍后重试')
            j=dict(state='queued',key=key,track_id=track_id,quality=profile,source=spec,reason=reason,foreground=foreground,path=p,fp=fp,args=args,created=time.monotonic());self.jobs[key]=j
            if self.worker is None:self.worker=threading.Thread(target=self._work,daemon=True,name='audio-transcoder');self.worker.start()
            self.cv.notify_all();return self._public(j)
    def _public(self,j):return {k:v for k,v in j.items() if k not in ('path','fp','args','foreground','created','finished')}
    def status(self,key,lease=False):
        if not KEY.fullmatch(key):raise KeyError('Unknown stream')
        with self.cv:
            d=self._read(key)
            if lease and (d or key in self.jobs):self._touch(key)
            if d:return dict(d,state='ready',cache_hit=False)
            if key not in self.jobs:raise KeyError('Stream expired; prepare again')
            return self._public(self.jobs[key])
    def cached(self,key):
        if not KEY.fullmatch(key):raise KeyError('Unknown stream')
        with self.cv:
            d=self._read(key)
            if not d:raise KeyError('Stream expired; prepare again')
            self._touch(key);return self.root/(key+d['suffix']),d['stream']['mime']
    def _work(self):
        while True:
            with self.cv:
                if self.closed:return
                try:self._cleanup()
                except (OSError,ValueError):pass
                q=[j for j in self.jobs.values() if j['state']=='queued']
                if not q:self.cv.wait(timeout=60);continue
                j=min(q,key=lambda j:(not j['foreground'],j['created']));j['state']='running'
            key=j['key']; suffix='.m4a' if j['quality'].startswith('aac') else '.flac'; dest=self.root/(key+suffix); tmp=self.root/(key+'.part'); mt=self.root/(key+'.json.part')
            try:
                if fingerprint(j['path'])!=j['fp']:raise RuntimeError('音源已变化，请重试')
                exe=shutil.which('ffmpeg');cmd=[exe,'-nostdin','-hide_banner','-loglevel','error','-y','-threads','1','-i',str(j['path']),'-map','0:a:0','-map_metadata','-1','-map_chapters','-1','-vn','-sn','-dn','-threads','1',*j['args'],str(tmp)]
                tmp.unlink(missing_ok=True);mt.unlink(missing_ok=True)
                subprocess.run(cmd,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=900,check=True)
                spec=probe(tmp);spec['mime']=mime(spec['codec'],dest)
                if fingerprint(j['path'])!=j['fp']:raise RuntimeError('音源已变化，请重试')
                # Verify actual output before making it visible to requests.
                _,b,r,br=PROFILES[j['quality']]
                if br and (spec['codec']!='AAC' or spec['profile']!='LC'):raise RuntimeError('AAC 输出校验失败')
                if b and (spec['codec']!='FLAC' or not spec['bits'] or spec['bits']>b or spec['rate']>r or spec['rate']>j['source']['rate'] or spec['bits']>j['source']['bits']):raise RuntimeError('FLAC 输出规格校验失败')
                d={k:j[k] for k in ('key','track_id','quality','source','reason')};d.update(stream=spec,suffix=suffix,mode='transcoded',url='/api/stream/cached/'+key)
                mt.write_text(json.dumps(d),encoding='utf-8')
                with self.cv:
                    os.replace(tmp,dest);os.replace(mt,self.root/(key+'.json'));j.update(state='ready',finished=time.monotonic());self._touch(key,lease=True);self._cleanup()
            except Exception as exc:
                with self.cv:j.update(state='error',error='转码失败或音源已变化，请检查 FFmpeg 并重试。'+ (' '+str(exc) if isinstance(exc,RuntimeError) else ''),finished=time.monotonic())
            finally:tmp.unlink(missing_ok=True);mt.unlink(missing_ok=True)
    def close(self):
        with self.cv:self.closed=True;self.cv.notify_all()
        if self.worker:self.worker.join(timeout=10)
