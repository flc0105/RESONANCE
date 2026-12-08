"""Album Organizer: immutable preview, editable source rules, and confirmed relocation."""
import copy
import json
import os
import re
import threading
import uuid
from collections import defaultdict
from pathlib import Path
from mutagen.flac import FLAC
from ...artwork import NAMES as COVER_NAMES
from ...sources import MORA_TRACK as TRACK, MORA_PRODUCT as PRODUCT
from ...file_locations import file_stamp, validate_locations, relocate_files
from ...library import EXT, atomic_json, norm
from ...media_paths import hidden_media_path
from ...lyrics import find_exact
from ...sources import first
from .metadata import OnlineMetadata
from .track_credits import match as match_track_metadata, TRACK_FIELDS
from ...track_meta import album_rows
from ...metadata_links import links_for
from .qobuz import QobuzMetadata
from ..qobuz.client import album_id as qobuz_album_id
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


def fields_of(audio):
    fields=defaultdict(list)
    for key,value in audio.tags or []:
        fields[norm(key)].append(str(value))
    return fields


def qobuz_tag_id(fields):
    comments=set()
    for value in fields.get('comment', []):
        if isinstance(value,str) and value.startswith('https://'):
            try: comments.add(qobuz_album_id(value))
            except ValueError: pass
    albumids=set(fields.get('albumid', [])) - {''}
    return next(iter(comments)) if len(comments)==1 and (not albumids or comments==albumids) else None


class AlbumOrganizer:
    def __init__(self,library):
        self.library=library
        directory=library.data/'extensions'/'organizer'
        self.settings_path=directory/'settings.json'
        if not self.settings_path.exists():
            config=json.loads(Path(__file__).with_name('settings.json').read_text(encoding='utf-8'))
            atomic_json(self.settings_path,{'rules':validate_rules(config['rules'])})
        qobuz=QobuzMetadata(library.data)
        self.metadata=OnlineMetadata(library.data, qobuz)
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
        self.actions={'settings.get':self.get_settings,'settings.save':self.save_settings,
                      'scan':self.scan,'preview':self.preview,'execute':self.execute,'report':self.report,
                      'metadata.context':self.metadata_context,'metadata.search':self.search_metadata,'metadata.fetch':self.fetch_metadata,
                      'qobuz.settings.get':qobuz.connection.get_settings,'qobuz.settings.save':qobuz.connection.save_settings,
                      'qobuz.settings.discover':qobuz.connection.discover,'qobuz.settings.test':qobuz.connection.test_connection}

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
        root_id,relative=params.get('rootId'),params.get('path')
        if not isinstance(root_id,str) or not root_id or not isinstance(relative,str):
            raise ValueError('请选择目录或音乐库')
        with self.lock:
            self._idle()
            self.snapshot=self.plan=None
            self.job=None
            root,_,directory=self.library.scan_targets(root_id,relative)[0]
            if not root['online'] or not directory.is_dir(): raise ValueError('音乐库离线')
            base=Path(root['path']); rules=self.get_settings({})['rules']
            grouped={}; errors=[]; owners=defaultdict(set)
            def failed(exc): errors.append(str(exc))
            for parent,dirs,files in os.walk(directory,followlinks=False,onerror=failed):
                dirs[:]=sorted(d for d in dirs if not hidden_media_path(d) and not (Path(parent)/d).is_symlink())
                for name in sorted(files):
                    path=Path(parent)/name
                    if hidden_media_path(name) or path.suffix.lower()!='.flac' or path.is_symlink(): continue
                    try:
                        stamp=file_stamp(path); audio=FLAC(path); fields=fields_of(audio)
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
                                              sources=set(),years=set(),specs=set(),catalogs=set(),trackIds=set(),qobuzIds=set(),files=[],warnings=[])
                        g=grouped[key]; owners[path.parent].add(g['id'])
                        g['sources'].add(source)
                        year=year_for(fields,source)
                        if year: g['years'].add(year)
                        info=audio.info
                        if not info.bits_per_sample or not info.sample_rate: raise ValueError('STREAMINFO 规格缺失')
                        g['specs'].add((info.bits_per_sample,info.sample_rate))
                        if first(fields,PRODUCT):g['catalogs'].add(first(fields,PRODUCT))
                        if first(fields,TRACK):g['trackIds'].add(first(fields,TRACK))
                        g['qobuzIds'].add(qobuz_tag_id(fields))
                        g['files'].append(dict(rel=rel,stamp=stamp,subpath=path.relative_to(groupbase).as_posix(),audio=True,copy=False))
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
                g['spec']=spec_label(g['specs'])
                g['count']=sum(f['audio'] for f in g['files'])
                g['catalogs']=sorted(g['catalogs']);g['trackIds']=sorted(g['trackIds'])
                if len(g['qobuzIds'])==1 and None not in g['qobuzIds']:g['qobuzId']=next(iter(g['qobuzIds']))
                del g['qobuzIds']
                g['warnings']=list(dict.fromkeys(g['warnings']))
                g['base']=g['base'].relative_to(base).as_posix()
                del g['sources'],g['years'],g['specs']
            groups=sorted((g for g in grouped.values() if g['count']),key=lambda g:(g['artist'].casefold(),g['album'].casefold(),g['base']))
            sid=uuid.uuid4().hex
            destination={'rootId':root_id,'rel':str(Path(relative).parent) if relative else ''}
            if destination['rel']=='.':destination['rel']=''
            self.snapshot={'id':sid,'root':root_id,'path':relative,'groups':groups,'errors':errors}
            return {'id':sid,'groups':[{k:v for k,v in g.items() if k!='files'} for g in groups], 'errors':errors,
                    'roots':self.library.roots(),'destination':destination}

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

    def metadata_context(self,params):
        if 'albumId' not in params:
            g=self._group(params)
            return {k:g[k] for k in ('artist','album','catalogs','trackIds','qobuzId') if k in g}
        album_id=params['albumId']
        if not isinstance(album_id,str) or not album_id:
            raise ValueError('请选择专辑')
        with self.library.db() as c:
            links=links_for(c,album_id)
            rows=c.execute('SELECT albumartist,album,tags FROM tracks WHERE album_id=? AND available=1 ORDER BY disc,track,rel',(album_id,)).fetchall()
        if not rows: raise KeyError('专辑不存在')
        catalogs,ids=set(),set()
        qobuz_ids=[]
        for row in rows:
            fields=defaultdict(list)
            for key,value in json.loads(row['tags'] or '[]'):
                fields[norm(key)].append(value)
                if norm(key)==PRODUCT and value: catalogs.add(value)
                if norm(key)==TRACK and value: ids.add(value)
            qobuz_ids.append(qobuz_tag_id(fields))
        result=dict(artist=rows[0]['albumartist'],album=rows[0]['album'],catalogs=sorted(catalogs),trackIds=sorted(ids),links=links)
        if qobuz_ids[0] and len(set(qobuz_ids))==1: result['qobuzId']=qobuz_ids[0]
        return result

    def search_metadata(self,params):
        self.metadata_context(params)
        return self.metadata.search(params)

    def fetch_metadata(self,params):
        result=self.metadata.candidate(params,self.metadata_context(params))
        field = TRACK_FIELDS.get(params.get('field')) if isinstance(params.get('field'), str) else None
        if field:
            genres = None
            if field == 'genre':
                try:
                    genres, origin = self.metadata.apple.localized_track_genres(result['url'], self.metadata.cache, params.get('refresh') is True)
                    if origin == 'online':
                        result['cacheOrigin'] = 'online'
                except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
                    raise ValueError(f'Apple Music 英文曲目分类获取失败：{exc}') from None
            with self.library.db() as c:
                rows=album_rows(c,params.get('albumId'))
                ids={}
                for row in rows:
                    fields=defaultdict(list)
                    for key,value in json.loads(row['tags'] or '[]'):
                        fields[norm(key)].append(value)
                    ids[row['id']]=qobuz_tag_id(fields)
                result['trackCredits']=match_track_metadata(params['provider'],result,rows,self.library.artists.rules.protected,ids,field=field,localized_genres=genres)
                result['trackField']=params['field']
        return result

    def preview(self,params):
        with self.lock:
            self._idle()
            self.plan=None
            snap=self._snapshot(params)
            dest=params.get('destination'); edits=params.get('edits',{})
            if not isinstance(dest,dict) or not isinstance(dest.get('rootId'),str) or not isinstance(dest.get('rel'),str) or not isinstance(edits,dict):
                raise ValueError('无效整理参数')
            target,_,target_dir=self.library.scan_targets(dest['rootId'],dest['rel'])[0]
            if not target['online'] or not target_dir.is_dir(): raise ValueError('目标音乐库离线')
            target_stat=target_dir.stat(); target_stamp=[target_stat.st_dev,target_stat.st_ino]
            groups=[]; errors=list(snap['errors']); dirs=defaultdict(list)
            root=self.library.get_root(snap['root'])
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
                        entry=dict(root=snap['root'],rel=f['rel'],target_root=target['id'],target=(rel/f['subpath']).as_posix(),stamp=f['stamp'],copy=f['copy'],target_base=dest['rel'],target_stamp=target_stamp)
                        row['files'].append(entry)
                    with self.library.db() as c:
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
                    with self.library.db() as c:validate_locations(self.library,[f for g in groups for f in g['files']],c)
            except (OSError,ValueError,KeyError) as exc:errors.append(str(exc))
            ready=bool(groups) and not errors and not any(g['error'] for g in groups)
            result={'id':uuid.uuid4().hex,'ready':ready,'groups':groups,'errors':errors,'destination':dest,
                    'sourcePath':str(Path(root['path'])/snap['path']), 'targetPath':str(target_dir)}
            if ready:self.plan=copy.deepcopy(result)
            return result

    def execute(self,params):
        with self.lock:
            self._idle()
            if not self.plan or self.plan['id']!=params.get('planId'):
                raise ValueError('请先生成有效整理预览')
            plan=self.plan; self.plan=None
            with self.library.db() as c:validate_locations(self.library,[f for g in plan['groups'] for f in g['files']],c)
            self.job=dict(id=uuid.uuid4().hex,scope={'rootId':self.snapshot['root'],'path':self.snapshot['path']},state='running',total=len(plan['groups']),completed=0,results=[],current='',error='')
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
