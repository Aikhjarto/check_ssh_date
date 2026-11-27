# Tests for check_ssh_date.py with a fake ssh in PATH.
#
# Run with: python3 -m unittest discover -s tests -v

import os
import stat
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest

PLUGIN = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                      '..', 'check_ssh_date.py')


class CheckSshDateTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.bindir = self.tmp.name
        self.argsfile = os.path.join(self.tmp.name, 'args')

    def tearDown(self):
        self.tmp.cleanup()

    def fake_ssh(self, body):
        # the fake ssh records its arguments, one per line
        path = os.path.join(self.bindir, 'ssh')
        with open(path, 'w') as f:
            f.write('#!/bin/sh\n'
                    f'printf "%s\\n" "$@" > "{self.argsfile}"\n'
                    + textwrap.dedent(body))
        os.chmod(path, stat.S_IRWXU)

    def fake_offset(self, offset, fmt='%.9f'):
        # print the local time minus offset, like a remote clock behind by
        # offset seconds
        self.fake_ssh(f'''\
            python3 -c 'import time; print("{fmt}" % (time.time() - {offset}))'
            ''')

    def run_plugin(self, *args):
        env = dict(os.environ, PATH=self.bindir + os.pathsep + os.environ['PATH'])
        p = subprocess.run([sys.executable, PLUGIN] + list(args),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           universal_newlines=True, env=env, timeout=30)
        return p.returncode, p.stdout.strip()

    def ssh_args(self):
        with open(self.argsfile) as f:
            return f.read().splitlines()

    def test_ok(self):
        self.fake_offset(0)
        rc, out = self.run_plugin('-H', 'host', '-w', '1', '-c', '5')
        self.assertEqual(rc, 0, out)
        self.assertTrue(out.startswith('SSH DATE OK - the remote time is off by '), out)
        self.assertIn("|'offset'=", out)
        self.assertIn('s;-1:1;-5:5;; ', out)
        self.assertNotIn(')', out)
        self.assertRegex(out, r"'ssh_time'=\d+\.\d{3}s;;;0;$")

    def test_warning(self):
        self.fake_offset(3)
        rc, out = self.run_plugin('-H', 'host', '-w', '1', '-c', '5')
        self.assertEqual(rc, 1, out)
        self.assertIn('SSH DATE WARNING', out)

    def test_critical_remote_ahead(self):
        self.fake_offset(-10)
        rc, out = self.run_plugin('-H', 'host', '-w', '1', '-c', '5')
        self.assertEqual(rc, 2, out)
        self.assertRegex(out, r'off by -(9\.9|10)')

    def test_date_without_nanoseconds(self):
        # busybox or BSD date without %N
        self.fake_offset(0, fmt='%d.N')
        rc, out = self.run_plugin('-H', 'host', '-w', '1', '-c', '5')
        self.assertEqual(rc, 0, out)
        self.fake_offset(0, fmt='%d.%%N')
        rc, out = self.run_plugin('-H', 'host', '-w', '1', '-c', '5')
        self.assertEqual(rc, 0, out)
        # busybox on OpenWrt: the unsupported %N becomes nothing, only the dot is left
        self.fake_offset(0, fmt='%d.')
        rc, out = self.run_plugin('-H', 'host', '-w', '1', '-c', '5')
        self.assertEqual(rc, 0, out)
        self.fake_offset(7, fmt='%d.')
        rc, out = self.run_plugin('-H', 'host', '-w', '1', '-c', '5')
        self.assertEqual(rc, 2, out)

    def test_ssh_arguments(self):
        self.fake_offset(0)
        rc, out = self.run_plugin('-H', 'host', '-u', 'mon', '-p', '2222',
                                  '-i', '/k', '-w', '1', '-c', '5', '-t', '7')
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.ssh_args(),
                         ['-o', 'BatchMode=yes', '-o', 'ConnectTimeout=7',
                          '-l', 'mon', '-p', '2222', '-i', '/k',
                          '--', 'host', 'LC_ALL=C date +%s.%N'])

    def test_ssh_failure(self):
        self.fake_ssh('''\
            echo "ssh: connect to host host port 22: Connection refused" >&2
            exit 255
            ''')
        rc, out = self.run_plugin('-H', 'host', '-w', '1', '-c', '5')
        self.assertEqual(rc, 3, out)
        self.assertEqual(out, 'SSH DATE UNKNOWN - ssh exited with 255: ssh: '
                              'connect to host host port 22: Connection refused')

    def test_ssh_timeout(self):
        self.fake_ssh('exec sleep 5\n')
        start = time.time()
        rc, out = self.run_plugin('-H', 'host', '-w', '1', '-c', '5', '-t', '1')
        self.assertEqual(rc, 3, out)
        self.assertIn('did not finish within 1 seconds', out)
        self.assertLess(time.time() - start, 4)

    def test_unexpected_output(self):
        self.fake_ssh('echo "Welcome!"\n')
        rc, out = self.run_plugin('-H', 'host', '-w', '1', '-c', '5')
        self.assertEqual(rc, 3, out)
        self.assertIn('unexpected output of date on the remote host: "Welcome!"', out)

    def test_invalid_thresholds(self):
        self.fake_offset(0)
        rc, out = self.run_plugin('-H', 'host', '-w', '5', '-c', '1')
        self.assertEqual(rc, 3, out)
        self.assertIn('must not be above', out)
        rc, out = self.run_plugin('-H', 'host', '-w', '-1', '-c', '1')
        self.assertEqual(rc, 3, out)

    def test_usage_error_is_unknown(self):
        rc, out = self.run_plugin('-w', '1', '-c', '5')
        self.assertEqual(rc, 3, out)
        rc, out = self.run_plugin('-H', 'host', '-w', 'x', '-c', '5')
        self.assertEqual(rc, 3, out)

    def test_version(self):
        rc, out = self.run_plugin('-V')
        self.assertEqual(rc, 0)
        self.assertRegex(out, r'^check_ssh_date\.py \d+\.\d+')


if __name__ == '__main__':
    unittest.main()
