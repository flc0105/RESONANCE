"""Album Organizer: immutable preview, editable source rules, and confirmed relocation."""
from . import repository as repo
import copy
import json
import os
import re
import threading
import uuid
from collections import defaultdict
from pathlib import Path
from mutagen.flac import FLAC
from backend.media.artwork import NAMES as COVER_NAMES
from backend.media.audio_info import read_audio
from backend.library.local_music import LocalRelease
from backend.library.locations import file_stamp, validate_locations, relocate_files
from backend.media.formats import EXT
from backend.core.json_store import atomic_json
from backend.core.text import norm
from backend.core.identity import ident
from ..catalog.identifiers import product_ref, links_for
from backend.library.paths import hidden_media_path
from backend.media.lyrics import find_exact
from backend.library.sources import first
from ..catalog.metadata import OnlineMetadata
from ..catalog.contracts import MetadataAction
from ..contracts import SettingsAction
from ..catalog.results import wire_results
from ..catalog.track_credits import isrc_preview
from ..catalog.product_facts import ProductFacts
from .rules import source_for, source_label, validate_rules, year_for, year_of


def folder_name(value):
    if not isinstance(value,str): raise ValueError('无效目录名')
    name=re.sub(r'[\x00-\x1f\x7f/\\:*?"<>|]', '_', value).strip(' .')
    if not name or len(name.encode('utf-8'))>240 or re.fullmatch(r'(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?', name,re.I):
        raise ValueError('目录名为空、过长或属于保留名称')
    return name


def spec_label(specs):
    # Keep the collection's 44.1 kHz shorthand 44, like the existing Qobuz naming.
    return '+'.join(f'{bits}-{rate//1000}' for bits,rate in sorted(set(specs)))


def album_base(path):
    if re.fullmatch(r'(?:CD|Disc|Disk)[ _-]*\d+',path.parent.name,re.I):
        return path.parent.parent
    return path.parent


class AlbumOrganizer:
    def __init__(self,library):
        self.library=library
        directory=library.data/'extensions'/'organizer'
        self.settings_path=directory/'settings.json'
        if not self.settings_path.exists():
            config=json.loads(Path(__file__).with_name('settings.json').read_text(encoding='utf-8'))
            atomic_json(self.settings_path,{'rules':validate_rules(config['rules'])})
        self._metadata = None
        self.plan_path=directory/'last-plan.json'
        self.job_path=directory/'last-job.json'
        self.lock=threading.RLock()
        self.snapshot=None
        self.plan=None
        try:self.job=json.loads(self.job_path.read_text(encoding='utf-8'))
        except FileNotFoundError:self.job=None
        if self.job and self.job['state']=='running':
            self.job.update(state='failed',error='整理曾中断，请核对源文件和目标文件；完整执行计划保留在服务端。')
            self._save_job()
        self.worker=None
        self.closed=False
        self.actions={SettingsAction.GET:self.get_settings,SettingsAction.SAVE:self.save_settings,
                      'scan':self.scan,'preview':self.preview,'execute':self.execute,'report':self.report,
                      MetadataAction.CONTEXT:self.metadata_context,MetadataAction.SEARCH:self.search_metadata,MetadataAction.FETCH:self.fetch_metadata}

    @property
    def metadata(self):
        with self.lock:
            if self._metadata is None:
                self._metadata = OnlineMetadata(self.library.data)
            return self._metadata

    def close(self):
        with self.lock:
            self.closed=True
            worker=self.worker
        if worker: worker.join()
        with self.lock: self.snapshot=self.plan=None

    def _save_job(self):
        atomic_json(self.job_path,self.job)

    def _idle(self):
        if self.closed or (self.worker and self.worker.is_alive()):
            raise ValueError('整理任务正在运行或插件已关闭')

    def get_settings(self,params):
        with self.lock:
            config=json.loads(self.settings_path.read_text(encoding='utf-8'))
            return {'rules':validate_rules(config['rules'])}

    def save_settings(self,params):
        rules=validate_rules(params.get('rules'))
        with self.lock:
            self._idle()
            atomic_json(self.settings_path,{'rules':rules})
            self.snapshot=self.plan=None
        return {'rules':rules}

    def scan(self,params):
        library_id,relative=params.get('library_id'),params.get('path')
        if not isinstance(library_id,str) or not library_id or not isinstance(relative,str):
            raise ValueError('请选择目录或音乐库')
        with self.lock:
            self._idle()
            self.snapshot=self.plan=None
            self.job=None
            library_row,_,directory=self.library.scanner.scan_targets(library_id,relative)[0]
            if not library_row['online'] or not directory.is_dir(): raise ValueError('音乐库离线')
            base=Path(library_row['path']); rules=self.get_settings({})['rules']
            grouped={}; errors=[]; owners=defaultdict(set)
            def failed(exc): errors.append(str(exc))
            for parent,dirs,files in os.walk(directory,followlinks=False,onerror=failed):
                dirs[:]=sorted(d for d in dirs if not hidden_media_path(d) and not (Path(parent)/d).is_symlink())
                for name in sorted(files):
                    path=Path(parent)/name
                    if hidden_media_path(name) or path.suffix.lower()!='.flac' or path.is_symlink(): continue
                    try:
                        stamp=file_stamp(path); audio=read_audio(FLAC(path),path,stamp[2]); fields=audio.fields
                        if file_stamp(path)!=stamp: raise ValueError('读取期间文件发生变化')
                        rel=path.relative_to(base).as_posix()
                        source=source_for(fields,rules)
                        artist=first(fields,'albumartist') or first(fields,'album artist') or first(fields,'artist') or 'Unknown Artist'
                        album=first(fields,'album') or 'Unknown Album'
                        # One editable album per directory and album identity. Per-track tags
                        # can disagree or be absent; they are evidence, not grouping keys.
                        groupbase=album_base(path)
                        # If only a CD subdirectory is selected, never add files outside that scope.
                        if not groupbase.is_relative_to(directory): groupbase=directory
                        key=(groupbase,artist,album)
                        if key not in grouped:
                            grouped[key]=dict(id=uuid.uuid4().hex,artist=artist,album=album,base=groupbase,
                                              sources=set(),years=set(),files=[],warnings=[],release=LocalRelease(artist,album,first_tag_only=True))
                        g=grouped[key]; owners[path.parent].add(g['id'])
                        g['sources'].add(source)
                        year=year_for(fields,source)
                        if year: g['years'].add(year)
                        track=audio.track
                        if not track['bits'] or not track['rate']: raise ValueError('STREAMINFO 规格缺失')
                        g['files'].append(dict(rel=rel,stamp=stamp,subpath=path.relative_to(groupbase).as_posix(),audio=True,copy=False))
                        # Preserve scan-time evidence even for files not yet indexed by Library.
                        g['release'].add(dict(id=ident(library_id,rel), source=source, albumartist=artist, album=album, **track), fields)
                    except Exception as exc: errors.append(f'{path.relative_to(base)}：{exc}')
            # Companion files are explicitly represented in the preview. Copy shared cover art;
            # move only unambiguous, same-stem LRC. Other files and source directories are left alone.
            for g in grouped.values():
                seen=set(); companions=[]
                for f in g['files']:
                    path=base/f['rel']; sub=Path(f['subpath'])
                    try:
                        directory_audio=[p for p in path.parent.iterdir() if not hidden_media_path(p.name) and p.is_file() and p.suffix.lower() in EXT]
                        lrc=find_exact(path.parent,path.stem+'.lrc')
                        if lrc is not None:
                            if sum(norm(p.stem)==norm(path.stem) for p in directory_audio)==1:
                                companions.append((lrc,sub.with_name(lrc.name),False))
                            else:g['warnings'].append(f'歌词归属不明确，保留：{lrc.name}')
                        only_group=len(owners[path.parent])==1 and all(p.suffix.lower()=='.flac' and not p.is_symlink() for p in directory_audio)
                        if only_group:
                            for name in COVER_NAMES:
                                cover=path.parent/name
                                if cover.is_file() and not cover.is_symlink():
                                    # On case-insensitive filesystems the same cover may have two names.
                                    companions.append((cover,sub.parent/name,True)); break
                        elif any((path.parent/n).is_file() for n in COVER_NAMES):
                            g['warnings'].append('共享封面归属不明确，保留在原目录')
                    except OSError as exc:errors.append(str(exc))
                for path,sub,copy_file in companions:
                    if path in seen:continue
                    seen.add(path)
                    try:g['files'].append(dict(rel=path.relative_to(base).as_posix(),stamp=file_stamp(path),subpath=sub.as_posix(),audio=False,copy=copy_file))
                    except (OSError,ValueError) as exc:errors.append(str(exc))
                g['source']=next(iter(g['sources'])) if len(g['sources'])==1 else ''
                if len(g['sources'])>1:
                    g['warnings'].append('专辑内来源不一致，请确认来源：'+' / '.join(sorted(source or '未识别' for source in g['sources'])))
                g['year']=next(iter(g['years'])) if len(g['years'])==1 and len(g['sources'])==1 else ''
                if len(g['years'])>1:g['warnings'].append('标签年份不一致，请确认发行年份')
                g['localContext'] = g.pop('release').context()
                tracks = g['localContext']['trackRows']
                g['spec']=spec_label((r['bits'],r['rate']) for r in tracks)
                g['count']=len(tracks)
                g['warnings']=list(dict.fromkeys(g['warnings']))
                g['base']=g['base'].relative_to(base).as_posix()
                del g['sources'],g['years']
            groups=sorted((g for g in grouped.values() if g['count']),key=lambda g:(g['artist'].casefold(),g['album'].casefold(),g['base']))
            sid=uuid.uuid4().hex
            destination={'library_id':library_id,'rel':str(Path(relative).parent) if relative else ''}
            if destination['rel']=='.':destination['rel']=''
            self.snapshot={'id':sid,'library_id':library_id,'path':relative,'groups':groups,'errors':errors}
            return {'id':sid,'groups':[{**{k:v for k,v in g.items() if k not in ('files','localContext')},
                                        **{k:v for k,v in g['localContext'].items() if k != 'trackRows'}} for g in groups], 'errors':errors,
                    'libraries':self.library.settings.enabled_libraries(),'destination':destination}

    def _snapshot(self,params):
        if not self.snapshot or params.get('scanId')!=self.snapshot['id']:
            raise ValueError('预览已失效，请重新扫描')
        return self.snapshot

    def _group(self,params):
        with self.lock:
            snap=self._snapshot(params)
            group=next((g for g in snap['groups'] if g['id']==params.get('groupId')),None)
            if not group: raise ValueError('专辑已变化，请重新扫描')
            return copy.deepcopy(group)

    def metadata_context(self,params, *, include_tracks=False):
        with self.lock:
            g=self._group(params)
            library_id=self._snapshot(params)['library_id']
        local={k:v for k,v in g['localContext'].items() if include_tracks or k != 'trackRows'}
        # Only reuse a confirmed link when every scanned audio file belongs
        # to the same indexed album. Unindexed/ambiguous groups stay manual.
        with self.library.database.connect() as c:
            rows=[repo.indexed_release(c,ident(library_id,f['rel'])) for f in g['files'] if f['audio']]
            if rows and all(r and r['album']==g['album'] and r['albumartist']==g['artist'] for r in rows):
                ids={r['album_id'] for r in rows}
                if len(ids)==1:
                    links={p:ref for p,ref in links_for(c,next(iter(ids)),self.metadata.registry).items()
                           if not self.metadata.registry.is_supplemental(p)}
                    if links:local['links']=links
        local['providers']=self.metadata.registry.ids()
        local['providerDetails']=self.metadata.registry.describe()
        local['registrySignature']=self.metadata.registry.signature()
        return local

    def search_metadata(self,params):
        local=self.metadata_context(params, include_tracks=True)
        return self.metadata.search({'provider':params.get('provider'),'keyword':params.get('keyword')},local)

    def fetch_metadata(self,params):
        with self.lock:
            local=self.metadata_context(params, include_tracks=True)
            rows=local['trackRows']
        request={k:params.get(k) for k in ('provider','url','refresh')}
        provider=request['provider']
        linked=local.get('links',{}).get(provider)
        if linked and product_ref(provider,request['url'],self.metadata.registry)==linked:
            request['field']='identifiers'  # Reuse the confirmed product's raw cache.
        product = ProductFacts(self.metadata.registry.get(self.metadata.provider(request)))
        result=self.metadata.candidate(request,local,product=product)
        result.update(isrc_preview(self.metadata, provider, result, rows, product=product))
        return wire_results(result)

    def preview(self,params):
        with self.lock:
            self._idle()
            self.plan=None
            snap=self._snapshot(params)
            dest=params.get('destination'); edits=params.get('edits',{})
            if not isinstance(dest,dict) or not isinstance(dest.get('library_id'),str) or not isinstance(dest.get('rel'),str) or not isinstance(edits,dict):
                raise ValueError('无效整理参数')
            target,_,target_dir=self.library.scanner.scan_targets(dest['library_id'],dest['rel'])[0]
            if not target['online'] or not target_dir.is_dir(): raise ValueError('目标音乐库离线')
            target_stat=target_dir.stat(); target_stamp=[target_stat.st_dev,target_stat.st_ino]
            groups=[]; errors=list(snap['errors']); dirs=defaultdict(list)
            library_row=self.library.settings.get_library(snap['library_id'])
            for group in snap['groups']:
                e=edits.get(group['id'],{})
                if not isinstance(e,dict):raise ValueError('无效专辑设置')
                row={k:group[k] for k in ('id','artist','album','count','warnings','spec','base')}
                row.update(year=e.get('year',group['year']),source=e.get('source',group['source']),files=[],error='')
                try:
                    source=source_label(row['source']); row['source']=source
                    year=row['year']
                    if not isinstance(year,str) or len(year)!=4 or year_of(year)!=year: raise ValueError('请填写四位发行年份')
                    name=e.get('folder') or folder_name(f"{group['artist']} - {group['album']} ({year}) [{source}] [FLAC {group['spec']}]")
                    if folder_name(name)!=name: raise ValueError('请修正目标目录名中的非法字符')
                    row['folder']=name
                    rel=Path(dest['rel'])/name
                    dirs[norm(rel.as_posix())].append(row)
                    for f in group['files']:
                        entry=dict(library_id=snap['library_id'],rel=f['rel'],target_library_id=target['id'],target=(rel/f['subpath']).as_posix(),stamp=f['stamp'],copy=f['copy'],target_base=dest['rel'],target_stamp=target_stamp)
                        row['files'].append(entry)
                    with self.library.database.connect() as c:
                        moves=validate_locations(self.library,row['files'],c)
                    moving={id(entry) for entry, *_ in moves}
                    for entry in row['files']: entry['unchanged']=id(entry) not in moving
                except (OSError,ValueError,KeyError) as exc:row['error']=str(exc)
                groups.append(row)
            for rows in dirs.values():
                if len(rows)>1:
                    for row in rows:row['error']='多个发行指向同一目标目录，请修改目录名称'
            # A plan may not overwrite a source or move it to two destinations.
            try:
                if not errors and not any(g['error'] for g in groups):
                    with self.library.database.connect() as c:validate_locations(self.library,[f for g in groups for f in g['files']],c)
            except (OSError,ValueError,KeyError) as exc:errors.append(str(exc))
            ready=bool(groups) and not errors and not any(g['error'] for g in groups)
            result={'id':uuid.uuid4().hex,'ready':ready,'groups':groups,'errors':errors,'destination':dest,
                    'sourcePath':str(Path(library_row['path'])/snap['path']), 'targetPath':str(target_dir)}
            if ready:self.plan=copy.deepcopy(result)
            return result

    def execute(self,params):
        with self.lock:
            self._idle()
            if not self.plan or self.plan['id']!=params.get('planId'):
                raise ValueError('请先生成有效整理预览')
            plan=self.plan; self.plan=None
            with self.library.database.connect() as c:validate_locations(self.library,[f for g in plan['groups'] for f in g['files']],c)
            self.job=dict(id=uuid.uuid4().hex,scope={'library_id':self.snapshot['library_id'],'path':self.snapshot['path']},state='running',total=len(plan['groups']),completed=0,results=[],current='',error='')
            # Record confirmed paths before the first mutation; a restarted process
            # reports interruption rather than guessing which filesystem operations committed.
            atomic_json(self.plan_path,plan)
            self._save_job()
            self.worker=threading.Thread(target=self._run,args=(plan,),daemon=True)
            self.worker.start()
            return copy.deepcopy(self.job)

    def _run(self,plan):
        try:
            for group in plan['groups']:
                with self.lock:
                    self.job['current']=group['folder']
                    self._save_job()
                result=relocate_files(self.library,group['files'])
                with self.lock:
                    self.job['results'].append(dict(folder=group['folder'],**result))
                    self.job['completed']+=1
                    self._save_job()
            with self.lock:
                self.job.update(state='completed',current='')
                self._save_job()
        except Exception as exc:
            with self.lock:
                self.job.update(state='failed',error=str(exc))
                try:self._save_job()
                except OSError as log_error:self.job['error']+=f'；无法保存执行记录：{log_error}'

    def report(self,params):
        with self.lock:return copy.deepcopy(self.job)


create = AlbumOrganizer
