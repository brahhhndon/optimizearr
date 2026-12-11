"""TCP :5000 -> rTorrent's SCGI unix socket (test harness only). The rTorrent image listens on a unix socket for its
nginx; this gives the live tests an scgi://host:port to reach, the way an rTorrent with network.scgi.open_port is
reached."""
import socket
import threading

SOCK = "/run/rt/scgi.socket"


def pipe(a, b):
    try:
        while True:
            c = a.recv(65536)
            if not c:
                break
            b.sendall(c)
    except OSError:
        pass
    finally:
        for s in (a, b):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def serve(conn):
    up = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        up.connect(SOCK)
    except OSError:
        conn.close()
        return
    threading.Thread(target=pipe, args=(conn, up), daemon=True).start()
    pipe(up, conn)
    conn.close()
    up.close()


if __name__ == "__main__":
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", 5000))
    srv.listen(16)
    while True:
        c, _ = srv.accept()
        threading.Thread(target=serve, args=(c,), daemon=True).start()
