"""On-demand read-only Signal Path snapshot; never called by playback."""
import copy
import logging
from backend.media.audio_formats import codec_classifications
from backend.playback.audio_path import matches_target


def snapshot(service):
    # No FFprobe, HAL or mpv diagnostic IO while holding the playback lock.
    codecs = codec_classifications()
    with service.lock:
        result = dict(epoch=service.epoch, generation=service.generation,
                      revision=service.revision, playing=service.playing,
                      trackId=service.current['id'] if service.current else None,
                      codecs=codecs, runtime=None)
        if not service.playing or not service.engine.pid:
            return result
        device = service.settings['device']
        pid = service.engine.pid
        endpoint = service.engine.diagnostic_endpoint
        source = copy.deepcopy(service.source_spec)
        target = copy.deepcopy(service.output_target)
    try:
        hw = service.devices.state(device, diagnostics=True)
        facts = service.engine.read_diagnostics(endpoint, 'current-ao', 'audio-device', 'audio-params',
                                                'audio-out-params', 'volume', 'mute', 'speed', 'audio-speed-correction')
        if not hw or not hw.get('alive') or facts['audio-device'] != device:
            return result
        with service.lock:
            if (not service.playing or service.engine.pid != pid or service.engine.diagnostic_endpoint != endpoint
                    or service.generation != result['generation'] or service.settings['device'] != device):
                return result
        result['runtime'] = dict(device=device, driver=facts['current-ao'],
            source=facts['audio-params'], output=facts['audio-out-params'],
            sourceSpec=source, hardware=hw, exclusive=hw.get('hog_pid') == pid,
            volume=facts['volume'], mute=facts['mute'], speed=facts['speed'],
            speedCorrection=facts['audio-speed-correction'], targetMatch=matches_target(target, facts, hw))
    except Exception:
        logging.getLogger(__name__).exception('Native Signal Path snapshot unavailable')
    return result
