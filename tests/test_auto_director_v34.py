"""Tests for local segmentation assistant and new transparent editorial overlays."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

from studio import auto_motion, living, render, smart_graphics


class AutoDirectorTests(unittest.TestCase):
    def _story(self, root: Path, shade=(40,60,80)):
        images=root/'video'/'images'
        images.mkdir(parents=True)
        img=images/'scene_01.png'
        cv2.imwrite(str(img),np.full((512,288,3),shade,dtype=np.uint8))
        return img

    def test_semantic_water_respects_person_mask(self):
        with tempfile.TemporaryDirectory() as tmp:
            img=self._story(Path(tmp))
            p=np.zeros((4,512,288),dtype=np.float32)
            p[0,:,:]=.10
            p[2,250:500,:]=.95  # trained model sees water
            p[3,290:430,110:185]=.98  # person standing in river
            cls=np.argmax(p,axis=0).astype(np.uint8)
            with patch.object(auto_motion,'is_installed',return_value=True), \
                 patch.object(auto_motion,'predict_semantics',return_value=(p,cls)), \
                 patch.object(auto_motion,'_fire_region',return_value=None), \
                 patch.object(auto_motion,'_foliage_region',return_value=None):
                proposals=auto_motion.analyze_scene(img)
            found=[x for x in proposals if x.effect=='water']
            self.assertEqual(len(found),1)
            self.assertEqual(np.count_nonzero(found[0].mask[315:395,125:165]),0)
            self.assertGreater(np.count_nonzero(found[0].mask[315:395,20:60]),1500)

    def test_only_confident_regions_saved_and_user_mask_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            img=self._story(root)
            painted=np.zeros((512,288),np.uint8)
            painted[250:320,40:120]=255
            living.write_mask(img,'water',painted)
            proposal=auto_motion.Proposal('fire',np.ones((512,288),np.uint8)*255,
                                          .8,'mock','mock')
            with patch.object(auto_motion,'analyze_scene',return_value=[proposal]), \
                 patch.object(auto_motion,'is_installed',return_value=True):
                rep=auto_motion.analyze_story([img],save=True)
            self.assertEqual(rep['saved'],0)
            self.assertIn('user-saved',rep['scenes'][0]['skipped'][0])
            self.assertIn('water',living.list_masks(img))
            self.assertNotIn('fire',living.list_masks(img))

    def test_auto_mask_provenance_and_lower_strength(self):
        with tempfile.TemporaryDirectory() as tmp:
            img=self._story(Path(tmp))
            arr=np.zeros((512,288),np.uint8);arr[50:100,40:80]=255
            target=living.write_mask(img,'clouds',arr,source='auto')
            meta=json.loads(target.with_suffix('.json').read_text())
            self.assertEqual(meta['source'],'auto')
            self.assertEqual(meta['strength_multiplier'],.55)
            living.write_mask(img,'clouds',arr,source='manual')
            self.assertFalse(target.with_suffix('.json').exists())

    def test_no_installed_model_does_not_invent_water_masks(self):
        with tempfile.TemporaryDirectory() as tmp:
            img=self._story(Path(tmp))
            with patch.object(auto_motion,'is_installed',return_value=False), \
                 patch.object(auto_motion,'_fire_region',return_value=None), \
                 patch.object(auto_motion,'_foliage_region',return_value=None):
                props=auto_motion.analyze_scene(img)
                rep=auto_motion.analyze_story([img],save=True,install=False)
            self.assertFalse(any(p.effect in ('water','clouds') for p in props))
            self.assertEqual(rep['saved'],0)
            self.assertFalse(rep['trained_model_used'])

    def test_bright_courtyard_not_fire(self):
        # Regression: saffron garments in supplied Nalanda screenshot were once
        # treated as moving flames, producing visual artifacts.
        screenshot=Path(__file__).parents[3]/'frame_5.png'
        if screenshot.exists():
            self.assertNotIn('fire',[p.effect for p in auto_motion.analyze_scene(screenshot)])

    def test_labels_are_not_opaque_boxes_and_positioned(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            img=self._story(root)
            path=root/'captions.ass'
            words=[{'text':'नमस्ते','start':.25,'end':.9}]
            render.write_ass(words,'सात दिनों में नालंदा जल गया?',path,
                             {'width':1080,'height':1920,'caption_font':'Nirmala UI',
                              'caption_size':88},4.0,
                             cards=[{'text':'1193 ई. • नालंदा','start':3.1,'end':3.95,'image':img}],
                             scene_images=[img])
            content=path.read_text(encoding='utf8')
            hook=next(x for x in content.splitlines() if x.startswith('Style: Hook'))
            card=next(x for x in content.splitlines() if x.startswith('Style: Card'))
            self.assertIn(',1,4,2,5,',hook) # BorderStyle=1
            self.assertIn(',1,3,2,5,',card)
            self.assertIn(r'\pos(540,',content)
            self.assertNotIn(r'\move(-20,',content)
            self.assertTrue(any(line.startswith('Dialogue: 0,') for line in content.splitlines()))

    def test_face_zone_avoided_by_graphics(self):
        with tempfile.TemporaryDirectory() as tmp:
            img=self._story(Path(tmp))
            cy=smart_graphics.overlay_y(img,kind='hook')
            self.assertTrue(150<=cy<=1100)
            self.assertLess(cy,1200)

    def test_download_failure_preserves_no_old_invalid_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            model=Path(tmp)/'test.onnx'
            with patch.object(auto_motion,'MODEL_PATH',model), \
                 patch('urllib.request.urlopen',side_effect=OSError('offline')):
                with self.assertRaises(OSError):
                    auto_motion.install_model(timeout=1)
                self.assertFalse(model.exists())
                self.assertFalse(model.with_suffix('.onnx.part').exists())


if __name__=='__main__':
    unittest.main()
