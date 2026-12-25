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


def wizard_open_step(svc, draft, wait=None):
    """the step the wizard opens at. 1 without a login (its password form is there). With one, step 1 has nothing to
    answer: 2. On a first start that found the libraries by itself (a local connection), step 2 has nothing either: 3,
    once every one of them answered. They are read here, for WIZ_OPEN_WAIT seconds at most; no answer by then: 2"""
    if not svc.auth_on():
        return 1
    cfg = svc.cfg or {}
    con = cfg.get("connection") if isinstance(cfg.get("connection"), dict) else {}
    if con.get("method") != "local" or not cfg.get("_seeded_by") or not wizard_host(draft, cfg):
        return 2
    names = [n for n, _a, _h in wizard_libraries(draft, cfg)]
    if not names or len(names) > arrtool.PROFILE_USAGE_MAX:
        return 2
    if not wiz_all_answered(svc.profile_usage_cached(), names):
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
