"""Collections HTTP endpoints."""
from flask import Blueprint, request, jsonify
from backend.api.http import body
from backend.collections.exchange import export_collection, preview_import, import_collection, MAX_FILE_BYTES


def create_blueprint(lib):
    bp = Blueprint('collections', __name__)

    @bp.get('/api/collection')
    def collection(): return jsonify(lib.collections.state())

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
        return jsonify(import_collection(lib,v.get('target'),v.get('track_ids'),name=v.get('name'),playlist_id=v.get('playlist_id')))

    return bp
