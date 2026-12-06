import io
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from analytics import Library
from ranker import read_csv
from exporter import get_page

BASE = Path(__file__).resolve().parent

class PublicReleaseTests(unittest.TestCase):
    def test_demo_csv(self):
        lib = Library(read_csv(BASE / 'examples' / 'demo_history.csv'))
        self.assertEqual(lib.all.total, 381)
        self.assertEqual(sorted(lib.periods), list(range(2020, 2026)))
        self.assertTrue(all(a.startswith('Demo Artist') for a, _ in lib.ranks()[0]))

    def test_pro_error(self):
        with patch('exporter.urlopen', return_value=io.BytesIO(b'{"error":33}')):
            with self.assertRaisesRegex(RuntimeError, 'Pro subscription'):
                get_page('demo_user', 'fake', 1, 100, threading.Event(), lambda _: None)
