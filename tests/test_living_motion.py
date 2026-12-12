"""Regression tests for one-video-per-click and opt-in, mask-bounded motion."""
import contextlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
from PIL import Image

from studio import living, pipeline
from studio.living_ui import color_mask


class LivingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name) / "one_video"
        (self.folder / "images").mkdir(parents=True)
        self.image = self.folder / "images" / "scene_01.png"
        H, W = 512, 288
        yy, xx = np.mgrid[:H, :W]
        picture = np.dstack(((xx * 3 + yy) % 256, (xx + yy * 2) % 256,
                             (yy * 3 + 100) % 256)).astype(np.uint8)
        cv2.imwrite(str(self.image), picture)
        self.mask = np.zeros((512, 288), np.uint8)
        self.mask[210:330, 40:240] = 255

    def tearDown(self):
        self.temp.cleanup()

    def test_no_mask_does_not_change_original_path(self):
        self.assertFalse(living.has_masks(self.image))
        self.assertEqual(living.list_masks(self.image), {})

    def test_only_masked_region_changes(self):
        living.write_mask(self.image, "water", self.mask)
        self.assertTrue(living.has_masks(self.image))
        base, prepared = living._prepare(self.image, 288, 512)
        before = living.animate_frame(base, prepared, 0.0)
        after = living.animate_frame(base, prepared, 1.5)
        outside = self.mask == 0
        self.assertTrue(np.array_equal(before[outside], after[outside]))
        self.assertGreater(np.mean(np.abs(before[~outside].astype(float) - after[~outside].astype(float))), 0.01)
        living.delete_mask(self.image, "water")
        self.assertFalse(living.has_masks(self.image))

    def test_effect_masks_do_not_touch_unpainted_regions(self):
        for effect in living.EFFECTS:
            with self.subTest(effect=effect):
                living.write_mask(self.image, effect, self.mask)
                base, prepared = living._prepare(self.image, 288, 512)
                moved = living.animate_frame(base, prepared, 2.0)
                self.assertTrue(np.array_equal(base[self.mask == 0], moved[self.mask == 0]))
                living.delete_mask(self.image, effect)

    def test_real_ffmpeg_preview_and_dimensions(self):
        living.write_mask(self.image, "fire", self.mask)
        preview = self.folder / "preview.mp4"
        living.render_preview(self.image, preview, seconds=1.0, width=144, height=256)
        self.assertGreater(preview.stat().st_size, 500)
        cap = cv2.VideoCapture(str(preview))
        self.assertEqual((int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))),
                         (144, 256))
        count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        cap.release()
        self.assertGreater(count, 9)

    def test_bad_mask_rejected(self):
        with self.assertRaises(ValueError):
            living.write_mask(self.image, "fire", np.zeros((512, 288), np.uint8))
        with self.assertRaises(ValueError):
            living.mask_file(self.image, "../not_allowed")

    def test_color_mask_excludes_untouched_background(self):
        canvas = np.zeros((40, 40, 4), np.uint8)
        canvas[:, :, 3] = 0
        canvas[5:25, 7:29, :3] = (23, 169, 232)
        canvas[5:25, 7:29, 3] = 255
        m = color_mask(canvas, "#17A9E8")
        self.assertEqual(int(m.sum()), 20 * 22 * 255)


class SingleClickTests(unittest.TestCase):
    def test_exactly_one_attempt_even_if_qa_fails(self):
        result = {"status": "failed_qa", "video": "video.mp4"}
        with patch.object(pipeline, "RunLock", return_value=contextlib.nullcontext()), \
             patch.object(pipeline, "make_one", return_value=result) as make_one:
            self.assertEqual(pipeline.make_interactive({}), [result])
            make_one.assert_called_once_with({})

    def test_failed_masked_rerender_restores_original(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            folder = root / 'test_1'
            (folder / 'images').mkdir(parents=True)
            (folder / 'audio').mkdir()
            im = folder / 'images' / 'scene_01.png'
            Image.new('RGB', (144, 256), (0, 100, 200)).save(im)
            living.write_mask(im, 'light', np.ones((256, 144), dtype=np.uint8) * 255)
            (folder / 'plan.json').write_text(json.dumps({'scenes': [{'narration': 'Hello'}]}))
            (folder / 'audio' / 'scene_01.wav').write_bytes(b'cached voice')
            (folder / 'audio' / 'scene_01.json').write_text(json.dumps({'text': 'Hello'}))
            original = b'original intact mp4'
            (folder / 'final_video.mp4').write_bytes(original)
            metadata = json.dumps({'status': 'ready_for_review', 'qa': {'passed': True}})
            (folder / 'meta.json').write_text(metadata)
            def bad_render(cfg, vid, **kwargs):
                (folder / 'final_video.mp4').write_bytes(b'bad output')
                (folder / 'meta.json').write_text(json.dumps({'status': 'failed_qa'}))
                return {'status': 'failed_qa', 'qa': {'passed': False}}
            with patch.object(pipeline, 'OUTPUT', root), \
                 patch.object(pipeline, 'RunLock', return_value=contextlib.nullcontext()), \
                 patch.object(pipeline, 'rerender', side_effect=bad_render):
                with self.assertRaisesRegex(RuntimeError, 'failed mandatory'):
                    pipeline.rerender_masked({}, 'test_1')
            self.assertEqual((folder / 'final_video.mp4').read_bytes(), original)
            self.assertEqual((folder / 'meta.json').read_text(), metadata)


    def test_multiple_applies_can_restore_first_original(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / 'my_video'
            (folder / 'images').mkdir(parents=True)
            (folder / 'audio').mkdir()
            scene = folder / 'images' / 'scene_01.png'
            Image.new('RGB', (144, 256), (20, 30, 45)).save(scene)
            living.write_mask(scene, 'clouds', np.ones((256, 144), np.uint8) * 255)
            (folder / 'plan.json').write_text(json.dumps({'scenes': [{'narration': 'Namaste'}]}))
            (folder / 'audio' / 'scene_01.wav').write_bytes(b'cached wav')
            (folder / 'audio' / 'scene_01.json').write_text(json.dumps({'text': 'Namaste'}))
            original = b'PRE_MOTION_VIDEO'
            (folder / 'final_video.mp4').write_bytes(original)
            original_meta = json.dumps({'status': 'ready_for_review', 'qa': {'passed': True}})
            (folder / 'meta.json').write_text(original_meta)
            seq = [b'FIRST_MOTION_VIDEO', b'SECOND_MOTION_VIDEO']
            def mocked_render(cfg, vid, **kwargs):
                (folder / 'final_video.mp4').write_bytes(seq.pop(0))
                return {'status': 'ready_for_review', 'qa': {'passed': True}}
            with patch.object(pipeline, 'OUTPUT', Path(temp)), \
                 patch.object(pipeline, 'RunLock', return_value=contextlib.nullcontext()), \
                 patch.object(pipeline, 'rerender', side_effect=mocked_render):
                pipeline.rerender_masked({}, 'my_video')
                pipeline.rerender_masked({}, 'my_video')
                self.assertEqual((folder / 'video_before_living_motion.mp4').read_bytes(), original)
                self.assertEqual((folder / 'final_video.mp4').read_bytes(), b'SECOND_MOTION_VIDEO')
                pipeline.restore_original_video('my_video')
                self.assertEqual((folder / 'final_video.mp4').read_bytes(), original)
                self.assertEqual((folder / 'meta.json').read_text(), original_meta)


if __name__ == '__main__':
    unittest.main()
