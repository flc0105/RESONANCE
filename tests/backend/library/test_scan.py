import unittest

from backend.extensions.scan import Scan


class ScanSearchTests(unittest.TestCase):
    def setUp(self):
        self.scan = Scan({})
        self.scan.total = 130
        for i in range(130):
            self.scan.add(dict(id=str(i), title='Another track' if i < 60 else f'Brave Shine {i}',
                               rel=f'Folder/{i}.flac', status='failed' if i % 2 else 'passed'))

    def test_filter_before_pagination_and_global_counts(self):
        first = self.scan.report(problems=False, q='  BRAVE shine ')
        second = self.scan.report(50, False, 'brave shine')
        self.assertEqual(first['result_total'], 70)
        self.assertEqual([r['id'] for r in first['items']], [str(i) for i in range(60,110)])
        self.assertEqual([r['id'] for r in second['items']], [str(i) for i in range(110,130)])
        self.assertEqual(self.scan.report(q='brave')['result_total'], 35)
        self.assertEqual(first['counts'], self.scan.report()['counts'])
        self.assertEqual((first['total'], first['processed']), (130,130))
        self.assertEqual(self.scan.report(problems=False,q='missing')['items'], [])
        self.assertEqual(self.scan.report(problems=False,q='   ')['result_total'], 130)

    def test_unicode_and_literal_filename_search(self):
        self.scan.add(dict(id='unicode',title='君が笑って仕舞えば',rel='NotSearchableDirectory/君か\u3099笑って仕舞えは\u3099 100%_mix.FLAC',status='warning'))
        for keyword in ('君か\u3099笑って', '100%_MIX', 'MIX.flac'):
            self.assertEqual([r['id'] for r in self.scan.report(q=keyword)['items']], ['unicode'])
        self.assertEqual(self.scan.report(q='NotSearchableDirectory')['result_total'], 0)

    def test_search_includes_newly_processed_rows(self):
        self.assertEqual(self.scan.report(problems=False,q='new')['result_total'],0)
        self.scan.add(dict(id='new',title='New',rel='new.flac',status='passed'))
        self.assertEqual(self.scan.report(problems=False,q='new')['result_total'],1)
