import unittest
from pathlib import Path
from studio.config import ROOT,load_config
class ReleaseDefaults(unittest.TestCase):
    def test_history_settings(self):
        c=load_config()
        self.assertEqual(c['channel']['language'], 'Hindi')
        self.assertTrue(c.get('cinematic', {}).get('enabled', True))
        self.assertEqual(c['schedule']['videos_per_day'], 2)
        self.assertEqual(c['schedule']['publish_times'], ['12:30','19:30'])
        self.assertEqual(c['voice']['engine'], 'gemini')
        self.assertEqual(c['motion']['i2v_max_scenes'],0)
        self.assertEqual(c['motion']['secondary_punch'],1.12)
        self.assertTrue(c['youtube']['require_manual_approval'])
        self.assertFalse(c['youtube']['enabled'])
    def test_safe_settings_templates_included(self):
        # Patch upgrades must NOT package private tokens or overwrite a user's
        # actual config.toml. The launcher handles existing settings migration.
        self.assertTrue((ROOT/'.env.example').is_file())
        self.assertTrue((ROOT/'config.example.toml').is_file())
        self.assertIn('.env', (ROOT/'.gitignore').read_text())
    def test_launcher(self):
        self.assertTrue((ROOT/'START_STUDIO.bat').exists())
        self.assertTrue((ROOT/'studio_bootstrap.py').exists())
