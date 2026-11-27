#!/usr/bin/python3
import sys
import argparse
import subprocess
import email.utils 
import traceback

def OK(msg):
    print(f'OK - {msg}')
    sys.exit(0)

def WARNING(msg):
    print(f'WARNING - {msg}')
    sys.exit(1)

def CRITICAL(msg):
    print(f'CRITICAL - {msg}')
    sys.exit(2)

def UNKNOWN(msg):
    print(f'UNKNOWN - {msg}')
    sys.exit(3)

parser = argparse.ArgumentParser(description='Via ssh, executes "date -R" command on remote and compares to local date and time.')
parser.add_argument('-H', help='Remote maschine (either IP or hostname)', required=True)
parser.add_argument('-u', type=str, help="Remote username, defaults to same as local username")
parser.add_argument('-w', type=float, required=True, help='WARNING is issued if offset in seconds exceeds this value')
parser.add_argument('-c', type=float, required=True, help='CRITICAL is issued if offset in seconds exceeds this value')

try: 
    args = parser.parse_args()

    assert args.w < args.c

    if args.u:
        host_string = f'{args.u}@{args.H}'
    else:
        host_string = args.H
    p=subprocess.run(['ssh', '-f', host_string, 'date -R' ], stdout=subprocess.PIPE)
    if p.returncode != 0:
        UNKNOWN(f'ssh exited with {p.returncode}')
    datetime_remote = email.utils.parsedate_to_datetime(p.stdout.decode())

    p2=subprocess.run(['date', '-R' ], stdout=subprocess.PIPE)
    datetime_local = email.utils.parsedate_to_datetime(p2.stdout.decode())

    diff = (datetime_local- datetime_remote).total_seconds()
    diff_abs = abs(diff)
    msg = f"Remote time is off by {diff:g} seconds|'offset'={diff:g}s;{args.w};{args.c};;)"
    if diff_abs > args.c:
        CRITICAL(msg)
    elif diff_abs > args.w:
        WARNING(msg)
    else:
        OK(msg)

except Exception as e:
    UNKNOWN(f"{traceback.format_exc()}")
    