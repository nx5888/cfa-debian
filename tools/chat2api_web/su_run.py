#!/usr/bin/env python3
"""Run command as root using su"""
import subprocess, sys

cmd = ' '.join(sys.argv[1:]) if len(sys.argv) > 1 else 'whoami'
proc = subprocess.Popen(
    ['su', '-c', cmd],
    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    encoding='utf-8', errors='replace',
)
out, err = proc.communicate(b'Aa147258\n', timeout=15)
print(out.decode(), end='')
if err:
    print('STDERR:', err.decode(), end='', file=sys.stderr)
sys.exit(proc.returncode)
