"""Folders HTTP endpoints."""
from flask import Blueprint, request, jsonify, current_app
from backend.api.http import body
from backend.library.locations import manage_location, RelocationRecoveryError


def create_blueprint(lib):
    bp = Blueprint('folders', __name__)

    @bp.get('/api/folders/<library_id>')
    def folder(library_id):
        params=request.args.to_dict()
        return jsonify(lib.folders.folder(library_id,params.pop('path',''),**params))

    @bp.post('/api/folders/operate')
    def folder_operate():
        try: return jsonify(manage_location(lib,body()))
        except RelocationRecoveryError as e:
            current_app.logger.exception('File relocation recovery incomplete')
            return jsonify(error=str(e)),500
        except (PermissionError,FileNotFoundError,NotADirectoryError): raise
        except OSError as e: return jsonify(error='文件操作失败：'+(e.strerror or str(e))),400

    return bp
