import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from backend.core.events import EventBus
from backend.library.service import Library


def decode(frame):
    event, data = frame.strip().split('\n', 1)
    return event.removeprefix('event: '), json.loads(data.removeprefix('data: '))


class EventTests(unittest.TestCase):
    def test_snapshot_race_coalescing_and_capacity(self):
        bus = EventBus(limit=2)
        bus.publish(state={'running': True})
        a, b = bus.subscribe(), bus.subscribe()
        self.assertIsNone(bus.subscribe())
        self.assertEqual(decode(a.snapshot), ('snapshot', {'state': {'running': True}}))
        for i in range(5000): bus.publish(state={'processed': i})
        bus.publish(changed=True)
        for sub in (a, b):
            self.assertEqual([decode(f) for f in sub.wait(0)], [('state', {'processed': 4999}), ('changed', True)])
            self.assertEqual(sub.wait(0), [])
        a.close(); a.close()
        c = bus.subscribe(); self.assertIsNotNone(c)
        self.assertEqual(decode(c.snapshot)[1]['state'], {'processed': 4999})
        self.assertEqual(c.wait(0), [])
        b.close(); c.close()

    def test_wait_wakes_and_close_releases(self):
        bus = EventBus(limit=1); sub = bus.subscribe(); received=[]
        thread=threading.Thread(target=lambda:received.extend(sub.wait(5) or [])); thread.start()
        bus.publish(state=1); thread.join(1)
        self.assertFalse(thread.is_alive()); self.assertEqual([decode(f) for f in received],[('state',1)])
        thread=threading.Thread(target=lambda:received.append(sub.wait(5))); thread.start()
        sub.close(); thread.join(1)
        self.assertFalse(thread.is_alive()); self.assertIsNone(received[-1]); self.assertIsNotNone(bus.subscribe())

    def test_scan_independent_of_subscribers_and_snapshot_recovers(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib=Library(Path(tmp)/'data',Path(tmp)/'config.json')
            entered, release=threading.Event(),threading.Event()
            original=lib.settings.enabled_libraries
            def enabled_libraries():
                entered.set(); release.wait(5); return original()
            with patch.object(lib.settings,'enabled_libraries',side_effect=enabled_libraries):
                self.assertTrue(lib.scanner.start_scan()); self.assertTrue(entered.wait(1))
                self.assertFalse(lib.scanner.start_scan())
                a=lib.events.subscribe(); self.assertTrue(decode(a.snapshot)[1]['scan.state']['running'])
                a.close(); b=lib.events.subscribe()
                self.assertTrue(decode(b.snapshot)[1]['scan.state']['running'])
                release.set()
                pending={}
                for _ in range(5):
                    pending.update(decode(f) for f in b.wait(1))
                    if 'library.changed' in pending: break
                self.assertFalse(pending['scan.state']['running']);self.assertTrue(pending['library.changed']['message'])
                self.assertFalse(lib.lock.locked());b.close()
            c=lib.events.subscribe();self.assertFalse(decode(c.snapshot)[1]['scan.state']['running']);c.close()
            with patch.object(lib.settings,'enabled_libraries',side_effect=RuntimeError('fixture')):
                lib.scanner.scan()
            d=lib.events.subscribe();state=decode(d.snapshot)[1]['scan.state'];d.close()
            self.assertTrue(state['message']);self.assertEqual(state['error_count'],1);self.assertFalse(lib.lock.locked())
