import json
import unittest
from pathlib import Path
from backend.playback.queue import NativeQueue


def track(tid):
    return {'id':tid,'available':1}


class NativeQueueTests(unittest.TestCase):
    def test_shared_browser_contract(self):
        cases = json.loads((Path(__file__).resolve().parents[2]/'fixtures'/'playback-queue-contract.json').read_text())
        for case in cases:
            with self.subTest(case=case['name']):
                q=NativeQueue();x=case['initial'];q.items=[track(tid) for tid in x['ids']];q.index=x['index'];q.shuffle=x['shuffle'];q.order=list(x['order']);q.cursor=x['cursor'];q.repeat=x['repeat']
                for step in case['steps']:
                    action=step['action']
                    if action=='remove':q.remove(step['index'])
                    elif action=='next':
                        i=q.next_index()
                        if i>=0:q.select(i)
                    elif action=='prev':
                        i=q.previous_index()
                        if i>=0:q.select(i)
                    elif action=='addNext':q.add([track(tid) for tid in step['ids']],True)
                    elif action=='select':q.select(step['index'])
                    elif action=='move':q.move(step['index'],step['delta'])
                    else:self.fail(action)
                    indices=q.order[q.cursor+1:] if q.shuffle else list(range(q.index+1,len(q.items)))
                    actual={'ids':[t['id'] for t in q.items],'index':q.index,'order':q.order,'cursor':q.cursor,'current':q.current['id'] if q.current else None,'upNext':[q.items[i]['id'] for i in indices]}
                    for k,v in step.get('expect',{}).items():self.assertEqual(actual[k],v,f'{action}.{k}')

    def test_saved_removed_cursor_and_unavailable_remapping(self):
        q=NativeQueue();q.items=[track(tid) for tid in 'ABCD'];q.index=2;q.shuffle=True;q.order=[0,1,2,3];q.cursor=2;q.remove(2)
        saved=q.saved();restored=NativeQueue();restored.restore(saved,lambda tid:{'id':tid,'available':tid!='A'})
        self.assertEqual(restored.index,-1);self.assertEqual(restored.cursor,0);self.assertEqual(restored.items[restored.next_index()]['id'],'D')

    def test_repeat_all_new_shuffle_cycle_and_repeat_one(self):
        q=NativeQueue();q.items=[track(tid) for tid in 'ABC'];q.shuffle=True;q.repeat='all';q.index=2;q.order=[0,1,2];q.cursor=2
        i=q.next_index();self.assertNotEqual(i,2);q.select(i);self.assertEqual(q.cursor,0);self.assertEqual(len(set(q.order)),3)
        q.repeat='one';self.assertEqual(q.next_index(ended=True),q.index)

    def test_rolling_refill_deduplicates_and_preserves_history(self):
        q=NativeQueue();q.items=[track(tid) for tid in 'ABC'];q.index=1;q.shuffle=True;q.order=[0,1,2];q.cursor=1;q.rolling={'kind':'all'};q.recent=['A','B']
        selection,exclude,recent,limit=q.refill_request();self.assertEqual(exclude,['B','C']);self.assertEqual(recent,['A','B']);self.assertEqual(limit,99)
        q.accept_refill({'total':100,'items':[track('C'),track('D'),track('D'),{'id':'E','available':0},track('F')]},exclude,limit)
        self.assertEqual([t['id'] for t in q.items],list('ABCDF'));self.assertEqual(q.order,[0,1,2,3,4]);self.assertEqual(q.rolling_total,100)
        q.toggle_shuffle();self.assertFalse(q.shuffle);self.assertIsNone(q.rolling);self.assertEqual(q.current['id'],'B')
