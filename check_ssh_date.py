#!/usr/bin/python3
# Nagios/Icinga plugin to check the clock offset of a remote host via ssh.
#
# Copyright (C) 2026 Thomas Wagner <wagner-thomas@gmx.at>
# SPDX-License-Identifier: GPL-2.0-or-later

import argparse
import re
import subprocess
import sys
import time

VERSION = '0.1.1'

OK, WARNING, CRITICAL, UNKNOWN = range(4)
STATE_NAMES = ('OK', 'WARNING', 'CRITICAL', 'UNKNOWN')


def finish(state, msg):
    print(f'SSH DATE {STATE_NAMES[state]} - {msg}')
    sys.exit(state)


class Parser(argparse.ArgumentParser):
    # argparse exits with 2 (CRITICAL) on a usage error; a plugin must
    # report it as UNKNOWN
    def error(self, message):
        self.print_usage(sys.stderr)
        finish(UNKNOWN, message)


def setup_parser():
    parser = Parser(
        prog='check_ssh_date.py',
        description='Runs "date" on a remote host via ssh and compares it '
                    'to the local date and time.')
    parser.add_argument('-H', '--host', required=True,
                        help='remote host (IP address or hostname)')
    parser.add_argument('-u', '--user',
                        help='remote user name; by default the local one or '
                             'the one from the ssh configuration')
    parser.add_argument('-p', '--port', type=int,
                        help='ssh port; by default 22 or the one from the '
                             'ssh configuration')
    parser.add_argument('-i', '--identity',
                        help='ssh private key file')
    parser.add_argument('-w', '--warning', type=float, required=True,
                        help='WARNING if the offset in seconds is above '
                             'this value')
    parser.add_argument('-c', '--critical', type=float, required=True,
                        help='CRITICAL if the offset in seconds is above '
                             'this value')
    parser.add_argument('-t', '--timeout', type=int, default=10,
                        help='give up after this many seconds (default: 10)')
    parser.add_argument('-V', '--version', action='version',
                        version=f'%(prog)s {VERSION}')
    return parser


def parse_remote_time(text):
    """Parse the output of "date +%s.%N".

    Returns the time in seconds and whether it has a fractional part; a
    date without %N (busybox, BSD) prints the seconds followed by "%N", "N"
    or, as busybox on OpenWrt does, nothing after the dot. Returns None for
    other output.
    """
    m = re.match(r'\s*(\d+)(\.\d+)?(\S*)\s*$', text)
    if not m or m.group(3) not in ('', '.', '.%N', '.N'):
        return None
    return float(m.group(1) + (m.group(2) or '')), m.group(2) is not None


def main():
    args = setup_parser().parse_args()

    if args.warning < 0 or args.critical < 0:
        finish(UNKNOWN, 'thresholds must not be negative')
    if args.warning > args.critical:
        finish(UNKNOWN, 'the warning threshold must not be above the '
                        'critical one')
    if args.timeout < 1:
        finish(UNKNOWN, 'the timeout must be at least 1 second')

    cmd = ['ssh', '-o', 'BatchMode=yes',
           '-o', f'ConnectTimeout={args.timeout}']
    if args.user:
        cmd += ['-l', args.user]
    if args.port:
        cmd += ['-p', str(args.port)]
    if args.identity:
        cmd += ['-i', args.identity]
    cmd += ['--', args.host, 'LC_ALL=C date +%s.%N']

    # the remote clock is compared to the local clock in the middle of the
    # ssh call, so the time to connect does not count as offset
    start = time.time()
    try:
        p = subprocess.run(cmd, stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           universal_newlines=True, timeout=args.timeout)
    except FileNotFoundError:
        finish(UNKNOWN, 'ssh not found')
    except subprocess.TimeoutExpired:
        finish(UNKNOWN, f'ssh did not finish within {args.timeout} seconds')
    end = time.time()

    if p.returncode != 0:
        err = ' '.join(p.stderr.split())
        finish(UNKNOWN, f'ssh exited with {p.returncode}'
                        + (f': {err}' if err else ''))

    parsed = parse_remote_time(p.stdout)
    if parsed is None:
        out = ' '.join(p.stdout.split())
        finish(UNKNOWN, f'unexpected output of date on the remote host: '
                        f'"{out}"')
    remote, precise = parsed
    if not precise:
        # truncated to the second: on average half a second later
        remote += 0.5

    # positive: the remote clock is behind the local clock
    offset = round((start + end) / 2 - remote, 3)

    # the offset can be negative, so the thresholds are -w:w and -c:c
    w, c = args.warning, args.critical
    perfdata = (f"'offset'={offset:g}s;{-w:g}:{w:g};{-c:g}:{c:g};; "
                f"'ssh_time'={end - start:.3f}s;;;0;")
    msg = f'the remote time is off by {offset:g} seconds|{perfdata}'
    if abs(offset) > args.critical:
        finish(CRITICAL, msg)
    if abs(offset) > args.warning:
        finish(WARNING, msg)
    finish(OK, msg)


if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        finish(UNKNOWN, f'{type(e).__name__}: {e}')
