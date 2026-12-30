# Part of arrtool.py: arrtool.py runs this file into its own namespace, in the order its PARTS list gives, so
# every part's names are arrtool's (arrtool.X, mock.patch("arrtool.X")). Not a module of its own: don't import it.
def url_host(h):
    """a host for a URL: an IPv6 address goes in brackets (http://[fd00::10]:7878), anything else as it is"""
    h = str(h).strip()
    return f"[{h}]" if ":" in h and not h.startswith("[") else h


def api_base(url):
    """the configured url with /api/v3 added once: one written with the API path already on it (copied from the arr's
    own API docs) would otherwise ask for /api/v3/api/v3"""
    return re.sub(r"/api/v3\Z", "", str(url).strip().rstrip("/"), flags=re.I) + "/api/v3"


def discover(model):
    """{name: (base_url, key, app_hint)} from config (static) or SSH discovery of appdata config.xml files. With
    model.discover_only (connect's only=) a static config needs just those libraries' keys: a one-library command
    doesn't stop on another library's key"""
    only = getattr(model, "discover_only", None)
    only = only if isinstance(only, (list, tuple, set)) else None
    con = model.c.get("connection", {})
    if con.get("method") == "static":
        out, unset = {}, []
        for n, cfg in model.c["instances"].items():
            if only and n not in only:
                continue
            url, env = cfg.get("url"), cfg.get("api_key_env")
            if not url or not env:
                die(f"static connection: instance {n} needs url and api_key_env")
            key = os.environ.get(env)
            if not key:
                unset.append((n, env))
                continue
            out[n] = (api_base(url), key)
        if unset:                         # name them all: fixing one only to be told about the next wastes a run
            die(missing_keys_words(model, unset))
        return out
    if con.get("method") == "local":
        return _url_overrides(model, local_discovery(con, only))
    if con.get("method") != "ssh-discovery":
        die("config.connection.method must be ssh-discovery, local or static")
    missing = [k for k in ("ssh", "appdata") if not con.get(k)]
    if missing:
        die(f"config.connection: ssh-discovery needs {' and '.join(missing)} (e.g. \"ssh\": \"root@192.168.1.10\", "
            "\"appdata\": \"/mnt/user/appdata\")")
    cmd = (f'for f in $(find {shlex.quote(str(con["appdata"]))} -maxdepth 4 -name config.xml 2>/dev/null); do '
           'k=$(sed -n "s:.*<ApiKey>\\(.*\\)</ApiKey>.*:\\1:p" "$f"); '
           'p=$(sed -n "s:.*<Port>\\(.*\\)</Port>.*:\\1:p" "$f"); '
           'u=$(sed -n "s:.*<UrlBase>\\(.*\\)</UrlBase>.*:\\1:p" "$f"); '
           '[ -n "$k" ] && echo "$f|$p|$k|$u"; done')
    try:
        out = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "--", con["ssh"], cmd],
                             capture_output=True, text=True, check=True, timeout=60).stdout
    except Exception as e:
        die(f"SSH discovery failed ({con['ssh']}): {e}")
    res = {}
    for line in out.splitlines():
        parts = line.split("|")
        if len(parts) < 3:
            continue
        f, p, k = parts[:3]
        ub = (parts[3] if len(parts) > 3 else "").strip().strip("/")
        n = f.replace(con["appdata"].rstrip("/") + "/", "").replace("/config.xml", "").replace("/", "_")
        res[n] = (f"http://{url_host(con['host'])}:{p}" + (f"/{ub}" if ub else "") + "/api/v3", k)
    return _url_overrides(model, res)


def _url_overrides(model, res):
    """local / ssh-discovery build the URL from config.xml's <Port>, which is the port inside the container. When
    Docker maps it to another host port (a second Sonarr on 8995 -> 8989), that URL reaches a different arr. An
    instance's "discovery_url" in the config replaces the discovered address; the key still comes from its config.xml.
    (Not "url": that is the static connection's, and an example config's placeholder url must not start counting.)"""
    out = dict(res)
    for n, cfg in (model.c.get("instances") or {}).items():
        url = (cfg or {}).get("discovery_url")
        if url and n in out:
            if not re.match(r"^https?://[^/\s]+", str(url)):
                die(f"config: instances.{n}.discovery_url must look like http://host:port")
            out[n] = (api_base(url),) + tuple(out[n][1:])
    return out


def _xml_tag(text, tag):
    m = re.search(rf"<{tag}>(.*?)</{tag}>", text, re.S)
    return m.group(1).strip() if m else ""


_LOCAL_NAME_RX = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}\Z")


def _local_config(con, d, rel):
    """(name, (url, key)) for the config.xml in folder d (rel: its path under appdata), or None"""
    try:
        with open(os.path.join(d, "config.xml"), encoding="utf-8", errors="replace") as fh:
            text = fh.read(200000)
    except OSError:
        return None
    k, p, ub = _xml_tag(text, "ApiKey"), _xml_tag(text, "Port"), _xml_tag(text, "UrlBase").strip("/")
    if not k or rel == ".":
        return None
    return rel.replace(os.sep, "_"), (f"http://{url_host(con['host'])}:{p}" + (f"/{ub}" if ub else "") + "/api/v3", k)


def local_discovery(con, only=None):
    """ssh-discovery's search, done on a mounted appdata folder (the container on the server itself): config.xml files
    up to depth 4, same instance names (path relative to appdata, '/' -> '_'), same URLs. Keys stay in memory only.
    only: the libraries a run needs (a page lookup: one). Each is read from <appdata>/<name>/config.xml directly, and
    the whole share (a slow FUSE user share on Unraid) is walked only when one of them isn't there"""
    root = (con.get("appdata") or "").rstrip("/")
    if not root or not os.path.isdir(root):
        die(f"local connection: appdata folder {root or '(not set)'} is missing; mount the host's appdata there")
    if not con.get("host"):
        die("local connection: connection.host (the server's address) is not set")
    if isinstance(only, (list, tuple, set)) and only and \
            all(_LOCAL_NAME_RX.match(str(n)) and ".." not in str(n) for n in only):
        direct = {}
        for n in only:
            got = _local_config(con, os.path.join(root, n), n) if os.path.isfile(
                os.path.join(root, n, "config.xml")) else None
            if not got or got[0] != n:
                break
            direct[n] = got[1]
        else:
            return direct
    res = {}
    for d, dirs, files in os.walk(root):
        rel = os.path.relpath(d, root)
        depth = 0 if rel == "." else rel.count(os.sep) + 1
        if depth >= 3:                       # `find -maxdepth 4`: config.xml at most 3 folders below appdata
            dirs[:] = []
        dirs.sort()
        if "config.xml" not in files:
            continue
        got = _local_config(con, d, rel)
        if got:
            res[got[0]] = got[1]
    return res


def relabel_names(model, n, undo=False):
    """release groups a rename-only library may set: the configured new names, and for undo-labels the old ones too
    (without the old ones, undo of relabel-groups on such a library was refused)"""
    mp = model.relabel_map(n)
    return set(mp.values()) | (set(mp) if undo else set())


def lib_filter(model, a):
    """--exclude NAME and --app radarr|sonarr: connect() leaves those libraries out. They narrow a run like --only
    but never widen one (a rename's default libraries stay the default). 1.3.0: a name in --only or --exclude that is no
    library stops the run here, before a library is read (a misspelled --exclude was ignored, so that library was worked
    on). Local and SSH discovery also know the ones they find that the config doesn't list, Lidarr among them"""
    ex = set(getattr(a, "exclude", None) or ())
    named = [(k, n) for k in ("only", "exclude") for n in getattr(a, k, None) or ()]
    known = [n for n, c in (model.c.get("instances") or {}).items() if isinstance(c, dict)]      # "_archive-…" is one too, a note isn't
    if any(n not in known for _, n in named) and \
            (model.c.get("connection") or {}).get("method") in ("local", "ssh-discovery"):
        known += [n for n in discover(model) if n not in known]
    for k in ("only", "exclude"):
        wrong = list(dict.fromkeys(n for f, n in named if f == k and n not in known))
        if wrong:
            die(f"--{k}: there is no library called {', '.join(wrong)}. " +
                (f"The libraries are: {', '.join(sorted(known))}" if known else "The config lists no library yet") +
                ". Nothing was changed")
    both = ex & set(getattr(a, "only", None) or ())
    if both:
        die(f"--only and --exclude both name {', '.join(sorted(both))}")
    model.cli_exclude = ex
    model.cli_app = getattr(a, "app", None)


def lib_skipped(model, n, app=None):
    """True when --exclude names the library or --app asks for the other app (app: the live one, else the config's)"""
    if n in (getattr(model, "cli_exclude", None) or ()):
        return True
    want = getattr(model, "cli_app", None)
    app = app or (model.inst(n) or {}).get("app")
    return bool(want and app and app != want)


class ReadAhead:
    """reads sent before their answer is needed (1.2.9), at most `most` at once, and with `each` at most that many for one
    app (1.3.0). Its threads are daemons: a run that ends, fails or is stopped never waits for an app that is slow to
    answer"""

    def __init__(self, most, each=None):
        self.most, self.jobs, self.running, self.lock = most, collections.deque(), 0, threading.Lock()
        self.each, self.busy = each or most, collections.Counter()

    def submit(self, fn, *args, who=None):
        """who: the app it asks; without one only `most` counts"""
        f = concurrent.futures.Future()
        with self.lock:
            self.jobs.append((f, fn, args, who))
            start = self.running < self.most
            self.running += start
        if start:
            threading.Thread(target=self._work, daemon=True).start()
        return f

    def _work(self):
        who = None
        while True:
            with self.lock:
                self.busy[who] -= who is not None
                # a job whose app has its share waits: a read of that app is under way, and its thread looks again after it
                i = next((i for i, j in enumerate(self.jobs) if self.busy[j[3]] < self.each), None)
                if i is None:
                    self.running -= 1
                    return
                f, fn, args, who = self.jobs[i]
                del self.jobs[i]
                self.busy[who] += who is not None
            try:
                f.set_result(fn(*args))
            except BaseException as e:           # noqa: BLE001  whoever needs the answer gets it
                f.set_exception(e)

    def close(self):
        """nothing more is sent"""
        with self.lock:
            self.jobs.clear()


class _ReadOnce:
    """an arr client whose GETs are each sent once: Why not, run with title-info, asks for the same files again.
    get keeps the answers; everything else is the client's own (its write_block included)"""

    def __init__(self, cli):
        self._cli, self._got, self._early, self._silent = cli, {}, {}, None

    def __getattr__(self, name):
        return getattr(self._cli, name)

    # queue_read gives a long queue more time: the client sends, so it is told
    timeout = property(lambda self: self._cli.timeout, lambda self, secs: setattr(self._cli, "timeout", secs))

    def keep(self, path, value):
        self._got[path] = value

    def forget(self, path):
        self._got.pop(path, None)

    def ahead(self, pool, *paths):
        """send these now, on pool's threads: get() waits for that answer"""
        for p in paths:
            if p not in self._got and p not in self._early:
                self._early[p] = pool.submit(self._ask_early, p, who=id(self))

    def _ask_early(self, path):
        """asked once, with no retry wait; after one read that got no answer, the app isn't asked ahead again"""
        if self._silent:
            raise self._silent
        cli = self._cli
        if getattr(cli, "retry_waits", None):
            cli = copy.copy(cli)
            cli.retry_waits = []
        try:
            return cli.get(path)
        except NO_ANSWER_ERRORS as e:
            self._silent = e
            raise

    def get(self, path):
        if path not in self._got:
            f = self._early.pop(path, None)
            try:
                got = self._cli.get(path) if f is None else f.result()
            except Exception:                    # noqa: BLE001
                if f is None or not getattr(self._cli, "retry_waits", None):
                    raise
                got = self._cli.get(path)        # a background run waits and tries again, as without the early read
            self._got[path] = got
        return self._got[path]

    def get_slim(self, path, drop):
        """Client.get_slim, sent once too. The whole answer, when it was read already, serves as well"""
        if path in self._got or path in self._early:
            return self.get(path)
        key = (path, frozenset(drop))
        if key not in self._got:
            slim = getattr(self._cli, "get_slim", None)
            self._got[key] = slim(path, drop) if slim else self._cli.get(path)
        return self._got[key]


def probe_libraries(model, only, disc, retry_waits):
    """{name: a call that gives its /system/status, or raises}: connect()'s first question to each library. For a page
    someone waits on, side by side; a background run asks one after another"""
    def ask(n):
        return Client(*disc[n], "?", n, True, retry_waits=PROBE_WAITS if retry_waits is None else retry_waits,
                      timeout=INTERACTIVE_PROBE_TIMEOUT if interactive() else 20).get("/system/status")
    names = [n for n in sorted(disc) if not ("prowlarr" in n.lower() or other_arr_app(n) or only and n not in only
                                             or lib_skipped(model, n))]
    if len(names) < 2 or not interactive():
        return {n: functools.partial(ask, n) for n in names}
    pool = ReadAhead(PROBES_AT_ONCE)
    return {n: pool.submit(ask, n).result for n in names}


PROBES_AT_ONCE = 8


def connect(model, only=None, journal=None, need_all_listed=False, undo=False, queue_clean=False):
    """{name: (client, app)} for reachable Radarr/Sonarr. Unlisted instances are protected. model.probe_waits (if
    set): the retry waits of the first call; doctor sets [] so a wrong url fails at once, not after half a minute."""
    probe_waits = getattr(model, "probe_waits", None)
    if probe_waits is None and interactive():
        probe_waits = []                  # a page lookup: a stopped library is skipped at once, not after 30 s
    found, errors = {}, {}
    model.discover_only = only
    try:
        disc = discover(model)
    finally:
        model.discover_only = None
    model.connect_urls = {}
    # never wait on a library this run doesn't use (a page Search: one), one left out by --exclude, or by --app when
    # the config says the other app
    for n, status in probe_libraries(model, only, disc, probe_waits).items():
        base, key = disc[n]
        model.connect_urls[n] = re.sub(r"/api/v\d+\Z", "", without_url_logins(base))      # only ever shown
        try:
            st = status() or {}
        except Exception as e:
            errors[n] = str(e)
            continue
        if not isinstance(st, dict):
            errors[n] = "its /system/status reply is not a JSON object (a proxy or login page?)"
            continue
        app = (st.get("appName") or "").lower()
        if app not in ("radarr", "sonarr"):
            # the wrong app on that port (qBittorrent, a Prowlarr, a proxy): said, never skipped without a word
            errors[n] = (f"answers as {str(st.get('appName'))[:40]}, not Radarr/Sonarr: check its address"
                         if st.get("appName") else "answered, but not as Radarr/Sonarr (a proxy or login page?): "
                                                   "check its address")
            continue
        if (only and n not in only) or lib_skipped(model, n, app):
            continue
        cfg = model.inst(n)
        if cfg and cfg["app"] != app:
            die(f"instance {n!r} has \"app\": \"{cfg['app']}\", but {model.connect_urls[n]} is a "
                f"{app.capitalize()}: set \"app\": \"{app}\" for it in the config (or fix its url)")
        cli = Client(base, key, app, n, model.protected(n), journal,
                     allow_rename=model.protected(n) and model.rename_ok(n),
                     relabel_to=relabel_names(model, n, undo) if model.protected(n) and model.rename_ok(n) else (),
                     allow_queue_delete=queue_clean and model.protected(n) and
                     n in ((model.c.get("queue_clean") or {}).get("protected_libraries") or []))
        # no try here: an error setting the version gate must stop the run, never leave write_block unset
        cli.allow_quality_repair = bool(model.protected(n) and model.rename_ok(n) and
                                        n in quality_repair_libraries(model))
        cli.write_block, cli.blocked_paths = version_gate(model, app, st.get("version"), st)
        cli.version = st.get("version")
        cli.status_ident = status_ident(st)
        cli.rename_ok = bool(model.rename_ok(n))
        found[n] = (cli, app, st.get("version"))
        if not isinstance(getattr(model, "live_versions", None), dict):
            model.live_versions = {}
        model.live_versions[n] = st.get("version")               # Builder.season_pack_types reads it
    if con_method(model) in ("local", "ssh-discovery"):
        # a library whose appdata folder is gone (deleted, or an archived copy seeded before those were skipped):
        # no address or key fixes it, so the cause says the fix (remove it from the config; nothing is removed here)
        for n, c in model.c["instances"].items():
            if (only and n not in only) or lib_skipped(model, n) or n in found:
                continue
            if n not in disc or (_archived_folder(n) and n in errors):
                errors[n] = APPDATA_GONE_WORDS
    if only:
        missing = set(only) - set(found)
        if missing:
            # the real cause (a refused key, the wrong app on that port), not only "not reachable"
            die("not found / not reachable: " + "; ".join(
                n + (f" ({connect_error_words(errors[n], lib_app_name(model, n))})" if n in errors else "") for n in sorted(missing)) +
                (f" (--app {model.cli_app} leaves out the other app)" if getattr(model, "cli_app", None) else ""))
    # a configured library that is down or whose key was rotated must not vanish without a word while drift, doctor
    # and verify report OK for the rest. model.unreachable lets them fail instead.
    model.unreachable = [n for n, c in model.c["instances"].items()
                         if c["mode"] != "protect" and n not in found and (not only or n in only)
                         and not lib_skipped(model, n)]
    # a Read-only library that didn't answer: every library on a fresh install is Read only, so these are said too
    # (doctor, fleet, drift, plan, verify), never dropped as if the config listed nothing
    model.unreachable_ro = [n for n, c in model.c["instances"].items()
                            if c["mode"] == "protect" and n not in found and (not only or n in only)
                            and not lib_skipped(model, n)]
    model.connect_errors = {n: e for n, e in errors.items() if not only or n in only}
    if model.unreachable and (need_all_listed or errors):
        print("  note: configured but not reachable: " +
              ", ".join(n + (f" ({errors[n]})" if n in errors else "") for n in model.unreachable))
    return found


def unread_libraries(model):
    """{a Radarr/Sonarr of the config this run's connect() couldn't read: why}: a report names each, and never says
    "no app has it" while one is missing"""
    errs = getattr(model, "connect_errors", None) or {}
    insts = (getattr(model, "c", None) or {}).get("instances") or {}
    down = [*(getattr(model, "unreachable", None) or []), *(getattr(model, "unreachable_ro", None) or []), *errs]
    return {n: redact(str(errs.get(n) or "not reachable"))[:200] for n in sorted(set(down))
            if isinstance(insts.get(n), dict) and insts[n].get("app") in ("radarr", "sonarr")}


def libs_not_read(model, also=()):
    """the configured libraries a report wanted and couldn't read: connect() got no answer from them (an old copy kept
    for reference never counts), and also: the ones whose own read failed in the report"""
    return sorted({n for n in unread_libraries(model) if not _archived_folder(n)} | set(also))


def need_an_answer(model, clients):
    """a report stops here when no library answered, so its last results stay as they are"""
    down = libs_not_read(model)
    if down and not clients:
        die(f"no library answered ({', '.join(down)}): nothing was checked, the last results are kept")


def last_report(model, fname):
    """a report file as the last run left it, or {} when there is none to read"""
    try:
        with open(state_path(model, fname), encoding="utf-8") as fh:
            old = json.load(fh)
    except (OSError, ValueError):
        return {}
    return old if isinstance(old, dict) else {}


def keep_last(model, old, insts, names, scoped=()):
    """each configured library in names this run has no entry for in insts keeps the one of the last report `old`, with
    the time it was read ("kept_at", never this run's; the audit's snapshot has it as "read_at") and "not_read", so
    "not read" never looks like "nothing found". scoped: the ones a run left out on purpose (audit --merge), which get
    no "not_read". -> the kept entries"""
    was = old.get("instances") if isinstance(old, dict) else None
    kept = {}
    for n in names:
        v = was.get(n) if isinstance(was, dict) else None
        if n in insts or not isinstance(v, dict) or n not in (model.c.get("instances") or {}):
            continue
        if not v.get("read_at") and not v.get("kept_at"):
            v = dict(v, kept_at=str(old.get("at") or ""))
        if n not in scoped:
            v = dict(v, not_read=True)
        insts[n] = kept[n] = v
    return kept


def not_read_words(names, kept=()):
    """the end of a report's last line: which libraries it couldn't read ("" when none)"""
    if not names:
        return ""
    return (f"; {len(names)} librar{'y' if len(names) == 1 else 'ies'} not read ({', '.join(names)})"
            + (": the last results are kept" if kept else ""))


def other_arr_app(name):
    """"lidarr" / "readarr" / "whisparr" when discovery named the instance after one of them, else None"""
    low = str(name).lower()
    return next((a for a in OTHER_ARR_API if a in low), None)


OTHER_NAMING_KEYS = re.compile(r"^(rename\w*|replaceIllegalCharacters|colonReplacementFormat|\w*(Format|Folder))\Z")
OTHER_MM_KEYS = ("recycleBin", "recycleBinCleanupDays", "copyUsingHardlinks", "deleteEmptyFolders", "importExtraFiles",
                 "skipFreeSpaceCheckWhenImporting", "minimumFreeSpaceWhenImporting", "setPermissionsLinux",
                 "autoUnmonitorPreviouslyDownloadedBooks", "autoUnmonitorPreviouslyDownloadedMovies",
                 "autoUnmonitorPreviouslyDownloadedTracks", "fileDate", "rescanAfterRefresh")


# the checks behind each settings block of a Lidarr / Readarr / Whisparr, for the Apps check's "not checked" line
OTHER_READS = {"/config/naming": ("naming", ("naming",)),
               "/config/mediamanagement": ("Media Management settings", ("recycle-bin", "hardlinks"))}


def other_block(cli, path):
    """one settings block; an empty answer is no answer (a block has an id), never "nothing is set" """
    got = cli.get(path)
    if not isinstance(got, dict) or not got:
        raise ValueError("an empty answer")
    return got


def health_row(h):
    """an app's health line as it is kept: its message can quote a whole request, with another app's API key in it"""
    m = h.get("message")
    return {"source": h.get("source"), "type": h.get("type"), "message": app_words(m) if isinstance(m, str) else m}


def other_arr_read(n, app, base, key, make_client=None, missed=None):
    """one Lidarr / Readarr / Whisparr, GETs only (a protected client: it cannot write): version, health, naming and
    media-management settings, and the findings they give. missed (a dict) gets what couldn't be read ({words: checks},
    1.2.10: what the last check found there is then kept, never "solved"). -> fleet's instance record"""
    missed = {} if missed is None else missed
    mk = make_client or (lambda b, k, a, name: Client(b, k, a, name, True, retry_waits=PROBE_WAITS, timeout=30))
    cli = mk(re.sub(r"/api/v\d+$", OTHER_ARR_API[app], base), key, app, n)
    r = {"app": app, "version": None, "protected": True, "read_only": True, "health": [], "findings": [],
         "settings": {}, "ui": link_base(re.sub(r"/api/v\d+$", "", without_url_logins(str(base or ""))))}   # the page's Open links
    try:
        st = cli.get("/system/status") or {}
    except Exception as e:
        r["findings"].append(finding("warn", "unreachable", f"not read: {redact(str(e))[:100]}"))
        missed.update(OTHER_READS.values())
        return r
    got = str(st.get("appName") or "").lower()
    r["version"] = st.get("version")
    if got and got != app:
        r["findings"].append(finding("warn", "app", f"named like {app} but reports {got}: not read further"))
        return r
    r["writes"] = version_gate(None, app, r["version"], st)[0] if app in READ_ONLY_APPS else None
    if is_holyarrs(st):
        r["findings"].append(finding("warn", "holyarrs", HOLYARRS_MSG))
    try:
        r["health"] = [health_row(h) for h in cli.get("/health") or [] if isinstance(h, dict)]
    except Exception as e:
        r["findings"].append(finding("warn", "health", f"cannot read /health: {redact(str(e))[:100]}"))
    try:
        nm = other_block(cli, "/config/naming")
        r["settings"]["naming"] = {k: (v if isinstance(v, bool) else str(v)[:200]) for k, v in sorted(nm.items())
                                   if OTHER_NAMING_KEYS.match(k) and isinstance(v, (str, bool))}
        if nm and not any(v is True for k, v in nm.items() if k.startswith("rename")):
            r["findings"].append(finding("info", "naming", "renaming is off: files keep the download's name",
                                         "Turn on Rename: Settings → Media Management"))
    except Exception:                        # noqa: BLE001  a report: never stops the fleet check
        missed.update([OTHER_READS["/config/naming"]])
    try:
        mm = other_block(cli, "/config/mediamanagement")
        r["settings"]["mediamanagement"] = {k: mm[k] for k in OTHER_MM_KEYS if k in mm and
                                            isinstance(mm[k], (str, bool, int, float))}
        rb = str(mm.get("recycleBin") or "").strip()
        if not rb:
            r["findings"].append(finding("warn", "recycle-bin", "no recycle bin: deletes are permanent",
                                         "Set a folder of its own: Settings → Media Management → Recycling Bin"))
        elif re.search(r"/(usenet|torrents|downloads?)(/|$)", rb, re.I):
            r["findings"].append(finding("danger", "recycle-bin", f"recycle bin {rb} is inside a download folder",
                                         "Give it a folder of its own: Settings → Media Management → Recycling Bin"))
        if mm.get("copyUsingHardlinks") is False:
            r["findings"].append(finding("warn", "hardlinks", "imports copy instead of hardlinking: torrents use the "
                                         "space twice", "Turn on Use Hardlinks instead of Copy: Settings → Media Management"))
    except Exception:                        # noqa: BLE001  a report: never stops the fleet check
        missed.update([OTHER_READS["/config/mediamanagement"]])
    return r


def other_arrs(model, disc, only=None, skip=(), make_client=None, missed=None):
    """{name: record} for every Lidarr, Readarr and Whisparr discovery found (local or ssh-discovery only: a static
    config lists Radarr/Sonarr). missed: {name: other_arr_read's}. Read-only."""
    out = {}
    for n, (base, key) in sorted((disc or {}).items()):
        app = other_arr_app(n)
        if not app or n in skip or (only and n not in only) or _archived_folder(n):
            continue                         # an archived copy (_archived_folder) is never read as a live app
        out[n] = other_arr_read(n, app, base, key, make_client, missed=None if missed is None else missed.setdefault(n, {}))
    return out


OTHER_NOT_FOUND_DAYS = 30


def other_arrs_not_found(prev, found, only, skip, at, missed):
    """1.3.0 (171e): {name: record} for each Lidarr, Readarr or Whisparr the last Apps check knew and discovery didn't find
    now. Not found is not removed: its container may be stopped. It keeps its row, with what the last check found, for
    OTHER_NOT_FOUND_DAYS. prev: the last report; at: this one's time; missed: as other_arrs"""
    out = {}
    for n, r in (prev.get("instances") if isinstance(prev.get("instances"), dict) else {}).items():
        if n in found or n in skip or (only and n not in only) or not isinstance(r, dict) or \
                r.get("app") not in OTHER_ARR_API or not r.get("read_only"):
            continue
        since = str(r.get("not_found_since") or at)[:40]
        try:
            if datetime.datetime.fromisoformat(at) - datetime.datetime.fromisoformat(since) > \
                    datetime.timedelta(days=OTHER_NOT_FOUND_DAYS):
                continue
        except (TypeError, ValueError):
            since = at                                       # a damaged date starts again
        out[n] = {"app": r["app"], "version": r.get("version"), "protected": True, "read_only": True, "health": [],
                  "settings": {}, "ui": r.get("ui"), "not_found_since": since, "findings": [
                      finding("info", "not-found", f"not found now (first missed {since[:10]})",
                              f"Start it if it is stopped. If you removed it, this row goes away {OTHER_NOT_FOUND_DAYS} days "
                              "after it was first missed")]}
        missed.setdefault(n, {}).update(OTHER_READS.values())
    return out


def connect_lidarr(model, only=None, missed=None, every=False):
    """{name: (client, "lidarr", version)} for queue-clean. Lidarr is never in the config, so it is protected:
    report only, unless queue_clean.protected_libraries lists it (then one queued download may be removed).
    missed: a list that gets each Lidarr found but not reachable ("?" when discovery itself failed).
    every: --exclude and --app don't count: for a check that must see every app before a torrent is called unowned"""
    out = {}
    if (model.c.get("connection") or {}).get("method") not in ("local", "ssh-discovery"):
        return out                       # a static config lists Radarr/Sonarr only: there is no Lidarr to find
    allowed = (model.c.get("queue_clean") or {}).get("protected_libraries") or []
    try:
        disc = discover(model)
    except (Abort, Exception) as e:
        print(f"  Lidarr not looked for: {str(e)[:100]}")
        if missed is not None:
            missed.append("?")
        return out
    for n, (base, key) in sorted(disc.items()):
        if "lidarr" not in n.lower() or (only and n not in only) or not every and lib_skipped(model, n, "lidarr"):
            continue
        cli = Client(re.sub(r"/api/v3$", "/api/v1", base), key, "lidarr", n, True,
                     allow_queue_delete=n in allowed)
        try:
            st = cli.get("/system/status") or {}
            ver = st.get("version") if isinstance(st, dict) else None
        except Exception as e:
            print(f"  {n}: not reachable ({str(e)[:80]}); its queue is not checked")
            if missed is not None:
                missed.append(n)
            continue
        try:
            cli.write_block, cli.blocked_paths = version_gate(model, "lidarr", ver, st)
        except AttributeError:
            pass
        out[n] = (cli, "lidarr", ver)
    return out


