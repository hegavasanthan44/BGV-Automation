import contextlib
import io
import socket
import shutil
import sys
import subprocess
import tempfile
import unittest
from pathlib import Path
from scripts.run_demo import services,safe_command,ensure_ports_free,Service,Demo
from scripts.check_delivery import private_path,add_ignore,check

class DeliveryTests(unittest.TestCase):
    def test_service_inventory(self):
        self.assertEqual([s.port for s in services()],[8000,8501,8502,8503,8504,8505])
        self.assertEqual(len(services(True)),7)
        self.assertEqual(services(True)[-1].module,"scripts.run_agent")
        self.assertNotIn("--reload",safe_command(services()[0]))
        self.assertIn("127.0.0.1",safe_command(services()[0]))
    def test_conflict_detected(self):
        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as sock:
            sock.bind(("127.0.0.1",0));sock.listen()
            port=sock.getsockname()[1]
            with self.assertRaises(RuntimeError):ensure_ports_free([Service("test","unused",(),port)])
            # The original listener is not stopped.
            self.assertGreater(sock.fileno(),0)
    def test_paths_only(self):
        for name in (".env","secrets/gmail_token.json","backend/__pycache__/a.pyc","venv/lib/x",
                     ".phase11_1_backups/example","some/backups/postgres.dump","BGV_Monitoring.xlsx"):
            self.assertTrue(private_path(name),name)
        for name in ("README.md",".env.example","backend/main.py","dummy_documents/BGV_Form.pdf"):
            self.assertFalse(private_path(name),name)
    def test_ignore_idempotent(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/".gitignore";p.write_text("my-private-rule\n")
            with contextlib.redirect_stdout(io.StringIO()):
                add_ignore(root);first=p.read_text()
                add_ignore(root)
            self.assertEqual(first,p.read_text())
            self.assertIn("my-private-rule",first)
            self.assertIn(".env",first)
    def test_launcher_owned_child_shutdown(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/"demo_probe.py").write_text("import time\ntime.sleep(60)\n")
            demo=Demo(root,root)
            other=subprocess.Popen([sys.executable,"-c","import time; time.sleep(60)"])
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    proc,log=demo.start(Service("probe","demo_probe"))
                    self.assertIsNone(proc.poll())
                    demo.stop()
                self.assertIsNotNone(proc.poll())
                self.assertIsNone(other.poll())
                self.assertTrue(log.is_file())
            finally:
                demo.stop()
                other.terminate();other.wait(timeout=5)
    @unittest.skipUnless(shutil.which("git"),"Git unavailable")
    def test_git_guard(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            subprocess.run(["git","init","-q",str(root)],check=True)
            with contextlib.redirect_stdout(io.StringIO()):
                add_ignore(root);self.assertEqual(check(root),0)
            (root/".env").write_text("FAKE_TEST_KEY=not-a-secret")
            subprocess.run(["git","-C",str(root),"add","-f",".env"],check=True)
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(check(root),1)
            self.assertNotIn("FAKE_TEST_KEY",out.getvalue())
            self.assertIn("REVIEW: .env",out.getvalue())

if __name__=="__main__":unittest.main()
