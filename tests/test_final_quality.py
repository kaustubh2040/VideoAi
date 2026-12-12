import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from studio import pipeline, quality

class FinalQualityTests(unittest.TestCase):
    def test_duplicates_flagged_without_network(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d); (folder/'images').mkdir()
            Image.new('RGB',(896,1600),(80,100,120)).save(folder/'images/scene_01.png')
            Image.new('RGB',(896,1600),(80,100,120)).save(folder/'images/scene_02.png')
            vis=[{'scene':1,'kind':'image','issues':[]},{'scene':2,'kind':'image','issues':[]}]
            out=pipeline.audit_scene_duplicates(vis,folder,{'images':{'duplicate_threshold':8}})
            self.assertFalse(out[0]['issues'])
            self.assertIn('near-duplicate across final scenes',out[1]['issues'])

    def test_no_retime_under_limit(self):
        audio=[{'duration':4.0,'path':Path('missing.wav')}]
        self.assertIs(pipeline.enforce_runtime(audio,{'quality':{'max_seconds':55}},Path('.')),audio)

    def test_no_excessive_retime(self):
        audio=[{'duration':80.,'path':Path('missing.wav')}]
        self.assertIs(pipeline.enforce_runtime(audio,{'quality':{'max_seconds':55}},Path('.')),audio)

    def test_approval_requires_passed_qa(self):
        from studio import pipeline
        with patch.object(pipeline,'load_meta',return_value=(Path('.'),{'status':'failed_qa','qa':{'passed':False}})):
            with self.assertRaises(RuntimeError):
                pipeline.approve({}, 'bad')

    def test_problematic_scene_blocks(self):
        info={'format':{'duration':'40'},'streams':[{'codec_type':'video','width':1080,'height':1920},{'codec_type':'audio','codec_name':'aac'}]}
        plan={'title':'History','scenes':[],'_review':{'score':9,'accuracy_risk':'low'},'_research':{'grounded':True}}
        cfg={'quality':{'min_seconds':25,'max_seconds':55},'render':{'width':1080,'height':1920}}
        meta=[{'seconds':2,'issues':['vision: modern smartphone']}]
        with patch.object(quality,'_probe',return_value=info),patch.object(quality,'_loudness',return_value=-14),patch.object(quality,'_black_seconds',return_value=0),patch.object(quality,'_silence_seconds',return_value=0):
            self.assertFalse(quality.check_video(Path('fake.mp4'),plan,cfg,meta)['passed'])

if __name__=='__main__': unittest.main()
