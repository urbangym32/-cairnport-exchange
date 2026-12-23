#!/usr/bin/env python3
"""A stand-in for Tor in the watchdog tests: SOCKS, DNSPort and control port, no network.

    fake_tor.py SOCKS_PORT CONTROL_PORT STUCK_FILE [DNS_PORT]

It is stuck (every SOCKS request fails, DNS is silent) while STUCK_FILE holds its own process id or "all".
"""
import os, socketserver, sys, threading


def stuck(path):
    try:
        with open(path) as f:
            return f.read().strip() in (str(os.getpid()), "all")
    except OSError:
        return False


def start(socks, control, stuck_file, dns=None):
    class Socks(socketserver.StreamRequestHandler):
        def handle(self):
            self.rfile.read(self.rfile.read(2)[1])
            self.wfile.write(b"\x05\x02")
            self.rfile.read(self.rfile.read(2)[1])
            self.rfile.read(self.rfile.read(1)[0])
            self.wfile.write(b"\x01\x00")
            head = self.rfile.read(5)
            self.rfile.read(head[4] + 2)
            self.wfile.write(b"\x05" + (b"\x01" if stuck(stuck_file) else b"\x00") + b"\x00\x01" + bytes(6))

    class Control(socketserver.StreamRequestHandler):
        def handle(self):
            for line in self.rfile:
                cmd = line.decode().strip()
                if cmd == "GETINFO circuit-status":
                    self.wfile.write(b"250+circuit-status=\r\n1 BUILT $AA PURPOSE=GENERAL\r\n2 BUILT $BB PURPOSE=GENERAL"
                                     b"\r\n3 LAUNCHED PURPOSE=HS_CLIENT_REND REND_QUERY=secretonion\r\n.\r\n")
                self.wfile.write(b"250 OK\r\n")
                if cmd == "SETEVENTS CIRC STREAM":
                    rend = b"PURPOSE=HS_SERVICE_REND HS_STATE=HSSR_CONNECTING REND_QUERY=" + b"b" * 56
                    self.wfile.write(b"650 CIRC 7 LAUNCHED " + rend + b"\r\n650 CIRC 8 LAUNCHED " + rend +
                                     b"\r\n650 CIRC 7 FAILED $AA~x " + rend + b" REASON=TIMEOUT\r\n"
                                     b"650 CIRC 9 BUILT $AA~x,$BB~y BUILD_FLAGS=NEED_CAPACITY PURPOSE=GENERAL\r\n"
                                     b"650 STREAM 5 NEW 0 " + b"b" * 56 + b".onion:80 SOURCE_ADDR=127.0.0.1:4 PURPOSE=USER\r\n"
                                     b"650 STREAM 6 NEW 0 example.com:443 PURPOSE=USER\r\n")
                if cmd == "QUIT":
                    return

    class Dns(socketserver.BaseRequestHandler):
        def handle(self):
            data, s = self.request
            if not stuck(stuck_file):
                s.sendto(data[:2] + b"\x81\x80\x00\x01\x00\x01\x00\x00\x00\x00" + data[12:], self.client_address)

    class Tcp(socketserver.ThreadingTCPServer):
        allow_reuse_address, daemon_threads = True, True
    servers = [Tcp(("127.0.0.1", socks), Socks), Tcp(("127.0.0.1", control), Control)]
    if dns is not None:
        servers.append(socketserver.ThreadingUDPServer(("127.0.0.1", dns), Dns))
    for s in servers:
        threading.Thread(target=s.serve_forever, daemon=True).start()
    return servers


if __name__ == "__main__":
    start(int(sys.argv[1]), int(sys.argv[2]), sys.argv[3], *map(int, sys.argv[4:]))
    threading.Event().wait()
