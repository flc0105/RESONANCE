"""Waveform HTTP endpoints."""
from flask import Blueprint, jsonify
from backend.media.waveform import WaveformBusy


def create_blueprint(waveforms):
    bp = Blueprint('waveform', __name__)

    @bp.get('/api/waveform/<id>')
    def waveform(id):
        try: return jsonify(levels=waveforms.get(id))
        except WaveformBusy: return jsonify(error='波形分析繁忙'),503

    return bp
