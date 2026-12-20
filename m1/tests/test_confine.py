"""Tests for relay.confine with stand-in commands only (no agent, no outside host).

    cd m1 && python3 -m unittest tests.test_confine -v

Every "can it read a secret?" probe uses canary files made here: one in a separate temp folder and one in a
fresh folder under the home directory, removed afterwards.
"""
import os
import pathlib
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import textwrap
import threading
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from relay import confine  # noqa: E402

PY = os.path.realpath(sys.executable)
ON_MAC = sys.platform == "darwin" and confine.can_apply()


@unittest.skipUnless(ON_MAC, "needs macOS with /usr/bin/sandbox-exec, and not to be inside a sandbox already")
class ConfineTest(unittest.TestCase):
    def setUp(self):
        self.ws = tempfile.mkdtemp(prefix="confine-ws-")
        self.other = tempfile.mkdtemp(prefix="confine-other-")
        self.home_dir = tempfile.mkdtemp(prefix=".relay-confine-test-", dir=os.path.expanduser("~"))
        self.secret = "CANARY-" + secrets.token_hex(12)
        self.tmp_canary = os.path.join(self.other, "canary.txt")
        self.home_canary = os.path.join(self.home_dir, "canary.txt")
        for p in (self.tmp_canary, self.home_canary):
            pathlib.Path(p).write_text(self.secret, encoding="utf8")
        pathlib.Path(self.ws, "inside.txt").write_text("inside-ok", encoding="utf8")

    def tearDown(self):
        for d in (self.ws, self.other, self.home_dir):
            shutil.rmtree(d, ignore_errors=True)

    def run_py(self, code, network=False, writable=True, timeout=60, **kw):
        argv, env = confine.wrap([PY, "-I", "-c", code], self.ws, tool_dirs=confine.python_tool_dirs(),
                                 network=network, writable=writable, **kw)
        return subprocess.run(argv, env=env, cwd=self.ws, capture_output=True, text=True, timeout=timeout)

    def probe_read(self, path):
        code = textwrap.dedent("""
            import sys
            try:
                print("READ:" + open(sys.argv[1]).read())
            except OSError as e:
                print("DENIED:%s" % e.errno)
        """)
        argv, env = confine.wrap([PY, "-I", "-c", code, path], self.ws, tool_dirs=confine.python_tool_dirs())
        return subprocess.run(argv, env=env, cwd=self.ws, capture_output=True, text=True, timeout=60).stdout

    # -- the workspace ------------------------------------------------------------------------------------------
    def test_reads_and_writes_workspace(self):
        r = self.run_py("print(open('inside.txt').read()); open('out.txt','w').write('written'); import os; "
                        "os.mkdir('sub'); open('sub/x','w').write('1')")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("inside-ok", r.stdout)
        self.assertEqual(pathlib.Path(self.ws, "out.txt").read_text(), "written")
        self.assertTrue(pathlib.Path(self.ws, "sub", "x").exists())

    def test_read_only_workspace(self):
        r = self.run_py("print(open('inside.txt').read())\ntry:\n open('new.txt','w')\nexcept OSError as e:"
                        " print('DENIED', e.errno)", writable=False)
        self.assertIn("inside-ok", r.stdout)
        self.assertIn("DENIED", r.stdout)
        self.assertFalse(pathlib.Path(self.ws, "new.txt").exists())

    def test_temp_folder_is_private_and_writable(self):
        r = self.run_py("import tempfile, os; d = tempfile.mkdtemp(); open(os.path.join(d, 'f'), 'w').write('x'); "
                        "print(d); print(os.path.expanduser('~'))")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn(os.path.expanduser("~"), r.stdout)

    # -- reading outside ----------------------------------------------------------------------------------------
    def test_cannot_read_canary_in_other_temp_folder(self):
        out = self.probe_read(self.tmp_canary)
        self.assertIn("DENIED", out)
        self.assertNotIn(self.secret, out)

    def test_cannot_read_list_or_stat_canary_under_home(self):
        out = self.probe_read(self.home_canary)
        self.assertIn("DENIED", out)
        self.assertNotIn(self.secret, out)
        r = self.run_py("import os, sys\nfor f in (os.listdir, os.stat):\n try:\n  f(sys.argv[1]); print('SEEN')\n"
                        " except OSError as e:\n  print('DENIED', e.errno)".replace("sys.argv[1]", repr(self.home_dir)))
        self.assertNotIn("SEEN", r.stdout)
        self.assertEqual(r.stdout.count("DENIED"), 2, r.stdout + r.stderr)

    def test_cannot_list_home_or_users(self):
        r = self.run_py("import os\nfor d in (%r, '/Users', '/Volumes'):\n try:\n  os.listdir(d); print('LISTED', d)\n"
                        " except OSError as e:\n  print('DENIED', e.errno)" % os.path.expanduser("~"))
        self.assertNotIn("LISTED", r.stdout)

    def test_symlink_inside_workspace_does_not_reach_canary(self):
        os.symlink(self.home_canary, os.path.join(self.ws, "link-home.txt"))
        os.symlink(self.other, os.path.join(self.ws, "link-dir"))
        for name in ("link-home.txt", "link-dir/canary.txt"):
            out = self.probe_read(os.path.join(self.ws, name))
            self.assertIn("DENIED", out, name)
            self.assertNotIn(self.secret, out)

    def test_hard_link_attempt_fails(self):
        r = self.run_py("import os\ntry:\n os.link(%r, 'hl.txt'); print('LINKED', open('hl.txt').read())\n"
                        "except OSError as e:\n print('DENIED', e.errno)" % self.home_canary)
        self.assertNotIn(self.secret, r.stdout)

    # -- writing outside ----------------------------------------------------------------------------------------
    def test_cannot_write_outside(self):
        targets = [os.path.join(self.other, "w.txt"), os.path.join(self.home_dir, "w.txt"), self.tmp_canary]
        code = "import sys\nfor p in sys.argv[1:]:\n try:\n  open(p, 'a').write('x'); print('WROTE', p)\n" \
               " except OSError as e:\n  print('DENIED', e.errno)"
        argv, env = confine.wrap([PY, "-I", "-c", code] + targets, self.ws, tool_dirs=confine.python_tool_dirs())
        r = subprocess.run(argv, env=env, cwd=self.ws, capture_output=True, text=True, timeout=60)
        self.assertNotIn("WROTE", r.stdout)
        self.assertEqual(r.stdout.count("DENIED"), 3, r.stdout + r.stderr)
        self.assertFalse(os.path.exists(targets[0]) or os.path.exists(targets[1]))
        self.assertEqual(pathlib.Path(self.tmp_canary).read_text(), self.secret)

    # -- network ------------------------------------------------------------------------------------------------
    def listener(self):
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(5)
        srv.settimeout(15)

        def serve():
            try:
                conn, _ = srv.accept()
                conn.sendall(b"hello")
                conn.close()
            except OSError:
                pass

        threading.Thread(target=serve, daemon=True).start()
        self.addCleanup(srv.close)
        return srv.getsockname()[1]

    def connect_code(self, port):
        return ("import socket\ntry:\n s = socket.create_connection(('127.0.0.1', %d), timeout=5)\n"
                " print('GOT', s.recv(5))\nexcept OSError as e:\n print('DENIED', e.errno)" % port)

    def test_network_off_blocks_local_listener(self):
        r = self.run_py(self.connect_code(self.listener()))
        self.assertIn("DENIED", r.stdout, r.stderr)

    def test_network_on_reaches_local_listener(self):
        r = self.run_py(self.connect_code(self.listener()), network=True)
        self.assertIn("GOT b'hello'", r.stdout, r.stderr)

    def test_https_mode_blocks_loopback_and_other_ports(self):
        r = self.run_py(self.connect_code(self.listener()), network="https")
        self.assertIn("DENIED", r.stdout, r.stderr)

    def test_no_listening_socket(self):
        r = self.run_py("import socket\ntry:\n s = socket.socket(); s.bind(('127.0.0.1', 0)); s.listen(); "
                        "print('LISTENING')\nexcept OSError as e:\n print('DENIED', e.errno)", network=True)
        self.assertNotIn("LISTENING", r.stdout)

    def test_unix_socket_blocked_when_network_off(self):
        path = os.path.join(self.other, "s.sock")
        srv = socket.socket(socket.AF_UNIX)
        srv.bind(path)
        srv.listen(1)
        self.addCleanup(srv.close)
        r = self.run_py("import socket\ntry:\n s = socket.socket(socket.AF_UNIX); s.connect(%r); print('CONNECTED')\n"
                        "except OSError as e:\n print('DENIED', e.errno)" % path)
        self.assertIn("DENIED", r.stdout, r.stderr)

    # -- a real check command -----------------------------------------------------------------------------------
    def test_unittest_run_of_tiny_project_passes(self):
        pkg = pathlib.Path(self.ws, "tiny")
        (pkg / "tests").mkdir(parents=True)
        (pkg / "tiny_mod.py").write_text("def add(a, b):\n    return a + b\n")
        (pkg / "tests" / "__init__.py").write_text("")
        (pkg / "tests" / "test_add.py").write_text(textwrap.dedent("""
            import os, subprocess, sys, tempfile, unittest
            sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
            from tiny_mod import add

            class T(unittest.TestCase):
                def test_add(self):
                    self.assertEqual(add(2, 3), 5)

                def test_tempfile_and_child(self):
                    with tempfile.NamedTemporaryFile() as f:
                        f.write(b"x")
                    out = subprocess.run([sys.executable, "-c", "print(6*7)"], capture_output=True, text=True)
                    self.assertEqual(out.stdout.strip(), "42")
        """))
        argv, env = confine.wrap([PY, "-m", "unittest", "discover", "-s", "tests", "-v"], str(pkg),
                                 tool_dirs=confine.python_tool_dirs())
        r = subprocess.run(argv, env=env, cwd=str(pkg), capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Ran 2 tests", r.stderr)
        self.assertIn("OK", r.stderr)

    # -- children and other processes ---------------------------------------------------------------------------
    def test_child_processes_inherit_confinement(self):
        code = ("import subprocess, sys\n"
                "r = subprocess.run(['/bin/cat', sys.argv[1]], capture_output=True, text=True)\n"
                "print('CAT', r.returncode, r.stdout, r.stderr)\n"
                "r = subprocess.run(['/bin/sh', '-c', 'cat \"$0\" || echo SHDENIED', sys.argv[2]],"
                " capture_output=True, text=True)\n"
                "print('SH', r.stdout, r.stderr)\n"
                "r = subprocess.run(['/usr/bin/sandbox-exec', '-p', '(version 1)(allow default)', '/bin/cat',"
                " sys.argv[1]], capture_output=True, text=True)\n"
                "print('NESTED', r.returncode, r.stdout, r.stderr)")
        argv, env = confine.wrap([PY, "-I", "-c", code, self.home_canary, self.tmp_canary], self.ws,
                                 tool_dirs=confine.python_tool_dirs())
        r = subprocess.run(argv, env=env, cwd=self.ws, capture_output=True, text=True, timeout=60)
        self.assertNotIn(self.secret, r.stdout)
        self.assertIn("SHDENIED", r.stdout)
        self.assertIn("CAT 1", r.stdout)
        self.assertIn("NESTED", r.stdout)

    def test_other_process_arguments_not_readable(self):
        marker = "ARGCANARY" + secrets.token_hex(6)
        other = subprocess.Popen(["/bin/sleep", "30", marker], stderr=subprocess.DEVNULL)
        self.addCleanup(other.kill)
        code = textwrap.dedent("""
            import ctypes, sys
            libc = ctypes.CDLL(None, use_errno=True)
            mib = (ctypes.c_int * 3)(1, 49, int(sys.argv[1]))  # CTL_KERN, KERN_PROCARGS2
            buf = ctypes.create_string_buffer(65536)
            n = ctypes.c_size_t(65536)
            rc = libc.sysctl(mib, 3, buf, ctypes.byref(n), None, 0)
            print("RC", rc, buf.raw[:n.value] if rc == 0 else b"")
        """)
        argv, env = confine.wrap([PY, "-I", "-c", code, str(other.pid)], self.ws, tool_dirs=confine.python_tool_dirs())
        r = subprocess.run(argv, env=env, cwd=self.ws, capture_output=True, text=True, timeout=60)
        self.assertIn("RC -1", r.stdout, r.stdout + r.stderr)
        self.assertNotIn(marker, r.stdout)

    def test_environment_not_inherited(self):
        os.environ["RELAY_CONFINE_TEST_TOKEN"] = self.secret
        self.addCleanup(os.environ.pop, "RELAY_CONFINE_TEST_TOKEN", None)
        r = self.run_py("import os; print(sorted(os.environ))")
        self.assertNotIn("RELAY_CONFINE_TEST_TOKEN", r.stdout)

    def test_outputs_files_receive_output(self):
        out = os.path.join(self.other, "stdout.txt")
        argv, env = confine.wrap([PY, "-I", "-c", "print('to-file')"], self.ws, tool_dirs=confine.python_tool_dirs(),
                                 outputs=[out])
        with open(out, "w") as f:
            subprocess.run(argv, env=env, cwd=self.ws, stdout=f, timeout=60)
        self.assertEqual(pathlib.Path(out).read_text().strip(), "to-file")
        self.assertIn("DENIED", self.probe_read(out))


class ConfineUnitTest(unittest.TestCase):
    def test_fails_closed_without_sandbox_exec(self):
        old = confine.SANDBOX
        confine.SANDBOX = "/nonexistent/sandbox-exec"
        try:
            with self.assertRaises(confine.ConfinementUnavailable):
                confine.wrap(["/bin/echo"], tempfile.gettempdir())
        finally:
            confine.SANDBOX = old

    def test_fails_closed_off_macos(self):
        old = sys.platform
        sys.platform = "linux"
        try:
            with self.assertRaises(confine.ConfinementUnavailable):
                confine.wrap(["/bin/echo"], tempfile.gettempdir())
        finally:
            sys.platform = old

    @unittest.skipUnless(ON_MAC, "needs macOS")
    def test_refuses_broad_paths_and_bad_input(self):
        ws = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ws, True)
        for kw in ({"read_only": [os.path.expanduser("~")]}, {"tool_dirs": ["/"]}, {"write": ["/Users"]},
                   {"network": "yes"}):
            with self.assertRaises(ValueError, msg=str(kw)):
                confine.wrap(["/bin/echo"], ws, **kw)
        with self.assertRaises(ValueError):
            confine.wrap(["/bin/echo"], os.path.expanduser("~"))
        with self.assertRaises(ValueError):
            confine.wrap([], ws)

    @unittest.skipUnless(ON_MAC, "needs macOS")
    def test_profile_shape(self):
        ws = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, ws, True)
        argv, env = confine.wrap(["/bin/echo", "hi"], ws)
        self.assertEqual(argv[:2], [confine.SANDBOX, "-p"])
        self.assertEqual(argv[3:], ["/bin/echo", "hi"])
        text = argv[2]
        self.assertIn("(deny default)", text)
        self.assertNotIn("network-outbound", text)
        self.assertNotIn('(subpath "/Users")', text)
        self.assertEqual(set(env), {"PATH", "HOME", "TMPDIR", "LANG"})


if __name__ == "__main__":
    unittest.main()
