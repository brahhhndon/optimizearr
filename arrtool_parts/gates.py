# Part of arrtool.py: arrtool.py runs this file into its own namespace, in the order its PARTS list gives, so
# every part's names are arrtool's (arrtool.X, mock.patch("arrtool.X")). Not a module of its own: don't import it.
# ================================================================= HTTP client (protected instances cannot write)
PROBE_WAITS = [10, 20]     # connect()'s first call: a stopped arr is "unreachable" in ~30 s, not 2.8 hours
INTERACTIVE_ENV = "ARRTOOL_INTERACTIVE"   # set by the page for lookups someone waits on (explain, why-not, a title)
INTERACTIVE_TIMEOUT = 20                  # seconds a read may take then, with no retry
INTERACTIVE_PROBE_TIMEOUT = 6             # seconds connect() waits on a library's /system/status then


def interactive():
    """a page lookup (ARRTOOL_INTERACTIVE=1): reads fail fast and a library that is down is skipped, not waited on"""
    return os.environ.get(INTERACTIVE_ENV) == "1"


class StopRequested(BaseException):
    """the sweep's stop file appeared while a request waited to retry. BaseException so no "skip this title"
    handler swallows it; cmd_sweep turns it into a clean end."""


class Terminated(StopRequested):
    """SIGTERM (the service's time limit or shutdown, docker stop): raised in the main thread so every command's
    finally and `except BaseException` run (the sweep and queue-clean save what they did) instead of Python's
    default of ending at once"""


# set by apply and restore once they start writing: what a stop then has to say (cli.py prints it on a SIGTERM)
PART_WAY = {"words": ""}


def _on_sigterm(signum, frame):
    raise Terminated("SIGTERM")


GRAB_LOOP_KEEP, GRAB_LOOP_KEEP_DAYS = 2000, 90


def update_grab_loops_seen(path, keys, t_now=None):
    """grab-loops-seen.json: {key: first seen}. -> the keys seen before this run (a loop is alerted once, when it
    is new). Kept: the current loops always, and the others for GRAB_LOOP_KEEP_DAYS, newest first up to
    GRAB_LOOP_KEEP. The old list form kept the keys that sorted last: a loop still going could be dropped and
    alerted as new again on every run. A list from that version is read as seen now."""
    t_now = time.time() if t_now is None else t_now
    try:
        with open(path) as fh:
            raw = json.load(fh)
    except (OSError, ValueError):
        raw = {}
    old = ({k: v for k, v in raw.items() if isinstance(v, (int, float)) and not isinstance(v, bool)}
           if isinstance(raw, dict) else {k: t_now for k in raw if isinstance(k, str)} if isinstance(raw, list)
           else {})
    seen = {k: old.get(k, t_now) for k in keys}
    rest = sorted(((t, k) for k, t in old.items() if k not in keys and t_now - t < GRAB_LOOP_KEEP_DAYS * 86400),
                  reverse=True)
    seen.update({k: t for t, k in rest[:max(0, GRAB_LOOP_KEEP - len(seen))]})
    write_json_atomic(path, seen)
    return old


# ================================================================= one redactor for everything stored or shown
# Python's own errors quote what they refuse: a header's value (a key), and what stands after an address's last ":"
# (a password, when the address holds a login). Whole, whatever is in it, also when the text was cut inside it
_QUOTED_ERROR = (r"(?:(?<=Invalid header value )b?|(?<=nonnumeric port: )|(?<=unknown url type: )(?=['\"][^\n]*@))"
                 r"(?:'(?:[^'\\\n]|\\.)*'?|\"(?:[^\"\\\n]|\\.)*\"?)")
_SECRET_RX = re.compile(
    r"\b[0-9a-fA-F]{32}\b"                                   # Radarr/Sonarr/Prowlarr API keys
    r"|(?i:(?<=apikey=)|(?<=api_key=)|(?<=x-api-key: )|(?<=x-api-key=)|(?<=token=)|(?<=access_token=)"
    r"|(?<=password=)|(?<=passkey=)|(?<=torrent_pass=)|(?<=rsskey=)|(?<=authkey=)|(?<=x-emby-token: )|(?<=x-emby-token=)|(?<=x-mediabrowser-token: )"
    r"|(?<=x-plex-token: )|(?<=x-plex-token=))[^\s&\"'<>]+"
    r"|(?i:(?<=\bsid=))[^\s&\"';<>]+"                          # qBittorrent's session cookie
    r"|(?i:(?<=_sid_\d=)|(?<=_sid_\d\d=)|(?<=_sid_\d{3}=)|(?<=_sid_\d{4}=)|(?<=_sid_\d{5}=))[^\s&\"';<>]+"  # qB 5.2+
    r"|(?i:(?<=token=\"))[^\"]+"                               # Jellyfin/Emby: MediaBrowser Token="..."
    r"|(?i:(?<=authorization: ))(?:(?i:bearer|basic) )?[^\s\"'<>]+"
    r"|(?<=://)[^/\s:@\"'<>]+:[^\s\"'<>]+(?=@)"                 # user:password@ in a URL (to its last @: a
    #                                                            password may hold a / or an @ when pasted as is)
    r"|(?i:(?<=/api/webhooks/)|(?<=hooks\.slack\.com/services/))[^\s\"'<>]+"
    r"|" + _QUOTED_ERROR)
_QUOTED_ERROR_RX = re.compile(_QUOTED_ERROR)
_QUOTED_ERROR_WORDS = ("Invalid header value ", "nonnumeric port: ", "unknown url type: ")
# a login in any address, also one the config no longer has: a host follows, and a port with an @ in its path is none
_ANY_URL_LOGIN_RX = re.compile(r"(?<=://)[^/?#@:\s\"'<>\[]{0,200}:(?!\d{1,5}(?:[/?#\s\"'<>]|\Z))[^\s\"'<>]{0,400}@(?=[\w.\[-])")
# 1.2.8 (107): a login whose text was cut before its @: what follows the ":" is no port (nor the word port, in a help text)
_CUT_LOGIN_RX = re.compile(r"(?i)(?<=://)[^/?#@:\s\"'<>\[]{0,200}:(?!\d{1,5}(?![\w!$%^*+=~@-])|\W?port\b)[^\s\"'<>@]{1,400}")
# a login typed into an address: name, then the password up to the last @ (one pasted as is may hold a / or an @). A port
# and a path with an @ in it (http://host:8080/a@b) is no login
_URL_LOGIN_RX = re.compile(r"(?is)\s*(?:[a-z][a-z0-9+.-]*://)?([^/?#@:\s\[]*):(?!//|\d{1,5}(?:[/?#]|\Z))(.*)@[^@]*\Z")
URL_LOGIN_WORDS = ("the address holds a login (name:password@) or a port that isn't a number. This tool never sends a login "
                   "that is part of an address: take it out of the address in the config file")
_KNOWN_SECRETS = set()        # exact strings to hide wherever they appear (the configured notify URL)
_SECRETS_LOCK = threading.Lock()   # the page's threads add and redact at the same time


def add_secret(value):
    """a configured URL whose path is the secret (an ntfy topic, a webhook): hide it in every redacted text"""
    if isinstance(value, str) and len(value.strip()) >= 8:
        words = {value, value.strip()}
        try:
            u = urllib.parse.urlsplit(value.strip())
            if u.scheme in ("http", "https") and len(u.path.strip("/")) >= 8:   # a short path ("/x") is not a secret
                words.add(u.path.strip("/"))
        except ValueError:                      # "https://[x": not an address, still a secret
            pass
        words.update(w for w in (url_password(value) or "",) if len(w) >= 8)
        with _SECRETS_LOCK:
            _KNOWN_SECRETS.update(*map(_secret_spellings, words))


def _secret_spellings(v):
    """v as an error, a JSON text, a page or an address writes it: each stands for the same secret"""
    raw = v.encode("utf-8", "surrogatepass")
    return {v, repr(v)[1:-1], repr(raw)[2:-1], repr(v.encode("latin-1", "replace"))[2:-1], json.dumps(v)[1:-1],
            html.escape(v), urllib.parse.quote(raw, safe=""), urllib.parse.quote(raw), urllib.parse.quote_plus(raw)}


def url_password(url):
    """the password typed into an address ("http://name:password@host"), or None"""
    m = _URL_LOGIN_RX.match(url) if isinstance(url, str) and "@" in url else None
    return m.group(2) if m else None


CONFIG_URL_LOGINS = set()     # "name:password@" of each address in the config that holds one: a page shows it without


def without_url_logins(text):
    """text with every address of the config shown without its login: http://host, never http://name:password@host"""
    if CONFIG_URL_LOGINS and "@" in text:
        for login in sorted(CONFIG_URL_LOGINS, key=len, reverse=True):
            for x in (login, json.dumps(login)[1:-1]):
                text = text.replace("://" + x, "://")
    return text


def link_base(url):
    """an address as a link may hold it (1.2.4): without a login and without what follows a ? or a #, where an old one
    can have a key, and no / at its end. Such an address never worked, but a visitor could read it in the link. A
    password can hold an @, a ? or a # itself: where what is left could still be the start of a login, "" (no link)"""
    base, *rest = re.split(r"[?#]", _ANY_URL_LOGIN_RX.sub("", str(url or "").strip()), maxsplit=1)
    base = re.sub(r"^(https?://)[^/]*@", r"\1", base, flags=re.I)
    if re.match(r"(?i)https?://[^/\[]*:(?!\d*(?:/|\Z))", base) or \
            rest and "@" in rest[0] and re.match(r"(?i)https?://[^/]*\Z", base):
        return ""
    return base.rstrip("/")


def shown(text, written=False):
    """text as a page or an answer may show it, also when a report or a state file of an older version holds it: no login
    in an address, nothing Python's errors quote. written: a whole JSON or CSV text, whose quotes are escaped: each of its strings is read
    as what it stands for, so that nothing of a password is left and nothing beside it goes"""
    text = without_url_logins(text)
    if "@" in text and "://" in text:
        text = _ANY_URL_LOGIN_RX.sub("", text)
    if any(w in text for w in _QUOTED_ERROR_WORDS) or _CUT_LOGIN_RX.search(text):
        text = _written_strings(text) if written else _shown_cut(text)
    return text


def _shown_cut(s):
    return _CUT_LOGIN_RX.sub("[redacted]", _QUOTED_ERROR_RX.sub("[redacted]", s))


def _written_strings(text):
    """_shown_cut for each string of a JSON text, or each field of a CSV. One it doesn't change stays as it was written"""
    def one(m):
        raw, s = m[0], None
        if raw[0] != '"':
            return _shown_cut(raw)
        try:
            s = json.loads(raw, strict=False) if is_json else raw[1:-1].replace('""', '"')
        except ValueError:
            return _shown_cut(raw)
        new = _shown_cut(s)
        return raw if new == s else json.dumps(new) if is_json else '"' + new.replace('"', '""') + '"'
    is_json = text.lstrip()[:1] in ("{", "[")
    return re.sub(r'"(?:[^"\\]|\\.)*"' if is_json else r'"(?:[^"]|"")*"|[^",\r\n]+', one, text)


def config_url_logins(c):
    """every address in the config that holds a login -> ["plex.url", "bazarr[0].url"], each password (and the login
    whole) registered as a secret. An address: a value that starts with a scheme, or one whose name ends in url"""
    out = []

    def walk(v, at, key):
        if isinstance(v, dict):
            for k, x in v.items():
                walk(x, f"{at}.{k}" if at else str(k), str(k))
        elif isinstance(v, list):
            for i, x in enumerate(v):
                walk(x, f"{at}[{i}]", key)
        elif isinstance(v, str) and (key.lower().endswith("url") or re.match(r"(?i)\s*[a-z][a-z0-9+.-]*://", v)):
            pw = url_password(v)
            if pw is not None:
                m = _URL_LOGIN_RX.match(v)
                for x in (pw, urllib.parse.unquote(pw), f"{m.group(1)}:{pw}"):
                    add_secret(x)
                CONFIG_URL_LOGINS.add(f"{m.group(1)}:{pw}@")
                out.append(at)
    walk(c, "", "")
    return out


def url_login_note(c):
    """one sentence that names the settings whose address holds a login, or "" (never the address)"""
    at = config_url_logins(c)
    return (f"{', '.join(at)} in the config: the address holds a login (name:password@), so it isn't used. Take the login "
            "out of the address; a download client's goes in user_env and pass_env") if at else ""


def _redact_known(text):
    """only the exact secrets this run registered (the arr's own key among them), nothing pattern-based"""
    with _SECRETS_LOCK:
        known = sorted(_KNOWN_SECRETS, key=len, reverse=True)
    for sec in known:
        text = text.replace(sec, "[redacted]")
    return text


def redact(text):
    """API keys, tokens, passwords, Authorization values, URL credentials, webhook paths and the configured notify
    URL -> [redacted]. Used for job summaries, log tails, alert texts and anything else the app stores or shows."""
    # the exact ones first: a pattern may stop inside a key that holds a quote or an &, and leave its end
    return _SECRET_RX.sub("[redacted]", _redact_known(str(text)))


# what follows the host in an address: a tracker's or an indexer's key can stand anywhere in it, under any name. In a JSON
# text an & is often \u0026 and a / \/. After a masked login ([redacted]@host) the host still follows
_ADDRESS_REST_RX = re.compile(r"(?i)(\b(?:https?|udp|wss?|ftps?):(?:\\?/){2}(?:\[[^\]\s]*\]|[^\s/?#\"'<>\\\]])*|\bmagnet:)"
                              r"(?!/\[address hidden\])(?:\\?/|[?#])(?:[^\s\"'<>\\\]]|\\u[0-9a-f]{4}|\\/|\](?=[\w/&=%.~-]))+")


# what a torrent client asks a tracker at. The same without a scheme (a host with a dot, or an IP address, never a folder's
# path), and percent-encoded, as in a magnet's tr=
_ANNOUNCE_RX = re.compile(r"/announce(?:\.php)?(?![\w-])", re.I)
_BARE_ADDRESS_RX = re.compile(r"(?i)(?<![^\s\"'<>()\[=,;])((?://)?(?:(?:[a-z0-9-]{1,63}\.){1,8}[a-z]{2,24}|\d{1,3}(?:\.\d{1,3}){3})"
                              r"(?::\d{1,5})?)(\\?/[^\s\"'<>]*)")
_ENCODED_RX = re.compile(r"(?i)(?<![^\s\"'<>])[^\s\"'<>%]*%[^\s\"'<>]*")


def _announce(rest):
    """is this, what follows the host in an address, more than a plain /announce? Then it can hold a passkey"""
    t = urllib.parse.unquote(urllib.parse.unquote(rest)).replace("\\/", "/")
    return bool(_ANNOUNCE_RX.search(t)) and t.strip("/").lower() not in ("announce", "announce.php")


def _announce_bare(text):
    """text without a tracker's address that has no scheme, or is percent-encoded"""
    if "announce" not in text.lower():
        return text
    text = _BARE_ADDRESS_RX.sub(lambda m: f"{m.group(1)}/[address hidden]" if _announce(m.group(2)) else m.group(0), text)
    return _ENCODED_RX.sub(lambda m: "[address hidden]" if re.search("%(?:25)*2f", m.group(0), re.I) and _announce(m.group(0))
                           else m.group(0), text) if "%" in text else text


def log_words(text):
    """redact, for a line that is only read (a log, a summary, an alert), never for a value that is saved
    or sent to an app: a tracker's own address is cut to its host too, as it can hold a private tracker's passkey"""
    text = redact(text)
    if "announce" not in text.lower():
        return text
    return _announce_bare(_ADDRESS_REST_RX.sub(lambda m: f"{m.group(1)}/[address hidden]" if _announce(
        m.group(0)[len(m.group(1)):]) else m.group(0), text))


# 1.2.10 (110): what follows a ; right after the host (";jsessionid=KEY"). A step of its own on the first one's result, so
# it only ever takes away: a ; in the first pattern moved where its matches start, and it then hid less in some texts
_HOST_PARAMS_RX = re.compile(r"(?i)\b((?:https?|udp|wss?|ftps?):(?:\\?/){2}(?:\[[^\]\s]{0,60}\]|[^\s/?#;\"'<>\\\[\]]){1,255})"
                             r";(?:[^\s\"'<>\[\]]|\[(?!address hidden)|\](?=[\w/&=%.~-]))+(?:\[address hidden\])?")


def app_words(text):
    """an app's own error text as it may be kept: redacted, each address in it down to its host. Always before the text
    is cut: half a key is no longer known as one"""
    # the login and the ; go last: before _announce_bare they could take the word it looks for, and leave a key beside it
    said = _announce_bare(_ADDRESS_REST_RX.sub(r"\1/[address hidden]", redact(text)))
    return _HOST_PARAMS_RX.sub(r"\1/[address hidden]", _ANY_URL_LOGIN_RX.sub("", said)).replace("[address hidden]]]", "[address hidden]]")


ACT_PASSTHROUGH_KEYS = frozenset({"guid"})   # a release's guid goes back to the arr byte for byte on Grab; many
#                                              indexers' guids hold a 32-hex id the key pattern would hide


def redact_tree(v):
    """redact every string in a JSON-able value (dict keys too); the structure is kept, so the JSON stays valid.
    A value under a key in ACT_PASSTHROUGH_KEYS is left as the arr sent it (only the exact known secrets go)."""
    if isinstance(v, str):
        return redact(v)
    if isinstance(v, dict):
        return {redact_tree(k): (_redact_known(x) if k in ACT_PASSTHROUGH_KEYS and isinstance(x, str)
                                 else redact_tree(x)) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [redact_tree(x) for x in v]
    return v


def act_print(**kw):
    """the one JSON line a page command prints for the page: a key in a message, an app's error text or a preview
    row never reaches the page (the page's process may not know every key this run used, so it can't be left to redact them)"""
    print(json.dumps(redact_tree(kw)), flush=True)


HOLYARRS_MSG = ("HolyArrs is not supported (it answers as Radarr/Sonarr but doesn't apply formats the same way): "
                "it is only read")


def is_holyarrs(status):
    """HolyArrs answers /system/status as Radarr, Sonarr or Lidarr (appName, and a version like 5.0.99.0), but names
    itself in instanceName and packageAuthor (app/backend/internal/arrapi). True when either says HolyArrs."""
    if not isinstance(status, dict):
        return False
    return any(str(status.get(k) or "").strip().lower() == "holyarrs" for k in ("instanceName", "packageAuthor"))


def status_ident(status):
    """the /system/status fields is_holyarrs reads, kept on a client for the version gate's later callers"""
    return {k: status.get(k) for k in ("instanceName", "packageAuthor")} if isinstance(status, dict) else None


def version_gate(model, app, ver, status=None):
    """-> (block_all_writes_reason or None, {blocked write paths: reason}). status: the instance's /system/status
    (or status_ident of it): HolyArrs is refused before any version rule, allow_untested_arr_versions included."""
    if is_holyarrs(status):
        return HOLYARRS_MSG, {}
    if app in READ_ONLY_APPS:
        return (f"{app.capitalize()} is only read in this tool (health, version and settings are read; nothing is "
                "written)"), {}
    try:
        major = int(str(ver or "").split(".")[0])
    except ValueError:
        return f"{app} reports no readable version ({ver!r})", {}
    paths = {}
    if app == "sonarr" and major >= 5:
        # v5 moved size limits into the profiles (migration 207). On v5 this v3 call still answers, but writes each
        # definition's min, max AND preferred size into every profile (QualityProfileService.UpdateAllSizeLimits), so
        # a floor raise would wipe every profile's max. The tool writes floors per profile there instead (size_update)
        paths["/qualitydefinition/update"] = f"Sonarr {ver}: quality sizes live in the profiles from v5 on; this " \
                                             "call would overwrite every profile's sizes (the tool writes them per " \
                                             "profile instead)"
    if major <= TESTED_MAJOR.get(app, 0):
        return None, paths
    allowed = set((getattr(model, "dec", None) or {}).get("allow_untested_arr_versions") or [])
    if f"{app} {major}" in allowed:
        return None, paths
    return (f"{app.capitalize()} {ver} is newer than this tool was tested on ({app.capitalize()} "
            f"{TESTED_MAJOR.get(app)}); it writes nothing there until "
            + (f"decisions.allow_untested_arr_versions lists \"{app} {major}\"" if ALLOW_VERSION_RX.match(f"{app} {major}")
               else "an update of this tool is tested with it")), paths


def sizes_in_profiles(app, ver):
    """Sonarr 5+: quality size limits (minSize/maxSize/preferredSize) live on each profile's quality items, including
    the items inside a group, and GET /qualitydefinition carries no size keys (Sonarr migration 207; live 5.0.0.3041). docs/sonarr-v5.md"""
    return app == "sonarr" and sonarr_5(ver)


def sonarr_5(ver):
    """a Sonarr version of 5 or later; False for one that isn't known"""
    try:
        return int(str(ver or "").split(".")[0]) >= 5
    except ValueError:
        return False


# ================================================================= Report only (Settings → General)
# report_only.enabled: while on, no writer sends anything. Every write gate below calls report_only_gate() before it
# journals or sends (the arrs' Client._req, the torrent writers, Plex, Jellyfin/Emby, Seerr, Bazarr, SABnzbd, NZBGet,
# cross-seed, and quarantine's file moves and deletes), so a write that would go out stops with REPORT_ONLY_WORDS.
# Each job's own setting is left as it is. Model sets it from the config it loads (one config per process).
REPORT_ONLY = {"on": False}
REPORT_ONLY_WORDS = "Report only is on (Settings → General): nothing was sent"


def report_only_conf_on(c):
    """is report_only.enabled true in this config dict"""
    ro = c.get("report_only") if isinstance(c, dict) else None
    return isinstance(ro, dict) and ro.get("enabled") is True


def report_only_conf_errors(c):
    ro = c.get("report_only") if isinstance(c, dict) else None
    if ro is None:
        return []
    if not isinstance(ro, dict) or any(k not in ("enabled", "until") for k in ro if not str(k).startswith("_")) or \
            not isinstance(ro.get("enabled", False), bool):
        return ['report_only must be {"enabled": true} or {"enabled": false}']
    if ro.get("until") is not None and not report_only_until(c):
        return ['report_only.until must be a day like "2027-01-31"']
    return []


def report_only_until(c):
    """1.3.0 (I5-6): the day the owner wants to be reminded that Report only is still on ("2027-01-31"), "" without one. Only
    a reminder: nothing turns a writer on by it"""
    ro = c.get("report_only") if isinstance(c, dict) else None
    day = ro.get("until") if isinstance(ro, dict) else None
    try:
        return day if isinstance(day, str) and datetime.date.fromisoformat(day).isoformat() == day else ""
    except ValueError:
        return ""


def report_only_gate(what):
    """the one check every write gate passes through: dies while Report only is on, before anything is journaled
    or sent"""
    if REPORT_ONLY["on"]:
        die(f"BLOCKED: {what}: {REPORT_ONLY_WORDS}")


class _NoWriteRedirect(urllib.request.HTTPRedirectHandler):
    """urllib follows a 301/302/303 on a POST as a GET: the write silently becomes a read that "succeeds" (Clonarr
    hit this behind a reverse proxy). A write that is redirected fails instead. urllib also copies the request's
    headers (X-Api-Key, qBittorrent's Authorization or SID cookie) onto the redirect, so a redirect to another host,
    or from https to http, is refused too."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if req.get_method() not in ("GET", "HEAD"):
            raise urllib.error.HTTPError(req.full_url, code, f"{req.get_method()} redirected to {redact(newurl)}; refused "
                                         "(set the instance URL to the final address)", headers, fp)
        old, new = urllib.parse.urlsplit(req.full_url), urllib.parse.urlsplit(newurl)
        if new.scheme.lower() not in ("http", "https"):
            raise urllib.error.HTTPError(req.full_url, code, "redirected to a non-http address; refused", headers, fp)
        if new.netloc.lower() != old.netloc.lower():
            raise urllib.error.HTTPError(req.full_url, code, "redirected to another host; refused (set the URL to "
                                         "the final address)", headers, fp)
        if old.scheme.lower() == "https" and new.scheme.lower() != "https":
            raise urllib.error.HTTPError(req.full_url, code, "redirected from https to http; refused", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def redirected_base(url, newurl, tail):
    """the app's address with its URL Base, when url (which ends in tail, one of its own paths) was redirected to the
    same path under one: http://host:7878/ping -> http://host:7878/radarr/ping is http://host:7878/radarr. "" for any
    other redirect: another scheme, host or port, a login page, a login or a query in it"""
    try:
        old, new = urllib.parse.urlsplit(str(url)), urllib.parse.urlsplit(str(newurl))
    except ValueError:
        return ""
    if (old.scheme.lower(), old.netloc.lower()) != (new.scheme.lower(), new.netloc.lower()) or "@" in new.netloc or \
            new.query or new.fragment or not old.path.endswith(tail):
        return ""
    end = old.path if new.path.endswith(old.path) else tail
    base = new.path[:-len(end)] if new.path.endswith(end) else ""
    if not re.fullmatch(r"(?:/[A-Za-z0-9_~-][A-Za-z0-9._~-]{0,59}){1,4}", base) or new.path == old.path:
        return ""
    return f"{old.scheme.lower()}://{old.netloc}{base}"


class UrlBaseMissing(RuntimeError):
    """an app sent a request on to the same path under its URL Base: address is where it answers"""
    def __init__(self, address, code):
        super().__init__(f"HTTP {code} to {redact(address)}")
        self.address, self.code = address, code


class _BaseRedirect(_NoWriteRedirect):
    """for a connection test: a redirect to the app's own URL Base isn't followed, it is named (a read would pass
    there and every write would fail). Any other redirect goes as _NoWriteRedirect says"""
    TAILS = ("/api/v3/system/status", "/api/v1/system/status", "/ping")

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        for tail in self.TAILS:
            base = redirected_base(req.full_url, newurl, tail)
            if base:
                raise UrlBaseMissing(base, code)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class UrlLoginError(http.client.InvalidURL):
    """an address with a login in it: nothing was sent, and trying again changes nothing"""


class _NoUrlLogin(urllib.request.BaseHandler):
    """refuses, before anything is sent, an address urllib would refuse or misread with the password in its error"""
    def http_request(self, req):
        netloc = urllib.parse.urlsplit(req.full_url).netloc
        port = netloc.rsplit("]", 1)[-1].rpartition(":")[2] if ":" in netloc.rsplit("]", 1)[-1] else ""
        if "@" in netloc or (port and not (port.isascii() and port.isdigit())):
            raise UrlLoginError(URL_LOGIN_WORDS)
        return req
    https_request = http_request


def named_opener(*handlers):
    """urllib's opener with these handlers, naming Optimizearr in User-Agent where a request sets none. Python's own name
    (Python-urllib/3.14) is refused by Cloudflare's browser check (error 1010): Discord sits behind it, and so may an app"""
    op = urllib.request.build_opener(_NoUrlLogin, *handlers)
    op.addheaders = [("User-Agent", f"Optimizearr/{VERSION}")]
    return op


_OPENER = named_opener(_NoWriteRedirect)
_TEST_OPENER = named_opener(_BaseRedirect)


HOST_REFUSED_RX = re.compile(r"allowed[ _-]?hosts?|host.*not allowed|invalid host|host ?name verification failed", re.I)


XFF_REFUSED_RX = re.compile(r"xff_trusted_hosts", re.I)
XFF_PEER_RX = re.compile(r"received from ([0-9A-Fa-f.:]{2,45}), which")


def host_refused_hint(code, body, base):
    """what to do when an app refused the name it was called by (its Allowed Hosts; SABnzbd's host_whitelist), or "".
    base: the address used, whose host is the one to add. An IP address needs adding too, except in SABnzbd"""
    if code == 403 and XFF_REFUSED_RX.search(body or ""):     # SABnzbd 5.2 and later: a call through a proxy it doesn't trust
        peer = XFF_PEER_RX.search(body)
        return (f" (SABnzbd refuses calls through a proxy it doesn't trust: add {peer[1] if peer else 'the address of your proxy'} to "
                "xff_trusted_hosts in SABnzbd, Config → Specials, with verify_xff_header on)")
    if code not in (400, 403) or not HOST_REFUSED_RX.search(body or ""):
        return ""
    host = address_host(base)
    return (f" (the app refused this host name: add {host or 'the host in its address'} to the app's allowed hosts; in "
            "SABnzbd, to host_whitelist)")


def address_host(url):
    """the host in an address, as an allowed hosts list takes it (no port), or None"""
    try:
        return urllib.parse.urlsplit(str(url or "")).hostname or None
    except ValueError:
        return None


def not_json_hint(method, path, raw, final_url="", page=False):
    """a web page where JSON was expected is a login page, a proxy, or a url that isn't the API. page: already known to
    be one (web_page)"""
    head = raw[:4000].decode(errors="replace").strip()
    if page or head.startswith("<") or "<html" in head[:300].lower():
        where = f" (redirected to {redact(final_url)})" if final_url and "/login" in final_url.lower() else ""
        return (f"{method} {path}: got a web page, not JSON{where}. A login page or a reverse proxy is answering: "
                "point the url at the app itself (http://host:port, plus its URL Base if it has one) and check "
                "the API key")
    return f"{method} {path}: the answer is not JSON: {app_words(head)[:120]!r}"


# ================================================================= the exact shapes the gate checks (1.1.8: in one file)
# Client._req and its checks use these; the commands that send the writes read them from here. A change to one is a
# change to a gate (docs/write-gates.md). tests/test_arrtool_parts.py counts what a gate uses from other parts.
# the file editor, quality only (from file_fixes.py)
# the file editor, quality only: one exact shape per app (quality_editor_refusal, checked in Client._req)
QUALITY_EDITOR = {"radarr": ("/moviefile/editor", "movieFileIds"), "sonarr": ("/episodefile/editor", "episodeFileIds")}
QUALITY_EDITOR_PATHS = {p for p, _ in QUALITY_EDITOR.values()}
QUALITY_EDITOR_MAX = 200          # file ids per editor call
QUALITY_REVISION_KEYS = {"version", "real", "isRepack"}
QUALITY_KEYS = ("id", "name", "source", "resolution", "modifier")


def quality_editor_refusal(app, method, path, body):
    """"" when (method, path, body) is the file editor's quality-only shape for this app; else why it is refused.
    The shape: PUT /moviefile/editor {movieFileIds: [1..200 ids], quality: {quality: {id, name, ...}, revision}} (Radarr)
    or /episodefile/editor {episodeFileIds: [...], quality: {...}} (Sonarr). Nothing else in the body: no group, no
    languages, no scene name, never a full record."""
    want = QUALITY_EDITOR.get(app)
    if not want or method != "PUT" or path != want[0]:
        return f"not the {app} file editor (PUT {want[0] if want else '?'})"
    if not isinstance(body, dict) or set(body) != {want[1], "quality"}:
        return f"the body must hold exactly {want[1]} and quality"
    ids = body[want[1]]
    if not (isinstance(ids, list) and 0 < len(ids) <= QUALITY_EDITOR_MAX and
            all(isinstance(x, int) and not isinstance(x, bool) and x > 0 for x in ids)):
        return f"{want[1]} must be 1 to {QUALITY_EDITOR_MAX} file ids"
    q = body["quality"]
    if not isinstance(q, dict) or "quality" not in q or not set(q) <= {"quality", "revision"}:
        return "quality must be {quality, revision}"
    qq = q["quality"]
    if not (isinstance(qq, dict) and isinstance(qq.get("id"), int) and not isinstance(qq.get("id"), bool)
            and isinstance(qq.get("name"), str) and qq["name"].strip() and set(qq) <= set(QUALITY_KEYS)):
        return "quality.quality must be Radarr/Sonarr's own quality ({id, name, source, resolution, modifier})"
    rv = q.get("revision")
    if rv is not None and not (isinstance(rv, dict) and set(rv) <= QUALITY_REVISION_KEYS):
        return "quality.revision must be {version, real, isRepack}"
    return ""


# the queue, read again inside a gate (from sweep.py)


def queue_record(cli, qid, app=None, item=None):
    """the arr's queue record with this id, or None. Radarr and Sonarr have no GET /queue/{id} (their controllers
    leave it unrouted), so it is read from /queue/details: the title's own records when the title is known (movieId
    / seriesId), else the whole queue. Both lists hold delayed and pending items too, and unmatched downloads."""
    path = "/queue/details"
    if item is not None and app in ("radarr", "sonarr"):
        path += f"?{'movieId' if app == 'radarr' else 'seriesId'}={int(item)}"
    recs = cli.get(path) or []
    rec = next((r for r in recs if isinstance(r, dict) and r.get("id") == qid), None) if isinstance(recs, list) \
        else None
    if rec is None and app == "sonarr":
        # Sonarr 5: a delayed (pending) release has another id in the paged /queue (one record per episode,
        # "pending-{id}-ep{episode}") than in /queue/details ("pending-{id}"). The page lists the paged ids, and
        # DELETE /queue/{id} takes those, so the record is looked up there too.
        extra = f"&seriesIds={int(item)}" if item is not None else ""
        paged = queue_read(cli, app, extra).get("records") or []
        rec = next((r for r in paged if isinstance(r, dict) and r.get("id") == qid), None)
    return rec


# an app's words for a download it is done with (lower case): why Undo this search run leaves it alone
FINISHED_STATES = {"importpending": "it finished, and waits for its import", "importblocked": "it finished, and its import needs you",
                   "importing": "it finished, and is being imported", "imported": "it is imported already",
                   "importfailed": "it finished, and its import failed", "failedpending": "it failed", "failed": "it failed",
                   "ignored": "Radarr/Sonarr was told to ignore it"}


def download_finished(rec):
    """1.2.8: why Undo this search run leaves this queue record alone, or "": the app says it is completed, it is in an
    import state, or nothing is left of it (a magnet link without metadata has 0 of 0: not finished). Also when the
    record doesn't say one of these: then nobody can tell"""
    rec = rec if isinstance(rec, dict) else {}
    status, state = (str(rec.get(k) or "").strip().lower() for k in ("status", "trackedDownloadState"))
    size, left = (v if isinstance(v, (int, float)) and not isinstance(v, bool) else None for v in (rec.get("size"), rec.get("sizeleft")))
    if state in FINISHED_STATES:
        return FINISHED_STATES[state]
    if status == "completed" or (size is not None and size > 0 and left is not None and left <= 0):
        return "it finished, and waits for its import"
    if not status or not state or size is None or left is None:
        return "Radarr/Sonarr doesn't say how far it is"
    return ""


def get_list(cli, path):
    """1.2.1: the list an app answers this GET with, for a check that decides on a removal, a search or a write. An answer of
    another shape (an empty body, null, {}) raises, as an app that didn't answer does: only [] means that nothing is there"""
    got = cli.get(path)
    if not isinstance(got, list) or not all(isinstance(x, dict) for x in got):
        raise RuntimeError(f"its answer to {path.split('?')[0]} isn't a list")
    return got


def get_settings(cli, path):
    """get_list for a page of settings: an object that says something, else it raises"""
    got = cli.get(path)
    if not isinstance(got, dict) or not got:
        raise RuntimeError(f"its answer to {path.split('?')[0]} has no settings")
    return got


QUEUE_PAGE = 1000
QUEUE_PAGES_MAX = 20
# a download the arr could not match to a title is still one it tracks (and may still import): without these flags
# /queue leaves it out, and it looks untracked to every check that asks "is it still queued?"
QUEUE_UNKNOWN = {"radarr": "&includeUnknownMovieItems=true", "sonarr": "&includeUnknownSeriesItems=true",
                 "lidarr": "&includeUnknownArtistItems=true"}


QUEUE_WAIT = (20, 120)               # seconds a long queue's one answer may take: for each QUEUE_PAGE of it, and at most


def queue_read(cli, app=None, extra=""):
    """every record in the arr's queue, unmatched downloads included. -> {"totalRecords", "records"}; queue_truncated()
    of it is true only when the queue is longer than QUEUE_PAGES_MAX pages of QUEUE_PAGE, and every caller then fails
    closed. A queue of more than one page is asked for again in one answer (no app limits the page size), never page by
    page: it is sorted by time left, so a download could move from a page not read yet to one already read, and be
    missed. That answer may take longer in step with its size (QUEUE_WAIT). An answer that isn't a queue (empty, {} or a bare list) or holds fewer records than it says raises, as an
    app that didn't answer does: only a list with nothing in it, and a total of 0, is an empty queue"""
    unk = QUEUE_UNKNOWN.get(app) or (QUEUE_UNKNOWN["radarr"] + QUEUE_UNKNOWN["sonarr"])
    size, most = QUEUE_PAGE, QUEUE_PAGE * QUEUE_PAGES_MAX
    for _ in range(4):
        wait = getattr(cli, "timeout", None)
        if size > QUEUE_PAGE and _plain_int(wait):
            cli.timeout = max(wait, min(QUEUE_WAIT[1], QUEUE_WAIT[0] * -(-size // QUEUE_PAGE)))
        try:
            q = cli.get(f"/queue?page=1&pageSize={size}{extra}{unk}")
        finally:
            if _plain_int(wait):
                cli.timeout = wait
        recs, total = (q.get("records"), q.get("totalRecords")) if isinstance(q, dict) else (None, None)
        if not isinstance(recs, list) or not _plain_int(total):
            raise RuntimeError("its answer to /queue isn't a queue (no list of records with a total)")
        if total <= len(recs) or size >= most:
            return {"totalRecords": total, "records": recs}
        if size < total:
            size = min(most, total + QUEUE_PAGE)         # room for what is added meanwhile
    raise RuntimeError(f"its queue says {total} records and gave {len(recs)}")


# queue cleaning's category move, and the undo of a search run (from queue_clean.py)
QUEUE_MOVE_CATEGORY_RX = re.compile(r"^/queue/(\d+)\?removeFromClient=false&blocklist=(true|false)"
                                    r"&skipRedownload=(true|false)&changeCategory=true\Z")
SEARCH_UNDO_PATH_RX = re.compile(r"^/queue/(\d+)\?removeFromClient=(true|false)&blocklist=false&skipRedownload=false"
                                 r"&changeCategory=false\Z")

# Leaving Soon's Delete ticked (from leaving_soon.py)
LS_DELETE_SHAPES = {"radarr": (re.compile(r"^/movie/\d{1,9}\?deleteFiles=true&addImportExclusion=(true|false)\Z"),),
                    "sonarr": (re.compile(r"^/series/\d{1,9}\?deleteFiles=true&addImportListExclusion=(true|false)\Z"),
                               re.compile(r"^/episodefile/\d{1,9}\Z"))}

# the page's safe commands, Rename, Grab, queue-keep and the Apps fix buttons (from safe_commands.py)
SAFE_COMMAND_SHAPES = {          # command name -> {body key: "id" (one int) or "ids" (a one-int list)}
    "radarr": {"MoviesSearch": {"movieIds": "ids"}, "RefreshMovie": {"movieIds": "ids"}},
    "sonarr": {"SeriesSearch": {"seriesId": "id"}, "SeasonSearch": {"seriesId": "id", "seasonNumber": "id"},
               "RefreshSeries": {"seriesId": "id"}, "EpisodeSearch": {"episodeIds": "ids"}},
}
# Queue's "Remove from the queue, keep the torrent and its files" (queue-keep, the owner's decision 7 of 2026-12-21):
# the arr forgets one torrent's queue record and nothing else. Its own gate (Client._queue_keep_ok): exactly this
# shape, the one path cmd_act bound (queue_keep), and the record read again inside the gate as a torrent; never Usenet,
# never blocklisted, never from the client. skipRedownload is false: without a blocklist the arr starts no search
# either way (its MarkAsFailed is the only caller that reads it)
QUEUE_KEEP_RX = re.compile(r"^/queue/(\d+)\?removeFromClient=false&blocklist=false&skipRedownload=false"
                           r"&changeCategory=false\Z")
SAFE_GUID_MAX = 2000
FILE_SEARCH_MAX = 10             # episodes one replaced file may hold and still be searched by id (Client._file_search_write)
SAFE_RENAME_MAX = 200            # files in one Rename (a series: one season at a time past this)


def _plain_int(v):
    return isinstance(v, int) and not isinstance(v, bool) and 0 <= v < 2 ** 31


def _json_eq(a, b):
    return json.dumps(a, sort_keys=True, default=str) == json.dumps(b, sort_keys=True, default=str)


def _same_typed(a, b):
    return type(a) is type(b) and a == b


# 1.1.10: Prowlarr's own switch, one for each app it syncs to: it writes this value into that app's torrent indexers
PROWLARR_APP_REJECT_FIELD = "syncRejectBlocklistedTorrentHashesWhileGrabbing"
HIDDEN_SECRET = "********"      # what Prowlarr shows for a saved key, and reads back as "keep the one you have"


def prowlarr_app_refusal(rec):
    """why this Prowlarr app isn't one the switch above may be saved on, or "". Its record is sent back whole, so its
    key must be the hidden one (exactly), and it must sync fully, or the switch never reaches the library"""
    if not isinstance(rec, dict) or rec.get("implementation") not in ("Radarr", "Sonarr"):
        return "that isn't a Radarr or Sonarr app in Prowlarr"
    if rec.get("syncLevel") != "fullSync":
        return "this app's Sync Level in Prowlarr isn't Full Sync, so the setting would never reach the library"
    vals = {}
    for f in rec.get("fields") or []:
        if isinstance(f, dict):
            vals.setdefault(f.get("name"), []).append(f.get("value"))
    if vals.get("apiKey") != [HIDDEN_SECRET] or any(v not in (None, "", HIDDEN_SECRET) for v in vals.get("authPassword", [])):
        return "Prowlarr doesn't hide this app's key as expected, so its record isn't sent back"
    if not isinstance((vals.get(PROWLARR_APP_REJECT_FIELD) or [None])[0], bool):
        return "this Prowlarr has no Sync Reject Blocklisted Torrent Hashes setting (it came with 1.15)"
    return ""


def fix_only_field(cur, body, field, value):
    """the client's check for a fix button's PUT: body is the record the app has now (cur) with only `field` set to
    `value` (same type); every other key, and every other entry of fields, compared equal"""
    if not isinstance(cur, dict) or not isinstance(body, dict) or set(cur) != set(body) or \
            cur.get("id") != body.get("id"):
        return False
    if field.startswith("fields."):
        name, a, b = field[7:], cur.get("fields"), body.get("fields")
        if not isinstance(a, list) or not isinstance(b, list) or len(a) != len(b):
            return False
        hits = 0
        for x, y in zip(a, b):
            if not isinstance(x, dict) or not isinstance(y, dict):
                return False
            if x.get("name") == name and y.get("name") == name:
                hits += 1
                if "value" not in x or set(x) != set(y) or not _same_typed(y.get("value"), value) or \
                        not _json_eq({k: v for k, v in x.items() if k != "value"},
                                     {k: v for k, v in y.items() if k != "value"}):
                    return False
            elif not _json_eq(x, y):
                return False
        return hits == 1 and _json_eq({k: v for k, v in cur.items() if k != "fields"},
                                      {k: v for k, v in body.items() if k != "fields"})
    if field not in cur or field == "id":
        return False
    return _same_typed(body.get(field), value) and _json_eq({k: v for k, v in cur.items() if k != field},
                                                            {k: v for k, v in body.items() if k != field})


# Force import (from side_apps.py)
FORCE_IMPORT_MAX = 20
FORCE_IMPORT_ENTRY_KEYS = {"radarr": ("path", "folderName", "downloadId", "quality", "languages", "releaseGroup",
                                      "indexerFlags", "movieId"),
                           "sonarr": ("path", "folderName", "downloadId", "quality", "languages", "releaseGroup",
                                      "indexerFlags", "seriesId", "episodeIds", "releaseType")}


def force_import_body_ok(app, body):
    """the one ManualImport shape Force import may send: copy mode, 1..FORCE_IMPORT_MAX files of one download, each
    entry only FORCE_IMPORT_ENTRY_KEYS with plain ids"""
    keys = FORCE_IMPORT_ENTRY_KEYS.get(app)
    if not keys or not isinstance(body, dict) or set(body) != {"name", "importMode", "files"}:
        return False
    if body["name"] != "ManualImport" or body["importMode"] != "copy":
        return False
    fs = body["files"]
    if not isinstance(fs, list) or not 1 <= len(fs) <= FORCE_IMPORT_MAX:
        return False
    dls = set()
    for f in fs:
        if not isinstance(f, dict) or set(f) != set(keys) or not isinstance(f.get("path"), str) or not f["path"]:
            return False
        if app == "radarr" and not _plain_int(f.get("movieId")):
            return False
        if app == "sonarr" and not (_plain_int(f.get("seriesId")) and isinstance(f.get("episodeIds"), list) and
                                    f["episodeIds"] and all(_plain_int(x) for x in f["episodeIds"])):
            return False
        dls.add(str(f.get("downloadId") or ""))
    return len(dls) == 1 and "" not in dls


# Import this edition… (1.3.0, opt-1019): Lidarr's album with one other edition monitored, then its download imported in copy mode
LIDARR_EDITION_FILES_MAX = 100
LIDARR_IMPORT_KEYS = {"path", "artistId", "albumId", "albumReleaseId", "trackIds", "quality", "indexerFlags", "downloadId",
                      "disableReleaseSwitching"}


def lidarr_edition_only(cur, body, album, old, new):
    """is body the album Lidarr has now (cur), with the edition new monitored where old was, and nothing else changed?"""
    def split(a):
        rs = a.get("releases")
        rest = {k: v for k, v in a.items() if k not in ("releases", "statistics")}
        return rest, [{k: v for k, v in r.items() if k != "monitored"} for r in rs], [r["id"] for r in rs if r.get("monitored") is True]
    if not all(isinstance(a, dict) and a.get("id") == album and isinstance(a.get("releases"), list) for a in (cur, body)) or \
            old == new or not all(isinstance(r.get("monitored"), bool) for r in body["releases"]):
        return False
    a, b = split(cur), split(body)
    return a[:2] == b[:2] and a[2] == [old] and b[2] == [new]


def lidarr_import_body_ok(body, album, edition):
    """the one ManualImport shape Import this edition… may send: copy mode, one download, each file one track of that edition"""
    fs = body.get("files") if isinstance(body, dict) else None
    if set(body or ()) != {"name", "importMode", "files"} or body["name"] != "ManualImport" or body["importMode"] != "copy" or \
            not isinstance(fs, list) or not 1 <= len(fs) <= LIDARR_EDITION_FILES_MAX or not all(isinstance(f, dict) for f in fs):
        return False
    return all(set(f) == LIDARR_IMPORT_KEYS and isinstance(f["path"], str) and f["path"] and _plain_int(f["artistId"]) and
               f["albumId"] == album and f["albumReleaseId"] == edition and f["disableReleaseSwitching"] is True and
               isinstance(f["trackIds"], list) and len(f["trackIds"]) == 1 and _plain_int(f["trackIds"][0]) for f in fs) and \
        len({f["trackIds"][0] for f in fs}) == len(fs) == len({f["path"] for f in fs}) and \
        len({str(f["downloadId"] or "") for f in fs}) == 1 and bool(fs[0]["downloadId"])


# Add to Radarr/Sonarr, and the Usenet folders nothing may touch (from storage.py)


def usenet_forbidden(path, extra=()):
    """True for a path inside a Usenet download folder: any 'usenet' path component, or a folder that sab.path_map
    points at. storage-audit never walks, lists or stats anything there."""
    np_ = os.path.normpath(str(path))
    # the path as given too: normpath folds "usenet/.." away, and such a path is refused all the same
    if "usenet" in (x.lower() for x in np_.split(os.sep)) or "usenet" in (x.lower() for x in str(path).split(os.sep)):
        return True
    low = np_.lower()                  # case-insensitive like the component check (SMB/CIFS and macOS mounts)
    for e in extra:
        e = os.path.normpath(str(e)).lower()
        if low == e or low.startswith(e.rstrip(os.sep) + os.sep):
            return True
    return False


ADD_TITLE_PATH = {"radarr": "/movie", "sonarr": "/series"}
ADD_TITLE_IDK = {"radarr": "tmdbId", "sonarr": "tvdbId"}
ADD_TITLE_FIELDS = {
    "radarr": {"title", "tmdbId", "year", "qualityProfileId", "rootFolderPath", "path", "monitored",
               "minimumAvailability", "addOptions", "titleSlug"},
    "sonarr": {"title", "tvdbId", "year", "qualityProfileId", "rootFolderPath", "path", "monitored", "seasonFolder",
               "seriesType", "seasons", "addOptions", "titleSlug"},
}
ADD_TITLE_OPTIONS = {"radarr": {"searchForMovie": False},
                     "sonarr": {"searchForMissingEpisodes": False, "searchForCutoffUnmetEpisodes": False}}


def add_title_body_ok(app, body):
    """the one shape an add may send: ADD_TITLE_FIELDS, plain types, the search options all off"""
    if app not in ADD_TITLE_FIELDS or not isinstance(body, dict) or not set(body) <= ADD_TITLE_FIELDS[app]:
        return False
    need = ADD_TITLE_FIELDS[app] - {"titleSlug"}
    if not need <= set(body):
        return False
    ao = body.get("addOptions")
    if not isinstance(ao, dict) or any(ao.get(k) is not v for k, v in ADD_TITLE_OPTIONS[app].items()):
        return False
    if set(ao) - set(ADD_TITLE_OPTIONS[app]) - ({"monitor"} if app == "sonarr" else set()):
        return False
    if app == "sonarr" and ao.get("monitor") not in ("all", "none"):
        return False
    strs = ("title", "rootFolderPath", "path") + (("minimumAvailability",) if app == "radarr" else ("seriesType",))
    if not all(isinstance(body[k], str) and 0 < len(body[k]) <= 1000 for k in strs):
        return False
    if "titleSlug" in body and not (isinstance(body["titleSlug"], str) and len(body["titleSlug"]) <= 300):
        return False
    if not (_plain_int(body[ADD_TITLE_IDK[app]]) and body[ADD_TITLE_IDK[app]] > 0 and
            _plain_int(body["qualityProfileId"]) and _plain_int(body["year"]) and isinstance(body["monitored"], bool)):
        return False
    root, path_ = body["rootFolderPath"].rstrip("/"), body["path"]
    if not path_.startswith(root + "/") or usenet_forbidden(path_) or ".." in path_.split("/"):
        return False
    if app == "radarr":
        return body["minimumAvailability"] == "released"
    return body["seasonFolder"] is True and body["seriesType"] in ("standard", "daily", "anime") and \
        isinstance(body["seasons"], list) and len(body["seasons"]) <= 300 and \
        all(isinstance(x, dict) and set(x) == {"seasonNumber", "monitored"} and _plain_int(x["seasonNumber"]) and
            isinstance(x["monitored"], bool) for x in body["seasons"])


# ================================================================= the answer to a write (1.1.8: one rule, every writer)
# Every writer asks these what an answer means, so the journal and the words are the same everywhere:
#   ok       a 2xx whose body is the app's own (or empty)
#   error    refused, nothing was changed: any other HTTP status, a refused redirect, a gate's refusal, or a web page
#            with status 200 (a login page: the request never reached the app)
#   unknown  it may have been done: no answer, a gateway's answer (GATEWAY_CODES), or a 2xx that is cut short or can't
#            be read. Whoever sees it says so and never sends the write again by itself
# tests/test_write_answers.py runs every writer through all of them and fails when a new one isn't in its table.
GATEWAY_CODES = frozenset({502, 503, 504, 520, 521, 522, 523, 524})     # a proxy's own (52x: Cloudflare's)


class BadAnswer(RuntimeError):
    """an app's 2xx answer that isn't the app's: a web page (a login page or a proxy), or text nobody can read"""


class UnclearAnswer(BadAnswer):
    """a write that was sent and has no clear answer: it may have been done"""


def web_page(raw, ctype=""):
    """whether an answer is a web page. An XML answer (Plex's, rTorrent's) is not; an XHTML page is"""
    head = (raw or b"")[:2048].decode(errors="replace").lstrip("\ufeff \t\r\n").lower()
    if "<html" in head or "<!doctype html" in head:
        return True
    if not head or head.startswith("<?xml"):
        return False
    return head.startswith("<") or "text/html" in str(ctype or "").lower()


def answer_type(r):
    """an answer's Content-Type, or \"\""""
    h = getattr(r, "headers", None)
    return str((h.get("Content-Type") if hasattr(h, "get") else "") or "")


def write_answer(method, path, raw, ctype="", json_only=False, final_url=""):
    """the body of a write's 2xx answer -> its JSON (None when it is empty or plain text). A web page raises BadAnswer;
    cut-short JSON, and with json_only anything that isn't JSON, raises UnclearAnswer"""
    if not (raw or b"").strip():
        return None
    try:
        return json.loads(raw)
    except ValueError:
        pass
    cut = raw.lstrip()[:1] in (b"{", b"[")
    if not cut and web_page(raw, ctype):
        raise BadAnswer(not_json_hint(method, path, raw, final_url, page=True))
    if json_only or cut:
        raise UnclearAnswer(f"{method} {path}: the answer is cut short or can't be read: "
                            f"{app_words(raw[:4000].decode(errors='replace'))[:120]!r}")
    return None


def write_outcome(e):
    """what a write that ended in e is in the journal: "error" (refused: nothing was changed) or "unknown" (it may have
    been done)"""
    if isinstance(e, UnclearAnswer):
        return "unknown"
    if isinstance(e, urllib.error.HTTPError):
        return "unknown" if e.code in GATEWAY_CODES else "error"
    if isinstance(e, (RuntimeError, Abort)):
        return "unknown" if gateway_answer(e) else "error"
    return "unknown"


def never_arrived(e):
    """whether a request that ended in e (a NO_ANSWER_ERRORS) reached nobody: refused, no such host, its host is off, or
    a bad certificate"""
    why = getattr(e, "reason", e)
    return isinstance(why, (ConnectionRefusedError, socket.gaierror, ssl.SSLCertVerificationError)) or \
        getattr(why, "errno", None) in (errno.EHOSTUNREACH, errno.ENETUNREACH, errno.EHOSTDOWN)


def maybe_done_words(who, why="", what="it"):
    """what the page and the log say of a write with no clear answer"""
    return (f"{who} didn't answer clearly, so it may or may not have done {what}: look in {who} before pressing again"
            + (f" ({why})" if why else ""))


def short_error(text, most):
    """a write's error for a journal that keeps no app's words: its HTTP status, what kind of answer it was, or its first
    words"""
    t = str(text)
    m = re.search(r"HTTP \d{3}", t)
    return (m.group(0) if m else "a web page answered (a login page or a proxy)" if "got a web page" in t else
            "the answer is cut short or can't be read" if "cut short or can't be read" in t else
            redact(t.split(":")[0])[:most])


def change_stopped(e, what="a change"):
    """what stopped a run part way, for its summary: the arr's refusal, or no clear answer (that one may be done)"""
    why = redact(str(e) or type(e).__name__)[:160]
    if write_outcome(e) == "unknown":
        return f"no clear answer to {what}, so that one may or may not be done: look in Radarr/Sonarr ({why})"
    return f"Radarr/Sonarr refused {what} ({why})"


def fail_words(ok):
    """how a run's line and report start for one write that isn't confirmed. ok: False (refused), None (unclear)"""
    return "FAILED" if ok is not None else "NO CLEAR ANSWER, it may have been done"


# What plan -> apply, restore, the file fixes, queue cleaning and the upgrade search may send to a Managed library: every
# write this tool makes there, by app. Client._req refuses anything else (1.1.8), as it always did for a protected
# library and for the page's buttons, which have gates of their own. A new write needs its own row and a check of its body
def _mw_record(body):
    return isinstance(body, dict)


def _mw_list(body):
    return isinstance(body, list)


def _mw_none(body):
    return body is None


def _mw_ids(v, most=200):
    return isinstance(v, list) and 0 < len(v) <= most and all(_plain_int(x) for x in v)


def _mw_editor(key):
    """the title editor: up to 200 ids, and their quality profile or monitored: false. Never deleteFiles or a move"""
    def ok(body):
        if not isinstance(body, dict) or not _mw_ids(body.get(key)):
            return False
        rest = {k: v for k, v in body.items() if k != key}
        return rest == {"monitored": False} and rest["monitored"] is False or \
            set(rest) == {"qualityProfileId"} and _plain_int(rest["qualityProfileId"])
    return ok


MANAGED_COMMANDS = {
    "radarr": ("MoviesSearch", "RefreshMovie", "RescanMovie", "RenameFiles", "ManualImport"),
    "sonarr": ("EpisodeSearch", "SeasonSearch", "RefreshSeries", "RescanSeries", "RenameFiles", "ManualImport")}


def _mw_command(app):
    def ok(body):
        if not isinstance(body, dict) or body.get("name") not in MANAGED_COMMANDS[app]:
            return False
        return body["name"] != "ManualImport" or body.get("importMode") == "copy"      # never "move" or "auto"
    return ok


def _managed_rows(app):
    titles, files, key = ("movie", "moviefile", "movieIds") if app == "radarr" else \
        ("series", "episodefile", "seriesIds")
    rows = [("POST", r"/(?:customformat|qualityprofile)", _mw_record),
            ("PUT", r"/(?:customformat|qualityprofile)/\d+", _mw_record),
            ("DELETE", r"/(?:customformat|qualityprofile)/\d+", _mw_none),
            ("PUT", r"/qualitydefinition/update", _mw_list),
            ("PUT", r"/config/(?:naming|mediamanagement)/\d+", _mw_record),
            ("POST", r"/(?:delayprofile|releaseprofile)", _mw_record),
            ("PUT", r"/(?:delayprofile|releaseprofile)/\d+", _mw_record),
            ("PUT", rf"/{titles}/editor", _mw_editor(key)),
            ("PUT", rf"/{files}/\d+", _mw_record),                                 # a file's group or scene name
            ("PUT", rf"/{files}/editor", _mw_record),                              # its body: quality_editor_refusal
            ("POST", r"/command", _mw_command(app)),
            ("POST", r"/release", lambda b: isinstance(b, dict) and set(b) == {"guid", "indexerId"}),
            ("DELETE", r"/queue/\d+\?removeFromClient=(?:true|false)&blocklist=(?:true|false)"
                       r"&skipRedownload=(?:true|false)&changeCategory=(?:true|false)", _mw_none)]
    if app == "sonarr":
        rows.append(("PUT", r"/series/\d+", _mw_record))                           # Leaving Soon's seasons
    return [(m, re.compile(rx + r"\Z"), ok) for m, rx, ok in rows]


MANAGED_WRITES = {app: _managed_rows(app) for app in ("radarr", "sonarr")}


def managed_write_ok(app, method, path, body):
    """whether MANAGED_WRITES has this write. A record's own id, when the body has one, is the path's"""
    if not any(method == m and rx.match(str(path)) and ok(body) for m, rx, ok in MANAGED_WRITES.get(app) or ()):
        return False
    m = re.search(r"/(\d+)\Z", str(path))
    return not (m and isinstance(body, dict) and "id" in body) or body["id"] == int(m.group(1))


# Client.get_slim leaves this key in every record it took fields out of, with their names. A copy of the record has it too
SLIM_MARK = "_optimizearr_left_out"


def slim_loads(raw, drop):
    """json.loads(raw) without the fields drop names, at any depth. A record that lost one says which under SLIM_MARK"""
    names = {}

    def record(pairs):
        kept = {k: v for k, v in pairs if k not in drop}
        if len(kept) < len(pairs):
            gone = ", ".join(sorted({k for k, _v in pairs if k in drop}))
            if gone:
                kept[SLIM_MARK] = names.setdefault(gone, gone)          # one text for all the records alike
        return kept
    return json.loads(raw, object_pairs_hook=record)


def left_out(body):
    """the fields missing from a trimmed record anywhere in what a write would send, "" when there is none"""
    if isinstance(body, dict):
        return body.get(SLIM_MARK) or next((w for w in map(left_out, body.values()) if w), "")
    return next((w for w in map(left_out, body) if w), "") if isinstance(body, (list, tuple)) else ""


class Client:
    RETRY_WAITS = [15, 30, 60, 120, 300] + [600] * 16
    _sleep = staticmethod(time.sleep)
    stop_path = None           # the sweep sets its stop file here so a stop lands during a long retry wait
    opener = None              # a connection test's own (_TEST_OPENER); None: _OPENER
    write_block = None         # version_gate: why no write may go to this instance
    blocked_paths = {}         # version_gate: write paths refused on this version
    version = None             # the app's /system/status version, set by connect (read_live: Sonarr 5 sizes)

    RENAME_COMMANDS = {"RescanMovie", "RescanSeries", "RenameFiles"}
    allow_quality_repair = False   # quality_repair.rename_only_libraries: this rename-only library takes repair-quality

    def __init__(self, base, key, app, name, protect, journal=None, allow_rename=False, relabel_to=(),
                 allow_queue_delete=False, retry_waits=None, timeout=120):
        self.base, self.key, self.app, self.name, self.protect = base.rstrip("/"), key, app, name, protect
        add_secret(key)                   # exact match too: a release guid is kept whole, never this key
        if interactive():                 # someone is waiting on the page: no retry waits, a short timeout
            retry_waits = [] if retry_waits is None else retry_waits
            timeout = min(timeout, INTERACTIVE_TIMEOUT)
        self.retry_waits = list(self.RETRY_WAITS if retry_waits is None else retry_waits)
        self.timeout = timeout
        self.journal = journal
        self.allow_rename = allow_rename
        self.allow_queue_delete = allow_queue_delete
        self.relabel_to = set(relabel_to)

    def _rename_write(self, method, path, body):
        """the only writes a rename-only protected instance accepts: its naming setting, rescan/rename commands, and
        a file record whose release group is set to one of its configured group_relabel names"""
        if self.allow_quality_repair and self.allow_rename and not quality_editor_refusal(self.app, method, path, body):
            return True                    # quality_repair.rename_only_libraries: the file editor, quality only
        if self.allow_queue_delete and self._move_category_ok(method, path):
            return True                    # queue_clean.protected_libraries: the bound category move, a torrent only
        qm = re.match(r"^/queue/(\d+)\?removeFromClient=(true|false)&blocklist=(true|false)&skipRedownload=(true|false)"
                      r"&changeCategory=false\Z", path)
        if self.allow_queue_delete and method == "DELETE" and qm:
            # queue_clean.protected_libraries: one queued download, nothing else. Taking it out of the client or
            # blocklisting it is for a torrent only: the record's protocol is read here, as _confirmed_write does,
            # not left to queue_delete_path alone (a record that can't be read is refused)
            if qm.group(2) == "false" and qm.group(3) == "false":
                return True
            try:
                proto = (queue_record(self, int(qm.group(1))) or {}).get("protocol")
            except Exception:                       # noqa: BLE001
                return False
            return proto == "torrent"
        if not self.allow_rename:
            return False
        if method == "PUT" and re.match(r"^/config/naming(/\d+)?\Z", path):
            return True
        if method == "PUT" and re.match(r"^/(movie|episode)file/\d+\Z", path):
            if not (self.relabel_to and (body or {}).get("releaseGroup") in self.relabel_to):
                return False
            # only the release group may change: a body that also edits quality, languages or the path was let
            # through before
            try:
                cur = self.get(path) or {}
            except Exception:
                return False
            keys = (set(cur) | set(body)) - {"releaseGroup"}
            return all(json.dumps(cur.get(k), sort_keys=True) == json.dumps(body.get(k), sort_keys=True) for k in keys)
        return method == "POST" and path == "/command" and (body or {}).get("name") in self.RENAME_COMMANDS

    safe_actions = False       # set by cmd_act alone: this client may send only the page's safe commands (see SAFE_*)
    sweep_search = False       # set by the sweep alone, for a library in sweep.protected_libraries: its searches only

    def _sweep_search_write(self, method, path, body):
        """sweep.protected_libraries: the sweep's own search of one title on a protected library, in the exact
        shapes search_target sends (one movie; one or two episodes; one season). Nothing else: no format, profile,
        refresh, grab or queue change."""
        if not self.sweep_search or method != "POST" or path != "/command" or not isinstance(body, dict):
            return False
        if self.app == "radarr":
            return set(body) == {"name", "movieIds"} and body["name"] == "MoviesSearch" and \
                isinstance(body["movieIds"], list) and len(body["movieIds"]) == 1 and _plain_int(body["movieIds"][0])
        if self.app == "sonarr":
            if body.get("name") == "EpisodeSearch":
                e = body.get("episodeIds")
                return set(body) == {"name", "episodeIds"} and isinstance(e, list) and 1 <= len(e) <= 2 and \
                    all(_plain_int(x) for x in e)
            if body.get("name") == "SeasonSearch":
                return set(body) == {"name", "seriesId", "seasonNumber"} and _plain_int(body["seriesId"]) and \
                    _plain_int(body["seasonNumber"])
        return False

    # set by restore_monitor alone (1.2.6, approved by the owner on 2026-12-27): {"titles": ids, "seasons": {series id:
    # season numbers}}, what the Applies' own lists say this restore may monitor again. Each is taken by its one send
    monitor_again = None

    def _monitor_again_write(self, method, path, body):
        """Restore: monitoring back on for what an Apply unmonitored, on a Managed library. Exactly PUT /movie/editor
        {movieIds, monitored: true} or /series/editor {seriesIds, monitored: true} with 1 to 200 bound ids, or one bound
        series' own record as Sonarr has it now (read here) with only bound seasons going from off to on"""
        m = self.monitor_again
        if not isinstance(m, dict) or self.protect or self.safe_actions or method != "PUT" or not isinstance(body, dict):
            return False
        path_, key = {"radarr": ("/movie/editor", "movieIds"), "sonarr": ("/series/editor", "seriesIds")}.get(
            self.app, (None, None))
        if path_ and path == path_:
            ids = body.get(key)
            if set(body) != {key, "monitored"} or body["monitored"] is not True or not _mw_ids(ids) or \
                    len(set(ids)) != len(ids) or not set(ids) <= set(m.get("titles") or ()):
                return False
            m["titles"] = set(m["titles"]) - set(ids)
            return True
        hit = re.match(r"^/series/(\d+)\Z", path) if self.app == "sonarr" else None
        may = (m.get("seasons") or {}).get(int(hit.group(1))) if hit else None
        if not may or body.get("id") != int(hit.group(1)):
            return False
        try:
            cur = self.get(path)
        except Exception:                           # noqa: BLE001  not read: refused
            return False
        rows, was = body.get("seasons"), cur.get("seasons") if isinstance(cur, dict) else None
        if not all(isinstance(x, list) and all(isinstance(s, dict) for s in x) for x in (rows, was)) or \
                len(rows) != len(was):
            return False
        turned = [b.get("seasonNumber") for a, b in zip(was, rows) if a != b]
        want = [dict(a, monitored=True) if a.get("seasonNumber") in turned else a for a in was]
        if not turned or not set(turned) <= set(may) or not _json_eq(rows, want) or \
                any(a.get("monitored") is not False for a in was if a.get("seasonNumber") in turned) or \
                not _json_eq({k: v for k, v in body.items() if k not in ("seasons", "statistics")},
                             {k: v for k, v in cur.items() if k not in ("seasons", "statistics")}):
            return False
        m["seasons"] = {k: v for k, v in m["seasons"].items() if k != int(hit.group(1))}
        return True

    pack_grab = None           # set by sweep_pack_grab alone, right before the send: the one {"guid", "indexerId"}

    def _pack_grab_write(self, method, path, body):
        """the sweep's pack-first grab (sweep.skip_file_only, 1.0.10): exactly POST /release {guid, indexerId}, the
        one body sweep_pack_grab bound, on a Sonarr library that isn't protected and outside the page's commands.
        Nothing else may be sent while it is bound."""
        pg = self.pack_grab
        return bool(isinstance(pg, dict) and method == "POST" and path == "/release" and not self.protect and
                    not self.safe_actions and self.app == "sonarr" and isinstance(body, dict) and
                    set(body) == {"guid", "indexerId"} and body == pg and _plain_int(body["indexerId"]) and
                    isinstance(body["guid"], str) and 0 < len(body["guid"]) <= SAFE_GUID_MAX)

    def _safe_write(self, method, path, body):
        """the page's safe commands (protect mode included): a search or refresh of one
        title, and a grab of one release the arr's own Interactive Search just returned. Nothing else."""
        if not self.safe_actions or method != "POST" or not isinstance(body, dict):
            return False
        if path == "/command":
            shape = SAFE_COMMAND_SHAPES.get(self.app, {}).get(body.get("name"))
            return shape is not None and set(body) == {"name"} | set(shape) and all(
                (isinstance(body[k], list) and len(body[k]) == 1 and _plain_int(body[k][0])) if t == "ids" else
                _plain_int(body[k]) for k, t in shape.items())
        if path == "/release":
            # only the one release cmd_act was given (release_grab), never another
            return set(body) == {"guid", "indexerId"} and _plain_int(body["indexerId"]) and \
                isinstance(body["guid"], str) and 0 < len(body["guid"]) <= SAFE_GUID_MAX and \
                self.release_grab is not None and body == self.release_grab
        return False

    # set by bind_file_search alone (Replace file…, Replace corrupt file…): {"file": the one file's id, "body": the
    # EpisodeSearch of exactly the episodes Sonarr named for that file before its delete}. Taken by the one send
    file_search = None

    def _file_search_write(self, method, path, body):
        """the search after Replace file… of a file that holds several episodes (1.1.3, approved by the owner on
        2026-12-22): exactly the one bound EpisodeSearch, 2 to FILE_SEARCH_MAX episode ids and none twice, once, and
        only after this client sent that file's own delete. Every other EpisodeSearch stays one id (_safe_write)."""
        fs = self.file_search
        if not self.safe_actions or self.app != "sonarr" or not isinstance(fs, dict) or method != "POST" or \
                path != "/command" or not isinstance(body, dict) or set(body) != {"name", "episodeIds"}:
            return False
        ids = body["episodeIds"]
        if body["name"] != "EpisodeSearch" or not isinstance(ids, list) or not 2 <= len(ids) <= FILE_SEARCH_MAX or \
                not all(_plain_int(x) and x > 0 for x in ids) or len(set(ids)) != len(ids) or body != fs.get("body"):
            return False
        if not _plain_int(fs.get("file")) or self.file_deleted != f"/episodefile/{fs['file']}":
            return False
        self.file_search = None
        return True

    file_deleted = None        # set by _note_deleted alone: the "/episodefile/7" whose delete the arr just answered

    release_grab = None        # set by cmd_act alone: the one {"guid", "indexerId"} a Grab may post to /release
    queue_remove = None        # set by cmd_act alone: the one "/queue/<id>?..." path a confirmed Remove… may delete
    queue_keep = None          # set by cmd_act alone: the one QUEUE_KEEP_RX path a confirmed "keep the torrent" sends

    def _queue_keep_ok(self, method, path, body):
        """Remove from the queue, keep the torrent and its files: exactly the bound path, its one fixed shape
        (removeFromClient=false, blocklist=false), no body, and the record read again here as a torrent; never Usenet,
        never a record that can't be read"""
        if method != "DELETE" or body is not None or not self.queue_keep or path != self.queue_keep:
            return False
        m = QUEUE_KEEP_RX.match(path)
        if not m:
            return False
        try:
            proto = (queue_record(self, int(m.group(1))) or {}).get("protocol")
        except Exception:                           # noqa: BLE001
            return False
        return proto == "torrent"
    # set by queue-clean, queue-review and cmd_act alone, right before the send: the one "/queue/<id>?removeFromClient=
    # false&...&changeCategory=true" path that moves a kept torrent to its post-import category (with_change_category)
    queue_move_category = None

    def _move_category_ok(self, method, path):
        """the post-import category move: exactly the bound path, its fixed shape, a torrent (read now); never Usenet"""
        if method != "DELETE" or not self.queue_move_category or path != self.queue_move_category:
            return False
        m = QUEUE_MOVE_CATEGORY_RX.match(path)
        if not m:
            return False
        try:
            proto = (queue_record(self, int(m.group(1))) or {}).get("protocol")
        except Exception:                           # noqa: BLE001
            return False
        return proto == "torrent"
    # set by undo-search-run alone (Undo this search run…, 1.1.2, the owner's approval of 2026-12-21): {} for the whole
    # run (every write refused), then right before each send {"path", "downloadId"}: the one queued download it
    # re-checked. Never bound by anything else, never with queue_remove or queue_keep
    search_undo = None

    def _search_undo_ok(self, method, path, body):
        """Undo this search run…: exactly the bound path, SEARCH_UNDO_PATH_RX's one shape (never blocklisted, no new
        search, no category move), no body, and the record read again here: still in the queue under the bound
        download id, not finished (download_finished), and a torrent when it leaves the client (never Usenet, never a
        record that can't be read)"""
        su = self.search_undo
        if method != "DELETE" or body is not None or not isinstance(su, dict) or not su.get("path") or \
                path != su.get("path") or not su.get("downloadId"):
            return False
        m = SEARCH_UNDO_PATH_RX.match(path)
        if not m:
            return False
        try:
            rec = queue_record(self, int(m.group(1))) or {}
        except Exception:                           # noqa: BLE001
            return False
        if str(rec.get("downloadId") or "").lower() != str(su["downloadId"]).lower() or download_finished(rec):
            return False
        return m.group(2) == "false" or rec.get("protocol") == "torrent"

    monitor_target = None      # set by cmd_act / ls-delete alone: the one "/movie|series/<id>" a (un)monitor may PUT
    queue_grab = None         # set by cmd_act alone: the one "/queue/grab/<id>" a Grab now may post (a delayed item)

    def _grab_write(self, method, path, body):
        """queue Grab now: one delayed or pending item cmd_act checked, nothing else"""
        return bool(self.safe_actions and method == "POST" and body in (None, {}) and self.queue_grab and
                    path == self.queue_grab and re.match(r"^/queue/grab/\d+\Z", path))

    delete_file = None         # set by cmd_act alone: the one file path ("/moviefile/12") a confirmed delete may remove
    history_failed = None      # set by cmd_act alone: the one "/history/failed/<id>" (a torrent grab) Delete the file
                               # + blocklist may mark failed

    unblock = None             # set by cmd_act alone: the one "/blocklist/<id>" an Unblock may delete
    rename_cmd = None          # set by cmd_act alone (rename_ok libraries only): the one RenameFiles body it previewed
    rename_ok = False          # set by connect / cmd_act from model.rename_ok: a library whose files may be renamed

    def _rename_cmd_ok(self, body):
        """one title's RenameFiles, exactly the body cmd_act built from the arr's own rename preview, on a library
        whose files may be renamed (rename_ok, checked again here)"""
        if not self.rename_ok or not isinstance(body, dict) or not self.rename_cmd or body != self.rename_cmd:
            return False
        idk = "movieId" if self.app == "radarr" else "seriesId" if self.app == "sonarr" else None
        files = body.get("files")
        return bool(idk) and set(body) == {"name", idk, "files"} and body["name"] == "RenameFiles" and \
            _plain_int(body[idk]) and isinstance(files, list) and 0 < len(files) <= SAFE_RENAME_MAX and \
            all(_plain_int(x) for x in files) and len(set(files)) == len(files)

    add_title = None           # set by act_add_title alone: the one body an Add to Radarr/Sonarr… may POST
    force_import = None        # set by act_force_import alone: the one ManualImport body a Force import… may POST

    def _force_import_ok(self, body):
        """Force import…: exactly the ManualImport body act_force_import built (copy mode: never a move or a delete of
        the download), on a library that is not protected"""
        return bool(not self.protect and self.force_import is not None and body == self.force_import and
                    force_import_body_ok(self.app, body))

    def _add_title_write(self, method, path, body):
        """Add to Radarr/Sonarr…: POST /movie or /series with exactly the body act_add_title built (ADD_TITLE_FIELDS,
        no search), on a library that is not protected"""
        return bool(method == "POST" and not self.protect and self.add_title is not None and body == self.add_title
                    and path == ADD_TITLE_PATH.get(self.app) and add_title_body_ok(self.app, body))

    def _confirmed_write(self, method, path, body):
        """the page's confirmed commands: monitor or unmonitor one title (or season), remove one queued download
        (a Usenet one never from its client, never blocklisted), delete the one file cmd_act named, remove the one
        blocklist entry cmd_act checked, rename the files of one title that cmd_act previewed, add the one untracked
        folder act_add_title checked"""
        if not self.safe_actions:
            return False
        if method == "POST" and path in ("/movie", "/series"):
            return self._add_title_write(method, path, body)
        if method == "POST" and path == "/command":
            return self._rename_cmd_ok(body) or self._force_import_ok(body)
        if method == "POST" and path.startswith("/history/failed/"):
            # the one grab cmd_act found for the file it deletes (a torrent, never Usenet), with no body
            return bool(self.history_failed and path == self.history_failed and body in (None, {}) and
                        re.match(r"^/history/failed/\d+\Z", path))
        if method == "DELETE":
            if self.delete_file and path == self.delete_file:
                return True
            if self.unblock and path == self.unblock and re.match(r"^/blocklist/\d+\Z", path):
                return True
            if self.queue_keep:
                # bound: only its own gate, never the Remove… regex below (queue_remove is never bound with it)
                return self._queue_keep_ok(method, path, body)
            m = re.match(r"^/queue/(\d+)\?removeFromClient=(true|false)&blocklist=(true|false)"
                         r"&skipRedownload=false&changeCategory=false\Z", path)
            # only the one queued download cmd_act checked for this title (queue_remove), never another
            if not m or not self.queue_remove or path != self.queue_remove:
                return False
            if m.group(2) == "false" and m.group(3) == "false":
                return True                          # the arr forgets it; the download client keeps everything
            try:
                proto = (queue_record(self, int(m.group(1))) or {}).get("protocol")
            except Exception:
                return False
            return proto == "torrent"                # a Usenet download's files and blocklist stay out of reach
        if method == "PUT" and isinstance(body, dict):
            m = re.match(r"^/(movie|series)/(\d+)\Z", path)
            if not m or body.get("id") != int(m.group(2)) or (m.group(1) == "movie") != (self.app == "radarr") or \
                    not self.monitor_target or path != self.monitor_target:
                return False                         # only the one title cmd_act (or ls-delete) checked
            if not all(isinstance(s_, dict) and isinstance(s_.get("monitored"), bool)
                       for s_ in body.get("seasons") or []):
                return False                         # a season's flag stays a true/false
            try:
                cur = self.get(path) or {}
            except Exception:
                return False
            # only "monitored" (and a season's "monitored") may differ from what the arr has now
            norm = lambda x: {k: ([{kk: vv for kk, vv in s_.items() if kk != "monitored"} for s_ in v]  # noqa: E731
                                  if k == "seasons" and isinstance(v, list) else v)
                              for k, v in x.items() if k not in ("monitored", "statistics")}
            if not (isinstance(body.get("monitored"), bool) and
                    json.dumps(norm(cur), sort_keys=True) == json.dumps(norm(body), sort_keys=True)):
                return False
            # one change: the title's own flag, or one season's flag (never several seasons, never both)
            def flags(x):
                return {s_.get("seasonNumber"): s_.get("monitored") for s_ in x.get("seasons") or []
                        if isinstance(s_, dict)}
            was, now_ = flags(cur), flags(body)
            seasons = [k for k in set(was) | set(now_) if was.get(k) != now_.get(k)]
            if body.get("monitored") != cur.get("monitored"):
                return not seasons
            return len(seasons) <= 1
        return False

    replace_corrupt = None     # set by act_replace_corrupt alone: {"delete": "/moviefile/7", "search": body, "step": 0}

    def _replace_corrupt_write(self, method, path, body):
        """Replace corrupt file: the one file act_replace_corrupt checked against integrity-scan's finding (DELETE
        /moviefile/<id> or /episodefile/<id>, no body), then the one search for its movie, its episodes or its season
        (the body it built), in that order, each once. Nothing else."""
        rc = self.replace_corrupt
        if not self.safe_actions or self.protect or not isinstance(rc, dict):
            return False
        if rc.get("step") == 0 and method == "DELETE" and body is None and path == rc.get("delete") and \
                re.match(r"^/(moviefile|episodefile)/\d+\Z", path) and \
                (path.startswith("/moviefile/") == (self.app == "radarr")):
            rc["step"] = 1
            return True
        if rc.get("step") == 1 and method == "POST" and path == "/command" and isinstance(body, dict) and \
                body == rc.get("search") and (self._safe_write(method, path, body) or
                                              self._file_search_write(method, path, body)):
            rc["step"] = 2
            return True
        return False

    fix_writes = ()            # set by act_fix alone: the exact writes one Apps fix button may send (see FIX_*)

    def _fix_write(self, method, path, body):
        """the Apps page's fix buttons (protect mode included): one named field of one
        record the app has now (read again here, every other field compared equal), one test or sync with a fixed
        body, one switch of one Prowlarr app (appfield), or the one indexer delete act_fix checked (no definition, enabled or not). Nothing else."""
        if not self.safe_actions:
            return False
        for sp in self.fix_writes or ():
            if not isinstance(sp, dict) or sp.get("method") != method or sp.get("path") != path:
                continue
            try:
                kind = sp.get("kind")
                if kind == "post":
                    if _json_eq(body, sp.get("body")):
                        return True
                elif kind == "test":
                    if method == "POST" and isinstance(body, dict) and _json_eq(self.get(sp["read"]), body):
                        return True
                elif kind == "proxytest":
                    # Prowlarr's own test of an indexer proxy (it saves nothing): the proxy as Prowlarr has it now
                    # with only the one field set to the value being tried
                    if method == "POST" and isinstance(body, dict) and \
                            fix_only_field(self.get(sp["read"]), body, sp["field"], sp["value"]):
                        return True
                elif kind == "field":
                    m = re.search(r"/(\d+)\Z", path)
                    if method == "PUT" and m and isinstance(body, dict) and body.get("id") == int(m.group(1)) and \
                            fix_only_field(self.get(sp["read"]), body, sp["field"], sp["value"]):
                        return True
                elif kind == "appfield":
                    # one app in Prowlarr, one switch: the path has no query, so never a forced save, and never /bulk
                    m = re.match(r"^/applications/(\d+)\Z", path)
                    if method == "PUT" and m and self.app == "prowlarr" and isinstance(body, dict) and \
                            body.get("id") == int(m.group(1)) and isinstance(sp["value"], bool):
                        cur = self.get(path)
                        if not prowlarr_app_refusal(cur) and \
                                fix_only_field(cur, body, "fields." + PROWLARR_APP_REJECT_FIELD, sp["value"]):
                            return True
                elif kind == "delete":
                    if method == "DELETE" and body is None and self.app == "prowlarr" and \
                            re.match(r"^/indexer/\d+\Z", path) and callable(sp.get("check")) and sp["check"](self):
                        return True
            except Exception:                       # noqa: BLE001  a read that fails: refused
                return False
        return False

    ls_delete_paths = None     # set by ls-delete alone: the exact DELETE paths one confirmed Leaving Soon delete sends

    def _ls_delete_write(self, method, path, body):
        """Leaving Soon's delete after the grace period: only a path ls-delete checked for
        this title just now, each at most once, in the one shape per app: Radarr's movie with its files, Sonarr's
        series with its files, or one episode file of a season that matched (per_season). Nothing else."""
        if not self.safe_actions or method != "DELETE" or body is not None or not self.ls_delete_paths or \
                path not in self.ls_delete_paths:
            return False
        rx = LS_DELETE_SHAPES.get(self.app) or ()
        if not any(r.match(path) for r in rx):
            return False
        self.ls_delete_paths.discard(path)
        return True

    indexer_retest = None      # set by bind_indexer_retest alone: the one indexer test this client may send

    def _indexer_retest_write(self, method, path, body):
        """indexer-retest (1.2.2): Radarr's or Sonarr's own Test All Indexers with no body, once, for the one library bound
        (bind_indexer_retest: one the upgrade search searches). Used up by the first call that fits, sent or not"""
        t = self.indexer_retest
        if not (method == "POST" and path == "/indexer/testall" and body is None and self.app in ("radarr", "sonarr") and
                not self.safe_actions and isinstance(t, dict) and t.get("library") == self.name and
                (not self.protect or t.get("read_only_ticked") is True)):
            return False
        self.indexer_retest = {}
        return True

    early_fake = None          # set by early_fake_send alone: {"delete": "/episodefile/7", "failed": "/history/failed/9", "step": 0}

    def _early_fake_write(self, method, path, body):
        """1.3.0: one fake episode's file, then its grab's failed mark: the two paths early_fake_send checked, no body, each
        once, in that order. Used up by the first call that fits, sent or not"""
        t = self.early_fake
        if not self.safe_actions or self.protect or self.app != "sonarr" or not isinstance(t, dict) or body is not None:
            return False
        if t.get("step") == 0 and method == "DELETE" and path == t.get("delete") and re.match(r"^/episodefile/[1-9]\d*\Z", path):
            t["step"] = 1
            return True
        if t.get("step") == 1 and method == "POST" and path == t.get("failed") and re.match(r"^/history/failed/[1-9]\d*\Z", path):
            t["step"] = 2
            return True
        return False

    lidarr_edition = None      # set by act_lidarr_edition alone: {"album": 7, "from": 1, "to": 2, "import": body, "step": 0}

    def _lidarr_edition_write(self, method, path, body):
        """1.3.0 (opt-1019): Lidarr alone, though it is always Read only here. One album with another edition monitored and nothing
        else changed (the album is read again right here), then the one import act_lidarr_edition built, each once, in that
        order. Used up by the first call that fits, sent or not"""
        t = self.lidarr_edition
        if not self.safe_actions or self.app != "lidarr" or not isinstance(t, dict) or not isinstance(body, dict):
            return False
        if t.get("step") == 0 and method == "PUT" and _plain_int(t.get("album")) and path == f"/album/{t['album']}":
            t["step"] = 1
            try:
                return lidarr_edition_only(self.get(path), body, t["album"], t["from"], t["to"])
            except Exception:                       # noqa: BLE001  a read that fails: refused
                return False
        if t.get("step") == 1 and method == "POST" and path == "/command" and body == t.get("import") and \
                lidarr_import_body_ok(body, t["album"], t["to"]):
            t["step"] = 2
            return True
        return False

    legacy_group = None        # set by legacy-relabel alone: {"item": title id, "files": {file id: (group now, new group)}}

    def _legacy_group_write(self, method, path, body):
        """1.3.0: one title's files only: a file's own record with just its release group changed, from and to the groups
        bound, or the rename of bound files. An empty pair: that file may be renamed, not labeled"""
        t = self.legacy_group
        if self.protect or self.safe_actions or not isinstance(t, dict) or not isinstance(body, dict):
            return False
        files = t.get("files") or {}
        if method == "POST" and path == "/command":
            ids = body.get("files")
            key = "movieId" if self.app == "radarr" else "seriesId"
            return set(body) == {"name", key, "files"} and body["name"] == "RenameFiles" and body[key] == t.get("item") and \
                _plain_int(body[key]) and _mw_ids(ids) and len(set(ids)) == len(ids) and set(ids) <= set(files)
        m = re.match(rf"^/{'moviefile' if self.app == 'radarr' else 'episodefile'}/([1-9]\d*)\Z", path)
        pair = files.get(int(m.group(1))) if m and method == "PUT" else None
        if not pair or body.get("releaseGroup") != pair[1]:
            return False
        cur = self.get(path)
        return isinstance(cur, dict) and str(cur.get("releaseGroup") or "") == pair[0] and \
            all(json.dumps(cur.get(k), sort_keys=True) == json.dumps(body.get(k), sort_keys=True)
                for k in (set(cur) | set(body)) - {"releaseGroup"})

    left_failed = None         # set by left_send alone: {"path": "/history/failed/9"}, the grab of a torrent left behind

    def _left_failed_write(self, method, path, body):
        """1.3.0: the failed mark of one torrent queue cleaning had left behind and just deleted: the one path left_send bound, no
        body, once. Used up by the first call that fits, sent or not"""
        t = self.left_failed
        if not self.safe_actions or self.protect or self.app not in ("radarr", "sonarr") or not isinstance(t, dict) or \
                method != "POST" or body is not None or path != t.get("path") or not re.match(r"^/history/failed/[1-9]\d*\Z", path):
            return False
        self.left_failed = {}
        return True

    def _req(self, method, path, body=None, drop=()):
        if method != "GET":
            report_only_gate(f"{method} {path} on {self.name}")
            if left_out(body):
                die(f"BLOCKED: {method} {path} on {self.name}: the record was read without {left_out(body)}, and sending it back "
                    "would wipe that in the app. Nothing was sent")
        if method != "GET" and self.legacy_group is not None and not self._legacy_group_write(method, path, body):
            die(f"BLOCKED: {method} {path} on {self.name}: while legacy files get their real group, only the group and the "
                "name of the files in its list may change")
        left = method != "GET" and self.left_failed is not None and self._left_failed_write(method, path, body)
        if method != "GET" and self.left_failed is not None and not left:
            die(f"BLOCKED: {method} {path} on {self.name}: while a torrent that was left behind is bound, only its release's "
                "failed mark may be sent")
        fake = method != "GET" and self.early_fake is not None and self._early_fake_write(method, path, body)
        if method != "GET" and self.early_fake is not None and not fake:
            die(f"BLOCKED: {method} {path} on {self.name}: while a fake episode's removal is bound, only that one file and its "
                "release's failed mark may be sent")
        edition = method != "GET" and self.lidarr_edition is not None and self._lidarr_edition_write(method, path, body)
        if method != "GET" and self.lidarr_edition is not None and not edition:
            die(f"BLOCKED: {method} {path} on {self.name}: while an album's edition is bound, only that one edition and the import "
                "of its download may be sent")
        retest = method != "GET" and self.indexer_retest is not None and self._indexer_retest_write(method, path, body)
        if method != "GET" and self.indexer_retest is not None and not retest:
            die(f"BLOCKED: {method} {path} on {self.name}: while the indexer test is bound, only that one test may be sent")
        again = method != "GET" and self.monitor_again is not None and self._monitor_again_write(method, path, body)
        if method != "GET" and self.monitor_again is not None and not again:
            die(f"BLOCKED: {method} {path} on {self.name}: while a restore turns monitoring on again, only the titles and "
                "seasons in the Apply's own list may be sent, each once")
        if method != "GET" and self.pack_grab is not None and not self._pack_grab_write(method, path, body):
            die(f"BLOCKED: {method} {path} on {self.name}: while the sweep's pack grab is bound, only that one season "
                "pack may be sent")
        if method != "GET" and self.search_undo is not None and not self._search_undo_ok(method, path, body):
            die(f"BLOCKED: {method} {path} on {self.name}: while Undo this search run is bound, only the one queued "
                "download it re-checked may be removed")
        if method != "GET" and "changeCategory=true" in str(path) and not self._move_category_ok(method, path):
            die(f"BLOCKED: {method} {path} on {self.name}: a category move is only the one kept torrent bound for it")
        if method != "GET" and urllib.parse.urlparse(path).path in QUALITY_EDITOR_PATHS:
            why = quality_editor_refusal(self.app, method, path, body)
            if why:                         # the file editor: quality only, one exact shape (repair-quality)
                die(f"BLOCKED: {method} {path} on {self.name}: {why}")
        if method != "GET" and self.safe_actions and not (fake or edition or left or self._move_category_ok(method, path) or
                                                          self._safe_write(method, path, body) or
                                                          self._grab_write(method, path, body) or
                                                          self._confirmed_write(method, path, body) or
                                                          self._fix_write(method, path, body) or
                                                          self._ls_delete_write(method, path, body) or
                                                          self._replace_corrupt_write(method, path, body) or
                                                          self._file_search_write(method, path, body)):
            die(f"BLOCKED: {method} {path} on {self.name}: not one of the page's safe commands")
        if method != "GET" and self.protect and not self.safe_actions and not self._rename_write(method, path, body) \
                and not self._sweep_search_write(method, path, body) and not retest:
            die(f"BLOCKED: {method} {path} on protected instance {self.name} (no code path may write here)")
        if method != "GET" and not self.protect and not self.safe_actions and not retest and not again and \
                not managed_write_ok(self.app, method, path, body):
            die(f"BLOCKED: {method} {path} on {self.name}: not one of the writes this tool makes to a Managed library")
        if method != "GET" and self.write_block:
            die(f"BLOCKED: {method} {path} on {self.name}: {self.write_block}")
        if method != "GET" and urllib.parse.urlparse(path).path in self.blocked_paths:
            die(f"BLOCKED: {method} {path} on {self.name}: {self.blocked_paths[urllib.parse.urlparse(path).path]}")
        data = json.dumps(body).encode() if body is not None else None
        if method == "GET":
            return self._send(method, path, data, drop) if drop else self._send(method, path, data)
        if not self.journal:
            out = self._send(method, path, data)
            self._note_deleted(method, path)
            return out
        # journal before sending: a PUT the arr applied whose response then timed out still leaves a line
        self.journal.write(self.name, method, path, body, phase="attempt")
        try:
            out = self._send(method, path, data)
        except RuntimeError as e:          # the arr answered with an error (_send turns HTTP errors into this)
            # a gateway's 502/503/504, or a cut answer, may come after the arr applied it: "unknown", so Undo counts it
            self.journal.write(self.name, method, path, None, phase=write_outcome(e), error=str(e)[:300])
            raise
        except BaseException as e:         # no answer (timeout, reset, stop): it may or may not have been applied
            self.journal.write(self.name, method, path, None, phase="unknown",
                               error=f"{type(e).__name__}: {e}"[:300])
            raise
        self.journal.write(self.name, method, path, None, phase="ok")
        self._note_deleted(method, path)
        return out

    def _note_deleted(self, method, path):
        """the arr answered this file's delete: only now may its bound search follow (_file_search_write)"""
        if method == "DELETE" and re.match(r"^/episodefile/\d+\Z", path):
            self.file_deleted = path

    def _send(self, method, path, data, drop=()):
        for attempt, wait in enumerate(self.retry_waits + [None]):
            req = urllib.request.Request(self.base + path, data=data, method=method,
                                         headers={"X-Api-Key": self.key, "Content-Type": "application/json"})
            try:
                with (self.opener or _OPENER).open(req, timeout=self.timeout) as r:
                    raw = r.read()
                    if method != "GET":
                        return write_answer(method, path, raw, answer_type(r), json_only=True,
                                            final_url=r.geturl() if hasattr(r, "geturl") else "")
                    try:
                        return (slim_loads(raw, drop) if drop else json.loads(raw)) if raw else None
                    except ValueError:
                        raise BadAnswer(not_json_hint(method, path, raw, r.geturl())) from None
            except urllib.error.HTTPError as e:
                if not (e.code in (502, 503, 504) and method == "GET" and wait is not None):
                    raw = e.read(1 << 20)
                    body = raw[:400].decode(errors='replace')
                    hint = host_refused_hint(e.code, body, self.base)
                    if hint:
                        pass
                    elif e.code in (401, 403):
                        hint = " (wrong API key, or a proxy in front wants its own login)"
                    elif 300 <= e.code < 400:
                        hint = f" ({e.msg})"                # a refused redirect: say why
                    err = RuntimeError(f"{method} {path}: HTTP {e.code}{hint} "
                                       f"{app_words(raw[:20000].decode(errors='replace'))[:400]}")
                    err.answer = raw                    # the whole answer, for "Test all indexers"; never printed
                    raise err
                why = f"HTTP {e.code}"
            except (urllib.error.URLError, ConnectionError, TimeoutError, OSError) as e:
                reason = getattr(e, "reason", e)
                refused = isinstance(reason, ConnectionRefusedError) or isinstance(e, ConnectionRefusedError)
                if wait is None or not (refused or method == "GET"):
                    raise
                why = "connection refused" if refused else type(reason).__name__
            except UrlLoginError as e:                  # never tried again: the address stays as it is
                raise ConnectionError(f"{method} {path}: {e}") from None
            except http.client.HTTPException as e:
                # a cut-short or garbled answer (IncompleteRead, BadStatusLine): no answer, like a reset. Raised as
                # a ConnectionError so every caller that handles "no answer" handles it, and a write is journaled
                # "unknown" (it may or may not have been applied)
                if wait is None or method != "GET":
                    raise ConnectionError(f"{method} {path}: {type(e).__name__}: {app_words(e)[:200]}") from e
                why = type(e).__name__
            print(f"  {now():%m-%d %H:%M} {self.base} {why}; retry {attempt + 1} in {wait}s", flush=True)
            self._wait(wait, f"{method} {path}: {why}")

    def _wait(self, secs, what):
        """sleep between retries in short steps, giving up at once if the sweep's stop file appears"""
        left = secs
        while left > 0:
            if self.stop_path and os.path.exists(self.stop_path):
                raise StopRequested(f"{what}; stop requested during the retry wait")
            step = min(5, left)
            self._sleep(step)
            left -= step

    def get(self, p): return self._req("GET", p)

    def get_slim(self, p, drop):
        """get, without the fields drop names (at any depth), taken out while the answer is read: a whole library's list never
        stands in memory in full. Only to look at: no write takes such a record (left_out)"""
        return self._req("GET", p, drop=drop)

    def post(self, p, b): return self._req("POST", p, b)
    def put(self, p, b): return self._req("PUT", p, b)
    def delete(self, p): return self._req("DELETE", p)


# a request that got no answer (a time-out, a reset, a name that doesn't resolve): a write may have been applied all the
# same. Never a plain OSError, which is this machine's own (a full disk)
NO_ANSWER_ERRORS = (urllib.error.URLError, http.client.HTTPException, ConnectionError, TimeoutError, socket.timeout)


class Journal:
    def __init__(self, path):
        self.path = path
        os.makedirs(os.path.dirname(path), exist_ok=True)

    def write(self, inst, method, path, body, old=None, **extra):
        """extra: phase ("attempt" before a request is sent, then "ok", "error" or "unknown") and error text. The error
        text may quote an app's response body, so it is redacted here for every journal."""
        if isinstance(extra.get("error"), str):
            extra["error"] = redact(extra["error"])
        new = not os.path.exists(self.path)
        line = json.dumps(dict({"at": now().isoformat(), "instance": inst, "method": method, "path": path,
                                "body": body, "old": old}, **extra), default=str) + "\n"
        off = append_line(self.path, line)
        if new:                                 # a new file's name is in its folder only once the folder is synced
            fsync_dir(os.path.dirname(self.path))
        # 1.1.0 dual write: the same row in the state database, committed before this returns (so an "attempt" row
        # is in both before the write is sent). Quiet on any database error: the file holds the row
        statedb.record_line(self.path, off, line)


def cut_row(text):
    """1.3.0 (S9-5): is this journal line the start of a row Journal.write made, and nothing else? A crash or a full disk
    cut it there, and append_line put the next row on a line of its own. Only then does the text end before the row does"""
    t = text.rstrip("\r\n")
    if not t.startswith('{"at": "') or t.endswith("}"):
        return False
    try:
        json.loads(t)
        return False
    except json.JSONDecodeError as e:
        err = e
    left = t[err.pos:]
    return not left or err.msg.startswith("Unterminated string") or \
        any(w.startswith(left) for w in ("true", "false", "null", "-", ".")) or \
        bool(err.msg.startswith("Invalid \\u") and re.fullmatch(r"\\?u?[0-9a-fA-F]{0,3}", left))


def undo_journal(path):
    """the rows of a journal an undo reads (every undo uses this one reader). A line cut off by a crash or a full
    disk is left out and said, the last one or one with rows after it; a line damaged any other way stops the undo. A write that was started and has no outcome
    in the journal is named: it may have been applied"""
    try:
        with open(path, errors="replace") as fh:
            lines = [(i, x) for i, x in enumerate(fh, 1) if x.strip()]
    except OSError as e:
        die(f"cannot read the journal {path}: {e}")
    rows, waiting = [], {}
    for i, x in lines:
        cut = False
        try:
            r = json.loads(x)
        except ValueError:
            r, cut = None, cut_row(x)
        if not isinstance(r, dict):
            if i == lines[-1][0] and not x.endswith("\n"):   # every whole row ends in a line break
                print(f"  the journal's last line (line {i}) is cut off: left out")
                break
            if cut:
                m = re.search(r'"instance": "([^"]*)", "method": "([A-Z]+)", "path": "([^"]*)"', x)
                print(f"  the journal's line {i} is cut off" + (f" ({' '.join(m.groups())})" if m else "") +
                      ": left out. If that write was made, this undo doesn't put it back")
                continue
            die(f"cannot read the journal {path}: line {i} is damaged, so nothing was undone")
        rows.append(r)
        k = (r.get("instance"), r.get("method"), r.get("path"))
        if r.get("phase") == "attempt":
            waiting[k] = r
        elif r.get("phase"):
            waiting.pop(k, None)
    for n, method, p in list(waiting)[:20]:
        print(f"  may have been applied: {n} {method} {p} was started and the journal has no outcome for it. Look at "
              "it in its app")
    return rows


JOURNAL_BODY_MAX = 300         # a request body up to this size (as JSON) is journaled whole; a bigger one as a summary


def journal_summary(body, limit=JOURNAL_BODY_MAX):
    """what a journal keeps of a request body: a small one (a command, a changed field) whole; a full record (a
    profile, a format, media management, a bulk edit) as its ids, name and other plain values, with list lengths
    and the names of nested fields, never the whole record. Restore puts records back from the backup snapshot,
    not from the journal, so nothing is lost for it."""
    if body is None:
        return None
    try:
        if len(json.dumps(body, default=str)) <= limit:
            return body
    except (TypeError, ValueError):
        return {"_summary": type(body).__name__}
    if isinstance(body, list):
        return {"_items": len(body)}
    if not isinstance(body, dict):
        return {"_summary": str(body)[:100]}
    out = {k: (v[:200] if isinstance(v, str) else v) for k, v in body.items()
           if v is None or isinstance(v, (str, int, float, bool))}
    lists = {k: len(v) for k, v in body.items() if isinstance(v, list)}
    nested = sorted(k for k, v in body.items() if isinstance(v, dict))
    if lists:
        out["_lists"] = lists
    if nested:
        out["_fields"] = nested
    return out


class SummaryJournal(Journal):
    """apply's, restore's and the sweep's journal: every row as Journal writes it, the body as journal_summary keeps
    it (never a full record). The sweep's never holds a release guid (it can carry an indexer key or a passkey)."""
    target = None              # the sweep's: the target ("library:id:season") its next writes are for (1.1.2: Undo
                               # this search run… ties a release grab, whose body names no title, to its title)

    def write(self, inst, method, path, body, old=None, **extra):
        if self.target and "target" not in extra:
            extra["target"] = self.target
        if isinstance(body, dict) and "guid" in body:
            body = {k: v for k, v in body.items() if k != "guid"}
        super().write(inst, method, path, journal_summary(body), journal_summary(old), **extra)


_GATEWAY_RX = re.compile(r"^(?:GET|PUT|POST|DELETE) \S{1,400}: HTTP (?:%s)\b" % "|".join(
    str(c) for c in sorted(GATEWAY_CODES)))


def gateway_answer(e):
    """a write answered with a gateway's code (GATEWAY_CODES; Client._send's "POST /command: HTTP 504 …"): a proxy or a
    starting app said it, and the arr may have applied the write all the same. Never a gate's refusal (an Abort)"""
    return isinstance(e, RuntimeError) and not isinstance(e, Abort) and bool(_GATEWAY_RX.match(str(e)))


def journaled_write(cli, journal, n, method, path, body, slim=None, old=None, **extra):
    """one write through cli, journaled before and after: an "attempt" row before it is sent, then "ok", "error" (the
    arr refused it, or a gate did: nothing was applied) or "unknown" (no clear answer: it may have been applied). Every row
    carries slim (the fields written) and old (what was there), never the whole record, so undo-labels can use an
    "ok" or "unknown" row. The client's own journal is set aside meanwhile (one set of rows per write). -> the
    arr's answer"""
    if method not in ("PUT", "POST"):
        raise Abort(f"journaled_write: {method} is not a write it makes")
    send = getattr(cli, method.lower())
    keep = getattr(cli, "journal", None)
    journal.write(n, method, path, slim, old, phase="attempt", **extra)
    cli.journal = None
    try:
        out = send(path, body)
    except (RuntimeError, Abort) as e:
        journal.write(n, method, path, slim, old, phase=write_outcome(e), error=str(e)[:300], **extra)
        raise
    except BaseException as e:            # noqa: BLE001  no answer: it may or may not have been applied
        journal.write(n, method, path, slim, old, phase="unknown", error=f"{type(e).__name__}: {e}"[:300], **extra)
        raise
    finally:
        cli.journal = keep
    journal.write(n, method, path, slim, old, phase="ok", **extra)
    return out


def append_line(path, text):
    """add one JSONL row (text, with its line end) to a file and flush it to the disk -> the byte offset it starts at.
    A last line with no line end (a full disk cut that write short) gets one first, so this row stays its own line and
    can be read"""
    data = text.encode("utf-8")
    with open(path, "ab+") as f:
        if f.seek(0, os.SEEK_END):
            f.seek(-1, os.SEEK_END)
            if f.read(1) != b"\n":
                f.write(b"\n")
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
        return f.tell() - len(data)


def fsync_dir(d):
    try:
        fd = os.open(d or ".", os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


