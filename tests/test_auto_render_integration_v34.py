"""Full local audio -> masked scene -> captions -> MP4 smoke test."""
from __future__ import annotations
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np
import cv2

from studio import living,render,quality


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg required')
class AutoRenderIntegration(unittest.TestCase):
    def test_masked_scene_smart_titles_and_complete_picture(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            (p/'images').mkdir()
            for i in range(1,4):
                img=np.zeros((320,180,3),dtype=np.uint8)
                img[:,:]=(35+i*12, 50+i*20, 65+i*15)
                # A bright stationary building and a small safe water strip.
                cv2.rectangle(img,(28,80),(152,200),(110,100,70),-1)
                cv2.rectangle(img,(5,242),(175,310),(125,95,45),-1)
                cv2.imwrite(str(p/'images'/f'scene_{i:02d}.png'),img)
            arr=np.zeros((512,288),dtype=np.uint8)
            arr[410:490,25:250]=255
            living.write_mask(p/'images'/'scene_02.png','water',arr,source='auto')
            seconds=1.1
            voice=p/'narration.wav'
            subprocess.run(['ffmpeg','-v','error','-y','-f','lavfi','-i',
                           'sine=frequency=440:sample_rate=48000:duration=3.3','-ac','2',voice],check=True)
            scenes=[]
            for i in range(1,4):
                scenes.append({'kind':'image','src':p/'images'/f'scene_{i:02d}.png',
                               'motion':'zoom_in','audio':{'duration':seconds,
                               'words':[{'text':'नालंदा','start':.2,'end':.8}]},
                               'card':'नालंदा • बिहार' if i==2 else '',
                               'delivery':'curious','fx':[]})
            rc={'width':180,'height':320,'fps':12,'crf':27,'caption_font':'Noto Sans Devanagari',
                'caption_size':22,'hook_seconds':.75,'target_lufs':-14}
            result=render.assemble(p,scenes,'इतिहास की कथा',rc,None,voice,
                                   workers=1,mc={'engine':'kenburns','masked_strength':.45},
                                   cinematic={'enabled':True})
            info=quality._probe(result)
            video=next(s for s in info['streams'] if s['codec_type']=='video')
            self.assertGreater(float(video['duration']),3.0)
            self.assertLess(abs(float(video['duration'])-3.3),.30)
            ass=(p/'captions.ass').read_text(encoding='utf8')
            self.assertIn('Style: Card',ass)
            self.assertIn('\\pos(',ass)
            self.assertIn('इतिहास',ass)
            self.assertFalse(',0,0,0,3,22,0,8,' in ass)

if __name__=='__main__':unittest.main()
