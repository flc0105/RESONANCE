"""Bounded, process-local SSE notifications; slow clients receive the latest state."""
import json
import threading


def _encode(event, payload):
    return f'event: {event}\ndata: {payload}\n\n'


class EventBus:
    def __init__(self, limit=4):
        self._condition = threading.Condition()
        self._latest = {}
        self._sequence = 0
        self._clients = 0
        self.limit = limit

    def publish(self, **events):
        # One value per application-defined event name, not a per-client backlog.
        with self._condition:
            for name, data in events.items():
                self._sequence += 1
                self._latest[name] = (self._sequence, json.dumps(data, ensure_ascii=False, separators=(',', ':')))
            self._condition.notify_all()

    def subscribe(self):
        with self._condition:
            if self._clients >= self.limit:
                return None
            self._clients += 1
            # Capture the snapshot and cursor together, before releasing the lock.
            snapshot = '{' + ','.join(json.dumps(name) + ':' + data for name, (_, data) in self._latest.items()) + '}'
            return Subscription(self, self._sequence, _encode('snapshot', snapshot))


class Subscription:
    def __init__(self, bus, cursor, snapshot):
        self._bus, self._cursor, self.snapshot = bus, cursor, snapshot
        self._closed = False

    def wait(self, timeout=25):
        bus = self._bus
        with bus._condition:
            bus._condition.wait_for(lambda: self._closed or bus._sequence > self._cursor, timeout)
            if self._closed:
                return None
            pending = sorted((seq, name, data) for name, (seq, data) in bus._latest.items() if seq > self._cursor)
            self._cursor = bus._sequence
        return [_encode(name, data) for _, name, data in pending]

    def close(self):
        bus = self._bus
        with bus._condition:
            if not self._closed:
                self._closed = True
                bus._clients -= 1
                bus._condition.notify_all()
