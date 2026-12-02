import tempfile
import unittest
from pathlib import Path
from batch import add_job, BatchRunner

class BatchTests(unittest.TestCase):
    def test_snapshot_and_duplicate(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            track = folder / 'song.mp3'
            video = folder / 'video.mp4'
            track.write_bytes(b'x')
            video.write_bytes(b'x')
            cfg = dict(name='one', audio=str(folder), video=str(video), output=root,
                       playlist=[str(track)], audio_loops='2', audio_only=False)
            jobs = []
            add_job(jobs, cfg)
            cfg['name'] = 'two'
            add_job(jobs, cfg)
            self.assertEqual([j['name'] for j in jobs], ['one', 'two'])
            with self.assertRaises(ValueError):
                add_job(jobs, cfg)

    def test_invalid_loop(self):
        with tempfile.TemporaryDirectory() as root:
            track = Path(root) / 'a.mp3'
            track.write_bytes(b'x')
            cfg = dict(name='one', audio=root, playlist=[str(track)], audio_loops='0',
                       audio_only=True, output=root)
            with self.assertRaises(ValueError):
                add_job([], cfg)

if __name__ == '__main__':
    unittest.main()
