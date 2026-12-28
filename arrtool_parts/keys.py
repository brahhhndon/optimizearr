# Part of arrtool.py: arrtool.py runs this file into its own namespace, in the order its PARTS list gives, so
# every part's names are arrtool's (arrtool.X, mock.patch("arrtool.X")). Not a module of its own: don't import it.
# ================================================================= main
# ---------------------------------------------------------------- keys saved from the page's Settings
# secrets.json sits next to instances.json (in the container, /config). The page writes it; every arrtool run reads
# it. A key set in the environment (the container's variables) always wins. A saved key is used only while the
# address it was saved for is still the address in the config, so a changed url can't carry it to another host.
SECRETS_FILE = "secrets.json"
_ENV_NAME = re.compile(r"^[A-Z][A-Z0-9_]{1,63}\Z")
_ENV_DENY = re.compile(r"^(PATH|HOME|SHELL|USER|TZ|PUID|PGID|TMPDIR|OPTIMIZEARR_TOKEN|OPTIMIZE_ARR_TOKEN|(PYTHON|LD_|DYLD_|ARRTOOL_)\w*)\Z")


def secrets_path(config_path):
    return os.path.join(os.path.dirname(os.path.abspath(config_path)), SECRETS_FILE)


def secrets_file_arg(path):
    """--secrets FILE: the live config's saved keys, for a run made from a copy of the config (a staged change's plan
    and its Apply): the copy's folder has no secrets.json, and the keys are never copied beside it. None: the file
    beside the config, as before. Only a file named secrets.json"""
    if not path:
        return None
    if os.path.basename(path) != SECRETS_FILE:
        die(f"--secrets: the path of a {SECRETS_FILE}")
    return os.path.abspath(path)


def secret_slots(c):
    """[{env, kind, label, url}] for every key the config names: Plex, Tautulli, Seerr, each Bazarr, SABnzbd,
    qBittorrent, Transmission, Deluge, rTorrent, NZBGet, and with a static connection Prowlarr and each arr. One entry per (block, variable)."""
    out = []

    def add(kind, label, url, env, app=None):
        if isinstance(env, str) and _ENV_NAME.match(env) and not _ENV_DENY.match(env):
            out.append(dict({"env": env, "kind": kind, "label": label, "url": str(url or "")},
                            **({"app": app} if app else {})))
    c = c if isinstance(c, dict) else {}
    pl = c.get("plex")
    if isinstance(pl, dict):
        add("plex", "Plex token", pl.get("url"), pl.get("token_env") or PLEX_TOKEN_ENV)
    ta = c.get("tautulli")
    if isinstance(ta, dict):
        add("tautulli", "Tautulli API key", ta.get("url"), ta.get("api_key_env"))
    for kind in MS_KINDS:
        ms = c.get(kind)
        if isinstance(ms, dict) and ms.get("url"):
            add(kind, f"{MS_LABEL[kind]} API key", ms.get("url"), ms.get("api_key_env") or MS_KEY_ENV[kind])
    se = c.get("seerr")
    if isinstance(se, dict):
        add("seerr", "Seerr API key", se.get("url"), se.get("api_key_env"))
    # one Bazarr or SABnzbd is just "Bazarr API key"; several say which server, by the name the config gives it
    for blk in ("bazarr", "sab"):
        bzs = block_confs(c, blk)
        for b in bzs:
            add(blk, f"{MANY_LABEL[blk]} API key" + (f" (server: {b['name']})" if len(bzs) > 1 else ""),
                b.get("url"), b.get("api_key_env"))
    qbs = block_confs(c, "qbit")                 # one qBittorrent's slots as before; several say which server
    for qb in qbs:
        if qb.get("url"):
            for k, what in (("api_key_env", "API key"), ("user_env", "user name"), ("pass_env", "password")):
                add("qbit", f"qBittorrent {what}" + (f" (server: {qb['name']})" if len(qbs) > 1 else ""),
                    qb.get("url"), qb.get(k))
    for kind in ("transmission", "deluge", "rtorrent"):
        b = c.get(kind)
        if isinstance(b, dict) and b.get("url"):
            for k, what in (("user_env", "user name"), ("pass_env", "password")):
                add(kind, f"{DL_CLIENT_LABELS[kind]} {what}", b.get("url"), b.get(k))
    ngs = block_confs(c, "nzbget")
    for b in ngs:
        if b.get("url"):
            for k, what in (("user_env", "user name"), ("pass_env", "password")):
                add("nzbget", f"NZBGet {what}" + (f" (server: {b['name']})" if len(ngs) > 1 else ""),
                    b.get("url"), b.get(k))
    nt = c.get("notify")
    for i, t in enumerate((nt.get("targets") or []) if isinstance(nt, dict) and isinstance(nt.get("targets"), list)
                          else []):
        if isinstance(t, dict):
            kind = str(t.get("type") or "ntfy")
            # bound to the target (its type and URL variable), not to an address: a second target naming the same
            # variable makes a saved value "moved", so one target's token is never sent to another's URL
            bind = notify_binding(t)
            for k, what in (("url_env", "URL"), ("token_env", "token"), ("urls_env", "Apprise URLs"),
                            ("user_env", "user key")):
                add("notify", f"Notifications: {kind} {what}", bind, t.get(k))
    xs = c.get("cross_seed")
    if isinstance(xs, dict) and xs.get("url"):
        add("cross_seed", "cross-seed API key", xs.get("url"), xs.get("api_key_env"))
    up = c.get("unpackerr")
    if isinstance(up, dict) and up.get("url"):
        add("unpackerr", "Unpackerr API key", up.get("url"), up.get("api_key_env"))
    if ((c.get("connection") or {}).get("method") or "static") == "static":
        pr = c.get("prowlarr")
        if isinstance(pr, dict) and pr.get("url"):
            add("prowlarr", "Prowlarr API key", pr.get("url"), pr.get("api_key_env"))
        for n, i in (c.get("instances") or {}).items():
            if isinstance(i, dict) and i.get("url"):
                add("arr", arr_key_label(n, i.get("app")), i.get("url"), i.get("api_key_env"), i.get("app"))
    return out


def arr_key_label(name, app=None):
    """a library's key as the page names it: "Radarr API key (library: radarr-4k)"; with no app in the config, "API
    key (library: name)". slot_library reads the library back"""
    a = str(app or "").strip().lower()
    return f"{(a.capitalize() + ' ') if a else ''}API key (library: {name})"


def slot_library(label):
    """the library a library key's label names (arr_key_label), or the 1.0.3 shape "radarr-4k API key"; else None"""
    lb = str(label or "")
    m = re.search(r"\(library: ([^()]{1,120})\)\Z", lb)
    if m:
        return m.group(1)
    return lb[:-len(" API key")] if lb.endswith(" API key") and "(" not in lb else None


def notify_binding(t):
    """what a notification target's saved secrets are bound to (secret_slots' "url" for it): notify:<type>:<url_env>.
    1.0.2 saved them bound to "" (saved_key_state still takes that for a variable one target uses)"""
    t = t if isinstance(t, dict) else {}
    u = t.get("url_env")
    return f"notify:{t.get('type') or 'ntfy'}:{u if isinstance(u, str) else ''}"


def key_env_user(c, env):
    """what in config c already reads its key, token or password from the variable env: a library's name (any
    instance naming it, with or without an address), else the slot's label ("Prowlarr API key"), else None. A key
    saved for env is used by all of them, so a new library takes a variable nothing else uses"""
    c = c if isinstance(c, dict) else {}
    insts = c.get("instances") if isinstance(c.get("instances"), dict) else {}
    n = next((n for n, v in sorted(insts.items()) if isinstance(v, dict) and v.get("api_key_env") == env), None)
    if n is not None:
        return str(n)
    return next((s["label"] for s in secret_slots(c) if s["env"] == env and s["kind"] != "arr"), None)


WIZARD_URL_HELP = ("setup wizard runs that only read: use this address for a configured library (repeat it), as "
                   "if the config said so; a key saved for that address is used")
WIZARD_URL_RX = re.compile(r"(?i)https?://[^\s/@'\"<>?#]{1,120}(?:/[^\s'\"<>?#]{0,80})?\Z")


def draft_urls(c, pairs):
    """test-key / profile-usage --url NAME=URL: the setup wizard's typed address for a library already in the
    config, in this run's config only (never written), so a key saved for that address is used and tested there. The
    same as editing the address on Settings → Libraries, for one read-only run."""
    insts = c.get("instances") if isinstance(c.get("instances"), dict) else {}
    for p in pairs or []:
        name, _, url = str(p).partition("=")
        if not isinstance(insts.get(name), dict) or not WIZARD_URL_RX.match(url):
            die(f"--url: NAME=URL for a library in the config and an http(s) address ({redact(str(p))[:80]})")
        insts[name]["url"] = url.rstrip("/")


WIZARD_LIB_HELP = ("setup wizard key test that only reads: a Radarr or Sonarr library added by hand on its step 2 and "
                   "not in the config yet, as NAME=APP=VARIABLE=URL, in this run's config only (never written), so "
                   "a key saved for it is tested at its address")


def draft_lib(c, spec):
    """test-key --draft-lib NAME=APP=VARIABLE=URL: the setup wizard's hand-added library (step 2's Add one by hand),
    a Read only library in this run's config only (never written), so the key saved for it is used and tested there.
    Every part is checked as Settings → Libraries → Add a library checks it; a name the config has is refused"""
    parts = str(spec).split("=", 3)
    if len(parts) != 4:
        die("--draft-lib: NAME=APP=VARIABLE=URL")
    name, app, env, url = parts
    if "instances" not in c:
        c["instances"] = {}
    insts = c["instances"] if isinstance(c["instances"], dict) else None
    if insts is None or not INSTANCE_NAME_RX.match(name) or ".." in name or name.startswith("_") or name in insts \
            or app not in ("radarr", "sonarr") or not _ENV_NAME.match(env) or _ENV_DENY.match(env) \
            or not WIZARD_URL_RX.match(url):
        die(f"--draft-lib: a new library's NAME=APP=VARIABLE=URL ({redact(str(spec))[:80]})")
    user = key_env_user(c, env)
    if user is not None:
        # a key saved for this library would replace the one that library or app uses
        die(f"--draft-lib: {env} is already " + (f"another library's key variable ({redact(user)[:60]})"
                                                   if user in insts else f"the variable of the {user}")
            + f": give {name} its own")
    insts[name] = {"app": app, "mode": "protect", "url": url.rstrip("/"), "api_key_env": env}


WIZARD_HOST_HELP = ("setup wizard runs that only read, local connection only: the server's address (a host name or "
                    "IP) to reach Radarr and Sonarr at, as if connection.host said so (never written)")
WIZARD_HOST_RX = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?\Z")


def draft_host(c, host):
    """discover / detect-apps / profile-usage --host H: the setup wizard's typed server address for a local
    connection whose connection.host is blank (or being changed), in this run's config only (never written)"""
    con = c.get("connection") if isinstance(c.get("connection"), dict) else {}
    if con.get("method") != "local":
        die("--host: only for a local connection (connection.method \"local\")")
    if not isinstance(host, str) or not WIZARD_HOST_RX.match(host) or ".." in host:
        die(f"--host: a host name or IP address ({redact(str(host))[:80]})")
    con["host"] = host.lower()


def missing_keys_words(model, unset):
    """[(library, variable)] with no key -> one line in page words: the Settings → Keys slot to save it in,
    and, for a key saved on the page for an address that changed since, that it must be saved again. Never says
    "export": the page's owner never set a variable."""
    try:
        sec = getattr(model, "secrets_file", None)
        store = read_secrets(sec or secrets_path(model.config_path)) if sec or getattr(model, "config_path", None) \
            else {}
    except Exception:                                     # noqa: BLE001  the plain line below still says what to do
        store = {}
    moved = [f"{n} ({env})" for n, env in unset if saved_key_state(model.c, store, env) == "moved"]
    new = [f"{n} ({env})" for n, env in unset if f"{n} ({env})" not in moved]
    out = []
    if new:
        out.append(f"no key for {', '.join(new)}: save it on the page's Settings → Keys (or set the variable on "
                   "the container)")
    if moved:
        out.append(f"no key for {', '.join(moved)}: the one saved on the page is for an old address; save it again "
                   "on Settings → Keys")
    return "; ".join(out)


def slot_urls(c, env):
    """the addresses that use one variable, as saved with its key"""
    return sorted({s["url"] for s in secret_slots(c) if s["env"] == env})


class SecretsUnreadable(RuntimeError):
    pass


def read_secrets(path, strict=False):
    """the saved store ({} when there is no file). Never prints a value. strict (the page): a file that exists but
    can't be read raises SecretsUnreadable, so a damaged or foreign-owned file never reads as "no password"."""
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        if not isinstance(d, dict):
            raise ValueError("not an object")
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        if strict:
            raise SecretsUnreadable(f"{path} can't be read ({type(e).__name__}): the page stays locked until it can "
                                   "(check its owner is the container's user) or it is removed") from None
        print(f"  note: {path} can't be read ({type(e).__name__}); saved keys are not used", file=sys.stderr)
        return {}
    return d


def saved_key_state(c, store, env, environ=None):
    """"env" (the container's variable, which wins), "saved", "moved" (saved for another address), or "unset" """
    environ = os.environ if environ is None else environ
    if environ.get(env):
        return "env"
    e = (store.get("keys") or {}).get(env)
    if not isinstance(e, dict) or not isinstance(e.get("value"), str) or not e["value"]:
        return "unset"
    urls, now = sorted(e.get("urls") or []), slot_urls(c, env)
    if urls == now:
        return "saved"
    # saved by 1.0.2 for a notification target, bound to "" then: still its own while one target alone uses it
    if urls == [""] and len(now) == 1 and now[0].startswith("notify:") and \
            all(s["kind"] == "notify" for s in secret_slots(c) if s["env"] == env):
        return "saved"
    return "moved"


def clean_key_env(c, environ=None):
    """a key variable with a line break or a space around it (pasted into a .env file or a template) is read without it:
    Python refuses such a header and quotes the key in its error. A password loses only line breaks: a space may be its own"""
    environ = os.environ if environ is None else environ
    names = {s["env"]: s["label"].endswith("password") for s in secret_slots(c)}

    def walk(v):
        for k, x in (v.items() if isinstance(v, dict) else enumerate(v) if isinstance(v, list) else ()):
            if isinstance(k, str) and k.endswith("_env") and isinstance(x, str) and not _ENV_DENY.match(x):
                names[x] = names.get(x) or k == "pass_env"
            else:
                walk(x)
    walk(c)
    for env, password in names.items():
        v = environ.get(env)
        new = v and (v.strip("\r\n") if password else v.strip())
        if v and new != v:
            add_secret(v)
            environ[env] = new


def apply_saved_keys(c, config_path, environ=None, secrets=None):
    """put each saved key the config still uses (at the same address) into this run's environment, unless the
    environment already has that variable. secrets: the saved keys' file when it isn't the one beside the config
    (--secrets). -> names applied. Registered as secrets: no output shows one."""
    environ = os.environ if environ is None else environ
    clean_key_env(c, environ)
    note = url_login_note(c)                # its password never shows from here on; every other setting still works
    if note:
        print(f"note: {note}", file=sys.stderr)
    store = read_secrets(secrets or secrets_path(config_path))
    done = []
    for env in sorted({s["env"] for s in secret_slots(c)}):
        st = saved_key_state(c, store, env, environ)
        if st == "saved":
            v = store["keys"][env]["value"].strip("\r\n")
            add_secret(v)
            environ[env] = v
            done.append(env)
        elif st == "moved":
            print(f"  note: the key saved for {env} is not used: its address changed since it was saved "
                  "(save it again on the page's Settings)", file=sys.stderr)
    return done


CONN_APP_LABELS = {"plex": "Plex", "tautulli": "Tautulli", "seerr": "Seerr", "bazarr": "Bazarr", "sab": "SABnzbd",
                   "prowlarr": "Prowlarr", "cross_seed": "cross-seed", "unpackerr": "Unpackerr"}


def slot_app(slot):
    """(the app's name for a sentence, its kind for conn_words) of one secret_slots entry"""
    k = slot.get("kind")
    if k == "arr":
        a = str(slot.get("app") or "").lower()
        lib = slot_library(slot.get("label")) or str(slot.get("label") or "")
        return (a.capitalize() or lib or "Radarr/Sonarr"), (a or None)        # no app in the config: the library's name
    return (CONN_APP_LABELS.get(k) or MS_LABEL.get(k) or DL_CLIENT_LABELS.get(k) or str(k)), k


def test_key(model, env):
    """one read with the key in `env` for each service that uses it -> [(label, ok, message)]. Nothing is written.
    A failure is said by conn_words (the same sentence for every app); the key is never in it."""
    out = []
    allowed = (model.c.get("decisions") or {}).get("allow_untested_arr_versions") \
        if isinstance(model.c.get("decisions"), dict) else None
    for s in [x for x in secret_slots(model.c) if x["env"] == env]:
        app, kind = slot_app(s)
        try:
            if not os.environ.get(env):
                raise RuntimeError(f"{env} is not set")
            k = s["kind"]
            if k == "plex":
                mc = PlexClient(model.c["plex"]).get("/library/sections")     # /identity answers without a token
                msg = f"Plex answered ({len(mc.get('Directory') or [])} libraries)"
            elif k in MS_KINDS:
                ms = MediaServerClient(k, model.c[k])
                info = ms.get("/System/Info") or {}                   # needs the key (/System/Info/Public doesn't)
                msg = f"{ms.label} {(info.get('Version') if isinstance(info, dict) else None) or '?'} answered " \
                      f"({len(ms_libraries(ms))} movie/TV libraries)"
            elif k == "tautulli":
                conf = model.c["tautulli"]
                q = urllib.parse.urlencode({"apikey": os.environ[env], "cmd": "get_tautulli_info"})
                with _SIDE_OPENER.open(conf["url"].rstrip("/") + "/api/v2?" + q, timeout=conf.get("timeout") or 30) as r:
                    try:
                        body = json.loads(r.read() or b"{}")
                    except ValueError:
                        body = None
                resp = body.get("response") if isinstance(body, dict) else None
                if not isinstance(resp, dict):
                    raise RuntimeError("Tautulli's reply is not its JSON API (a proxy or login page?)")
                if resp.get("result") != "success":
                    raise RuntimeError("Tautulli refused the key")
                data = resp.get("data") if isinstance(resp.get("data"), dict) else {}
                msg = f"Tautulli {data.get('tautulli_version') or '?'} answered"
            elif k == "seerr":
                SideClient("Seerr", model.c["seerr"], header="X-Api-Key").get("/api/v1/request", take=1)
                msg = "Seerr answered"
            elif k == "bazarr":
                b = next(b for b in bazarr_confs(model) if b.get("api_key_env") == env and str(b.get("url") or "") == s["url"])
                d = SideClient("Bazarr", b, header="X-API-KEY").get("/api/system/status") or {}
                msg = f"Bazarr {((d.get('data') or {}) if isinstance(d, dict) else {}).get('bazarr_version') or '?'} answered"
            elif k == "sab":
                b = next(b for b in block_confs(model, "sab") if b.get("api_key_env") == env and
                         str(b.get("url") or "") == s["url"])
                d = SideClient("SABnzbd", b, query="apikey").get("/api", mode="queue", output="json", limit=1) or {}
                if isinstance(d, dict) and d.get("error"):
                    raise RuntimeError("SABnzbd: " + app_words(d["error"])[:100])
                msg = "SABnzbd answered"
            elif k == "qbit":
                qbs = block_confs(model, "qbit")
                b = next(b for b in qbs if env in (b.get("api_key_env"), b.get("user_env"), b.get("pass_env")) and
                         str(b.get("url") or "") == s["url"])
                qb, why = qbit_client(model, None, b["name"])
                if qb is None:
                    raise RuntimeError(why)
                msg = f"{client_label(b['name'], len(qbs) > 1)} {qb.get('app/version') or '?'} answered"
            elif k == "nzbget":
                b = next(b for b in block_confs(model, "nzbget") if env in (b.get("user_env"), b.get("pass_env")) and
                         str(b.get("url") or "") == s["url"])
                msg = dl_client_answer(model, k, b)
            elif k in DL_CLASSES:
                msg = dl_client_answer(model, k)
            elif k in ("arr", "prowlarr"):
                msg = _test_arr_key(s, os.environ[env], allowed)
            else:
                out.append((s["label"], None, "saved; no test for this one (the next audit uses it)"))
                continue
            out.append((s["label"], True, msg))
        except UrlBaseMissing as e:              # only a Radarr, Sonarr or Prowlarr key's test raises it
            msg = AddressSaid(f"{app} answers at {_conn_url(e.address)}, not at {_conn_url(s['url'])}: its URL Base is missing "
                              f"from the address. (HTTP {e.code}, redirected to its URL Base)")
            msg.address = e.address
            out.append((s["label"], False, msg))
        except ConnWords as e:                   # already said in conn_words' shape (a wrong app on that address)
            out.append((s["label"], False, redact(str(e)).replace(os.environ.get(env) or "\0", "[redacted]")[:600]))
        except SystemExit as e:                  # PlexClient dies on a missing key
            out.append((s["label"], False, conn_words(app, str(e.code or "stopped"), s["url"], kind)[:600]))
        except Exception as e:
            t = str(e).replace(os.environ.get(env) or "\0", "[redacted]")
            out.append((s["label"], False, conn_words(app, t, s["url"], kind)[:600]))
    return out


def dl_client_answer(model, kind, conf=None):
    """one read through a Transmission, Deluge, rTorrent or NZBGet block's read-only client -> "Deluge 2.1 answered",
    else raises (its version: an allowlisted read; nothing is written). conf: one NZBGet server (block_confs)"""
    if kind == "nzbget":
        confs = block_confs(model, "nzbget")
        conf = conf or (confs[0] if len(confs) == 1 else None)
        if conf is None or not conf.get("url"):
            raise RuntimeError("no nzbget block with a url" if not confs else "several NZBGet servers: name one")
        v = _dl_reader("nzbget", conf).call("version")
        return f"{server_label('nzbget', conf, len(confs) > 1)} {v or '?'} answered"
    cl, why = dl_client(model, kind)
    if cl is None:
        raise RuntimeError(why)
    v = cl.get("app/version")
    return f"{DL_CLIENT_LABELS[kind]} {v or '?'} answered"


def cmd_test_client(model, args):
    """the page's Test on a download client's card: one read-only call with the login the block names (none for an
    scgi:// rTorrent or a Transmission without one). Same lines as test-key. --client: one NZBGet server by its name
    (block_confs), needed when there are several."""
    kind = args.kind
    client = getattr(args, "client", None)
    conf = None
    if kind in ("nzbget", "qbit"):
        what = MANY_LABEL[kind]
        confs = block_confs(model, kind)
        if client is not None and not CLIENT_ARG_RX.match(str(client)):
            die(f"--client: an {what} server's name from the config")
        conf = block_conf(model, kind, client)
        if client is not None and conf is None:
            die(f"--client: no {what} server named {client!r} in the config")
        if conf is None and len(confs) > 1:
            die(f"--client: there are {len(confs)} {what} servers; name one")
        label = f"{server_label(kind, conf or {}, len(confs) > 1)} connection"
    else:
        if client is not None:
            die("--client is for NZBGet and qBittorrent only")
        conf = model.c.get(kind) if isinstance(model.c.get(kind), dict) else None
        label = f"{DL_CLIENT_LABELS[kind]} connection"
    try:
        if kind == "qbit":                       # one read: its version, with the login that server names
            qb, why = qbit_client(model, None, (conf or {}).get("name"))
            if qb is None:
                raise RuntimeError(why)
            msg = f"{label[:-len(' connection')]} {qb.get('app/version') or '?'} answered"
        else:
            msg = dl_client_answer(model, kind, conf) if kind == "nzbget" else dl_client_answer(model, kind)
        print(f"  OK     {label}: {msg}")
        print(f"TEST KEY: OK {kind}")
        return 0
    except SystemExit as e:
        msg = str(e.code or "stopped")
    except Exception as e:                       # noqa: BLE001  said in words, never a traceback
        msg = str(e)
    conf = conf or {}
    for k in ("user_env", "pass_env", "api_key_env"):
        env = conf.get(k) or ""
        if env and os.environ.get(env):
            msg = msg.replace(os.environ[env], "[redacted]")
    msg = conn_words(DL_CLIENT_LABELS[kind], msg, conf.get("url"), kind)[:600]
    print(f"  FAILED {label}: {msg}")
    print(f"TEST KEY: FAILED {kind}")
    return 1


class AddressSaid(str):
    """a failed test's words, with the address the app answered at instead (cmd_test_key prints it on its own line)"""
    address = ""


def _test_arr_key(slot, key, allowed=None):
    """a Radarr/Sonarr (/api/v3) or Prowlarr (/api/v1) key: one GET /system/status with a protected (read-only)
    client, no retries -> "Radarr 5.x answered" (and, for an untested major or HolyArrs, version_words' sentence),
    else raises: the client's error for conn_words, or ConnWords for a wrong app (the key is never in either)"""
    url = str(slot.get("url") or "").strip().rstrip("/")
    base = (re.sub(r"/api/v1\Z", "", url, flags=re.I) + "/api/v1") if slot["kind"] == "prowlarr" else api_base(url)
    try:
        c = Client(base, key, "?", slot["label"], True, retry_waits=[], timeout=15)
        c.opener = _TEST_OPENER
        st = c.get("/system/status")
    except UrlBaseMissing:
        raise
    except Exception as e:                                   # noqa: BLE001  said in words by conn_words
        raise RuntimeError(str(e).replace(key, "[redacted]")) from None
    want = "prowlarr" if slot["kind"] == "prowlarr" else str(slot.get("app") or "").lower()
    name = want.capitalize() or "Radarr or Sonarr"     # a slot with no app yet is a Radarr or Sonarr library
    u = _conn_url(url)
    if not isinstance(st, dict) or not st.get("appName"):
        raise ConnWords(f"Something answered at {u}, but not as {name}: a proxy or a login page may be in front. "
                        f"Use {name}'s own address (http://host:port, plus its URL Base if it has one). "
                        "(no appName in /system/status)")
    got = str(st.get("appName")).lower()
    if want and got != want:
        # a Radarr slot that a Sonarr answers: the key may work there, but every job would stop on the wrong app
        other = f"{str(st.get('appName'))[:40]} {str(st.get('version') or '?')[:30]}"
        raise ConnWords(f"{u} is {other}, not {name}. Fix this library's address. (appName: "
                        f"{str(st.get('appName'))[:40]})")
    said = f"{st.get('appName')} {st.get('version') or '?'} answered"
    w, key_name = version_words(got, st.get("version"), st, allowed)
    return f"{said}. {w}" + (f" ({key_name})" if key_name else "") if w else said


def cmd_test_key(model, args):
    if not _ENV_NAME.match(args.env or "") or args.env not in {s["env"] for s in secret_slots(model.c)}:
        print(f"TEST KEY: {args.env} is not a key this config uses")
        return 2
    res = test_key(model, args.env)
    for label, ok, msg in res:
        print(f"  {'OK    ' if ok else 'FAILED' if ok is False else 'SAVED '} {label}: {msg}")
        if getattr(msg, "address", "") and redact(msg.address) == msg.address:
            print(f"  ADDRESS {msg.address}")
    bad = [r for r in res if r[1] is False]
    print(f"TEST KEY: {'FAILED' if bad else 'OK'} {args.env}")
    return 1 if bad else 0


