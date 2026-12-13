"""Filesystem browsing and indexed folder summaries."""
import os
from pathlib import Path, PurePosixPath
from backend.core.text import norm
from backend.library.paths import hidden_media_path, safe_path


class FolderBrowser:
    def __init__(self, library):
        self.library = library

    def folder(self,root,rel='',q=''):
        p=safe_path(self.library.settings.get_root(root)['path'],rel)
        if not p.is_dir(): raise ValueError('Not a directory')
        if q.strip(): return self.search_folder(root,rel,p,norm(q.strip()))
        entries=[]
        prefix=rel.rstrip('/')+'/' if rel else ''
        # Summarize indexed, available audio recursively in one database read.
        # No recursive disk walk or Mutagen parsing on folder expansion.
        totals={}
        with self.library.database.connect() as c:
            c.execute('BEGIN')
            rows=c.execute("SELECT rel,size FROM tracks WHERE root=? AND available=1 AND substr(rel,1,?)=?",(root,len(prefix),prefix))
            for row in rows:
                suffix=row['rel'][len(prefix):]
                if hidden_media_path(suffix): continue
                head,sep,_=suffix.partition('/')
                if sep:
                    count,size=totals.get(head,(0,0))
                    totals[head]=(count+1,size+(row['size'] or 0))
            rows=c.execute("SELECT * FROM tracks WHERE root=? AND available=1 AND substr(rel,1,?)=? AND instr(substr(rel,?),'/')=0",(root,len(prefix),prefix,len(prefix)+1)).fetchall()
            tracks={r['rel']:r for r in self.library.queries.public_tracks(c,rows)}
        for f in sorted((x for x in p.iterdir() if not hidden_media_path(x.name) and not x.is_symlink()),key=lambda x:(not x.is_dir(),norm(x.name))):
            path=(Path(rel)/f.name).as_posix(); entry={'name':f.name,'rel':path,'directory':f.is_dir()}
            if entry['directory']:
                count,size=totals.get(f.name,(0,0));entry.update(music_count=count,music_size=size)
            if path in tracks: entry['track']=tracks[path]
            entries.append(entry)
        return entries

    def search_folder(self,root,rel,directory,keyword):
        # Search the real directory tree without following links or reading audio metadata.
        prefix=rel.rstrip('/')+'/' if rel else ''
        tracks={}; totals={}
        with self.library.database.connect() as c:
            c.execute('BEGIN')
            rows=[row for row in c.execute('SELECT * FROM tracks WHERE root=? AND available=1 AND substr(rel,1,?)=?',(root,len(prefix),prefix)) if not hidden_media_path(row['rel'])]
            for row in self.library.queries.public_tracks(c,rows):
                tracks[row['rel']]=row
                for parent in PurePosixPath(row['rel']).parents:
                    key=str(parent)
                    if key=='.' or key==rel: break
                    count,size=totals.get(key,(0,0));totals[key]=(count+1,size+(row['size'] or 0))
        def fail(error): raise error
        entries=[]
        for current,dirs,files in os.walk(directory,followlinks=False,onerror=fail):
            dirs[:]=[name for name in dirs if not hidden_media_path(name) and not (Path(current)/name).is_symlink()]
            for name,is_dir in [(name,True) for name in dirs]+[(name,False) for name in files]:
                f=Path(current)/name
                if hidden_media_path(name) or f.is_symlink() or keyword not in norm(name): continue
                path=(Path(rel)/f.relative_to(directory)).as_posix()
                entry={'name':name,'rel':path,'directory':is_dir}
                if is_dir:
                    count,size=totals.get(path,(0,0));entry.update(music_count=count,music_size=size)
                elif path in tracks: entry['track']=tracks[path]
                entries.append(entry)
        return sorted(entries,key=lambda x:(not x['directory'],norm(x['rel']),x['rel']))
