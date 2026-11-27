from io import BytesIO
from flask import Blueprint,request,jsonify,send_file
from .reader import Conflict
from .service import Manager

def blueprint(lib):
    bp=Blueprint('flac_manager',__name__,url_prefix='/api/flac-manager'); manager=Manager(lib)
    @bp.errorhandler(Conflict)
    def conflict(e): return jsonify(error=str(e)),409
    def body():
        # Image uploads are base64 JSON, limited to this feature. Other routes retain 1 MiB limit.
        request.max_content_length=32*1024*1024
        v=request.get_json()
        if not isinstance(v,dict): raise ValueError('Expected JSON object')
        return v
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
    @bp.get('/files')
    def files(): return jsonify(items=manager.files(**{k:request.args.get(k) for k in ('scope','id','album','root','folder')}))
    @bp.get('/<id>')
    def inspect(id): return jsonify(manager.inspect(id))
    @bp.get('/<id>/picture/<int:index>')
    def image(id,index):
        meta,data=manager.image(id,index,request.args.get('token'))
        # Only raster MIME types may be displayed inline; other types download as binary.
        safe=meta['mime'] in ('image/jpeg','image/png','image/gif','image/webp')
        suffix={'image/jpeg':'.jpg','image/png':'.png','image/gif':'.gif','image/webp':'.webp'}.get(meta['mime'],'.bin')
        return send_file(BytesIO(data),mimetype=meta['mime'] if safe else 'application/octet-stream',as_attachment=not safe or request.args.get('download')=='1',download_name='picture-'+str(index)+suffix)
    @bp.get('/<id>/directory-artwork')
    def directory_artwork(id):
        meta,data=manager.directory_artwork(id,request.args.get('token'))
        if request.args.get('image')!='1': return jsonify(meta=meta)
        if meta is None: raise FileNotFoundError('No directory artwork')
        return send_file(BytesIO(data),mimetype=meta['mime'],as_attachment=request.args.get('download')=='1',download_name=meta['name'])
    @bp.post('/<id>/checksums')
    def checksums(id):
        v=body(); return jsonify(manager.checksums(id,v.get('token'),v.get('verify') is True))
    @bp.post('/preview')
    def preview(): return jsonify(manager.preview(edits(body())))
    @bp.post('/save')
    def save():
        v=body(); return jsonify(manager.save(edits(v),v.get('token'),v.get('confirmed')))
    return bp
