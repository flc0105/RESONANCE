"""Playback output negotiation and acceptance (not Signal Path diagnosis)."""
import math
from backend.media.audio_formats import sample_format, source_precision


def known(value):
    return type(value) in (int, float) and math.isfinite(value) and value > 0


def negotiate(source, formats):
    """Only intervene where a device offers conflicting channel configurations.

    A stereo source must not be negotiated into a lower-channel mode when the
    same stream explicitly advertises a compatible stereo mode. Leave ordinary
    homogeneous DAC format selection to mpv; this is not a device type policy.
    """
    count, rate = source.get('channels'), source.get('rate')
    candidates = [f for f in formats or () if f.get('pcm') and known(f.get('rate')) and
                  known(f.get('channels')) and known(f.get('precision'))]
    if not known(count) or not known(rate) or len({f['channels'] for f in candidates}) < 2:
        return None
    compatible = [f for f in candidates if f['channels'] == count]
    if not compatible:
        return None
    required = source.get('precision') or source_precision(source) or source.get('bits')
    def target_rate(f):
        lo, hi = f.get('min_rate', f['rate']), f.get('max_rate', f['rate'])
        return rate if lo <= rate <= hi else f['rate']
    target = min(compatible, key=lambda f: (abs(target_rate(f)-rate),
        bool(known(required) and f['precision'] < required),
        abs(f['precision']-(required if known(required) else f['precision'])),
        -f['precision'], f['bits'], f['float']))
    # mpv uses its own public sample-format names. Packed 24-bit PCM is
    # represented by a signed 32-bit decoder/output request.
    bits = target['bits']
    request = ('float' if bits == 32 else 'double' if bits == 64 else None) if target['float'] else (
        's16' if bits <= 16 else 's32' if bits <= 32 else None)
    if not request:
        return None
    return {'rate': target_rate(target), 'channels': count,
            'precision': min(required,target['precision']) if known(required) else target['precision'], 'options': (
        f'--audio-format={request}', f'--audio-samplerate={int(target_rate(target))}')}


def matches_target(target, facts, hardware):
    """True for a verified match, False for a known mismatch, None if incomplete."""
    if not target:
        return True
    out = facts.get('audio-out-params') or {}
    checks = []

    def compare(value, expected, minimum=False):
        if not known(value):
            return None
        return value >= expected if minimum else value == expected

    checks.extend((compare(out.get('samplerate'), target['rate']),
                   compare(out.get('channel-count'), target['channels']),
                   compare((sample_format(out.get('format')) or {}).get('precision'), target['precision'], minimum=True)))
    for key in ('physical', 'virtual'):
        stream = hardware.get(key) or {}
        pcm = stream.get('pcm')
        checks.extend((pcm if type(pcm) is bool else None,
                       compare(stream.get('rate'), target['rate']),
                       compare(stream.get('channels'), target['channels']),
                       compare(stream.get('precision'), target['precision'], minimum=True)))
    # Known mismatches take precedence over missing observations.
    if False in checks:
        return False
    return True if all(checks) else None

