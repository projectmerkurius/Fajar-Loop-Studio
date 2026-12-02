import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from batch import rename_job

class TestRename(unittest.TestCase):
    def test_success(self):
        with TemporaryDirectory() as d:
            q=[dict(name='Old', output=d, audio_only=False, playlist=['x'])]
            rename_job(q,0,'New')
            self.assertEqual(q[0]['name'],'New')
            self.assertEqual(q[0]['playlist'],['x'])
    def test_duplicate(self):
        with TemporaryDirectory() as d:
            q=[dict(name=x,output=d,audio_only=False) for x in ['A','B']]
            with self.assertRaises(ValueError): rename_job(q,0,'B')
    def test_existing(self):
        with TemporaryDirectory() as d:
            Path(d,'Taken.mp4').touch()
            q=[dict(name='A',output=d,audio_only=False)]
            with self.assertRaises(ValueError): rename_job(q,0,'Taken')
    def test_invalid(self):
        with TemporaryDirectory() as d:
            q=[dict(name='A',output=d,audio_only=False)]
            for n in ('','CON','bad/name','bad.'):
                with self.assertRaises(ValueError): rename_job(q,0,n)
