"""Offline regression tests for transitions, editor persistence, and safe rollback."""
import contextlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from studio import continuity, continuity_preview, pipeline, render


class CinematicTests(unittest.TestCase):
    def test_default_has_only_film_cuts_and_dissolves(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for n in range(2):
                Image.new('RGB',(120,240),(80 + n*25,65,45)).save(root/f'{n}.png')
            scenes=[{'kind':'image','src':root/f'{n}.png','delivery':'dramatic'} for n in range(2)]
            plan=continuity.new_plan(scenes)
            self.assertEqual(plan['boundaries'][0]['style'],'cut')
            self.assertNotIn('slideleft', str(plan))
            self.assertNotIn('circleopen', str(plan))

    def test_save_and_validate(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            plan={'scene_count':3,'boundaries':[
                {'after_scene':1,'style':'cut','duration':0},
                {'after_scene':2,'style':'dissolve','duration':.2}]}
            continuity.save(root,plan)
            self.assertEqual(continuity.load(root,3)['boundaries'][1]['duration'],.2)
            with self.assertRaises(ValueError):
                continuity.load(root,2)
            plan['boundaries'][1]['duration']=0.9
            with self.assertRaises(ValueError):
                continuity.save(root,plan)

    def test_fade_lengths_never_exceed_scene(self):
        plan={'scene_count':3,'boundaries':[
            {'after_scene':1,'style':'cut','duration':0},
            {'after_scene':2,'style':'dissolve','duration':.30}]}
        shots=[{'audio':{'duration':1.2}},{'audio':{'duration':.5}},{'audio':{'duration':.9}}]
        fade=continuity.fade_lengths(plan,shots,30)
        self.assertAlmostEqual(fade[0],1/30,places=5)
        self.assertLessEqual(fade[1],.18)

    def test_ffmpeg_clean_cut_and_dissolve(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);fps=12
            names=['one','two','three']
            for name,color,length in zip(names,('red','blue','green'),(1.25,1.5,1)):
                render.run(['ffmpeg','-y','-v','error','-f','lavfi','-i',
                            f'color=c={color}:s=160x288:r={fps}:d={length}',
                            '-c:v','libx264',root/f'{name}.mp4'])
            output=root/'edit.mp4'
            render.join_with_transitions([root/f'{n}.mp4' for n in names],
                                         [1.25,1.5,1.0],output,[1/12,.25],23,fps)
            self.assertTrue(output.is_file())
            seconds=float(subprocess.check_output(['ffprobe','-v','error','-show_entries',
                'format=duration','-of','default=nk=1:nw=1',str(output)]).decode())
            self.assertTrue(3.3 <= seconds <= 3.6,seconds)

    def test_preview_is_local_and_keeps_source_images(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'images').mkdir()
            (root/'plan.json').write_text(json.dumps({'scenes':[{},{}]}))
            for i,color in enumerate(((100,40,35),(70,130,120)),1):
                Image.new('RGB',(180,320),color).save(root/'images'/f'scene_{i:02d}.png')
            before=(root/'images'/'scene_01.png').read_bytes()
            result=continuity_preview.preview(root,1,'cut',size=(180,320),fps=12)
            self.assertTrue(result.is_file())
            self.assertEqual(before,(root/'images'/'scene_01.png').read_bytes())

    def test_failed_cinematic_apply_restores_original_and_meta(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);folder=root/'sample'
            (folder/'images').mkdir(parents=True)
            (folder/'audio').mkdir()
            (folder/'plan.json').write_text(json.dumps({'scenes':[{'narration':'one'},{'narration':'two'}]}))
            for i,text in enumerate(('one','two'),1):
                (folder/'audio'/f'scene_{i:02d}.wav').write_bytes(b'cached')
                (folder/'audio'/f'scene_{i:02d}.json').write_text(json.dumps({'text':text}))
            (folder/'final_video.mp4').write_bytes(b'ORIGINAL VIDEO')
            old_meta={'status':'ready_for_review','qa':{'passed':True},'description':'original credits'}
            (folder/'meta.json').write_text(json.dumps(old_meta))
            continuity.save(folder,{'scene_count':2,'boundaries':[{'after_scene':1,'style':'cut','duration':0}]})
            def failed(*args,**kwargs):
                (folder/'final_video.mp4').write_bytes(b'BAD VIDEO')
                (folder/'meta.json').write_text('{}')
                return {'status':'failed_qa','qa':{'passed':False}}
            with patch.object(pipeline,'OUTPUT',root),\
                 patch.object(pipeline,'RunLock',return_value=contextlib.nullcontext()),\
                 patch.object(pipeline,'rerender',side_effect=failed):
                with self.assertRaisesRegex(RuntimeError,'QA'):
                    pipeline.rerender_cinematic({},'sample')
            self.assertEqual((folder/'final_video.mp4').read_bytes(),b'ORIGINAL VIDEO')
            self.assertEqual(json.loads((folder/'meta.json').read_text()),old_meta)

    def test_cinematic_refuses_missing_cached_audio_without_tts(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); folder=root/'sample';(folder/'images').mkdir(parents=True)
            (folder/'plan.json').write_text(json.dumps({'scenes':[{'narration':'one'},{'narration':'two'}]}))
            (folder/'meta.json').write_text(json.dumps({'status':'ready_for_review','qa':{'passed':True}}))
            (folder/'final_video.mp4').write_bytes(b'GOOD')
            continuity.save(folder,{'scene_count':2,'boundaries':[{'after_scene':1,'style':'cut','duration':0}]})
            with patch.object(pipeline,'OUTPUT',root),\
                 patch.object(pipeline,'RunLock',return_value=contextlib.nullcontext()),\
                 patch.object(pipeline.tts,'speak_scene',side_effect=AssertionError('TTS CALLED')):
                with self.assertRaisesRegex(RuntimeError,'voice cache'):
                    pipeline.rerender_cinematic({},'sample')

if __name__=='__main__': unittest.main()
