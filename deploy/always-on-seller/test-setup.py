#!/usr/bin/env python3
"""CI only: runs the PC paste that installs the app (pc-app.ps1) in PowerShell and answers it the way the seller does, with
a real Electrum wallet made for the test. Usage: test-setup.py ELECTRUM_SRC PS1 PASSWORD"""
import os, re, sys
import pexpect

src, ps1, password = sys.argv[1:4]
sys.path.insert(0, src)
from electrum import segwit_addr, util  # noqa: E402
from electrum.commands import Commands  # noqa: E402
from electrum.simple_config import SimpleConfig  # noqa: E402
from electrum.wallet import create_new_wallet  # noqa: E402

# Electrum's thread would keep a failed test alive
sys.excepthook = lambda *e: (sys.__excepthook__(*e), sys.stderr.flush(), os._exit(1))
loop, stop, thread = util.create_and_start_event_loop()
config = SimpleConfig({"electrum_path": "/tmp/el-home"})


def wallet(name):
    return create_new_wallet(path="/tmp/el-home/" + name, config=config, gap_limit=20)["wallet"]


def console(w, line):
    import asyncio
    cmds = Commands(config=config)
    run = lambda c: asyncio.run_coroutine_threadsafe(c, loop).result(60)
    ns = {"wallet": w, "getmpk": lambda: run(cmds.getmpk(wallet=w)), "signmessage": lambda a, m: run(cmds.signmessage(a, m, wallet=w))}
    return repr(eval(line, ns, ns))


os.makedirs("/tmp/el-home", exist_ok=True)
good, other = wallet("good"), wallet("other")
p = pexpect.spawn("pwsh", ["-NoProfile", "-File", ps1], timeout=1500, encoding="utf-8", dimensions=(50, 4000))
p.logfile_read = sys.stdout
while p.expect([r"(?i)password[^\n]*: ?$", "Is this true for you", "NOT FINISHED"]) != 1:
    assert p.after != "NOT FINISHED"
    p.sendline(password)
p.sendline("yes")
p.expect(r"(\(lambda a: .*get_receiving_addresses\(\)\))")
line = p.match.group(1)
p.expect("Paste that line here: ")
right = console(good, line)
# the test's Bitcoin nodes run regtest, where the same address ends differently (its checksum covers the bc1/bcrt1 prefix)
tail = right.split()[2]
right = right.replace(tail, segwit_addr.encode_segwit_address("bcrt", *segwit_addr.decode_segwit_address("bc", good.get_receiving_addresses()[2]))[-8:])
bad = [right.replace("zpub", "zpvt"), console(other, line).split()[0] + " " + " ".join(right.split()[1:]), right.replace("True", "False"),
       console(good, line.replace("payout wallet", "Payout wallet"))]
for b in bad:
    p.sendline(b)
    assert p.expect(["Not accepted: ", "Payout wallet linked"]) == 0, "a wrong line was accepted"
    p.expect("Paste that line here: ")
p.sendline(right)
p.expect("Payout wallet linked. Its first address is ([a-zA-Z0-9]+)")
print("\nTEST first address by the kit:", p.match.group(1))
p.expect("== SETUP DONE")
p.expect("ALL DONE")
p.expect(pexpect.EOF)
p.close()
sys.stdout.flush()
os._exit(p.exitstatus or 0)
