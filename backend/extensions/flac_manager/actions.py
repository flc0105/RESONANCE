"""FLAC editing through the common extension dispatch; no independent routes."""
import base64
from backend.media.flac.reader import Conflict
from .service import Manager


def edits(v):
    result=v.get('edits'); images=v.get('images',[])
    if not isinstance(result,list) or not isinstance(images,list): raise ValueError('Invalid edits')
    for e in result:
        if not isinstance(e,dict) or not isinstance(e.get('changes'),dict): raise ValueError('Invalid edit')
        pictures=[e['changes'].get('picture')]
        layout=e['changes'].get('layout',[])
        if not isinstance(layout,list): raise ValueError('Invalid layout')
        pictures.extend(b.get('picture') for b in layout if isinstance(b,dict))
        for p in pictures:
            if isinstance(p,dict) and 'upload' in p:
                i=p.pop('upload')
                if type(i)!=int or not 0<=i<len(images): raise ValueError('Invalid upload')
                p['data']=images[i]
    return result


def image_result(mime, filename, data):
    return dict(mime=mime, filename=filename, base64=base64.b64encode(data).decode('ascii'))


class FlacManager:
    action_limits = {'preview':32*1024*1024, 'save':32*1024*1024}

    def __init__(self, library):
        self.manager=Manager(library)
        self.actions={name:self._action(handler) for name,handler in (
            ('files',self.files), ('inspect',self.inspect), ('picture',self.picture),
            ('directory-artwork',self.directory_artwork), ('checksums',self.checksums),
            ('preview',self.preview), ('save',self.save))}

    @staticmethod
    def _action(handler):
        def call(params):
            try: return handler(params)
            except Conflict as exc:
                from werkzeug.exceptions import Conflict as HTTPConflict
                raise HTTPConflict(description=str(exc)) from exc
        return call

    def files(self,p):
        return dict(items=self.manager.files(**{k:p.get(k) for k in ('scope','id','album','library_id','folder')}))

    def inspect(self,p): return self.manager.inspect(p.get('id'))

    def picture(self,p):
        index=p.get('index')
        if type(index) is not int: raise ValueError('Invalid picture block')
        meta,data=self.manager.image(p.get('id'),index,p.get('token'))
        suffix={'image/jpeg':'.jpg','image/png':'.png','image/gif':'.gif','image/webp':'.webp'}.get(meta['mime'])
        return image_result(meta['mime'] if suffix else 'application/octet-stream', 'picture-'+str(index)+(suffix or '.bin'),data)

    def directory_artwork(self,p):
        meta,data=self.manager.directory_artwork(p.get('id'),p.get('token'))
        if p.get('image') is not True: return dict(meta=meta)
        if meta is None: raise FileNotFoundError('No directory artwork')
        return image_result(meta['mime'],meta['name'],data)

    def checksums(self,p): return self.manager.checksums(p.get('id'),p.get('token'),p.get('verify') is True)
    def preview(self,p): return self.manager.preview(edits(p))
    def save(self,p): return self.manager.save(edits(p),p.get('token'),p.get('confirmed'))
    def close(self): pass  # All writes are synchronous and drained by ExtensionState.
