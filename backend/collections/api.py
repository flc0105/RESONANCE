"""Collections HTTP endpoints."""
from flask import Blueprint, request, jsonify
from backend.web.http import body
from backend.collections.exchange import export_collection, preview_import, MAX_FILE_BYTES


def create_blueprint(lib):
    bp = Blueprint('collections', __name__)

    @bp.put('/api/albums/<album_id>/favorite')
    def album_favorite(album_id): return jsonify(lib.collections.favorite_album(album_id,body().get('favorite')))

    @bp.get('/api/collection')
    def collection(): return jsonify(lib.collections.state())

    @bp.put('/api/favorites/<id>')
    def favorite(id): return jsonify(lib.collections.favorite(id,body().get('favorite')))

    @bp.post('/api/play-events')
    def play_event():
        v=body(); return jsonify(lib.collections.record(v.get('track_id'),v.get('session_id'),v.get('segments')))

    @bp.get('/api/collection/export')
    def collection_export():
        return jsonify(export_collection(lib,request.args.get('target'),request.args.get('playlist_id',type=int),request.args.get('format'),request.args.get('sort','')))

    @bp.post('/api/collection/import/preview')
    def collection_import_preview():
        request.max_content_length=MAX_FILE_BYTES+65536
        file=request.files.get('file')
        if file is None: raise ValueError('请选择导入文件')
        raw=file.read(MAX_FILE_BYTES+1)
        if len(raw)>MAX_FILE_BYTES: raise ValueError('导入文件不能超过 16 MiB')
        try: text=raw.decode('utf-8-sig')
        except UnicodeDecodeError: raise ValueError('导入文件必须使用 UTF-8 编码') from None
        return jsonify(preview_import(lib,text,request.form.get('format'),request.form.get('mode')))

    @bp.post('/api/collection/import')
    def collection_import():
        v=body()
        return jsonify(lib.playlists.import_collection(v.get('target'),v.get('track_ids'),name=v.get('name'),playlist_id=v.get('playlist_id')))

    @bp.get('/api/playlists')
    def playlists(): return jsonify(lib.playlists.list())

    @bp.post('/api/playlists')
    def create_playlist(): return jsonify(lib.playlists.create_playlist(body().get('name',''))),201

    @bp.get('/api/playlists/<int:id>')
    def playlist(id): return jsonify(lib.playlists.get(id))

    @bp.patch('/api/playlists/<int:id>')
    def rename(id): lib.playlists.rename_playlist(id,body().get('name','')); return jsonify(lib.playlists.get(id))

    @bp.delete('/api/playlists/<int:id>')
    def delete(id): lib.playlists.delete_playlist(id); return jsonify(ok=True)

    @bp.post('/api/playlists/<int:id>/items')
    def add(id): lib.playlists.add_items(id,body().get('track_ids')); return jsonify(lib.playlists.get(id))

    @bp.delete('/api/playlists/<int:id>/items')
    def remove_items(id): lib.playlists.remove_items(id,body().get('item_ids')); return jsonify(lib.playlists.get(id))

    @bp.delete('/api/playlists/<int:id>/items/<int:item>')
    def remove(id,item): lib.playlists.remove_item(id,item); return jsonify(lib.playlists.get(id))

    @bp.put('/api/playlists/<int:id>/order')
    def reorder(id): lib.playlists.reorder(id,body().get('item_ids')); return jsonify(lib.playlists.get(id))

    return bp
