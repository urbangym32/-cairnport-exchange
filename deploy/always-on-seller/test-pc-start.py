#!/usr/bin/env python3
"""CI only: runs the PC paste in PowerShell against this machine's own SSH, typing the password like the seller does.
Usage: test-pc-start.py PS1 PASSWORD"""
import sys
import pexpect
p = pexpect.spawn("pwsh", ["-NoProfile", "-File", sys.argv[1]], timeout=2400, encoding="utf-8", dimensions=(50, 400))
p.logfile_read = sys.stdout
asked = 0
while True:
    i = p.expect([r"(?i)password[^\n]*: ?$", "ALL DONE", "NOT FINISHED|STOPPED", pexpect.EOF])
    if i == 0:
        asked += 1
        assert asked < 6, "asked for the password too often"
        p.sendline(sys.argv[2])
        continue
    p.expect(pexpect.EOF) if i < 3 else None
    print("\npassword prompts:", asked)
    sys.exit(0 if i == 1 else 1)
