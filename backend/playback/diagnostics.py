"""On-demand read-only Signal Path snapshot; never called by playback."""
import copy
import logging


def snapshot(service):
    # Snapshot identity under the playback lock; all diagnostic IO outside it.
    with service.lock:
        result = dict(epoch=service.epoch, generation=service.generation,
                      revision=service.revision, playing=service.playing,
                      trackId=service.current['id'] if service.current else None,
                      device=service.settings['device'], runtime=None)
        if not service.playing or not service.engine.pid:
            return result
        device = result['device']
        pid = service.engine.pid
        endpoint = service.engine.diagnostic_endpoint
        source = copy.deepcopy(service.source_spec)
    hw, facts = None, {}
    try:
        hw = service.devices.state(device, diagnostics=True)
    except Exception:
        logging.getLogger(__name__).exception('Native Signal Path device unavailable')
    try:
        facts = service.engine.read_diagnostics(endpoint, 'current-ao', 'audio-device', 'audio-params',
                                                'audio-out-params', 'volume', 'mute')
    except Exception:
        logging.getLogger(__name__).exception('Native Signal Path IPC unavailable')
    with service.lock:
        if (not service.playing or service.engine.pid != pid or service.engine.diagnostic_endpoint != endpoint
                or service.generation != result['generation'] or service.settings['device'] != device):
            return result
    if facts.get('audio-device') not in (None, device):
        return result
    if hw and hw.get('alive') == 0:
        hw = {'alive': False}
    result['runtime'] = dict(device=facts.get('audio-device'), driver=facts.get('current-ao'),
        source=facts.get('audio-params'), output=facts.get('audio-out-params'),
        sourceSpec=source, hardware=hw, exclusive=bool(hw and hw.get('hog_pid') == pid),
        volume=facts.get('volume'), mute=facts.get('mute'))
    return result
