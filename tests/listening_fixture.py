"""Timestamped playback intervals for tests; no production compatibility API."""
import time
import uuid


def segment(seconds, end=None, id=None):
    end = time.time()-1 if end is None else end
    return {'id': id or str(uuid.uuid4()), 'start': end-seconds, 'end': end, 'seconds': seconds}
