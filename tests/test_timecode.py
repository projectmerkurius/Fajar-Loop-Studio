import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from timecode import build_tracklist

class TracklistTests(unittest.TestCase):
    def test_manual_order_and_repeat(self):
        result = build_tracklist('Coffee', ['b.mp3','a.mp3'], [3.0, 7.0], 2, 10.0)
        self.assertIn('00:00:00 b\n00:00:03 a', result)
        self.assertIn('00:00:10 b\n00:00:13 a', result)
    def test_invalid(self):
        with self.assertRaises(ValueError):
            build_tracklist('x', ['a.mp3'], [], 1, 10)

if __name__ == '__main__':
    unittest.main()
