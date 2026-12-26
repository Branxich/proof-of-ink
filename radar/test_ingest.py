"""Offline tests: python3 -m unittest radar.test_ingest"""
import os
import pathlib
import tempfile
import unittest
from unittest.mock import patch

with patch.dict(os.environ, OPENSEA_API_KEY='offline'):
    from radar import ingest as radar


class IngestTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.names = [f'collection-{i}' for i in range(250)]
        self.state = {'ranking': self.names[:200], 'daily': []}
        context = patch.multiple(radar, root=pathlib.Path(temp.name), p=self.state,
                                 catalog={s: {'contracts': []} for s in self.names})
        context.start()
        self.addCleanup(context.stop)

    def test_tiers(self):
        market = {s: {'intervals': [{'interval': 'thirty_day', 'sales': 1}]} for s in self.names}
        for seconds, size in [(899, 0), (900, 50), (3600, 200), (21600, 250)]:
            status = {s: {'last': radar.now-seconds} for s in self.names}
            self.assertEqual(set(radar.jobplan(market, status, set())), set(self.names[:size]))

    def test_inactive_and_reactivation(self):
        inactive = {s: {'total': {'sales': 0}} for s in self.names}
        status = {s: {'last': radar.now-3600} for s in self.names}
        self.assertEqual(radar.jobplan(inactive, status, set()), [])
        self.state['daily'] = self.names[-1:]
        self.assertEqual(radar.jobplan(inactive, status, set()), self.names[-1:])
        self.assertEqual(radar.cadence({}, 1, False), 86400)

    def test_resume_and_dedup(self):
        name = self.names[0]
        event = dict(event_timestamp=radar.now-1, transaction='0x1',
                     nft=dict(chain='ink', identifier='12'), quantity=1)
        first = dict(asset_events=[event, event], next='next-page')
        last = dict(asset_events=[event], next=None)
        with patch.object(radar, 'sea', side_effect=[first, None, last, last]) as request:
            for _ in range(3):
                radar.events(name, 'sale')
            radar.events(name, 'sale', True)
            pages = [c.kwargs for c in request.call_args_list]
            self.assertEqual(pages[1], pages[2])
            self.assertEqual(pages[2]['next'], 'next-page')
            self.assertEqual(pages[3]['before'], radar.now-86400+1)
        file = next(radar.root.glob('sales/*/*.json'))
        self.assertEqual(len(radar.read(file, {})), 1)


if __name__ == '__main__':
    unittest.main()
