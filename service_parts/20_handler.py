SLOW_PAGE_SECS = 2.0         # a request slower than this is written to the service log (1.1.2, 64)
# round 3: the requests that stay open by design (the log page's Server-Sent Events stream): never logged as slow
SLOW_LOG_SKIP = frozenset({"/ui/api/log-stream"})
_SLOW_PATH_RX = re.compile(r"[^A-Za-z0-9/_.~%-]")


def slow_page_path(raw):
    """a request's path for the slow-page log: the path only (no query, no fragment), odd characters as ?, at most
    120 characters"""
    p = urllib.parse.urlsplit(str(raw or "")).path or "?"
    return _SLOW_PATH_RX.sub("?", p)[:120]


class _ClientWriter:
    """the reply's socket, noting when the browser went away: that error is nobody's failure. The same error from a
    child process or an app never passes here"""

    def __init__(self, raw):
        self._raw, self.gone = raw, False

    def write(self, data):
        try:
            return self._raw.write(data)
        except OSError:
            self.gone = True
            raise

    def flush(self):
        try:
            return self._raw.flush()
        except OSError:
            self.gone = True
            raise

    def __getattr__(self, name):
        return getattr(self._raw, name)


APP_READ_WORDS = {"wait": "waiting for another lookup", "connect": "connecting", "title": "title",
                  "profiles": "profiles", "files": "files", "episodes": "episodes", "history": "history",
                  "why": "why no upgrade", "poster": "poster"}


def app_reads_words(reads):
    """title-info's own timings ({name: seconds}) for the slow-page log -> "; app reads: files 8.1 s, history 2.0 s",
    slowest first (they run together, so they don't add up), or "" when there are none"""
    rows = [(v, APP_READ_WORDS[k]) for k, v in reads.items() if k in APP_READ_WORDS and isinstance(v, (int, float))
            and not isinstance(v, bool) and v >= 0.1] if isinstance(reads, dict) else []
    return "; app reads: " + ", ".join(f"{w} {v:.1f} s" for v, w in sorted(rows, reverse=True)) if rows else ""


# ---- the login choice (1.1.5): until the owner sets a password or OPTIMIZEARR_TOKEN, or chooses No login on this
# network, every page is this one (Handler._lock, once in _get and once in _post, before anything else is read)
LOGIN_CHOICE_PATH = "/settings/login-choice"
LOGIN_CHOICE_FIELDS = {"code", "choice", "understood"}
# the only GETs a locked page answers besides /healthz and the choice page: files that are the same on every install
LOCKED_FILES = frozenset({*FONT_PATHS, "/favicon.svg", "/icon.svg", "/logo.svg", "/icon.png",
                          "/apple-touch-icon.png", "/favicon.ico"})
LOCKED_ICON_RX = re.compile(r"/ui/[a-z0-9_-]{1,40}\.svg\Z")      # the sidebar's icons (ui_icon_svg)
# the addresses "No login on this network" counts for. A fixed list, not ipaddress.is_private (which also holds
# documentation, benchmark and mapped ranges); peer_in reads an IPv4-mapped IPv6 peer as its IPv4 address
OPEN_NETS = tuple(ipaddress.ip_network(n) for n in (
    "127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16", "::1/128", "fc00::/7",
    "fe80::/10"))
# Tailscale's IPv6 range is inside fc00::/7: left out, as its 100.64.0.0/10 is (a tailnet may hold other people's machines)
TAILNET_V6 = (ipaddress.ip_network("fd7a:115c:a1e0::/48"),)
# what "No login on this network" can't see, said where it is chosen and on Settings → Login
NOT_SEEN_WORDS = ("This choice isn't safe where the page can't see who calls: Docker Desktop, OrbStack and rootless "
                  "Docker can show every caller as their own address, and a proxy, tunnel or VPN can hide the caller "
                  "too. Someone from outside can then count as home. If any of these is in front of this page, or its "
                  "port is forwarded from the internet, set a password.")
# service.token_for "post": a password then guards the buttons only
TOKEN_POST_WORDS = ("The pages stay readable without it by anyone who can reach them (service.token_for is \"post\" in "
                    "the config).")
# a header only a proxy, a tunnel or a CDN adds: PROXY_HEADERS and the other common ones, by name alone (an empty value
# counts), with _ read as -
OPEN_PROXY_RX = re.compile(r"(?:x-)?forwarded(?:-.*)?|x-real-.*|x-original-.*|(?:x-|true-|x-cluster-|fly-|fastly-)?client-ip|"
                           r"via|cf-.*|cdn-.*|fly-.*|x-envoy-.*|x-proxy.*|proxy-.*|x-azure-.*|x-amz(?:n)?-.*|"
                           r"tailscale-.*|ngrok-.*|remote-user|x-remote-.*|x-authentik-.*|x-auth-request-.*")
LOCKED_WORDS = ("this page is locked until its owner chooses how it is protected: open it in a browser and set a "
                "password, or choose No login on this network")
ADDRESS_WORDS = ("this address needs a password: No login on this network counts only for a direct connection from your "
                 "own network, not for a public or Tailscale address, a proxy or a tunnel")
FROM_OUTSIDE = "came from an address outside your home network (a Tailscale address counts as one), or through a proxy or a tunnel."


def own_network(addr):
    """addr is one "No login on this network" counts for: in OPEN_NETS, and not a Tailscale address"""
    return peer_in(addr, OPEN_NETS) and not peer_in(addr, TAILNET_V6)



# ---- 1.2.4: "Password for me, home can look" (Service.home_look): who counts as home. Every doubt is a no: the login page
# host names a direct visitor at home uses; a public-looking name in service.allowed_hosts means a proxy is in front
HOME_NAME_RX = re.compile(r"[a-z0-9-]+|[a-z0-9.-]+\.(?:local|lan|home|home\.arpa|internal|intranet|private|localdomain)\Z")
# the networks of Docker Desktop's and Podman's virtual machines, which can show every caller as an address in them
HOME_VM_NET = (ipaddress.ip_network("192.168.65.0/24"), ipaddress.ip_network("192.168.127.0/24"))
# where a router usually is. A container on Docker's bridge network has only Docker's gateway in its route table, so it
# can't ask for the router's address; and a router can show itself as the caller of a port it forwards
HOME_ROUTER_ENDS = (1, 254)
# more headers that only a proxy or its login adds (compared with - for _); _direct doesn't look at these
HOME_PROXY_RX = re.compile(r"x-host|x-scheme|front-end-https|remote-(?:email|name|groups)|pangolin-.*")
HOME_KERNEL_RX = re.compile(r"linuxkit|orbstack|microsoft|wsl", re.I)


def home_never(route="/proc/net/route", uid_map="/proc/self/uid_map"):
    """why nobody can count as home on this install, or "": a system that hides who calls (Docker Desktop, OrbStack, WSL,
    rootless Docker or Podman, Kubernetes), or one whose routes can't be read"""
    if os.environ.get("KUBERNETES_SERVICE_HOST") or os.path.exists("/var/run/secrets/kubernetes.io"):
        return "kubernetes"
    if HOME_KERNEL_RX.search(os.uname().release):
        return "desktop"
    try:
        with open(uid_map, encoding="ascii") as fh:
            ids = [ln.split() for ln in fh.read(4096).splitlines()]
    except (OSError, ValueError):
        return "unread"
    if ids != [["0", "0", "4294967295"]]:
        return "rootless"
    return "" if home_gateways(route) else "unread"


def default_gateway(route="/proc/net/route"):
    """the container's default gateway (on Docker's bridge network, the host) from /proc/net/route: the row whose
    destination is 00000000, its gateway in little-endian hex -> "172.17.0.1", or None"""
    try:
        with open(route, encoding="ascii", errors="replace") as fh:
            lines = fh.read(65536).splitlines()[1:]
    except OSError:
        return None
    for ln in lines:
        f = ln.split()
        if len(f) >= 3 and f[1] == "00000000" and re.fullmatch(r"[0-9A-Fa-f]{8}", f[2]) and int(f[2], 16):
            return socket.inet_ntoa(int(f[2], 16).to_bytes(4, "little"))
    return None


def home_gateways(route="/proc/net/route"):
    """the addresses that can stand for somebody else here: every gateway in the route table, and the first address of
    each network this container is on (Docker's own address there, when it isn't the default gateway). None when there is
    no default gateway or the table can't be read"""
    if not default_gateway(route):
        return None
    out = set()
    try:
        with open(route, encoding="ascii") as fh:
            rows = [ln.split() for ln in fh.read(65536).splitlines()[1:]]
        for f in rows:
            dest, gate, mask = (int.from_bytes(int(f[i], 16).to_bytes(4, "big"), "little") for i in (1, 2, 7))
            if gate:
                out.add(str(ipaddress.IPv4Address(gate)))
            elif 0 < mask < 0xfffffffe:
                out.add(str(ipaddress.IPv4Address((dest & mask) + 1)))
    except (OSError, ValueError, IndexError, OverflowError):
        return None
    return out


CHOICE_TICK = "I understand: anyone on my network can read this page without a password"


class Handler(http.server.BaseHTTPRequestHandler):
    service = None          # set by make_server
    _locked = ""            # this request's _lock()
    _readable = False       # this GET was let in: a login, or a page that needs none
    _admin_ok = False       # this POST came with the owner's login (or needs none)
    _login_was = None       # this request's _login_role(), as a tuple of one: asked once, so a wrong token costs once
    _home = False           # this request is a home reader's: no login, let in to look by _role
    _owner = False          # this GET comes with the owner's own login (never "No login on this network"): _get sets it
    server_version = "optimizearr"
    sys_version = ""        # not the Python version: a stranger learns nothing from a refusal
    timeout = 30            # a client that opens a connection and sends nothing no longer holds a thread forever
    # on every reply, Python's own refusals (send_error) included
    SECURITY_HEADERS = (("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"),
                        ("Content-Security-Policy", CSP),
                        # not no-referrer: that makes form POSTs send Origin: null
                        ("Referrer-Policy", "same-origin"), ("Cross-Origin-Resource-Policy", "same-origin"))

    def log_message(self, fmt, *a):
        pass

    def send_error(self, code, message=None, explain=None):
        """http.server's own refusals (a bad request line, an unknown method, a request line or header too long),
        sent before any of our code runs: plain text with every security header, not the stdlib's bare HTML page.
        The request may be half parsed here (no headers, no path), so nothing else of the request is read."""
        short = self.responses.get(code, ("Error",))[0]
        plain = SEND_ERROR_WORDS.get(code, "")
        data = f"{code} {message or short}\n{plain + chr(10) if plain else ''}".encode("utf-8", "replace")
        self.send_response(code, message)
        self.send_header("Connection", "close")
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "private, no-store")
        for k, v in self.SECURITY_HEADERS:
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD" and code >= 200 and code not in (204, 304):
            self.wfile.write(data)

    def setup(self):
        super().setup()
        self.wfile = _ClientWriter(self.wfile)
        # the request line and headers must arrive within HEADER_DEADLINE in all (the 30 s timeout is per read)
        self._header_timer = threading.Timer(HEADER_DEADLINE, self._too_slow)
        self._header_timer.daemon = True
        self._header_timer.start()

    def _too_slow(self):
        self._cut = True
        try:
            self.connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    def _client_gone(self, e):
        """this request's error is only that its browser closed the connection while the answer was sent"""
        if isinstance(e, OSError) and getattr(self.wfile, "gone", False):
            self.close_connection = True
            return True
        return False

    def handle_one_request(self):
        self._t0 = self._app_reads = self._act_words = None
        # a connection that is kept open serves several requests, behind a proxy from several people: none has the last one's login
        self._login_was, self._readable, self._admin_ok = None, False, False
        try:
            super().handle_one_request()
        finally:
            Service.page_request_end()
            t0 = getattr(self, "_t0", None)
            if t0 is not None:
                self._t0 = None
                took = time.monotonic() - t0
                if took > SLOW_PAGE_SECS:
                    self._log_slow(took)

    def _log_slow(self, took):
        """1.1.2 (64): a request that took over SLOW_PAGE_SECS -> one line in the service log: its method, its path
        (never the query, which can hold a title or a search), the seconds, what the service was running, and
        on a title page which of Radarr/Sonarr's reads took the time (1.1.3; fixed names, never a title or a host)"""
        try:
            path = arrtool.redact(slow_page_path(self.path))       # a webhook's path holds its secret
            if path in SLOW_LOG_SKIP:    # round 3: held open on purpose (a stream), never a slow page
                return
            busy = self.service.busy_now() if self.service is not None else []
            self.service.log("service").write(
                f"{self.service.clock():%m-%d %H:%M} slow page: {str(self.command or '?')[:8]} {path}{getattr(self, '_act_words', None) or ''} {took:.1f} s "
                f"while: {', '.join(busy) if busy else 'nothing else running'}"
                f"{app_reads_words(getattr(self, '_app_reads', None))}\n")
        except Exception:                # noqa: BLE001  the log line is a note: a failure never hurts the reply
            pass

    def parse_request(self):
        self._t0 = time.monotonic()      # from the request line on: a keep-alive connection's idle wait isn't counted
        # a request line that ends without its line break was cut off: nobody is left to read an answer (1.2.4)
        whole = self.raw_requestline.endswith(b"\n")
        ok = whole and super().parse_request()
        timer = getattr(self, "_header_timer", None)
        if timer is not None:
            timer.cancel()
        if not whole or getattr(self, "_cut", False):          # or too slow: the half-read request is dropped, never answered
            self.close_connection = True
            return False
        if ok and self.command in ("GET", "HEAD"):
            Service.page_request_begin()          # round 3: one page_state_key for the whole request
        srv = getattr(self, "server", None)
        if ok and srv is not None and id(self.request) in getattr(srv, "reserved", ()) and \
                urllib.parse.urlsplit(self.path).path != "/healthz":
            self.close_connection = True            # a health slot: only /healthz is answered
            try:
                self.wfile.write(_BUSY_REPLY)
            except OSError:
                pass
            return False
        return ok

    def _read_body(self, n):
        """n bytes of the request body, all of them within BODY_DEADLINE (the 30 s socket timeout is per read, so a
        body dripped a byte at a time held its connection slot for hours). Too slow: ValueError, connection closed."""
        if n <= 0:
            return b""
        if getattr(self, "_body_peek", None) is not None:      # _press_gate read it already: the same bytes
            return self._body_peek
        deadline, buf = time.monotonic() + BODY_DEADLINE, b""
        try:
            while len(buf) < n:
                left = deadline - time.monotonic()
                if left <= 0:
                    raise socket.timeout()
                self.connection.settimeout(min(left, self.timeout))
                chunk = self.rfile.read1(n - len(buf))
                if not chunk:
                    break
                buf += chunk
        except (socket.timeout, OSError):
            self.close_connection = True
            raise ValueError("the request body came too slowly")
        finally:
            try:
                self.connection.settimeout(self.timeout)
            except OSError:
                pass
        return buf

    def finish(self):
        timer = getattr(self, "_header_timer", None)
        if timer is not None:
            timer.cancel()
        super().finish()

    def _send(self, code, body, ctype="text/plain; charset=utf-8", extra=None, cache=None):
        self._press_landed((extra or {}).get("Location") if code == 303 else None)
        framed_away = False
        if self.command == "POST" and code != 304 and self._framed_confirm() and not (
                isinstance(body, str) and ctype.startswith("text/html") and CONFIRM_PAGE_RX.search(body)):
            # cr2 M1: the dialog's frame pressed a button and the answer isn't a confirm: a small fixed page the frame
            # may show says what happened (framed_away_html), never the answer itself, never a redirect (the login)
            try:
                theme = THEME_FN()
            except Exception:                # noqa: BLE001
                theme = "dark"
            code, body = framed_away_html(code, (extra or {}).get("Location"), self._referer_back("/"), theme)
            ctype, extra, cache, framed_away = "text/html; charset=utf-8", None, None, True
        if 400 <= code < 600 and code not in (401, 421) and isinstance(body, str) and \
                ctype.startswith("text/plain") and not self._locked:       # locked: words only, no page around them
            body, ctype = self._error_page(code, body, ctype)
        if isinstance(body, str) and ctype.startswith("text/html"):
            # the nav knows the page it is on, and the To fix count once the reader may see the pages
            n = None
            if getattr(self, "_readable", False):
                try:
                    n = self.service.fix_problem_count()   # only what's wrong now, as Status counts it
                except Exception:
                    n = None
                try:
                    ns = self.service.nav_state()
                except Exception:
                    ns = {}
            else:
                ns = {}
            pu = urllib.parse.urlparse(self.path)
            # Settings' sections are told apart by ?tab=, and a title page by ?from=: their current link needs the query
            q = f"?{pu.query}" if pu.path in ("/settings", "/title") and pu.query else ""
            cur = pu.path + q
            if self.command == "POST":
                # a confirm page marks the page it came from (a Settings form: its tab)
                pc = page_current(body)
                cur = (getattr(self, "_nav_current", None) if pc in (None, "/settings") else None) or pc or cur
            body = nav_fill(body, cur, n, ns.get("badges"), ns.get("running"))
            body = table_roles(refresh_control(body, pu.path, pu.query))
            # the theme switch comes back to this page (a POST's answer: the page it stands for, else Status); a
            # refusal or an error page comes back to Status, never to the address it refused. The form carries the
            # path only: no value from the request's query is ever written into the page (the switch's POST takes
            # the query back from the same-origin Referer, _theme_post)
            if self.command == "POST":
                cp = str(cur or "").partition("?")[0]
                back = theme_back(cp, "", code == 200) if cp and cp != pu.path else "/"
            else:
                back = theme_back(pu.path, "", code == 200)
            held = bool(getattr(self.service, "report_only_on", lambda: False)()) and self._let_in()
            body = page_prefs_html(body, self.headers.get("Cookie") or "", held, back,
                                   getattr(self.service, "report_only_day", str)() if held else "")
            if getattr(self, "_viewer", False):
                # a read-only viewer gets no form that writes; a home reader's note offers the login
                body = viewer_html(body, login_next(self.path) or "/" if self._home else None)
            if getattr(self, "_readable", False):
                body = lib_names_html(body, ((getattr(self.service, "cfg", None) or {}).get("instances") or {}))
            if getattr(self, "_tells", False) and code == 200 and "<div class=content>" in body:
                rows = self.service.act_unseen()
                body = body.replace("<div class=content>", "<div class=content>" + act_unseen_html(rows), 1) if rows else body
                for k, _, ok in rows[:3] if self.command == "GET" else ():
                    if ok:
                        self.service.act_seen(k)             # a success is said once; a failure until it is opened
        base = self._url_base()
        # the page's CSP follows its head: CSP_SCRIPT only for a page whose head has the page script's own tag, the
        # script-free CSP for everything else (a confirm, the login, JSON, a file)
        tag = script_html() if isinstance(body, str) and ctype.startswith("text/html") else ""
        csp = CSP_SCRIPT if tag and tag in body else CSP
        if csp is CSP_SCRIPT and getattr(self, "_readable", False):
            # what pulse's "state" was when this page was made: the page script says "Updated" once it moves
            try:
                ps = str(self.service.pulse_state())
            except Exception:                # noqa: BLE001  a page never fails over this (a test's stand-in service)
                ps = ""
            if LIVE_STATE_RX.match(ps):
                # 1.1.1 (item 43): the script reloads the page once that state moves; live-reload says the page
                # answered a GET, so a reload sends nothing again (a page a POST answered only says "Updated")
                live = f"<meta name=live-state content='{ps}'>" + (LIVE_RELOAD_META if self.command == "GET" else "")
                body = body.replace(URL_BASE_META, URL_BASE_META + live, 1)
        xfo = None
        if csp is CSP_SCRIPT and not getattr(self, "_viewer", False):
            # 1.1.0 PR 7: the forms the page script may send in place (data-inplace), and with the confirm dialog on
            # (a secure page only) the /act buttons whose confirm it opens in a dialog (data-dialog)
            dialog = self._dialog_on()
            body = inplace_forms(body, dialog)
            if dialog:
                body = body.replace(tag, tag + DIALOG_META, 1)
                csp = CSP_SCRIPT_DIALOG
        elif csp is CSP and (framed_away or tag and self._framed_confirm() and CONFIRM_PAGE_RX.search(body)):
            # a confirm page the dialog asked for: the only answer that may be framed, and only by this page itself
            body, csp, xfo = framed_confirm_html(body), CSP_FRAMED, "SAMEORIGIN"
        if csp is not CSP and csp is not CSP_FRAMED and base:
            body = body.replace(URL_BASE_META, f"<meta name=url-base content='{_e(base)}'>", 1)
        if base and isinstance(body, str) and ctype.startswith("text/html"):
            body = rebase_html(body, base)
        if isinstance(body, str):
            body = arrtool.shown(body, written=not ctype.startswith(("text/html", "text/plain")))         # JSON and exports too, also from a report an older version wrote
        # 1.1.6 (C5-1): a file name that isn't UTF-8 never fails a page, a download or an answer
        data = body.encode("utf-8", "backslashreplace") if isinstance(body, str) else body
        # gzip when the browser takes it: a page is mostly text (about a tenth of its size over the wire)
        gz = (len(data) >= GZIP_MIN and code not in (204, 304) and ctype.startswith(GZIP_TYPES) and
              "gzip" in [x.split(";")[0].strip().lower() for x in (self.headers.get("Accept-Encoding") or "").split(",")])
        etag = None
        if code == 200 and self.command in ("GET", "HEAD"):
            # a widget or an open tab polling an unchanged page gets 304 and no body
            etag = '"' + hashlib.sha1(data).hexdigest()[:20] + ('-gz"' if gz else '"')
            early = getattr(self, "_etag_early", None)
            if early:
                self._etag_early = None
                # the CSP is kept with the ETag: the early 304 repeats the CSP this page was sent with
                self.service.page_etag_store(early[0], early[1], etag, csp)
            if etag in self._if_none_match():
                code, data, gz = 304, b"", False
        if gz:
            data = gzip.compress(data, compresslevel=6, mtime=0)
        self.send_response(code)
        if code != 304:
            self.send_header("Content-Type", ctype)
        if gz:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(data)))
        if etag:
            self.send_header("ETag", etag)
        self.send_header("Cache-Control", cache or ("private, no-cache" if etag else "private, no-store"))
        self.send_header("Vary", "Cookie, Authorization, Accept-Encoding")
        for k, v in self.SECURITY_HEADERS:
            self.send_header(k, csp if k == "Content-Security-Policy" else xfo if k == "X-Frame-Options" and xfo
                             else v)
        for k, v in (extra or {}).items():
            if base and k == "Location":
                v = rebase_location(v, base)
            elif base and k == "Set-Cookie":
                v = v.replace("; Path=/;", f"; Path={base};")
            self.send_header(k, v)
        lc = getattr(self, "_lib_cookie", None)
        if lc and code < 400 and "Set-Cookie" not in (extra or {}):
            self.send_header("Set-Cookie", lc.replace("; Path=/;", f"; Path={base};") if base else lc)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _if_none_match(self):
        return [x.strip() for x in (self.headers.get("If-None-Match") or "").split(",")]

    def _page_request_key(self, path, role):
        """a digest of everything in a GET that can change the page it gets (PAGE_ETAG_PATHS): the address and query,
        the role, the peer, url_base and every header but the cache ones (PAGE_ETAG_SKIP_HEADERS; the cookie is in
        it). None: a request always answered in full (not a GET or HEAD; a flash message or a library choice)"""
        q = urllib.parse.urlparse(self.path).query
        if self.command not in ("GET", "HEAD") or PAGE_ETAG_SKIP_Q_RX.search(q):
            return None
        hdrs = sorted((k.lower(), v) for k, v in self.headers.items() if k.lower() not in PAGE_ETAG_SKIP_HEADERS)
        peer = self.client_address[0] if self.client_address else ""
        return hashlib.sha256(repr((path, q, role, bool(self._viewer), self._owner, self._home, peer, self._url_base(), hdrs))
                              .encode("utf-8", "replace")).hexdigest()

    def _send_not_modified(self, etag, csp):
        """the 304 _send gives an unchanged page, with the same headers, sent without building the page. csp: the
        CSP that page was sent with (page_etag_store keeps it with the ETag)"""
        self.send_response(304)
        self.send_header("Content-Length", "0")
        self.send_header("ETag", etag)
        self.send_header("Cache-Control", "private, no-cache")
        self.send_header("Vary", "Cookie, Authorization, Accept-Encoding")
        # a 304 updates the browser's stored headers: the CSP its page was sent with, never another
        csp = csp or CSP
        for k, v in self.SECURITY_HEADERS:
            self.send_header(k, csp if k == "Content-Security-Policy" else v)
        self.end_headers()

    def _session_mac(self, viewer, iat, rid):
        """the HMAC that makes a session cookie: the session secret over the kind, the server-side nonce (rotated by
        /logout: every session ends there), for a viewer the viewer password's salt, and this login's issue time and
        random id. None when no cookie can be valid (no secret; a viewer cookie with no viewer password)."""
        sec = self.service.session_secret()
        if not sec:
            return None
        nonce = self.service.session_nonce()
        if viewer:
            tag = self.service.viewer_session_tag()
            if not tag:
                return None
            msg = b"optimizearr viewer session|" + tag.encode()
        else:
            msg = b"optimizearr page session"
        msg += b"|" + nonce.encode() + b"|" + str(iat).encode() + b"|" + rid.encode()
        return hmac.new(sec.encode(), msg, "sha256").hexdigest()

    def _new_session(self, viewer=False):
        """a cookie value for one login: issued-at, a random id and their HMAC. Different at every login; valid for
        SESSION_DAYS on the server, whatever the browser keeps."""
        iat, rid = int(time.time()), secrets.token_hex(8)
        mac = self._session_mac(viewer, iat, rid)
        return f"{iat}.{rid}.{mac}" if mac else None

    def _session_role(self, value):
        """a session cookie's value -> "admin", "viewer" or None (forged, too old, from before a logout or a new
        password)"""
        m = SESSION_VALUE_RX.match(value or "")
        if not m:
            return None
        iat, rid, mac = int(m.group(1)), m.group(2), m.group(3)
        age = time.time() - iat
        if not -300 <= age <= SESSION_DAYS * 86400:
            return None
        for role, viewer in (("admin", False), ("viewer", True)):
            want = self._session_mac(viewer, iat, rid)
            if want and hmac.compare_digest(mac.encode(), want.encode()):
                return role
        return None

    def _session_cookie(self, viewer=False):
        secure = "; Secure" if self._https() else ""
        return (f"{SESSION_COOKIE}={self._new_session(viewer) or ''}; Path=/; HttpOnly; SameSite=Strict; "
                f"Max-Age={SESSION_DAYS * 86400}{secure}")

    def _forward_user(self):
        """ForwardAuth (service.trusted_proxy): the user name the reverse proxy vouches for, or None. Only when the
        TCP peer itself (never X-Forwarded-For) is inside a listed CIDR and the header is there exactly once; from
        anywhere else the header is ignored. A user it vouches for is the owner (Apply included, as for any login)."""
        tp = self.service.svc.get("trusted_proxy")
        if not tp or not tp.get("header"):
            return None
        vals = self.headers.get_all(tp["header"]) or []
        if len(vals) != 1 or not peer_in(self.client_address[0] if self.client_address else "", tp["nets"]):
            return None
        user = vals[0].strip()
        if not user or len(user) > 128 or any(ord(c) < 33 or ord(c) > 126 for c in user):
            return None
        return user

    def _given_token(self):
        auth = self.headers.get("Authorization") or ""
        return auth[7:].strip() if auth.lower().startswith("bearer ") else (self.headers.get("X-Optimizearr-Token") or "")

    def _proxied(self):
        """whether this request's headers show a proxy, a tunnel or a CDN: one names it (OPEN_PROXY_RX, or the
        trusted_proxy's own header), whatever its value, or a header line couldn't be read (Python stops at a line it
        can't parse, and a proxy's own header may be below it). Webhooks and _direct read them the same way"""
        if self.headers.defects or self.headers.get_payload():
            return True
        own = str((self.service.svc.get("trusted_proxy") or {}).get("header") or "").lower().replace("_", "-")
        names = (k.strip().lower().replace("_", "-") for k in self.headers.keys())
        return any(OPEN_PROXY_RX.fullmatch(k) or k == own for k in names)

    def _direct(self):
        """this request came straight from the owner's own network, as far as it can show: the TCP peer (never a
        header) is on own_network and is no listed service.trusted_proxy, its headers show no proxy (_proxied), and the page wasn't opened at a public IP address. What it can't see: a proxy that adds no
        header, a VPN that shows its own home address, and a caller Docker shows as its own gateway (Docker Desktop,
        OrbStack, rootless Docker) who writes a home address or a listed name in Host: the client writes that header.
        The gateway itself can't be refused: on such a setup every caller at home arrives as it"""
        peer = self.client_address[0] if isinstance(self.client_address, tuple) and self.client_address else ""
        tp = self.service.svc.get("trusted_proxy") or {}
        if not own_network(peer) or peer_in(peer, tp.get("nets")):
            return False
        if self._proxied():
            return False
        host = re.sub(r":\d*\Z", "", str(self.headers.get("Host") or "").strip()).strip("[]")
        try:
            ipaddress.ip_address(host)
        except ValueError:
            return True                    # a name: only one in service.allowed_hosts got this far (_host_ok)
        return own_network(host)

    def _lock(self):
        """why this request may see and do nothing but the choice page: "choice" (no login choice exists), "address"
        (No login on this network, and this isn't a direct connection from it), or "" (a login decides, or it is open)"""
        kind = self.service.login_choice()
        if kind in ("token", "password"):
            return ""
        if kind == "open":
            return "" if self._direct() else "address"
        return "choice"

    def _locked_get(self, path):
        """a GET or HEAD while the page is locked: the choice page, a redirect to it, or a 401 for anything that isn't
        a browser's page. Never a page's content"""
        PAGE_FLASH.v, PAGE_FLASH.info, PAGE_PREFS.lib = None, "", None
        if path == LOGIN_CHOICE_PATH:
            return self._choice_page()
        if path.startswith(("/api/", "/ui/", "/img/")) or path == "/metrics" or \
                "text/html" not in (self.headers.get("Accept") or ""):
            return self._send(401, self._lock_words() + "\n")
        return self._send(303, "choose how this page is protected", extra={"Location": LOGIN_CHOICE_PATH})

    def _lock_words(self):
        return ADDRESS_WORDS if self._locked == "address" else LOCKED_WORDS

    def _choice_page(self, error="", code=200):
        """the one page a locked Optimizearr shows (bare, like the login; no script): the first password, or No login
        on this network, each with the setup code. Nothing of this install on it but where that code is"""
        svc = self.service
        try:
            svc.setup_code()                  # made (and printed to the container log) if it is missing
        except OSError:
            error = error or ("The setup code can't be written: the state folder must be writable by the container's "
                              f"user (PUID and PGID). Or set {TOKEN_ENV} on the container.")
        address = self._locked == "address"
        pw = lambda i, n, w: (f"<label for={i}>{w}</label><input type=password id={i} name={n} "  # noqa: E731
                              f"autocomplete=new-password required minlength={PASSWORD_MIN} maxlength=200>")
        box = lambda i: (f"<label for={i}>Setup code</label><input id={i} name=code autocomplete=off "  # noqa: E731
                         "required maxlength=40 spellcheck=false>")
        out = ["<section class='login choice'><h1><img class=logo-head src='/logo.svg' alt='Optimizearr' width=220></h1>",
               "<h2>This address needs a password</h2>" if address else "<h2>Choose how this page is protected</h2>",
               f"<p class=bad id=msg role=alert>{_e(error)}</p>" if error else "",
               "<p>No login on this network is on, but it is only for a direct connection from your own network. "
               f"This one {FROM_OUTSIDE} Open the page by the server's own address at home, or set a password.</p>" if address else
               "<p>Until you choose, this page shows nothing and does nothing. Scheduled jobs keep running.</p>",
               help_list(setup_code_where(svc.setup_code_path()),
                         lead="You need the one-time setup code from the container's log:"),
               f"<div class=copt><h3>Set a password{'' if address else ' (recommended)'}</h3><p class=mut>At least "
               f"{PASSWORD_MIN} characters. " + ("Every button then asks for it. " + _e(TOKEN_POST_WORDS)
                                                if svc.svc.get("token_for") == "post" else
                                                "Every page then asks for it, as Radarr and Sonarr do.") + "</p>"
               "<form method=post action='/settings/password'><input type=hidden name=next value=choice>"
               "<input type=text name=username value=owner autocomplete=username hidden aria-hidden=true "
               f"tabindex=-1>{box('lc-code')}{pw('lc-new', 'new', 'Password')}{pw('lc-again', 'again', 'Again')}"
               "<button class=pri>Set password</button></form></div>"]
        if not address:
            out.append("<div class=copt><h3>No login on this network</h3><p class=mut>Anyone on your network can read "
                       "every page, stage and discard changes, run the checks that only read, hide rows on To fix and Apps, "
                       "test a connection again and stop the upgrade search. Setup, keys, settings, Apply and every button that changes an app stay "
                       f"off until you set a password. Jobs you turned on keep running.</p><p class=mut>{_e(NOT_SEEN_WORDS)}</p>" + (
                           f"<form method=post action='{LOGIN_CHOICE_PATH}'><input type=hidden name=choice value=open>"
                           f"{box('lc-code2')}<label class=tick><input type=checkbox name=understood value=1 required> "
                           f"<span>{CHOICE_TICK}</span></label><button class=sec>Use no login</button></form>"
                           if self._direct()
                           else f"<p>It can't be chosen from here: this connection {FROM_OUTSIDE} Open the page by the "
                           "server's own address at home.</p>") + "</div>")
        out.append(f"<p class=mut>Or set {_e(TOKEN_ENV)} on the container and restart it: that is a login too.</p>"
                   "</section>")
        html_ = page("Choose a login", "".join(out), bare=True, script=False)
        return self._send(code, self._short_safe_mode(html_, "chosen"), "text/html; charset=utf-8")

    @staticmethod
    def _short_safe_mode(html_, done):
        """a page shown before the login, in safe mode: one line instead of the red banner every other page has (what
        is wrong in the config is for the owner). done: what its reader does first ("chosen", "logged in")"""
        return re.sub(r"<section class=bad id=safe-mode .*?</section>",
                      "<section class=warn><p>Safe mode: the settings file can't be read. Once you have "
                      f"{done}, the page says how to put the last working one back.</p></section>", html_, flags=re.S)

    def _setup_code_check(self, given):
        """the one-time setup code from the container's log, so nobody else on the network can claim the page before its
        owner does. A wrong one costs what a wrong password costs. ValueError when it isn't right"""
        svc = self.service
        right = _source_check(self._peer(), lambda: svc.setup_code_ok(given))
        if right is FLOODED:
            raise ValueError("too many wrong codes; wait a few seconds")
        if not right:
            raise ValueError("wrong setup code: it is in the container's log (Unraid: Docker → "
                             "Optimizearr → Logs; Compose: docker logs optimizearr) and in "
                             f"{svc.setup_code_path()}" + (
                                 f" (on Unraid: {host_config_path(svc.setup_code_path())})"
                                 if host_config_path(svc.setup_code_path()) else ""))

    def _login_choice_post(self):
        """POST /settings/login-choice: No login on this network. Exactly code, choice=open and understood=1, from the
        page's own origin and a direct connection; the only thing it writes is one entry in secrets.json (set_open)"""
        html_ = "text/html" in (self.headers.get("Accept") or "")
        if self._press_gate(LOGIN_CHOICE_PATH):
            return None
        try:
            if not self._direct():
                raise ValueError(ADDRESS_WORDS)
            got = self._form(pairs=True)
            f = dict(got)
            if len(got) != len(f) or set(f) - LOGIN_CHOICE_FIELDS or f.get("choice") != "open":
                raise ValueError(STALE_FORM)
            if f.get("understood") != "1":
                raise ValueError("tick the box first: it says who can read this page without a password")
            if not self._locked:
                raise ValueError("No login on this network is already chosen")
            self._setup_code_check(f.get("code", ""))
            self.service.set_open()
        except (ValueError, OSError) as e:
            return self._choice_refused(e, html_)
        msg = "No login on this network is on. Set a password any time on Settings → Login."
        if html_:
            return self._send(303, "ok", extra={"Location": flash_to("/", "msg", self.service.flash_error(msg))})
        return self._send(200, json.dumps({"ok": True, "message": msg}), "application/json")

    def _choice_refused(self, e, html_):
        """a refused first password or No login on this network: said on the choice page itself (every other page is
        locked, a flash on one would never show)"""
        if not html_:
            return self._send(400, f"{arrtool.redact(e)}\n")
        if not self._locked:
            return self._send(303, "refused", extra={"Location": "/settings?tab=login&error=" + self.service.flash_error(
                refusal_text(e)) + "#msg"})
        if self.service.auth_on():             # another first press won: its login is the way in now
            return self._send(303, "refused", extra={"Location": "/login"})
        why = arrtool.redact(refusal_text(e))
        return self._choice_page(why[:1].upper() + why[1:] + ("" if why.endswith((".", ")")) else "."), 400)

    def _fix_rows(self):
        """To fix's rows as this visitor may read them: who requested a title only with the owner's login"""
        items = self.service.fix_items()
        return self.service.with_requesters(items) if self._owner else items

    def _sock_addr(self):
        """the server's own address, as this connection reached it"""
        return self.connection.getsockname()[0]

    def _home_no(self):
        """why this request doesn't count as home for "Password for me, home can look", or "" when it does. Stricter
        than _direct (which No login on this network keeps): an address that can stand for somebody else is refused too.
        What it can't see: a proxy that adds no header, a router whose address ends in neither 1 nor 254 and that shows
        itself for forwarded traffic, a VPN with a home address, guests"""
        never = home_never()
        if never:
            return never
        if not self._direct() or any(HOME_PROXY_RX.fullmatch(k.strip().lower().replace("_", "-")) for k in self.headers.keys()):
            return "outside"
        try:
            peer = ipaddress.ip_address(self.client_address[0])
            peer = getattr(peer, "ipv4_mapped", None) or peer
            here = ipaddress.ip_address(self._sock_addr())
            here = getattr(here, "ipv4_mapped", None) or here
        except (ValueError, OSError, AttributeError, IndexError, TypeError):
            return "outside"
        if peer.version != 4:
            return "ipv6"
        if peer.is_loopback or peer == here:
            return "self"
        if peer_in(str(peer), HOME_VM_NET):
            return "desktop"
        gates = home_gateways()
        if not gates:
            return "unread"
        if str(peer) in gates or peer.packed[-1] in HOME_ROUTER_ENDS:
            return "gateway"
        # how nginx before 1.29.7 asks by itself. Newer ones, and HAProxy, ask as a browser does: not seen here
        if self.request_version != "HTTP/1.1" or \
                "close" in ",".join(self.headers.get_all("Connection") or []).lower():
            return "outside"
        host = re.sub(r":\d*\Z", "", str(self.headers.get("Host") or "").strip()).strip("[]").lower().rstrip(".")
        try:
            return "name" if ipaddress.ip_address(host).is_loopback else ""       # _direct refused a public one
        except ValueError:
            return "" if HOME_NAME_RX.fullmatch(host) and host != "localhost" else "name"

    def _role(self):
        """_login_role, and for a request with no login "viewer" when the owner chose "Password for me, home can look"
        and it comes from home (_home_no). Never more than a viewer"""
        role = self._login_role()
        self._home = role is None and self.service.home_look() is True and not self._home_no()
        return "viewer" if self._home else role

    def _let_in(self):
        """whether this request may be answered with a page of the app: it was let in already, or it brought a login.
        Asked by an error answer, which may come before the login check. Any doubt is a no"""
        if self._readable or self._admin_ok:
            return True
        try:
            return self._login_role() is not None
        except Exception:                # noqa: BLE001  an answer that can't tell is words only
            return False

    def _login_role(self):
        """_login_role_read, asked once for each request"""
        if self._login_was is None:
            self._login_was = (self._login_role_read(),)
        return self._login_was[0]

    def _login_role_read(self):
        """"admin" (the owner's login: No login on this network, the token, the session cookie, ForwardAuth), "viewer"
        (the viewer token in a header, or a viewer's session cookie: reads only) or None"""
        svc = self.service
        if not svc.auth_on():
            return None if self._lock() else "admin"
        if self._forward_user():
            return "admin"
        # the page's own login before a header: a proxy may add an "Authorization: Bearer" of its own to every request
        role = self._cookie_role()
        if role:
            return role
        given = self._given_token()
        vt = svc.viewer_state().get("token")
        if not svc.token and not vt:
            # no header token can match: ignored (the cookie decides). It must not cost a wrong answer's second: a
            # stream of them would keep the flood gate shut for every login
            given = ""
        if given:
            role = _source_check(self._peer(), lambda: (
                "admin" if svc.token and hmac.compare_digest(given.encode(), svc.token.encode()) else
                "viewer" if vt and svc.viewer_token_match(given) else False))
            if role is FLOODED:
                return None
            if role:
                return role
        return None

    def _cookies(self):
        """the session cookies this request came with"""
        got = [part.strip().partition("=") for part in (self.headers.get("Cookie") or "").split(";")]
        return [v for k, _, v in got if k == SESSION_COOKIE]

    def _cookie_role(self):
        """"admin" or "viewer" for a valid session cookie, or None"""
        return next((r for r in map(self._session_role, self._cookies()) if r), None)

    def _remember_lib(self, path, q):
        """the library filter a page last showed, kept per page in a cookie (only a library in the config, by the
        FIX_LIB_RX shape): a lib= in the address sets it (an empty one clears it), none reads it back into q"""
        name = LIB_MEMORY[path]
        self._lib_remembered = None          # R04-5: set when the cookie, not the address, picked the library
        raw = urllib.parse.urlparse(self.path).query
        libs = self.service.libs()
        if re.search(r"(?:^|&)lib=", raw):
            lib = q.get("lib", "")
            ok = bool(lib) and lib in libs and FIX_LIB_RX.match(lib)
            self._lib_cookie = (f"{name}={lib if ok else ''}; Path=/; SameSite=Strict; HttpOnly; "
                                + (f"Max-Age={LIB_MEMORY_AGE}" if ok else "Max-Age=0"))
            return
        for part in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == name and v in libs and FIX_LIB_RX.match(v):
                q["lib"] = v
                self._lib_remembered = v
                return

    @staticmethod
    def _bulk_hide_back(b, other="/fix"):
        """the To fix list a bulk Hide or Show again goes back to, its filter and the Hidden view kept (hide_back), else other"""
        return b if str(b or "").startswith("/fix?") and hide_back(b) == b else other

    def _fix_filter_of(self, back):
        """1.1.2 (R04-6): the library and text filter a To fix page was shown with, for a Hide's in-place counts: its
        back's lib= and q= (url_keep writes them there), else the remembered library (_remember_lib's cookie)"""
        bq = urllib.parse.parse_qs(urllib.parse.urlparse(str(back or "")).query, keep_blank_values=True)
        libs = self.service.libs()
        lib = (bq.get("lib") or [""])[0] if "lib" in bq else None
        if lib is None:
            for part in (self.headers.get("Cookie") or "").split(";"):
                k, _, v = part.strip().partition("=")
                if k == LIB_MEMORY["/fix"]:
                    lib = v
        lib = lib if lib and lib in libs and FIX_LIB_RX.match(lib) else None
        return lib, filter_q((bq.get("q") or [""])[0])

    def _confirm_session(self):
        """who a confirm token or What if's limit is for: a digest of the credential that let this request in, in
        _role's order (the ForwardAuth user, the session cookie, a header token), and the peer on a page with no login.
        Never the credential itself"""
        user = self._forward_user()
        cookie = next((v for v in self._cookies() if self._session_role(v)), "")
        parts = ["user", user] if user else ["cookie", cookie] if cookie else ["token", self._given_token() or ""]
        if not self.service.auth_on():
            parts += [*self._cookies(), self._peer()]
        return hashlib.sha256("\0".join(parts).encode("utf-8", "replace")).hexdigest()

    def _ctok(self, route, fields, typed=()):
        """a big confirm page's fields, with a new single-use token for this login, this route and these fields"""
        f = {k: v for k, v in fields.items() if k != CONFIRM_TOKEN_FIELD}
        f[CONFIRM_TOKEN_FIELD] = self.service.confirm_tokens.issue(self._confirm_session(), route, f, typed)
        return f

    def _ctok_take(self, route, f, tok, typed=()):
        """the token a big confirm's POST carried is good for it (and is used up either way)"""
        return self.service.confirm_tokens.take(tok, self._confirm_session(), route, f, typed)

    def _bearer_ok(self):
        """the token in a header (a script, not a browser): a cross-site page can't set one, so such a POST needs no
        Origin"""
        svc = self.service
        auth = self.headers.get("Authorization") or ""
        given = auth[7:].strip() if auth.lower().startswith("bearer ") else (self.headers.get("X-Optimizearr-Token") or "")
        if not (svc.token and given):
            return False
        ok = _source_check(self._peer(), lambda: hmac.compare_digest(given.encode(), svc.token.encode()))
        return ok is True                                 # a wrong guess here costs what it costs everywhere else

    def _https(self):
        """the browser reached the page over HTTPS: service.secure_cookies says so, or a listed service.trusted_proxy
        peer does (X-Forwarded-Proto or Forwarded). From any other peer the headers are ignored: a client can't
        choose the cookie's flags."""
        try:
            if self.service.svc.get("secure_cookies"):
                return True
            tp = self.service.svc.get("trusted_proxy")
        except AttributeError:
            tp = None
        if not tp or not peer_in(self.client_address[0] if self.client_address else "", tp["nets"]):
            return False
        return forwarded_https(self.headers.get("X-Forwarded-Proto"), self.headers.get("Forwarded"))

    def _check_secret(self, given):
        """the page token (when set) or the page password, behind the flood gate: -> True / False, or None when this
        source has too many checks in flight or no PBKDF2 slot came free (the caller refuses). The source's slot is
        held through the PBKDF2 work and a wrong answer's second (the PBKDF2 slot is free by then)."""
        svc = self.service
        busy = []

        def check():
            if not PASSWORD_CHECKS.acquire(timeout=PASSWORD_WAIT):
                busy.append(1)
                return True                               # not an answer: no wrong-answer second for a full queue
            try:
                return (hmac.compare_digest(given.encode(), svc.token.encode()) if svc.token else
                        svc.check_password(given))
            finally:
                PASSWORD_CHECKS.release()
        ok = _source_check(self._peer(), check)
        if ok is FLOODED or busy:
            return None
        return bool(ok)

    def _login_check(self, given):
        """/login: the owner's token or password, else the viewer password -> "admin", "viewer", False, or None when
        too many checks run at once (the caller refuses)"""
        svc = self.service
        busy = []

        def check():
            if not PASSWORD_CHECKS.acquire(timeout=PASSWORD_WAIT):
                busy.append(1)
                return True                               # not an answer: no wrong-answer second for a full queue
            try:
                role = "admin" if (hmac.compare_digest(given.encode(), svc.token.encode()) if svc.token else
                                   svc.check_password(given)) else None
                if role is None and svc.check_viewer_password(given):
                    role = "viewer"
                return role or False
            finally:
                PASSWORD_CHECKS.release()
        role = _source_check(self._peer(), check)
        if role is FLOODED or busy:
            return None
        return role or False

    @staticmethod
    def _slow_wrong(src=""):
        """a wrong answer's second. Called only by _source_check, which holds one of src's slots meanwhile: one
        address gets at most SOURCE_INFLIGHT guesses a second, and its next credential is refused unchecked."""
        time.sleep(WRONG_ANSWER_COST)

    def _peer(self):
        """the client a credential comes from, for the flood gate: the TCP peer, or, when that peer is a listed
        service.trusted_proxy, the last address its X-Forwarded-For names (the one the proxy itself saw)"""
        peer = (self.client_address[0] if self.client_address else "") or ""
        try:
            tp = self.service.svc.get("trusted_proxy")
        except AttributeError:
            tp = None
        if tp and peer_in(peer, tp["nets"]):
            fwd = [x.strip() for x in ",".join(self.headers.get_all("X-Forwarded-For") or []).split(",") if x.strip()]
            # some proxies write the port too (1.2.3.4:5678, [2001:db8::1]:5678): the address alone is the source
            m = re.fullmatch(r"\[([0-9A-Fa-f:.]+)\](?::\d{1,5})?|(\d{1,3}(?:\.\d{1,3}){3}):\d{1,5}", fwd[-1][:64]) \
                if fwd else None
            try:
                return str(ipaddress.ip_address((m.group(1) or m.group(2)) if m else fwd[-1])) if fwd else peer
            except ValueError:
                return peer
        return peer

    def _note_proxy(self):
        """a reverse proxy in front of the page with no token set: remembered for the status page and doctor while
        it keeps happening (saved at most hourly)"""
        svc = self.service
        try:
            if svc.auth_on() and any(self.headers.get(h) for h in PROXY_HEADERS):
                tp, peer = svc.svc.get("trusted_proxy"), (self.client_address[0] if self.client_address else "")
                if not (tp and peer_in(peer, tp["nets"])) and re.fullmatch(r"[0-9A-Fa-f:.]{1,64}", str(peer or "")):
                    svc.proxy_untrusted = (str(peer), svc.clock())
        except (AttributeError, TypeError):
            pass
        if not self.service.auth_on() and any(self.headers.get(h) for h in PROXY_HEADERS):
            svc = self.service
            now = svc.clock()
            last = parse_iso(svc.proxy_last)
            fresh = svc.proxy_warning() is None
            if fresh:
                svc.proxy_seen = iso(now)
                svc.log("service").write(f"{now:%m-%d %H:%M} the page was reached through a reverse proxy "
                                         f"and {TOKEN_ENV} is not set\n")
            if fresh or last is None or (now - last).total_seconds() > 3600:
                svc.proxy_last = iso(now)
                svc.save()

    def _need_login(self):
        if "text/html" in (self.headers.get("Accept") or ""):
            # back to the page asked for after the login: a path of this page's own (login_next checks it)
            nxt = login_next(self.path) if self.command in ("GET", "HEAD") else None
            return self._send(303, "log in", extra={"Location": "/login" + (
                "?next=" + urllib.parse.quote(nxt, safe="/") if nxt and nxt != "/" else "")})
        return self._send(401, f"this page needs the token: send Authorization: Bearer <{TOKEN_ENV}>, or log in "
                               "at /login\n", extra={"WWW-Authenticate": "Bearer"})

    def _login_again(self, nxt):
        """a link on another web site: the browser holds the session cookie back (SameSite=Strict), so a logged-in owner
        would land on the login. One refresh from this page's own address sends the cookie; r=1: never twice"""
        to = "/login?r=1" + ("&next=" + urllib.parse.quote(nxt, safe="/") if nxt and nxt != "/" else "")
        return self._send(200, "<!doctype html><html lang=en><head><meta charset=utf-8><title>Log in</title></head><body>"
                               f"<p><a href='{_e(to)}'>Log in</a></p></body></html>", "text/html; charset=utf-8",
                          extra={"Refresh": f"0; url={self._url_base()}{to}"})

    def _login_page(self, error="", note="", nxt=None, code=None, lost_open=False):
        broken = "" if self.service.token else self.service.store_problem()
        if broken:
            # the right password would fail too: never "that isn't right"
            error, note, code = ("No password can be checked now. secrets.json, the file your password and saved keys are "
                                 f"in, can't be read: {broken}. Fix that and your password works again."), "", \
                code or (401 if self.command == "POST" else 200)
            lost_open = False         # its steps make a new password: not what is wrong here
        if self.service.token:
            lost = token_lost_html()
        else:
            lost = lost_password_html(self.service.setup_code_path(), self.service.secrets_path)
        nxt = login_next(nxt)
        hidden = (f"<input type=hidden name=next value='{_e(nxt)}'>" if nxt and nxt != "/" else "")
        return self._send(code or (401 if error else 200), self._short_safe_mode(page("Log in", "<section class=login>"
                          "<h1><img class=logo-head src='/logo.svg' alt='Optimizearr' width=220></h1>" +
                          (f"<p class=bad id=msg role=alert>{_e(error)}</p>" if error else "") +
                          (f"<p class=ok>{_e(note)}</p>" if note else "") +
                          "<form method=post action='/login'>" + hidden +
                          # SW61: a user name for password managers; the handler never reads it
                          "<input type=text name=username value=owner autocomplete=username hidden "
                          "aria-hidden=true tabindex=-1><label for=login-pw>Password</label>"
                          "<input type=password id=login-pw name=token autocomplete=current-password autofocus>"
                          "<button class=pri>Log in</button></form>"
                          f"<details class=lost{' open' if lost_open else ''}><summary>Lost your password?</summary>"
                          f"{lost}</details></section>", bare=True), "logged in"),
                          "text/html; charset=utf-8", extra={"Retry-After": "5"} if code == 429 else None)

    def _host_ok(self):
        if host_allowed(self.headers.get("Host"), self.service.allowed_hosts):
            return True
        name = str(self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]").lower()[:100]
        name = name if _HOST_RX.match(name) else "the-name"        # never echo anything but a plain host name
        if "text/html" in (self.headers.get("Accept") or ""):
            # a browser gets a plain page (no sidebar, nothing read): the one thing to do first, the config way under
            # More. Links can't help here: this host name is the thing refused
            snippet = _e(f'"service": {{"allowed_hosts": ["{name}"]}}')
            self._send(421, "<!doctype html><html lang=en><head><meta charset=utf-8><meta name=viewport "
                            "content='width=device-width,initial-scale=1'><title>Unknown host name</title></head>"
                            "<body><main id=msg role=alert><h1>Unknown host name</h1><p><b>Open this page by the "
                            "server's IP address</b> (for example http://192.168.1.10:8484): this name isn't on its "
                            f"list of host names yet.</p><p>Then, to use <b>{_e(name)}</b> too, add it on Settings → "
                            "General → Other host names.</p><details><summary>More: add it in the config file instead"
                            "</summary><p>In instances.json, in the folder mounted at /config (Compose: "
                            f"./optimizearr-config/instances.json):</p><pre>{snippet}</pre></details></main></body>"
                            "</html>", "text/html; charset=utf-8")
            return False
        self._send(421, "unknown host name: open this page by the server's IP address (then add the name on "
                        "Settings → General → Other host names), or add it to instances.json yourself, in the folder "
                        "mounted at /config (Compose: ./optimizearr-config/instances.json): "
                        f'"service": {{"allowed_hosts": ["{name}"]}}\n')
        return False

    def _url_base(self):
        try:
            return self.service.svc.get("url_base") or ""
        except AttributeError:
            return ""

    def _unbase(self):
        """service.url_base: strip it from the request path. -> True to go on, False when this answered already.
        /healthz stays at the root too (the image's health check and probes call it there)."""
        base = self._url_base()
        if not base:
            return True
        u = urllib.parse.urlsplit(self.path)
        if u.path == base or u.path.startswith(base + "/"):
            self.path = (u.path[len(base):] or "/") + (f"?{u.query}" if u.query else "")
            return True
        if u.path == "/healthz":
            return True
        if u.path == "/version" and self.command in ("GET", "HEAD") and self._direct():
            return True                      # from the owner's own network only: anyone else gets the 404 below
        if u.path == "/" and self.command in ("GET", "HEAD"):
            self._send(303, "moved", extra={"Location": "/"})            # -> <url_base>/
            return False
        self._locked = self._lock()          # asked before _get and _post do: a locked page's refusal is words only
        self._send(404, f"not found: this page is served under {base}/ (service.url_base)\n")
        return False

    def do_GET(self):
        self._nav_current = None                            # a keep-alive connection's last POST never marks this page
        if not self._host_ok() or not self._unbase():     # the host first: a wrong one never learns url_base
            return None
        return self._get_safe()

    def _get_safe(self):
        try:
            return self._get()
        except Exception as e:           # one bad report file or input: an error page, not a dropped connection
            if self._client_gone(e):
                return None
            try:
                self.service.log("service").write(f"{self.service.clock():%m-%d %H:%M} page {urllib.parse.urlparse(self.path).path} failed: "
                                                  f"{arrtool.redact(repr(e))[:300]}\n")
                if "text/html" in (self.headers.get("Accept") or "") and getattr(self, "_readable", False):
                    try:
                        body = page("This page failed", "<section class=warn role=alert><p>This page couldn't be "
                                    "shown: something it reads failed. The details are in the service log.</p>" +
                                    error_detail_html(f"{type(e).__name__} · service log "
                                                      f"{self.service.clock():%m-%d %H:%M}") +
                                    "<p><a class=btn href='/'>Status →</a> <a class=btn href='/system/logs?job=service'>"
                                    "Service log →</a></p></section>")
                        return self._send(500, body, "text/html; charset=utf-8")
                    except Exception:
                        pass
                return self._send(500, "this page failed; see service.log")
            except Exception:
                return None

    def _get(self):
        self._readable = False           # per request: a kept-alive connection serves several
        self._viewer = False
        self._owner = self._home = self._tells = False
        self._locked = ""
        self._etag_early = None
        _fq = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        PAGE_FLASH.v = self._flash_of(_fq)
        PAGE_FLASH.info = self._info_of(_fq)
        PAGE_PREFS.wide = cookie_wide(self.headers.get("Cookie"))
        PAGE_PREFS.theme = cookie_theme(self.headers.get("Cookie"))
        if not self._host_ok():
            return
        path = urllib.parse.urlparse(self.path).path
        self._note_proxy()
        self._locked = self._lock()
        if path == "/healthz":
            live = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("live") == ["1"]
            ok, why = self.service.healthz(live=live)
            if getattr(self.service, "config_error", None):
                # no login here: a fixed text, never the parser's message or the config's path
                why = ("alive; " if ok else "") + "the config can't be read (see the status page or service.log)"
            if self.service.store_problem():         # words only: a restart can't mend the file
                why += "; secrets.json can't be read, so the page is locked (service.log says why)"
            return self._send(200 if ok else 503, why + "\n")
        if path == "/version" and self._direct():
            # no login, but only from the owner's own network: for anyone else this is an address like any unknown one
            return self._send(200, json.dumps({"version": arrtool.VERSION}), "application/json", cache="private, no-store")
        if self._locked and path not in LOCKED_FILES and not CSS_PATH_RX.match(path) and not LOCKED_ICON_RX.match(path):
            return self._locked_get(path)           # no login choice, or not from here: nothing below is reached
        if path == LOGIN_CHOICE_PATH and not self.service.auth_on():
            return self._send(303, "chosen already", extra={"Location": "/settings?tab=login"})
        if path == "/login":
            if not self.service.auth_on():
                return self._send(303, "no login", extra={"Location": "/"})
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            nxt = login_next((q.get("next") or [None])[0])
            again = q.get("r") == ["1"]
            if again and self._cookie_role():
                return self._send(303, "logged in already", extra={"Location": nxt or "/"})
            if not again and not self._cookies() and "out" not in q and self.command == "GET" and \
                    "text/html" in (self.headers.get("Accept") or ""):
                return self._login_again(nxt)
            return self._login_page(note="Logged out. Every session ended: each browser has to log in again."
                                    if q.get("out") == ["1"] else "", nxt=nxt)
        # 1.1.2 (R07-08): the library a Ranks, Ladder or Preferences page shows, for its tab row and sidebar links
        PAGE_PREFS.lib = request_lib(urllib.parse.urlparse(self.path).query) if path in LIB_KEEP_PATHS else None
        cm = CSS_PATH_RX.match(path)
        if cm or (path.startswith("/ui/site.") and path.endswith(".css")):
            data, h = css_bytes()
            if not cm or cm.group(1) != h:
                return self._send(404, "not found")
            base = self._url_base()
            return self._send(200, rebase_html(data.decode(), base) if base else data, "text/css; charset=utf-8",
                              cache="public, max-age=31536000, immutable")
        if path.startswith("/ui/js/"):
            # the page script: only a name in JS_FILES under the current hash; an old hash or any other path is a 404
            jm, b = JS_PATH_RX.match(path), js_bundle()
            data = b["files"].get(jm.group(2)) if jm and jm.group(1) == b["hash"] else None
            if data is None:
                return self._send(404, "not found")
            return self._send(200, data, JS_TYPE, cache="public, max-age=31536000, immutable")
        if path in (JUMP_PATH, JUMP_FIELDS_PATH):
            # 1.1.2 (R11-01): the jump box's fixed index (page names, Settings places, ranks and groups: nothing of
            # this install), a year in the cache under its own hash, a day under any other. 1.2.10: the settings' names too
            data, h = jump_bytes() if path == JUMP_PATH else jump_fields_bytes()
            if not data:
                return self._send(404, "not found")
            v = (urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("v") or [""])[0]
            return self._send(200, data, "application/json; charset=utf-8",
                              cache="public, max-age=31536000, immutable" if v == h else ICON_CACHE)
        if path in FONT_PATHS:
            font = font_bytes(path)
            return (self._send(200, font, "font/woff2", cache="public, max-age=2592000") if font
                    else self._send(404, "not found"))
        if path.startswith("/ui/") and path.endswith(".svg"):
            svg = ui_icon_svg(path[4:-4])
            return (self._send(200, svg, "image/svg+xml; charset=utf-8", cache="public, max-age=86400") if svg
                    else self._send(404, "not found"))
        # 1.1.2 (R15-9): the icons and the logo are cached a day like the /ui/*.svg icons, so a page doesn't
        # revalidate the header's logo on every navigation (they change only with a new image)
        if path in ("/favicon.svg", "/icon.svg"):
            return self._send(200, _icon_bytes("icon.svg"), "image/svg+xml; charset=utf-8", cache=ICON_CACHE)
        if path == "/logo.svg":
            lg = _icon_bytes("logo.svg")
            return (self._send(200, lg, "image/svg+xml; charset=utf-8", cache=ICON_CACHE) if lg
                    else self._send(404, "not found"))
        if path in ("/icon.png", "/apple-touch-icon.png", "/favicon.ico"):
            png = _icon_bytes("icon.png")
            return self._send(200, png, "image/png", cache=ICON_CACHE) if png else self._send(404, "not found")
        role = self._role()
        if role is None and (self.service.svc.get("token_for") == "all" or not self.service.auth_on()):
            return self._need_login()
        self._viewer = role == "viewer"
        # with no login nobody is known to be the owner: a page then shows no requester's name
        self._owner = role == "admin" and self.service.auth_on()
        self._readable = True
        self._tells = role == "admin" and path != ACT_WAIT_PATH     # a page that may say a slow button's result
        if path in PAGE_ETAG_PATHS and getattr(self.service, "page_cache", False) and \
                not (self._tells and self.service.act_unseen()):
            # asked again with the ETag it was answered with, and nothing the page shows has changed since: 304 before
            # anything is built (the login was checked above, as for every page)
            req = self._page_request_key(path, role)
            if req is not None:
                sk, et, et_csp = self.service.page_etag_lookup(req)
                if et and et in self._if_none_match():
                    return self._send_not_modified(et, et_csp)
                self._etag_early = (req, sk)
        if path in PAGE_ALIASES:           # /apps, /indexers: the sidebar's words as addresses
            qs = urllib.parse.urlparse(self.path).query
            tgt = PAGE_ALIASES[path]           # /plex is /media?server=plex: its query joins with &
            loc = tgt + (("&" if "?" in tgt else "?") + qs if qs and _ALIAS_QUERY_RX.match(qs) else "")
            return self._send(301, "moved", extra={"Location": loc})
        m = IMG_PATH_RX.match(path)
        if m or path.startswith("/img/"):
            got = self.service.poster_bytes(m.group(1), m.group(2)) if m else None
            if not got:
                return self._send(404, "not found")
            return self._send(200, got[0], got[1], cache="private, max-age=86400")
        if path == "/":
            if not self._viewer and "stay=1" not in (urllib.parse.urlparse(self.path).query or "") and \
                    not getattr(self.service, "safe_mode", None) and self.service.wizard_auto_open():   # safe mode: no libraries, on purpose
                return self._send(303, "setup wizard", extra={"Location": "/wizard"})
            # 1.3.0: one look for every tab, kept at most 30 s and only while nothing it reads changed, as the early 304
            # above allows. /api/status and every check before a write read for themselves
            st = self.service.page_memo("status_page", self.service.status, _page_copy)
            st["now_playing"] = self.service.now_playing()
            try:
                st["after_update"] = self.service.after_update()
            except Exception:                # noqa: BLE001  Status never fails over this notice
                st["after_update"] = None
            st["recommended_open"] = recommend_count(self.service)
            try:
                st["last_night"] = last_night_status(self.service)
            except Exception:                # noqa: BLE001  nor over this sentence
                st["last_night"] = ""
            st["press_cut"] = self.service.press_cut()
            st["reader"] = self._viewer
            return self._send(200, render(st, self.service.libs()), "text/html; charset=utf-8")
        if path == "/api/status":
            return self._send(200, json.dumps(self.service.status(), indent=1), "application/json")
        if path == SCHEDULE_PREVIEW_PATH:
            qp = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
            try:
                now = self.service.clock()
            except Exception:                # noqa: BLE001  a preview never fails over the clock
                now = datetime.datetime.now()
            return self._send(200, json.dumps(schedule_preview(qp.get("job"), qp, now)), "application/json")
        if path == PULSE_PATH:
            # the page script's poll (live updates): read only; the browser asks again with the ETag, and an unchanged
            # pulse is a 304 (_send). A slow button's result is the owner's: only for the admin role (never a viewer,
            # nor a visitor with no login when service.token_for is "post")
            tq = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            tok = (tq.get("t") or [""])[0]
            return self._send(200, json.dumps(self.service.pulse_view(tok if ACT_WAIT_RX.match(tok) else None,
                                                                       act=role == "admin"),
                                              sort_keys=True, separators=(",", ":")), "application/json")
        if path == LOG_STREAM_PATH:
            return self._log_stream(urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query))
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
        self._lib_cookie = None
        if path in LIB_MEMORY:
            self._remember_lib(path, q)
        if path == "/storage":
            view = q.get("view") if q.get("view") in STORAGE_VIEWS else "hogs"
            sp = self.service.storage_page(view)
            if view == "backup":
                sp["backup"] = hard_to_get_view(self.service)        # service_parts/09_space.py
            return self._send(200, render_storage(sp, q,
                                                  self.service.flash.get(q.get("msg", ""), ""),
                                                  self.service.flash.get(q.get("error", ""), ""),
                                                  disk=self.service.disk_space(),
                                                  remembered=getattr(self, "_lib_remembered", None) or ""),
                              "text/html; charset=utf-8")
        if path in ("/changes", "/api/changes"):
            try:
                cs, ch = self.service.changes_status(), self.service.change_choices()
            except (arrtool.Abort, OSError, ValueError) as e:
                return self._send(500, config_refusal_words(arrtool.redact(e), "file"))
            if path == "/api/changes":
                cs = dict(cs, edits=edits_unnamed(cs["edits"]), plan=dict(cs["plan"], **(
                    {"edits": edits_unnamed(cs["plan"]["edits"])} if "edits" in cs["plan"] else {})))
                return self._send(200, json.dumps(dict(cs, choices=ch), indent=1), "application/json")
            # 1.1.2 (R20-02, R20-14, R20-15): where a waiting plan is in the queue, and what the last Apps check
            # said about each library (read from its report: no arr call)
            cs = dict(cs, plan_wait=changes_plan_wait(self.service), lib_health=changes_lib_health(
                self.service.report("fleet"), allowed_versions(self.service.cfg)), sweep_on=self.service.sweep_job_on(),
                setup_done=self.service.setup_done())      # 1.1.3 (CHG-4, CHG-5)
            if isinstance(cs.get("plan_details"), dict) and cs["plan_details"].get("foreign"):
                cs["plan_details"] = dict(cs["plan_details"], own_over=self.service.own_rooms_over(cs["plan_details"]))
            pick = q.get("decision") if q.get("decision") in (ch.get("decisions") or ()) else None
            # the applied card names Setup's next step on its button: read only when that card shows (at the top, or
            # in step 3 under a newer plan)
            nxt = setup_next_step(self.service.status()) if apply_card(cs.get("apply") or {}) else None
            # 1.1.2: Organize's "your own score…" lands on Score override with the library and format picked
            ovl, ovk = q.get("ovlib"), q.get("ovkey")
            ov_pick = (ovl, ovk) if ovl in (ch.get("libraries") or {}) and ovk in (ch["libraries"][ovl] or ()) \
                else None
            cs["import_lines"] = import_effect_lines(self.service, cs["edits"], self._owner)
            return self._send(200, render_changes(cs, ch, self.service.flash.get(q.get("error", ""), ""), pick,
                                                  self.service.flash.get(q.get("msg", ""), ""), q.get("at"), nxt,
                                                  ov_pick),
                              "text/html; charset=utf-8")
        if path == "/api/summary":
            return self._send(200, json.dumps(self.service.summary(), indent=1), "application/json")
        if path == "/metrics":
            return self._send(200, self.service.metrics(), "text/plain; version=0.0.4; charset=utf-8")
        if path in ("/trends", "/api/metrics"):
            if path == "/api/metrics":
                return self._send(200, "\n".join(json.dumps(r) for r in load_history(self.service.state_dir)) + "\n",
                                  "application/x-ndjson")
            jobs = self.service.status().get("jobs") or {}
            ro, managed = read_only_libs(self.service.cfg)
            # the audit's age as Mis-scored files and To fix give it (the mis-scored report's own time)
            mm_at = (self.service.mismatches() or {}).get("at")
            unchecked = (self.service._safe_mismatch_counts() or {}).get("unchecked")
            unchecked = unchecked if isinstance(unchecked, dict) else {}
            return self._send(200, render_trends(*self.service.trends(),
                                                 sweep_activity(self.service.state_dir, recheck_days=(self.service.cfg.get("sweep") or {}).get("recheck_days", 30)),
                                                 render_status_audit(self.service.audit_numbers(), jobs.get("audit"),
                                                                     at=mm_at, unchecked=unchecked),
                                                 read_only=ro, none_managed=bool(ro) and not managed,
                                                 not_audited=[n for n, w in unchecked.items() if w == "not_audited"],
                                                 estimate=self.service.simulate(),
                                                 players=(self.service.report("watch") or {}).get("players")),
                              "text/html; charset=utf-8")
        if path == "/help":
            return self._send(200, render_help(), "text/html; charset=utf-8")
        if path == "/setup":
            return self._send(200, render_setup(dict(
                self.service.status(), config_unnamed=config_volume_unnamed(os.path.dirname(os.path.abspath(self.service.config_path))))), "text/html; charset=utf-8")
        if path == RECOMMEND_PATH:
            svc = self.service
            led, _ = decisions_read(svc.state_dir)
            return self._send(200, render_recommended(recommendations(svc), led, q.get("new") == "1",
                                                      svc.flash.get(q.get("msg", ""), ""),
                                                      svc.flash.get(q.get("error", ""), ""), svc.clock()),
                              "text/html; charset=utf-8")
        if path == "/wizard":
            svc = self.service
            svc.reload_if_changed()                     # its rows and key slots read the file as it is now
            state, draft = svc.wizard_current(keep=not self._viewer)
            if q.get("map") == "1":
                pr = svc.plan_result if isinstance(svc.plan_result, dict) else {}
                pbusy = "plan" in svc.queue or svc.running == "plan"
                try:
                    pd = svc.plan_details() if pr and not pbusy else None
                except Exception:                        # noqa: BLE001  an odd plan file: the page says so
                    pd = {"error": "cannot read the plan file", "libraries": []}
                applied = os.path.exists(os.path.join(svc.state_dir, "verified.json")) or \
                    bool((svc.apply_result or {}).get("at"))
                return self._send(200, render_wizard_map(pd, svc.cfg or {}, pbusy, pr.get("at"),
                                                         pr.get("rc") if pr else None, applied),
                                  "text/html; charset=utf-8")
            if q.get("done") == "1":
                managed = [n for n, c in ((svc.cfg or {}).get("instances") or {}).items()
                           if isinstance(c, dict) and c.get("mode") not in (None, "protect")]
                pr = svc.plan_result if isinstance(svc.plan_result, dict) else {}
                pbusy = "plan" in svc.queue or svc.running == "plan"
                plan = {"busy": pbusy}
                if pr and not pbusy:
                    plan["rc"] = pr.get("rc")
                    try:
                        plan["libraries"] = (svc.plan_details() or {}).get("libraries") if pr.get("file") else []
                    except Exception:
                        plan["libraries"] = []
                st_ = svc.status()
                library = wiz_library_section((st_.get("jobs") or {}).get("storage-audit"), svc.report("storage"))
                return self._send(200, render_wizard_done(st_, state, svc.report("mismatches"),
                                                          svc.wizard_key_rows(), managed, plan,
                                                          wizard_unscored(svc, managed), library),
                                  "text/html; charset=utf-8")
            opening = not _WIZ_STEP_RX.match(q.get("step", "")) and (state.get("step") or 1) == 1
            # a viewer login starts no read: it sees what the owner's visits have read
            step = wizard_open_step(svc, draft, read=not self._viewer) if opening else \
                int(q["step"]) if _WIZ_STEP_RX.match(q.get("step", "")) else state["step"]
            ctx = svc.wizard_context(keep=not self._viewer)
            ctx["facts"] = wiz_facts(ctx.get("usage"))
            if opening:
                ctx["opening"] = wizard_opening(step, draft, ctx)
            if step == 7 and ctx.get("auth"):
                ctx["look"], ctx["look_busy"] = wiz_look_section(svc, draft, read=not self._viewer)
            msg_ = svc.flash.get(q.get("msg", ""), "")
            restarted = state.pop("restarted", False)
            if restarted:
                if not self._viewer:                    # said to the owner, not to someone who only looks
                    svc.wizard_store(dict(state, draft=draft))
                msg_ = wiz_restarted_words(restarted)
            ty = state.get("typed") or {}
            if ty.get("step") == step and q.get("error"):
                ctx["typed"] = ty.get("fields") or {}        # what was typed on the step the server just refused
            return self._send(200, render_wizard(step, draft, ctx, msg_,
                                                 svc.flash.get(q.get("error", ""), "")), "text/html; charset=utf-8")
        if path == "/system/tasks":
            st = self.service.status()
            try:
                st["run_all"] = self.service.run_all_counts()
            except Exception:                # noqa: BLE001  Tasks never fails over its Run all row
                st["run_all"] = None
            try:
                st["fleet_note"] = fleet_tasks_note(self.service.report("fleet"), self.service.libs())
            except Exception:                # noqa: BLE001  only words
                st["fleet_note"] = ""
            try:
                st["run_batch"] = self.service.run_batch_view()
                st["run_queue"] = self.service.run_queue_view()
            except Exception:                # noqa: BLE001
                st["run_batch"], st["run_queue"] = None, []
            return self._send(200, render_tasks(st, log_shown_anchors(self.service.state_dir, list(st["jobs"])), q),
                              "text/html; charset=utf-8")
        if path == "/system/logs":
            job = q.get("job")
            return self._send(200, render_logs(self.service.state_dir, job if job in log_names() else None,
                                               level=q.get("level", ""), q=q.get("q", ""), run=q.get("run", ""),
                                               jobs=self.service.mark_counted(self.service.job_runs())),
                              "text/html; charset=utf-8")
        if path == "/system/about":
            svc = self.service
            return self._send(200, render_about(svc.status(), {"config": svc.config_path, "state": svc.state_dir,
                                                               "state_health": state_dir_health(svc.state_dir),
                                                               "python": sys.version.split()[0],
                                                               "update_check": svc.svc.get("update_check"),
                                                               "update": svc.update_info,
                                                               "bundle": svc.auth_on(),
                                                               "secrets": svc.secrets_path,
                                                               "setup_code": svc.setup_code_path(),
                                                               "auth": svc.auth_kind()}),
                              "text/html; charset=utf-8")
        if path == "/fix":
            # q as parsed above, with the remembered library (_remember_lib) when the address has no lib=
            area = q.get("area") if q.get("area") in FIX_AREAS else None
            libs = self.service.libs()
            lib = q.get("lib") or None
            if lib is not None and (not FIX_LIB_RX.match(lib) or lib not in libs):
                lib = None                       # an unknown name: every library, as without it
            return self._send(200, render_fix(self._fix_rows(), area, q.get("ignored") == "1",
                                              self.service.safe_overlay_choices(), q.get("tab"), q.get("sort"),
                                              _int(q.get("page", 1)) or 1, self.service.arr_links(),
                                              self.service.flash.get(q.get("msg", ""), ""),
                                              self.service.flash.get(q.get("error", ""), ""), q.get("dir", "asc"),
                                              libs, self.service.commands_sent(), lib,
                                              select_all=q.get("select_all") if FIX_SELECT_RX.match(
                                                  q.get("select_all") or "") else False,
                                              at=q.get("at") if q.get("at") in FIX_AREAS else None,
                                              bad_area=q.get("area") if q.get("area") and not area else None,
                                              checked=any(isinstance(j, dict) and j.get("rc") is not None
                                                          for j in (self.service.jobs or {}).values()),
                                              q=filter_q(q.get("q")), split=self.service.problem_split_now(),
                                              # 1.1.2 (R04-1): Broken now is Status' own list, counted once
                                              broken=self.service.broken_now(), row=q.get("row"),
                                              # R04-4: a section whose check failed names its rows' own run
                                              report_at=lambda job: (self.service.report(fix_report_kind(job))
                                                                     or {}).get("at") if fix_report_kind(job) else None,
                                              lib_remembered=bool(lib) and not re.search(
                                                  r"(?:^|&)lib=", urllib.parse.urlparse(self.path).query)),
                              "text/html; charset=utf-8")
        if path == "/api/fix":
            items = self._fix_rows()
            return self._send(200, json.dumps({"counts": self.service.fix_counts(items), "items": items}, indent=1),
                              "application/json")
        if path == "/media" and media_server_of(q.get("server"), self.service.cfg) == "plex":
            path = "/plex"                       # Media servers → Plex: the Plex page under its tab
        if path in ("/plex", "/api/plex"):
            d = self.service.plex_page()
            if path == "/api/plex":
                return self._send(200, json.dumps(d, indent=1), "application/json")
            return self._send(200, render_plex(d, self.service.cli_line, self.service.flash.get(q.get("msg", ""), ""),
                                               self.service.flash.get(q.get("error", ""), "")),
                              "text/html; charset=utf-8")
        if path in ("/media", "/api/media"):
            d = self.service.media_page(q.get("server") if path == "/api/media"
                                        else media_server_of(q.get("server"), self.service.cfg))
            if path == "/api/media":
                return self._send(200, json.dumps(d, indent=1), "application/json")
            return self._send(200, render_media(d, self.service.flash.get(q.get("msg", ""), ""),
                                                self.service.flash.get(q.get("error", ""), "")),
                              "text/html; charset=utf-8")
        if path in ("/trash", "/dict"):               # one page since 1.3.0: both addresses stay
            return self._send(200, render_guides(self.service.report("trash"), self.service.report("dict"),
                                                 sorted(self.service.trash_ack_choices()[1]),
                                                 self.service.flash.get(q.get("msg", ""), ""),
                                                 self.service.flash.get(q.get("error", ""), ""), q.get("open"),
                                                 self.service.guide_views(), path[1:]),
                              "text/html; charset=utf-8")
        if path in ("/leaving-soon", "/api/leaving-soon"):
            d = self.service.leaving_soon_page(names=self._owner)
            if path == "/api/leaving-soon":
                return self._send(200, json.dumps(d, indent=1), "application/json")
            if q.get("why"):          # Why is it in, or not? (read-only: leaving-soon --title, never --apply)
                d["why"] = {"title": q.get("why", "")[:120], "lib": q.get("lib", "")[:100]}
                try:
                    d["why"]["lines"] = [no_names(x) for x in self.service.ls_why(q.get("why"), q.get("lib", ""))]
                except (ValueError, BlockingIOError, RuntimeError) as e:
                    d["why"]["err"] = arrtool.redact(e)
                except subprocess.TimeoutExpired:
                    d["why"]["err"] = "timed out: a library or the media server answered too slowly"
            return self._send(200, render_leaving_soon(d, self.service.libs(), self.service.flash.get(q.get("msg", ""), ""),
                                                       self.service.flash.get(q.get("error", ""), ""),
                                                       self.service.safe_overlay_choices(), q),
                              "text/html; charset=utf-8")
        if path == "/report/weekly":
            ago = _int(q.get("weeks_ago")) if WEEKS_AGO_RX.match(q.get("weeks_ago") or "") else \
                weeks_since(q.get("week"), self.service.clock())           # the push's link names its week (C12-2)
            d = self.service.weekly_data() if not ago else self.service.weekly_past(ago)
            return self._send(200, render_weekly(d, ago), "text/html; charset=utf-8")
        if path == "/api/weekly":
            return self._send(200, json.dumps(self.service.weekly_data(), indent=1), "application/json")
        if path == "/settings":
            svc = self.service
            if self._home:
                return self._need_login()
            if self._viewer:
                return self._send(403, page("Settings", "<section class=warn><p>Settings is for the owner's login: a "
                                                        "viewer login can't open it. Log out, then log in with "
                                                        "the owner's password.</p><form class=inline method=post "
                                                        "action='/logout'><button>Log out</button></form></section>"),
                                  "text/html; charset=utf-8")
            if role != "admin":
                return self._need_login()
            moved = settings_moved(q)
            if moved:
                return self._send(301, "moved", extra={"Location": moved})
            if not q and svc.auth_kind() is not None:
                # a bare /settings (Help, /config, an old bookmark) opens the same tab as the gear and the sidebar;
                # a refusal's /settings?error=…#key-… still opens Keys, where its row is
                q = {"tab": SETTINGS_LANDING}
            OPEN_CARD.v = q.get("open") if q.get("open") in INTEGRATION_ORDER + (KEEP_FIXED_CARD,) + RULES_PAGE_CARDS \
                else None
            OPEN_JOB.v = q.get("open") if schedule_job_known(q.get("open")) else None
            svc.reload_if_changed()                     # a hand edit shows (and its forms' stamp matches) at once
            try:
                rows, err = svc.key_rows(), svc.flash.get(q.get("error", ""), "")
            except ValueError as e:
                rows, err = [], arrtool.redact(e)
            view = settings_view(svc)
            qtab = q.get("tab") or SETTINGS_FIRST          # a bare /settings is the first tab
            if qtab == "keys":
                view["unused_keys"] = svc.unused_key_rows() if svc.auth_on() else []
            if qtab == "general":
                # only values this process kept after a refused save (an id it handed out), never the query's own
                view.update(connection_kept(svc.typed_for(q.get("typed")).get("connection"), err)
                            if q.get("typed") else {})
                view["arr_roots"] = fleet_arr_roots(svc)
                view["plain_http"] = plain_http_hint(self.headers.get("Host"), self._https())
                view["confirm_dialog"] = self.service.svc.get("confirm_dialog") is True
                view["folders_suggest"] = q.get("folders_suggest") == "1"
                if view.get("method") == "local":
                    view["pools"] = arrtool.pool_candidates()
                    view["dl_pool"] = downloads_pool(svc, view["pools"])
                view["backup_rows"] = svc.config_backup_rows()
                view["moves_backup_rows"] = svc.moves_backup_rows()
                view["lists_backup_rows"] = svc.lists_backup_rows()
                view["lists_staged"] = svc.lists_staged()
                view["default_changes"] = changed_from_defaults(svc.cfg)
                if q.get("diff") == "defaults":
                    view["diff"] = {"name": "defaults"}
                elif q.get("diff"):
                    try:
                        view["diff"] = {"name": q["diff"], "lists": svc.lists_backup_diff(q["diff"])} \
                            if LISTS_BACKUP_RX.match(q["diff"]) else \
                            {"name": q["diff"], "rows": svc.config_backup_diff(q["diff"])}
                    except (ValueError, OSError) as e:
                        err = err or arrtool.redact(e)
            mp_ = (view.get("qbit_writes") or {}).get("mover_pause")
            if qtab == "rules" and not (isinstance(mp_, dict) and mp_.get("cache_map")):
                # 1.0.7: a blank cache map pre-filled from the torrent client's folders and the pools seen here
                view["cache_map_sug"] = cache_map_suggestion(getattr(svc, "state_dir", None), svc.cfg,
                                                             arrtool.pool_candidates())
            if qtab == "rules":
                view["torrent_categories"] = (svc.report("torrents") or {}).get("categories")
            if qtab == "libraries" and q.get("remove") in (view.get("modes") or {}):
                view["remove"] = q["remove"]          # a library named by the config: its Remove… row opened
            if qtab == "libraries" and not view.get("static"):
                if q.get("find") in ("1", "fresh"):
                    try:
                        view["found"] = svc.discover_arrs(fresh=q.get("find") == "fresh")
                    except (BlockingIOError, RuntimeError, OSError) as e:
                        view["found_error"] = arrtool.redact(e)
                else:
                    view["found_cached"] = svc.discover_cached()
            if qtab == "integrations":
                # 1.0.7: the Cloudflare cache card: its /stats as the last Apps check read them, and whether it runs
                view["cf_stats"] = cloudflare_brief((svc.report("fleet") or {}).get("cloudflare"))
                view["cf_running"] = getattr(svc, "cfcache", None) is not None
                if q.get("detect") in ("1", "fresh"):
                    try:
                        # no server address yet: the address the wizard would read at (host_suggestion), as there
                        hint = svc.host_suggestion() if view.get("method") == "local" and not view.get("host") \
                            else None
                        view["detect_host"] = hint
                        view["detected"] = svc.detect_apps(fresh=q.get("detect") == "fresh" or bool(hint),
                                                           host=hint)
                    except (BlockingIOError, RuntimeError, OSError) as e:
                        view["detect_error"] = arrtool.redact(e)
                else:
                    view["detected"] = svc.detect_cached()
                view["prefill"] = detect_prefill(q.get("use"), view.get("detected"), q.get("at"))
            if qtab in ("integrations", "rules", "schedule") and q.get("typed"):
                view["typed"] = svc.typed_for(q.get("typed"))
            if qtab == "schedule":
                # 5.F3: each row's last and next run
                view["job_runs"], view["now"] = svc.job_runs(), iso(svc.clock())
                # the run anchors each job's log page shows now: Schedule links to a run only when it is there
                view["log_anchors"] = log_shown_anchors(svc.state_dir, [k for k in view["job_runs"] if k != "sweep"])
                # 1.0.7: the fix searches' recommended searches a day (Use recommended fills the form, never saves)
                view["lanes"] = {"rec": lanes_recommended(svc.report("search"), svc.cfg),
                                 "use": q.get("lanes") == LANES_RECOMMENDED_Q, "no4k": not managed_4k(svc.cfg),
                                 "own_libs": own_score_libraries(svc.cfg), "counts": svc.report("search")}
            if qtab == "import":
                view["import"], view["import_libs"] = svc.import_last(), svc.import_options()
                view["import_on"] = import_writers_on(svc.cfg)
                view["import_error"] = bool(err)
                # 1.F26: this proposal already waits on Changes
                view["import_staged"] = bool(view["import"]) and any(
                    e.get("kind") == "import" and e.get("id") == view["import"].get("id")
                    for e in svc.pending_edits() or [])
                view["import_effects"] = import_proposal_effects(svc, view["import"])
            if qtab == "notifications":
                view["notify_log"], view["mutes"] = svc.notify_log(100), svc.mutes()
                # 1.0.7: a blank Status page address is filled in from this page's own address (never saved by it)
                view["page_origin"] = page_origin(self.headers.get("Host"), self.headers.get("X-Forwarded-Proto"))
                view["always_push"] = sorted(ALWAYS_PUSH)
            setup = None
            view["token_post"] = svc.svc.get("token_for") == "post"
            if qtab == "login" and svc.auth_on():
                view["home"] = {"on": svc.home_look(), "never": home_never(), "here": self._home_no()}
            if not svc.auth_on():
                try:
                    svc.setup_code()              # made (and printed to the container log) if it is missing
                except OSError:
                    pass
                setup = svc.setup_code_path()
            view["setup_code_path"], view["secrets_path"] = svc.setup_code_path(), svc.secrets_path
            return self._send(200, render_settings(rows, svc.auth_kind(), svc.flash.get(q.get("msg", ""), ""), err,
                                                   hooks=svc.webhook_rows(), tab=q.get("tab"),
                                                   view=view, viewer=svc.viewer_state(), setup_path=setup),
                              "text/html; charset=utf-8")
        if path in ("/backups", "/api/backups"):
            svc = self.service
            bs = svc.with_backup_summaries(svc.backups())
            try:
                # R13-F8: the libraries each Apply changed, marked and first (the Activity log's cached details)
                bs = backup_changed_first(bs, {x["name"]: x.get("detail") for x in svc.activity_backups()})
            except Exception:                    # noqa: BLE001  the marks are a side note: never the page
                pass
            a, b, inst = q.get("a", ""), q.get("b", "") or "next", q.get("instance", "")
            cmp, err, code, cnote = None, "", 200, ""
            if a or path == "/api/backups" and q.get("instance"):
                try:
                    cmp = svc.backup_compare(a, b, inst)
                except CompareNote as e:
                    cnote, err = arrtool.redact(e), arrtool.redact(e)     # the page says it as a note; the API, 400
                except ValueError as e:
                    code, err = 400, arrtool.redact(e)
            if path == "/api/backups":
                if err:
                    return self._send(400, err + "\n")
                return self._send(200, json.dumps({"backups": [{k: x.get(k) for k in ("name", "label", "at", "instances",
                                                                                     "summary")}
                                                               for x in bs], "compare": cmp}, indent=1),
                                  "application/json")
            if cnote:
                err = ""
            err = err or svc.flash.get(q.get("error", ""), "")
            prot = {n for n, c in ((svc.cfg or {}).get("instances") or {}).items()
                    if isinstance(c, dict) and c.get("mode") == "protect"}
            return self._send(code, render_backups(bs, cmp, err, a, b, inst, svc.job_brief("backup"),
                                                   svc.page_write_state(), prot,
                                                   "Restore queued: it runs next" if q.get("done") == "1" else "",
                                                   render_backup_check(svc.backup_check(),
                                                                       svc.job_brief("backup-check")),
                                                   compare_note=cnote, show=q.get("show", "")),
                              "text/html; charset=utf-8")
        if path == UNDO_LIST_PATH:
            # 1.1.2 (decision 13): every undo in one list; each row's button is its own gate's (a confirm page first)
            svc = self.service
            kind = str(q.get("type") or "")[:20]
            back = page_url(UNDO_LIST_PATH, type=kind or None)
            rows = undo_list_rows(svc, back if back in UNDO_BACKS else UNDO_LIST_PATH)
            return self._send(200, render_undo_list(rows, now=iso(svc.clock()), kind=kind),
                              "text/html; charset=utf-8")
        if path == SEARCH_UNDO_PATH:
            # Undo → Undo this search run… (the owner's approval of 2026-12-21): the run's dry run behind Working…,
            # then its red confirm. Reads only; the confirm's form is the one POST, with the tick box. 1.3.0: a login
            # that can only look starts no dry run: that asks Radarr and Sonarr about every title of the run
            if self._viewer:
                return self._send(403, "viewer login: this login can only look, not change anything\n")
            return self._search_undo_get(q)
        if path == UNDO_APPLY_PICK_PATH:
            # core-19 (the owner's approval of 2026-12-21): one Apply's libraries, to pick one; reads only. Its form is
            # Restore…'s own, so the next page is that library's dry run on Restore's danger confirm
            svc = self.service
            prot = {n for n, c in ((svc.cfg or {}).get("instances") or {}).items()
                    if isinstance(c, dict) and c.get("mode") == "protect"}
            code, h = render_undo_apply_pick(svc.activity_backups(), str(q.get("backup") or "")[:80], prot)
            return self._send(code, h, "text/html; charset=utf-8")
        if path == "/naming":
            svc = self.service
            return self._send(200, render_naming(dict(svc.naming_state(), join=svc.naming_join()), svc.flash.get(q.get("error", ""), ""),
                                                 NAMING_DONE.get(q.get("done", ""), "")), "text/html; charset=utf-8")
        if path == "/activity":
            svc = self.service
            rows, files = journal_rows(svc.state_dir, NIGHT_JOURNAL_ROWS)
            libs = svc.libs()
            journal_titles(rows, svc.find_index)
            ev = history_events(rows, svc.activity_backups(), list(svc.webhook_events), svc.config_backups(),
                                libs, svc.config_backup_notes())
            # always built (it is cheap), so the Overnight tab's count is right before it is opened
            with svc.lock:
                jobs = {n: dict(j) for n, j in svc.jobs.items()}
            ups, seen = svc.report("upgrades"), recent_searches(svc.state_dir, NIGHT_SEARCHES, NIGHT_SEARCH_TAIL)
            night = overnight_events(ev, jobs, recent_upgrades_feed(ups, None, more=True), svc.clock(), seen, libs)
            reads = dict(night_reads(svc.state_dir, ups, seen, rows, files, night[1], night[2]),
                         search=svc.nav_foot_state().get("sweep"))
            # R03-12: a job's routine runs that worked are one row; R19-10: All entries holds Last night's rows too
            night = fold_night_runs(night)
            failed_ = failed_runs_beside(jobs, night, libs)
            runs_ = [e for e in night[0] if e.get("log")] + failed_
            shown_ = log_shown_anchors(svc.state_dir, sorted({e["log"] for e in runs_}))
            for e in runs_:
                e["log_shown"] = shown_[e["log"]]      # the same rows: All entries tells them apart by which row it is
            ev = activity_all_events(ev, night, failed_)
            return self._send(200, render_history(ev, q.get("kind", ""), _int(q.get("page", 1)) or 1, files,
                                                  svc.cli_line, now=iso(svc.clock()), sort=q.get("sort"),
                                                  d=q.get("dir"), libs=libs, overnight=night, q=q.get("q", ""),
                                                  lib=q.get("lib", ""), decisions=decisions_recent(svc.state_dir),
                                                  only=q.get("only", ""), reads=reads), "text/html; charset=utf-8")
        if path == FIND_API:
            # 1.1.0 PR 8: the header's jump-to box (ui/js/lib/power-jump.mjs). Read only, the same title search and
            # release-name rule as /find; titles only (no paths, no file names)
            return self._send(200, json.dumps(find_api(self.service, q.get("q", ""))), "application/json",
                              cache="no-store")
        if path == "/find":
            svc, text = self.service, find_typed(self.service, q.get("q", "").strip()[:FIND_Q_MAX])
            if release_like(text):
                # a pasted release name: Explain says how it scores (a title search would find nothing), in the
                # libraries of its own app only (a movie in Radarr's), when the config has both kinds and the name
                # is clearly one (release_app None: every library)
                return self._send(303, "", extra={"Location": find_release_href(svc, text)})
            text = text[:100]
            counts = []
            if text:
                qq = {"q": text}
                qr, ur, mm = svc.report("queue"), svc.report("upgrades"), svc.mismatches()
                # its healthy and delayed downloads too: the Queue's filter finds them (APPS-1)
                qf = filter_queue(qr, qq)[0] if isinstance(qr, dict) else {}
                n = sum(len(qf.get(k) or []) for k in ("rows", "normal", "delayed"))
                counts.append(("Queue", f"/queue?q={urllib.parse.quote(text)}", n))
                n = sum(len(r.get("flagged") or []) for r in filter_upgrades(ur, qq)[0]["instances"].values()) \
                    if isinstance(ur, dict) else 0
                counts.append((UPGRADE_FIND_LABEL, f"/upgrades?q={urllib.parse.quote(text)}", n))
                n = sum(len(r.get("rows") or []) for r in filter_mismatches(mm, qq)[0]["instances"].values()) \
                    if isinstance(mm, dict) else 0
                counts.append(("Mis-scored files", f"/mismatches?q={urllib.parse.quote(text)}", n))
            titles = svc.find_titles(text) if text else None
            fix = svc.fix_items() if text else []      # R2 (S08-11): To fix's list once a search, for both uses
            others = svc.find_other_titles(text, {(t["lib"], t["item"]) for t in titles[0]} |
                                           {(t["lib"], find_name_key(t["title"])) for t in titles[0]},
                                           items=fix) if text else None
            # R17-4: a page's own name typed in the box ("queue", "to fix", "settings"): that page first
            hit = find_page_match(text)
            body = render_find(text, fix, counts, svc.libs(), titles, others, svc.audit_at(),
                               [x for x in jump_match(text) if not hit or x[1] != hit[0]], svc.find_list_unread())
            if hit:
                body = body.replace("<div class=content>", "<div class=content><p class='pans findpage'>Did you mean: "
                                    f"<a href='{_e(hit[0])}'>{_e(hit[1])} →</a></p>", 1)
            return self._send(200, body, "text/html; charset=utf-8")
        if path in ("/why-not", "/api/why-not"):
            title, season = q.get("title", ""), q.get("season", "")
            if not title.strip():
                if path == "/api/why-not":
                    return self._send(400, "title: a movie or series name\n")
                return self._send(301, "moved", extra={"Location": "/search#why-not"})
            # back from a button on its card (its msg flash): something was sent, so never the answer from before it
            fresh = q.get("fresh") == "1" or bool(q.get("msg"))
            age = 0.0
            # R2 (S08-04): the same title answered from memory for a while (Read again: &fresh=1), another lookup
            # waited for, a failure a 502 on the page too
            again = page_url("/why-not", title=title[:WHY_NOT_MAX], season=season or None)
            try:
                res, age = self.service.why_not_cached(title, season, fresh)
            except ValueError as e:
                if path == "/api/why-not":
                    return self._send(400, f"{arrtool.redact(e)}\n")
                return self._send(400, render_why_not(None, title[:WHY_NOT_MAX], None, arrtool.redact(e)),
                                  "text/html; charset=utf-8")
            except WantedDown as e:
                if path == "/api/why-not":
                    return self._send(503, f"{arrtool.redact(e)}\n")
                body = render_why_not(None, title, season, e.title_words().replace("this title", "it"))
                return self._send(503, self._why_again(body, again + "&fresh=1", "Try anyway"),
                                  "text/html; charset=utf-8")
            except BlockingIOError as e:
                if path == "/api/why-not":
                    return self._send(429, f"{arrtool.redact(e)}\n")
                return self._send(429, self._try_again(render_why_not(None, title, season, arrtool.redact(e)), q),
                                  "text/html; charset=utf-8")
            except (RuntimeError, subprocess.TimeoutExpired, json.JSONDecodeError) as e:
                why = timeout_words("Radarr/Sonarr") if isinstance(e, subprocess.TimeoutExpired) else arrtool.redact(e)
                if path == "/api/why-not":
                    return self._send(502, "timed out\n" if isinstance(e, subprocess.TimeoutExpired) else f"{why}\n")
                return self._send(502, self._try_again(render_why_not(None, title, season, why), q),
                                  "text/html; charset=utf-8")
            if path == "/api/why-not":
                return self._send(200, json.dumps(res, indent=1), "application/json")
            body = render_why_not(res, title, season, self.service.flash.get(q.get("error", ""), ""),
                                  self.service.safe_overlay_choices(), self.service.libs(),
                                  self.service.flash.get(q.get("msg", ""), ""), idle=search_idle_words(self.service.sweep))
            if age >= 1:                       # from memory: how old, and Read again
                body = body.replace("<div class=content>", "<div class=content><p class='mut wfresh'>Read "
                                    f"{int(age)} s ago · <a href='{_e(again)}&amp;fresh=1'>Read again</a></p>", 1)
            return self._send(200, body, "text/html; charset=utf-8")
        if path in ("/search", "/api/search"):
            rep = self.service.report("search")
            if path == "/api/search":
                return self._send(200, json.dumps(rep, indent=1), "application/json")
            return self._send(200, render_search(rep, self.service.safe_overlay_choices(), self.service.libs(),
                                                 self.service.flash.get(q.get("msg", ""), ""),
                                                 self.service.flash.get(q.get("error", ""), ""),
                                                 st=self.service.status(),
                                                 activity=self.service.search_activity(),
                                                 first=search_first_html(self.service.cfg),
                                                 trial=sweep_try_html(self.service),
                                                 plan=sweep_plan_view(read_json_or_none(os.path.join(
                                                     self.service.state_dir, arrtool.SWEEP_PREVIEW_FILE)))),
                              "text/html; charset=utf-8")
        if path in ("/indexers", "/api/scorecard"):
            rep = self.service.report("scorecard")
            if path == "/api/scorecard":
                return self._send(200, json.dumps(rep, indent=1), "application/json")
            return self._send(200, render_scorecard(rep, q.get("sort"), q.get("dir", "asc"),
                                                    fleet=self.service.report("fleet"), q=q.get("q", ""),
                                                    extra=render_indexer_retest(self.service.report("indexer-retest"))
                                                    + render_load_report(self.service.report("load"),
                                                                             self.service.job_brief("load-report"))),
                              "text/html; charset=utf-8")
        if path in ("/apps", "/api/fleet"):
            rep = self.service.report("fleet")
            if path == "/api/fleet":
                return self._send(200, json.dumps(rep, indent=1), "application/json")
            extra = [render_settings_changes(self.service.report("arr-settings"))]
            return self._send(200, render_fleet(
                rep, self.service.disk_space(), self.service.libs(), self.service.fix_recent(),
                self.service.flash.get(q.get("msg", ""), ""), self.service.flash.get(q.get("error", ""), ""),
                detect=self.service.report("detect"), extra=extra, cfg=self.service.cfg,
                open_lib=q.get("open"), bulk=self._apps_bulk_box(rep), view=q, recs=self._apps_recs(),
                noted=self.service.ignored),
                "text/html; charset=utf-8")
        if path == LANGUAGE_PATH:
            svc = self.service
            return self._send(200, render_language(svc.report("language"), svc.cfg, svc.ignored, svc.libs(), q),
                              "text/html; charset=utf-8")
        if path in ("/wanted", "/api/wanted"):
            return self._wanted_page(q, path == "/api/wanted")
        if path == "/queue/strikes":
            return self._send(200, render_queue_strikes(self.service.report("queue"), self.service.queue_apply_hold(),
                                                        self.service.libs(), bad=self.service.queue_report_bad()),
                              "text/html; charset=utf-8")
        if path in ("/queue", "/upgrades", "/api/queue", "/api/upgrades", "/api/trash",
                    "/api/import-check"):
            kind = path.rsplit("/", 1)[1]
            rep = self.service.report(kind)
            if path.startswith("/api/"):
                return self._send(200, json.dumps(rep, indent=1), "application/json")
            # R04-5 / R19-08: a library picked by the cookie, not the address, says so at the top
            rem = remembered_lib_html("/" + kind, getattr(self, "_lib_remembered", None) or "")
            if kind == "queue":
                rep, bar = filter_queue(rep, q) if isinstance(rep, dict) else (rep, "")
                bar = rem + bar
                # each library with its address in the arr (the Apps check's), for a row's Open in Radarr ↗
                ui_ = self.service.arr_links()
                libs_ = {n: dict(v, ui=(ui_.get(n) or {}).get("ui") or "") for n, v in self.service.libs().items()}
                good_, bl_, rg_ = filter_queue_reports(self.service.report("blocklist"), self.service.report("regret"), q)
                hold_, filt_ = self.service.queue_apply_hold(), queue_filter_on(q)
                # a filter that leaves a report out leaves its "no report yet" line out too
                gone_ = filt_ and bool(q.get("q") or q.get("kind") or q.get("proto"))
                body = render_queue(rep, hold_, self.service.queue_clean_command(), bar,
                                    self.service.import_as_command, libs_,
                                    self.service.flash.get(q.get("msg", ""), ""),
                                    self.service.flash.get(q.get("error", ""), ""), q,
                                    self.service.queue_marks((rep or {}).get("at") if isinstance(rep, dict) else None),
                                    good_, self.service.client_setup(),
                                    self.service.queue_bulk_off(), self.service.private_trackers_note(),
                                    cap=self.service.upload_cap_open(),
                                    extra=render_strike_recent(rep, hold_, filt_)
                                    + ("" if gone_ else queue_reports_fold(render_blocklist_report(
                                        bl_, self.service.job_brief("blocklist-report"))
                                       + render_removal_regret(rg_, self.service.job_brief("removal-regret"),
                                                               removing=hold_ is None))),
                                    recheck=self.service.recheck_clients(), sched=self.service.queue_check_times(),
                                    bad=self.service.queue_report_bad())
            elif kind == "upgrades" and found_list_wanted(q, self.service.libs()):
                body = render_found_list(self.service.state_dir, q, self.service.libs(), rep, self.service.clock(), rem)
            else:
                rep, bar = filter_upgrades(rep, q) if isinstance(rep, dict) else (rep, "")
                bar = rem + bar
                body = render_upgrades(rep, bar, self.service.safe_overlay_choices(), self.service.libs(),
                                       self.service.flash.get(q.get("msg", ""), ""),
                                       self.service.flash.get(q.get("error", ""), ""), q, self.service.clock(),
                                       skipped=self.service.sweep_skipped_keys(),
                                       loops=upgrades_loops_tally(self.service, q),
                                       beside=self.service.safe_space_beside(lib=q.get("lib") if q.get("lib") in
                                                                              self.service.libs() else None))
            return self._send(200, body, "text/html; charset=utf-8")
        if path == "/explain" and q.get("sandbox") == "1":
            libs = sorted((self.service.cfg.get("instances") or {}))
            inst, titles, rx = q.get("instance", "") or None, q.get("titles", ""), q.get("regex", "")
            arr = q.get("arr") == "1"
            if not titles.strip():
                return self._send(200, render_sandbox(None, "", rx, inst, libs, arr), "text/html; charset=utf-8")
            code, res, batch, err = 200, None, None, ""
            try:
                res = self.service.sandbox(titles.splitlines(), inst, rx)
            except ValueError as e:
                code, err = 400, arrtool.redact(e)
            except BlockingIOError as e:
                code, err = 429, arrtool.redact(e)
            except arrtool.Abort as e:
                code, err = 500, config_refusal_words(arrtool.redact(e), "load")
            if res is not None and arr:
                try:
                    batch = self.service.explain_batch(titles.splitlines(), inst, False)
                except (ValueError, BlockingIOError) as e:
                    err = arrtool.redact(e)
                except subprocess.TimeoutExpired:
                    err = "Radarr/Sonarr: timed out (try fewer names)"
                except (RuntimeError, json.JSONDecodeError, IndexError) as e:
                    err = "Radarr/Sonarr: " + SECRET_RX.sub("[redacted]", arrtool.redact(e))
            return self._send(code, render_sandbox(res, titles, rx, inst, libs, arr, err, batch),
                              "text/html; charset=utf-8")
        if path == "/explain" and q.get("titles"):
            libs = sorted((self.service.cfg.get("instances") or {}))
            inst = q.get("instance", "") or None
            off = q.get("offline") == "1"
            try:
                b = self.service.explain_batch(q["titles"].splitlines(), inst, off, wait=LOOKUP_WAIT)
            except (ValueError, BlockingIOError) as e:       # the form again, with the names and what's wrong
                body = render_explain(None, "", inst if inst in libs else None, libs, arrtool.redact(e),
                                      titles=q["titles"][:20000], offline=off)
                return self._send(400 if isinstance(e, ValueError) else 429,
                                  body if isinstance(e, ValueError) else self._try_again(body, q),
                                  "text/html; charset=utf-8")
            except subprocess.TimeoutExpired:
                return self._send(200, render_explain(None, "", inst, libs, "timed out: try fewer names, or tick "
                                                      "\"this tool's formats only\"", titles=q["titles"],
                                                      offline=off), "text/html; charset=utf-8")
            except (RuntimeError, json.JSONDecodeError, IndexError) as e:
                return self._send(200, render_explain(None, "", inst, libs, arrtool.redact(e), titles=q["titles"], offline=off),
                                  "text/html; charset=utf-8")
            return self._send(200, render_explain(None, "", inst, libs, batch=b, titles=q["titles"], offline=off,
                                                  dev=q.get("dev") == "1",
                                                  back=explain_back(self.headers.get("Referer"),
                                                                    self.headers.get("Host"), q.get("from"))),
                              "text/html; charset=utf-8")
        if path in ("/explain", "/api/explain"):
            libs = sorted((self.service.cfg.get("instances") or {}))
            title, inst = q.get("title", ""), q.get("instance", "") or None
            app = q.get("app") if q.get("app") in ("radarr", "sonarr") and not inst else None
            if not title and path == "/explain":
                return self._send(200, render_explain(None, "", None, libs), "text/html; charset=utf-8")
            try:
                # R15-6: the same release in the same library is answered from memory until the formats change
                res = self.service.explain_cached(title, inst, app, q.get("fresh") == "1")
            except (ValueError, BlockingIOError) as e:
                code = 400 if isinstance(e, ValueError) else 429
                if path == "/api/explain":
                    return self._send(code, arrtool.redact(e))
                body = render_explain(None, title[:300], inst if inst in libs else None, libs, arrtool.redact(e))
                return self._send(code, body if code == 400 else self._try_again(body, q), "text/html; charset=utf-8")
            except (RuntimeError, subprocess.TimeoutExpired, json.JSONDecodeError, IndexError) as e:
                # TimeoutExpired's text is the whole command line: say "timed out" instead
                why = (timeout_words("Radarr/Sonarr") if isinstance(e, subprocess.TimeoutExpired)
                       else SECRET_RX.sub("[redacted]", arrtool.redact(e)))
                if path == "/api/explain":
                    return self._send(502, "timed out" if isinstance(e, subprocess.TimeoutExpired) else why)
                # the arr couldn't answer: this tool's own formats still say how the name scores (no arr call)
                b = None
                try:
                    b = self.service.explain_batch([title], inst, True, app)
                except (ValueError, BlockingIOError, RuntimeError, subprocess.TimeoutExpired, json.JSONDecodeError,
                        IndexError):
                    pass
                return self._send(200, render_explain(None, title, inst, libs, why, batch=b, fallback=bool(b),
                                                      app=app), "text/html; charset=utf-8")
            if path == "/api/explain":
                return self._send(200, json.dumps(res, indent=1), "application/json")
            return self._send(200, render_explain(res, title, inst, libs, app=app,
                                                  staged=self.service.pending_edits(),
                                                  back=explain_back(self.headers.get("Referer"),
                                                                    self.headers.get("Host"), q.get("from"))),
                              "text/html; charset=utf-8")
        if path in ("/storage/export", "/mismatches/export", "/fix/export", "/upgrades/export"):
            return self._export(path, q)
        if path == STORAGE_COPY_PATH:
            return storage_copy_get(self, q, role)      # service_parts/09_storage_copies.py
        if path in ("/mismatches", "/api/mismatches"):
            mm = self.service.mismatches()
            if path == "/api/mismatches":
                return self._send(200, json.dumps(mm, indent=1), "application/json")
            full = mm
            libs_ = self.service.libs()
            q.pop("_rem", None)
            if getattr(self, "_lib_remembered", None) and q.get("lib") == self._lib_remembered:
                q["_rem"] = "1"          # library-13: the shared notice says "(your last pick)"
            mm, bar = filter_mismatches(mm, q, libs_) if isinstance(mm, dict) else (mm, "")
            ap = self.service.apply_result if isinstance(self.service.apply_result, dict) else {}
            lib_ = q.get("lib") if FIX_LIB_RX.match(str(q.get("lib") or "")) else None
            return self._send(200, render_mismatches(mm, self.service.mismatch_commands,
                                                     self.service.report("import-check"), bar, q, libs_,
                                                     self.service.flash.get(q.get("msg", ""), ""),
                                                     self.service.flash.get(q.get("error", ""), ""),
                                                     applied_at=ap.get("at") if ap.get("rc") == 0 else None,
                                                     full=full, first=self.service.first_day(),
                                                     tally=self.service.fix_area_tally(("import", "language"), lib_),
                                                     holds=self.service.search_holds()),
                              "text/html; charset=utf-8")
        if path == "/title":
            return self._title_page(q)
        if path == ORGANIZE_PATH:
            # 1.1.2 (the owner's decision 1 of 2026-12-21): Organize is retired; the Ladder is the rank editor. An old
            # link or bookmark lands there, its library (a checked name), its open rank and its result kept
            return self._send(303, "moved to the Ladder", extra={"Location": organize_to_ladder(q)})
        if path == LADDER_PATH:
            return ladder_get(self, q)      # service_parts/24_ladder_editor.py
        if path == STYLES_PATH:
            svc = self.service
            try:
                v = svc.styles_view(q.get("lib") or None, q.get("style") or None, str(q.get("q") or "")[:100],
                                    q.get("src") or "", q.get("mostly") or "", q.get("sort") or "",
                                    _int(q.get("page")) or 1, hide_staged=q.get("staged") == "hide", look=q.get("look") == "1")
            except (arrtool.Abort, OSError, ValueError, KeyError, TypeError) as e:
                return self._send(200, page("Titles by style", f"<section class=warn><p>Can't list the titles: "
                                            f"{_e(arrtool.redact(e))}</p></section>", current=STYLES_PATH),
                                  "text/html; charset=utf-8")
            if v.get("library") is None:
                v = dict(v, packs=pack_ladders(svc))
            return self._send(200, render_styles(v, svc.flash.get(q.get("msg", ""), ""),
                                                 svc.flash.get(q.get("error", ""), ""),
                                                 select_all=q.get("select_all") == "1",
                                                 hide_staged=q.get("staged") == "hide"),
                              "text/html; charset=utf-8")
        if path == PREFS_PATH:
            svc = self.service
            try:
                v = svc.preferences_view(q.get("lib") or None)
            except (arrtool.Abort, OSError, ValueError, KeyError, TypeError) as e:
                return self._send(200, page("Styles", f"<section class=warn><p>Can't read the library's lists: "
                                            f"{_e(arrtool.redact(e))}</p></section>", current=PREFS_PATH),
                                  "text/html; charset=utf-8")
            if v.get("library"):
                # 1.1.2 (R05-03): where upgrades stop today and after the next Apply, per profile (Organize's lines)
                try:
                    m_ = svc.load_model()
                    b_ = arrtool.Builder(m_, v["library"])
                    fl_ = svc.report("fleet")
                    v = dict(v, cutoffs=organizer_cutoffs(fl_, v["library"], b_.cfg, b_.build(), b_.d, before_apply=bool(
                        svc.read_before_apply((fl_ or {}).get("at")))))
                except (arrtool.Abort, OSError, ValueError, KeyError, TypeError):
                    pass                         # the plan's one number, as before
                try:
                    v = dict(v, ladder=svc.tier_ladder(v["library"]))     # what each copy changes, from Ranks (1.1.5)
                except (arrtool.Abort, OSError, ValueError, KeyError, TypeError):
                    pass
            else:
                v = dict(v, packs=pack_ladders(svc))
            v = dict(v, asked_note=no_ladder_words((svc.cfg or {}).get("instances"), q.get("lib"), v.get("library")))
            return self._send(200, render_preferences(v, svc.flash.get(q.get("msg", ""), ""),
                                                      svc.flash.get(q.get("error", ""), "")),
                              "text/html; charset=utf-8")
        if path == "/profiles/lidarr":
            return self._send(200, render_lidarr_page(self.service.report("lidarr"),
                                                      self.service.job_brief("lidarr-report"),
                                                      _wiz_static(self.service.cfg)),
                              "text/html; charset=utf-8")
        if path == "/templates" and q.get("show") in ("formats", "sizes"):
            return self._send(200, self.service.trash_templates_page(q), "text/html; charset=utf-8")
        if path in ("/templates", "/api/templates"):
            rep = self.service.report("templates")
            if path == "/api/templates":
                return self._send(200, json.dumps(clean_templates(rep), indent=1), "application/json")
            return self._send(200, render_templates(rep, self.service.profiles_page(), q,
                                                    self.service.flash.get(q.get("msg", ""), ""),
                                                    self.service.flash.get(q.get("error", ""), ""),
                                                    insts=(self.service.cfg or {}).get("instances")),
                              "text/html; charset=utf-8")
        if path in ("/profiles", "/api/profiles"):
            d = self.service.profiles_page()
            if path == "/api/profiles":
                return self._send(200, json.dumps(d, indent=1), "application/json")
            # 1.1.0 (22A): which library's quality size form starts filled in; compared with library names only
            d = dict(d, suggest_size=str(q.get("suggest_size") or "")[:120])
            # 1.1.2 (F1-01): one library at a time; compared with library names only (profiles_pick)
            d["lib"] = str(q.get("lib") or "")[:120]
            d["flash_at"] = q.get("at") if q.get("at") in ("cmp", "th", "form") else ""     # a Stage's result, in its card
            if d["flash_at"] == "form":          # 1.1.3 (RANKS-4): the refused form's fields, kept with its message
                d["form"] = getattr(self.service.flash.get(q.get("error", "")), "form", None)
            return self._send(200, render_profiles(d, self.service.flash.get(q.get("msg", ""), ""),
                                                   self.service.flash.get(q.get("error", ""), "")),
                              "text/html; charset=utf-8")
        if path == "/fix/review":
            svc = self.service
            area = q.get("area")
            if area not in FIX_AREAS and area not in FIX_REVIEW_TABS:
                return self._send(400, "area: one of the To fix areas, or all, allsuggestions, allstorage")
            i = _int(q["i"]) if re.match(r"^\d{1,5}\Z", q.get("i") or "") else None if q.get("i") is None else 0
            return self._send(200, render_fix_review(self._fix_rows(), area, i, svc.safe_overlay_choices(),
                                                     svc.arr_links(), svc.libs(), svc.flash.get(q.get("msg", ""), ""),
                                                     svc.flash.get(q.get("error", ""), ""), q.get("done") == "1",
                                                     *(q[k] if re.match(r"^[0-9a-f]{12}\Z", q.get(k) or "") else ""
                                                       for k in ("after", "before", "did", "row")), svc.commands_sent(),
                                                     svc.review_seen()),
                              "text/html; charset=utf-8")
        if path == "/what-if" and q.get("back") == LADDER_BACK:      # F10-6 (1.3.0): the Ladder's form, its own library list
            q = dict(q, lib=q.get("library", ""))
        if path == "/what-if" and q.get("group") and not q.get("tier"):    # a Rank ladder chip: the form, filled in
            g_ = q["group"].strip()[:40]
            why = self.service.whatif_refusal(g_)
            if why:
                # no rank would be shown for this group (a pattern entry, or the only group in its rank): said at
                # once, with the empty form for another group, not after Show
                return self._send(200, page("What if", f"<p class=warn>Can't show this: {_e(why)}.</p>" + whatif_form(
                    rank_order(self.service.whatif_tiers()), by_lib=self.service.whatif_by_lib())), "text/html; charset=utf-8")
            lib_ = q.get("lib", "") if q.get("lib", "") in self.service.whatif_libs() else ""
            now = self.service.whatif_now(g_, lib_ or None, staged=True)
            where = (f"<p>{_e(g_)} is now in: <b>{_e(whatif_now_words(now))}</b>{_e(' in ' + lib_ if lib_ else '')}. Pick another rank to see which "
                     "files would score up or down, before staging anything.</p>" if now else
                     "<p class=mut>Pick a rank for this group to see which files would score up or down, before "
                     "staging anything.</p>")
            # ranks-12 (1.1.2): the likely moves at once, each a GET link that answers it (nothing to press first)
            where += whatif_choices_html(g_, now, rank_order(self.service.whatif_tiers()), lib_)
            return self._send(200, page("What if", where + whatif_form(rank_order(self.service.whatif_tiers()), g_, now=now,
                                                                      by_lib=self.service.whatif_by_lib(), lib=lib_,
                                                                      libs=self.service.whatif_libs())),
                              "text/html; charset=utf-8")
        if path in ("/what-if", "/api/what-if"):
            group, tier = q.get("group", "").strip(), q.get("tier", "").strip().lower()
            lib_, libs_ = q.get("lib", "").strip(), self.service.whatif_libs()
            if path == "/what-if" and not group and not tier:       # the sidebar link: the form, nothing asked yet
                return self._send(200, page("What if", WHATIF_INTRO + whatif_form(
                    rank_order(self.service.whatif_tiers()), by_lib=self.service.whatif_by_lib(),
                    lib=lib_ if lib_ in libs_ else "", libs=libs_)),
                    "text/html; charset=utf-8")
            who = None
            if path == "/api/what-if":
                # decision 10 (1.1.0): one running per login session and about 30 a minute; past it a 429
                who = self._confirm_session()
                if not self.service.whatif_limit.enter(who):
                    return self._send(429, json.dumps({"ok": False, "busy": True, "error": WHATIF_BUSY}),
                                      "application/json", extra={"Retry-After": "2"})
            try:
                r = self.service.what_if(group, tier, lib_ or None)
            except ValueError as e:
                if path == "/what-if":            # the form again, with what was typed and what's wrong with it
                    return self._send(400, page("What if", flash_html(err=f"Can't show this: {arrtool.redact(e)}.") +
                                                whatif_form(rank_order(self.service.whatif_tiers()), group[:40], tier[:20],
                                                            by_lib=self.service.whatif_by_lib(),
                                                            lib=lib_ if lib_ in libs_ else "", libs=libs_)),
                                      "text/html; charset=utf-8")
                return self._send(400, arrtool.redact(e))
            except arrtool.Abort as e:
                return self._send(500, config_refusal_words(arrtool.redact(e), "file"))
            except RuntimeError as e:             # 1.1.3: its arrtool run failed, or no turn came up for it
                if path == "/api/what-if":
                    if isinstance(e, WhatIfBusy):
                        return self._send(429, json.dumps({"ok": False, "busy": True, "error": WHATIF_BUSY}),
                                          "application/json", extra={"Retry-After": "2"})
                    return self._send(502, arrtool.redact(e))
                return self._send(503 if isinstance(e, WhatIfBusy) else 502, page("What if", flash_html(
                    err=f"Can't show this now: {arrtool.redact(e)}.") + whatif_form(
                        rank_order(self.service.whatif_tiers()), group[:40], tier[:20],
                        by_lib=self.service.whatif_by_lib(), lib=lib_ if lib_ in libs_ else "", libs=libs_)),
                    "text/html; charset=utf-8")
            finally:
                if who:
                    self.service.whatif_limit.leave(who)
            if path == "/api/what-if":
                return self._send(200, json.dumps(r, indent=1), "application/json")
            return self._send(200, render_whatif(r, rank_order(self.service.whatif_tiers()), group, tier,
                                                 now=self.service.whatif_now(group, lib_ or None, staged=True),
                                                 by_lib=self.service.whatif_by_lib(), lib=lib_, libs=libs_,
                                                 sw=(self.service.cfg or {}).get("sweep")),
                              "text/html; charset=utf-8")
        if path == "/api/stop-sweep":
            return self._send(405, "use POST", extra={"Allow": "POST"})
        if path == ACT_WAIT_PATH:
            if self._viewer:
                return self._send(403, "viewer login: this login can only look, not change anything\n")
            return self._act_wait_page(urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query))
        home = post_only_home(path)
        if home:                                 # 1.1.3 (RANKS-7): Back after a confirm: the page its form is on
            return self._send(303, "see the page", extra={"Location": home})
        return self._send(404, "not found")

    def _wanted_page(self, q, api=False):
        """GET /wanted?lib=&page=: one library's Wanted lists and calendar (a read-only arrtool subprocess, cached);
        no library: every library at once from what was read last (one background read gets anything older again)"""
        svc = self.service
        libs = svc.wanted_libs()
        lib = q.get("lib") if q.get("lib") in libs else None
        tab = q.get("tab") if q.get("tab") in WANTED_TABS else None
        sort = q.get("sort") if q.get("sort") in arrtool.WANTED_SORTS else "newest"
        p = _int(q.get("page", 1)) if re.match(r"^[1-9]\d{0,3}\Z", q.get("page", "1") or "1") else 1
        if tab in ("calendar", "gaps"):
            p = 1
        d, err, every = None, "", None
        if api and not lib:
            # the JSON is one library's: say which names there are, never a 502 with an empty error
            return self._send(400, json.dumps({"error": "lib: one of " + (", ".join(libs) or "(no Radarr or Sonarr "
                                                                                       "library in the config)")},
                                              indent=1), "application/json")
        # no library named: one library opens itself; with more, every library together (the sidebar's link
        # carries the last one opened, so coming back lands where the owner was)
        if not lib and not api and len(libs) == 1:
            lib = libs[0]
        if lib and not api:
            svc.wanted_last = lib
        elif not api and q.get("all") == "1":
            svc.wanted_last = None
        fresh = q.get("fresh") == "1"
        if fresh:
            svc.wanted_forget(lib)             # Read again: the next read goes to the arr (a read; nothing changes)
        elif not lib and q.get("check") in libs:
            # R2 (S08-08): Check again for one library on the all-libraries view reads it now and stays on every library
            svc.wanted_check(q["check"])
        if (q.get("all") == "1" or not q.get("lib")) and not lib and not api and len(libs) > 1:
            # every library: page 1 of each from the last read, at once (the order is sorted here, never a read)
            every = svc.wanted_every(fresh)
        if lib:
            try:
                d = svc.wanted(lib, p, sort, fresh)    # after Check again (fresh) it reads even a library Apps found down
                if tab == "gaps" and isinstance(d, dict) and d.get("app") == "radarr":
                    try:
                        g = svc.wanted_gaps(lib, fresh)
                        d = dict(d, collections=g.get("collections"), collections_total=g.get("collections_total"),
                                 errors=_strs(d.get("errors")) + _strs(g.get("errors")), gaps_at=g.get("at"))
                    except (ValueError, BlockingIOError, RuntimeError, subprocess.TimeoutExpired,
                            json.JSONDecodeError) as e:
                        g = svc.wanted_gaps_last(lib) or {}      # the last good list stays, with its age
                        d = dict(d, collections=g.get("collections"), collections_total=g.get("collections_total"),
                                 gaps_at=g.get("at"), errors=_strs(d.get("errors")) + ["collections: " + (
                                     timeout_words(lib) if isinstance(e, subprocess.TimeoutExpired) else arrtool.redact(e))])
                elif isinstance(d, dict) and d.get("app") == "radarr":
                    g = svc.wanted_gaps_cached(lib)
                    if g:                      # read before: its count on the tab, without reading again
                        d = dict(d, collections=g.get("collections"), collections_total=g.get("collections_total"))
            except WantedDown as e:
                err = e
            except (ValueError, BlockingIOError, RuntimeError, subprocess.TimeoutExpired, json.JSONDecodeError) as e:
                err = timeout_words(lib) if isinstance(e, subprocess.TimeoutExpired) else arrtool.redact(e)
                d = svc.wanted_last_good(lib, p, sort, err)           # Check again failed: the last good read, saying so
                err = "" if d else err
        if api:
            return self._send(200 if d else 502, json.dumps(d if d else {"error": str(err) or "no answer"}, indent=1),
                              "application/json")
        find, found = filter_q(q.get("q")) if lib and tab not in ("calendar", "gaps") else "", None
        if find:
            try:
                found = svc.wanted_whole(lib, tab or "missing")
            except WantedDown as e:
                found = wanted_down_html(e, page_url("/wanted", lib=lib, tab=tab, q=find, fresh=1))
            except (ValueError, BlockingIOError, RuntimeError, subprocess.TimeoutExpired, json.JSONDecodeError) as e:
                found = timeout_words(lib) if isinstance(e, subprocess.TimeoutExpired) else arrtool.redact(e)
        return self._send(200, render_wanted(d, lib, libs, svc.libs(), svc.flash.get(q.get("msg", ""), ""),
                                             err or svc.flash.get(q.get("error", ""), ""), tab, every, sort,
                                             svc.wanted_unlisted(),
                                             {n: a.get("ui") for n, a in svc.arr_links().items()},
                                             wanted_queued(svc.report("queue")), find, found),
                          "text/html; charset=utf-8")

    def _why_again(self, body, href, label):
        """a Why not refused before any read (R2, S08-04): one link in its message (Try anyway reads it now)"""
        link = f"<p><a class='btn nav' href='{_e(href)}'>{_e(label)}</a> <a class=btn href='/apps#unreachable'>Apps →</a></p>"
        i = body.find("id=msg role=alert")
        j = body.find("</section>", i) if i >= 0 else -1
        return body[:j] + link + body[j:] if j >= 0 else body

    def _try_again(self, body, q):
        """a page refused because another lookup was running: a Try again link (the same GET) in its message"""
        href = urllib.parse.urlparse(self.path).path + "?" + urllib.parse.urlencode(
            [(k, v) for k, v in q.items() if k not in ("fresh",)])
        link = f"<p><a class='btn nav' href='{_e(href)}'>Try again</a></p>"
        i = body.find("id=msg role=alert")
        j = body.find("</section>", i) if i >= 0 else -1
        return body[:j] + link + body[j:] if j >= 0 else body

    def _title_page(self, q):
        """GET /title?lib=&id=: one movie or series (title-info, a read-only subprocess, one lookup at a time, its
        answer reused for TITLE_TTL seconds; &fresh=1 reads it again); &why=1 adds Why not for it; &season=N opens
        that season. Never a write: its buttons post to /act and the staging endpoints as everywhere else"""
        svc = self.service
        lib, item, why = q.get("lib", ""), q.get("id", ""), q.get("why") == "1"
        # back from a button on this page (its flash): read the title again, never the answer from before it. R2
        # (S08-07): only after something was sent (msg); an error flash sent nothing, so the answer still holds
        fresh = q.get("fresh") == "1" or bool(q.get("msg"))
        season = int(q["season"]) if re.match(r"^\d{1,4}\Z", q.get("season", "") or "") else None
        note, err = svc.flash.get(q.get("msg", ""), ""), svc.flash.get(q.get("error", ""), "")
        came = title_back(q.get("from"), self.headers.get("Referer"), self.headers.get("Host"), q.get("row"))
        # a button on this page comes back with the same way back and Why not (title_from_q checks each part)
        if came:
            came = (came[0], came[1], title_from_q(q.get("from") or title_from_referer(came[0]), q.get("row"), why))
        ok_id = bool(re.match(r"^[1-9]\d{0,8}\Z", str(item or ""))) and lib in svc.libs()
        again = (title_href(lib, int(item)) + (came[2] if came and len(came) > 2 else "&why=1" if why else "")
                 + (f"&season={season}" if season is not None else "")) if ok_id else ""

        def fail(code, msg, links="", again_in=0):
            bk = f"<a class=btn href='{_e(came[0])}'>Back to {_e(came[1])}</a> " if came else ""
            body = msg if isinstance(msg, Html) else error_fix_html(msg, lib=lib if lib in svc.libs() else None)
            return self._send(code, page("Title", f"<section class=warn><h2>Can't show this title</h2><div class=errbox>"
                                                  f"{body}</div>"
                                                  f"{'<p>This page tries again by itself.</p>' if again_in else ''}"
                                                  f"<p>{links}{bk}<a class=btn href='/find'>Find a title →</a></p></section>",
                                         refresh=again_in, script=not again_in),
                              "text/html; charset=utf-8")
        if not re.match(r"^[1-9]\d{0,8}\Z", str(item or "")) or not lib:
            return fail(400, "This link doesn't say which title to show (it needs a library and a title number). "
                             "Find the title by name instead.")
        age = 0.0
        try:
            res, age = svc.title_lookup(lib, item, why, fresh)
            self._app_reads = res.get("reads") if age == 0.0 else None      # read for this page: for _log_slow
        except ValueError as e:
            return fail(400, arrtool.redact(e))
        except WantedDown as e:
            # R20-05: the last Apps check couldn't reach the library: said at once, not after a 6 s wait
            return fail(503, Html(f"<span class=errp>{_e(e.title_words())}</span>"),
                        f"<a class='btn nav' href='/apps#unreachable'>Check apps again →</a> "
                        f"<a class=btn href='{_e(again)}&amp;fresh=1'>Try anyway</a> ")
        except BlockingIOError as e:
            # R15-5: another lookup held the one slot past the wait: why, and the same address again. 1.3.0 (P3-2): by
            # itself too, as the Working… page does (a plain reload, so without the script; Stop auto-refresh ends it)
            return fail(429, arrtool.redact(e), f"<a class='btn nav' href='{_e(again)}'>Try again</a> ",
                        again_in=0 if q.get("norefresh") == "1" else TITLE_BUSY_AGAIN)
        except (RuntimeError, subprocess.TimeoutExpired, json.JSONDecodeError) as e:
            if why and not isinstance(e, BlockingIOError):         # the page without Why not, and why it failed
                try:
                    res, age = svc.title_lookup(lib, item, False)
                except (ValueError, BlockingIOError, RuntimeError, subprocess.TimeoutExpired,
                        json.JSONDecodeError):
                    res = None
                if res is not None:
                    return self._send(200, render_title(
                        res, svc.title_context(lib, res["id"], res.get("title"), res.get("year"), res.get("app"),
                                                          {k: res.get(k) for k in ("tmdbId", "tvdbId")}), svc.title_links(lib, res),
                        svc.libs(), svc.safe_overlay_choices(), None,
                        "Why not: " + said_mid(timeout_words(lib) if isinstance(e, subprocess.TimeoutExpired)
                                               else arrtool.redact(e)),
                        note, err, came, read_age=age, season=season), "text/html; charset=utf-8")
            why_ = timeout_words(lib) if isinstance(e, subprocess.TimeoutExpired) else arrtool.redact(e)
            if re.search(r"\bno (movie|series) with id \d{1,9}\b", str(why_)):
                # R01-9: the arr answered and has no such title: 404, never "check the URL Base"
                svc.title_gone(lib, item)
                return fail(404, why_, f"<a class='btn nav' href='{_e(page_url('/find', q=''))}'>Find it by name →</a> ")
            return fail(502, why_, f"<a class=btn href='{_e(again)}&amp;fresh=1'>Try again</a> ")
        svc.title_gone(lib, item, False)
        return self._send(200, render_title(res, svc.title_context(lib, res["id"], res.get("title"), res.get("year"), res.get("app"),
                                                          {k: res.get(k) for k in ("tmdbId", "tvdbId")}),
                                            svc.title_links(lib, res), svc.libs(), svc.safe_overlay_choices(),
                                            res.get("why_not") if why else None, "", note, err, came,
                                            read_age=age, season=season),
                          "text/html; charset=utf-8")

    def _export(self, path, q):
        """a table's rows as a download: Space hogs, Mismatches or To fix, with the page's filters"""
        fmt = q.get("fmt") if q.get("fmt") in EXPORT_FORMATS else "csv"
        if path == "/storage/export":
            sf = self.service.storage_page("hogs").get("files")
            rows = storage_hog_rows(sf["files"], q, self.service.libs())[0] if sf else []
            name, cols = "space-hogs", HOG_EXPORT_COLS
        elif path == "/mismatches/export":
            mm = self.service.mismatches()
            rows = mismatch_export_rows(filter_mismatches(mm, q)[0] if isinstance(mm, dict) else {})
            name, cols = "mismatches", MISMATCH_EXPORT_COLS
        elif path == "/upgrades/export":
            rep = clean_report("upgrades", self.service.report("upgrades"))
            rows = upgrade_export_rows(upgrade_title_rows(rep, q, self.service.clock())[0], rep) if rep else []
            name, cols = "upgrades", UPGRADE_EXPORT_COLS
        else:
            items = self._fix_rows()
            lib = (q.get("lib") or [""])[0] if isinstance(q.get("lib"), list) else (q.get("lib") or "")
            if lib and lib in self.service.libs():
                items = [i for i in items if fix_lib_match(i, lib)]
            items = row_filter(items, filter_q(q.get("q")), FIX_Q_FIELDS)
            rows = fix_export_rows(items, q.get("tab") if q.get("tab") in FIX_TABS or q.get("tab") == FIX_NEW_TAB
                                   else None, q.get("area") if q.get("area") in FIX_AREAS else None)
            name, cols = "to-fix", FIX_EXPORT_COLS
        body, ctype = export_body(rows, cols, fmt)
        return self._send(200, body, ctype, extra={
            "Content-Disposition": f'attachment; filename="optimizearr-{name}.{fmt}"'})

    def do_HEAD(self):
        if not self._host_ok() or not self._unbase():     # the host first: a wrong one never learns url_base
            return None
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
        path = urllib.parse.urlparse(self.path).path
        if q.get("title") or q.get("titles") or q.get("group") or q.get("regex") or q.get("a") or q.get("id") or \
                (path in ("/wanted", "/api/wanted") and q.get("lib")):
            self._locked = self._lock()                                   # as _unbase
            return self._send(405, "use GET", extra={"Allow": "GET"})     # don't run explain / what-if for a HEAD
        return self._get_safe()

    def _dialog_on(self):
        """the confirm dialog for this page: service.confirm_dialog on, and the browser sent Fetch Metadata (it does
        only to a secure origin: HTTPS or localhost), so _press_gate can tell its confirm was a person's press. The
        script checks window.isSecureContext too. Never in report mode (the config check refuses that too): only
        fetch_metadata_gate enforce refuses a confirm that script on the page pressed in the frame"""
        try:
            on = self.service.svc.get("confirm_dialog") is True and \
                self.service.svc.get("fetch_metadata_gate") == "enforce"
        except AttributeError:
            return False
        return on and any(self.headers.get(h) is not None for h in FETCH_META_HEADERS)

    def _framed_confirm(self):
        """this request is the dialog's own iframe asking for a confirm (Sec-Fetch-Dest iframe from this page)"""
        return (self._dialog_on() and self.headers.get("Sec-Fetch-Dest") == "iframe" and
                self.headers.get("Sec-Fetch-Site") == "same-origin")

    def _script(self):
        """the page script sent this request (its header; _script_gate let it through only on a JS_POSTS route), so
        it gets a JSON answer, not a redirect"""
        return self.headers.get(SCRIPT_HEADER) == "1"

    def _js_reply(self, ok, message, code=None, **more):
        """the JSON a script's in-place button gets: {"ok", "message" or "error", ...} (redacted words, no HTML)"""
        out = {"ok": bool(ok), "message" if ok else "error": arrtool.redact(str(message or ""))}
        out.update(more)
        return self._send(code or (200 if ok else 400), json.dumps(out), "application/json")

    def _script_shape_gate(self, path):
        """after the login: a script's request to a JS_POSTS route must fit that route's in-place shape
        (script_form_refusal), else 403 with nothing done. Reads the form ahead (at most SCRIPT_FORM_MAX bytes); its
        handler reads the same bytes. True when it has answered the request"""
        if not self._script() or path not in JS_POSTS:
            return False
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        why = ""
        if self.headers.get("Transfer-Encoding") or n < 0 or n > SCRIPT_FORM_MAX_FOR.get(path, SCRIPT_FORM_MAX):
            why = "the form is too large or has no length"
        else:
            try:
                if self._body_peek is None:
                    self._body_peek = self._read_body(n) if n else b""
                got = urllib.parse.parse_qsl(self._body_peek.decode("utf-8", "replace"), keep_blank_values=True)
                f = dict(got)
                if len(f) != len(got) and path not in SCRIPT_REPEATS_OK:
                    why = "a field came more than once"      # two titles, two rows: one press is one of them
            except ValueError:
                f, why = {}, "the form came too slowly"
            why = why or script_form_refusal(path, f)
        if not why:
            return False
        try:
            self.service.log("service").write(f"page script: a POST to {arrtool.redact(path)} was refused ({why})\n")
        except Exception:
            pass
        self.close_connection = True
        self._js_reply(False, f"Press this button with the page reloaded: {why}. Nothing was done.", 403)
        return True

    def _script_gate(self, path):
        """page script may POST only to JS_POSTS: a request script_sent says script sent is refused (403, in every
        fetch_metadata_gate mode) on any other route, and on a JS_POSTS route unless it carries SCRIPT_HEADER (so a
        request from another site needs the preflight this page never answers). No page script sends anything else
        today, so nothing a person does is refused. A script that tries to confirm is refused in _press_gate.
        True when it has answered the request"""
        why = script_sent(self.headers)
        if not why or (path in JS_POSTS and self.headers.get(SCRIPT_HEADER) == "1"):
            return False
        try:
            self.service.log("service").write(f"page script: a POST to {arrtool.redact(path)} was refused ({why}): "
                                              "script may post only to JS_POSTS\n")
        except Exception:
            pass
        self.close_connection = True           # its body is unread
        self._send(403, "refused: this button has to be pressed on the page itself (a script sent it). Reload the "
                        "page and press it again.\n")
        return True

    def _recheck_post(self):
        """Broken now's Check again (1.1.2, 72): one read-only connection test of the client a failed writer job
        couldn't reach (Service.problem_recheck), then back to the page it was pressed on with the answer"""
        try:
            f = self._form()
        except ValueError as e:
            return self._refused_page(400, arrtool.redact(e), "/")
        back = recheck_back(f.get("back"))
        try:
            ok, words = self.service.problem_recheck(str(f.get("key", ""))[:200])
        except ValueError as e:
            return self._send(303, "refused", extra={"Location": back_with(back, "error", self.service.flash_error(
                arrtool.redact(e)))})
        msg = (f"It answers again: {words} The row clears at the job's next run." if ok else
               f"Still not answering: {words}")
        return self._send(303, "ok" if ok else "refused", extra={"Location": back_with(
            back, "msg" if ok else "error", self.service.flash_error(msg))})

    def _press_gate(self, path):
        """the "a person pressed this" gate on a confirmed POST (confirmed_form): where the browser sends Fetch Metadata,
        the final POST of a confirm must be a navigation a person started (fetch_metadata_unpressed), so a script on
        the page can't confirm by itself. Report mode (service.fetch_metadata_gate "report", the default): a line in
        the service log (path and header values only) and the POST goes on. Enforce: a 403 and nothing is sent.
        No Fetch Metadata (plain HTTP on the LAN, curl), or a press that passes: nothing read ahead, as before.
        A confirmed POST page script sent (script_sent: SCRIPT_HEADER, or not a navigation) is refused in every mode,
        even on a JS_POSTS route (1.1.0). On plain HTTP the browser sends no Fetch Metadata, so script that leaves
        SCRIPT_HEADER off isn't seen here: there the guard is CSP_SCRIPT, not Fetch Metadata.
        True when it has answered the request"""
        why = fetch_metadata_unpressed(self.headers)
        js = script_sent(self.headers)
        if (not why and not js) or path == IMPORT_POST:     # Import's Read the file: multipart, no confirm, own limit
            return False
        if self.headers.get("Transfer-Encoding"):
            return False                       # _form refuses a chunked body before it reads a field
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return False                       # _form refuses it too
        if 0 < n <= FETCH_PEEK_MAX:
            try:
                if self._body_peek is None:
                    self._body_peek = self._read_body(n)
            except ValueError:
                return False                   # too slow: the connection is closed, and _form says so again
            confirmed = confirmed_form(self._body_peek)
        else:
            confirmed = n > FETCH_PEEK_MAX
        if not confirmed:
            return False
        if js:
            try:
                self.service.log("service").write(f"page script: a confirmed POST to {arrtool.redact(path)} was "
                                                  f"refused ({js}): script never confirms\n")
            except OSError:
                pass
            self.close_connection = True
            self._refused_page(403, "This confirm has to be pressed on the page. A script sent it, so nothing was "
                                    "done. Open the confirm page again and press its button.", self._referer_back("/"))
            return True
        enforce = self.service.svc.get("fetch_metadata_gate") == "enforce"
        try:
            self.service.log("service").write(
                f"fetch metadata: a confirmed POST to {arrtool.redact(path)} wasn't a person's press ({why}); "
                + ("refused (service.fetch_metadata_gate enforce)\n" if enforce else
                   "allowed: service.fetch_metadata_gate is report\n"))
        except OSError:
            pass
        if not enforce:
            return False
        self.close_connection = True           # its body may be unread
        self._refused_page(403, "This confirm has to be pressed on the page. The browser said this request didn't "
                                "come from a person pressing the button, so nothing was done. "
                                + ("Safari never says who pressed: use Chrome or Firefox on a computer, or set "
                                   "service.fetch_metadata_gate to report. " if "Sec-Fetch-User none" in why else "")
                                + "Open the confirm page again and press its button.", self._referer_back("/"))
        return True

    def _pressed_again(self, path):
        """1.1.3 (U5-02): a confirmed form with a single-use token, sent again by the same login (a double click: the
        browser shows the second answer): the first press's result page, never a second run and never "nothing was applied" over an Apply
        that runs. Only a browser's own form; a first press that answered with a page of its own (a secret shown once,
        its confirm again) or takes too long goes on to the handler, whose own checks refuse it as before.
        True when it has answered the request"""
        store = getattr(self.service, "first_press", None)
        if store is None or path == IMPORT_POST or self.headers.get("Transfer-Encoding") or \
                "text/html" not in (self.headers.get("Accept") or "") or script_sent(self.headers):
            return False
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if not 0 < n <= FETCH_PEEK_MAX:
                return False
            if self._body_peek is None:
                self._body_peek = self._read_body(n)
        except ValueError:
            return False                           # _form says why
        if not confirmed_form(self._body_peek):
            return False
        keep = None
        if (CONFIRM_TOKEN_FIELD + "=").encode() not in self._body_peek:
            if path != ACT_POST:
                return False                       # no token: the same form may be a press of its own
            # 1.2.9 (X8-1): a double click, no longer: Monitor, Unmonitor, Monitor sends the same form twice, and the second
            # is a press of its own (act() refuses the same button for ACT_EVERY seconds, in words)
            keep = PRESS_AGAIN
        mine, first = store.press(self._confirm_session(), path, self._body_peek, keep)
        if mine is None:
            first["done"].wait(PRESS_WAIT)
            if keep and self._press_failed(first["to"]):
                store.drop(first)                  # it failed since: this press is a new try
                mine, first = store.press(self._confirm_session(), path, self._body_peek, keep)
        if mine is not None:
            self._press_rec = mine
            return False
        if not first["to"]:
            return False
        self._send(303, "pressed already", extra={"Location": first["to"]})
        return True

    def _press_failed(self, to):
        """whether the Working… page a first press opened has ended with an error"""
        path, _q, tok = str(to or "").partition("?t=")
        job = self.service.act_peek(tok) if path == ACT_WAIT_PATH else None
        return bool(job and job["done"] and job["err"])

    def _press_landed(self, to):
        """this request's answer, for _pressed_again: where a confirmed form's first press sent the browser"""
        rec = self.__dict__.pop("_press_rec", None)
        if rec is not None:
            self.service.first_press.land(rec, to)

    def _same_origin(self):
        """writes need an Origin header naming this page (browsers send it on every POST) and, where the browser
        sends Sec-Fetch-Site, "same-origin". The Host check has already run, so a rebinding page fails earlier."""
        host = self.headers.get("Host")
        src = self.headers.get("Origin")
        if not host or not src or src == "null":
            return False
        if self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin":
            return False
        return urllib.parse.urlparse(src).netloc.lower() == host.lower()

    def do_POST(self):
        self._nav_current = None
        self._body_peek = None        # the body _press_gate read ahead of its handler, for this request only
        self.__dict__.pop("_press_rec", None)
        self.__dict__.pop("_rank_reply", None)   # round 2: an in-place rank answer is this request's only
        if not self._host_ok() or not self._unbase():     # the host first: a wrong one never learns url_base
            return None
        self.service._setup_progress_at = None            # a POST may answer a Setup step: the sidebar recounts
        _page_changed(self.service)                       # and every cached page value is worked out again
        try:
            return self._post()
        except Exception as e:           # an action that fails answers 500 (logged, redacted), not a dropped connection
            if self._client_gone(e):
                return None               # the answer was being sent: the action itself is over
            try:
                where = arrtool.redact(urllib.parse.urlparse(self.path).path)
                self.service.log("service").write(f"{self.service.clock():%m-%d %H:%M} action {where} failed: "
                                                  f"{arrtool.redact(repr(e))[:300]}\n")
                full = disk_full_words(e)
                if "text/html" in (self.headers.get("Accept") or "") and getattr(self, "_admin_ok", False):
                    try:
                        if full:          # the service log can't be written either: say what is wrong here
                            return self._refused_page(500, full, self._referer_back("/"))
                        return self._refused_page(500, said_with(
                            "This action failed inside Optimizearr. Nothing more was sent; the service log has the "
                            "details.", f"{type(e).__name__} · service log {self.service.clock():%m-%d %H:%M}"),
                            self._referer_back("/"), log=True)
                    except Exception:
                        pass
                return self._send(500, full or "this action failed; see service.log")
            except Exception:
                return None
        finally:
            self._press_landed(None)                      # answered without _send: nothing to send a second press to
            _page_changed(self.service)                   # what the press changed, for the page it goes back to

    def _flash_of(self, q):
        """(note, error) the ?msg= and ?error= flash ids name: only an id this process handed out shows any text"""
        got = []
        for k in ("msg", "error"):
            v = (q.get(k) or [""])[0]
            got.append(self.service.flash.get(v, "") if FLASH_ID_RX.match(v) else "")
        return tuple(got)

    def _info_of(self, q):
        """the ?note= flash id's text (a plain note, shown blue: Undo this run… with nothing to put back), or """""
        v = (q.get("note") or [""])[0]
        return self.service.flash.get(v, "") if FLASH_ID_RX.match(v) else ""

    def _referer_back(self, default="/"):
        """the page the browser came from, when it is a plain path on this same host (ERROR_BACK_RX), else default"""
        path = urllib.parse.urlparse(self.path).path
        ref = urllib.parse.urlparse(self.headers.get("Referer") or "")
        if ref.netloc and ref.netloc == (self.headers.get("Host") or "") and ERROR_BACK_RX.match(ref.path or "") \
                and ref.path != path:
            return ref.path
        return default

    def _error_page(self, code, text, ctype):
        """a plain-text refusal or failure, for a browser: the page frame, the message and a way back (an API caller,
        a webhook or a widget keeps the plain text, and so does a visitor who isn't logged in: _let_in). A 404 says
        which page was probably meant (not_found_hint)."""
        path = urllib.parse.urlparse(self.path).path
        if "text/html" not in (self.headers.get("Accept") or "") or path.startswith(("/api/", "/webhook", "/hook")) or \
                not self._let_in():
            return text, ctype
        back = self._referer_back("/")
        head = "Not found" if code == 404 else "Not done"
        if code == 404:
            hint = not_found_hint(path)
            words = "This address isn't a page here." if text.strip() == "not found" else _e(text.strip())
            mean = f" Did you mean <a href='{_e(hint[0])}'>{_e(hint[1])}</a>?" if hint else ""
            go = f"<a class=btn href='{_e(hint[0])}'>{_e(nav_words(hint[1]))}</a> " if hint else ""
            return page(head, f"<section class=warn id=msg role=alert><p>{words}{mean}</p><p>{go}"
                              f"<a class=btn href='{_e(back)}'>Back</a> <a class=btn href='/'>Status →</a> "
                              "<a class=btn href='/find'>Find a title →</a></p></section>"), "text/html; charset=utf-8"
        if self.command != "POST":
            head = "Can't show this"
        more = (" <a href='/settings?tab=general#config-backups'>Settings → General → Config backups</a> can put back an earlier config."
                if text.startswith((CFG_FILE_LEAD, CFG_LOAD_LEAD)) else
                " <a href='/settings?tab=schedule'>Settings → Schedule</a>" if "Settings → Schedule" in text else "")
        return page(head, f"<section class=bad id=msg role=alert>{refusal_html(text)}<p>"
                          f"<a class=btn href='{_e(back)}'>Back</a>{more}</p></section>"), "text/html; charset=utf-8"

    def _refused_page(self, code, why, back="/", log=False):
        """a refused button, for a browser: the page frame, what went wrong, and the way back (an API caller gets
        the plain text). log: also a button to the service log (a failure, not a refusal)"""
        if "text/html" not in (self.headers.get("Accept") or "") or self._locked:
            return self._send(code, f"{why}\n")
        self._readable = True
        lg = " <a class=btn href='/system/logs?job=service'>Service log →</a>" if log else ""
        return self._send(code, page("Not done", f"<section class=bad id=msg role=alert>{refusal_html(why)}<p>"
                                                 f"<a class=btn href='{_e(back)}'>Back</a>{lg}</p></section>"),
                          "text/html; charset=utf-8")

    def _post(self):
        self._readable = False
        self._viewer = self._owner = self._home = False
        PAGE_FLASH.v = None
        PAGE_FLASH.info = ""
        PAGE_PREFS.wide = cookie_wide(self.headers.get("Cookie"))
        PAGE_PREFS.theme = cookie_theme(self.headers.get("Cookie"))
        self._admin_ok = False
        self._locked = ""
        if not self._host_ok():
            return
        path = urllib.parse.urlparse(self.path).path
        if path.startswith(WEBHOOK_PREFIX):
            if getattr(self.service, "safe_mode", None):          # no webhook queues anything while the config is refused
                return self._send(503, f"safe mode: the config was refused at start, so webhooks are off "
                                       f"({self.service.safe_mode})\n")
            return self._webhook(path)          # its secret is its login; nothing else skips the checks below
        self._note_proxy()
        self._locked = self._lock()
        if self._locked and path not in ("/settings/password", LOGIN_CHOICE_PATH):
            self.close_connection = True               # its body is unread
            if "text/html" in (self.headers.get("Accept") or ""):
                why = self._lock_words()
                return self._choice_page(f"Nothing was done: {why}.", 401)
            return self._send(401, self._lock_words() + "\n")
        if path == LOGIN_CHOICE_PATH and not self.service.auth_on():
            if self._script_gate(path):
                return None
            if not self._same_origin():
                return self._send(403, "cross-origin request refused: open this page at its own address and press the "
                                       "button there\n")
            return self._login_choice_post()
        unknown = path not in ("/api/stop-sweep", "/fix/ignore", SETUP_HIDE_POST, "/jobs/run", "/login", "/logout", APPLY_POST,
                        ACT_POST, SEARCH_NOW_POST, WIZARD_POST,
                        WEBHOOK_POST, BUNDLE_POST, LS_DELETE_POST, BULK_HIDE_POST, BULK_RENAME_POST, RESTORE_POST,
                        NAMING_POST, QUEUE_LOOK_POST, QUEUE_BULK_POST, UNDO_POST, SEARCH_UNDO_PATH, RELABEL_POST,
                        RESLABEL_POST,
                        REPLABEL_POST, REMUX_POST, REALLOW_POST, LEGACYGROUP_POST, FIX_BULK_ACT_POST, WIDTH_POST, THEME_POST, REC_POST,
                        PROBLEM_RECHECK_POST, SEARCH_FIRST_POST, SWEEP_TRY_POST, LS_PREVIEW_POST) + \
                BULK_SETUP_POSTS + CHANGE_POSTS + \
                SETTINGS_POSTS + OPS_POSTS + IMPORT_POSTS
        if unknown and self._let_in():         # without a login: the same answer as a button that exists
            return self._send(404, "not found")
        if self._script_gate(path):
            return None
        # Apply is the page's one write: only from the page itself, never cross-origin with a bearer token. The
        # support bundle, the webhook settings, Settings, Apps' recommendation Hide / Show again and every Changes POST
        # (stage, unstage, Discard, Run plan), Log out everywhere and To fix's Hide selected too: they are for the
        # owner's browser, not an API (docs/write-gates.md: a bearer token is for Run now, Stop upgrade search, and To
        # fix's one-row Hide and Setup's Hide only)
        if not self._same_origin() and not (path not in ("/login", "/logout", BULK_HIDE_POST, APPLY_POST, ACT_POST, SEARCH_NOW_POST, WEBHOOK_POST,
                                                          BUNDLE_POST, WIZARD_POST, REC_POST,
                                                          CONFIG_POST, LS_DELETE_POST, BULK_RENAME_POST, RESTORE_POST,
                                                          NAMING_POST, QUEUE_LOOK_POST, QUEUE_BULK_POST, UNDO_POST,
                                                          SEARCH_UNDO_PATH,
                                                          RELABEL_POST,
                                                          RESLABEL_POST, REPLABEL_POST, REMUX_POST, REALLOW_POST, LEGACYGROUP_POST,
                                                          FIX_BULK_ACT_POST, WIDTH_POST, THEME_POST,
                                                          PROBLEM_RECHECK_POST, SEARCH_FIRST_POST, SWEEP_TRY_POST, LS_PREVIEW_POST) + BULK_SETUP_POSTS
                                                         + SETTINGS_POSTS + OPS_POSTS + IMPORT_POSTS + CHANGE_POSTS
                                            and self._bearer_ok()):
            return self._send(403, "cross-origin request refused: this button was sent from a page at another "
                                   "address than this one. Open the page at its own address and press it again; "
                                   "behind a reverse proxy, the proxy has to pass the Host header on unchanged.")
        if path == "/login":
            svc = self.service
            if not svc.auth_on():
                return self._send(404, "not found")
            try:
                f = self._form()
            except ValueError as e:
                return self._send(400, f"{arrtool.redact(e)}\n")
            given, nxt = f.get("token", ""), login_next(f.get("next"))
            html_ = "text/html" in (self.headers.get("Accept") or "")
            if not svc.token and svc.store_problem():
                return self._login_page(nxt=nxt)          # says why; no wrong answer is counted
            ok = self._login_check(given)
            if ok is None:
                if html_:
                    return self._login_page("Too many login attempts at once. Wait a few seconds, then try again.",
                                            nxt=nxt, code=429)
                return self._send(429, "too many login attempts at once; wait a few seconds\n",
                                  extra={"Retry-After": "5"})
            if not ok:
                svc.note_wrong_login(self._peer())
                return self._login_page(
                    ("That isn't the token. " if svc.token else "That password isn't right. ") +
                    "Check Caps Lock and try again; if it's lost, the steps are below.", nxt=nxt, lost_open=True)
            return self._send(303, "logged in", extra={"Location": nxt or "/", "Set-Cookie":
                                                       self._session_cookie(viewer=ok == "viewer")})
        if path == "/settings/password" and not self.service.auth_on():
            return self._settings_post(path)            # the first password: there is no login yet to check
        role = self._role()
        if role == "viewer" and path in VIEWER_OWN_POSTS:
            # the viewer's own page width and theme: a cookie for that browser only, never the config or an app.
            # Every check an owner's press gets still runs (safe mode, the script's shape, never a confirm)
            if getattr(self.service, "safe_mode", None):
                return self._refused_page(503, SAFE_MODE_REFUSAL, back="/")
            if self._press_gate(path) or self._script_shape_gate(path):
                return None
            return self._width_post() if path == WIDTH_POST else self._theme_post()
        if self._home:
            return self._need_login()             # nothing was sent: a home reader logs in first
        if role == "viewer":
            if path == "/logout":
                # a viewer's Log out clears its own cookie only: it never ends anyone else's session
                return self._send(303, "logged out", extra={
                    "Location": "/login", "Set-Cookie": f"{SESSION_COOKIE}=; Path=/; HttpOnly; SameSite=Strict; "
                                                        "Max-Age=0" + ("; Secure" if self._https() else "")})
            return self._send(403, "viewer login: this login can only look, not change anything\n")
        if role != "admin":
            return self._need_login()
        self._admin_ok = True
        if unknown:
            return self._send(404, "not found")
        if getattr(self.service, "safe_mode", None) and path not in SAFE_MODE_POSTS:
            # only logging in and out, the first password, Roll back… and Discard while the config is refused
            return self._refused_page(503, SAFE_MODE_REFUSAL, back="/settings?tab=general#config-backups")
        if path in REPORT_ONLY_POSTS and self.service.report_only_on():
            # Report only: every page button that changes an app, a torrent or a file is refused here (arrtool's
            # report_only_gate refuses the write too)
            return self._refused_page(409, REPORT_ONLY_REFUSAL, back="/settings?tab=general#report-only")
        if self._press_gate(path) or self._script_shape_gate(path) or self._pressed_again(path):
            return None
        if path == "/logout":
            if "text/html" in (self.headers.get("Accept") or ""):
                try:
                    sure = self._form().get("confirmed") == "1"
                except ValueError:
                    sure = False
                if not sure:
                    # H10: Log out everywhere… asks first (an amber confirm: every browser logs in again, nothing
                    # else changes); the confirm's button sends the same POST with confirmed=1
                    self._readable = True
                    return self._send(200, logout_confirm_page(), "text/html; charset=utf-8")
            try:
                self.service.end_sessions()
            except (OSError, ValueError) as e:
                return self._send(500, f"not logged out: secrets.json could not be saved ({type(e).__name__}). "
                                       "Check that the config folder is writable by the container's user "
                                       "(PUID/PGID).\n")
            return self._send(303, "logged out: every session (every browser) has ended", extra={
                "Location": "/login?out=1", "Set-Cookie": f"{SESSION_COOKIE}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"
                                               + ("; Secure" if self._https() else "")})
        if path == WIDTH_POST:
            return self._width_post()
        if path == THEME_POST:
            return self._theme_post()
        if path == REC_POST:
            return self._rec_post()
        if path in SETTINGS_POSTS:
            return self._settings_post(path)
        if path in OPS_POSTS:
            return self._ops_post(path)
        if path in IMPORT_POSTS:
            return self._import_post(path)
        if path == WEBHOOK_POST:
            return self._webhook_settings_post()
        if path == BUNDLE_POST:
            return self._bundle_post()
        if path == APPLY_POST:
            return self._apply_post()
        if path == ACT_POST:
            return self._act_post()
        if path == SEARCH_NOW_POST:
            if not self._script():
                # only the page script's Search now comes here; a person's press, curl or an API client uses /act
                return self._send(404, "not found")
            return self._act_post(search_now=True)
        if path == LS_DELETE_POST:
            return self._ls_delete_post()
        if path == PROBLEM_RECHECK_POST:
            return self._recheck_post()
        if path == QUEUE_LOOK_POST:
            return self._queue_look_post()
        if path == QUEUE_BULK_POST:
            return self._queue_bulk_post()
        if path == SEARCH_UNDO_PATH:
            return self._search_undo_post()
        if path in BULK_SETUP_POSTS:
            return self._bulk_setup_post(path)
        if path == UNDO_POST:
            return self._undo_post()
        if path == RELABEL_POST:
            return self._relabel_post()
        if path == RESLABEL_POST:
            return self._reslabel_post()
        if path == LEGACYGROUP_POST:
            return self._legacygroup_post()
        if path == REMUX_POST:
            return self._remuxlabel_post()
        if path == REPLABEL_POST:
            return self._replabel_post()
        if path == REALLOW_POST:
            return self._realow_post()
        if path == FIX_BULK_ACT_POST:
            return self._fix_bulk_act_post()
        if path == SEARCH_FIRST_POST:
            return self._search_first_post()
        if path == SWEEP_TRY_POST:
            return self._sweep_try_post()
        if path == LS_PREVIEW_POST:
            return self._ls_preview_post()
        if path == RESTORE_POST:
            return self._restore_post()
        if path == NAMING_POST:
            return self._naming_post()
        if path in CHANGE_POSTS:
            return self._change_post(path)
        if path == "/jobs/run":
            back, f = "/system/tasks#jobs", {}
            try:
                f = self._form()
                # an empty page's Run now comes back to that page: only a sidebar path may reach Location
                if f.get("back") in NAV_PAGES | {"/setup"} | FIX_BACKS | STORAGE_BACKS | MEDIA_TAB_BACKS | RUN_ALL_BACKS:
                    back = f["back"]
                elif f.get("back") in PAGE_ALIASES:          # a page opened at its old address
                    back = PAGE_ALIASES[f["back"]].split("?", 1)[0]
                elif ORGANIZE_BACK_RX.match(f.get("back") or ""):    # Organize, with its library picked
                    back = f["back"]
                # a page toolbar's Refresh: that page's own job; the same limit as Run now
                every = TOOLBAR_REFRESH_EVERY if f.get("via") == "toolbar" and f.get("job") in TOOLBAR_JOBS \
                    else RUN_NOW_EVERY
                msg = self.service.recheck_apps() if f.get("job") == RECHECK_APPS else \
                    self.service.run_all(f["job"]) if RUN_ALL_RX.match(f.get("job", "")) else \
                    self.service.run_now(f.get("job", ""), every)
            except ValueError as e:
                code = 429 if re.search(r"once (?:per|every)\b", arrtool.redact(e)) else 400
                if self._script():
                    return self._js_reply(False, e, code)
                if "text/html" in (self.headers.get("Accept") or ""):
                    why = arrtool.redact(e)
                    return self._send(303, "refused", extra={"Location": flash_to(back, "error", self.service.flash_error(
                        why, fix=f"schedule:{f.get('job', '')}" if "Settings → Schedule" in why else ""))})
                return self._send(code, f"{arrtool.redact(e)}\n")
            if self._script():
                return self._js_reply(True, run_now_words(f.get("job", ""), msg, back), job=f.get("job", ""))
            if "text/html" in (self.headers.get("Accept") or ""):
                return self._send(303, msg, extra={"Location": flash_to(back, "msg", self.service.flash_error(
                    run_now_words(f.get("job", ""), msg, back)))})
            return self._send(200, json.dumps({"ok": True, "message": msg}), "application/json")
        if path == BULK_HIDE_POST:
            f = {}
            try:
                got = self._form(BULK_HIDE_FORM_MAX, pairs=True)
                f = dict(got)
                if f.get("days") not in BULK_HIDE_DAYS + ("show",):
                    raise ValueError(STALE_FORM)
                n = self.service.undo_fix_bulk(f["undo"]) if f["days"] == "show" and "undo" in f else \
                    self.service.show_fix_bulk([v for k, v in got if k == "id"]) if f["days"] == "show" else self.service.ignore_fix_bulk([v for k, v in got if k == "id"], f["days"])
            except (ValueError, KeyError) as e:
                if self._script():
                    return self._js_reply(False, e)
                bk = self._bulk_hide_back(f.get("back"), "")
                if bk and "text/html" in (self.headers.get("Accept") or ""):
                    # nothing ticked (or a stale form): back to the same list, its tabs and filter, with the reason
                    # at the top (round 26, D16)
                    return self._send(303, "refused", extra={"Location": flash_to(bk, "error", self.service.flash_error(
                        arrtool.redact(e)))})
                return self._refused_page(400, arrtool.redact(e), "/fix")
            back, shows = self._bulk_hide_back(f.get("back")), f["days"] == "show"
            words = f"{plural(n, 'row')} shown on To fix again." if shows else (f"Hid {plural(n, 'row')} " + ("for good: they stay off To fix and never alert again" if
                                                   f["days"] == "forever" else "for 30 days")
                     + (". One that sums up several things comes back when something new joins it"
                        if self.service.hide_tied([v for k, v in got if k == "id"]) == "set" else "")
                     + ". Show one again from the Hidden link above the list.")
            if self._script():
                # 1.1.0: Hide selected in place: the same words; the page takes the ticked rows off the list. 1.1.2
                # (R04-6): with the section's and the tabs' new counts, written on the page as text
                ids_ = [v for k, v in got if k == "id"]
                ar_ = ids_[0].split(":", 1)[0] if ids_ else f.get("area", "")
                ar_ = ar_ if ar_ in FIX_AREAS else ""
                return self._js_reply(True, words, hidden=n, undo=None if shows else {
                    "path": BULK_HIDE_POST, "label": "Undo: show them again",
                    "fields": {"days": "show", "undo": getattr(self.service, "bulk_undo_last", ""), "back": back, "area": ar_}},
                                      counts=self.service.fix_answer_counts(ar_, *self._fix_filter_of(f.get("back")))
                                      if ar_ else None)
            # R17-6: with script off the result shows inside the section the rows were hidden from (at=), where
            # the browser lands (#msg), not at the top of a long page
            ids_ = [v for k, v in got if k == "id"]
            ar_ = ids_[0].split(":", 1)[0] if ids_ and ids_[0].split(":", 1)[0] in FIX_AREAS else ""
            loc = flash_to(back, "msg", self.service.flash_error(words, undo=None if shows else (
                "bulk", getattr(self.service, "bulk_undo_last", ""), back)))
            return self._send(303, "ok", extra={"Location": loc[:-len("#msg")] + (f"&at={ar_}" if ar_ else "")
                                                + "#msg"})
        if path == BULK_RENAME_POST:
            return self._bulk_rename_post()
        if path == WIZARD_POST:
            return self._wizard_post()
        if path == SETUP_HIDE_POST:
            try:
                self._form()
                self.service.hide_setup_banner()
            except (ValueError, OSError) as e:
                if self._script():
                    return self._js_reply(False, e)
                return self._send(400, f"{arrtool.redact(e)}\n")
            words = "Setup banner hidden. Setup is still under System → Setup."
            if self._script():
                return self._js_reply(True, words, hidden=True)     # 1.1.0: in place, the banner leaves the page
            return self._send(303, "hidden", extra={"Location": flash_to("/", "msg", self.service.flash_error(words))})
        if path == "/fix/ignore":
            try:
                f = self._form()
                if str(f.get("id") or "").startswith(PRESS_CUT_ID) and f.get("days") == "forever":
                    self.service.hide_press_cut(f["id"])
                    return self._send(303, "hidden", extra={"Location": flash_to("/", "msg", self.service.flash_error(
                        "Line hidden. Nothing else changed."))})
                if f.get("days") not in ("0", "30", "7", "90", "forever"):
                    raise ValueError("days must be 0, 7, 30, 90 or forever")
                hid = next((str(r.get("what") or "") for r in self._fix_rows() if r["id"] == f.get("id")), "") if f.get("review") else ""
                self.service.ignore_fix(f.get("id", ""), f["days"])
            except (ValueError, KeyError) as e:
                if self._script():
                    return self._js_reply(False, e)
                return self._refused_page(400, arrtool.redact(e), "/fix")
            # the id is the client's text: only a plain area name may reach the Location header (no CR/LF, and
            # nothing send_header can't encode)
            area = f["id"].split(":")[0] if ":" in f.get("id", "") else ""
            area = area if area in FIX_AREAS else ""
            back = hide_back(f.get("back"))         # the area or tab page it was pressed on, its sort and page kept
            if back == "/fix" and area:
                back = f"/fix?tab={FIX_TAB_OF[area]}"
            words = (ignore_words(f["days"], tied=self.service.hide_tied([f["id"]])) if not f["id"].startswith(UPLOAD_CAP_ID) else
                     "Queue mentions the upload cap again while downloads are stalled." if f["days"] == "0" else
                     "Noted: the upload cap is on purpose. Queue stops mentioning it, unless the cap changes. Nothing "
                     "changed in qBittorrent. Undo below, or later on Apps → Download clients.")
            if f["id"].startswith(ORDER_NOTE_ID):       # 1.3.0 (S14-7): the Ladder's own words
                words = ("The note is back on the list." if f["days"] == "0" else
                         "Noted: this is on purpose. The note stays folded away until its releases or scores change.")
            review = (f.get("review") in FIX_AREAS or f.get("review") in FIX_REVIEW_TABS) and \
                re.match(r"^\d{1,5}\Z", f.get("i", ""))
            # 1.2.7: the hidden row's place holds the next one; past the list's end the review is done
            left = len(fix_review_rows(self._fix_rows(), f["review"])) if review else 0
            on = f"/fix/review?area={f['review']}&i={int(f['i'])}{'&done=1' if 0 < left <= int(f['i']) else ''}" if review else ""
            if self._script() and f["id"] == PHONE_ALERTS_ID:
                # 1.1.0: Setup's "No thanks" in place: the same words, and Setup shown again to see the step done
                return self._js_reply(True, PHONE_ALERTS_NOTED, hidden=True,
                                      link={"href": "/setup", "label": "Show Setup"})
            if self._script() and review:
                # 1.1.0: a review card's Hide in place: the same words as its page; the next card is one press away
                return self._js_reply(True, ignore_words(f["days"], False, self.service.hide_tied([f["id"]])), hidden=True,
                                      link={"href": on, "label": "Finish" if on.endswith("&done=1") else "Next card"})
            if self._script():
                # 1.1.0: Hide / Show again in place: the same words, and the same Undo (Show again) as the page's
                undo = ({"path": "/fix/ignore", "label": "Undo: show it again",
                         "fields": {"id": f["id"], "days": "0", "back": back}} if f["days"] != "0" else None)
                return self._js_reply(True, words, hidden=f["days"] != "0", undo=undo,
                                      counts=self.service.fix_answer_counts(area, *self._fix_filter_of(back))
                                      if area else None)
            if f["id"] == PHONE_ALERTS_ID:              # Setup's optional alerts step: "No thanks"
                return self._send(303, "ok", extra={"Location": back_with("/setup", "msg", self.service.flash_error(
                    PHONE_ALERTS_NOTED))})
            if f["id"] == PRIVATE_TRACKERS_ID:          # Setup's "No private trackers"
                return self._send(303, "ok", extra={"Location": back_with("/setup", "msg", self.service.flash_error(
                    "Noted: no private trackers. Change it any time on Settings → Rules → Queue cleaning."))})
            if review:                                  # back to the review card
                # 1.2.8: the next card says which row it was, with the list's Undo (it opens the list, the row back on it)
                said = ignore_words(f["days"], f["days"] != "0", self.service.hide_tied([f["id"]]))
                return self._send(303, "ok", extra={"Location": back_with(on, "msg", self.service.flash_error(
                    f"{hid[:120]}: {said[:1].lower()}{said[1:]}" if hid else said,
                    undo=("hide", f["id"], f"/fix?area={area}") if f["days"] != "0" and area else None))})
            # back to the page it was pressed on; the result (with Undo) inside the row's area section, where the
            # browser lands (#msg), not at the top of a long page
            undo = ("hide", f["id"], back) if f["days"] != "0" else None
            loc = back_with(back, "msg", self.service.flash_error(words, undo=undo)) + (f"&at={area}" if area else "")
            return self._send(303, "ok", extra={"Location": loc if "#" in loc else loc + "#msg"})
        tried = self.service.sweep.get("trial") and not self.service.sweep["enabled"]
        self.service.request_stop(by_user=True)
        if tried and "text/html" in (self.headers.get("Accept") or "") and not self._script():        # M6-2
            return self._send(303, "stop requested", extra={"Location": flash_to("/search", "msg", self.service.flash_error(
                "Stop requested. The try ends after the search it is on. What it already grabbed keeps downloading.")) + "#try"})
        if self._script() or "text/html" in (self.headers.get("Accept") or ""):
            off = self.service.job_spec("verify").get("enabled") is False
            words = (f"Stop requested. {SWEEP_NO_RESUME}. " if off else
                     "Stop requested. The upgrade search starts again after the next nightly config check passes. ")
            words = (words + "It stops after the batch it is on. To keep it off, turn it off on Settings → Schedule.")
            if self._script():
                return self._js_reply(True, words, stop_requested=True)
            return self._send(303, "stop requested", extra={"Location": flash_to("/search", "msg",
                                                                                 self.service.flash_error(words))})
        return self._send(200, json.dumps({"stop_requested": True}), "application/json")

    def _bulk_rename_post(self):
        """Mismatches → Rename selected…: the ticked titles' rename previews on one confirm page, then each title's
        single Rename (the same act, its checks, its rate limits and its journal). Capped at BULK_RENAME_MAX."""
        svc = self.service
        try:
            got = self._form(ACT_FORM_MAX, pairs=True)
        except ValueError as e:
            return self._send(400, f"{arrtool.redact(e)}\n")
        f = dict(got)
        # back: the filtered Mis-scored list, or the To fix page its Rename these… was pressed on (act_back's list)
        back = f.get("back", "") if f.get("back", "").startswith(("/mismatches", "/fix")) and \
            act_back(f.get("back")) == f.get("back") else "/mismatches"
        html_ = "text/html" in (self.headers.get("Accept") or "")
        try:
            if not svc.auth_on():
                raise ValueError("Set a page password on Settings first: these buttons reach Radarr and Sonarr")
            if f.get("confirmed") != "1":
                picks = list(dict.fromkeys(v for k, v in got if k == "sel"))
                if not picks:
                    if html_:
                        return self._send(303, "nothing", extra={"Location": flash_to(back, "note", svc.flash_error(
                            BULK_RENAME_NONE))})
                    raise ValueError(BULK_RENAME_NONE)
                if len(picks) > BULK_RENAME_MAX:
                    raise ValueError(f"at most {BULK_RENAME_MAX} titles at once: untick some")
                done, refused = svc.bulk_rename_preview([parse_rename_pick(v)[:3] for v in picks])
                if not done:
                    raise ValueError("nothing to rename: " + ("; ".join(refused[:3]) or "the names already match"))
                fields = {f"t{i}": rename_pick(k, [x.get("file") for x in fs], arrtool.rename_key(fs)) for i, (k, _, fs) in enumerate(done)}
                if back != "/mismatches":
                    fields["back"] = back
                self._readable = True
                text = bulk_rename_confirm_text(done, refused, [n for n in {k[0] for k, _, _ in done}
                                                                 if getattr(svc, "naming_format_todo", lambda n_: None)(n)],
                                                [n for n in {k[0] for k, _, _ in done} if svc.naming_unchecked(n)])
                return self._send(200, render_confirm("Confirm", text, BULK_RENAME_POST, fields,
                                                      f"Rename {plural(sum(len(fs) for _, _, fs in done), 'file')}",
                                                      back, tone="warn", check=RENAME_CHECK, **text.slots),
                                  "text/html; charset=utf-8")
            picks = [f[k] for k in (f"t{i}" for i in range(BULK_RENAME_MAX + 1)) if f.get(k)]
            if not picks or len(picks) > BULK_RENAME_MAX or any(k not in {f"t{i}" for i in range(BULK_RENAME_MAX)}
                                                                 for k in f if k.startswith("t")):
                raise ValueError(f"1 to {BULK_RENAME_MAX} titles, as the confirm page listed them")
            msg = svc.bulk_rename([parse_rename_pick(v) for v in picks], f.get("understood") == "1")
        except (ValueError, RuntimeError, BlockingIOError, subprocess.TimeoutExpired) as e:
            why = "it took too long; Radarr/Sonarr may still be working on it" if isinstance(
                e, subprocess.TimeoutExpired) else arrtool.redact(e)
            if html_:
                return self._send(303, "refused", extra={"Location": flash_to(back, "error", svc.flash_error(why))})
            return self._send(429 if isinstance(e, BlockingIOError) else 400, f"{why}\n")
        if not html_:
            return self._send(200, json.dumps({"ok": True, "message": msg}), "application/json")
        if msg.startswith("Renamed 0 titles"):             # 1.2.8: every one was refused: the card still waits
            return self._send(303, "refused", extra={"Location": flash_to(back, "error", svc.flash_error(msg))})
        return self._send(303, "ok", extra={"Location": flash_to(self._answered(back), "msg", svc.flash_error(msg))})

    def _width_post(self):
        """Settings → General → Page width and the header's Full width: a cookie for this browser only; nothing else
        is saved. A read-only viewer may use it too: it writes only that browser's own cookie"""
        try:
            f = self._form(2048)
        except ValueError as e:
            return self._send(400, f"{arrtool.redact(e)}\n")
        want = f.get("width")
        if want not in ("normal", "full"):
            return self._send(400, "width: normal or full\n")
        ck = width_cookie(want, self._https())
        if self._script():
            # the header's Full width (page script): JSON, not Settings (which a read-only viewer can't open)
            return self._send(200, json.dumps({"ok": True, "message": "Full width" if want == "full" else
                                               "Normal width", "width": want}), "application/json",
                              extra={"Set-Cookie": ck})
        # the header's Full width (a form, script off) comes back to its page, as the theme switch does; Settings →
        # General's Save (no back) to its field
        loc = self._theme_return(f.get("back")) if f.get("back") else "/settings?tab=general#page-width"
        return self._send(303, "page width set", extra={"Location": loc, "Set-Cookie": ck})

    def _theme_post(self):
        """decision 7: the header's theme switch, a cookie for this browser only (nothing goes into the config);
        "settings" clears it. A form comes back to its page (back, a same-origin path login_next takes, else Status);
        page script gets JSON. A read-only viewer may use it too: it writes only that browser's own cookie"""
        try:
            f = self._form(2048)
        except ValueError as e:
            return self._send(400, f"{arrtool.redact(e)}\n")
        want = f.get("theme")
        if want not in THEME_CHOICES:
            return self._send(400, "theme: dark, light, auto or settings\n")
        ck = theme_cookie(want, self._https())
        if self._script():
            # theme: what the page shows now (Settings' own for "settings"); now: the switch's state
            shows = self.service.ui_theme() if want == THEME_SETTINGS else want
            nxt = theme_next(want, self.service.ui_theme())
            return self._send(200, json.dumps({"ok": True, "message": f"Theme: {THEME_NOW_WORDS[want]}",
                                               "theme": shows, "now": want, "next": nxt}), "application/json",
                              extra={"Set-Cookie": ck})
        return self._send(303, "theme set", extra={"Location": self._theme_return(f.get("back")), "Set-Cookie": ck})

    def _theme_return(self, back):
        """where the theme switch's form comes back to: its back (a path, the page's own), with the query the browser
        was on when the Referer is this same host and the same path (Referrer-Policy: same-origin sends it), through
        theme_back (a result's msg/error/note dropped, a bad value dropping the query). Else back alone, else Status"""
        path = login_next(back) or "/"
        try:
            ref = urllib.parse.urlparse(self.headers.get("Referer") or "")
        except ValueError:
            return path
        host = (self.headers.get("Host") or "").lower()
        if ref.netloc and ref.netloc.lower() == host and ref.query and \
                urllib.parse.urlparse(path).path == ref.path:
            return theme_back(ref.path, ref.query)
        return path

    def _act_post(self, search_now=False):
        """a safe command from a page button: logged in, same origin, a page password set (they reach the arrs).
        search_now: SEARCH_NOW_POST, the page script's Search now of one title, season or episode (1.1.0, the owner's
        decision 8): this same code, its form checked to be exactly Search now first, its answer JSON instead of a
        page"""
        svc = self.service
        try:
            f = self._form(ACT_FORM_MAX)
        except ValueError as e:
            if search_now:
                return self._js_reply(False, e)
            return self._send(400, f"{arrtool.redact(e)}\n")
        back = act_back(f.get("back"))
        if re.fullmatch(r"[a-z-]{2,30}", str(f.get("do"))):       # for the slow-page log: button and library only
            lib = str(f.get("instance") or "")
            self._act_words = f" ({f['do']}{' in ' + lib if lib in svc.libs() else ''})"
        if search_now and search_now_refusal(f):          # _script_shape_gate checked it too: never anything else
            return self._js_reply(False, f"Press this button with the page reloaded: {search_now_refusal(f)}. "
                                         "Nothing was done.", 403)
        try:
            if not svc.auth_on():
                raise ValueError("Set a page password on Settings first: these buttons reach Radarr and Sonarr")
            if svc.report_only_on() and f.get("do") not in ACT_READS + ACT_REPORT_ONLY_OK:
                if search_now:
                    return self._js_reply(False, REPORT_ONLY_REFUSAL, 409)
                return self._refused_page(409, REPORT_ONLY_REFUSAL, back=back or "/")
            if search_now:
                return self._search_now_reply(f, back)
            if (f.get("do") in CONFIRM_ACTS or grab_needs_confirm(f)) and f.get("confirmed") != "1":
                f.pop("files", None)                         # a rename's files come from its preview, never the form
                if f.get("do") == "add-title":               # the match, profile and monitored: the page's inputs
                    for k in ("key", "profile", "monitored"):
                        f.pop(k, None)
                if f.get("do") in ("force-import", "import", "sweep-allow", "rename", "lidarr-edition"):   # the fingerprint comes from the preview alone
                    f.pop("key", None)
                svc.act_args(f)                              # refused here, before the confirm page is shown
                preview = None
                do = f.get("do")
                if do == "import":
                    preview, rc = svc.act_preview(f)
                    if rc != 0:
                        raise ValueError("This download can't be imported from here: " + (preview.splitlines() or ["?"])[-1][:300])
                    f["key"] = import_preview_key(preview)
                    svc.act_args(f)
                elif do in arrtool.PREVIEW_ACTIONS:
                    if do in arrtool.CLIENT_ACTIONS:
                        f.pop("keep", None)                  # only this confirm page's own check sets it
                    preview, rc = svc.act_preview(f)
                    if rc != 0:
                        raise ValueError(str(preview)[:300])
                    if do == "indexer-priority" and isinstance(preview, dict):
                        # the number the Indexers table showed, so the confirm can say when Prowlarr's differs
                        preview = dict(preview, shown=scorecard_shown_priority(svc.report("scorecard"),
                                                                                f.get("target")))
                    if do == "rename":
                        ids = [str(x.get("file")) for x in preview.get("files") or [] if isinstance(x, dict)]
                        if not ids:
                            raise ValueError("nothing to rename: the file names already match the naming format")
                        f["files"], f["key"] = ",".join(ids), arrtool.rename_key(preview["files"])
                        svc.act_args(f)                      # the ids the arr listed pass the same checks
                        preview = dict(preview, unchecked=svc.naming_unchecked(f.get("instance")))
                    if do == "unblock":
                        f["after"] = ""
                    if do == "add-title":
                        add_title_check(preview)
                    if do == "force-import":
                        force_import_check(preview)
                        f["key"] = str(preview.get("key") or "")
                        svc.act_args(f)
                    if do in ("sweep-allow", "lidarr-edition"):
                        f["key"] = str(preview.get("key") or "")
                        svc.act_args(f)                      # the preview's key passes the same check
                    if do in arrtool.CLIENT_ACTIONS:
                        f["target"], f["keep"] = client_confirm_target(f, preview), client_confirm_keep(f, preview)
                elif do == "queue-remove":
                    f.pop("keep", None)                      # only the confirm page's own dry run sets it
                    proto_ = svc.queue_protocol(f.get("instance"), f.get("queue"))
                    # B-07: what the removal's own checks say now (a known Usenet download needs none: only its queue
                    # record ever goes). The live record's protocol beats the report's
                    plan_ = svc.queue_remove_preview(f) if proto_ != "usenet" else None
                    live_ = (plan_ or {}).get("protocol")
                    preview = dict(svc.queue_row_context(f.get("instance"), f.get("queue")), plan=plan_,
                                   protocol=live_ if live_ in ("torrent", "usenet") else proto_)
                    if queue_remove_stays(f, preview) or (live_ == "usenet"):
                        f["keep"] = "1"
                elif do == "delete-file":
                    f.pop("blocklist", None)                 # only the confirm page's own tick box sets it
                    preview = svc.delete_file_preview(f)
                    if isinstance(preview, dict) and preview.get("refused"):
                        # the search after it could miss an episode in this file, or it is another library's file or the
                        # only copy: arrtool refuses it, so no button
                        raise ValueError(f"{str(preview['refused'])[:arrtool.REFUSED_MAX]} Nothing was deleted.")
                self._readable = True
                act_text = with_playing_warning(act_confirm_text(
                    f, preview, getattr(svc, "naming_format_todo", lambda n: None)(f.get("instance"))
                    if f.get("do") == "rename" else None), f)
                # the Remove… confirm is a Confirm page like every other (the sidebar still marks Queue)
                return self._send(200, render_confirm(
                    "Confirm",
                    act_text, ACT_POST,
                    {k: v for k in ACT_FIELDS + ("back",) if k != "understood" and (
                        v := queue_remove_blocklist(f, preview) if do == "queue-remove" and k == "blocklist" else f.get(k))},
                    None if do in arrtool.CLIENT_ACTIONS and not f["target"] else act_button_label(f, preview), back,
                    danger=f["do"] in ("delete-file", "queue-remove") + arrtool.DANGER_ACTIONS,
                    tone="warn" if do == "queue-remove" and not queue_remove_needs_tick(f, preview) or
                    do in ("grab", "sweep-allow", "queue-keep", "quarantine", "rename") else None,      # quarantine: Undo moves it back
                    deletes=act_deletes_files(f, preview),
                    alt=("Unblock and search", {"after": "search"}) if do == "unblock" else None,
                    check=danger_check(do, bool(isinstance(preview, dict) and preview.get("quarantine")))
                    if do in arrtool.DANGER_ACTIONS else
                    DELETE_FILE_UNDERSTOOD if do == "delete-file" and delete_file_bin(preview) == "" else
                    DELETE_FILE_MAYBE if do == "delete-file" and not delete_file_bin(preview) else
                    SWEEP_ALLOW_CHECK if do == "sweep-allow" else
                    RENAME_CHECK if do == "rename" and len(f["files"].split(",")) > arrtool.RENAME_TICK_FILES else
                    QUEUE_REMOVE_FILES_UNDERSTOOD if queue_remove_needs_tick(f, preview) else None,
                    inputs=delete_file_blocklist_box(preview) if do == "delete-file" else
                    add_title_inputs(preview) if do == "add-title" else "",
                    current="/queue" if do in ("queue-remove", "queue-keep") else None,
                    aside=replace_file_aside(f),
                    **getattr(act_text, "slots", {})),
                    "text/html; charset=utf-8")
            if f.get("do") in SLOW_ACTS and "text/html" in (self.headers.get("Accept") or ""):
                tok, done = svc.act_start(f, back)
                if not done:
                    return self._send(303, "working", extra={"Location": f"{ACT_WAIT_PATH}?t={tok}"})
                if f.get("do") in ("releases", "episode-releases"):
                    # kept (15 minutes, as a slow one's) so its order and filter links can show it again
                    return self._act_result(svc.act_peek(tok), tok)
                return self._act_result(svc.act_take(tok))
            res = svc.act(f)
        except (ValueError, RuntimeError, BlockingIOError, subprocess.TimeoutExpired) as e:
            why = act_error_words(f, e)
            if search_now:
                return self._js_reply(False, why, 429 if isinstance(e, BlockingIOError) else 400)
            if self._framed_confirm() and f.get("confirmed") != "1" and "text/html" in (self.headers.get("Accept") or ""):
                # the confirm dialog asked for a confirm that can't be shown: the reason on a confirm with no button
                # (a page the dialog may frame), not a redirect to a page it may not
                self._readable = True
                return self._send(200, render_confirm("Confirm", f"<h2>This can't be done now</h2><p>{_e(why)}</p>",
                                                      ACT_POST, {}, None, back or "/",
                                                      undo="nothing to undo: nothing was done"),
                                  "text/html; charset=utf-8")
            if "text/html" in (self.headers.get("Accept") or ""):
                # land on the result banner (#msg), not on the row under the sticky bar
                return self._send(303, "refused", extra={"Location": flash_to(back, "error", svc.flash_error(why))})
            return self._send(429 if isinstance(e, BlockingIOError) else 400, f"{why}\n")
        if "text/html" not in (self.headers.get("Accept") or ""):
            return self._send(200, json.dumps(res), "application/json")
        if f.get("do") in ("releases", "episode-releases"):
            self._readable = True
            return self._send(200, render_releases(res, f, back), "text/html; charset=utf-8")
        loc = flash_to(self._answered(back), "msg", svc.flash_error(str(res.get("message"))))
        if f.get("do") in ("queue-remove", "queue-keep"):
            loc = queue_remove_landing(back, loc)     # R2-E (S02-R2-18): back to its group on Queue, open
        return self._send(303, "ok", extra={"Location": loc})

    def _search_now_reply(self, f, back):
        """Search now in place: the same slow-button run as /act's (Service.act_start, so act(): act_args, the rate
        limits, the arrtool subprocess and its journal), its answer as JSON. Done within ACT_WAIT_FIRST seconds: its
        result; still working: said so, with the Working… page as the link (it shows the result once it is in)"""
        svc = self.service
        tok, done = svc.act_start(f, back)
        if not done:
            what = str(f.get('title') or 'this title')[:120]
            what = (f"{what}, one episode" if f.get("do") == "episode-search" else
                    f"{what}, season {f['season']}" if f.get("season") else what)
            # not "was sent": arrtool may still be connecting, and it can still refuse (cr2, Fable 5)
            return self._js_reply(True, f"Search now of {what} is on its way: the link shows the result once it "
                                        "is in.",
                                  link={"href": f"{ACT_WAIT_PATH}?t={tok}", "label": "See the result"},
                                  # 1.2.9 (X8-3): the message stays until the result is in, then says it
                                  wait={"tok": tok, "done": f"{act_job_words(f)} is done.",
                                        "bad": f"{act_job_words(f)} ended with an error or only in part. "
                                               "Look before you press it again: the link says what happened.",
                                        "gone": f"The result of {act_job_words(f)} is gone: Optimizearr has started "
                                                "again since. Look on the Activity log."})
        job = svc.act_take(tok) or {}
        if job.get("err"):
            return self._js_reply(False, job["err"], 400)
        res = job.get("res") or {}
        return self._js_reply(True, str(res.get("message") or "Search sent."))

    def _act_result(self, job, tok=None, q=None):
        """a finished slow button, for the browser: Interactive Search's releases page (tok, q: its /act/wait token and
        query, for the order and filter links), or back with its result"""
        svc = self.service
        if not job:
            return self._refused_page(410, "That result is gone (results are kept 15 minutes). Check the Activity "
                                           "log to see whether it ran before you press the button again.",
                                           "/activity")
        back = job["back"]
        if job.get("err"):
            return self._send(303, "refused", extra={"Location": flash_to(back, "error", svc.flash_error(job["err"]))})
        res = job.get("res") or {}
        if job["f"].get("do") in BULK_SETUP_JOBS:
            return self._bulk_setup_result(job)
        if job["f"].get("do") == "queue-bulk-preview":
            self._readable = True
            return self._send(200, render_queue_bulk_confirm(res), "text/html; charset=utf-8")
        if job["f"].get("do") == "search-undo-preview":
            self._readable = True
            return self._send(200, render_search_undo_confirm(res), "text/html; charset=utf-8")
        if job["f"].get("do") == "sweep-try-preview" and not res.get("nothing"):
            self._readable = True
            return self._send(200, sweep_try_confirm(res), "text/html; charset=utf-8")
        if job["f"].get("do") in ("undo-preview", "sweep-try-preview") and res.get("nothing"):
            # the dry run found nothing to put back: a note (blue) on the page it came from, not a red error
            return self._send(303, "nothing", extra={"Location": flash_to(back, "note", svc.flash_error(
                str(res["nothing"])))})
        if job["f"].get("do") == "undo-preview":
            self._readable = True
            return self._send(200, render_undo_confirm(res), "text/html; charset=utf-8")
        if job["f"].get("do") == "relabel-preview":
            self._readable = True
            return self._send(200, render_relabel_confirm(dict(res, back=back)), "text/html; charset=utf-8")
        if job["f"].get("do") == "reslabel-preview":
            self._readable = True
            return self._send(200, render_reslabel_confirm(dict(res, back=back)), "text/html; charset=utf-8")
        if job["f"].get("do") == "remuxlabel-preview":
            self._readable = True
            return self._send(200, render_remuxlabel_confirm(dict(res, back=back)), "text/html; charset=utf-8")
        if job["f"].get("do") == "legacygroup-preview":
            self._readable = True
            return self._send(200, render_legacygroup_confirm(dict(res, back=back)), "text/html; charset=utf-8")
        if job["f"].get("do") == "replabel-preview":
            self._readable = True
            return self._send(200, render_replabel_confirm(dict(res, back=back)), "text/html; charset=utf-8")
        if job["f"].get("do") == "realow-preview":
            self._readable = True
            return self._send(200, render_realow_confirm(dict(res, back=back)), "text/html; charset=utf-8")
        if job["f"].get("do") in ("relabel", "reslabel", "replabel", "remuxlabel", "realow", "legacygroup") and res.get("ok"):
            back = self._answered(back)          # 1.3.0 (X2-4): from a review card, on to the next one
        if job["f"].get("do") in ("queue-look", "queue-bulk", "search-undo", "undo", "relabel", "reslabel", "replabel", "remuxlabel", "realow", "legacygroup",
                                  "fix-bulk"):
            return self._send(303, "ok", extra={"Location": flash_to(back, "msg" if res.get("ok") else "error",
                                                                     svc.flash_error(str(res.get("message"))))})
        if job["f"].get("do") in ("releases", "episode-releases"):
            self._readable = True
            return self._send(200, render_releases(res, job["f"], back, tok=tok, view=release_view(q)),
                              "text/html; charset=utf-8")
        loc = flash_to(self._answered(back), "msg", svc.flash_error(str(res.get("message") or "Done.")))
        if job["f"].get("do") in ("queue-remove", "queue-keep"):
            loc = queue_remove_landing(back, loc)         # as /act's own answer: back to its open group on Queue
        return self._send(303, "ok", extra={"Location": loc})

    def _answered(self, back):
        """1.2.8 (X2-1): where a button that did what it says goes on (review_answered); a review card's row is remembered"""
        self.service.review_seen(back)
        return review_answered(back)

    def _log_stream(self, q):
        """GET /ui/api/log-stream?job=&at=: a log's new lines as they are written (Server-Sent Events), for the Logs
        page's live tail. Read only; the lines redacted as the log page's are (log_stream_read). SSE_MAX streams at
        once, SSE_PER_ADDRESS from one browser and SSE_PER_PEER through one TCP peer (else 503), each open
        SSE_LIFETIME seconds with a heartbeat; once admitted it leaves the page server's caps (PageServer.sse_detach).
        The browser opens it again from the last event's id"""
        job = (q.get("job") or [""])[0]
        if self.command != "GET":
            return self._send(405, "use GET\n", extra={"Allow": "GET"})
        if not LOG_JOB_RX.match(job) or job not in log_names():
            return self._send(404, "not found")
        path = os.path.join(self.service.state_dir, "logs", f"{job}.log")
        given = str(self.headers.get("Last-Event-ID") or (q.get("at") or [""])[0])
        at = given if SSE_AT_RX.match(given) else log_stream_at(path)
        # per browser, not per reverse proxy: _peer reads X-Forwarded-For only from a listed service.trusted_proxy
        addr = str(self._peer() or "")
        ca = self.client_address
        peer = str(ca[0] if isinstance(ca, tuple) else ca)
        if not sse_enter(addr, peer):
            return self._send(503, "too many live logs are open; reload the page to see new lines\n",
                              extra={"Retry-After": "30"})
        detach = getattr(self.server, "sse_detach", None)
        if callable(detach):
            detach(self.request, peer)
        try:
            self.close_connection = True
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Accel-Buffering", "no")         # nginx and Unraid's proxies: no buffering
            self.send_header("Connection", "close")
            for k, v in self.SECURITY_HEADERS:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(f"retry: {SSE_RETRY_MS}\n\n".encode())
            self.wfile.flush()
            start = last = time.monotonic()
            while time.monotonic() - start < SSE_LIFETIME and not getattr(self.service, "signaled", False):
                lines, at, skipped = log_stream_read(path, at)
                now = time.monotonic()
                if lines or skipped:
                    data = json.dumps({"lines": lines, "skipped": skipped}, separators=(",", ":"))
                    self.wfile.write(f"id: {at}\nevent: lines\ndata: {data}\n\n".encode())
                    self.wfile.flush()
                    last = now
                elif now - last >= SSE_HEARTBEAT:
                    self.wfile.write(b": still here\n\n")
                    self.wfile.flush()
                    last = now
                time.sleep(SSE_POLL)
        except (OSError, ValueError):            # the browser went away (a closed tab, a reload)
            pass
        finally:
            sse_leave(addr, peer)
        return None

    def _act_wait_page(self, q):
        """GET /act/wait?t=: a slow button's result once it is in; until then a page that checks again every 3
        seconds"""
        tok = (q.get("t") or [""])[0]
        job = self.service.act_peek(tok) if ACT_WAIT_RX.match(tok) else None
        if not job:
            return self._refused_page(404, "That result is gone (results are kept 15 minutes). Check the Activity "
                                           "log to see whether it ran before you press the button again.",
                                           "/activity")
        if job.get("done"):
            self.service.act_seen(tok)
            return self._act_result(job, tok, q)
        what, wait = ACT_WAIT_WORDS.get(job["f"].get("do"), ("Working on it", "a moment"))
        title = job["f"].get("title")
        # the page script watches the result's state through pulse (?t=) and opens the result when it is in
        mark = f"<span hidden id=act-wait data-t='{_e(tok)}' data-age='{int(job.get('age') or 0)}'></span>"
        body = (f"<section class='dlg dlg-info' id=msg role=status>{mark}<h2 class=dlg-h>Working…</h2><div class=dlg-b><p>{_e(what)}"
                f"{' for <b>' + _e(title) + '</b>' if title else ''}"
                f"{' in <b>' + _e(job['f'].get('instance')) + '</b>' if job['f'].get('instance') else ''}. "
                f"This usually takes {_e(wait)}. This page checks again every 3 seconds and shows the result when it "
                f"is in; started {int(job.get('age') or 0)} s ago.</p><p class=mut>Leaving this page doesn't stop it: "
                f"{ACT_WAIT_WHO.get(job['f'].get('do'), 'Radarr/Sonarr finishes the command')} either way.</p></div><div class=dlg-f><a class=btn "
                f"href='{_e(job['back'])}'>Back</a></div></section>")
        self._readable = True
        # the heading names the action (the card says its state), as the confirm page before it did
        verb = act_wait_name(job["f"])
        h1 = f"{verb}: {str(title)[:120]}" if verb and title else verb or "Working…"
        return self._send(200, page("Working…", body, refresh=3, h1=h1), "text/html; charset=utf-8")

    def _undo_post(self):
        """Undo this run…: logged in, same origin, a page password set. Without confirmed=1: the confirm page from the
        undo's dry run; with it: the undo itself. Both run behind the Working… page."""
        svc = self.service
        html_ = "text/html" in (self.headers.get("Accept") or "")
        try:
            f = self._form(UNDO_FORM_MAX)
        except ValueError as e:
            return self._send(400, f"{arrtool.redact(e)}\n")
        name = f.get("journal", "")
        back = (undo_spec(name) or {}).get("back") or "/activity"
        # pressed on the Activity log: its result (or refusal) shows there, not on the journal's own page
        back = f["back"] if f.get("back") in UNDO_EXTRA_BACKS else back
        try:
            if f.get("confirmed") != "1":
                svc.undo_journal(name)
                def fn():
                    try:
                        return dict(svc.undo_preview(name), back=back)
                    except NothingToUndo as e:
                        return {"nothing": e.words, "back": back}
                job_f = {"do": "undo-preview"}
            else:
                svc.undo_journal(name)
                if f.get("understood") != "1":
                    raise ValueError(f"tick \"{UNDO_UNDERSTOOD}\" first: nothing was changed")
                job_f, fn = {"do": "undo"}, (lambda: svc.undo_apply(name, f))
            if not html_:
                return self._send(200, json.dumps(dict({"ok": True}, **fn()) if job_f["do"] == "undo-preview"
                                                  else fn()), "application/json")
            tok, done = svc.act_start(job_f, back, fn)
            if not done:
                return self._send(303, "working", extra={"Location": f"{ACT_WAIT_PATH}?t={tok}"})
            return self._act_result(svc.act_take(tok))
        except (ValueError, RuntimeError, BlockingIOError, subprocess.TimeoutExpired) as e:
            why = "it took too long; look at the Activity log for what it did" if isinstance(
                e, subprocess.TimeoutExpired) else arrtool.redact(e)
            if html_:
                return self._send(303, "refused", extra={"Location": flash_to(back, "error", svc.flash_error(why))})
            return self._send(429 if isinstance(e, BlockingIOError) else 400, f"{why}\n")

    def _relabel_post(self):
        """To fix → Relabel…: logged in, same origin, a page password set. Without confirmed=1: the confirm page from
        relabel-files' dry run; with it: relabel-files --apply --understood. Both run behind the Working… page."""
        svc = self.service
        html_ = "text/html" in (self.headers.get("Accept") or "")
        try:
            f = self._form(RELABEL_FORM_MAX)
        except ValueError as e:
            return self._send(400, f"{arrtool.redact(e)}\n")
        row = f.get("row", "")
        back = "/fix?area=group"
        back = gate_back(f, back)                # 1.3.0: from a review card, back to it
        try:
            svc.relabel_target(row)
            if f.get("confirmed") != "1":
                job_f, fn = {"do": "relabel-preview"}, (lambda: svc.relabel_preview(row))
            else:
                if f.get("understood") != "1":
                    raise ValueError(f"tick \"{RELABEL_UNDERSTOOD}\" first: nothing was changed")
                if not RELABEL_SHOWN_RX.match(f.get("files", "")):
                    raise ValueError(RELABEL_NOT_SHOWN)
                job_f, fn = {"do": "relabel", "refs": fix_row_refs([row], svc.relabel_rows())}, \
                    (lambda: svc.relabel_apply(row, f))
            if not html_:
                return self._send(200, json.dumps(dict({"ok": True}, **fn()) if job_f["do"] == "relabel-preview"
                                                  else fn()), "application/json")
            tok, done = svc.act_start(job_f, back, fn)
            if not done:
                return self._send(303, "working", extra={"Location": f"{ACT_WAIT_PATH}?t={tok}"})
            return self._act_result(svc.act_take(tok))
        except (ValueError, RuntimeError, BlockingIOError, subprocess.TimeoutExpired) as e:
            why = "it took too long; look at the Activity log for what it did" if isinstance(
                e, subprocess.TimeoutExpired) else arrtool.redact(e)
            if html_:
                return self._send(303, "refused", extra={"Location": flash_to(back, "error", svc.flash_error(why))})
            return self._send(429 if isinstance(e, BlockingIOError) else 400, f"{why}\n")

    def _legacygroup_post(self):
        """To fix → Legacy files with a known group → Give the real group… (one row, or the ticked ones): logged in, same
        origin, a page password set. Without confirmed=1: the confirm page from legacy-relabel's dry run. With it:
        legacy-relabel --page --apply --understood. Both run behind the Working… page."""
        svc = self.service
        html_ = "text/html" in (self.headers.get("Accept") or "")
        try:
            got = self._form(RESLABEL_FORM_MAX, pairs=True)
        except ValueError as e:
            return self._send(400, f"{arrtool.redact(e)}\n")
        f = {k: v for k, v in got if k not in ("id", "file")}
        ids = [v for k, v in got if k == "id"][:BULK_HIDE_MAX]
        shown = [v for k, v in got if k == "file"]
        back = "/fix?area=" + ("legacy-risk" if any(i.startswith("legacy-risk:") for i in ids) else "legacy-group")
        back = gate_back(f, back)
        try:
            what = svc.legacygroup_argv(ids)[1]
            if f.get("confirmed") != "1":
                job_f, fn = {"do": "legacygroup-preview"}, (lambda: svc.legacygroup_preview(ids))
            else:
                if f.get("understood") != "1":
                    raise ValueError(f"tick \"{LEGACYGROUP_UNDERSTOOD}\" first: nothing was changed")
                if what["list"] != "finish":
                    files_shown(shown, LEGACYGROUP_FILE_RX, LEGACYGROUP_MAX)     # a list the confirm page didn't make: refused first
                job_f, fn = {"do": "legacygroup", "refs": fix_row_refs(ids, svc.legacy_group_rows())}, \
                    (lambda: svc.legacygroup_apply(ids, f, shown))
            if not html_:
                return self._send(200, json.dumps(dict({"ok": True}, **fn()) if job_f["do"] == "legacygroup-preview"
                                                  else fn()), "application/json")
            tok, done = svc.act_start(job_f, back, fn)
            if not done:
                return self._send(303, "working", extra={"Location": f"{ACT_WAIT_PATH}?t={tok}"})
            return self._act_result(svc.act_take(tok))
        except (ValueError, RuntimeError, BlockingIOError, subprocess.TimeoutExpired) as e:
            why = "it took too long. Look at the Activity log for what it did" if isinstance(
                e, subprocess.TimeoutExpired) else arrtool.redact(e)
            if html_:
                return self._send(303, "refused", extra={"Location": flash_to(back, "error", svc.flash_error(why))})
            return self._send(429 if isinstance(e, BlockingIOError) else 400, f"{why}\n")

    def _remuxlabel_post(self):
        """To fix → Encodes Radarr/Sonarr holds as Remux → Fix the label… (one row, or the section's ticked rows):
        logged in, same origin, a page password set. Without confirmed=1: the confirm page from repair-quality's dry
        run; with it: repair-quality --page --apply --understood. Both run behind the Working… page."""
        svc = self.service
        html_ = "text/html" in (self.headers.get("Accept") or "")
        try:
            got = self._form(RESLABEL_FORM_MAX, pairs=True)
        except ValueError as e:
            return self._send(400, f"{arrtool.redact(e)}\n")
        f = {k: v for k, v in got if k not in ("id", "file")}
        ids = [v for k, v in got if k == "id"][:BULK_HIDE_MAX]
        shown = [v for k, v in got if k == "file"]
        back = "/fix?area=mislabeled-remux"
        back = gate_back(f, back)                # 1.3.0: from a review card, back to it
        try:
            svc.remuxlabel_argv(ids)
            if f.get("confirmed") != "1":
                job_f, fn = {"do": "remuxlabel-preview"}, (lambda: svc.remuxlabel_preview(ids))
            else:
                if f.get("understood") != "1":
                    raise ValueError(f"tick \"{REMUX_LABEL_UNDERSTOOD}\" first: nothing was changed")
                files_shown(shown, arrtool.REMUX_LABEL_FILE_RX, REMUX_LABEL_MAX)       # a list the confirm page didn't make: refused first
                job_f, fn = {"do": "remuxlabel", "refs": fix_row_refs(ids, svc.remuxlabel_rows())}, \
                    (lambda: svc.remuxlabel_apply(ids, f, shown))
            if not html_:
                return self._send(200, json.dumps(dict({"ok": True}, **fn()) if job_f["do"] == "remuxlabel-preview"
                                                  else fn()), "application/json")
            tok, done = svc.act_start(job_f, back, fn)
            if not done:
                return self._send(303, "working", extra={"Location": f"{ACT_WAIT_PATH}?t={tok}"})
            return self._act_result(svc.act_take(tok))
        except (ValueError, RuntimeError, BlockingIOError, subprocess.TimeoutExpired) as e:
            why = "it took too long; look at the Activity log for what it did" if isinstance(
                e, subprocess.TimeoutExpired) else arrtool.redact(e)
            if html_:
                return self._send(303, "refused", extra={"Location": flash_to(back, "error", svc.flash_error(why))})
            return self._send(429 if isinstance(e, BlockingIOError) else 400, f"{why}\n")

    def _reslabel_post(self):
        """To fix → 4K HDR → Set to 1080p… (one row, or the section's ticked rows): logged in, same origin, a page
        password set. Without confirmed=1: the confirm page from fix-resolution-label's dry run; with it:
        fix-resolution-label --apply --understood. Both run behind the Working… page."""
        svc = self.service
        html_ = "text/html" in (self.headers.get("Accept") or "")
        try:
            got = self._form(RESLABEL_FORM_MAX, pairs=True)
        except ValueError as e:
            return self._send(400, f"{arrtool.redact(e)}\n")
        f = {k: v for k, v in got if k not in ("id", "file")}
        ids = [v for k, v in got if k == "id"][:BULK_HIDE_MAX]
        shown = [v for k, v in got if k == "file"]
        back = "/fix?area=hdr"
        back = gate_back(f, back)                # 1.3.0: from a review card, back to it
        try:
            if "all" in f:
                # Set all N to 1080p…: every row the service's own report can set to that size (the ticked boxes
                # of the same form are not used); the confirm page then carries these row ids
                if f["all"] not in [str(r) for r in RESLABEL_ALL]:
                    raise ValueError("all: one of " + ", ".join(f"{r}" for r in RESLABEL_ALL))
                ids = svc.reslabel_all_ids(int(f["all"]))
            svc.reslabel_argv(ids)
            if f.get("confirmed") != "1":
                job_f, fn = {"do": "reslabel-preview"}, (lambda: svc.reslabel_preview(ids))
            else:
                if f.get("understood") != "1":
                    raise ValueError(f"tick \"{RESLABEL_UNDERSTOOD}\" first: nothing was changed")
                files_shown(shown, arrtool.RESLABEL_FILE_RX, RESLABEL_MAX)       # a list the confirm page didn't make: refused first
                job_f, fn = {"do": "reslabel", "refs": fix_row_refs(ids, svc.reslabel_rows())}, \
                    (lambda: svc.reslabel_apply(ids, f, shown))
            if not html_:
                return self._send(200, json.dumps(dict({"ok": True}, **fn()) if job_f["do"] == "reslabel-preview"
                                                  else fn()), "application/json")
            tok, done = svc.act_start(job_f, back, fn)
            if not done:
                return self._send(303, "working", extra={"Location": f"{ACT_WAIT_PATH}?t={tok}"})
            return self._act_result(svc.act_take(tok))
        except (ValueError, RuntimeError, BlockingIOError, subprocess.TimeoutExpired) as e:
            why = "it took too long; look at the Activity log for what it did" if isinstance(
                e, subprocess.TimeoutExpired) else arrtool.redact(e)
            if html_:
                return self._send(303, "refused", extra={"Location": flash_to(back, "error", svc.flash_error(why))})
            return self._send(429 if isinstance(e, BlockingIOError) else 400, f"{why}\n")

    def _replabel_post(self):
        """To fix → Audio language / Files far smaller than usual → Let the upgrade search replace… (one row, or the section's
        ticked rows): logged
        in, same origin, a page password set. Without confirmed=1: the confirm page from relabel-replace's dry run; with
        it: relabel-replace --apply --understood. Both run behind the Working… page."""
        svc = self.service
        html_ = "text/html" in (self.headers.get("Accept") or "")
        try:
            got = self._form(REPLABEL_FORM_MAX, pairs=True)
        except ValueError as e:
            return self._send(400, f"{arrtool.redact(e)}\n")
        f = {k: v for k, v in got if k not in ("id", "file")}
        # a group row's one button (or its tick) names the group: its members' ids, from the service's own list
        ids = svc.fix_group_members([v for k, v in got if k == "id"][:BULK_HIDE_MAX])
        shown = [v for k, v in got if k == "file"]
        # back to the tab the rows came from (Files far smaller than usual, or Audio language)
        back = "/fix?area=size" if ids and all(str(i).startswith("size:") for i in ids) else "/fix?area=language"
        back = gate_back(f, back)                # 1.3.0: from a review card, back to it
        try:
            svc.replabel_argv(ids)
            if f.get("confirmed") != "1":
                job_f, fn = {"do": "replabel-preview"}, (lambda: svc.replabel_preview(ids))
            else:
                if f.get("understood") != "1":
                    raise ValueError(f"tick \"{REPLABEL_UNDERSTOOD}\" first: nothing was changed")
                replabel_shown(shown)              # a list the confirm page didn't make: refused before anything runs
                job_f, fn = {"do": "replabel", "refs": fix_row_refs(ids, svc.replabel_rows())}, \
                    (lambda: svc.replabel_apply(ids, f, shown))
            if not html_:
                return self._send(200, json.dumps(dict({"ok": True}, **fn()) if job_f["do"] == "replabel-preview"
                                                  else fn()), "application/json")
            tok, done = svc.act_start(job_f, back, fn)
            if not done:
                return self._send(303, "working", extra={"Location": f"{ACT_WAIT_PATH}?t={tok}"})
            return self._act_result(svc.act_take(tok))
        except (ValueError, RuntimeError, BlockingIOError, subprocess.TimeoutExpired) as e:
            why = "it took too long; look at the Activity log for what it did" if isinstance(
                e, subprocess.TimeoutExpired) else arrtool.redact(e)
            if html_:
                return self._send(303, "refused", extra={"Location": flash_to(back, "error", svc.flash_error(why))})
            return self._send(429 if isinstance(e, BlockingIOError) else 400, f"{why}\n")

    def _realow_post(self):
        """To fix → Dubbed / Foreign-language → Let the upgrade search replace… for a real release group (one row):
        logged in, same origin, a page password set. Without confirmed=1: the confirm page from relabel-real's dry
        run; with it: relabel-real --apply --understood, only while the writer switch is on. Both behind the
        Working… page."""
        svc = self.service
        html_ = "text/html" in (self.headers.get("Accept") or "")
        try:
            got = self._form(REALLOW_FORM_MAX, pairs=True)
        except ValueError as e:
            return self._send(400, f"{arrtool.redact(e)}\n")
        f = {k: v for k, v in got if k not in ("id", "file")}
        # a group row's one button (or its tick) names the group: its members' ids, from the service's own list
        # (1.1.2, 74: Audio language's "just not first" group)
        ids = svc.fix_group_members([v for k, v in got if k == "id"][:BULK_HIDE_MAX])
        shown = [v for k, v in got if k == "file"]
        back = replabel_back(ids)
        back = gate_back(f, back)                # 1.3.0: from a review card, back to it
        try:
            svc.realow_argv(ids)
            if f.get("confirmed") != "1":
                job_f, fn = {"do": "realow-preview"}, (lambda: svc.realow_preview(ids))
            else:
                if f.get("understood") != "1":
                    raise ValueError(f"tick \"{REALLOW_UNDERSTOOD}\" first: nothing was changed")
                if not arrtool.realow_on(svc.cfg or {}):
                    raise ValueError(arrtool.REALLOW_OFF)
                realow_shown(shown)                # a list the confirm page didn't make: refused before anything runs
                job_f, fn = {"do": "realow", "refs": fix_row_refs(ids, svc.realow_rows())}, \
                    (lambda: svc.realow_apply(ids, f, shown))
            if not html_:
                return self._send(200, json.dumps(dict({"ok": True}, **fn()) if job_f["do"] == "realow-preview"
                                                  else fn()), "application/json")
            tok, done = svc.act_start(job_f, back, fn)
            if not done:
                return self._send(303, "working", extra={"Location": f"{ACT_WAIT_PATH}?t={tok}"})
            return self._act_result(svc.act_take(tok))
        except (ValueError, RuntimeError, BlockingIOError, subprocess.TimeoutExpired) as e:
            why = "it took too long; look at the Activity log for what it did" if isinstance(
                e, subprocess.TimeoutExpired) else arrtool.redact(e)
            if html_:
                return self._send(303, "refused", extra={"Location": flash_to(back, "error", svc.flash_error(why))})
            return self._send(429 if isinstance(e, BlockingIOError) else 400, f"{why}\n")

    def _ls_preview_post(self):
        """Leaving Soon → Preview now (LS_PREVIEW_POST, 1.3.0): no field; it runs `leaving-soon` without --apply (ls_preview_run)"""
        svc, html_ = self.service, "text/html" in (self.headers.get("Accept") or "")
        try:
            if self._form():
                raise ValueError(STALE_FORM)
            fn = (lambda: ls_preview_run(svc))
            if not html_:
                return self._send(200, json.dumps(fn()), "application/json")
            tok, done = svc.act_start({"do": "ls-preview"}, "/leaving-soon#ls-preview", fn)
            if not done:
                return self._send(303, "working", extra={"Location": f"{ACT_WAIT_PATH}?t={tok}"})
            return self._act_result(svc.act_take(tok))
        except (ValueError, RuntimeError, BlockingIOError, subprocess.TimeoutExpired) as e:
            why = arrtool.redact(e)
            if html_:
                return self._send(303, "refused", extra={"Location": flash_to("/leaving-soon", "error", svc.flash_error(why))})
            return self._send(400, f"{why}\n")

    def _sweep_try_post(self):
        """Upgrade search → Try 10 titles… (SWEEP_TRY_POST, 1.3.0): the owner's login, same origin only. A fixed shape: nothing, for
        the list (a dry run behind the Working… page, then the confirm that names the titles), or at, the keys and confirmed=1: then
        exactly those are searched once (sweep_try_start)"""
        svc = self.service
        html_ = "text/html" in (self.headers.get("Accept") or "")
        try:
            got = self._form(4096, pairs=True)
            keys = [v for k, v in got if k == "key"]
            f = {k: v for k, v in got if k != "key"}
            if set(f) - {"at", "confirmed"} or len(got) != len(f) + len(keys) or f.get("confirmed", "1") != "1" or \
                    bool(f.get("confirmed")) != bool(keys):
                raise ValueError(STALE_FORM)
            if f.get("confirmed") != "1":
                why = sweep_try_refusal(svc)
                if why:
                    raise ValueError(why)
                fn = (lambda: sweep_try_list(svc))
                if not html_:
                    return self._send(200, json.dumps(fn()), "application/json")
                tok, done = svc.act_start({"do": "sweep-try-preview"}, SWEEP_TRY_BACK, fn)
                if not done:
                    return self._send(303, "working", extra={"Location": f"{ACT_WAIT_PATH}?t={tok}"})
                return self._act_result(svc.act_take(tok))
            msg = sweep_try_start(svc, f.get("at", ""), keys)
            if not html_:
                return self._send(200, json.dumps({"ok": True, "message": msg}), "application/json")
            return self._send(303, "started", extra={"Location": flash_to("/search", "msg", svc.flash_error(msg)) + "#try"})
        except (ValueError, RuntimeError, BlockingIOError, OSError, subprocess.TimeoutExpired) as e:
            why = arrtool.redact(e)
            if html_:
                return self._send(303, "refused", extra={"Location": flash_to("/search", "error", svc.flash_error(why)) + "#try"})
            return self._send(400, f"{why}\n")

    def _search_first_post(self):
        """Upgrade search → Searched first (SEARCH_FIRST_POST): logged in as the owner, same origin only (never a
        bearer token). A fixed shape: lib (a library the upgrade search searches), do (first / unfirst) and seen (the
        fingerprint of sweep.library_priority the page showed). Without confirmed=1: the plain confirm page, nothing
        written; with it: Service.search_first_save, then back to /search#searched-first"""
        svc = self.service
        html_ = "text/html" in (self.headers.get("Accept") or "")
        try:
            if not svc.auth_on():
                raise ValueError(NOPASS_TIP_CONFIG)
            f = self._form(1024)
            if set(f) - {"lib", "do", "seen", "confirmed"} or f.get("do") not in SEARCH_FIRST_DOS or \
                    not arrtool.INSTANCE_NAME_RX.match(f.get("lib") or "") or \
                    not SEARCH_FIRST_SEEN_RX.match(f.get("seen") or ""):
                raise ValueError(STALE_FORM)
            lib, do, seen = f["lib"], f["do"], f["seen"]
            if f.get("confirmed") != "1":
                if search_first_seen(svc.cfg) != seen:
                    raise ValueError(SEARCH_FIRST_STALE)
                page_ = search_first_confirm(svc.cfg, lib, do, seen)
                if not html_:
                    new, changed = search_first_new(svc.cfg, lib, do)
                    return self._send(200, json.dumps({"ok": True, "library_priority": new, "changes": changed}),
                                      "application/json")
                self._readable = True
                return self._send(200, page_, "text/html; charset=utf-8")
            msg = svc.search_first_save(lib, do, seen)
            if not html_:
                return self._send(200, json.dumps({"ok": True, "message": msg}), "application/json")
            return self._send(303, "saved", extra={"Location": flash_to("/search", "msg", svc.flash_error(msg))
                                                   + "#searched-first"})
        except (ValueError, OSError) as e:
            why = arrtool.redact(e)
            if html_:
                return self._send(303, "refused", extra={"Location": flash_to("/search", "error",
                                                                              svc.flash_error(why)) + "#searched-first"})
            return self._send(400, f"{why}\n")

    def _fix_bulk_act_post(self):
        """To fix → a section's bar → Search the ticked… and its kin (FIX_BULK_ACTS): logged in, same origin, a page
        password set. Without confirmed=1: the confirm page listing every command (read from this service's own To fix
        list, nothing sent); with it: each command sent as the single one (Service.act), behind the Working… page."""
        svc = self.service
        html_ = "text/html" in (self.headers.get("Accept") or "")
        try:
            got = self._form(FIX_BULK_ACT_FORM_MAX, pairs=True)
        except ValueError as e:
            return self._send(400, f"{arrtool.redact(e)}\n")
        f = {k: v for k, v in got if k not in ("id", "cmd")}
        ids = [v for k, v in got if k == "id"]
        back = fix_list_back(f.get("back")) or (f["back"] if WANTED_BACK_RX.match(f.get("back") or "") else
                                                "/wanted" if any(i.startswith("wanted:") for i in ids) else "/fix")   # M7-6
        kind = f.get("kind", "")
        if kind not in FIX_BULK_REPORT_ONLY_KINDS and svc.report_only_on():
            # Report only: every bulk kind that sends to an app is refused, the confirm page included (Skip only
            # hides rows in this tool and still works)
            return self._refused_page(409, REPORT_ONLY_REFUSAL, back="/settings?tab=general#report-only")
        try:
            if kind not in FIX_BULK_ACTS:
                raise ValueError(STALE_FORM)
            if f.get("confirmed") != "1":
                if not ids and html_:
                    return self._send(303, "nothing", extra={"Location": flash_to(back, "note", svc.flash_error(
                        FIX_BULK_NONE))})
                p = svc.fix_bulk_plan(kind, ids)
                if not p["cmds"]:
                    raise ValueError("nothing to send: " + (left_out_words([("", t, w) for t, w in p["left"]])
                                                            or "no ticked row offers it"))
                if not html_:
                    return self._send(200, json.dumps({"ok": True, "commands": [
                        dict(f_, row=r) for r, _t, _l, f_ in p["cmds"]], "left": p["left"], "over": p["over"]}),
                        "application/json")
                self._readable = True
                return self._send(200, render_fix_bulk_confirm(p, back), "text/html; charset=utf-8")
            only = [v for k, v in got if k == "cmd"]
            ticks = fix_bulk_ticks(kind)
            if ticks and f.get("understood") != "1":
                # confirmed=1 alone isn't enough: the confirm page again, as it listed, with one line saying why
                keys = fix_bulk_only(kind, only, FIX_BULK_UNTICKED)
                if not html_:
                    raise ValueError(FIX_BULK_UNTICKED)
                p = svc.fix_bulk_plan(kind, ids, only=keys)
                if not p["cmds"]:
                    raise ValueError(FIX_BULK_UNTICKED)
                self._readable = True
                return self._send(200, render_fix_bulk_confirm(p, back, error=FIX_BULK_UNTICKED),
                                  "text/html; charset=utf-8")
            job_f = {"do": "fix-bulk", "kind": kind}
            fn = (lambda: svc.fix_bulk_send(kind, ids, only, back, understood=ticks))
            if not html_:
                return self._send(200, json.dumps(fn()), "application/json")
            # R2 S02-R2-07: the result comes back inside the section the rows were ticked in, open (at=)
            tok, done = svc.act_start(job_f, fix_bulk_at(back, ids), fn)
            if not done:
                return self._send(303, "working", extra={"Location": f"{ACT_WAIT_PATH}?t={tok}"})
            return self._act_result(svc.act_take(tok))
        except (ValueError, RuntimeError, BlockingIOError, subprocess.TimeoutExpired) as e:
            why = "it took too long; look at the Activity log for what it sent" if isinstance(
                e, subprocess.TimeoutExpired) else arrtool.redact(e)
            if html_:
                return self._send(303, "refused", extra={"Location": flash_to(back, "error", svc.flash_error(why))})
            return self._send(429 if isinstance(e, BlockingIOError) else 400, f"{why}\n")

    def _apps_recs(self):
        """Apps → Recommendations' data, or None when it can't be worked out (the rest of the page still shows)"""
        fn = getattr(self.service, "app_recs", None)
        if fn is None:
            return None
        try:
            return fn()
        except Exception as e:                # noqa: BLE001  a page aid: never a 500 on Apps
            try:
                self.service.log("service").write(f"{self.service.clock():%m-%d %H:%M} Apps → Recommendations "
                                                  f"not shown: {arrtool.redact(e)[:200]}\n")
            except Exception:                 # noqa: BLE001
                pass
            return None

    def _rec_post(self):
        """Apps → Recommendations' "This is mine, stop telling me" / Show again: key (one of REC_KEYS) and hide
        ("1" or "0") only; the page's own state, never an app"""
        try:
            f = self._form()
            extra = sorted(k for k in f if k not in ("key", "hide"))
            if extra or f.get("hide") not in ("0", "1") or not REC_KEY_RX.match(f.get("key", "")):
                raise ValueError(STALE_FORM)
            name = self.service.rec_hide(f["key"], f["hide"] == "1")
        except (ValueError, KeyError, OSError) as e:
            return self._refused_page(400, arrtool.redact(e), "/apps")
        words = (f"Hidden: {name} is yours, so Apps stops recommending it. Show it again from Recommendations → "
                 "Hidden." if f["hide"] == "1" else f"Shown again: {name} is back under Recommendations.")
        return self._send(303, "ok", extra={"Location": flash_to("/apps", "msg", self.service.flash_error(words))})

    def _apps_bulk_box(self, rep):
        """Apps → Same fix in several libraries, and the presses of the last 7 days with their Undo all"""
        svc = self.service
        try:
            led, _ = decisions_read(svc.state_dir)
            since = iso(svc.clock() - datetime.timedelta(days=7))
            presses = apps_presses_open(svc, since)
            groups = apps_bulk_groups(rep, svc.libs())
            return apps_bulk_box(groups, led, presses, svc.clock(), fixes_set_back(svc) if groups else {}, rep)
        except Exception as e:                     # noqa: BLE001  the rest of Apps still shows
            svc.log("service").write(f"Apps: the Same fix box failed: {arrtool.redact(repr(e))[:200]}\n")
            return ""

    def _bulk_setup_post(self, path):
        """Apps → Apply to N libraries… and Undo all from this press…, and Recommended setup's Apply the ticked… and
        Check my setup again: logged in, same origin, a page password set (they reach the arrs). The first press shows
        the confirm page (Apply to all's behind the Working… page: it reads each library); the confirm's button runs
        it, behind the Working… page, and the result lists each library's or row's outcome"""
        svc = self.service
        html_ = "text/html" in (self.headers.get("Accept") or "")
        back = RECOMMEND_PATH if path == RECOMMEND_POST else "/apps"
        try:
            got = self._form(RECOMMEND_FORM_MAX if path == RECOMMEND_POST else APPS_BULK_FORM_MAX, pairs=True)
        except ValueError as e:
            return self._send(400, f"{arrtool.redact(e)}\n")
        f = dict(got)

        def multi(k):
            return [v for k_, v in got if k_ == k]
        if path == RECOMMEND_POST and f.get("op") not in ("recheck", "offer") and svc.report_only_on():
            # Report only: Apply the ticked… changes apps and the config; Check my setup again only reads, and Offer it
            # again only takes a line out of this page's own ledger
            return self._refused_page(409, REPORT_ONLY_REFUSAL, back="/settings?tab=general#report-only")
        try:
            if path == RECOMMEND_POST and f.get("op") == "recheck":
                recs = recommendations(svc)
                led, _ = decisions_read(svc.state_dir)
                # a value the owner set on their own: kept, and noted once in the ledger (never "corrected")
                own = [{"id": r["id"], "state": "custom", "fp": r["fp"], "what": r["what"]} for r in recs
                       if r.get("custom") and (((led.get("items") or {}).get(r["id"]) or {}).get("fp") != r["fp"])]
                decisions_record(svc.state_dir, own, svc.clock(), via="recheck")
                decisions_mark_seen(svc.state_dir, recommend_open(svc, recs), svc.clock())
                try:
                    svc.run_now("fleet")           # read-only: the Apps rows are read again for the next look
                    more = " The Apps check runs again now (it only reads); check again after it to see its result."
                except (ValueError, AttributeError):
                    more = ""
                n = len(recommend_open(svc, recs))
                msg = f"Checked: {plural(n, 'recommendation')} open." + more
                if not html_:
                    return self._send(200, json.dumps({"ok": True, "message": msg}), "application/json")
                return self._send(303, "ok", extra={"Location": flash_to(RECOMMEND_PATH + "?new=1", "msg",
                                                                         svc.flash_error(msg))})
            if path == RECOMMEND_POST and f.get("op") == "offer":
                if sorted(k for k, _v in got) != ["id", "op"]:          # exactly these two, once each
                    raise ValueError(STALE_FORM)
                what = decisions_reoffer(svc.state_dir, f["id"], svc.clock())
                still = any(r["id"] == f["id"] for r in recommend_open(svc))
                msg = f"Offered again: {what or f['id']}." + (
                    "" if still else " There is nothing to change for it at the moment; it shows when there is.")
                if not html_:
                    return self._send(200, json.dumps({"ok": True, "message": msg}), "application/json")
                return self._send(303, "ok", extra={"Location": flash_to(RECOMMEND_PATH, "msg", svc.flash_error(msg))})
            if not svc.auth_on():
                raise ValueError("Set a page password on Settings first: these buttons reach Radarr and Sonarr")
            if path == APPS_BULK_POST:
                kind, libs_ = f.get("kind", ""), multi("lib")
                apps_bulk_pick(svc, kind, libs_)           # refused here, before anything is read or sent
                if f.get("confirmed") != "1":
                    job_f, fn = {"do": "apps-bulk-preview"}, (lambda: apps_bulk_preview(svc, kind, libs_))
                else:
                    now = svc.clock()
                    with svc.lock:
                        last = svc.act_at.get(("apps-bulk", kind))
                        if last is not None and (now - last).total_seconds() < ACT_EVERY:
                            raise BlockingIOError(too_soon_words("Apply to all", last))
                        svc.act_at[("apps-bulk", kind)] = now
                    job_f, fn = {"do": "apps-bulk"}, (lambda: apps_bulk_apply(svc, kind, libs_))
            elif path == APPS_UNDO_ALL_POST:
                pid = f.get("press", "")
                press, acts, left = apps_undo_plan(svc, pid)
                if not acts:
                    raise ValueError("nothing to put back: each library was changed again since, or put back already")
                if f.get("confirmed") != "1":
                    self._readable = True
                    text = apps_undo_all_confirm(press, acts, left)
                    return self._send(200, render_confirm("Confirm", text, APPS_UNDO_ALL_POST, {"press": pid},
                                                          "Put them back", "/apps#changed", **text.slots),
                                      "text/html; charset=utf-8")
                job_f, fn = {"do": "apps-undo-all"}, (lambda: apps_undo_all(svc, pid))
            else:
                if f.get("op") != "apply":
                    raise ValueError(STALE_FORM)
                if f.get("confirmed") != "1":
                    picks, shown = multi("rec"), multi("shown")
                    declined = [x for x in shown if x not in picks] + multi("quiet")
                    tick, dec, left = recommend_pick(svc, picks, declined)
                    if not tick and not dec:
                        raise ValueError("Tick at least one recommendation first: nothing was changed")
                    text, writer = recommend_confirm(tick, dec, left)
                    self._readable = True
                    fields = {"op": "apply", "picks": ",".join(r["id"] for r in tick),
                              "declined": ",".join(r["id"] for r in dec)}
                    return self._send(200, render_confirm(
                        "Confirm", text, RECOMMEND_POST, fields,
                        f"Apply {recommend_count_words(tick)}" if tick else "Note them as declined", RECOMMEND_PATH,
                        danger=writer, check=RECOMMEND_UNDERSTOOD if writer else None, **text.slots),
                        "text/html; charset=utf-8")
                split = lambda v: [x for x in str(v or "").split(",") if x]                  # noqa: E731
                tick, dec, _ = recommend_pick(svc, split(f.get("picks")), split(f.get("declined")))
                if not tick and not dec:
                    raise ValueError("nothing left to apply: each one is done or changed since the page was drawn")
                understood = f.get("understood") == "1"
                if any(r["writer"] for r in tick) and not understood:
                    raise ValueError(f"tick \"{RECOMMEND_UNDERSTOOD}\" first: nothing was changed")
                job_f, fn = {"do": "recommend-apply"}, (lambda: recommend_apply(svc, tick, dec, understood))
            if not html_:
                res = fn()
                svc.slow_recheck(job_f, res)
                return self._send(200, json.dumps(res, default=str), "application/json")
            tok, done = svc.act_start(job_f, back, fn)
            if not done:
                return self._send(303, "working", extra={"Location": f"{ACT_WAIT_PATH}?t={tok}"})
            return self._act_result(svc.act_take(tok))
        except (ValueError, RuntimeError, BlockingIOError, subprocess.TimeoutExpired, OSError) as e:
            why = "it took too long; see Apps → Changed from this page" if isinstance(
                e, subprocess.TimeoutExpired) else arrtool.redact(e)
            if html_:
                return self._send(303, "refused", extra={"Location": flash_to(back, "error", svc.flash_error(why))})
            return self._send(429 if isinstance(e, BlockingIOError) else 400, f"{why}\n")

    def _bulk_setup_result(self, job):
        """a finished Apply to all / Undo all / Recommended setup job, for the browser: its confirm page or its result
        page. None for any other job"""
        svc = self.service
        do, res = job["f"].get("do"), job.get("res") or {}
        if do == "apps-bulk-preview":
            text, todo = apps_bulk_confirm(res)
            if not todo:
                return self._send(303, "nothing", extra={"Location": flash_to("/apps", "note", svc.flash_error(
                    "Nothing to change: every library ticked already has it, or can't be read now."))})
            self._readable = True
            return self._send(200, render_confirm("Confirm", text, APPS_BULK_POST, {"kind": res["kind"]},
                                                  "Apply to the ticked libraries", "/apps#bulk", form_id="bulkf",
                                                  **text.slots), "text/html; charset=utf-8")
        if do in ("apps-bulk", "apps-undo-all"):
            self._readable = True
            return self._send(200, render_apps_bulk_result(res, undo_done=do == "apps-undo-all"),
                              "text/html; charset=utf-8")
        if do == "recommend-apply":
            self._readable = True
            return self._send(200, render_recommend_result(res), "text/html; charset=utf-8")
        return None

    def _queue_look_post(self):
        """Queue and Strikes → Check now: same origin, the owner's login. The form says only which page to come back to"""
        svc = self.service
        try:
            back = self._form().get("back") or ""
        except ValueError as e:
            return self._send(400, f"{arrtool.redact(e)}\n")
        back = back if back == "/queue/strikes" or QUEUE_BACK_RX.match(back) else "/queue"
        try:
            if "text/html" not in (self.headers.get("Accept") or ""):
                return self._send(200, json.dumps(svc.queue_look()), "application/json")
            tok, done = svc.act_start({"do": "queue-look"}, back, svc.queue_look)
        except (ValueError, RuntimeError, BlockingIOError, subprocess.TimeoutExpired) as e:
            why = act_error_words({"do": "queue-look"}, e)
            if "text/html" in (self.headers.get("Accept") or ""):
                return self._send(303, "refused", extra={"Location": flash_to(back, "error", svc.flash_error(why))})
            return self._send(429 if isinstance(e, BlockingIOError) else 400, f"{why}\n")
        if not done:
            return self._send(303, "working", extra={"Location": f"{ACT_WAIT_PATH}?t={tok}"})
        return self._act_result(svc.act_take(tok))

    def _queue_bulk_post(self):
        """Queue → Remove the N flagged downloads…: logged in, same origin, a page password set. Without confirmed=1:
        the confirm page from queue-clean --preview; with it: queue-clean --apply --only-ids (the confirm's ids).
        Both run behind the Working… page."""
        svc = self.service
        html_ = "text/html" in (self.headers.get("Accept") or "")
        try:
            got = self._form(QUEUE_BULK_FORM_MAX, pairs=True)
        except ValueError as e:
            return self._send(400, f"{arrtool.redact(e)}\n")
        f = {k: v for k, v in got if k != "id"}
        ids = [v for k, v in got if k == "id"]
        try:
            if f.get("confirmed") != "1":
                if svc.queue_bulk_off():
                    raise ValueError(f"Remove the flagged downloads is off: {svc.queue_bulk_off()}")
                job_f, fn = {"do": "queue-bulk-preview"}, svc.queue_bulk_preview
            else:
                args = svc.queue_bulk_ids(ids, f)
                job_f, fn = {"do": "queue-bulk"}, (lambda: svc.queue_bulk(args))
            if not html_:
                res = fn()
                return self._send(200, json.dumps(dict({"ok": True}, **res) if job_f["do"] == "queue-bulk-preview"
                                                  else res), "application/json")
            tok, done = svc.act_start(job_f, "/queue", fn)
            if not done:
                return self._send(303, "working", extra={"Location": f"{ACT_WAIT_PATH}?t={tok}"})
            return self._act_result(svc.act_take(tok))
        except (ValueError, RuntimeError, BlockingIOError, subprocess.TimeoutExpired) as e:
            why = "it took too long; see the Activity log (Queue cleaning) and Radarr/Sonarr's queue" if isinstance(
                e, subprocess.TimeoutExpired) else arrtool.redact(e)
            if html_:
                return self._send(303, "refused", extra={"Location": flash_to("/queue", "error", svc.flash_error(why))})
            return self._send(429 if isinstance(e, BlockingIOError) else 400, f"{why}\n")

    def _search_undo_get(self, q):
        """GET /undo/search-run?journal=NAME: undo-search-run's dry run (sends nothing) behind the Working… page, then
        the red confirm. The name must be an upgrade-search run's journal our own journals folder lists"""
        svc = self.service
        name = str(q.get("journal") or "")[:80]
        try:
            name = svc.search_undo_journal(name)
            tok, done = svc.act_start({"do": "search-undo-preview"}, UNDO_LIST_PATH,
                                      lambda: svc.search_undo_preview(name))
        except (ValueError, RuntimeError, BlockingIOError) as e:
            return self._send(303, "refused", extra={"Location": flash_to(UNDO_LIST_PATH, "error",
                                                                          svc.flash_error(arrtool.redact(e)))})
        if not done:
            return self._send(303, "working", extra={"Location": f"{ACT_WAIT_PATH}?t={tok}"})
        return self._act_result(svc.act_take(tok))

    def _search_undo_post(self):
        """Undo this search run…'s confirm: logged in, same origin, a page password set, confirmed=1 and the tick box;
        then undo-search-run --apply --understood with the confirm's ids, behind the Working… page. A POST without
        confirmed is refused: the dry run is the page's GET"""
        svc = self.service
        html_ = "text/html" in (self.headers.get("Accept") or "")
        try:
            got = self._form(SEARCH_UNDO_FORM_MAX, pairs=True)
        except ValueError as e:
            return self._send(400, f"{arrtool.redact(e)}\n")
        f = {k: v for k, v in got if k != "id"}
        ids = [v for k, v in got if k == "id"]
        try:
            if f.get("confirmed") != "1":
                raise ValueError("open Undo → Undo this search run… first: its confirm page lists what would go")
            args = svc.search_undo_args(f.get("journal", ""), ids, f)
            fn = (lambda: svc.search_undo(args))
            if not html_:
                return self._send(200, json.dumps(fn()), "application/json")
            tok, done = svc.act_start({"do": "search-undo"}, UNDO_LIST_PATH, fn)
            if not done:
                return self._send(303, "working", extra={"Location": f"{ACT_WAIT_PATH}?t={tok}"})
            return self._act_result(svc.act_take(tok))
        except (ValueError, RuntimeError, BlockingIOError, subprocess.TimeoutExpired) as e:
            why = "it took too long; see the Activity log (Upgrade search undo) and Radarr/Sonarr's queue" if \
                isinstance(e, subprocess.TimeoutExpired) else arrtool.redact(e)
            if html_:
                return self._send(303, "refused", extra={"Location": flash_to(UNDO_LIST_PATH, "error",
                                                                              svc.flash_error(why))})
            return self._send(429 if isinstance(e, BlockingIOError) else 400, f"{why}\n")

    def _ls_delete_post(self):
        """Leaving Soon's Delete ticked… and Clear in Seerr…: logged in, same origin, a page
        password set; the confirm page (ls-delete --preview) first, then ls-delete with the ticked boxes"""
        svc = self.service
        html_ = "text/html" in (self.headers.get("Accept") or "")
        try:
            got = self._form(ACT_FORM_MAX, pairs=True)
        except ValueError as e:
            return self._send(400, f"{arrtool.redact(e)}\n")
        f = {k: v for k, v in got if k not in ("sel", "seasons")}
        sels, shown = ([v for k, v in got if k == want] for want in ("sel", "seasons"))
        try:
            if not svc.auth_on():
                raise ValueError("Set a page password on Settings first: this button deletes files")
            args = svc.ls_delete_args(f.get("op", ""), sels, shown)
            if f.get("confirmed") != "1":
                p = svc.ls_delete_preview(args)
                if not html_:
                    return self._send(200, json.dumps({"ok": True, "preview": p}), "application/json")
                self._readable = True
                return self._send(200, render_ls_delete_confirm(f.get("op"), p, [a[6:] for a in args
                                                                                if a.startswith("--sel=")],
                                                                bool((svc.cfg or {}).get("seerr"))),
                                  "text/html; charset=utf-8")
            res = svc.ls_delete(args, f)
        except (ValueError, RuntimeError, BlockingIOError, subprocess.TimeoutExpired) as e:
            why = "it took too long; Radarr/Sonarr may still be working on it (see the Activity log)" if isinstance(
                e, subprocess.TimeoutExpired) else arrtool.redact(e)
            if html_:
                return self._send(303, "refused", extra={"Location": back_with("/leaving-soon", "error",
                                                                               svc.flash_error(why))})
            return self._send(429 if isinstance(e, BlockingIOError) else 400, f"{why}\n")
        if not html_:
            return self._send(200, json.dumps(res), "application/json")
        return self._send(303, "ok", extra={"Location": back_with("/leaving-soon", "msg",
                                                                  svc.flash_error(str(res.get("message"))))})

    def _multipart(self, limit):
        """a multipart/form-data body -> ({field: text}, {field: bytes of the file}). Parsed in memory only (the
        standard library's email parser); never written to disk"""
        import email.parser, email.policy
        if self.headers.get("Transfer-Encoding"):
            self.close_connection = True
            raise ValueError("send the form with a Content-Length")
        ctype = self.headers.get("Content-Type") or ""
        if not ctype.lower().startswith("multipart/form-data") or "boundary=" not in ctype:
            raise ValueError("send the file as multipart/form-data")
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise ValueError("bad Content-Length")
        if not 0 < n <= limit:
            self.close_connection = True
            raise ValueError("the file is too large (1 MB, 8 MB for a database)")
        body = self._read_body(n)
        msg = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(
            b"Content-Type: " + ctype.encode("latin-1", "replace") + b"\r\n\r\n" + body)
        if not msg.is_multipart():
            raise ValueError("send the file as multipart/form-data")
        fields, files = {}, {}
        for part in list(msg.iter_parts())[:20]:
            name = part.get_param("name", header="content-disposition")
            if not name or len(str(name)) > 40:
                continue
            data = part.get_payload(decode=True) or b""
            if part.get_param("filename", header="content-disposition") is not None:
                files[str(name)] = data
            else:
                fields[str(name)] = data.decode("utf-8", "replace")[:4096]
        return fields, files

    def _import_post(self, path):
        """Settings → Import: Read the file (arrtool parses it; nothing is written but the proposal) and Stage these
        (the proposal into /config/pending, the Changes page's usual path). Never an arr call"""
        svc = self.service
        back = "/settings?tab=import"
        try:
            if path == IMPORT_POST:
                f, files = self._multipart(IMPORT_FORM_MAX)
                rec = svc.import_preview(f.get("source", ""), files.get("file") or b"", f)
                r = rec["result"]
                msg = (f"Read the {arrtool.IMPORT_LABEL[rec['source']]} file: "
                       f"{plural(len(r.get('mapped') or []), 'setting')} mapped, "
                       f"{len(r.get('unmapped') or [])} couldn't be mapped. Nothing was changed: read the proposal "
                       "below, then Stage these.")
            else:
                got = self._form(4096, pairs=True)
                f = dict(got)
                msg = "Staged on Changes: " + svc.stage_import(f, {v for k, v in got if k == "part"}) + \
                    ". Plan, read it, then Apply to make it real."
                back = "/changes"
        except ValueError as e:
            return self._send(303, "refused", extra={"Location": back_with("/settings?tab=import", "error",
                                                                           svc.flash_error(str(e)))})
        return self._send(303, "ok", extra={"Location": back_with(back, "msg", svc.flash_error(msg))})

    def _form(self, limit=4096, pairs=False, blanks=False):
        """the POSTed form as a dict (pairs=True: the list of (name, value), for a field sent more than once). limit:
        4096 bytes, more only where an endpoint needs it (the bulk staging form, the profile form). blanks: an emptied
        field comes as "" instead of not at all (Settings: emptying a field puts its default back)"""
        if self.headers.get("Transfer-Encoding"):
            # a chunked body would read as an empty form; refused instead, and the connection is never reused
            self.close_connection = True
            raise ValueError("send the form with a Content-Length")
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise ValueError("bad Content-Length")
        if not 0 <= n <= limit:         # read(-1) read until the client closed the connection: no limit at all
            raise ValueError("request too large")
        got = urllib.parse.parse_qsl(self._read_body(n).decode("utf-8", "replace"), keep_blank_values=blanks) \
            if n else []
        return got if pairs else dict(got)

    def _stop_checking_post(self, f, html_):
        """Apps → Stop checking (an unreachable archived library out of this tool's own config) and its undo (the
        backup it made). 1.3.0 (X11-4, the owner's yes of 2026-12-29): the confirm page is amber without a tick box, like
        Remove… on Settings → Libraries: a config backup brings the library back."""
        svc = self.service
        n, undo = f.get("instance", ""), f.get("section") == "stop_checking_undo"
        back = f.get("back") if f.get("back") in UNDO_BACKS else ""      # pressed on the Undo list: back there
        try:
            if undo:
                svc._stop_backup(n, f.get("backup", ""))
            else:
                svc.stop_checking_check(n)
            if f.get("confirmed") != "1":
                if not html_:
                    raise ValueError("add confirmed=1 to save: nothing was changed")
                self._readable = True
                if undo:
                    body = f"<h2>Put {_e(n)} back in the config?</h2>"
                    slots = {"does": f"Optimizearr starts reading {_e(n)} again: its settings go back to how they were "
                                     "before Stop checking.",
                             "keeps": "Everything else in Optimizearr's settings, and the app itself: nothing in it "
                                      "changes.",
                             "undo": f"press Stop checking… on {_e(n)} again.",
                             "detail": f"The backup is <code>state/config-backups/{_e(f.get('backup'))}</code>."}
                else:
                    going = svc.stop_checking_keys(n)
                    body = (f"<h2>Stop checking {_e(n)}?</h2><div class='banner warn' role=alert><b>{_e(n)} is taken "
                            "out of Optimizearr's settings.</b> No job reads it again and it leaves this page.</div>")
                    slots = {"does": f"Optimizearr stops reading {_e(n)}: it is taken out of its own settings{_e(library_goes_with(svc.cfg, n))}." + (
                                 " Its saved " + ("key is" if len(going) == 1 else "keys are") + " removed from "
                                 "Settings → Keys too: " + _e(", ".join(going)) + "." if going else ""),
                             "keeps": "The app itself: nothing in it is touched. Every other library.",
                             "undo": "Apps → Changed from this page puts it back, while nothing else in the settings "
                                     "has changed." + (" The removed saved " + ("key isn't" if len(going) == 1 else
                                                                               "keys aren't") + " in that backup: "
                                                      "save " + ("it" if len(going) == 1 else "them") + " again on "
                                                      "Settings → Keys." if going else ""),
                             "detail": "The old settings are kept in <code>state/config-backups/instances-&lt;date-"
                                       "time&gt;.json</code> (the name is shown after)."}
                return self._send(200, render_confirm(
                    "Confirm", body, CONFIG_POST, {**{k: f[k] for k in ("section", "instance", "backup") if f.get(k)},
                                                 **({"back": back} if back else {})},
                    "Put it back" if undo else f"Stop checking {n}", back or "/apps",
                    tone=None if undo else "warn", **slots), "text/html; charset=utf-8")
            if undo:
                msg = svc.stop_checking_undo(n, f.get("backup", ""))
            else:
                b, gone = svc.stop_checking(n)
                msg = f"Stopped checking {n}" + (f", and removed {', '.join(gone)} from Settings → Keys" if gone
                                                 else "") + \
                      f". The old config is state/config-backups/{b}; Undo is under Changed from this page."
            svc.recheck_after("section", f.get("section"), scope=n)
        except (ValueError, OSError) as e:
            if html_:
                return self._send(303, "refused", extra={"Location": back_with(back or "/apps", "error",
                                                                               svc.flash_error(str(e)))})
            return self._send(400, f"{arrtool.redact(e)}\n")
        if html_:
            return self._send(303, "ok", extra={"Location": back_with(back or "/apps#changed", "msg", svc.flash_error(msg))})
        return self._send(200, json.dumps({"ok": True, "message": msg}), "application/json")

    def _wizard_post(self):
        """the setup wizard's buttons: Back / Next (check and keep one step's answers in the draft), Not now, Start,
        the read-only lookups (Find libraries, Look for apps, Read the profiles), Add by hand / Take out, and Save…
        (a confirm page, then one config save through save_config). Never an arr write and never a key."""
        svc = self.service
        html_ = "text/html" in (self.headers.get("Accept") or "")
        try:
            f = self._form(CONFIG_FORM_MAX)
        except ValueError as e:
            return self._send(400, f"{arrtool.redact(e)}\n")
        go = f.get("go", "")
        i = int(f["step"]) if _WIZ_STEP_RX.match(f.get("step", "")) else 1

        def to(step, msg=None, err=None, here=False):       # here: what to do is on that step, so no link elsewhere
            if not html_:
                return self._send(400 if err else 200, f"{arrtool.redact(err or msg or 'ok')}\n")
            say = f"error={svc.flash_error(arrtool.redact(err), FLASH_HERE if here else '')}" if err else \
                f"msg={svc.flash_error(msg)}" if msg else ""
            at = f"step={step}" if step else ""              # none: where the wizard opens (wizard_open_step)
            loc = "/wizard" + ("?" if at or say else "") + "&".join(x for x in (at, say) if x)
            return self._send(303, "ok", extra={"Location": loc})
        try:
            state, draft = svc.wizard_current()
            restarted = state.pop("restarted", False)
            if restarted and go not in ("dismiss", "start"):
                # what this button sends was picked over settings that changed since: said, and nothing of it kept
                svc.wizard_store(dict(state, draft=draft))
                return to(i, err=wiz_restarted_words(restarted))
            if go == "dismiss" and (restarted or f.get("to") == "setup"):
                draft = {}                    # answers that change nothing (or were dropped) aren't kept for later
            if go == "dismiss":
                # Not now keeps this page's edits, as Back does (what isn't valid stays as it was)
                if draft and svc.auth_on() and 2 <= i <= 6 and any(k != "step" and k != "go" for k in f):
                    try:
                        draft = wizard_update(i, f, draft, svc.wizard_context())
                    except ValueError:
                        pass
                svc.wizard_store(dict(state, draft=dict(draft, started=True) if draft else draft, dismissed=True,
                                      step=i, typed=None))
                if not html_:
                    return self._send(200, "ok\n")
                # Review's "Done: back to Setup" (nothing to change) lands on Setup; Not now on Status
                return self._send(303, "ok", extra={"Location": "/setup" if f.get("to") == "setup" else "/?stay=1"})
            if go == "start":
                fresh = wizard_draft_from_config(svc.cfg or {}, PRIVATE_TRACKERS_ID in (svc.ignored or {}))
                keep = draft if (state.get("draft") or {}).get("started") and not state.get("done_at") else fresh
                # Setup's button and the Setup wizard tab open it where a first visit does (wizard_open_step): that page
                # says what the wizard does, and whether staged changes will hold up its Save
                svc.wizard_store(dict(state, draft=keep, dismissed=False, done_at=None, step=1))
                return to(None, wiz_restarted_words(restarted) if restarted else None)
            if not svc.auth_on():
                return to(1, err="set the page's password first (step 1)")
            ctx = svc.wizard_context()
            if go == "find":
                if _wiz_static(svc.cfg):
                    raise ValueError(conn_static_why("libraries", "add each library by hand"))
                if "host" in f:              # the server address typed on step 2 goes with Find
                    draft = wizard_update(2, f, draft, ctx)
                    svc.wizard_store(dict(state, draft=draft, step=2))
                if not wizard_host(draft, svc.cfg or {}):
                    raise ValueError("type the server's address first (above Find libraries): this container reads "
                                     "the keys from appdata, but not where Radarr and Sonarr answer")
                res = svc.discover_arrs(fresh=True, host=wizard_host_arg(draft, svc.cfg or {}))
                rows_ = _wiz_found_libs(res, svc.cfg or {})
                if any(ok for _r, ok, _w in rows_):
                    return to(2, "Found what this server has: tick the ones to add.")
                if rows_:
                    return to(2, "Found what this server has, and every Radarr and Sonarr in it is already a "
                              "library: press Next.")
                return to(2, "Found no Radarr or Sonarr on this server: check its address above.")
            if go == "detect":
                if _wiz_static(svc.cfg):
                    # nothing to look around on: only the addresses Radarr's and Sonarr's own settings name
                    res = svc.detect_apps(fresh=True)
                    new_ = wizard_preselect(draft, res, svc.cfg or {})
                    svc.wizard_store(dict(svc.wizard_load(), draft=new_, step=5))
                    if new_.get("apps") == (draft or {}).get("apps"):
                        return to(5, "Radarr and Sonarr name no download clients or connections that aren't "
                                  "already set up: type each address below.")
                    return to(5, "Read Radarr's and Sonarr's download clients: their addresses are picked below (set "
                              "Not now on any you don't use), each with its key field.")
                if not wizard_host(draft, svc.cfg or {}):
                    raise ValueError(WIZ_NO_HOST + ": the apps are looked for at the server's address")
                res = svc.detect_apps(fresh=True, host=wizard_host_arg(draft, svc.cfg or {}))
                svc.wizard_store(dict(svc.wizard_load(), draft=wizard_preselect(draft, res, svc.cfg or {}), step=5))
                return to(5, "Looked for apps: the ones found are picked (set Not now on any you don't use), each "
                          "with its key field.")
            if go == "profiles":
                names = [n for n, _a, _h in wizard_libraries(draft, svc.cfg or {})][:arrtool.PROFILE_USAGE_MAX]
                if not names:
                    raise ValueError("no libraries yet: add one on step 2")
                host = wizard_host(draft, svc.cfg or {})
                if host == "":
                    raise ValueError(WIZ_NO_HOST + ": the libraries are read at the server's address (their keys "
                                     "come from appdata), then read the profiles again")
                # the addresses typed on step 2 (and the keys saved for them), not the config's old ones
                res = svc.profile_usage(names, fresh=True, draft=wizard_draft_urls(draft, svc.cfg or {}),
                                        host=wizard_host_arg(draft, svc.cfg or {}))
                libs_ = res.get("libraries") or {}
                bad = [n for n in names if not isinstance(libs_.get(n), dict) or libs_[n].get("error")]
                what = ("each address and key on step 2" if host is None else
                        f"the server's address on step 2 ({host}; the keys come from appdata)")
                if bad and len(bad) == len(names):
                    return to(4, err="Couldn't read the profiles; type their names below. No library answered ("
                              + ", ".join(bad[:5]) + f"): check {what}, then read the profiles again")
                if bad:
                    return to(4, err="Couldn't read the profiles of " + ", ".join(bad[:5]) + ": each one's box "
                              "below says why. " + ("Check those on step 2." if host is None else "Check that they run at " + host + "."))
                return to(4, "Read the quality profiles.")
            if go == "addhand":
                svc.wizard_store(dict(state, draft=wizard_add_hand(f, draft, svc.cfg or {}), step=2))
                return to(2, f"{f.get('new_name', '')[:60]} is in the draft (saved with the rest on step 7).")
            if go == "drop":
                svc.wizard_store(dict(state, draft=wizard_drop(f.get("name"), draft, svc.cfg or {}), step=2))
                return to(2)
            if go.startswith("base~"):
                n = go[5:]
                draft = wizard_use_base(n, f, draft, ctx, state.get("bases"))
                svc.wizard_store(dict(state, draft=draft, step=2, typed=None))
                return to(2, f"{n}'s address is now {state['bases'][n]['to']}. Paste its key and press Save and test; the "
                             "address is saved with the rest on the last step. " + wiz_lost_keys(f, n))
            if go.startswith(("unuse~", "reuse~")):
                n = go[6:]
                draft = wizard_unuse(n, go.startswith("unuse~"), f, draft, ctx)
                svc.wizard_store(dict(state, draft=draft, step=2, typed=None))
                return to(2, (f"{n[:60]} is left out when you save on the last step. Until then nothing changes. "
                              if go.startswith("unuse~") else f"{n[:60]} is back: type its address and its key. ")
                          + wiz_lost_keys(f, n))
            # the config's libraries and the ones added by hand on this step: the same key fields, the same save
            gone = wiz_unused(draft, svc.cfg or {})
            step2 = [n for n in _wiz_insts(svc.cfg) if n not in gone] + [m["name"] for m in draft.get("manual") or []
                                                 if wizard_manual(draft, svc.cfg or {}, m["name"])]
            typed = [n for n in step2 if str(f.get(f"key~{n}") or "").strip()] \
                if i == 2 and _wiz_static(svc.cfg) else []
            if go.startswith("key~") or (go == "next" and typed):
                # step 2's Save and test (one library) or Next with keys typed: the addresses are kept in the
                # draft first, then each key is saved for the address typed for it and tested there
                draft = wizard_update(2, f, draft, ctx)
                names = [go[4:]] if go.startswith("key~") else typed
                if go.startswith("key~") and go[4:] not in step2:
                    raise ValueError("no such library on this step")
                state = dict(state, draft=draft, step=2)
                svc.wizard_store(state)
                lk = svc.wizard_lib_keys()
                good, bad = [], []
                tests, bases = dict(state.get("keytest") or {}), dict(state.get("bases") or {})
                todo = []
                for n in names:
                    v = str(f.get(f"key~{n}") or "").strip()
                    if not v and (lk.get(n) or {}).get("state") in (None, "unset", "moved"):
                        bad.append(f"{n}: paste its API key first, then Save and test.")
                    else:
                        todo.append((n, v))
                for (n, v), (ok, words, url) in zip(todo, svc.wizard_key_tests(todo, draft) if todo else ()):
                    bases.pop(n, None)
                    if svc.wizard_found.get(n):
                        bases[n] = {"from": url, "to": svc.wizard_found[n]}
                    if ok or not v:          # a typed key that failed wasn't kept: the saved key's test stands
                        # its time: a pass after the last Apps check clears that check's note on the row
                        tests[n] = {"ok": ok, "url": url,
                                    "at": datetime.datetime.now().isoformat(timespec="seconds")}
                    (good if ok else bad).append(words or f"{n}: {'the key works' if ok else 'the test failed'}.")
                svc.wizard_store(dict(state, keytest=tests, bases=bases))
                lost = wiz_lost_keys(f, names[0]) if go != "next" else ""         # Next saves every row's
                good += [lost] if lost else []
                if bad:
                    return to(2, err=said_join(bad + good), here=True)
                if go == "next":
                    svc.wizard_store(dict(svc.wizard_load(), step=3))
                    svc.wizard_read_profiles(draft)
                    return to(3, " ".join(good))
                return to(2, " ".join(good))
            if i == 5 and go in ("next", "back", "update"):
                # step 5: the picks go in the draft first, then each key typed in a row is saved for its pick (a
                # refused one keeps the step, with its reason on its row; the picks and addresses stay)
                typed_keys = any(k.startswith(tuple(WIZ_ROW_KEY_PREFIX.values())) and str(f[k]).strip() for k in f)
                with svc.lock:
                    svc.wizard_key_errs = {}
                try:
                    draft = wizard_update(5, f, draft, ctx)
                except ValueError as e:
                    if go != "back" or typed_keys:
                        raise ValueError(arrtool.redact(e) + (" (the keys typed weren't saved: type them again)"
                                                   if typed_keys else "")) from None
                    svc.wizard_store(dict(state, draft=dict(draft, started=True), step=4, typed=None))
                    return to(4)                  # Back keeps what was valid before
                svc.wizard_store(dict(state, draft=draft, step=5, typed=None))
                saved, errs, words = svc.wizard_step_keys(f, draft)
                said = (" ".join(saved)[:200] + " saved. " if saved else "") + words
                if errs:
                    return to(5, err=f"Not saved: {plural(len(errs), 'key')} (the reason is on its row). " + said)
                nxt = {"next": 6, "back": 4, "update": 5}[go]
                svc.wizard_store(dict(svc.wizard_load(), step=nxt))
                if go == "update":
                    return to(5, said + ("Picks kept: each one's key field is in its row." if not saved else ""))
                return to(nxt, said or None)
            said3, before = None, draft
            if go == "suggest" and i == 3:
                # 1.2.0 (N13-4): one press. The suggested types are filled in on the form, then it goes on as Next does,
                # with the preset and the other answers picked on it; step 4 says what was set
                changes = wiz_suggest_changes(wizard_update(3, f, draft, ctx), svc.cfg or {})
                f = dict(f, **{f"mode~{n}": kind for n, _app, kind in changes})
                said3 = "Set to the suggestion: " + ", ".join(
                    f"{n} {KIND_WORDS[kind]}" for n, _app, kind in changes) + "." if changes else None
                go = "next"
            if go == "preset" and i == 3:
                # 1.1.1 (backlog 37): a new setup's preset fills step 3 in; nothing is saved until Review's Save
                try:
                    draft = wizard_update(3, f, draft, ctx)       # keep what was picked on the page
                except ValueError:
                    pass
                draft = wizard_apply_preset(draft, svc.cfg or {}, f.get("preset"))
                svc.wizard_store(dict(state, draft=wizard_clean({"draft": draft})["draft"], step=3, typed=None))
                name = dict((k, n) for k, n, _w in WIZ_PRESETS)[f.get("preset")]
                na_ = (" " + WIZ_NO_ANIME) if f.get("preset") == "originals" and \
                    not wiz_anime_libs(draft, svc.cfg or {}) else ""
                na_ += "" if wiz_libs_picked(draft, svc.cfg or {}) else " " + WIZ_STILL_READ_ONLY
                return to(3, f"Filled in from {name}.{na_} Check each choice and press Next; nothing is saved until "
                             "the last step.")
            if go == "back":
                lost = ""
                try:
                    if i not in (1, 7):
                        draft = wizard_update(i, f, draft, ctx)
                except ValueError as e:
                    lost = f"Step {i}'s changes weren't kept: {arrtool.redact(e)}"   # Back keeps what was valid before
                svc.wizard_store(dict(state, draft=dict(draft, started=True), step=max(1, i - 1), typed=None))
                return to(max(1, i - 1), msg=lost or None)
            if go == "next":
                if i == 7:
                    raise ValueError("press Save… to save")
                draft = wizard_update(i, f, draft, ctx) if i != 1 else dict(draft, started=True)
                pk = wiz_preset_picked(i, f, draft, svc.cfg or {})
                filled = wizard_apply_preset(draft, svc.cfg or {}, pk) if pk else draft
                undid, again = wiz_preset_undid(before, draft, filled)
                if pk and said3 and not again and pk != "smallest":      # its library ticks have to be seen
                    draft = filled
                    said3 += f" The rest is filled in from {dict((k, n) for k, n, _w in WIZ_PRESETS)[pk]}" + \
                        (f": {undid}." if undid else ".")
                elif pk:
                    # 1.1.1: a preset picked on step 3 and Next pressed (not Fill in this preset): filled in here,
                    # and step 3 shown again so the owner sees what it set, never dropped without a word
                    draft = filled
                    svc.wizard_store(dict(state, draft=wizard_clean({"draft": draft})["draft"], step=3, typed=None))
                    name = dict((k, n) for k, n, _w in WIZ_PRESETS)[pk]
                    if said3:                 # the owner's own answers on this step: what became of them comes first
                        return to(3, f"{name}, the preset you picked, changed: {undid}. Check each choice and press Next "
                                     f"again; nothing is saved until the last step. {said3}")
                    ro_ = "" if wiz_libs_picked(draft, svc.cfg or {}) else " " + WIZ_STILL_READ_ONLY
                    return to(3, f"Filled in from {name}, the preset you picked.{ro_} Check each choice and press Next "
                                 "again; nothing is saved until the last step.")
                if i == 2 and _wiz_static(svc.cfg):
                    # each address answers /ping (no key) before step 3, or is said once here; Next again goes on
                    urls = {n: str(x.get("url") or "") for n, x in _wiz_insts(wizard_cfg(
                        svc.cfg or {}, wizard_draft_urls(draft, svc.cfg or {}))).items()}
                    warned = set(state.get("warned") or [])
                    ask = [(n, u) for n, u in sorted(urls.items()) if u and _url_ok(u) and n not in gone
                           and wiz_plain_address(u) and wiz_plain_address(u) not in warned]
                    with concurrent.futures.ThreadPoolExecutor(WIZARD_AT_ONCE) as ex:
                        quiet = [(n, u, s) for (n, u), s in zip(ask, ex.map(svc.url_ping, [u for _n, u in ask])) if s != 200]
                    if quiet:
                        found = {n: {"from": u, "to": b} for n, u, s in quiet if s in (301, 302, 303, 307, 308)
                                 for b in [svc.url_base(u)] if b}
                        svc.wizard_store(dict(state, draft=draft, step=2, typed=None,
                                              warned=sorted(warned | {u for _n, u, _s in quiet}),
                                              bases=dict(state.get("bases") or {}, **found)))
                        said = [f"{n} answers at {b['to']}, not at {b['from']}: its URL Base is missing from the address. "
                                "Press the button under its address to use that one (Next again goes on anyway)."
                                for n, b in found.items()]
                        quiet = [(n, u) for n, u, _s in quiet if n not in found]
                        if said:
                            return to(2, here=True, err=" ".join(said) + (
                                " Nothing answered at " + ", ".join(u for _n, u in quiet[:6]) + "." if quiet else ""))
                        # the advice first (the message is cut at its limit), then the addresses
                        return to(2, err="Nothing answered at "
                                  + plural(len(quiet), "address", "addresses") + " (Next again goes on anyway; a name such as "
                                  "radarr works only on Radarr and Sonarr's Docker network, else use the LAN address): "
                                  + ", ".join(u for _n, u in quiet[:6]) + (" …" if len(quiet) > 6 else ""))
                if i == 2:
                    none = svc.wizard_read_profiles(draft)
                    host = wizard_host(draft, svc.cfg or {})
                    said_ = f"http://{host}"                # a local connection: said once, as an address above
                    if none and host and said_ not in (state.get("warned") or []):
                        svc.wizard_store(dict(state, draft=draft, step=2, typed=None,
                                              warned=sorted({*(state.get("warned") or []), said_})))
                        return to(2, here=True, err=(f"None of the {none} libraries" if none > 1 else "The library")
                                  + f" could {'' if none > 1 else 'not '}be read at {host}: check the server's address ("
                                  + ("the field above" if draft.get("host") else "Settings → General → Connection")
                                  + "), and that the apps run. Next again goes on anyway.")
                if i == 3 and f.get("preset") == WIZ_PRESET_KEYS[0] and not draft.get("preset") and \
                        wiz_presets_offered(svc.cfg or {}) and wiz_first_preset_as_is(draft):
                    # 1.1.3 (B3): libraries picked, the first preset left ticked: it is what the draft starts from too
                    draft = wizard_apply_preset(draft, svc.cfg or {}, WIZ_PRESET_KEYS[0])
                    said3 = said3 or f"Step 3 is filled in from {WIZ_PRESETS[0][1]}, with your library picks."
                svc.wizard_store(dict(state, draft=draft, step=i + 1, typed=None))
                return to(i + 1, said3)
            if go == "save":
                if svc.pending_edits():
                    raise ValueError("a change is staged on Changes: apply or discard it first, then save here")
                _new, forms, err = wizard_preview(draft, svc.cfg or {})
                if err:
                    raise ValueError(err)
                noted = PRIVATE_TRACKERS_ID in (svc.ignored or {})
                if not forms and not wizard_notes_no_trackers(draft, noted):
                    raise ValueError("nothing to change: the config already says all of this")
                kept = svc.wizard_store(dict(state, draft=dict(draft, started=True), step=7))
                if f.get("confirmed") != "1":
                    if not html_:
                        raise ValueError("add confirmed=1 to save: nothing was changed")
                    self._readable = True
                    slots_ = svc.wizard_app_slots(draft)
                    sv_ = wiz_saved_envs(svc.key_rows(), slots_)
                    return self._send(200, render_confirm("Confirm", wizard_confirm_body(
                        draft, svc.cfg or {}, noted, sv_, svc.profile_usage_cached(),
                        {r.get("kind") for r in slots_ if r.get("login_asked")}),
                                                          WIZARD_POST, {"step": "7", "go": "save",
                                                                        "answers": wizard_draft_mark(kept["draft"])},
                                                          "Save the setup",
                                                          "/wizard?step=7"), "text/html; charset=utf-8")
                # a browser's form always carries the mark (one without it is an old page); a script may leave it out
                svc.wizard_save(f.get("answers", "" if html_ else None))
                if not html_:
                    return self._send(200, "saved\n")
                return self._send(303, "saved", extra={"Location": "/wizard?done=1"})
            raise ValueError(STALE_FORM)
        except (ValueError, BlockingIOError, RuntimeError, OSError) as e:
            cut = ""
            if go in ("next", "update") and 2 <= i <= 6 and html_:
                # a refused step keeps what was typed on it: stored (WIZ_TYPED_RX: never a key; an address without a
                # login and without its ? part) and shown again
                cut = wiz_shortened_words(f)
                try:
                    st_ = svc.wizard_load()
                    svc.wizard_store(dict(st_, typed={"step": i, "fields": {k: v for k, v in f.items()
                                                                            if k not in ("step", "go")}}))
                except (OSError, ValueError):
                    pass
            elif go.startswith(("base~", "unuse~", "reuse~")) and wiz_lost_keys(f, go.split("~", 1)[1]):
                cut = " " + wiz_lost_keys(f, go.split("~", 1)[1])
            return to(i, err=arrtool.redact(refusal_text(e)) + cut)

    def _settings_post(self, path):
        """Settings: the page password, the saved keys, and the forms that write Optimizearr's own config (the
        confirm page each time). Nothing secret is ever shown back or logged."""
        svc = self.service
        html_ = "text/html" in (self.headers.get("Accept") or "")
        extra = {}
        tab = "keys"
        wiz = False
        f = {}
        fix_key = ""                 # the place the flash's link goes (FLASH_FIXES): Changes after a staged mode
        open_q = ""                  # &open=<card or job> a save comes back with (3.F7)
        try:
            # General carries a tick box per live quality profile of every library: more than 4 KB on a big setup
            f = self._form(CONFIG_FORM_MAX if path == CONFIG_POST else 4096, blanks=path == CONFIG_POST)
            # a big confirm's single-use token (decision 2): taken out first, so no save, refusal or log line holds it
            tok = f.pop(CONFIRM_TOKEN_FIELD, "")
            # R3: a secret pasted on a save's confirm page is taken out of the form first, so nothing below (a hidden
            # field of a confirm page, the typed-fields copy, a redirect, a log line) ever holds it
            pasted = {k[len(PASTE_PREFIX):]: v for k, v in f.items() if k.startswith(PASTE_PREFIX)} \
                if path == CONFIG_POST else {}
            f = {k: v for k, v in f.items() if not k.startswith(PASTE_PREFIX)} if pasted else f
            wiz = f.get("next") == "wizard"             # the setup wizard's first step: back there after
            if path == "/settings/password":
                tab = "login"
                first = not svc.auth_on()
                if not first:
                    if svc.token:
                        raise ValueError(f"the page uses {TOKEN_ENV}; a password can't be set while it is")
                    right = self._check_secret(f.get("current", ""))
                    if right is None:
                        raise ValueError("too many password checks at once; wait a few seconds")
                    if not right:
                        raise ValueError("the current password is wrong")
                else:
                    # the first password: only with the setup code from the container log, so nobody else on the
                    # network can claim the page before its owner does
                    self._setup_code_check(f.get("code", ""))
                # decided once, before anything is written: of two first-run posts with the right code at once, the
                # second is refused by set_password under its lock instead of becoming a change of the first one's
                svc.set_password(f.get("new", ""), f.get("again", ""), first=first)
                extra["Set-Cookie"] = self._session_cookie()       # the new secret: this browser stays logged in
                msg = ("Password set. Every page now asks for it." if first else
                       "Password changed. Every other browser is logged out.")
            elif not svc.auth_on():
                raise ValueError("set a password first: keys are saved only on a page that has a login")
            elif path == CONFIG_POST and f.get("section") in ("stop_checking", "stop_checking_undo"):
                return self._stop_checking_post(f, html_)
            elif path == CONFIG_POST:
                # a Settings form carries the config and staged edits it was drawn from: another tab's save (or a
                # hand edit, or a change staged) since then refuses it, so a stale form never undoes them
                # the tab (and the card) the form came from first: a refusal, the out-of-date one included, goes
                # back there, not to Keys (3.3)
                tab = SETTINGS_SECTION_TAB.get(f.get("section"), "keys")
                if f.get("section") == "general" and f.get("tab") == "libraries":
                    tab = "libraries"
                if f.get("section") == "integration" and f.get("block") in RULE_CARDS:
                    tab = "rules"
                if f.get("section") == "writer_switch" and \
                        (switch_spec(f) or ("",))[0] in RULE_CARDS + (KEEP_FIXED_CARD, TORRENT_JOBS_CARD):
                    tab = "rules"
                # the confirm page's sidebar marks the tab the form came from (not Settings' first tab)
                self._nav_current = f"/settings?tab={tab}" if re.match(r"^[a-z_-]{1,30}\Z", tab) else None
                expect, drawn_now = None, False
                if "cfg_stamp" in f:
                    expect = svc.file_stamp()
                    if f.get("cfg_stamp") != settings_stamp(expect, svc.pending_edits()):
                        raise ValueError(STALE_SETTINGS)
                    drawn_now = True
                # R3: the secrets this save names, asked for on its confirm page (none for most sections)
                typed_names = {str(v).strip() for k, v in f.items() if str(k).endswith("_env") and str(v or "").strip()}
                offered = svc.paste_offered(f) if f.get("section") in PASTE_SECTIONS else []
                # an optional login or token not named in the form whose value is still saved for this address is
                # named again, never dropped or asked for again (paste_slots: reuse)
                f = dict(f, **{o["field"]: o["env"] for o in offered if o.get("reuse")})
                paste_items = []
                if f.get("confirmed") == "1" and any(str(v or "").strip() for v in pasted.values()):
                    # checked before anything is written; an optional login, token or URL list pasted is named in
                    # this same save (the name the confirm page's field was drawn for)
                    paste_items = paste_take(offered, pasted)
                    if any(o.get("kind") != "notify" for o, _v in paste_items) and svc.key_test_lock.locked():
                        raise ValueError(KEY_TEST_BUSY)
                    f = dict(f, **{o["field"]: o["env"] for o, _v in paste_items if o["optional"]})
                # a writer switch turned on (off to on) gets a red confirm and its tick box
                sw_on = f.get("section") == "writer_switch" and switch_spec(f) is not None and \
                    f.get("enabled") == "on" and not switch_form_on(svc.cfg, f)
                # a pick of Managed is staged on Changes (planned and applied with the rest; managed → Read only
                # saves at once, below), whichever form or tab it came from: the server decides, never a field the
                # request sends. The first-start config still writes it, as Start the jobs expects, and the wizard's
                # Save writes its modes through its own call (wizard_save)
                stage_modes = f.get("section") == "general" and any(str(k).startswith("mode_") for k in f) and \
                    not (svc.cfg or {}).get("_seeded_by")
                mode_edits = library_mode_edits(f, svc.cfg) if stage_modes else []
                # what a library's files are ranked for: staged the same way, and written only by a first-start save
                stage_files = f.get("section") == "general" and any(str(k).startswith("files_") for k in f) and \
                    not (svc.cfg or {}).get("_seeded_by")
                file_edits = small_files_edits(f, svc.cfg) if stage_files else []
                # managed → Read only is saved at once like any setting (nothing to plan: the arr keeps its
                # formats, and the writers stop using the library at their next run); read only → managed stays
                # staged on Changes
                ro_now = [e["instance"] for e in mode_edits if e["mode"] == "protect"]
                mode_edits = [e for e in mode_edits if e["instance"] not in ro_now]
                mform = {k: v for k, v in f.items() if not (
                    stage_modes and k.startswith("mode_") and k[5:] not in ro_now or
                    stage_files and k.startswith("files_"))}
                if f.get("section") == "general" and f.get("tab") != "libraries" and "width" in mform:
                    # C20 (1.0.8): the General card's Page width is a cookie for this browser, never config: taken
                    # out of the save, and set with its answer only when it changed (a refusal sets nothing)
                    want_w = mform.pop("width")
                    if want_w not in ("normal", "full"):
                        raise ValueError("width: normal or full")
                    if (want_w == "full") != cookie_wide(self.headers.get("Cookie")):
                        extra["Set-Cookie"] = width_cookie(want_w, self._https())
                try:
                    _m0, what = config_mutation(mform, svc.cfg)      # checked before the confirm page, too
                except NothingToSave:
                    # R3: a card with nothing else to save that can still take a login: its confirm page asks only
                    # for that (a blank one saves nothing)
                    if f.get("confirmed") == "1" or not html_ or not any(o["optional"] for o in offered):
                        raise
                    self._readable = True
                    return self._send(200, render_confirm(
                        "Confirm", login_only_confirm_body(f.get("block")), CONFIG_POST, f,
                        "Save the login", settings_form_back(f, tab), inputs=paste_fields_html(offered),
                        does=_e(f"Nothing else on the {INTEGRATION_EDITORS[f['block']][0]} card changes. A user name "
                                "or password you paste below is kept in Optimizearr's saved keys, and the card "
                                "notes that it has one."),
                        keeps="The app itself, and every other setting.",
                        undo=("leave the fields blank to save nothing. Once saved, blank its name under the card's "
                              f"Advanced fold and press Save…, or use {CONFIG_BACKUPS_LINK} → Roll back….")),
                        "text/html; charset=utf-8")

                def mutate(c, _f=mform):
                    # checked again on the file as save_config reads it under its lock (as the wizard's Save does):
                    # a hand edit since the page was drawn is refused in words, never half-applied
                    m_, _w = config_mutation(_f, c)
                    m_(c)
                keys_going = []
                if f.get("section") == "integration_remove":
                    # the block's saved keys go with it (secrets.json holds only keys the config names)
                    keys_going = svc.block_keys_going(f.get("block"), mutate)
                elif f.get("section") in ("instance_remove", "integration_server_remove"):
                    # the library's saved key goes with it too, unless another library or app still names it
                    keys_going = svc.keys_going_after(mutate)
                if keys_going:
                    what += ("; its saved " + ("key is" if len(keys_going) == 1 else "keys are") +
                             " removed from Settings → Keys too: " + ", ".join(keys_going))
                writers = (schedule_turning_on(f, svc.cfg) if f.get("section") == "schedule" else
                           sweep_on_turning_on(svc.cfg) if f.get("section") == "sweep_on" else [])
                if (f.get("section") == "sweep_on" or any(k == "sweep" for k, _ in writers)) and not svc.verify_ok():
                    raise ValueError(f"the upgrade search waits: {SWEEP_GATE_WORDS}; nothing was changed")
                if f.get("section") == "quarantine_on" and f.get("enabled") == "on" and \
                        f.get("confirmed") == "1" and f.get("understood") != "1":
                    raise ValueError("tick the box on the confirm page to turn quarantine on; nothing was changed")
                if f.get("section") == "ls_delete" and f.get("enabled") == "on" and \
                        f.get("confirmed") == "1" and f.get("understood") != "1":
                    # 8b (2026-12-21): turning Leaving Soon's delete on is a red danger confirm with its tick box
                    raise ValueError("tick the box on the confirm page to turn deleting on; nothing was changed")
                if f.get("section") == "report_only" and f.get("enabled") == "off" and \
                        f.get("confirmed") == "1" and f.get("understood") != "1":
                    raise ValueError("tick the box on the confirm page to turn writers back on; nothing was changed")
                if sw_on and f.get("confirmed") == "1" and f.get("understood") != "1":
                    raise ValueError("tick the box on the confirm page to turn it on; nothing was changed")
                # a cache, mover or parity check turned off (sweep.skip_guards): a red confirm and its tick box
                guards_off = host_guards_adding(f, svc.cfg) if f.get("section") == "host_guards" else []
                # the connection switched to Static stops the same checks (a static connection can't read them)
                static_off = conn_static_guards_off(f, svc.cfg)
                if static_off and f.get("confirmed") == "1" and f.get("understood") != "1":
                    raise ValueError("tick the box on the confirm page to switch to Static: the cache, mover and "
                                     "parity checks stop; nothing was changed")
                # a read-only library added to a protect-mode exception: a red confirm naming it, and its tick box
                ro_adding = ro_exceptions_adding(f, svc.cfg) if f.get("section") == "ro_exceptions" else []
                if ro_adding and f.get("confirmed") == "1" and f.get("understood") != "1":
                    raise ValueError("tick the box on the confirm page to let changes reach a Read only library; "
                                     "nothing was changed")
                if guards_off and f.get("confirmed") == "1" and f.get("understood") != "1":
                    raise ValueError("tick the box on the confirm page to stop waiting for a check; nothing was "
                                     "changed")
                if writers and f.get("confirmed") == "1" and f.get("understood") != "1":
                    raise ValueError("tick the box on the confirm page to turn on jobs that change things; nothing "
                                     "was changed")
                # a save with a danger tick box (decision 2, 1.1.0): only its confirm page's own form saves it
                danger = bool((f.get("section") == "quarantine_on" and f.get("enabled") == "on") or
                              (f.get("section") == "ls_delete" and f.get("enabled") == "on") or
                              (f.get("section") == "report_only" and f.get("enabled") == "off") or
                              sw_on or static_off or ro_adding or guards_off or writers)
                if danger and f.get("confirmed") == "1" and not self._ctok_take(CONFIG_POST, f, tok):
                    if not html_:
                        return self._send(403, CONFIRM_TOKEN_REFUSAL)
                    f = {k: v for k, v in f.items() if k not in CONFIRM_FIELDS}
                if f.get("confirmed") != "1":
                    if not html_:
                        raise ValueError(CONFIRM_PAGE_FIRST if danger else "add confirmed=1 to save: nothing was "
                                         "changed")
                    # the model check before the confirm page: a refusal comes back in the card, typed values kept
                    svc.precheck_config(mutate)
                    self._readable = True
                    back = settings_form_back(f, tab)       # Cancel: back to the card or row it came from (3.F7)
                    if f.get("section") == "ls_delete":
                        on = f.get("enabled") == "on"
                        # 8b: on is the red danger confirm (banner, tick box checked above, the confirm's token);
                        # off is one plain save
                        return self._send(200, render_confirm(
                            "Confirm", ls_delete_confirm_text(f.get("enabled"), svc.cfg, svc.report("fleet")),
                            CONFIG_POST, self._ctok(CONFIG_POST, {k: v for k, v in f.items() if k != "understood"})
                            if on else f, "Turn delete on" if on else "Turn delete off", "/leaving-soon",
                            danger=on, tone=None if on else "info", check=LS_DELETE_UNDERSTOOD if on else None,
                            current="/leaving-soon"), "text/html; charset=utf-8")
                    if f.get("section") == "quarantine_on":
                        on = f.get("enabled") == "on"
                        return self._send(200, render_confirm(
                            "Confirm", quarantine_confirm_text(f.get("enabled"), arrtool.quarantine_conf(svc.cfg or {})),
                            CONFIG_POST, self._ctok(CONFIG_POST, {k: v for k, v in f.items() if k != "understood"}),
                            "Turn quarantine on" if on else "Turn quarantine off", back, danger=on,
                            check=QUARANTINE_UNDERSTOOD if on else None), "text/html; charset=utf-8")
                    if f.get("section") == "report_only":
                        off = f.get("enabled") == "off"
                        return self._send(200, render_confirm(
                            "Confirm", report_only_confirm_text(f.get("enabled"), f.get("until") or ""), CONFIG_POST,
                            self._ctok(CONFIG_POST, {k: v for k, v in f.items() if k != "understood"}),
                            "Turn writers back on" if off else "Turn report only on", back, danger=off,
                            check=REPORT_ONLY_UNDERSTOOD if off else None), "text/html; charset=utf-8")
                    if ro_adding:
                        return self._send(200, render_confirm(
                            "Confirm", ro_exceptions_confirm_text(ro_adding, what), CONFIG_POST,
                            self._ctok(CONFIG_POST, {k: v for k, v in f.items() if k != "understood"}), "Let them through and save",
                            back, danger=True, check=RO_EXCEPTIONS_UNDERSTOOD), "text/html; charset=utf-8")
                    if guards_off:
                        return self._send(200, render_confirm(
                            "Confirm", host_guards_confirm_text(guards_off, what), CONFIG_POST,
                            self._ctok(CONFIG_POST, {k: v for k, v in f.items() if k != "understood"}), "Stop waiting for them" if
                            len(guards_off) > 1 else "Stop waiting for it", f"/settings?tab={tab}#safety-checks", danger=True,
                            check=HOST_GUARDS_UNDERSTOOD), "text/html; charset=utf-8")
                    if static_off:
                        return self._send(200, render_confirm(
                            "Confirm", conn_static_confirm_text(static_off, what), CONFIG_POST,
                            self._ctok(CONFIG_POST, {k: v for k, v in f.items() if k != "understood"}), "Switch to Static",
                            f"/settings?tab={tab}#connection", danger=True, check=HOST_GUARDS_UNDERSTOOD),
                            "text/html; charset=utf-8")
                    if f.get("section") == "writer_switch":
                        sw, spec, srv = f.get("switch"), switch_spec(f), f.get("server")
                        card = spec[0]
                        sback = f"/settings?tab={tab}#int-{card}" + (f"-{srv}" if sw == QBIT_SERVER_SWITCH else "")
                        if sw == "leaving_soon.enabled" and f.get("from") == "leaving-soon":
                            sback = settings_form_back(f, tab)      # B31 (1.0.8): Cancel goes back to the steps
                        # 1.0.7: mover pause's own dry run (reads only) on its turn-on confirm
                        # 1.3.0 (F19-7): space pause's and category moves' too
                        prev = (svc.mover_pause_preview(TORRENT_JOB_SWITCH_WORDS[sw][0]) if sw in TORRENT_JOB_SWITCHES and sw_on
                                and hasattr(svc, "mover_pause_preview") else None)
                        return self._send(200, render_confirm(
                            "Confirm", writer_switch_confirm_text(sw, "on" if sw_on else "off", svc.cfg or {},
                                                                  server=srv if sw == QBIT_SERVER_SWITCH else None,
                                                                  preview=prev,
                                                                  backlog=keep_fixed_backlog_of(
                                                                      svc.state_dir, sw[len("keep_fixed."):])
                                                                  if sw.startswith("keep_fixed.") and sw_on
                                                                  else None,
                                                                  also=bulk_remove_starts(svc.cfg, mutate)),
                            CONFIG_POST, self._ctok(CONFIG_POST, {k: v for k, v in f.items() if k != "understood"}),
                            spec[2].rstrip("…") if sw_on else writer_switch_off_label(sw, srv), sback, danger=sw_on,
                            check=spec[3] if sw_on else None), "text/html; charset=utf-8")
                    if writers:
                        notes = svc.sweep_on_notes()
                        if any(k == "sweep" for k, _ in writers):
                            # Setup's warning when the naming or x264 step is open (said, not refused: Q3)
                            st_ = svc.status() or {}
                            early = setup_sweep_warning(st_.get("checklist"), turning_on=True,
                                                        na=st_.get("setup_na"))
                            notes = ([early] if early else []) + sweep_cost_notes(svc, mutate) + list(notes)
                        return self._send(200, render_confirm(
                            "Confirm", schedule_danger_text(writers, notes,
                                                            config_change_words(svc.config_path, mutate, cap=40),
                                                            sweep_repairs_on(svc.cfg),
                                                            config_change_lines(svc.config_path, mutate, cap=200)),
                            CONFIG_POST,
                            self._ctok(CONFIG_POST, {k: v for k, v in f.items() if k != "understood"}), "Turn them on and save", back,
                            danger=True, check=SCHEDULE_UNDERSTOOD), "text/html; charset=utf-8")
                    ch = config_change_lines(svc.config_path, mutate)
                    words = config_change_words(svc.config_path, mutate)
                    if words is not None and f.get("section") == "instance_remove":
                        # one line, not each of its settings "→ not set (default)": the library goes whole
                        words = [f"{f.get('instance')}: taken out of Optimizearr's config, with all its settings "
                                 "(each one is listed in Details)"]
                    if words is not None and f.get("section") in ("notify_add", "notify_remove"):
                        # 6.12: one sentence, not the config's own value (a Python dict) printed as a change
                        words = [sentence(what) + (" will be added." if f.get("section") == "notify_add"
                                                   else " will be removed.")]
                    if words and ro_now:          # said once, in the lead line below
                        words = [w for w in words if not any(w.startswith((f"{n}: mode:", f"{n}: ladder:"))
                                                             for n in ro_now)]
                    lead = [read_only_now_words(n, svc.cfg) + (" The mode change staged on Changes for it is "
                                                                 "taken out." if svc.mode_staged(n) else "")
                            for n in ro_now]
                    lead += [x for e in mode_edits for x in [svc.mode_edit_words(e)] if x]
                    lead += switch_price_words(mode_edits, svc)
                    lead += [x for e in file_edits for x in [svc.files_edit_words(e)] if x]
                    if f.get("section") == "general" and any(k.startswith(("spshown~", "sp_")) for k in f):
                        # 1.1.3 (F-01): "profiles to score: none" alone isn't true while one already carries scores
                        try:
                            after_ = copy.deepcopy(svc.cfg or {})
                            mutate(after_)
                            lead += [x + "." for x in profile_pick_said(svc.cfg, after_, live_quality_profiles(svc))]
                        except (KeyError, TypeError, ValueError, AttributeError):
                            pass
                    lead += bulk_remove_starts(svc.cfg, mutate)
                    if f.get("section") == "general":
                        lead += variants_left_words(f, svc.cfg or {})
                    if f.get("section") == "start_jobs":
                        lead += start_jobs_warnings(svc.cfg or {}, svc.report("fleet") or {})
                    if f.get("section") == "instance_add":
                        lead.append(f"Adds {f.get('new_name')} ({APP_NAMES.get(f.get('new_app'), f.get('new_app'))}"
                                    ", Read only). " + ("Paste its API key below (or later on Settings → Keys); the Apps "
                                    "check reads it after that." if offered else "The Apps check reads it at its next "
                                    "run."))
                        # the features it is added with act once it is Managed: said here in words
                        work = copy.deepcopy(svc.cfg or {})
                        mutate(work)
                        nn = f.get("new_name")
                        ni = ((work.get("instances") or {}).get(nn)) or {}
                        lead += managed_features_words(nn, ni, ni.get("features"), when="once it is Managed")
                    diff = ("" if ch is None else
                            "<p class=mut>Nothing changes: the form matches the config.</p>" if not ch and not lead
                            else "<p>What changes:</p><ul>" + "".join(f"<li>{_e(x)}</li>" for x in lead)
                            + "".join(f"<li>{made_name_words(x, typed_names)}</li>" for x in words or []) + "</ul>")
                    diff = page_host_lost_html(self.headers.get("Host"), svc.cfg, mutate) + diff
                    nothing = ch is not None and not ch and not lead and not keys_going and \
                        f.get("section") != "job_on"
                    sbody, slots = save_confirm_page(f, what, diff, ch, keys_going, mode_edits + file_edits, svc.cfg)
                    if nothing and f.get("section") == "general" and f.get("tab") == "libraries":
                        # K1b: the Libraries Save with no edits answers as every card Save does: a blue note on its
                        # tab, not a page headed Confirm that asks nothing
                        return self._send(303, "ok", extra={"Location": back_with(
                            "/settings?tab=libraries", "note", svc.flash_error(NOTHING_TO_SAVE_WORDS)) + "#msg"})
                    if nothing and "Set-Cookie" in extra:
                        # C20 (1.0.8): only the page width changed: set, said, no confirm page (it is not config)
                        return self._send(303, "ok", extra=dict(extra, Location=back_with(
                            "/settings?tab=general", "msg", svc.flash_error(WIDTH_SET_WORDS)) + "#general-card"))
                    if nothing:
                        # K1: no question without a button: an info card that says so
                        sbody, slots = NOTHING_TO_SAVE_BODY, {}
                    return self._send(200, render_confirm(
                        "Nothing to save" if nothing else "Confirm", sbody, CONFIG_POST, f,
                        None if nothing else save_confirm_words(f, what)[1], back,
                        tone="info" if nothing else "warn" if f.get("section") == "instance_remove" else
                        schedule_save_tone(f, svc.cfg),
                        # R3: the secrets this save names, pasted here in the same step (drawn empty, never echoed)
                        inputs="" if nothing else paste_fields_html(offered), **slots), "text/html; charset=utf-8")
                qc_on = queue_removals_on(svc.cfg)
                unstaged = []
                for n in ro_now:
                    # a staged pick for a library made read only now would clash with this save: taken out first,
                    # and staged again if the save is refused
                    old_edit = svc.mode_staged(n)
                    if old_edit:
                        svc.stage({"kind": "mode", "instance": n, "mode": None, "ladder": None})
                        unstaged.append(old_edit)
                cfg_before = copy.deepcopy(svc.cfg or {})
                try:
                    saved = svc.save_config(mutate, what, expect_stamp=expect)
                    if saved:
                        # C5 (1.0.8): the card says when it was saved, so it is plain which card's edits went in
                        if not isinstance(getattr(svc, "card_saved", None), dict):
                            svc.card_saved = {}
                        svc.card_saved[card_save_key(f, tab)] = datetime.datetime.now().isoformat(timespec="seconds")
                    if saved:            # the checks behind this card run again by themselves (RECHECK_SECTIONS)
                        svc.recheck_after("section", f.get("section"), scope=f.get("instance") or f.get("block"),
                                          block=f.get("block"))
                except (ValueError, OSError):
                    for e in unstaged:
                        try:
                            svc.stage(e)
                        except (ValueError, OSError):
                            pass
                    raise
                # R3: the secrets pasted on the confirm page, now that the config names them: the Keys gate's own
                # save, then one test (words by name only)
                key_said = svc.save_pasted(paste_items) if saved and paste_items else ""
                if paste_items and not saved:
                    # nothing in the config changed, so nothing names them: said, never dropped without a word
                    key_said = (f"{' and '.join(paste_label(o) for o, _v in paste_items)} not saved: nothing else "
                                "changed. Paste it on its card or on Settings → Keys.")
                # 3.F7: the card's next step, and the backup named as the page names it (its link is the flash's)
                # (an integration card's save only: a writer switch's next step is not its card's connection test)
                nxt = card_next_step(f.get("block") or "", svc.cfg, svc.key_rows()) \
                    if f.get("section") == "integration" else \
                    "paste the new server's key or password in the fields under its row." if f.get("section") == "integration_add" \
                    and not paste_items \
                    else ""
                msg = (("Saved. " + (f"Next: {nxt} " if nxt else "") + BACKUP_KEPT_WORDS) if saved else
                       "Nothing changed." + (f" {key_said}" if key_said else ""))
                libs_said = libraries_saved_words(cfg_before, svc.cfg) if saved and \
                    f.get("section") == "general" and f.get("tab") == "libraries" else []
                if libs_said:
                    libs_said += profile_pick_said(cfg_before, svc.cfg, live_quality_profiles(svc))
                if libs_said:                    # 5.14: a line per library the save changed
                    msg = f"Saved: {'; '.join(libs_said)}. {BACKUP_KEPT_WORDS}"
                if saved and f.get("section") == "schedule":
                    said = schedule_saved_words(cfg_before, svc.cfg)
                    if said:                    # 5.F3: what changed, not only "Saved"
                        msg = f"Saved: {'; '.join(said)}. {BACKUP_KEPT_WORDS}"
                    job_ = schedule_changed_job(cfg_before, svc.cfg)
                    if job_:
                        open_q, extra["_anchor"] = f"&open={job_}", f"#job-{job_}"
                elif f.get("section") in INTEGRATION_SECTIONS + ("writer_switch", "ls_libraries"):
                    back_ = settings_form_back(f, tab)
                    if "&open=" in back_:
                        open_q, extra["_anchor"] = "&" + back_.partition("&")[2].partition("#")[0], \
                            "#" + back_.partition("#")[2]
                if saved and keys_going:
                    gone = svc.wizard_drop_unused_keys(keys_going, why=(
                        f"its library was removed on Settings → Libraries ({f.get('instance')})"
                        if f.get("section") == "instance_remove" else
                        f"its server was removed on Settings → Integrations ({f.get('block')} {f.get('server')})"
                        if f.get("section") == "integration_server_remove" else
                        f"its block was removed on Settings → Integrations ({f.get('block')})"))
                    if gone:
                        msg = f"Saved, and removed {', '.join(gone)} from Settings → Keys. {BACKUP_KEPT_WORDS}"
                if saved and queue_removals_on(svc.cfg) and not qc_on:
                    # say what turning removals on does next, not only "Saved"
                    fix_key = "schedule"
                    msg = ("Queue removals are on: the next Queue cleaning run removes what its rules allow. Turn them "
                           f"off on Settings → Schedule. {BACKUP_KEPT_WORDS}")
                # a pick back to the live mode takes a staged one out only from a form drawn with that staged pick
                # on it (its cfg_stamp checked above): a form without one never unstages
                staged = [e for e in mode_edits if e["mode"] is not None or drawn_now and svc.mode_staged(e["instance"])]
                staged += [e for e in file_edits if e["value"] or drawn_now and svc.files_staged(e["instance"])]
                for e in staged:
                    svc.stage(e)
                if any(e.get("mode") or e.get("value") for e in staged):
                    fix_key = "changes"
                    msg = ("Staged on Changes: " + "; ".join(describe_edit(e).split(" (")[0] for e in staged
                                                              if e.get("mode") or e.get("value")) +
                           (". The rest is saved" if saved else "") + ". Next: Run plan on Changes, then Apply."
                           + ("".join(f" {n} is Read only now." for n in ro_now) if ro_now and saved else ""))
                    # 5.14: what the save changed for each library, beside the staged picks
                    said_ = [x for x in libs_said if x.split(":")[0] not in (ro_now or [])]
                    if said_:
                        msg += f" Saved: {'; '.join(said_)}."
                elif ro_now and saved:
                    # 5.14: the other rows this save changed, too
                    rest_ = [x for x in libs_said if x.split(":")[0] not in ro_now]
                    msg = ("; ".join(f"{n} is Read only now" for n in ro_now) + ": the upgrade search and other "
                           "writers stop using it at their next run. " + (f"Saved: {'; '.join(rest_)}. " if rest_
                                                                           else "") + BACKUP_KEPT_WORDS)
                elif f.get("section") == "notify_add" and saved:
                    nt_ = ((svc.cfg or {}).get("notify") or {}).get("targets") or [{}]
                    t_ = nt_[-1] if isinstance(nt_[-1], dict) else {}
                    msg, fix_key = notify_added_words(dict(f, **{k: t_[k] for k, _w in TARGET_VARS if t_.get(k)}),
                                                      svc.key_rows())
                    if key_said:
                        msg, fix_key = f"Added. {key_said}", "notify_test"
                elif f.get("section") == "instance_add" and saved:
                    fix_key = "keys"
                    msg = (f"Added {f.get('new_name')} (Read only). " + (
                        f"{key_said} The Apps check reads it at its next run." if key_said else
                        "Next: save its key on Settings → Keys; the Apps check reads it after that."))
                elif key_said and saved:
                    # R3: the pasted secrets' answer first, then what is left (a missing one, a test to press)
                    msg = f"Saved. {key_said} " + (f"Next: {nxt} " if nxt else "") + BACKUP_KEPT_WORDS
                if saved and msg.startswith("Saved") and f.get("section") in CARD_ONLY_SECTIONS:
                    # C5 (1.0.8): which card went in, said with the answer (the card itself says "Saved at …")
                    nm = locked_form_name(f, tab)
                    if nm:
                        msg += (f" Only {nm if nm.startswith('the ') else 'the ' + nm + ' card'} was saved; "
                                "other cards are as they were.")
                if f.get("section") == "job_on":
                    return self._job_on_done(f, msg, html_)
                if f.get("section") == "writer_switch" and f.get("switch") == "leaving_soon.enabled" and \
                        f.get("from") == "leaving-soon" and html_:
                    # B31 (1.0.8): back to Leaving Soon, its answer at the top
                    return self._send(303, "ok", extra=dict(extra, Location=flash_to("/leaving-soon", "msg", svc.flash_error(
                        ("Leaving Soon is on. Its job, Leaving Soon sync, changes the collection when it runs. "
                         if f.get("enabled") == "on" else "Leaving Soon is off: nothing more is changed. ")
                        + BACKUP_KEPT_WORDS))))
                if f.get("section") == "ls_delete" and html_:
                    return self._send(303, "ok", extra=dict(extra, Location=flash_to("/leaving-soon", "msg", svc.flash_error(
                        "Deleting is on: titles past their grace period get a tick box and Delete ticked…. Nothing is "
                        "deleted until you press it and confirm." if f.get("enabled") == "on" else
                        "Deleting is off: nothing on Leaving Soon can be deleted from here."))))
            elif path == "/settings/notify-test":
                tab = "notifications"
                msg = svc.test_notify(_int(f.get("index", -1)))
            elif path == "/settings/key":
                env = str(f.get("env", ""))
                card = key_card(f.get("card"))
                row = svc.key_row(env)
                name = key_service_name(row or {"env": env})
                if not str(f.get("value") or "").strip() and row is not None:
                    # 6.F2: an empty field, said by the service's name, back at its row
                    raise ValueError(f"Paste the {name} first." + (" To check the saved one, press Test."
                                                                  if row.get("state") in ("saved", "env") else ""))
                ok, lines, kept_old, tested = svc.save_and_test_key(env, f.get("value", ""))
                msg = key_save_words(row or {"env": env}, ok, lines, kept_old, tested)
                at_ = FLASH_HERE if not ok and KEYS_PAGE_WORDS in msg else ""      # its field is where the answer shows
                if not tested:
                    fix_key = "notify_test"
                if ok and tested:
                    svc.after_key_ok()          # the jobs that stopped on this missing key run again now
                if wiz and _WIZ_STEP_RX.match(str(f.get("step") or "")):
                    # Save and test from the wizard comes back to the wizard's step; a failed test is said in
                    # the red box
                    return self._send(303, "ok", extra={"Location": f"/wizard?step={int(f['step'])}&"
                                                                    f"{'msg' if ok else 'error'}="
                                                                    + svc.flash_error(msg, at_)})
                if card and html_:
                    # 3.F8: back to the card it was typed on, open, the answer naming the service
                    return self._send(303, "ok" if ok else "refused", extra=dict(extra, Location=(
                        f"/settings?tab=integrations&open={card}&{'msg' if ok else 'error'}="
                        + svc.flash_error(msg, at_) + f"#int-{card}")))
                if not ok and html_:
                    return self._send(303, "ok", extra=dict(extra, Location="/settings?error=" + svc.flash_error(msg, at_)
                                                            + "#key-" + urllib.parse.quote(env, safe="")))
                extra["_anchor"] = "#key-" + urllib.parse.quote(env, safe="")      # back to its row (a name save_key accepted)
            elif path == "/settings/remove":
                env = f.get("env", "")
                if env not in (svc._store().get("keys") or {}):
                    raise ValueError("no key by that name is saved here")
                if f.get("confirmed") == "1" and not self._ctok_take("/settings/remove", f, tok):
                    # decision 2 (1.1.0): only the confirm page's own form removes it; a browser gets the page again
                    if not html_:
                        return self._send(403, CONFIRM_TOKEN_REFUSAL)
                    f = {k: v for k, v in f.items() if k not in CONFIRM_FIELDS}
                if f.get("confirmed") != "1":
                    if not html_:
                        raise ValueError(CONFIRM_PAGE_FIRST)
                    self._readable = True
                    # the row's own name ("Plex token"), the variable after it
                    lbl = key_service_name(svc.key_row(env) or {}) if svc.key_row(env) else ""
                    uses = svc.key_uses(env)
                    return self._send(200, render_confirm(
                        "Confirm", (f"<h2>Remove the saved {_e(lbl)} ({_e(env)})?</h2>" if lbl else
                                    f"<h2>Remove the saved key {_e(env)}?</h2>") +
                        (
                            "<p>What reads it, and stops working until a key is saved again:</p><ul>"
                            + "".join(f"<li>{_e(u)}</li>" for u in uses) + "</ul>" if uses else
                            "<p>No setting names it now: nothing reads it.</p>" if not lbl else ""),
                        "/settings/remove", self._ctok("/settings/remove", {"env": env}), f"Remove the {lbl or 'key'}",
                        "/settings?tab=keys#key-" + urllib.parse.quote(env, safe=""), tone="warn",
                        does=("Optimizearr forgets this key. " + (
                            "Everything listed below stops working until you save it here again or set the variable "
                            "on the container." if uses else
                            "What reads it fails until you save it here again or set the variable on the container."
                            if lbl else "Nothing reads it, so nothing stops.")),
                        keeps="Nothing changes in the app itself: its key or token there stays as it is.",
                        undo="none; save the key again on Settings → Keys.",
                        detail="Removed from <code>secrets.json</code>."),
                        "text/html; charset=utf-8")
                row = svc.key_row(env)
                svc.remove_key(env)
                msg = (f"{key_service_name(row)} removed from the saved keys." if row else
                       f"The saved key {env[:64]} removed: no setting named it.")
                extra["_anchor"] = "#key-" + urllib.parse.quote(env, safe="") if row else "#unused-keys"
            elif f.get("client"):
                # a download client card's Test: a kind from the fixed list, never an address from the request
                tab = "integrations"
                server = f.get("server") or None
                kind = svc.check_client_kind(f.get("client"), server)
                ok, lines = svc.test_client(kind, server) if server else svc.test_client(kind)
                # 3.F1: said by the card's own name, not the config's ("transmission works: …")
                msg = client_test_words(kind, key_test_words(lines) or ("It answered." if ok else "The test failed."))
                if html_:
                    return self._send(303, "ok" if ok else "refused", extra=dict(extra, Location=(
                        f"/settings?tab=integrations&open={kind}&{'msg' if ok else 'error'}="
                        + svc.flash_error(msg) + f"#int-{kind}")))
            else:
                env = str(f.get("env", ""))
                row = svc.key_row(env)
                if row is not None and key_is_notify(row):
                    raise ValueError(f"The {key_service_name(row)} isn't tested here: press Send test on Settings → "
                                     "Notifications to send one.")
                ok, lines = svc.test_key(env)
                name = key_service_name(row or {"env": env})
                msg = key_test_words(lines) or (f"{name} works." if ok else f"{name} failed the test.")
                card = key_card(f.get("card"))
                if card and html_:
                    return self._send(303, "ok" if ok else "refused", extra=dict(extra, Location=(
                        f"/settings?tab=integrations&open={card}&{'msg' if ok else 'error'}="
                        + svc.flash_error(msg) + f"#int-{card}")))
                if html_ and row is not None:
                    if not ok:
                        return self._send(303, "ok", extra=dict(extra, Location="/settings?error="
                                                                + svc.flash_error(msg) + "#key-"
                                                                + urllib.parse.quote(env, safe="")))
                    extra["_anchor"] = "#key-" + urllib.parse.quote(env, safe="")
        except (ValueError, OSError) as e:
            if html_ and self._locked:           # the choice page's own form: every other page is locked
                return self._choice_refused(e, html_)
            if html_ and path == CONFIG_POST and isinstance(e, NothingToSave):
                # K1: a save with no edits is a note (blue) back on its tab, the card it came from still open; the
                # browser lands on the note (#msg), not the card's anchor below it, so the answer is in view
                base_ = settings_form_back(f, tab).partition("#")[0]
                if "Set-Cookie" in extra:      # C20 (1.0.8): the General card's page width changed, nothing else
                    return self._send(303, "ok", extra=dict(extra, Location=back_with(
                        base_, "msg", svc.flash_error(WIDTH_SET_WORDS)) + "#msg"))
                return self._send(303, "ok", extra={"Location": back_with(base_, "note", svc.flash_error(e.words))
                                                    + "#msg"})
            # 3.3: an out-of-date form says so on its own tab, with a link that draws that tab again
            efix = (f"reload_int_{f.get('block')}" if f.get("section") == "integration" and
                    f.get("block") in INTEGRATION_ORDER else f"reload_{tab}") if e.args[:1] == (STALE_SETTINGS,) else ""
            if html_ and path == "/settings/password" and wiz:
                return self._send(303, "refused", extra={"Location": "/wizard?step=1&error=" + svc.flash_error(refusal_text(e))})
            if html_ and path == "/settings/key" and wiz and _WIZ_STEP_RX.match(str(f.get("step") or "")):
                return self._send(303, "refused", extra={"Location": f"/wizard?step={int(f['step'])}&error="
                                                                     + svc.flash_error(refusal_text(e))})
            if html_ and path in ("/settings/key", "/settings/test") and key_card(f.get("card")):
                card = key_card(f.get("card"))      # back to the card it was pressed on, the error there
                return self._send(303, "refused", extra={"Location": f"/settings?tab=integrations&open={card}&error="
                                                                     f"{svc.flash_error(refusal_text(e))}#int-{card}"})
            if html_ and path in ("/settings/key", "/settings/test") and \
                    _ENV_ANCHOR_RX.match(str(f.get("env") or "")) and svc.key_row(str(f.get("env"))) is not None:
                # back to the row the key was typed in (6.F2), the error at the top
                return self._send(303, "refused", extra={"Location": "/settings?error="
                                                                     + svc.flash_error(refusal_text(e)) + "#key-"
                                                                     + urllib.parse.quote(str(f["env"]), safe="")})
            if html_ and path == CONFIG_POST and f.get("section") == "ls_delete":
                return self._send(303, "refused", extra={"Location": "/leaving-soon?error=" + svc.flash_error(refusal_text(e))})
            if html_ and path == CONFIG_POST and f.get("section") == "connection":
                # 6.F7: back to the Connection form with the method (and what was typed) kept, the reason at its field
                return self._send(303, "refused", extra={"Location": "/settings?tab=general&error=" + svc.flash_error(
                    refusal_text(e), efix) + connection_kept_query(svc, f) + "#connection"})
            if html_ and path == CONFIG_POST and f.get("section") == "job_on" and \
                    turn_on_back(f.get("back")) != "/settings?tab=schedule":
                # Turn on and run now… refused: back to the page it was pressed on, not Schedule
                return self._send(303, "refused", extra={"Location": flash_to(turn_on_back(f.get("back")), "error",
                                                                              svc.flash_error(refusal_text(e)))})
            if html_ and path == CONFIG_POST and f.get("section") == "integration" and \
                    f.get("block") in INTEGRATION_ORDER:
                # the card that was being filled in stays open, the error inside it
                b = f["block"]
                tk = svc.keep_typed(b, f)
                said_ = refusal_text(e)
                if tk and efix:
                    # 3.3: the typed values are back in the card: say so, and no Reload link (it would drop them)
                    said_, efix = STALE_SETTINGS_KEPT, ""
                return self._send(303, "refused", extra={"Location": f"/settings?tab={tab}&open={b}&error="
                                                                     f"{svc.flash_error(said_, efix)}"
                                                                     + (f"&typed={tk}" if tk else "") + f"#int-{b}"})
            if html_ and path == CONFIG_POST and f.get("section") == "instance_add":
                return self._send(303, "refused", extra={"Location": "/settings?tab=libraries&error="
                                                                     f"{svc.flash_error(refusal_text(e), efix)}#msg"})
            if html_ and path == CONFIG_POST and f.get("section") in ("instance_remove", "ls_libraries", "writer_switch",
                                                                      "integration_remove", "integration_add",
                                                                      "integration_server",
                                                                      "integration_server_remove"):
                # 3.13: back to the row or card it was pressed on, its fold open, the reason there
                base_, _, frag_ = settings_form_back(f, tab).partition("#")
                return self._send(303, "refused", extra={"Location": back_with(base_, "error", svc.flash_error(
                    refusal_text(e), efix)) + "#" + (frag_ or "msg")})
            if html_ and path == CONFIG_POST and f.get("section") == "schedule" and not efix:
                # 6.F3: a refused Schedule save comes back as it was typed, the field's group open and its message
                # beside it (the box at the top says it once too)
                # a schedule changed since the page was drawn (SCHEDULE_STALE): the fresh form, never the old values
                vals = schedule_typed_values(f, e) if SCHEDULE_STALE not in e.args else {}
                tk = svc.keep_typed("schedule", f, vals) if vals else ""
                job = vals.get("_job") if vals else None
                said_ = refusal_text(e) + (" What you typed is kept below." if tk else "")
                return self._send(303, "refused", extra={"Location": "/settings?tab=schedule" + (
                    f"&open={job}" if job else "") + "&error=" + svc.flash_error(said_) + (
                    f"&typed={tk}" if tk else "") + (f"#job-{job}" if job else "")})
            if html_:
                # 1.1.2 (R18-07): to the message, which is focused and read out
                return self._send(303, "refused", extra={"Location": f"/settings?tab={tab}&"
                                                         + "error=" + svc.flash_error(refusal_text(e), efix)
                                                         + "#msg"})
            return self._send(400, f"{arrtool.redact(e)}\n")
        if html_ and self._locked and path == "/settings/password" and f.get("next") == "choice":
            # from the choice page: Status, or the setup wizard on a new install
            return self._send(303, "ok", extra=dict(extra, Location=flash_to("/", "msg", svc.flash_error(msg))))
        if html_ and path == "/settings/password" and wiz:
            return self._send(303, "ok", extra=dict(extra, Location="/wizard?step=2&msg=" + svc.flash_error(
                "Password set: this browser stays logged in.")))
        if html_:
            # 1.1.2 (R18-07): a save with no place of its own to come back to lands on its message (id=msg)
            anchor = extra.pop("_anchor", "") or "#msg"
            return self._send(303, "ok", extra=dict(extra, Location=f"/settings?tab={tab}&"
                                                    + "msg=" + svc.flash_error(msg, fix_key) + open_q + anchor))
        extra.pop("_anchor", None)
        return self._send(200, json.dumps({"ok": True, "message": msg}), "application/json", extra=extra)

    def _home_look_form(self, f, tok, sure, html_, back):
        """Password for me, home can look, on or off (_ops_post asked for the owner's login) -> the words for the page,
        or None when the answer went out already: the confirm page, or a refusal. ValueError: nothing was changed"""
        svc = self.service
        on = f.get("on")
        if on not in ("0", "1") or set(f) - {"on", "confirmed", "understood"}:
            raise ValueError(STALE_FORM)
        if on == "1":
            why = home_never() or ("post" if svc.svc.get("token_for") == "post" else "")
            if why:
                raise ValueError("home can look wasn't turned on: " + HOME_NEVER_WORDS[why])
            if sure and f.get("understood") != "1":
                raise ValueError("tick the box on the confirm page: it says who can look without a password")
            # as the viewer login: only the confirm page's own form, good once
            if sure and not self._ctok_take(HOME_POST, f, tok, ("understood",)):
                if not html_:
                    self._send(403, CONFIRM_TOKEN_REFUSAL)
                    return None
                sure = False
            if not sure:
                if not html_:
                    raise ValueError(CONFIRM_PAGE_FIRST)
                self._readable = True
                self._send(200, render_confirm(
                    "Confirm", f"<h2>Let home look without a password?</h2><p>{_e(HOME_CANT_TELL)}</p>",
                    HOME_POST, self._ctok(HOME_POST, {"on": "1"}, ("understood",)), "Let home look", back, danger=True,
                    check=HOME_TICK, does=_e(HOME_DOES), keeps=_e(HOME_KEEPS), risk="what someone has already read stays read.",
                    undo="turn it off on Settings → Login."),
                    "text/html; charset=utf-8")
                return None
        svc.set_home_look(on == "1")
        return ("Home can look now, without a password. Changes still need yours." if on == "1" else
               "Every page asks for a login again, at home too.")

    def _ops_post(self, path):
        """Settings: the read-only viewer's token and password, Roll back… a config backup and Mute… an
        alert key. Logged in as the owner, same origin, a page login set, and a confirm page every time.
        The viewer token is shown once, in this answer only; its hash is saved."""
        svc = self.service
        html_ = "text/html" in (self.headers.get("Accept") or "")
        tab = {VIEWER_POST: "login", HOME_POST: "login", ROLLBACK_POST: "general", MOVES_ROLLBACK_POST: "general",
               LISTS_ROLLBACK_POST: "general",
               MUTE_POST: "notifications"}[path]
        back = "/settings" + ("" if tab == SETTINGS_FIRST else f"?tab={tab}")

        def confirm(body, fields, label, danger=False, inputs="", undo=None):
            # danger: True for the red confirm, "warn" for the amber one (a change that can be put right again)
            if not html_:
                raise ValueError("add confirmed=1 to do it: nothing was changed")
            self._readable = True
            return self._send(200, render_confirm("Confirm", body, path, fields, label, back,
                                                  danger=danger is True, tone="warn" if danger == "warn" else None,
                                                  inputs=inputs, undo=undo), "text/html; charset=utf-8")
        try:
            f = self._form()
            tok = f.pop(CONFIRM_TOKEN_FIELD, "")
            if path == ROLLBACK_POST and f.get("back") in UNDO_BACKS:
                back = f["back"]                                     # U3-4 (1.3.0): pressed on the Undo list
            if not svc.auth_on():
                raise ValueError("set a password first: this is only offered on a page that has a login")
            sure = f.get("confirmed") == "1"
            if path == HOME_POST:
                msg = self._home_look_form(f, tok, sure, html_, back)
                if msg is None:
                    return None
            elif path == VIEWER_POST:
                act = f.get("action", "")
                if act not in VIEWER_ACTIONS:
                    raise ValueError("action must be " + ", ".join(VIEWER_ACTIONS))
                if sure and not self._ctok_take(path, f, tok, VIEWER_TYPED):
                    # decision 2 (1.1.0): only the confirm page's own form; a browser gets the page again
                    if not html_:
                        return self._send(403, CONFIRM_TOKEN_REFUSAL)
                    sure = False
                if not sure:
                    if not html_:
                        raise ValueError(CONFIRM_PAGE_FIRST)
                    body_, fields_, label_, danger_, inputs_ = viewer_confirm(act, svc.viewer_state())
                    return confirm(body_, self._ctok(path, fields_, VIEWER_TYPED), label_, danger_, inputs_)
                if act in ("token-create", "token-rotate"):
                    tok = svc.create_viewer_token()
                    if html_:
                        self._readable = True
                        return self._send(200, render_viewer_token(tok, act == "token-rotate"),
                                          "text/html; charset=utf-8")
                    return self._send(200, json.dumps({"ok": True, "token": tok}), "application/json")
                if act == "token-remove":
                    svc.remove_viewer_token()
                    msg = "The viewer token was removed: it no longer works."
                elif act == "password-set":
                    svc.set_viewer_password(f.get("new", ""), f.get("again", ""))
                    msg = "Viewer password set. Whoever logs in with it can look at every page but change nothing."
                else:
                    svc.remove_viewer_password()
                    msg = "The viewer password was removed: viewer sessions have ended."
            elif path == ROLLBACK_POST:
                name = f.get("backup", "")
                keep = {"backup": name, **({"back": back} if back in UNDO_BACKS else {})}
                if svc.pending_edits():
                    raise ValueError("a change is staged on Changes: apply or discard it first (a roll back leaves "
                                     "config/pending alone, so the two would overwrite each other)")
                old = svc._config_backup(name)
                svc.config_model_check(old)                         # refused before the confirm page, too
                # a backup that turns a writer back on gets Schedule's red confirm and its tick box
                on = writers_turned_on(svc.cfg, old)
                if on and sure and f.get("understood") != "1":
                    raise ValueError("tick the box on the confirm page: this roll back turns on jobs that change "
                                     "things; nothing was changed")
                if not sure:
                    n = len(svc.config_backup_diff(name))
                    words, arr = rollback_words(svc.config_path, old)
                    if on:
                        if not html_:
                            raise ValueError("add confirmed=1 to do it: nothing was changed")
                        self._readable = True
                        return self._send(200, render_confirm(
                            "Confirm", rollback_danger_text(name, n, on, words, arr), path, keep,
                            "Roll back and turn them on", back, danger=True, check=SCHEDULE_UNDERSTOOD),
                            "text/html; charset=utf-8")
                    return confirm(rollback_confirm(name, n, words, arr), keep,
                                   f"Roll back to {backup_when_words(name)}")
                msg = svc.config_rollback(name)
            elif path == MOVES_ROLLBACK_POST:
                name = f.get("backup", "")
                if svc.pending_edits():
                    raise ValueError("a change is staged on Changes: apply or discard it first (a roll back leaves "
                                     "config/pending alone, so the two would overwrite each other)")
                _text, doc = svc._moves_backup(name)
                svc.moves_model_check(doc)                          # refused before the confirm page, too
                if not sure:
                    return confirm(moves_rollback_confirm(name, svc.moves_rollback_words(name)), {"backup": name},
                                   f"Roll the rank moves back to {name}")
                msg = svc.moves_rollback(name)
            elif path == LISTS_ROLLBACK_POST:
                name = f.get("backup", "")
                if not sure:
                    rows, edits, left = svc.lists_rollback_plan(name)       # refused before the confirm page, too
                    return confirm(lists_rollback_confirm(name, rows, len(edits), left), {"backup": name},
                                   f"Stage {plural(len(edits), 'title')}" if edits else None)
                msg = svc.stage_lists_rollback(name)
                back = "/changes"
            else:
                act = f.get("action", "")
                if act == "mute":
                    key, days = svc.mute_check(f.get("key"), f.get("days"))
                    if not sure:
                        return confirm(mute_confirm(key, days), {"action": "mute", "key": key, "days": days},
                                       f"Mute for {plural(MUTE_DAYS[days], 'day')}" if MUTE_DAYS.get(days)
                                       else "Mute until I unmute it")
                    msg = svc.set_mute(key, days)
                elif act == "unmute":
                    key, _ = svc.mute_check(f.get("key"))
                    if not sure:
                        return confirm(f"<h2>Unmute {_e(alert_title(key))}?</h2><p>Its alerts are sent again as they "
                                       "come.</p>", {"action": "unmute", "key": key}, "Unmute it",
                                       undo="mute it again from Settings → Notifications.")
                    msg = svc.unmute(key)
                else:
                    raise ValueError("action must be mute or unmute")
        except (ValueError, OSError) as e:
            if html_:
                return self._send(303, "refused", extra={"Location": back + ("&" if "?" in back else "?") + "error=" +
                                                          svc.flash_error(str(e))})
            return self._send(400, f"{arrtool.redact(e)}\n")
        if html_:
            return self._send(303, "ok", extra={"Location": back + ("&" if "?" in back else "?") + "msg=" +
                                                svc.flash_error(msg)})
        return self._send(200, json.dumps({"ok": True, "message": msg}), "application/json")

    def _job_on_done(self, f, msg, html_):
        """Turn on and run now, after the save: queue the job once (Run now's own checks) and go back to its page"""
        svc, n = self.service, f.get("job")
        try:
            msg += " " + svc.run_now(n)
        except ValueError as e:
            msg += f" Not run now: {arrtool.redact(e)}"
        back = turn_on_back(f.get("back"))
        if html_:
            return self._send(303, "ok", extra={"Location": back_with(back, "msg", svc.flash_error(msg))})
        return self._send(200, json.dumps({"ok": True, "message": msg}), "application/json")

    def _bundle_post(self):
        """System → About → Download support bundle: logged in (so only on a page that has a login), same-origin only"""
        svc = self.service
        try:
            f = self._form()
            if not svc.auth_on():
                raise ValueError("set a password first: the support bundle is only offered on a page that has a login")
            name, data = svc.support_bundle(f.get("titles") == "on")
        except BlockingIOError as e:
            return self._send(429, f"{arrtool.redact(e)}\n", extra={"Retry-After": "5"})
        except ValueError as e:
            if "text/html" in (self.headers.get("Accept") or ""):
                return self._send(303, "refused", extra={"Location": "/system/about?error=" +
                                                         svc.flash_error(str(e)) + "#support"})
            return self._send(400, f"{arrtool.redact(e)}\n")
        return self._send(200, data, "application/zip", extra={"Content-Disposition": f'attachment; filename="{name}"'})

    def _apply_post(self):
        """Apply the plan the Changes page showed: logged in, a page password or token set, and a confirm page every
        time (login once, as the arr apps; no password re-entry). docs/write-gates.md, "Formats
        and profiles"."""
        svc = self.service
        html_ = "text/html" in (self.headers.get("Accept") or "")
        replan = False
        try:
            f = self._form()
            tok = f.pop(CONFIRM_TOKEN_FIELD, "")
            if not svc.auth_on():
                raise ValueError("Apply needs a login: set a page password on Settings first")
            if (svc.plan_details() or {}).get("deletes") and f.get("ack") != "on":
                raise ValueError("tick that you read the format deletes: nothing was applied")
            # before the confirm page too: the page where the owner decides never names an old or out-of-date plan
            stale = svc.apply_refusal(f.get("plan", "")) or apply_refused_plan(svc.changes_status())
            if stale:
                p_, d_ = split_said(stale)
                # a refusal whose way forward is a new plan carries the Run plan again button in its box
                replan = bool(re.search(r"\brun plan again\b", p_, re.I))
                raise ValueError(said_with(p_.rstrip(". ") + ". Nothing was applied.", d_))
            if f.get("confirmed") == "1" and not self._ctok_take(APPLY_POST, f, tok):
                # decision 2 (1.1.0): only the confirm page's own form applies; a browser gets the page again
                if not html_:
                    return self._send(403, CONFIRM_TOKEN_REFUSAL)
                f = {k: v for k, v in f.items() if k not in CONFIRM_FIELDS}
            # 1.1.1 A1: a plan that demotes files on disk (or couldn't check them) gets a red confirm with its own
            # tick box, bound to the list's digest; arrtool's --confirm-demotions is passed only then
            dmo = plan_demotions(svc.plan_details())
            if f.get("confirmed") != "1":
                pl = svc.plan_details() or {}
                cs_ = svc.changes_status()
                if not html_:
                    raise ValueError(CONFIRM_PAGE_FIRST.replace("nothing was changed", "nothing was applied"))
                self._readable = True
                failed = apply_failed_html(cs_.get("apply"), cs_.get("plan"), cs_)
                fields = {k: v for k, v in f.items() if k != "demotions"}
                if dmo:
                    fields["demotions"] = dmo.get("digest") or "none"
                # a failed last Apply: the amber header, not Apply's green one, over the red line; files demoted: red
                return self._send(200, render_confirm(
                    "Confirm", apply_confirm_text(f, pl, svc.cfg, plan_other_config(cs_), cs_.get("edits"),
                                                  failed, (cs_.get("plan") or {}).get("at"),
                                                  health=changes_lib_health(svc.report("fleet"),
                                                                            allowed_versions(svc.cfg)),
                                                  only=(cs_.get("plan") or {}).get("only"),
                                                  search=svc.apply_search_note(),
                                                  import_lines=import_effect_lines(svc, cs_.get("edits") or [], svc.auth_on())),
                    APPLY_POST, self._ctok(APPLY_POST, fields), apply_confirm_label(pl),
                    "/changes#apply", danger=bool(dmo), tone=None if dmo else "warn" if failed else None,
                    check=DEMOTIONS_TICK if dmo else None), "text/html; charset=utf-8")
            if dmo:
                if f.get("demotions") != (dmo.get("digest") or "none"):
                    raise ValueError("the files demoted changed since the confirm page: reload Changes and read "
                                     "them again. Nothing was applied.")
                if f.get("understood") != "1":
                    raise ValueError("tick that you read the files demoted: nothing was applied")
            fu = self._forward_user()
            who = f"{'token' if svc.token else 'password'} login, confirmed, {self.client_address[0]}"
            if fu:
                who += ", proxy user " + re.sub(r"[^A-Za-z0-9@._-]", "_", fu)[:64]
            svc.queue_apply(f.get("plan", ""), who, demotions=(dmo.get("digest") or "none") if dmo else None)
        except ValueError as e:
            if html_:
                return self._send(303, "refused", extra={"Location": "/changes?error=" + svc.flash_error(
                    arrtool.redact(e), fix="replan" if replan else "")})
            return self._send(400, f"{arrtool.redact(e)}\n")
        if html_:
            return self._send(303, "queued", extra={"Location": "/changes#apply"})
        return self._send(200, json.dumps({"ok": True, "message": "apply queued"}), "application/json")

    def _who(self, svc):
        fu = self._forward_user()
        who = f"{'token' if svc.token else 'password'} login, confirmed, {self.client_address[0]}"
        return who + (", proxy user " + re.sub(r"[^A-Za-z0-9@._-]", "_", fu)[:64] if fu else "")

    def _restore_post(self):
        """Backups → Restore…: one backup, one library. The dry run on a danger confirm page (a tick box this checks,
        and arrtool's --understood), then a queued restore. docs/write-gates.md, "Restore and rename from the page"."""
        svc = self.service
        try:
            f = self._form()
        except ValueError as e:
            return self._send(400, f"{arrtool.redact(e)}\n")
        name, inst = f.get("backup", ""), f.get("instance", "")
        meta = {"backup": name, "instance": inst}
        back = f.get("back") if f.get("back") in UNDO_BACKS else ""      # U3-4: Cancel and a refusal go back there
        try:
            if not BACKUP_DIR_RX.match(name) or not arrtool.INSTANCE_NAME_RX.match(inst) or ".." in inst:
                raise ValueError("pick a backup and a library from Undo an apply")
            why = svc.page_write_refusal("restore", meta)
            if why:
                raise ValueError(why)
            if f.get("confirmed") != "1":
                text, ok = svc.restore_preview(name, inst)
                self._readable = True
                if not ok:
                    return self._send(200, page("Restore", restore_refused_html(text, inst)), "text/html; charset=utf-8")
                pre_apply = name.startswith("pre-apply-")
                return self._send(200, render_confirm(
                    "Restore", f"<h2>Restore {_e(inst)} from {_e(name)}?</h2>" + "".join(
                        f"<p class=warn>{w}</p>" for w in [later_applies_words(later_applies(
                            svc.activity_backups(), name, [inst]), inst)] if w) + restore_dry_run_html(text, inst)
                    + "<p class='warn rcnote'>" + restore_config_note((svc.apply_result or {}).get("kept") if pre_apply
                                                                      else None, after_apply=pre_apply, lines=True)
                    + "</p>",
                    RESTORE_POST, {**meta, **({"back": back} if back else {})}, f"Restore {inst}",
                    back or "/backups", danger=True, check=restore_understood(text),
                    does=f"A backup of {_e(inst)} as it is now is taken first, then the values listed below go back. The upgrade "
                         "search is held until the config check passes again, which needs your config to match the restored "
                         "library (see below).",
                    keeps="Your movies and shows, every other library and Optimizearr's own settings. No quality profile is "
                          "deleted.",
                    undo="restore the backup it takes first (a Restore… button for it appears on Undo an apply after the "
                         "run)."),
                    "text/html; charset=utf-8")
            if f.get("understood") != "1":
                raise ValueError("tick that you read the dry run: nothing was restored")
            svc.queue_page_write("restore", svc.restore_args(name, inst, apply=True), meta, self._who(svc))
        except BlockingIOError as e:
            return self._send(429, f"{arrtool.redact(e)}\n", extra={"Retry-After": "5"})
        except ValueError as e:
            return self._send(303, "refused", extra={"Location": back_with(back or "/backups", "error",
                                                                           svc.flash_error(str(e)))})
        return self._send(303, "queued", extra={"Location": "/backups?done=1#restore"})

    def _naming_post(self):
        """Naming fix: rename-plan (reads), then each write step behind a confirm page; a batch only after the owner
        ticked "I checked the pilot" for the format in force (arrtool checks its pilot record too)"""
        svc = self.service
        try:
            f = self._form()
        except ValueError as e:
            return self._send(400, f"{arrtool.redact(e)}\n")
        do = f.get("do", "")
        try:
            if not svc.auth_on():
                if do == "join" and "text/html" not in (self.headers.get("Accept") or ""):
                    return self._send(400, NOPASS_TIP_CONFIG + "\n")        # it saves a setting: as Searched first
                raise ValueError("this needs a login: set a page password on Settings first")
            if do == "pilot-checked":
                inst = f.get("instance", "")
                if not arrtool.INSTANCE_NAME_RX.match(inst) or f.get("understood") != "1":
                    raise ValueError("tick that you checked the pilot in your media server")
                svc.naming_pilot_checked(inst)
                return self._send(303, "ok", extra={"Location": "/naming?done=checked"})
            if do == "join":
                svc.naming_join_save({k[4:] for k, v in f.items() if k.startswith("lib_") and v == "1"})
                return self._send(303, "ok", extra={"Location": "/naming?done=join"})
            kind = NAMING_STEP.get(do)
            if not kind:
                raise ValueError("unknown step")
            meta = {}
            if do == "pilot":
                if not re.match(r"^\d{1,4}\Z", f.get("i", "")):
                    raise ValueError("pick a title from the list")
                meta["i"] = int(f["i"])
                if f.get("confirmed") == "1":
                    meta["t"] = f.get("t", "")[:200]
            if do == "batch":
                if f.get("limit") not in {str(b) for b in NAMING_BATCHES}:
                    raise ValueError(f"a batch is {', '.join(map(str, NAMING_BATCHES))} titles")
                meta["limit"] = int(f["limit"])
            why = svc.page_write_refusal(kind, meta)
            if why:
                raise ValueError(why)
            if do != "plan" and f.get("confirmed") != "1":
                self._readable = True
                fields = {"do": do, **{k: str(v) for k, v in meta.items()}}
                if do == "pilot":
                    fields["t"] = naming_pick_key(svc.naming_state()["order"][meta["i"]])
                    # the pilot's confirm shows the arr's own rename preview, as the title page's Rename… does
                    # (read-only; the page shows no table when it can't be read)
                    meta = dict(meta, files=svc.naming_pilot_files(meta["i"]))
                return self._send(200, render_confirm(
                    "Naming fix", naming_confirm_text(kind, svc.naming_state(), meta), NAMING_POST, fields,
                    {"set-format": "Set the format", "pilot": "Rename it",
                      "batch": f"Rename up to {meta.get('limit')} titles"}[do], "/naming",
                    danger=do == "batch", check=BATCH_UNDERSTOOD if do == "batch" else None),
                    "text/html; charset=utf-8")
            if do == "batch" and f.get("understood") != "1":
                raise ValueError("tick that you checked the pilot: nothing was renamed")
            svc.queue_page_write(kind, svc.naming_args(kind, meta), meta, self._who(svc))
        except ValueError as e:
            return self._send(303, "refused", extra={"Location": "/naming?error=" + svc.flash_error(str(e))})
        return self._send(303, "queued", extra={"Location": f"/naming?done={do}"})

    def _change_post(self, path):
        """staged-change actions: write /config/pending or queue a read-only plan. Never touch an arr."""
        svc = self.service
        dest, msg, fixkey = "/changes", "", ""
        f = {}
        drops0 = ties0 = None
        try:
            if path in LADDER_DROP_POSTS:        # 1.1.3 (RANKS-1): what was under the line before this press
                drops0 = ladder_staged_drops(svc, svc.load_model(), svc.pending_edits())
            if path in LADDER_DROP_POSTS + ("/changes/remove",):       # 1.1.8 (X4-1): and which ranks were tied
                ties0 = ladder_staged_ties(svc, svc.load_model(), svc.pending_edits())
            if path == BULK_POST:
                got = self._form(BULK_FORM_MAX, pairs=True)
                f = dict(got)
                if f.get("back") in BULK_BACKS or fix_list_back(f.get("back")) or STYLES_BACK_RX.match(str(f.get("back") or "")) or \
                        HOGS_BACK_RX.match(str(f.get("back") or "")):
                    dest = f["back"]
                picks, left = svc.fix_overlay_picks([v for k, v in got if k == "id"], f.get("variant", ""))
                picks = [v for k, v in got if k == "sel"] + picks
                if left and not picks:
                    # 1.1.3 (G-02): rows were ticked, none can be staged like this: which, and why
                    raise ValueError(f"nothing staged: {left_out_words(left)}.")
                n, skipped = svc.stage_bulk(f.get("variant", ""), picks, keep_guard=f.get("from_rule") == "1", **({"note": f["note"]} if f.get("note") else {}))
                lib_ = re.match(r"^/styles\?lib=([A-Za-z0-9_.-]{1,100})", str(f.get("back") or ""))
                if lib_ and STYLES_BACK_RX.match(str(f.get("back") or "")):
                    # 1.1.2 (R08-7): Titles by style says the move and the library
                    msg = (f"Staged {plural(n, 'title')} to move to {f.get('variant')} in {lib_.group(1)}. Plan and "
                           "Apply on Changes.")
                elif f.get("variant") == "Keep":
                    msg = f"{plural(n, 'title')} will stay. One step left: apply them on Changes."
                else:
                    msg = (f"Staged {plural(n, 'title')} as {variant_words(f.get('variant'))} on Changes: plan and "
                           "Apply to make it real.")
                msg += (f" Skipped {len(skipped)}: " + "; ".join(skipped[:3]) + "." if skipped else "")
                msg += (f" Left out: {left_out_words(left)}." if left else "")
                fixkey = "changes_review"
                f = {}
            elif path == "/changes/profile":
                f = self._form(PROFILE_FORM_MAX)
                inst_ = str(f.get("instance") or "")
                lib_ok = arrtool.INSTANCE_NAME_RX.match(inst_)
                dest = page_url("/profiles", lib=inst_ if lib_ok else None)
                if f.get("section") == "thresholds":
                    # 1.1.2 (owner decision 3): a refusal is said where the form was: the Ladder's profile line,
                    # or the library's score thresholds on Profiles
                    dest = page_url(LADDER_PATH, lib=inst_ if lib_ok else None, th="1") + "#lband" \
                        if f.get("back") == "ladder" \
                        else (page_url("/profiles", lib=inst_, at="th") + f"#lib-{inst_}-th" if lib_ok else dest)
                e = profile_form_edit(f)
                # 1.1.2 (R08-1): the form's fields laid over the entry as staged now, so a blank field keeps its
                # value; (R08-3) back to the library's comparison, the flash naming the change
                m_ = sorted({str(t).strip().lower() for t in e["match"]}) if isinstance(e.get("match"), list) \
                    else str(e.get("match") or "").strip()
                base = svc.profile_entry_staged(inst_, e["section"], m_)
                live_qp = None
                if e["section"] == THRESHOLD_SECTION:
                    live_qp = svc.threshold_defaults(inst_)       # a value the config leaves out: the default
                if e["section"] == "quality_profiles":
                    fi_ = ((svc.report("fleet") or {}).get("instances") or {}).get(inst_) or {}
                    live_qp = next((p for p in ((fi_.get("profiles") or {}).get("quality") or [])
                                    if isinstance(p, dict) and p.get("name") == m_), None) \
                        if isinstance(fi_, dict) and isinstance(fi_.get("profiles"), dict) else None
                words = profile_stage_words(e, base, live_qp)
                merged, unchecked = profile_stage_merge(e, base), ""
                if e["section"] == "quality_profiles" and e.get("value"):
                    # 1.1.3 (RANKS-3): a name the plan would stop on is refused here, where it was typed
                    why, unchecked = svc.profile_cutoff_refusal(inst_, m_, merged["value"], e["value"])
                    if why:
                        raise ValueError(why)
                back_ = ""
                try:
                    done = svc.stage_one(svc.threshold_as_today(merged))
                    if done.nothing:
                        back_ = words.replace("Staged: ", "Unstaged: ", 1) + ", as it is now. "
                except NothingToStage as x:
                    words = words if words.startswith("Nothing") else str(x).rstrip(".")
                if e["section"] == THRESHOLD_SECTION:
                    pass                         # where the form was (above)
                elif lib_ok:
                    # 1.1.2 (S02-R2-02): the result is said in that comparison card, where the press lands
                    dest = page_url("/profiles", lib=inst_, at="cmp") + f"#lib-{inst_}-cmp"
                # S06-04: the plan queues itself, as on Changes; a Stage that changed nothing queues nothing
                msg = words + "." if words.startswith("Nothing") else \
                    back_ + plan_after_stage(svc, away=True)[1] if back_ else \
                    words + ". " + (unchecked + " " if unchecked else "") + plan_after_stage(svc, away=True)[1]
                fixkey = "changes_review"
                f = {}
            elif path in (TRASH_FORMAT_POST, TRASH_SIZES_POST):
                f = self._form()
                dest = str(f.get("back")) if TEMPLATES_BACK_RX.match(str(f.get("back") or "")) else \
                    ("/templates?show=formats" if path == TRASH_FORMAT_POST else "/templates?show=sizes")
                if path == TRASH_FORMAT_POST:
                    what = svc.stage_trash_formats(f)
                else:
                    what = svc.stage_trash_sizes(f, svc.live_quality_names(str(f.get("instance") or "")))
                msg = f"Staged {what} on Changes. " + plan_after_stage(svc, away=True)[1]     # S06-04
                f = {}
            elif path == CTIER_POST:
                # Your own ranks (custom_tiers): add, change and remove go through a confirm page; up, down and place
                # stage at once. A cancel or a refusal of the first three lands on their tab; the rest at the row
                f = self._form()
                inst = str(f.get("instance") or "")
                own_form = f.get("do") in CTIER_CONFIRM_DO
                dest = ladder_dest(f) or (page_url(
                    LADDER_PATH, lib=inst if arrtool.INSTANCE_NAME_RX.match(inst) else None, tab="own",
                    open=str(f.get("key") or "")[:40] or None) if own_form else ladder_row_url(inst, f.get("key")))
                req = svc.custom_tier_request(f)
                if req["do"] in CTIER_CONFIRM_DO and f.get("confirmed") != "1":
                    if "text/html" not in (self.headers.get("Accept") or ""):
                        raise ValueError("send confirmed=1 to stage it: nothing was staged")
                    self._readable = True
                    fields = {k: str(f.get(k) or "") for k in ("do", "instance", "key", "name", "groups", "codec",
                                                                "place") if f.get(k) not in (None, "")}
                    label = {"add": "Stage the new rank", "edit": "Stage the change",
                             "remove": "Stage its removal"}[req["do"]]
                    return self._send(200, render_confirm("Confirm", ctier_confirm_text(req), CTIER_POST, fields,
                                                          label, dest, tone="warn" if req["do"] == "remove" else None,
                                                          **ctier_confirm_text(req).slots),
                                      "text/html; charset=utf-8")
                done = svc.stage_custom_tier(req)
                if own_form and not ladder_dest(f) and req.get("value"):
                    dest = ladder_row_url(inst, req["value"].get("name"))      # added or changed: at its row, open
                # round 2 (S02-R2-03): the plan queues itself (read only), as a stage on Changes does
                msg = f"Staged: {done}. " + staged_plan_words(svc.queue_plan_staged())
                fixkey = "changes_review"
                # round 2 (S04-R2-02): the in-place answer carries the staged count and the row's new score (text)
                self._rank_reply = rank_inplace_reply(svc, req.get("key"), None,
                                                      (req.get("value") or {}).get("score"))
                f = {}
            elif path == LEGACY_POST:
                # Legacy labels: a label's place, or the preset, staged as score overrides (stage(), the same edit as
                # Changes → Score override); back to the block, its result there
                f = self._form()
                inst = str(f.get("instance") or "")
                dest = page_url(LADDER_PATH, lib=inst if arrtool.INSTANCE_NAME_RX.match(inst) else None, tab="own",
                                at="legacy") + "#legacy"
                if f.get("back") == "organize":         # an old Organize page's press: the Ladder (1.1.2), at the row
                    dest = ladder_row_url(inst, f["key"] if LEGACY_KEY_RX.match(str(f.get("key") or "")) else None)
                dest = ladder_dest(f) or dest           # the Ladder's (1.1.2 preview): back there, at its row
                if f.get("preset") == "low":
                    done = svc.stage_legacy_preset(inst)
                elif "preset" in f:
                    raise ValueError(STALE_FORM)
                else:
                    if not f.get("place"):
                        raise ValueError("Pick a place for the label first: nothing was staged")
                    done = svc.stage_legacy(str(f.get("key") or ""), inst, str(f.get("place") or ""))
                if any(not w.endswith("already") for w in done):
                    # round 2 (S02-R2-03): the plan queues itself (read only), as a stage on Changes does
                    msg = "Staged: " + "; ".join(done) + ". " + staged_plan_words(svc.queue_plan_staged())
                    fixkey = "changes_review"        # S6: Changes as a link under the message
                    self._rank_reply = rank_inplace_reply(svc, f.get("key"))
                else:
                    msg = "Nothing to stage: " + "; ".join(done) + "."
                f = {}
            elif path == RANK_PLACE_POST:
                # 1.1.1 (backlog 40): Organize's Up, Down and Place for this version's x265 ranks, in one library.
                # Its own exact shape (rank_place_refusal); back to the Ladder, at the row it moved (an old
                # Preferences or Organize page's press too)
                f = self._form()
                inst = str(f.get("instance") or "")
                dest = ladder_dest(f) or ladder_row_url(inst, f.get("key"))
                if rank_place_refusal(f):
                    raise ValueError(STALE_FORM)
                if f["do"] == "place" and f.get("place") == RANK_PLACE_OWN:
                    # 1.1.2 (51; F6-2): your own score: the score it has now, staged as an override, its place off;
                    # then the rank's own score box on the Ladder, to type the number and press Enter
                    done, now = svc.stage_rank_own(str(f["key"]), inst)
                    dest = ladder_row_url(inst, f["key"])
                    msg = (f"Staged: {tier_word(str(f['key']))} keeps {fmt_n(now)} as your own score and is no "
                           "longer placed. Type the score you want in its box here and press Enter. "
                           + staged_plan_words(svc.queue_plan_staged()))
                    fixkey = "changes_review"
                    self._rank_reply = rank_inplace_reply(svc, f["key"], now, now)
                else:
                    done, was, now = svc.stage_rank_place(str(f["key"]), inst, str(f["do"]), f.get("place"),
                                                           shown=f.get("shown"))
                    # round 2 (S02-R2-03): the plan queues itself (read only), as a stage on Changes does
                    msg = rank_place_staged_words(str(f["key"]), inst, was, now, f.get("place"),
                                                  plan=staged_plan_words(svc.queue_plan_staged()))
                    if MOVE_JOINED in str(done):
                        msg += " " + MOVE_JOINED + str(done).partition(MOVE_JOINED)[2]
                    self._rank_reply = rank_inplace_reply(svc, f["key"], was, now)
                    fixkey = "changes_review"
                f = {}
            elif path == RANK_ORDER_POST:
                # 1.1.2 (the owner's decisions 2 and 12 of 2026-12-21): the Ladder's group move, or one rank's move
                # in every Managed library, after its preview. Its own exact shape (rank_order_refusal); back to the
                # Ladder, at the first rank it moved
                f = self._form()
                inst = str(f.get("instance") or "")
                keys = str(f.get("keys") or "").split(",")
                dest = page_url(LADDER_PATH, lib=inst if arrtool.INSTANCE_NAME_RX.match(inst) else None)
                if rank_order_refusal(f):
                    raise ValueError(STALE_FORM)
                done = svc.stage_rank_order(inst, keys, str(f["to"]), every=f.get("every") == "1")
                dest = ladder_dest(f, keys[0]) or dest
                msg = ("Staged: " + " ".join(d.rstrip(".") + "." for d in done) + " " +
                       staged_plan_words(svc.queue_plan_staged()) + " The plan lists any file that would score lower.")
                fixkey = "changes_review"
                f = {}
            elif path == LEGACY_STEP_POST:
                # Organize's Up and Down for a legacy label: one place from where it sits now (staged changes
                # included), worked out by the server. Its own exact shape (legacy_step_refusal); back to Organize
                f = self._form()
                inst = str(f.get("instance") or "")
                dest = ladder_dest(f) or ladder_row_url(inst, f.get("key"))
                if legacy_step_refusal(f):
                    raise ValueError(STALE_FORM)
                done, was, now = svc.stage_legacy_step(str(f["key"]), inst, str(f["do"]), shown=f.get("shown"))
                msg = (f"Staged: {legacy_label_word(tiers_data(), str(f['key'])) or str(f['key'])} goes "
                       f"{'up' if f['do'] == 'up' else 'down'} one place, from {fmt_n(was)} to {fmt_n(now)}, {inst} "
                       "only. " + staged_plan_words(svc.queue_plan_staged()))
                fixkey = "changes_review"
                self._rank_reply = rank_inplace_reply(svc, f["key"], was, now)
                f = {}
            elif path == TEMPLATE_POST:
                f = self._form()
                dest = "/templates"
                if TEMPLATE_BACK_RX.match(str(f.get("back") or "")):
                    dest = f["back"]
                name = svc.stage_template(f)
                msg = f"Staged {name} on Changes. " + plan_after_stage(svc, away=True)[1]       # S06-04
                f = {}
            else:
                f = self._form()
            if path in ("/changes/move", "/changes/score", "/changes/decision"):
                dest = "/changes?at=add#add"     # a refusal comes back to the form it came from
            tiers_back = None
            if path == "/changes/move" and f.get("back") == LADDER_BACK:
                # 1.1.2: the Ladder's Move a release group (and its suggested ranks' and rank moves' Stage): back to
                # the Ladder's library (a checked name), the result in that section, a refusal there too
                lb_ = str(f.get("lib") or f.get("library") or "")
                # 1.1.3 (RANKS-6): the form keeps the library it staged for (none sent: every library)
                in_ = str(f.get("library") or LADDER_EVERY)
                tiers_back = page_url(LADDER_PATH, lib=lb_ if arrtool.INSTANCE_NAME_RX.match(lb_) else None,
                                      library=in_ if arrtool.INSTANCE_NAME_RX.match(lb_) and
                                      (in_ == LADDER_EVERY or arrtool.INSTANCE_NAME_RX.match(in_)) else None,
                                      at="move") + "#" + LADDER_MOVE_ID
            dest = tiers_back or dest
            built = None
            ladder_score = path == "/changes/score" and f.get("back") == LADDER_BACK
            if ladder_score:
                # 1.1.2 preview: the Ladder's score typed in place. A rank's place comes off in the same step
                # (stage_ladder_score); back to the Ladder, at the row, a refusal there too
                dest = ladder_dest(f)
                done, was = svc.stage_ladder_score(str(f.get("key") or ""), str(f.get("instance") or ""),
                                                   str(f.get("value") or ""))
                msg = f"Staged: {done} (it was {fmt_n(was)}). " + staged_plan_words(svc.queue_plan_staged())
                fixkey = "changes_review"
            elif path == "/changes/move":
                built = {"kind": "move", "group": f.get("group", "").strip(), "tier": f.get("tier", "").lower()}
                if f.get("library"):                 # a move for that library only; blank: every library
                    built["instance"] = f["library"]
            elif path == "/changes/score":
                built = {"kind": "score", "instance": f.get("instance"), "key": f.get("key"),
                         "value": f.get("value", "").strip()}
            elif path == "/changes/decision":
                built = {"kind": "decision", "key": f.get("key"), "enabled": f.get("enabled")}
            if ladder_score:
                pass
            elif built is not None:
                # the result where it shows: step 1, the staged list. The words name this request's own edit, from
                # what stage() returned, never the list's last line (a click at the same moment may have added it)
                try:
                    edits = svc.stage_one(built) or []
                except NothingToStage as e:
                    # 1.1.2 (R05-01): nothing changes, so nothing is staged: a result, not an error
                    edits, msg = None, arrtool.redact(e)
                dest = tiers_back or "/changes?at=staged#staged"
                if edits is not None:
                    mine = [x for x in edits if svc._edit_key(x) == svc._edit_key(built)]
                    note_ = getattr(edits, "note", "")
                    st_, pw_ = plan_after_stage(svc)      # S06-06: one answer, said as it is
                    if getattr(edits, "nothing", False):
                        msg = note_ + " " + pw_
                    else:
                        msg = (f"Staged: {describe_edit(mine[-1]) if mine else 'the change'}. " + pw_
                               + (f"\nCareful: {note_}" if note_ else ""))
                        odd = svc.unknown_group_note(built["group"]) if path == "/changes/move" and \
                            built["tier"] != arrtool.RANK_SHIPPED else ""
                        msg += f"\nCareful: {odd}" if odd else ""                                  # F10-4 (1.3.0)
                    if path == "/changes/decision" and f.get("then") == "plan":
                        # Setup's focused card: straight on to the top of Changes, where the step strip shows the plan
                        # (or the Apply it waits for) and its next button (S02-R2-01)
                        dest = "/changes?at=plan"
                        msg = f"Staged: {decision_word(built['key'])}. " + pw_
            elif path == TRASH_ACK_POST:
                dest = "/trash"
                svc.stage({"kind": "ack", "key": f.get("key", ""), "on": f.get("on") == "1"})
                msg = ("Staged on Changes (only this tool's config changes). "
                       + plan_after_stage(svc, away=True)[1])                                  # S06-04
            elif path == FMTKEEP_POST:
                # one format's choice, "all" of a library's foreign formats kept, or the recommended choice for every
                # undecided one: all of them or none (stage_all). The press lands back on its own row
                inst, choice = f.get("instance"), f.get("choice")
                pd = svc.plan_details() or {}
                dest = ladder_dest(f, key="") or "/changes?at=formats#formats"
                if f.get("all") == "recommended":
                    picks = svc.fmt_recommended_picks(inst if "instance" in f else None)
                    if not picks:
                        raise ValueError("nothing left to decide: every format the last plan lists has a choice "
                                         "(Run plan again to look)")
                    svc.stage_all([{"kind": "fmtkeep", "instance": n_, "name": nm, "choice": c_} for n_, nm, c_ in picks])
                    k_ = sum(c_ == "keep" for _, _, c_ in picks)
                    pw_ = plan_after_stage(svc, bool(ladder_dest(f, key="")))[1]     # S06-04: once, after the loop
                    msg = (f"Staged the recommendations for {plural(len(picks), 'format')}: {k_} kept scored as "
                           f"{'it is' if k_ == 1 else 'they are'}, {len(picks) - k_} to stop scoring. {pw_}")
                    if self._script():
                        # in place (the owner's answer of 2026-12-18): the count first; the rows show it on reload
                        msg = (f"Staged {plural(len(picks), 'recommendation')}: {k_} kept scored, "
                               f"{len(picks) - k_} to stop scoring. {pw_}")
                elif f.get("all") == "1":
                    if choice != "keep":
                        raise ValueError("choice: Keep all only")
                    kept = ((((svc.cfg or {}).get("instances") or {}).get(inst) or {}).get("keep_formats") or [])
                    kept = {str(x) for x in kept} if isinstance(kept, list) else set()
                    names = [k for k, v in svc.fmtkeep_choices().get(inst, {}).items()
                             if v == "foreign" and k not in kept][:200]
                    if not names:                    # a page left open since a re-plan: nothing is staged, and it says so
                        raise ValueError(f"nothing left to keep for {inst}: the last plan lists no other format of "
                                         "its own to keep (Run plan again to look)")
                    svc.stage_all([{"kind": "fmtkeep", "instance": inst, "name": nm, "choice": choice} for nm in names])
                    msg = (f"Staged: {plural(len(names), 'format choice')} for {inst}. "
                           + plan_after_stage(svc, bool(ladder_dest(f, key="")))[1])            # S06-04
                elif f.get("all") == "claim":
                    # 1.1.10: the names come from the plan file, never from the form
                    dest = "/changes?at=plan"
                    names = [k for k, v in svc.fmtkeep_choices().get(inst, {}).items() if v in ("unproven", "shared")]
                    if not names:
                        raise ValueError(f"nothing to say for {inst}: the last plan asks about no format there")
                    svc.stage_all([{"kind": "fmtkeep", "instance": inst, "name": nm, "choice": "claim"} for nm in names])
                    msg = (f"Staged: {plural(len(names), 'format')} in {inst} {'is' if len(names) == 1 else 'are'} "
                           "Optimizearr's. " + plan_after_stage(svc)[1])
                else:
                    nm = f.get("name", "")
                    a_ = fmt_anchor(pd, inst, nm)
                    dest = ladder_dest(f, key="") or ("/changes?at=plan" if choice == "claim" else f"/changes?at={a_}#{a_}")
                    svc.stage({"kind": "fmtkeep", "instance": inst, "name": nm, "choice": choice})
                    own = a_.startswith("own-")
                    said = ({"keep": "keep yours separate (the tool's format is added beside it)",
                             "later": "let the tool's format take it over"} if own else
                            {"keep": "keep it scored as it is", "zero": "stop scoring it",
                             "claim": "it is Optimizearr's", "later": "decide later"}).get(choice, choice)
                    msg = (f"Staged for {nm} in {inst}: {said}. Nothing changes in Radarr/Sonarr until Apply. "
                           + plan_after_stage(svc, bool(ladder_dest(f, key="")))[1])            # S06-04
            elif path == UNLIST_POST:
                # 1.2.8 (M2-1): deleted titles off a library's Keep / Efficient lists, staged like any other change
                edits = svc.stage({"kind": "unlist", "instance": f.get("instance"), "plan": f.get("plan")})
                dest = "/changes?at=staged#staged"
                msg = f"Staged: {describe_edit(edits[-1])}. " + staged_plan_words(svc.queue_plan_staged())
            elif path == "/changes/overlay":
                try:
                    ov_ed = svc.stage_one({"kind": "overlay", "instance": f.get("instance"), "variant": f.get("variant"),
                                           "item": f.get("item"), "title": f.get("title", "")[:300],
                                           "year": f.get("year")})
                except NothingToStage as e:
                    ov_ed, msg = None, arrtool.redact(e)
                # 1.1.2 (R05-15): from the Upgrade search page, back there with what was staged; else the staged list
                came = changes_came_from(self.headers.get("Referer"), self.headers.get("Host"), "/search")
                dest = came or "/changes?at=staged#staged"
                if ov_ed is not None:
                    pw = staged_plan_words(svc.queue_plan_staged())
                    msg = (getattr(ov_ed, "note", "") + " " + pw if getattr(ov_ed, "nothing", False) else
                           f"Staged: {variant_words(f.get('variant'))} for {str(f.get('title') or 'this title')[:120]} "
                           f"({str(f.get('instance') or '')[:60]}). Nothing changes until you Apply on Changes. " + pw)
                    fixkey = "changes_review" if came else fixkey
                    if REVIEW_BACK_RX.match(str(f.get("back") or "")) and act_back(f["back"]) == f["back"]:
                        dest, fixkey = self._answered(f["back"]), "changes_review"       # on to the next review card
                if ov_ed is not None and TITLE_BACK_RX.match(str(f.get("back") or "")):
                    # back to the title page it came from, saying what waits and where (one button: Changes)
                    dest, fixkey = f["back"], "changes_review"
                    n = staged_count(svc.pending_edits())
                    msg = (f"{variant_words(f.get('variant'))[:1].upper()}{variant_words(f.get('variant'))[1:]} for "
                           f"{str(f.get('title') or 'this title')[:120]} is waiting on Changes "
                           f"({plural(n, 'change')} waiting). Nothing changes until you apply it there.")
                er = svc.efficient_refusal(f.get("instance"), f.get("item")) \
                    if f.get("variant") == "Efficient" and _int(f.get("item")) > 0 else None
                if er:
                    # 1.1.1: staged anyway (never blocked); the result says what Efficient would do to its file
                    msg = ((msg + "\n") if msg else "") + (
                        f"Careful: {effrefuse_words(er)} In Efficient and monitored, Radarr's or Sonarr's own RSS would replace "
                        "it. Keep (upgrades off) is the safer home: Stage Keep instead, on its title page or on "
                        "Changes.")
                    fixkey = fixkey or "changes_review"
            elif path == "/changes/remove":
                # 1.1.2 (R13-F9, R05-24): back to the staged list, saying what was unstaged and how many are left
                dest = (ladder_unstage_dest(f, self.headers.get("Referer"), self.headers.get("Host"))
                        or "/changes?at=staged#staged")
                try:
                    i_ = int(f.get("index", -1))
                except (TypeError, ValueError):
                    i_ = -1
                # 1.1.2 (overnight review 11): the form's digest names the change it showed; a list that changed
                # since (another tab, a press that rewrote it) is refused, never a different change unstaged. A form
                # from before the digest (none sent) still unstages by index
                dg = str(f.get("digest") or "")
                if dg and not UNSTAGE_DIGEST_RX.match(dg):
                    raise ValueError(UNSTAGE_MOVED)
                with getattr(svc, "pending_lock", None) or contextlib.nullcontext():
                    was = svc.pending_edits()
                    if dg and not (0 <= i_ < len(was) and edit_digest(was[i_]) == dg):
                        raise ValueError(UNSTAGE_MOVED)
                    try:
                        svc.unstage(i_)
                    except ValueError as e:
                        if e.args[:1] == ("no such change",):
                            raise ValueError("That change was already unstaged (the list changed in another tab). "
                                             "Reload Changes.")
                        raise
                left = staged_count(svc.pending_edits())
                row_ = linked_edits(was, i_) if 0 <= i_ < len(was) else [i_]
                msg = (f"Unstaged: {describe_row([was[j] for j in row_]) if 0 <= i_ < len(was) else 'the change'}. "
                       + (f"{plural(left, 'change')} left." if left else "Nothing is staged now."))
                if left:
                    # 1.1.3 (RANKS-8): what is left plans itself (read only), as a stage does; with nothing left there
                    # is nothing to plan
                    msg += " " + plan_after_stage(svc, bool(ladder_dest(f, key="")))[1]
                # 1.1.2 (decision 5): in place, the page takes the row off and writes the count (dialog-inplace.mjs
                # afterUnstage): the index taken off (the rows after it move up), any that went with it (1.1.3, Q-01: the
                # other ranks of one Ladder move) and how many are left
                self._unstage_reply = {"unstaged": i_, "with": [j for j in row_ if j != i_], "staged": left}
            elif path == "/changes/discard":
                # from a Settings banner or the wizard: back to that tab or step (a fixed shape, never the request's
                # text otherwise)
                bk = f.get("back") if (_SETTINGS_TAB_BACK_RX.match(str(f.get("back") or ""))
                                       or WIZARD_STEP_BACK_RX.match(str(f.get("back") or ""))) else None
                if bk:
                    dest = bk
                with svc.pending_lock:
                    was = svc.pending_edits()
                    # a list that changed since the confirm showed it is shown again, never discarded unseen. A press
                    # with no digest (a script's own POST) discards what there is, as before
                    moved = "list" in f and f["list"] != staged_digest(was)
                    if f.get("confirmed") == "1" and not moved:
                        svc.discard()
                if f.get("confirmed") != "1" or moved:
                    staged = staged_words(was)
                    if not staged:
                        raise ValueError("Nothing is staged, so there is nothing to discard.")
                    if "text/html" not in (self.headers.get("Accept") or ""):
                        raise ValueError(UNSTAGE_MOVED if moved else
                                         "send confirmed=1 to discard every staged change")
                    self._readable = True        # the sidebar's badges and pills, as every other confirm has them
                    return self._send(200, render_confirm(
                        "Discard staged changes", discard_confirm_text(staged, moved), "/changes/discard",
                        dict({"back": bk} if bk else {}, list=staged_digest(was)), "Discard staged changes", bk or "/changes", tone="warn"),
                        "text/html; charset=utf-8")
                n_ = staged_count(was)
                if bk:
                    msg = "Staged changes discarded: every save here works again."
                else:
                    # 1.1.2 (R16-2): always a result
                    msg = (f"Discarded {plural(n_, 'staged change')}. Nothing reached Radarr/Sonarr." if n_ else
                           "Nothing was staged, so nothing was discarded.")
            elif path == "/changes/plan":
                # 1.1.2 (S02-R2-01): the top of Changes, where the step strip says Planning…, then holds Apply…
                dest = "/changes?at=plan"
                if svc.running == "apply" or "apply" in svc.queue:
                    raise ValueError("Apply is running: run plan again once it finishes")
                svc.queue_plan()
            elif path == CONVERT_POST:
                dest = "/changes?at=staged#staged"
                if f.get("back") == LADDER_BACK:
                    # 1.1.2 (the owner's decision of 2026-12-21): Stage the conversion is on the Ladder; back to its
                    # library (a checked name), the result in the conversion section, a refusal there too
                    lb_ = str(f.get("lib") or "")
                    dest = page_url(LADDER_PATH, lib=lb_ if arrtool.INSTANCE_NAME_RX.match(lb_) else None,
                                    at=LADDER_CONVERT_ID) + "#" + LADDER_CONVERT_ID
                n = svc.stage_conversion()
                msg = (f"Staged the conversion with {plural(n, 'rank move')} from your old copy: read each line, "
                       "unstage any that isn't yours, then Run plan on Changes.")
        except (ValueError, arrtool.Abort) as e:
            if path == "/changes/profile":
                e = ValueError(profile_refusal_words(arrtool.redact(e)))
            if self._script():
                return self._js_reply(False, e)
            if "text/html" in (self.headers.get("Accept") or ""):
                eid = svc.flash_error(str(e))
                if path == "/changes/profile" and f.get("section") in PROFILE_FORM_SECTIONS and \
                        arrtool.INSTANCE_NAME_RX.match(str(f.get("instance") or "")):
                    # 1.1.3 (RANKS-4): back to the open form, the typed values kept beside the message (never in the
                    # address)
                    svc.flash[eid].form = dict(f)
                    dest = page_url("/profiles", lib=f["instance"], at="form") + f"#lib-{f['instance']}-form"
                return self._send(303, "refused", extra={"Location": back_with(dest, "error", eid)})
            return self._send(400, arrtool.redact(e))
        if drops0 is not None and msg.startswith("Staged"):
            try:
                msg += ladder_drops_said(svc, drops0)
            except (ValueError, arrtool.Abort, OSError):
                pass                             # the change is staged: the Ladder's Staged list says it again
        if ties0 is not None and msg.startswith(("Staged", "Unstaged")):
            try:
                msg += ladder_ties_said(svc, ties0)
            except (ValueError, arrtool.Abort, OSError):
                pass
        if self._script():
            # 1.1.0: a staging button in place: its words, and Changes, where the staged change waits
            return self._js_reply(True, msg or "Staged on Changes.", link={"href": "/changes", "label": "Changes"},
                                  **(self.__dict__.pop("_rank_reply", None) or {}),
                                  **(self.__dict__.pop("_unstage_reply", None) or {}))
        if "text/html" in (self.headers.get("Accept") or ""):
            return self._send(303, "ok", extra={"Location": back_with(dest, "msg", svc.flash_error(msg, fixkey))
                                                if msg else dest})
        return self._send(200, json.dumps({"ok": True, "message": msg} if msg else {"ok": True}), "application/json")

    def _webhook(self, path):
        """POST /api/webhooks/<source>/<secret> from Radarr, Sonarr, Tautulli, Seerr, Jellyfin or Emby: note the event
        and queue its jobs (Service.webhook_event). The path and the body are never logged or shown."""
        self.close_connection = True             # the body may be left unread: never reuse this connection
        try:
            return self._webhook_call(path)
        except Exception as e:
            try:
                self.service.log("service").write(f"a webhook call failed: {arrtool.redact(repr(e))[:200]}\n")
                return self._send(500, "this webhook call failed; see service.log\n")
            except Exception:
                return None

    def _webhook_call(self, path):
        svc = self.service
        if any(self.headers.get(h) for h in ("Origin", "Sec-Fetch-Site", "Sec-Fetch-Mode")):
            return self._send(403, "webhooks are for Radarr, Sonarr, Tautulli, Seerr, Jellyfin and Emby, not "
                                   "browsers\n")
        try:
            peer = ipaddress.ip_address(str(self.client_address[0]).split("%")[0])
            peer = getattr(peer, "ipv4_mapped", None) or peer
            lan = peer.is_private or peer.is_loopback or peer.is_link_local
        except ValueError:
            lan = False
        if not lan or self._proxied():
            return self._send(403, "webhooks are LAN only: not through a tunnel or reverse proxy\n")
        m = WEBHOOK_PATH_RX.match(path)
        source = m.group(1) if m else ""
        # an unknown secret costs what a wrong login costs; the slot is taken before the secret is compared
        known = _source_check(self._peer(), lambda: bool(m) and svc.webhook_match(source, m.group(2)))
        if known is FLOODED:
            return self._send(429, "too many wrong calls at once; wait a few seconds\n", extra={"Retry-After": "5"})
        if not known:
            return self._send(404, "not found")
        if not svc.webhook_rate_ok(source):
            return self._send(429, "too many calls from this source; wait a minute\n", extra={"Retry-After": "60"})
        if self.headers.get("Transfer-Encoding"):
            return self._send(411, "send the body with a Content-Length\n")
        try:
            n = int(self.headers.get("Content-Length") or "")
        except ValueError:
            return self._send(411, "send the body with a Content-Length\n")
        if n < 0 or n > WEBHOOK_BODY_MAX:
            return self._send(413, f"the body must be at most {WEBHOOK_BODY_MAX // 1024} KiB of JSON\n")
        try:
            raw = self._read_body(n)
        except ValueError as e:
            return self._send(408, f"{arrtool.redact(e)}\n")
        try:
            body = json.loads(raw.decode("utf-8")) if n else None
        except (UnicodeDecodeError, ValueError, RecursionError):
            body = None
        if not isinstance(body, dict):
            return self._send(400, "the body must be a JSON object\n")
        rec = svc.webhook_event(source, body)
        return self._send(200, json.dumps({"ok": True, "event": rec["event"], "queued": rec["queued"]}),
                          "application/json")

    def _webhook_settings_post(self):
        """Settings: create, rotate or remove a source's webhook. A new URL is shown in this answer only: it is not
        saved anywhere it could be shown again (secrets.json keeps its hash)."""
        svc = self.service
        html_ = "text/html" in (self.headers.get("Accept") or "")
        try:
            f = self._form()
            tok = f.pop(CONFIRM_TOKEN_FIELD, "")
            source, action = f.get("source", ""), f.get("action", "")
            sure = f.get("confirmed") == "1"
            if action in ("remove", "rotate") and sure and not self._ctok_take(WEBHOOK_POST, f, tok):
                # decision 2 (1.1.0): only the confirm page's own form; a browser gets the page again
                if not html_:
                    return self._send(403, CONFIRM_TOKEN_REFUSAL)
                sure = False
            if action in ("remove", "rotate") and not sure:
                if source not in WEBHOOK_SOURCES:
                    raise ValueError("unknown webhook source")
                if not html_:
                    raise ValueError(CONFIRM_PAGE_FIRST)
                name = WEBHOOK_LABELS.get(source, source)
                if action == "remove":
                    body = f"<h2>Remove the {_e(name)} webhook?</h2><p><b>This can't be undone.</b></p>"
                    slots = {"does": f"Its URL stops working at once: {_e(name)} can no longer tell Optimizearr "
                                     "when something happens (its calls get an HTTP 404) until you make a new URL "
                                     "and paste it there.",
                             "keeps": "Your other webhooks, and the checks that run on their own timers.",
                             "undo": "none; make a new webhook and paste its URL into " + _e(name) + "."}
                else:
                    body = f"<h2>Rotate the {_e(name)} webhook?</h2>"
                    slots = {"does": "A new URL is made and shown once, on the next page. <b>The old URL stops "
                                     f"working at once</b>: paste the new one into {_e(name)}.",
                             "keeps": "Your other webhooks, and the checks that run on their own timers.",
                             "undo": "none for the old URL; rotate again to replace this one."}
                self._readable = True
                return self._send(200, render_confirm(
                    "Confirm", body, WEBHOOK_POST, self._ctok(WEBHOOK_POST, {"source": source, "action": action}),
                    f"Remove the {name} webhook" if action == "remove" else f"Make a new {name} URL",
                    "/settings?tab=integrations#webhooks", danger=action == "remove",
                    # Rotate: a new URL at once, so amber (H1); Remove leaves none behind, so red
                    tone=None if action == "remove" else "warn", **slots), "text/html; charset=utf-8")
            if action == "remove":
                svc.remove_webhook(source)
                msg = f"The {WEBHOOK_LABELS.get(source, source)} webhook was removed: its URL no longer works."
            elif action in ("create", "rotate"):
                secret = svc.create_webhook(source)
                url = f"http://{self.headers.get('Host')}{self._url_base()}{WEBHOOK_PREFIX}{source}/{secret}"
                if html_:
                    return self._send(200, render_webhook_created(source, url, action == "rotate"),
                                      "text/html; charset=utf-8")
                return self._send(200, json.dumps({"ok": True, "url": url}), "application/json")
            else:
                raise ValueError(STALE_FORM)
        except ValueError as e:
            if html_:
                return self._send(303, "refused", extra={"Location": "/settings?error=" + svc.flash_error(str(e))})
            return self._send(400, f"{arrtool.redact(e)}\n")
        if html_:
            return self._send(303, "ok", extra={"Location": "/settings?tab=integrations&msg=" + svc.flash_error(msg) + "#webhooks"})
        return self._send(200, json.dumps({"ok": True, "message": msg}), "application/json")

    def _405(self):
        if not self._host_ok():
            return
        self._locked = self._lock()                  # as _unbase
        return self._send(405, "method not allowed", extra={"Allow": "GET, HEAD, POST"})

    do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_TRACE = do_CONNECT = _405


