import socket
import unittest
from pathlib import Path
from unittest.mock import patch
import studio_bootstrap as startup

class StartupTests(unittest.TestCase):
    def test_port_detection(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(('127.0.0.1', 0))
            port = s.getsockname()[1]
            s.listen(1)
            self.assertFalse(startup.port_is_available(port))
        self.assertTrue(startup.port_is_available(port))

    def test_credential_count_empty_and_missing(self):
        self.assertEqual(startup.credential_count(Path('/not-a-real-project-key-file')), 0)
        
        with __import__('tempfile').TemporaryDirectory() as t:
            blank = Path(t) / '.env'
            blank.write_text('GEMINI_API_KEY=\nGROQ_API_KEY=\n')
            self.assertEqual(startup.credential_count(blank), 0)

    def test_retry_port_when_busy(self):
        class FakeStdout:
            def __iter__(self):
                return iter(['Local URL: http://localhost:8502\n'])
        class FakeProc:
            stdout = FakeStdout()
            def wait(self): return 0
        ports = []
        def available(p):
            ports.append(p)
            return p != 8501
        with patch.object(startup, 'port_is_available', side_effect=available), \
             patch.object(startup.subprocess, 'Popen', return_value=FakeProc()) as p:
            result = startup.start_streamlit(Path('python'))
        self.assertEqual(result, 0)
        self.assertEqual(ports, [8501, 8502])
        self.assertEqual(p.call_args.args[0][p.call_args.args[0].index('--server.port')+1], '8502')

if __name__ == '__main__': unittest.main()
