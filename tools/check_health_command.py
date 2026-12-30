#!/usr/bin/env python3
"""Does the image's health check say the right thing? Run inside the image (CI's image-check): it needs the image's own wget.

    docker run --rm -i --network none --entrypoint python3 IMAGE - "$(docker inspect -f '{{index .Config.Healthcheck.Test 1}}' IMAGE)" \\
        < tools/check_health_command.py

A made-up page answers on 127.0.0.1: a good answer passes, a 503 and a dead port fail, the address comes from the port file,
and a proxy setting changes nothing."""
import http.server
import os
import subprocess
import sys
import threading

PORT_FILE = "/tmp/optimizearr.port"
DEFAULT = 8484


class Page(http.server.BaseHTTPRequestHandler):
    code = 200

    def do_GET(self):
        self.send_response(self.code if self.path == "/healthz?live=1" else 404)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, *a):
        pass


def main():
    command, bad = sys.argv[1], []

    def look(what, healthy, port_file=None, **env):
        if os.path.exists(PORT_FILE):
            os.remove(PORT_FILE)
        if port_file:
            with open(PORT_FILE, "w") as fh:
                fh.write(port_file)
        rc = subprocess.run(["/bin/sh", "-c", command], env=dict(os.environ, **env), timeout=30,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
        print("%-32s exit %d" % (what, rc))
        if (rc == 0) != healthy or rc not in (0, 1):
            bad.append(what)

    def serve(port):
        srv = http.server.HTTPServer(("127.0.0.1", port), Page)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return srv

    look("nothing listens", False)
    srv, other = serve(DEFAULT), serve(0)
    addr = "127.0.0.1:%d" % other.server_address[1]
    look("a good answer", True)
    look("a good answer, with a proxy set", True, http_proxy="http://127.0.0.1:9", HTTP_PROXY="http://127.0.0.1:9")
    Page.code = 503
    look("a 503", False)
    look("a 503 at the port file's address", False, addr)
    Page.code = 200
    srv.shutdown()
    srv.server_close()
    look("the port file's address", True, addr)
    look("the port file names a dead port", False, "127.0.0.1:%d" % DEFAULT)
    if bad:
        print("the health check is wrong for: " + ", ".join(bad), file=sys.stderr)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
