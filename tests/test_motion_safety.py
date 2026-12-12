import unittest
from pathlib import Path
import tempfile
import numpy as np
from PIL import Image

from studio import motion

class MotionSafetyTests(unittest.TestCase):
    @unittest.skipIf(not motion.available(), "OpenCV not installed")
    def test_protection_shape_and_range(self):
        img = np.zeros((80, 48, 3), np.uint8)
        mask = motion.subject_protection(img)
        self.assertEqual(mask.shape, (80, 48))
        self.assertGreaterEqual(mask.min(), 0)
        self.assertLessEqual(mask.max(), 1)

    @unittest.skipIf(not motion.available(), "OpenCV not installed")
    def test_camera_bounded(self):
        for name in ("zoom_in", "zoom_out", "pan_left", "pan_right", "pan_up"):
            for t in (0, 0.5, 1):
                z, x, y = motion._camera(name, t, True)
                self.assertGreaterEqual(z, 1.0)
                self.assertLessEqual(z, 1.15)
                self.assertLessEqual(abs(x), 1)

    def test_config_and_launcher(self):
        from studio.config import ROOT, load_config
        cfg = load_config()
        self.assertEqual(cfg['motion']['engine'], 'living')
        self.assertEqual(cfg['motion']['i2v_max_scenes'], 0)
        self.assertTrue((ROOT/'START_STUDIO.bat').exists())
        self.assertNotIn('openai', cfg['llm']['order'])
        self.assertNotIn('openai', cfg['images']['order'])

if __name__ == '__main__':
    unittest.main()
