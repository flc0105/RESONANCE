from types import SimpleNamespace
import json
import tempfile
import unittest
from pathlib import Path
from threading import Event, Thread
from unittest.mock import patch
from backend.extensions.state import ExtensionState
from backend.extensions.scan import Scanner


class Service:
    def __init__(self, library):
        self.closed = False
        self.actions = {'echo': lambda params: params}

    def close(self):
        self.closed = True


class ExtensionStateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'extensions.json'
        self.factories = dict.fromkeys(['demo', 'integrity', 'mora'], Service)

    def make(self):
        return ExtensionState(self.path, self.factories, None)

    def test_disable_and_reenable_before_and_after_restart(self):
        state = self.make(); old = state.services['demo']
        self.assertFalse(self.path.exists())
        self.assertEqual(state.available(), list(self.factories))
        self.assertEqual(state.set_enabled('demo', False)[0], {'id':'demo','enabled':False,'state':'disabled'})
        self.assertTrue(old.closed)
        self.assertNotIn('demo', state.services)
        with self.assertRaises(KeyError): state.dispatch('demo','echo',{})
        self.assertEqual(json.loads(self.path.read_text()), {'disabled':['demo']})
        restarted = self.make()
        self.assertNotIn('demo', restarted.services)
        for manager in (state, restarted):
            self.assertEqual(manager.set_enabled('demo', True)[0], {'id':'demo','enabled':True,'state':'enabled'})
            self.assertIsNot(manager.services['demo'], old)
            self.assertEqual(manager.dispatch('demo','echo',{'a':1}), {'a':1})
        self.assertEqual(self.make().available(), list(self.factories))

    def test_failed_factory_isolated_and_retryable(self):
        def broken(_): raise RuntimeError('startup failed')
        self.factories['demo'] = broken
        with self.assertLogs('backend.extensions.state', level='ERROR'):
            state = self.make()
        self.assertEqual(state.available(), ['integrity', 'mora'])
        self.assertEqual(state.items()[0], {'id':'demo','enabled':True,'state':'error','error':'RuntimeError'})
        with self.assertRaises(KeyError): state.dispatch('demo','echo',{})
        self.assertEqual(state.dispatch('integrity','echo',{'ok':True}),{'ok':True})
        with self.assertLogs('backend.extensions.state', level='ERROR'), self.assertRaises(RuntimeError):
            state.set_enabled('demo', True)
        self.assertEqual(state.items()[0]['state'],'error')
        state.factories['demo'] = Service
        self.assertEqual(state.set_enabled('demo', True)[0], {'id':'demo','enabled':True,'state':'enabled'})
        self.assertEqual(state.dispatch('demo','echo',{}),{})
        self.assertFalse(self.path.exists())
        with self.assertLogs('backend.extensions.state', level='ERROR'):
            failed = self.make()
        self.assertEqual(failed.set_enabled('demo', False)[0]['state'],'disabled')
        self.assertEqual(json.loads(self.path.read_text()),{'disabled':['demo']})

    def test_all_disabled_and_new_extension_default(self):
        state = self.make()
        for id in self.factories: state.set_enabled(id, False)
        restarted = self.make()
        self.assertEqual(restarted.services, {})
        self.assertEqual(len(restarted.items()), 3)
        self.factories['new'] = Service
        self.assertEqual(self.make().available(), ['new'])

    def test_invalid_update_and_save_failure_do_not_change_state(self):
        state = self.make(); old=state.services['demo']
        for invalid in (None, 0, 1, 'false', [], {}):
            with self.assertRaises(ValueError): state.set_enabled('demo', invalid)
        with self.assertRaises(KeyError): state.set_enabled('unknown', False)
        with patch('backend.extensions.state.atomic_json', side_effect=OSError('disk full')):
            with self.assertRaises(OSError): state.set_enabled('demo', False)
        self.assertIs(state.services['demo'], old); self.assertFalse(old.closed)
        self.assertFalse(self.path.exists())
        state.set_enabled('demo', False)
        candidate=Service(None); state.factories['demo']=lambda lib:candidate
        with patch('backend.extensions.state.atomic_json', side_effect=OSError('disk full')):
            with self.assertRaises(OSError): state.set_enabled('demo', True)
        self.assertTrue(candidate.closed); self.assertNotIn('demo',state.available())
        state.factories['demo']=lambda lib: (_ for _ in ()).throw(RuntimeError('startup failed'))
        with self.assertRaises(RuntimeError): state.set_enabled('demo',True)
        self.assertEqual(json.loads(self.path.read_text()), {'disabled':['demo']})

    def test_corrupt_configuration_is_not_silently_ignored(self):
        for bad in ('{', '[]', '{}', '{"disabled":"demo"}', '{"disabled":[false]}'):
            self.path.write_text(bad)
            with self.assertLogs('backend.extensions.state', level='ERROR'):
                state=self.make()
            self.assertEqual(state.available(), [])
            self.assertEqual(state.services, {})
            self.assertTrue(all(not item['enabled'] and item['configError'] for item in state.items()))
            with self.assertRaises(ValueError): state.set_enabled('demo',True)
            with self.assertRaises(ValueError): state.set_enabled('demo',False)
            self.assertEqual(self.path.read_text(), bad)
        self.path.write_text('{"disabled":["demo"]}')
        self.assertEqual(self.make().available(), ['integrity','mora'])

    def test_explicit_actions_only_and_invalid_arguments(self):
        state=self.make()
        for ext,action,params in [(None,'echo',{}),('demo',[],{}),('demo','echo',[]),('demo','',{})]:
            with self.assertRaises(ValueError): state.dispatch(ext,action,params)
        for ext,action in [('missing','echo'),('demo','close'),('demo','__dict__')]:
            with self.assertRaises(KeyError): state.dispatch(ext,action,{})

    def test_disable_drains_calls_without_blocking_other_dispatch_and_serializes_enable(self):
        state=self.make(); old=state.services['demo']; entered=Event(); release=Event(); stopping=Event(); done=Event()
        def wait(params):
            entered.set(); self.assertTrue(release.wait(5)); return params
        old.actions['wait']=wait
        request=Thread(target=lambda:state.dispatch('demo','wait',{})); request.start()
        self.assertTrue(entered.wait(2))
        original=state._save
        def save(disabled):
            original(disabled); stopping.set()
        state._save=save
        off=Thread(target=lambda:state.set_enabled('demo',False)); off.start()
        try:
            self.assertTrue(stopping.wait(2)); self.assertEqual(state.items()[0]['state'],'stopping')
            with self.assertRaises(KeyError): state.dispatch('demo','echo',{})
            self.assertEqual(state.dispatch('integrity','echo',{'live':True}),{'live':True})
            on=Thread(target=lambda:(state.set_enabled('demo',True),done.set())); on.start()
            self.assertFalse(done.wait(.05)); self.assertFalse(old.closed)
        finally:
            release.set(); request.join(5); off.join(5)
        on.join(5); self.assertTrue(done.is_set()); self.assertTrue(old.closed)
        self.assertIsNot(state.services['demo'],old)

    def test_disable_cancels_worker_and_new_service_rejects_old_scan(self):
        started=Event()
        class Library:
            def __init__(self): self.tracks = SimpleNamespace(tracks=self.tracks)
            def tracks(self,**kw): return {'items':[],'total':0}
        class TestScanner(Scanner):
            def scan_tracks(self,scan,tracks):
                started.set(); scan.stop.wait(5)
        state=ExtensionState(self.path,{'scan':TestScanner},Library())
        report=state.dispatch('scan','scan.start',{'albumId':'A'})
        self.assertTrue(started.wait(2)); scanner=state.services['scan']; worker=scanner.worker; scan=scanner.current
        state.set_enabled('scan',False)
        self.assertTrue(scan.stop.is_set()); self.assertFalse(worker.is_alive()); self.assertEqual(scan.state,'cancelled')
        self.assertIsNone(scanner.current)
        state.set_enabled('scan',True)
        with self.assertRaises(KeyError): state.dispatch('scan','scan.report',{'scanId':report['id']})
