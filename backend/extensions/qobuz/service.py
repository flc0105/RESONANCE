"""Qobuz tasks persist independently of Page lifetime; publishing requires confirmation."""
import copy
import json
import os
import re
import shutil
import tempfile
import time
import unicodedata
import uuid
from collections import OrderedDict
from pathlib import Path
from threading import Event, RLock, Thread
from urllib.parse import urlsplit

from mutagen.flac import FLAC

from ...library import atomic_json, safe_path
from .client import Client, Cancelled, ProviderError, album_id, parse_app_id, parse_secrets, proxy_url
from .tagging import (TAG_ORDER, default_folder, display_title, inspect_audio, name, number,
                      PADDING, vendor_for, pairs, picture, relative_path, safe_title, track_pos, tracks, values, write_tags)

DEFAULTS = dict(app_id='', app_secret='', token='', proxy='', max_retries=5, retry_delay=2)
FORMATS = (6, 7, 27)
# This is the catalog resource used in the owner's previous ja/en comparison.
TEST_ALBUM = 'grl7uuwyhm7eb'


def leaf(value):
    if (not isinstance(value, str) or not value.strip() or value.startswith('.') or value != value.strip()
            or value.endswith('.') or re.search(r'[/\\:*?"<>|\x00-\x1f\x7f]',value)
            or len(value.encode('utf-8')) > 240):
        raise ValueError('无效目录名或文件名')
    return value


def normalize(value): return unicodedata.normalize('NFC',value).casefold()


def settings(current, params):
    out = dict(current)
    for key in ('app_id','app_secret','token'):
        if key not in params: continue
        value = params[key]
        if not isinstance(value,str) or len(value)>4096 or any(ord(c)<32 for c in value):
            raise ValueError(f'Invalid {key}')
        out[key] = value.strip()
    if out['app_id'] != current['app_id'] and 'app_secret' not in params:
        out['app_secret'] = ''
    if out['app_id'] and not re.fullmatch(r'\d{9}',out['app_id']):
        raise ValueError('App ID 必须为9位数字')
    if 'proxy' in params: out['proxy'] = proxy_url(params['proxy'])
    for key,maximum in (('max_retries',10),('retry_delay',60)):
        if key in params:
            value=params[key]
            if type(value) is not int or not 0 <= value <= maximum: raise ValueError(f'Invalid {key}')
            out[key]=value
    return out


def public_settings(cfg):
    return dict(app_id=cfg['app_id'], has_secret=bool(cfg['app_secret']), has_token=bool(cfg['token']),
                max_retries=cfg['max_retries'], retry_delay=cfg['retry_delay'], proxy=cfg['proxy'])


def require_credentials(cfg, secret=False):
    for key in ('app_id','token',*(['app_secret'] if secret else [])):
        if not cfg[key]: raise ValueError(f'请填写 {key}')


def album_view(data, context):
    image=(data.get('image') or {}).get('large') or ''
    u=urlsplit(image)
    if u.scheme!='https' or not u.hostname or not (u.hostname=='qobuz.com' or u.hostname.endswith('.qobuz.com')) or u.username or u.password:
        image=''
    return dict(id=str(data['id']), title=display_title(data) or 'Untitled', artist=name(data,'artist') or '',
                date=data.get('release_date_original') or '', cover=image, duration=data.get('duration'),
                bits=data.get('maximum_bit_depth'), rate=data.get('maximum_sampling_rate'),
                streamable=data.get('streamable') is True, language=context.get('x_language_code'))


def track_views(data):
    result=[]; seen=set(); positions=set()
    for track in tracks(data):
        tid=str(track.get('id','')); disc,no=track_pos(track)
        if not re.fullmatch(r'[0-9]+',tid) or tid in seen or not no or no<1 or not disc or disc<1 or (disc,no) in positions:
            raise ValueError('专辑曲目 ID 或曲序不唯一')
        seen.add(tid); positions.add((disc,no))
        rel=relative_path(data,track)
        result.append(dict(id=tid,title=display_title(track) or 'Untitled',disc=disc,no=no,
                           duration=track.get('duration'),streamable=track.get('streamable') is True,
                           filename=rel.stem, defaultFilename=rel.stem, subdir=rel.parent.as_posix() if rel.parent!=Path('.') else '', actual=None))
    if not result: raise ValueError('专辑没有曲目')
    return result


class QobuzDownloader:
    def __init__(self, library):
        self.library=library
        self.base=library.data/'extensions'/'qobuz'
        self.base.mkdir(parents=True,exist_ok=True,mode=0o700)
        self.base.chmod(0o700)
        self.config_path=self.base/'settings.json'; self.tasks_dir=self.base/'tasks'
        self.tasks_dir.mkdir(exist_ok=True)
        self.lock=RLock(); self.closed=False; self.worker=None; self.active=None; self.stop=None
        self.previews=OrderedDict(); self.bundle=None; self.jobs={}
        self.config_error=''
        try:
            stored=json.loads(self.config_path.read_text(encoding='utf-8'))
            if not isinstance(stored,dict): raise ValueError('Invalid settings')
            self.config=settings(DEFAULTS,stored)
        except FileNotFoundError: self.config=dict(DEFAULTS)
        except (OSError,ValueError,TypeError):
            self.config=dict(DEFAULTS); self.config_error='Qobuz 配置无法读取，请重新填写并保存'

        for path in sorted(self.tasks_dir.glob('*/task.json')):
            try:
                job=json.loads(path.read_text(encoding='utf-8'))
                if job['id']!=path.parent.name or not re.fullmatch('[0-9a-f]{32}',job['id']): continue
                # Do not automatically restart network transfers or an interrupted publication.
                if job['state'] in ('queued','downloading','pausing'):
                    job.update(state='paused',error='',progress=None)
                    atomic_json(path,job)
                elif job['state']=='publish_queued':
                    job.update(state='awaiting',stage='confirm',completed=job['total'],error=''); atomic_json(path,job)
                elif job['state']=='publishing':
                    job.update(state='publish_failed',progress=None,error='发布曾中断，请检查目标目录后重试；原始音频已保留。')
                    atomic_json(path,job)
                self.jobs[job['id']]=job
            except (OSError,ValueError,KeyError,TypeError):
                # Unreadable task manifests are preserved, never deleted or reused.
                continue
        self.actions={
            'settings.get': self.get_settings, 'settings.save':self.save_settings,
            'settings.discover':self.discover, 'settings.test':self.test_connection,
            'album.preview':self.preview,
            'task.start':self.start, 'task.list':self.list_tasks, 'task.detail':self.detail,
            'task.pause':self.pause, 'task.resume':self.resume, 'task.publish':self.publish,
            'track.metadata':self.track_metadata,
        }

    def get_settings(self, _):
        with self.lock: return dict(public_settings(self.config),error=self.config_error)

    def save_settings(self, params):
        with self.lock:
            cfg=settings(self.config,params)
            atomic_json(self.config_path,cfg); self.config_path.chmod(0o600)
            self.config=cfg; self.config_error=''
            return public_settings(cfg)

    def discover(self, params):
        field=params.get('field')
        if field not in ('app_id','app_secret'): raise ValueError('无效获取项')
        with self.lock:
            bundle=self.bundle
            cfg=settings(self.config,{'proxy':params['proxy']} if 'proxy' in params else {})
        if not bundle or time.monotonic()-bundle[0]>300 or params.get('refresh') is True:
            with Client(cfg) as client: text=client.web_bundle()
            bundle=(time.monotonic(),text)
            with self.lock: self.bundle=bundle
        app_id=parse_app_id(bundle[1])
        if field=='app_id': return {'app_id':app_id}
        if params.get('app_id')!=app_id:
            raise ValueError('当前 App ID 与 Web Player 不一致，请手动填写配套 Secret')
        return {'app_id':app_id,'candidates':parse_secrets(bundle[1])}

    def test_connection(self, params):
        with self.lock: cfg=settings(self.config,params)
        require_credentials(cfg)
        cfg['max_retries']=0
        aid=album_id(params.get('album') or TEST_ALBUM)
        with Client(cfg) as client: data,_,context=client.catalog(aid)
        return dict(language=context['x_language_code'],album=display_title(data),app_id=cfg['app_id'])

    def preview(self, params):
        aid=album_id(params.get('target'))
        with self.lock: cfg=dict(self.config)
        require_credentials(cfg)
        with Client(cfg) as client: data,raw,context=client.catalog(aid)
        album=album_view(data,context); rows=track_views(data)
        key=uuid.uuid4().hex
        with self.lock:
            self.previews[key]=(time.monotonic(),cfg,data,raw,context,album,rows)
            while len(self.previews)>4: self.previews.popitem(last=False)
        return dict(previewId=key,album=album,tracks=rows)

    def workspace(self, job): return self.tasks_dir/job['id']
    def save(self, job): atomic_json(self.workspace(job)/'task.json',job)
    def transition(self,job,**changes):
        # Persist admission/state changes before making them visible to the worker.
        self.save({**job,**changes}); job.update(changes)
    def log(self, job, message):
        with (self.workspace(job)/'.evidence'/'qd.log').open('a',encoding='utf-8') as f:
            f.write(time.strftime('%Y-%m-%dT%H:%M:%S%z')+' '+str(message)+'\n')

    def get(self, params):
        key=params.get('taskId')
        if not isinstance(key,str) or key not in self.jobs: raise KeyError('任务不存在')
        return self.jobs[key]

    def list_tasks(self, params):
        with self.lock:
            jobs=sorted(self.jobs.values(),key=lambda j:j['created'],reverse=True)
            focus=params.get('taskId')
            if focus is None:
                focus=next((j['id'] for j in jobs if j['state']!='completed'),jobs[0]['id'] if jobs else '')
            return [copy.deepcopy(job if job['id']==focus else {k:v for k,v in job.items() if k not in ('tracks','plan')})
                    for job in jobs]

    def track_metadata(self, params):
        # Only on explicit request. Use the same ordered entries as the writer.
        with self.lock:
            job=self.get(params)
            if job['state'] not in ('awaiting','publish_failed'): raise ValueError('请先完成音频下载')
            track=next((t for t in job['tracks'] if t['id']==params.get('trackId')),None)
            if track is None: raise KeyError('曲目不存在')
            data=self.catalog(job)
            source=next(t for t in tracks(data) if str(t['id'])==track['id'])
            art=picture(self.workspace(job)/'.evidence'/'cover.jpg')
            entries=pairs(values(data,source),TAG_ORDER)
            return dict(tags=[dict(key=k,value=v) for k,v in entries],vendor=vendor_for(FLAC(self.raw_path(job,track))),
                        padding=PADDING,artwork=dict(width=art.width,height=art.height,mime=art.mime) if art else None)

    def detail(self, params):
        with self.lock:
            job=copy.deepcopy(self.get(params))
        job['workspace']=str(self.workspace(job)); return job

    def start(self, params):
        ids=params.get('trackIds'); fmt=params.get('formatId')
        if not isinstance(ids,list) or not ids or any(not isinstance(i,str) for i in ids) or len(set(ids))!=len(ids):
            raise ValueError('请选择曲目')
        if type(fmt) is not int or fmt not in FORMATS: raise ValueError('无效 Format ID')
        with self.lock:
            require_credentials(self.config,True)
            preview_id=params.get('previewId')
            if not isinstance(preview_id,str) or preview_id not in self.previews: raise ValueError('请重新获取专辑')
            created,cfg,data,raw,context,album,rows=self.previews[preview_id]
            if time.monotonic()-created>1800 or cfg['app_id']!=self.config['app_id'] or cfg['token']!=self.config['token']:
                raise ValueError('专辑预览已过期，请重新获取')
            selected=[copy.deepcopy(t) for t in rows if t['id'] in ids]
            if len(selected)!=len(ids) or not album['streamable'] or any(not t['streamable'] for t in selected):
                raise ValueError('所选曲目不可用或不可流播，下载已拒绝')
            job=dict(id=uuid.uuid4().hex, album=album, tracks=selected, formatId=fmt, created=time.time(),
                     app_id=context['app_id'], state='queued', stage='metadata', completed=0,total=len(selected),
                     progress=None,error='',folder='',destination='',cleanup=True,plan=None)
            root=self.workspace(job); evidence=root/'.evidence'
            evidence.mkdir(parents=True); (root/'.work'/'downloaded').mkdir(parents=True)
            (root/'.work'/'tmp').mkdir()
            try:
                (evidence/(album['id']+'.json')).write_bytes(raw)
                atomic_json(evidence/(album['id']+'.meta.json'),context)
                self.log(job,'Catalog saved; language='+str(context.get('x_language_code')))
                self.save(job)
            except Exception:
                shutil.rmtree(root); raise
            self.jobs[job['id']]=job; self.kick()
            return {'id':job['id']}

    def kick(self):
        if self.closed: raise ValueError('插件已停用')
        if self.worker is None or not self.worker.is_alive():
            self.worker=Thread(target=self.run,name='qobuz-worker',daemon=True); self.worker.start()

    def pause(self, params):
        with self.lock:
            job=self.get(params)
            if job['state']=='queued': self.transition(job,state='paused',error='')
            elif job['state']=='publish_queued': self.transition(job,state='awaiting',stage='confirm',completed=job['total'],error='')
            elif self.active==job['id'] and self.stop is not None:
                self.stop.set()
                if job['state']=='downloading': job['state']='pausing'; self.save(job)
            return copy.deepcopy(job)

    def resume(self, params):
        with self.lock:
            job=self.get(params)
            if job['state'] not in ('paused','download_failed'): raise ValueError('任务当前不能继续下载')
            require_credentials(self.config,True)
            if job['app_id']!=self.config['app_id']: raise ValueError('请恢复该任务使用的 App ID')
            self.transition(job,state='queued',error=''); self.kick()
            return {'id':job['id']}

    def destination(self, plan):
        r=self.library.get_root(plan['rootId'])
        base=safe_path(r['path'],plan['rel'])
        if not base.is_dir(): raise ValueError('目标音乐库目录不可用')
        # Reject case/normalization collisions even on case-sensitive disks.
        folder=leaf(plan['folder'])
        if any(normalize(x.name)==normalize(folder) for x in base.iterdir()):
            raise ValueError('目标专辑目录已存在')
        return base/folder

    def publish(self, params):
        with self.lock:
            job=self.get(params)
            if job['state'] not in ('awaiting','publish_failed'): raise ValueError('请先完成音频下载')
            names=params.get('names'); root=params.get('rootId'); rel=params.get('rel',''); cleanup=params.get('cleanup')
            if not isinstance(names,dict) or set(names)!={t['id'] for t in job['tracks']} or not isinstance(root,str) or not isinstance(rel,str) or type(cleanup) is not bool:
                raise ValueError('无效写入计划')
            plan=dict(rootId=root,rel=rel,folder=leaf(params.get('folder')),names={},cleanup=cleanup)
            used=set()
            for track in job['tracks']:
                stem=leaf(names[track['id']]); filename=stem+'.flac'
                key=normalize(track['subdir']+'/'+filename)
                if key in used: raise ValueError('文件名冲突')
                used.add(key); plan['names'][track['id']]=stem
            dest=self.destination(plan)
            updated_tracks=[{**track,'filename':plan['names'][track['id']]} for track in job['tracks']]
            self.transition(job,state='publish_queued',stage='tag',plan=plan,folder=plan['folder'],destination=str(dest),cleanup=cleanup,
                            progress=None,error='',completed=0,tracks=updated_tracks)
            self.kick(); return {'id':job['id']}

    def run(self):
        while True:
            with self.lock:
                job=next((j for j in sorted(self.jobs.values(),key=lambda j:j['created']) if j['state'] in ('queued','publish_queued')),None)
                if self.closed or job is None:
                    self.worker=None; return
                publishing=job['state']=='publish_queued'; stop=self.stop=Event(); self.active=job['id']
                cfg=dict(self.config)
                job.update(state='publishing' if publishing else 'downloading',error='',progress=None)
            try:
                with self.lock: self.save(job)
                if publishing:
                    self.publish_job(job,stop)
                    # Persist success before removing any originals.
                    with self.lock:
                        self.transition(job,state='completed',stage='done',completed=job['total'],progress=None,error='')
                    if job['cleanup']:
                        try:
                            for track in job['tracks']: self.raw_path(job,track).unlink(missing_ok=True)
                        except OSError:
                            with self.lock:
                                job['error']='成品已保存，部分原始音频未能清理'; self.save(job)
                    self.log(job,'Published: '+job['destination'])
                else:
                    self.download_job(job,cfg,stop)
                    with self.lock:
                        job.update(state='awaiting',stage='confirm',progress=None,error=''); self.save(job)
            except Cancelled:
                with self.lock:
                    job.update(state='awaiting' if publishing else 'paused',stage='confirm' if publishing else job['stage'],completed=job['total'] if publishing else job['completed'],progress=None,error='')
                    try: self.save(job)
                    except OSError: job['error']='任务状态未能保存，原始音频已保留'
            except Exception as exc:
                # Client errors contain no credentials or signed URLs; unexpected exceptions are summarized.
                message=str(exc) if isinstance(exc,(ValueError,ProviderError)) else type(exc).__name__
                with self.lock:
                    if job['state']!='completed': job.update(state='publish_failed' if publishing else 'download_failed',progress=None,error=message)
                    else: job['error']='成品已保存；工作目录记录或清理失败'
                    try: self.save(job); self.log(job,job['error'])
                    except OSError: pass
            finally:
                with self.lock: self.active=None; self.stop=None

    def raw_path(self,job,track): return self.workspace(job)/'.work'/'downloaded'/(track['id']+'.flac')
    def catalog(self,job): return json.loads((self.workspace(job)/'.evidence'/(job['album']['id']+'.json')).read_bytes())
    @staticmethod
    def check(stop):
        if stop.is_set(): raise Cancelled()

    def download_job(self, job, cfg, stop):
        require_credentials(cfg,True)
        if cfg['app_id']!=job['app_id']: raise ValueError('请恢复该任务使用的 App ID')
        root=self.workspace(job); data=self.catalog(job)
        with Client(cfg,stop,lambda text:self.log(job,text)) as client:
            with self.lock: job.update(stage='metadata',completed=sum(t['actual'] is not None for t in job['tracks'])); self.save(job)
            cover=root/'.evidence'/'cover.jpg'
            if not cover.is_file(): client.cover(data,cover)
            with self.lock: job.update(stage='audio'); self.save(job)
            for track in job['tracks']:
                self.check(stop)
                with self.lock:
                    if not self.raw_path(job,track).is_file() and track['actual'] is not None:
                        track['actual']=None; job['completed']=sum(t['actual'] is not None for t in job['tracks'])
                    job['progress']=None if track['actual'] else dict(trackId=track['id'],track=track['title'],bytes=0,total=0,speed=0,eta=None)
                def progress(count,total,speed):
                    with self.lock:
                        job['progress']=dict(trackId=track['id'],track=track['title'],bytes=count,total=total,speed=speed,
                                             eta=(total-count)/speed if speed>0 else None)
                info=client.download(track['id'],job['formatId'],self.raw_path(job,track),progress,inspect_audio)
                with self.lock:
                    track['actual']=info; job.update(completed=sum(t['actual'] is not None for t in job['tracks']),progress=None); self.save(job)
                self.log(job,f"Downloaded {track['id']}: {info['bits']}/{info['rate']}, {info['size']} bytes")
            with self.lock: job['folder']=default_folder(data,[t['actual'] for t in job['tracks']])

    def publish_job(self,job,stop):
        root=self.workspace(job); data=self.catalog(job); lookup={str(t['id']):t for t in tracks(data)}
        art=picture(root/'.evidence'/'cover.jpg')
        if art is None: raise ValueError('缺少封面，不能写入标签')
        plan=job['plan']
        # The immutable selection and names come from the confirmed plan, not from source tags.
        with tempfile.TemporaryDirectory(prefix='tag-',dir=root/'.work'/'tmp') as tmp:
            stage=Path(tmp); files=[]
            for index,track in enumerate(job['tracks']):
                self.check(stop)
                raw=self.raw_path(job,track)
                if inspect_audio(raw)!=track['actual']: raise ValueError('原始音频规格或长度发生变化')
                rel=Path(track['subdir'])/(plan['names'][track['id']]+'.flac'); target=stage/rel
                target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(raw,target)
                write_tags(target,pairs(values(data,lookup[track['id']]),TAG_ORDER),art)
                files.append(rel)
                with self.lock: job.update(completed=index+1); self.save(job)
            self.check(stop)
            with self.lock: job.update(stage='rename',completed=0); self.save(job)
            # Core lock prevents the library scanner from indexing a partial publication.
            while not self.library.lock.acquire(timeout=.2): self.check(stop)
            try:
                self.check(stop); dest=self.destination(plan)
                self.copy_publish(stage,dest,files,job,stop)
            finally: self.library.lock.release()

    def copy_publish(self,stage,dest,files,job,stop):
        # Cross-volume music libraries are supported. Reserve a new directory,
        # copy finished files under non-audio suffixes, then expose their names.
        # On normal failure remove only files/directories created by this operation.
        dest.mkdir(); directories=[dest]; created=[]; pending=[]
        try:
            for index,rel in enumerate(files):
                self.check(stop); final=dest/rel
                if final.parent!=dest and final.parent not in directories:
                    final.parent.mkdir(); directories.append(final.parent)
                partial=final.with_name(final.name+'.part')
                with partial.open('xb') as out:
                    created.append(partial)
                    with (stage/rel).open('rb') as src:
                        while chunk:=src.read(1024*1024):
                            self.check(stop); out.write(chunk)
                pending.append((partial,final))
                with self.lock: job.update(completed=index+1); self.save(job)
            self.check(stop)
            for partial,final in pending:
                if final.exists() or final.is_symlink(): raise ValueError('目标文件已存在')
                partial.rename(final); created.remove(partial); created.append(final)
            # The operation is committed: cancellation after this point must not undo it.
        except BaseException:
            for path in reversed(created):
                try: path.unlink(missing_ok=True)
                except OSError: pass
            for path in reversed(directories):
                try: path.rmdir()
                except OSError: pass
            raise

    def close(self):
        with self.lock:
            self.closed=True
            if self.stop is not None: self.stop.set()
            worker=self.worker
            for job in self.jobs.values():
                if job['state'] in ('queued','publish_queued'):
                    if job['state']=='queued': job['state']='paused'
                    else: job.update(state='awaiting',stage='confirm',completed=job['total'])
                    try: self.save(job)
                    except OSError: pass
        if worker is not None: worker.join()
        with self.lock: self.previews.clear(); self.bundle=None
