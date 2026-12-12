"""Regression tests for the v3.3 repair: no truncated MP4, registered painter state,
and explicit prepare/review/finalize actions without another topic selection.
"""
import json
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from studio import painter_component, pipeline, quality, render


class PainterTests(unittest.TestCase):
    def test_v2_component_registers_mask_callback_and_save_control(self):
        calls = []
        def factory(name, *, html, css, js):
            self.assertIn('livingSave', html)
            self.assertIn('pointerdown', js)
            def mount(**kw):
                calls.append(kw)
                self.assertTrue(callable(kw['on_mask_png_change']))
                self.assertEqual(kw['default'], {'mask_png': ''})
                return types.SimpleNamespace(mask_png='')
            return mount
        fake = types.SimpleNamespace(components=types.SimpleNamespace(v2=types.SimpleNamespace(component=factory)))
        painter_component.component.cache_clear()
        try:
            with patch.dict(sys.modules, {'streamlit': fake}):
                painter_component.painter_widget(data={'image':'data:image/png;base64,'}, key='test_paint')
            self.assertEqual(len(calls), 1)
        finally:
            painter_component.component.cache_clear()


class StagedTests(unittest.TestCase):
    def test_prepare_one_click_and_no_immediate_render(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            f = root/'video'; (f/'images').mkdir(parents=True); (f/'audio').mkdir()
            plan = {'title':'mock','description':'','scenes':[{'narration':'test'}], '_review':{'score':9}}
            topic = {'topic':'old history topic','format':'myth vs fact'}
            (f/'topic.json').write_text(json.dumps(topic))
            (f/'plan.json').write_text(json.dumps(plan))
            from PIL import Image
            Image.new('RGB',(100,180),(20,70,120)).save(f/'images'/'scene_01.png')
            cfg={'channel':{'language':'Hindi'}, 'images': {'duplicate_threshold':8}, 'render': {}, 'performance': {}}
            def visuals(*a, **kw):
                return [{'scene':1,'kind':'image','issues':[],'provider':'mock'}]
            with patch.object(pipeline, 'OUTPUT', root), \
                 patch.object(pipeline.planner, 'record'), \
                 patch.object(pipeline,'generate_visuals',side_effect=visuals), \
                 patch.object(pipeline.tts,'narrate_all',side_effect=AssertionError('voice during prepare')), \
                 patch.object(pipeline.render,'assemble',side_effect=AssertionError('video during prepare')):
                meta=pipeline.prepare_one(cfg,folder=f)
            self.assertEqual(meta['status'],'awaiting_motion_review')
            self.assertFalse((f/'final_video.mp4').exists())
            self.assertTrue((f/'prepared_visuals.json').exists())

    def test_uploaded_broken_video_fails_new_track_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/'incomplete.mp4'
            subprocess.run(['ffmpeg','-y','-loglevel','error','-f','lavfi','-i',
                'color=c=blue:s=180x320:r=12:d=1','-f','lavfi','-i',
                'sine=frequency=440:sample_rate=48000:d=4','-c:v','libx264',
                '-c:a','aac','-t','4',str(f)],check=True)
            data=quality.check_video(f, {'scenes':[]},
                 {'render':{'width':180,'height':320,'target_lufs':-14},
                  'quality':{'min_seconds':1,'max_seconds':10}},[])
            check=next(x for x in data['checks'] if x['check']=='complete video track')
            self.assertFalse(check['ok'],check)
            self.assertFalse(data['passed'])
            self.assertIn('picture 1.',check['detail'])

    def test_eleven_scene_join_stays_complete(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            clips=[]; lengths=[];fps=12
            for i in range(11):
                src=p/f'clip{i}.mp4';clips.append(src)
                length=0.90 if i <10 else 0.80
                lengths.append(length)
                subprocess.run(['ffmpeg','-y','-loglevel','error','-f','lavfi','-i',
                      f'color=c=0x{i*1800+1500:06x}:s=128x228:r=12:d={length}',
                      '-c:v','libx264',str(src)],check=True)
            # 8 clean cuts + 2 short dissolves: common Shorts structure
            fades=[1/fps]*10
            fades[3]=.17;fades[7]=.17
            output=p/'complete.mp4'
            render.join_with_transitions(clips,lengths,output,fades,25,fps)
            expected=sum(lengths)-sum(fades)
            self.assertGreaterEqual(render.video_stream_seconds(output),expected-.20)

if __name__=='__main__': unittest.main()
