"""Native listening observations use the existing server listening contract."""
import logging
import time
import uuid
from backend.collections.listening.contract import MINIMUM_HISTORY_SECONDS, REPORT_BATCH_SECONDS


class NativeListening:
    def __init__(self, service, events):
        self.service = service
        self.events = events
        self.track = None
        self.anchor = None
        self.segments = []
        self.qualified = False
        self.session = None

    def select(self, track):
        self.flush(True)
        self.track = track
        self.session = str(uuid.uuid4())
        self.anchor = None
        self.segments = []
        self.qualified = False

    def sample(self, position, playing):
        now, wall = time.monotonic(), time.time()
        previous = self.anchor
        self.anchor = (position, now, wall) if playing else None
        if not previous or not playing or not self.track:
            return
        old, then, start_wall = previous
        elapsed, delta = now-then, position-old
        if 0 < delta <= elapsed+.5 and 0 < elapsed < 5:
            end = start_wall+elapsed
            self.segments.append({'id':str(uuid.uuid4()),'start':end-min(delta,elapsed),'end':end,'seconds':delta})
            self.flush()

    def stop(self):
        self.anchor = None
        self.flush(True)

    def flush(self, force=False):
        if not self.track or not self.segments:
            return
        seconds = sum(s['seconds'] for s in self.segments)
        minimum = MINIMUM_HISTORY_SECONDS if not self.qualified else 0 if force else REPORT_BATCH_SECONDS
        if seconds < minimum:
            return
        batch = self.segments[:256]
        if not self.qualified and sum(s['seconds'] for s in batch)<MINIMUM_HISTORY_SECONDS:
            batch = sorted(sorted(self.segments,key=lambda s:s['seconds'],reverse=True)[:256],key=lambda s:s['start'])
            if sum(s['seconds'] for s in batch)<MINIMUM_HISTORY_SECONDS:
                return
        try:
            result = self.service.record(self.track, self.session, batch)
            self.events.publish(**{'native.listening':result})
        except Exception:
            logging.getLogger(__name__).exception('Native listening report failed')
            return
        self.qualified = True
        sent = {s['id'] for s in batch}
        self.segments = [s for s in self.segments if s['id'] not in sent]
