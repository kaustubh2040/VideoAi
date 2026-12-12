"""Evidence of safe automation and learning; no mocks of live provider success."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import cv2
import numpy as np
from studio import auto_motion,living,motion_learning

class GroundedAgentTests(unittest.TestCase):
    def setup_story(self,root,n=4):
        d=root/'video'/'images';d.mkdir(parents=True,exist_ok=True)
        shots=[]
        for i in range(1,n+1):
            p=d/f'scene_{i:02d}.png'
            im=np.full((512,288,3),(40,80,120),np.uint8)
            cv2.imwrite(str(p),im); shots.append(p)
        return shots

    def test_prompt_veto_prevents_firing_orange_uniform(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=self.setup_story(Path(tmp),1)[0]
            with patch.object(auto_motion,'_fire_region',return_value=np.ones((512,288),np.uint8)*255),\
                 patch.object(auto_motion,'_session',return_value=None):
                x=auto_motion.analyze_scene(p,context={'image_prompt':'Orange-clad soldiers in stone courtyard'})
            self.assertFalse(any(v.effect=='fire' for v in x))
            self.assertFalse(auto_motion.scene_mentions('fire',{'image_prompt':'no fire or flames, man in robe'}))
            self.assertTrue(auto_motion.scene_mentions('fire',{'image_prompt':'torches burn near a fortress'}))

    def test_absent_plan_does_not_approve_heuristics(self):
        with tempfile.TemporaryDirectory() as tmp:
            shots=self.setup_story(Path(tmp),1)
            with patch.object(auto_motion,'is_installed',return_value=False):
                report=auto_motion.analyze_story(shots,save=True)
            self.assertEqual(report['saved'],0)
            self.assertIn('missing scene plan', report['scenes'][0]['skipped'][0])

    def test_global_priority_and_per_class_diversity(self):
        with tempfile.TemporaryDirectory() as tmp:
            shots=self.setup_story(Path(tmp))
            context=[{'image_prompt':f'scene {i} fire beside a river'} for i in range(4)]
            (shots[0].parent.parent/'plan.json').write_text(json.dumps({'scenes':context}))
            def predict(path,**kwargs):
                i=living.scene_id(path)
                return [auto_motion.Proposal('water' if i==4 else 'fire',
                    np.pad(np.full((70,60),255,np.uint8),((100,342),(70,158))),
                    .98 if i==4 else .79,'dummy','test')]
            with patch.object(auto_motion,'analyze_scene',side_effect=predict), \
                 patch.object(auto_motion,'is_installed',return_value=False):
                r=auto_motion.analyze_story(shots,save=True,maximum_scenes=2)
            self.assertEqual(r['saved'],2)
            self.assertIn('water', living.list_masks(shots[-1]))
            self.assertEqual(len([x for x in shots if living.has_masks(x)]),2)
            self.assertTrue((shots[0].parent.parent/'auto_motion_preview.jpg').is_file())

    def test_clear_only_auto_preserves_manual(self):
        with tempfile.TemporaryDirectory() as tmp:
            shots=self.setup_story(Path(tmp),2)
            mask=np.zeros((512,288),np.uint8);mask[50:100,25:70]=255
            living.write_mask(shots[0],'fire',mask,source='auto')
            living.write_mask(shots[1],'fire',mask,source='manual')
            self.assertEqual(auto_motion.clear_auto_masks(shots),1)
            self.assertFalse(living.has_masks(shots[0]))
            self.assertTrue(living.has_masks(shots[1]))

    def test_user_supervised_histogram_veto(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            shots=self.setup_story(root,2)
            mask=np.zeros((512,288),np.uint8);mask[200:270,80:170]=255
            for p in shots:
                pic=np.zeros((512,288,3),np.uint8)
                pic[200:270,80:170]=(0,150,255) # orange in BGR
                cv2.imwrite(str(p),pic)
                living.write_mask(p,'fire',mask,source='manual')
            self.assertEqual(motion_learning.count_examples(root)['fire'],2)
            blue=np.zeros((512,288,3),np.uint8);blue[:]=(255,100,50)
            self.assertFalse(motion_learning.appearance_agrees('fire',blue,mask,root=root)[0])
            painted=cv2.imread(str(shots[0]))
            self.assertTrue(motion_learning.appearance_agrees('fire',painted,mask,root=root)[0])

    def test_conservative_fire_detection_with_face_guard(self):
        # Use constructed flame tongues rather than assuming pixel geometry
        # from one particular generated image.
        with tempfile.TemporaryDirectory() as tmp:
            p=self.setup_story(Path(tmp),1)[0]
            im=np.full((512,288,3),(20,20,20),np.uint8)
            for x in range(20,48,6):
                cv2.ellipse(im,(x,310),(4,40+(x%9)),0,0,360,(0,125,205),-1)
            cv2.circle(im,(32,290),14,(20,240,255),-1)
            cv2.line(im,(28,335),(29,275),(15,255,255),5)
            cv2.circle(im,(40,315),7,(0,250,255),-1)
            cv2.imwrite(str(p),im)
            with patch.object(auto_motion,'_face_guard',return_value=np.zeros((512,288),np.uint8)),\
                 patch.object(auto_motion,'_session',return_value=None):
                props=auto_motion.analyze_scene(p,context={'image_prompt':'flames and torches beside fort'},learned_examples=False)
            self.assertTrue(any(x.effect=='fire' for x in props))

if __name__=='__main__': unittest.main()
