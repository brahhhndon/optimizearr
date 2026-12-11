"""A tiny HTTP BitTorrent tracker for the live client tests (test harness only, never shipped).

- /announce and /p/<passkey>/announce: a working tracker (compact peer list of the other clients on the network)
- /unreg/announce: answers every announce with "Unregistered torrent", the way a private tracker answers for a
  torrent it deleted, so the readers' unregistered handling meets a real client's report of it
"""
import http.server
import socketserver
import struct
import threading
import time
import urllib.parse

PEERS = {}                 # info_hash -> {(ip, port): last seen}
LOCK = threading.Lock()


def bencode(x):
    if isinstance(x, int):
        return b"i%de" % x
    if isinstance(x, str):
        x = x.encode()
    if isinstance(x, bytes):
        return b"%d:%s" % (len(x), x)
    if isinstance(x, list):
        return b"l" + b"".join(bencode(i) for i in x) + b"e"
    return b"d" + b"".join(bencode(k) + bencode(x[k]) for k in sorted(x)) + b"e"


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def answer(self, d):
        body = bencode(d)
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urllib.parse.urlsplit(self.path)
        if u.path == "/health":
            return self.answer({"ok": 1})
        if u.path.startswith("/unreg/"):
            return self.answer({"failure reason": "Unregistered torrent"})
        if not u.path.endswith("/announce"):
            self.send_error(404)
            return
        q = urllib.parse.parse_qs(u.query, keep_blank_values=True, encoding="latin-1")
        ih = (q.get("info_hash") or [""])[0].encode("latin-1")
        try:
            port = int((q.get("port") or ["0"])[0])
        except ValueError:
            port = 0
        ip, now = self.client_address[0], time.time()
        with LOCK:
            swarm = PEERS.setdefault(ih, {})
            for k in [k for k, t in swarm.items() if now - t > 600]:
                del swarm[k]
            if (q.get("event") or [""])[0] == "stopped":
                swarm.pop((ip, port), None)
            elif port:
                swarm[(ip, port)] = now
            others = [k for k in swarm if k != (ip, port)]
        peers = b"".join(bytes(int(p) for p in a.split(".")) + struct.pack(">H", b) for a, b in others
                         if a.count(".") == 3)
        self.answer({"interval": 60, "min interval": 30, "complete": len(swarm), "incomplete": 0, "peers": peers})


class S(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


if __name__ == "__main__":
    S(("0.0.0.0", 6969), H).serve_forever()
