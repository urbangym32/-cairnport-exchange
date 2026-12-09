"""Add an onion service to the private Tor client over its control port (cookie auth).
Usage: python3 -I onion.py <virtport> <target host:port>   -> prints the onion host name."""
import socket, sys, os

T = os.environ.get("TORNET", "/home/claude/tornet")


def add_onion(virt_port, target):
    cookie = open(f"{T}/client/control_auth_cookie", "rb").read().hex()
    s = socket.create_connection(("127.0.0.1", 19051))
    f = s.makefile("rwb")

    def cmd(line):
        f.write((line + "\r\n").encode()); f.flush()
        out = []
        while True:
            l = f.readline().decode().rstrip("\r\n")
            out.append(l)
            if l[3:4] == " ":
                break
        if not out[-1].startswith("250"):
            raise RuntimeError(f"{line.split()[0]}: {out}")
        return out

    cmd(f"AUTHENTICATE {cookie}")
    out = cmd(f"ADD_ONION NEW:ED25519-V3 Flags=Detach,DiscardPK Port={virt_port},{target}")
    sid = [l for l in out if "ServiceID=" in l][0].split("=", 1)[1]
    s.close()
    return sid + ".onion"


if __name__ == "__main__":
    print(add_onion(int(sys.argv[1]), sys.argv[2]))
