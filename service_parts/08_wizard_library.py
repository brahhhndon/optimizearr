# ================================================================= Setup shows the library first (1.2.0)
# What the setup wizard says about the owner's own library before Save: where it opens (past the steps with nothing to
# answer) and the facts it already has. It only reads, through the reads the wizard had before, and never waits long: a
# number that isn't there yet, or couldn't be read, is said so and never holds up Next.
WIZ_OPEN_WAIT = 8                   # seconds the wizard's first page waits for the libraries to answer


def wiz_all_answered(usage, names):
    """every one of these libraries was read (the profiles read, profile-usage) without an error"""
    libs = (usage or {}).get("libraries") if isinstance(usage, dict) else None
    return bool(names) and isinstance(libs, dict) and all(
        isinstance(libs.get(n), dict) and not libs[n].get("error") for n in names)


def wizard_open_step(svc, draft, wait=None, read=True):
    """the step the wizard opens at. 1 without a login (its password form is there). With one, step 1 has nothing to
    answer: 2. On a first start that found the libraries by itself (a local connection), step 2 has nothing either: 3,
    once every one of them answered. They are read here, for WIZ_OPEN_WAIT seconds at most; no answer by then: 2.
    read: False starts no read (a viewer's login)"""
    if not svc.auth_on():
        return 1
    cfg = svc.cfg or {}
    con = cfg.get("connection") if isinstance(cfg.get("connection"), dict) else {}
    if con.get("method") != "local" or not cfg.get("_seeded_by") or not wizard_host(draft, cfg):
        return 2
    names = [n for n, _a, _h in wizard_libraries(draft, cfg)]
    if not names or len(names) > arrtool.PROFILE_USAGE_MAX:
        return 2
    if read and not wiz_all_answered(svc.profile_usage_cached(), names):
        t = threading.Thread(target=svc.wizard_read_profiles, args=(draft,), daemon=True, name="wizard-read")
        t.start()
        t.join(WIZ_OPEN_WAIT if wait is None else wait)
    return 3 if wiz_all_answered(svc.profile_usage_cached(), names) else 2


def wizard_opening(i, draft, ctx):
    """what step 1 says, on the step the wizard opened at instead: one sentence, the staged changes that would hold up
    Save, and, past step 2, the way back to it"""
    if i not in (2, 3):
        return ""
    out = ("<p>Setup reads your Radarr and Sonarr. It changes nothing in them: only Apply on Changes does, after you have "
           "seen a plan. <a href='/wizard?step=1'>What Optimizearr does</a></p>")
    if i == 3:
        n = len(wizard_libraries(draft, ctx.get("cfg") or {}))
        out += (f"<p>{_e(plural(n, 'library', 'libraries'))} found, and {'it answers' if n == 1 else 'all of them answer'}. "
                "Missing one? <a href='/wizard?step=2'>Add it on step 2</a></p>")
    return (wiz_staged_note(ctx.get("staged_n"), back=f"/wizard?step={i}") if ctx.get("staged") else "") + out


def wiz_facts(usage):
    """step 3's line under each library's name, as HTML: {library: "240 movies · 228 files · 1.8 TB · 43% x265"}, from
    the last profiles read; a library that couldn't be read says so. {} before any read"""
    libs = (usage or {}).get("libraries") if isinstance(usage, dict) else None
    out = {}
    for n, r in libs.items() if isinstance(libs, dict) else ():
        r = r if isinstance(r, dict) else {}
        f = r.get("facts") if isinstance(r.get("facts"), dict) else None
        if r.get("error"):
            out[n] = "<div class='mut wfacts'>couldn't be read just now</div>"
        elif f:
            bits = [plural(f.get("titles"), "movie" if r.get("app") == "radarr" else "show"), plural(f.get("files"), "file"),
                    _gb2(_int(f.get("size")))] + ([f"{_int(f['x265'])}% x265"] if "x265" in f else [])
            out[n] = f"<div class='mut wfacts'>{_e(' · '.join(bits))}</div>"
    return out


def wiz_library_section(job, rep):
    """the done page's "Your libraries": files, size and the x265 share of the size per library, from the storage check
    Save started. Every library type, Read only too. -> (html, still being read)"""
    job = job if isinstance(job, dict) else {}
    if job.get("running") or job.get("queued"):
        return ("<section class=info id=wiz-libs><h2>Your libraries</h2><p>Files, size and x265 share are being read "
                "(the storage check, reading only).</p></section>", True)
    space = rep.get("space") if isinstance(rep, dict) else None
    rows = []
    for n, s in sorted(space.items()) if isinstance(space, dict) else ():
        if not isinstance(s, dict):
            continue
        gb = {k: v for k, v in (s.get("by_codec") if isinstance(s.get("by_codec"), dict) else {}).items()
              if isinstance(v, (int, float)) and not isinstance(v, bool)}
        tot = sum(gb.values())
        line = f"{plural(_int(s.get('files')), 'file')}, {_gb2((s.get('gb') or 0) * 1e9)}"
        if tot > 0:
            line += f", {round(100 * gb.get('x265', 0) / tot)}% of the size is x265"
        rows.append(f"<li><b>{_e(n)}</b>: {_e(line)}</li>")
    if not rows:
        return "", False
    return (f"<section id=wiz-libs><h2>Your libraries</h2><ul>{''.join(rows)}</ul>"
            "<p><a href='/storage'>More on Storage →</a></p></section>", False)


# ---- Review: what the picked types mean for the owner's files, before Save
# One `arrtool.py setup-preview` run (GETs only) on the config Save would write. That config goes to a folder of its own in
# the state folder, without the blocks the run doesn't need (so no app's address or webhook), and its keys are read from
# the live secrets.json by path (Service.flags), never copied. The page shows at once; the numbers fill in.
WIZ_LOOK_LIMIT_S = 180              # seconds one run may take; libraries read by then still show
WIZ_LOOK_KEEP_S = 900               # seconds an answer is shown again for the same choices
WIZ_LOOK_RETRY_S = 60               # seconds before a run that couldn't read is tried again (by opening the page)
WIZ_LOOK_BLOCKS = ("schema", "connection", "decisions", "ladders", "instances")
WIZ_LOOK_RANKS = 8                  # ranks shown per library; the rest are one line


def wiz_look_config(new, state_dir):
    """the config the run gets: only what scoring and reading the libraries need, with a state folder of its own"""
    return dict({k: new[k] for k in WIZ_LOOK_BLOCKS if k in new}, state_dir=state_dir)


class WizLook:
    """the preview runs of one service: one at a time, each for one set of choices (fp)"""

    def __init__(self, svc):
        self.svc, self.lock = svc, threading.Lock()
        self.want = self.running = None              # fp asked for last; fp of the run under way
        self.done = None                             # (fp, when, {library: row}, why it stopped or None)

    def get(self, fp, cfg, read=True):
        """-> ({library: row}, why or None, busy). Starts the run when there is no fresh answer for these choices; a run
        for other choices is stopped first (its loop sees self.want change). read: False starts and stops nothing"""
        with self.lock:
            d, now = self.done, time.monotonic()
            if d and d[0] == fp and now - d[1] < (WIZ_LOOK_RETRY_S if d[3] or any(
                    r.get("error") for r in d[2].values()) else WIZ_LOOK_KEEP_S):
                return d[2], d[3], False
            if not read:
                return {}, None, self.running == fp
            self.want = fp
            self.cfg = cfg
            if self.running is None:
                self.running = fp
                threading.Thread(target=self._work, daemon=True, name="setup-preview").start()
            return {}, None, True

    def _work(self):
        while True:
            with self.lock:
                fp, cfg = self.want, self.cfg
                self.running = fp
            try:
                libs, why = self._run(fp, cfg)
            except Exception as e:                   # noqa: BLE001  said on the page; the wizard goes on without it
                libs, why = {}, arrtool.redact(str(e))[:160]
            with self.lock:
                if self.want == fp or self.svc.shutdown_at is not None:
                    self.done, self.running = (fp, time.monotonic(), libs, why), None
                    return

    def _run(self, fp, cfg):
        svc, tmp = self.svc, self.svc.wizard_look_dir()
        shutil.rmtree(tmp, ignore_errors=True)
        try:
            os.makedirs(os.path.join(tmp, "state"), mode=0o700)
            os.chmod(tmp, 0o700)
            cpath, out = os.path.join(tmp, "instances.json"), os.path.join(tmp, "preview.json")
            with open(cpath, "w", encoding="utf-8") as fh:
                json.dump(wiz_look_config(cfg, os.path.join(tmp, "state")), fh)
            t0 = time.monotonic()
            rc, lines = svc.runner.run("setup-preview", svc.flags(cpath) + ["setup-preview", f"--out={out}"], _NullLog(),
                                       should_abort=lambda: svc.shutdown_at is not None or self.want != fp or
                                       time.monotonic() - t0 > WIZ_LOOK_LIMIT_S)
            try:
                with open(out, encoding="utf-8") as fh:
                    libs = json.load(fh)["libraries"]
                libs = {str(n): r for n, r in libs.items() if isinstance(r, dict)}
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                libs = {}
            if rc == 0:
                return libs, None
            if time.monotonic() - t0 > WIZ_LOOK_LIMIT_S:
                return libs, "time"
            return libs, stop_words("\n".join(lines or []), rc=rc, cmd="setup-preview")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


def wiz_look_section(svc, draft, read=True):
    """Review's "What this means for your files" for the libraries Save would make Managed. -> (html, still being read);
    ("", False) with none, or when these choices can't be saved yet (Review says why). read: False (a viewer's login)
    shows only what the owner's visit has read, and starts nothing"""
    try:
        new, _forms, err = wizard_preview(draft, svc.cfg or {})
    except Exception:                                # noqa: BLE001  Review itself says what is wrong
        return "", False
    insts = {n: i for n, i in (new.get("instances") or {}).items() if isinstance(i, dict) and i.get("mode") == "tiered"}
    if err or not insts:
        return "", False
    want = [n for n, i in insts.items() if i.get("score_profiles")]
    if want:
        cfg = wiz_look_config(new, "")
        fp = hashlib.sha256(json.dumps(cfg, sort_keys=True, default=str).encode("utf-8")).hexdigest()
        libs, why, busy = svc.__dict__.setdefault("_wizard_look", WizLook(svc)).get(fp, cfg, read)
        if not read and not libs and not busy:
            return "", False
    else:
        libs, why, busy = {}, None, False
    return wiz_look_html(sorted(insts), set(want), libs, why, busy), busy


def wiz_look_html(names, want, libs, why, busy):
    head = "<section id=wiz-look" + (" class=info" if busy else "") + "><h3>What this means for your files</h3>"
    if busy:
        return (head + f"<p>Reading {_e(', '.join(names[:6]))} to count your files by rank. The numbers show here when "
                "they are ready; you can Save without them.</p></section>")
    out = [head + "<p class=mut>Your files as they are, scored with the ranks Save sets up. Nothing was changed.</p>"]
    for n in names:
        r = libs.get(n)
        if n not in want:
            out.append(f"<p><b>{_e(n)}</b>: no quality profile is picked, so nothing is scored. "
                       "<a href='/wizard?step=4'>Pick one on step 4</a></p>")
        elif r and not r.get("error"):
            out.append(wiz_look_library(n, r))
        elif r or why != "time":
            said = (r or {}).get("error") or why or "no answer"
            out.append(f"<p><b>{_e(n)}</b>: couldn't be read ({_e(str(said))}). You can Save without it.</p>")
        else:
            out.append(f"<p><b>{_e(n)}</b>: couldn't read it in time. You can Save without it: the library audit counts "
                       "its files after Save.</p>")
    return "".join(out) + "</section>"


def wiz_look_library(n, r):
    files, of, other = (_int(r.get(k)) for k in ("files", "of", "other"))
    tail = f" {plural(other, 'more file')} in profiles you didn't pick: not scored." if other else ""
    if not files:
        return f"<p><b>{_e(n)}</b>: no files in the quality profiles you picked.{_e(tail)}</p>"
    out = [f"<h4>{_e(n)}</h4><p>{_e(arrtool.ladder_counted_words(files, of))}.{_e(tail)}</p>"]
    bad = _int(r.get("name_costs"))
    causes = r.get("causes") if isinstance(r.get("causes"), dict) else {}
    if bad:
        why = "".join(f"<li>{_e(plural(_int(c), 'file'))}: {_e(arrtool.MISMATCH_CAUSES.get(k, k))}</li>"
                      for k, c in sorted(causes.items(), key=lambda kv: -_int(kv[1])))
        out.append(f"<p><b>{_e(plural(bad, 'file'))}</b> would score too low because of the name:</p><ul>{why}</ul>")
    else:
        out.append("<p>No file's name costs it score.</p>")
    rows = [x for x in r.get("ranks") or [] if isinstance(x, list) and len(x) == 2]
    show, rest = rows[:WIZ_LOOK_RANKS], rows[WIZ_LOOK_RANKS:]
    out.append("<table><tr><th>rank, best first</th><th class=num>files</th></tr>" + "".join(
        f"<tr><td>{_e(str(k))}</td><td class=num>{_int(c):,}</td></tr>" for k, c in show)
        + (f"<tr><td class=mut>{plural(len(rest), 'more rank')}</td><td class=num>{sum(_int(c) for _k, c in rest):,}</td></tr>"
           if rest else "") + "</table>")
    return "".join(out)
