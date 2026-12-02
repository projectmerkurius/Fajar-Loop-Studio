import unittest
from unittest.mock import patch
from batch import BatchRunner
class StableTests(unittest.TestCase):
    def test_continue(self):
        states=[]; done=[]
        class Fake:
            def __init__(self,log,progress,finished): self.finished=finished
            def execute(self,cfg): self.finished(cfg['name']=='good','test')
        with patch('batch.Renderer',Fake):
            BatchRunner(lambda *a:None,lambda *a:None,lambda *a:states.append(a),lambda *a:done.append(a)).run([{'name':'bad'},{'name':'good'}])
        self.assertEqual(states,[(0,'running'),(0,'failed'),(1,'running'),(1,'done')]); self.assertEqual(done,[(1,2,False)])
