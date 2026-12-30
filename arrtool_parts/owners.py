# Part of arrtool (arrtool.py runs this file in its own namespace): whose formats these are. One small file in the state
# folder says, per library, which custom formats Optimizearr made or took over, which profiles it scored, and which scores
# of the owner's it set to 0. A plan renames, rewrites and deletes only what that record proves (docs/write-gates.md).
# Names, ids, hashes and scores only: never a key, never a title. The page never writes it.

OWNERS_FILE = "format-owners.json"
OWNERS_AFTER = "format-owners.after"        # beside each Apply's and Restore's backup: the record as that run left it
RENAME_SWITCH = "includeCustomFormatWhenRenaming"
OWNER_ROWS_MAX = 600             # "rescored" rows kept per library: one a format and profile, the newest
_PRE_DIR_RX = re.compile(r"pre-(apply|restore)-(\d{8}-\d{6})\Z")
APP_LABEL = {"radarr": "Radarr", "sonarr": "Sonarr"}
TRASH_IDS = "trash-ids.json"                # vendored by tools/vendor_trash_ids.py
SETUP_DONE_FILE = "library-setup.json"


def norm_spec(s):
    f = s.get("fields")
    if isinstance(f, dict):
        sig = str(f.get("value"))
    else:
        dd = {x.get("name"): x.get("value") for x in f or []}
        sig = str([dd.get(k) for k in ("value", "min", "max", "exceptLanguage")])
    return (s["implementation"], bool(s["negate"]), bool(s["required"]), sig)


def norm(cf):
    return (cf["name"], sorted(norm_spec(s) for s in cf["specifications"]))


def norm_all(cf):
    """norm, and what it leaves out: the "Include Custom Format when Renaming" switch and the conditions' names. For
    Restore and Compare, which say that a format is as it was"""
    return norm(cf), bool(cf.get(RENAME_SWITCH)), sorted(str(s.get("name")) for s in cf["specifications"])


def import_trash_ids():
    """the vendored TRaSH ids (data/trash-ids.json); {} when missing"""
    try:
        with open(os.path.join(TOOL_DIR, "data", TRASH_IDS), encoding="utf-8") as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def read_json_quiet(path):
    try:
        with open(path) as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def setup_done_libraries(model):
    d = read_json_quiet(state_path(model, SETUP_DONE_FILE))
    d = d.get("done") if isinstance(d, dict) else None
    return d if isinstance(d, dict) else {}


def owners_read(model):
    """(the record, why it can't be used). A missing file is an empty record; one that can't be read, or that isn't a
    record, is a reason to plan nothing: a guess could rename or rewrite a format of the owner's"""
    path = state_path(model, OWNERS_FILE)
    if not os.path.exists(path):
        return {"schema": 1, "libraries": {}}, ""
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError) as e:
        return None, type(e).__name__
    libs = d.get("libraries") if isinstance(d, dict) and d.get("schema") == 1 else None
    if not isinstance(libs, dict) or not all(_owner_block_ok(b) for b in libs.values()):
        return None, "not a record this version can read"
    return d, ""


def _owner_block_ok(b):
    return isinstance(b, dict) and all(isinstance(b.get(k, {}), dict) for k in ("formats", "profiles", "beside")) and \
        all(isinstance(r, dict) and _plain_int(r.get("id")) for r in (b.get("formats") or {}).values()) and \
        all(isinstance(r, dict) and isinstance(r.get("scores"), dict) and isinstance(r.get("ours", {}), dict)
            for r in (b.get("beside") or {}).values()) and \
        all(isinstance(b.get(k, []), list) for k in ("rescored", "left"))


def owners_write(model, name, block):
    """one library's block (None: taken out), on top of the others as they are now"""
    d, why = owners_read(model)
    if d is None:
        die(f"{OWNERS_FILE} in the state folder can't be used ({why}): nothing more was written")
    if block is None:
        d["libraries"].pop(name, None)
    else:
        d["libraries"][name] = block
    write_json_atomic(state_path(model, OWNERS_FILE), d, indent=1)


def owners_keep(bdir, name, block):
    """the library's block as this run leaves it, beside the run's own backup, so a lost or damaged record can be worked
    out again with the owner's scores in it. None: a Restore to before the record"""
    path = os.path.join(bdir, OWNERS_AFTER)
    d = read_json_quiet(path)
    write_json_atomic(path, dict(d if isinstance(d, dict) else {}, **{name: block}), indent=1)


def owners_set_aside(model):
    """a record that can't be used, renamed and kept, so a Restore (the way out) can write a new one -> what to say"""
    d, why = owners_read(model)
    if d is not None:
        return ""
    new = f"{OWNERS_FILE}.bad-{now():%Y%m%d-%H%M%S}"
    os.replace(state_path(model, OWNERS_FILE), state_path(model, new))
    return (f"  the record of whose formats these are can't be used ({why}): kept as {new} in the state folder; the next "
            "one comes from the backups")


def shared_names(model):
    """{our name: the name we used before 1.1.10, which TRaSH's guide uses too}"""
    return model.d.get("shared_names") or {}


def guide_names(model, app):
    """every format name TRaSH's guide has for this app: another tool may have made any of them"""
    memo = model.__dict__.setdefault("_guide_names", {})
    if app not in memo:
        memo[app] = {str(v) for v in ((import_trash_ids().get("cf") or {}).get(app) or {}).values()} | \
            set(shared_names(model).values()) | {a for v in model.d["x264_tier_adopt"].values() for a in v} | {"3D"}
    return memo[app]


def tool_names(model, app):
    """every format name only this tool uses for this app: what any setting or feature can build, on or off, and what
    earlier versions built (data past_names). Never one of the guide's, nor a name the ladder only takes over"""
    memo = model.__dict__.setdefault("_tool_names", {})
    if app not in memo:
        d, names = model.d, set(model.d.get("past_names") or ()) | set(model.d.get("retired_formats") or ())
        # any real ladder builds the same formats beside its ranks; a config without one has nothing built yet
        for lad in real_ladders(model.c)[:1]:
            R = Builder(model, f"_{app}", cfg={"app": app, "mode": "tiered", "ladder": lad, "features": {
                k: True for k in KNOWN_FEATURES if k != "variants"}}).build()
            names |= set(R["cfs"])
        for key in ("x265_tiers", "cartoon_tiers"):
            for t in d[key].values():
                if isinstance(t, dict) and t.get("cf"):
                    names.add(t["cf"])
        names |= {v[0] for v in d["legacy_labels"].values()}
        memo[app] = names - guide_names(model, app)
    return memo[app]


def managed_builds(model, app):
    """{format name: [its conditions as norm gives them]} for what a Managed library of this app gets, by any ladder of
    the config: what a library that left Managed is compared with, since its own build has only the language guards"""
    memo = model.__dict__.setdefault("_managed_builds", {})
    if app not in memo:
        out = memo[app] = {}
        for lad in real_ladders(model.c):
            for n, c in Builder(model, f"_{app}", cfg={"app": app, "mode": "tiered", "ladder": lad, "features": {
                    k: True for k in KNOWN_FEATURES if k != "variants"}}).build()["cfs"].items():
                out.setdefault(n, []).append(norm(dict(c, name=n)))
    return memo[app]


def owners_history(model, name):
    """what the backups an Apply and a Restore took, and the journals beside them, prove about one library:
    {"rows": {format name: {"origin": "made" | "taken" | "unknown", "id", "was", "at", "proof", "n": how many
    conditions we last wrote}}, "first": the formats in the oldest backup taken before an Apply (None: no backup),
    "profiles": the ids of the profiles an Apply wrote, "block": the newest copy of the record they hold (None: none,
    or a Restore went back to before it)}.
    What a Restore wrote proves nothing: it put back what was there"""
    dirs = []
    for d in glob.glob(os.path.join(model.state_dir, "pre-*")):
        m = _PRE_DIR_RX.search(d)
        if m:
            dirs.append((m.group(2), d, m.group(1)))
    dirs.sort()
    sig = []
    for _at, d, _k in dirs:
        for f in (name + ".json", "journal.jsonl", OWNERS_AFTER):
            try:
                st = os.stat(os.path.join(d, f))
                sig.append((d, f, st.st_size, st.st_mtime_ns))
            except OSError:
                pass
    memo = model.__dict__.setdefault("_owners_history", {})
    if name in memo and memo[name][0] == sig:
        return copy.deepcopy(memo[name][1])
    out = {"rows": {}, "first": None, "profiles": set(), "block": None}
    rows = out["rows"]
    for at, d, kind in dirs:
        snap, after = read_json_quiet(os.path.join(d, name + ".json")), read_json_quiet(os.path.join(d, OWNERS_AFTER))
        for b in ([snap["format_owners"]] if isinstance(snap, dict) and "format_owners" in snap else []) + (
                [after[name]] if isinstance(after, dict) and name in after else []):
            if b is None or _owner_block_ok(b):
                out["block"] = b
        if not isinstance(snap, dict):
            continue
        ids = {c.get("id"): c.get("name") for c in snap.get("customformat") or [] if isinstance(c, dict)}
        by = {n: i for i, n in ids.items()}
        for n in list(rows):
            # a new format's number: the journal doesn't have it. One gone since, or there under another number, was
            # deleted (and maybe made again) by somebody else
            if by.get(n) is None or rows[n]["id"] not in (None, by[n]):
                del rows[n]
            else:
                rows[n]["id"] = by[n]
        if kind == "apply" and out["first"] is None:
            out["first"] = set(by)
        _owners_journal(os.path.join(d, "journal.jsonl"), name, kind == "restore", ids, out, os.path.basename(d))
    memo[name] = (sig, out)
    return copy.deepcopy(out)


def _owners_journal(path, name, restore, ids, out, proof):
    """one journal's writes to formats and profiles, in order, onto owners_history's result"""
    try:
        with open(path, encoding="utf-8") as fh:
            lines = [json.loads(x) for x in fh if x.strip()]
    except (OSError, ValueError):
        return
    rows, sent = out["rows"], {}
    for r in lines:
        path_, method = str(r.get("path") or "") if isinstance(r, dict) else "", str((r or {}).get("method") or "")
        m = re.match(r"/(customformat|qualityprofile)(?:/(\d+))?\Z", path_)
        if not m or r.get("instance") != name:
            continue
        if r.get("phase") == "attempt":
            sent[(method, path_)] = r.get("body") if isinstance(r.get("body"), dict) else {}
            continue
        if r.get("phase") != "ok" or (method, path_) not in sent:
            continue
        body, fid = sent.pop((method, path_)), int(m.group(2)) if m.group(2) else None
        if m.group(1) == "qualityprofile":
            if method == "PUT" and not restore:
                out["profiles"].add(fid)
            continue
        old, new = ids.get(fid), body.get("name")
        specs = body.get("specifications")
        n = len(specs) if isinstance(specs, list) else (body.get("_lists") or {}).get("specifications")
        if method == "DELETE":
            rows.pop(old, None)
            ids.pop(fid, None)
        elif restore or not new:
            rows.pop(new, None)
            rows.pop(old, None)
        elif method == "POST":
            rows[new] = {"origin": "made", "id": None, "was": None, "at": r.get("at"), "proof": proof, "n": n}
        elif method == "PUT":
            prev = rows.pop(old, None)
            rows[new] = dict(prev, id=fid, n=n) if prev else {"origin": "taken", "id": fid, "was": old,
                                                              "at": r.get("at"), "proof": proof, "n": n}
        if method == "PUT":
            ids[fid] = new


def format_owners(model, name, R, live):
    """whose each live format is -> {"rows": {id: row} (ours; row["name"] its live name), "unproven": names of ours that
    nothing proves (the plan stops), "block": the library's record or None, "history": owners_history's profiles,
    "broken": why the record can't be used, "claimed": names the owner says are Optimizearr's, "ask": shared
    names a library that left Managed still scores}.
    The rules, in order (docs/write-gates.md): the record, or its newest copy beside a backup; the journals; the oldest
    backup; the same conditions as this version builds; a full Apply on record; else the name is unproven. A library that
    left Managed before its first record is asked the same way, against what Managed builds"""
    app = R.get("app") or (model.inst(name) or {}).get("app")
    out = {"rows": {}, "unproven": [], "block": None, "profiles": {}, "broken": "", "claimed": set(), "ask": []}
    d, out["broken"] = owners_read(model)
    if d is None:
        return out
    cfg = model.inst(name) or {}
    claim = {x for x in cfg.get("claim_formats") or [] if isinstance(x, str)}
    out["claimed"] = claim
    guide, old = guide_names(model, app), {v: k for k, v in shared_names(model).items()}
    declared = set(R.get("user_cfs") or ()) | set(R.get("custom_cf") or ())
    by = {c["name"]: c for c in live["cfs"]}
    block, h = d["libraries"].get(name), None
    if block is None:
        h = owners_history(model, name)
        block = h["block"]
    out["block"] = block
    rows, managed = {}, {}

    def same_as_built(n):
        want = R["cfs"].get(n) or R["cfs"].get(old.get(n))
        if want:
            return norm(dict(by[n], specifications=want["specifications"])) == norm(by[n])
        return norm(dict(by[n], name=old.get(n, n))) in managed.get(old.get(n, n), ())
    if block is not None:
        out["profiles"] = dict(block.get("profiles") or {})
        for n, r in (block.get("formats") or {}).items():
            c = by.get(n)
            if c and c["id"] == r["id"] and (n not in guide or r.get("spec") == stable_hash(norm(c))):
                rows[n] = dict(r)
        done = False
    else:
        # an unpicked 4K profile an older version scored: left alone, whatever the journals say
        out["profiles"] = {str(p["id"]): p["name"] for p in live["profiles"] if p["id"] in h["profiles"] and (
            not is_4k_profile(p) or scored_by_name(p["name"], cfg.get("score_profiles")))}
        done = name in setup_done_libraries(model)
        ours_x265 = {t["cf"] for t in model.d["x265_tiers"].values() if isinstance(t, dict) and t.get("cf")} | {
            a for t in model.d["x265_tiers"].values() if isinstance(t, dict) for a in t.get("adopt") or ()}
        first = h["first"] if h["first"] is not None and not h["first"] & ours_x265 else None
        for n, r in h["rows"].items():
            c = by.get(n)
            if not c or r["id"] not in (None, c["id"]):
                continue
            if n in guide:
                # a shared name we only rewrote was never proven ours, and one whose conditions aren't as many as we
                # wrote has been written by something else since
                if (r["origin"] == "taken" and n in old) or r["n"] is None or r["n"] != len(c.get("specifications") or []):
                    continue
            elif r["origin"] == "taken" and r["was"] not in guide:
                r = dict(r, origin="unknown", was=None, proof="our name")     # our own name, there from before the record
            rows[n] = r
        if done and first is not None:
            for n in by:
                if n not in rows and n not in first and (n in R["cfs"] or n in old) and (n not in guide or same_as_built(n)):
                    rows[n] = {"origin": "made", "was": None, "at": None, "proof": "oldest backup"}
    tool = tool_names(model, app)
    known, left = set(R["cfs"]) | {a for v in R["adopt"].values() for a in v}, set()
    if done and R.get("mode") != "addon":
        known |= tool                              # a feature switched off long ago still has its formats there
    elif block is None and R.get("mode") == "addon":
        # it left Managed before its first record: ours are still scored, and only here can that be seen. A rank with
        # exactly our conditions, or a proof above, shows it was Managed; then a name only we use is ours. With neither,
        # one that scores waits for an answer (a library with a full Apply on record; else nothing says we were here)
        managed = managed_builds(model, app)
        left = {n for n in (tool | set(old)) & set(by) if n not in R["cfs"]}
        was = any(n in rows or n not in guide and same_as_built(n) for n in left)     # LQ's conditions alone prove nothing
        scored = {fi["name"] for p in live["profiles"] for fi in p["formatItems"] if fi["score"]}
        known |= left if was else left & scored - guide if done else set()
        done = done or was
    for n in sorted(known):
        c = by.get(n)
        if not c or n in rows:
            continue
        # said by the owner. Once ours stands beside it, an old name is somebody else's again
        if n in claim and (n in R["cfs"] or not any(n in v and t in by for t, v in R["adopt"].items())):
            rows[n] = {"origin": "unknown", "was": None, "at": None, "proof": "claimed"}
        elif n in guide:
            # LQ and its two like: ours by the conditions, else the owner is asked (left Managed, and it still scores)
            if n in left and n in old and was:
                if same_as_built(n):
                    rows[n] = {"origin": "unknown", "was": None, "at": None, "proof": "same conditions"}
                elif n in scored:
                    out["ask"].append(n)
        elif (n in R["cfs"] or n in left) and same_as_built(n):
            rows[n] = {"origin": "unknown", "was": None, "at": None, "proof": "same conditions"}
        elif n in declared:
            rows[n] = {"origin": "unknown", "was": None, "at": None, "proof": "your config"}
        elif done and n in tool and (n not in left or was):
            rows[n] = {"origin": "unknown", "was": None, "at": None, "proof": "our name"}
        elif n in R["cfs"] or n in left:
            out["unproven"].append(n)
    if left:
        # the journals that named its profiles may be gone: the ones our formats still score, never a 4K one nobody picked
        mine = {n for n in rows if n not in R["cfs"]}
        out["profiles"].update({str(p["id"]): p["name"] for p in live["profiles"] if any(
            fi["score"] and fi["name"] in mine for fi in p["formatItems"]) and (
                not is_4k_profile(p) or scored_by_name(p["name"], cfg.get("score_profiles")))})
    out["rows"] = {by[n]["id"]: dict({k: v for k, v in r.items() if k != "n"}, name=n, id=by[n]["id"]) for n, r in rows.items()}
    out["unproven"].sort()
    return out


class OwnerBook:
    """what one Apply writes into the record, library by library: the whole block before its first write (so a cut-off
    Apply loses nothing the backups proved), then a row after each format write was read back, the owner's scores before
    they go to 0, and which points went"""

    def __init__(self, model, name, R, live, ops, bdir):
        self.model, self.name, self.ops, self.R, self.proof = model, name, ops, R, os.path.basename(bdir)
        self.bdir = bdir
        own = format_owners(model, name, R, live)
        was = own["block"] or {}
        by = {c["id"]: c for c in live["cfs"]}
        mine = {r["name"] for r in own["rows"].values()}
        self.b = {
            "profiles": {str(p["id"]): p["name"] for p in live["profiles"] if str(p["id"]) in own["profiles"] or (
                not left_out_4k(model.inst(name), p) and any(fi["score"] and fi["name"] in mine for fi in p["formatItems"]))},
            "formats": {r["name"]: self.row(by[i], r) for i, r in own["rows"].items()},
            "beside": copy.deepcopy(was.get("beside") or {}), "rescored": list(was.get("rescored") or []),
            "left": list(was.get("left") or [])}
        for n, v in (ops["owned"]["was"] if ops.get("owned") else {}).items():
            c = next((c for c in live["cfs"] if c["name"] == n), None)
            if c:
                r = self.b["beside"].setdefault(n, {"id": c["id"], "scores": {}})
                r["id"] = c["id"]
                r["scores"].update(v)
        self.save()

    @staticmethod
    def row(cf, r):
        return {"id": cf["id"], "origin": r.get("origin") or "unknown", "was": r.get("was"), "at": r.get("at"),
                "proof": r.get("proof"), "spec": stable_hash(norm(cf))}

    def save(self):
        owners_write(self.model, self.name, self.b)
        owners_keep(self.bdir, self.name, self.b)

    def format(self, cf, was=None):
        """a format written and read back: cf as the arr has it now; was: its name before (None: it is new)"""
        r = self.b["formats"].pop(was, None) if was else None
        if r is None:
            r = {"origin": "taken" if was else "made", "was": was, "at": now().isoformat(timespec="seconds"), "proof": self.proof}
        self.b["formats"][cf["name"]] = self.row(cf, r)
        self.save()

    def gone(self, cf_name):
        if self.b["formats"].pop(cf_name, None) is not None:
            self.save()

    def profile(self, before, after):
        """a profile written and read back: before is {format name: score}"""
        pid, at = str(after["id"]), now().isoformat(timespec="seconds")
        self.b["profiles"][pid] = after["name"]
        # a format of the owner's this setup scores itself (Criterion Collection, a library's bonus list, a pack's
        # format under TRaSH's name with other conditions): their score is kept, and ours beside it, so leaving Managed
        # gives theirs back unless they changed it since
        for fi in after["formatItems"]:
            n = fi["name"]
            if (n in self.R["managed_extra"] or n in self.R["cfs"]) and n not in self.b["formats"] and \
                    before.get(n) != fi["score"]:
                r = self.b["beside"].setdefault(n, {"id": fi["format"], "scores": {}})
                r["id"] = fi["format"]
                r["scores"].setdefault(pid, before.get(n) or 0)
                r.setdefault("ours", {})[pid] = fi["score"]
        new = [{"at": at, "profile": pid, "name": fi["name"], "from": before[fi["name"]], "to": 0}
               for fi in after["formatItems"] if not fi["score"] and before.get(fi["name"])]
        if new:
            keys = {(r["profile"], r["name"]) for r in new}
            self.b["rescored"] = ([r for r in self.b["rescored"] if (r.get("profile"), r.get("name")) not in keys] +
                                  new)[-OWNER_ROWS_MAX:]
        self.save()

    def finish(self):
        """every write of this library is done: what was let go is let go once, and the owner may score it again"""
        if not (self.ops.get("rollout") or {}).get("held"):
            left = {n for v in (self.ops.get("owned") or {}).get("own", {}).values() for n in v}
            self.b["left"] = sorted((set(self.b["left"]) | left) - set(self.R["cfs"]))
            # a score given back is the owner's to change again. After leaving Managed only a pack's own are kept
            for pid, v in (self.ops.get("owned") or {}).get("give", {}).items():
                for r in (self.b["beside"].get(n) for n in v):
                    for k in ("scores", "ours") if r else ():
                        r.get(k, {}).pop(pid, None)
            on = set(self.R["cfs"]) | set(self.R["scores"]) | set(self.R["managed_extra"])
            self.b["beside"] = {n: r for n, r in self.b["beside"].items() if r["scores"] and (
                self.R.get("mode") != "addon" or n in on)}
        self.save()


def rescored_reader(model, n, profs=()):
    """1.1.10: what the score-drift guard leaves out besides the replace label: a function (file, its import row, its
    profile's name, zeroing, pid) -> the points its grab score had from formats an Apply set to 0 since, by the record.
    profs: the library's profiles as they are now, so one renamed since is still the same one (or pid, its number);
    without either, the name it had at the Apply.
    Only formats that still match the file count, so a file that lost its group is held as before. zeroing: {format:
    points} the plan that is asked about sets to 0 itself"""
    kept, live = {}, {str(p["id"]): p.get("name") for p in profs if isinstance(p, dict) and "id" in p}

    def points(f, p, pname, zeroing=None, pid=None):
        if "rows" not in kept:
            d, _why = owners_read(model)
            b = (d or {"libraries": {}})["libraries"].get(n) or {}
            names = live or dict(b.get("profiles") or {})
            kept["rows"] = [(r.get("profile"), names.get(r.get("profile")), r["name"], r["from"], _iso_ts(r.get("at"))) for r in
                            b.get("rescored") or [] if isinstance(r, dict) and isinstance(r.get("name"), str)
                            and _cf_int(r.get("from"))]
        on = {c.get("name") for c in f.get("customFormats") or [] if isinstance(c, dict)}
        got = {name: s for i, prof, name, s, at in kept["rows"] if (i == str(pid) if pid is not None else prof == pname)
               and name in on and at and at > (p[0] or 0)}
        return max(0, sum(dict(got, **(zeroing or {})).values()))
    return points


def owners_restored(model, name, snap, live, bdir):
    """after a Restore wrote every format and profile of a backup back: the record as that backup had it, by name onto
    the numbers the arr gave now. A backup from before the record: none, so the next plan works it out again from the
    backups, where what a Restore wrote proves nothing"""
    b = snap.get("format_owners")
    if not isinstance(b, dict) or not _owner_block_ok(b):
        owners_write(model, name, None)
        owners_keep(bdir, name, None)
        return
    was_cf = {c["name"]: c for c in snap.get("customformat") or []}
    was_p = {str(p.get("id")): p.get("name") for p in snap.get("qualityprofile") or []}
    by, prof = {c["name"]: c for c in live["cfs"]}, {p["name"]: str(p["id"]) for p in live["profiles"]}
    pid = {i: prof[n] for i, n in was_p.items() if n in prof}
    new = {"profiles": {pid[i]: was_p[i] for i in b.get("profiles") or {} if i in pid}, "formats": {}, "beside": {},
           "rescored": [dict(r, profile=pid[r["profile"]]) for r in b.get("rescored") or []
                        if isinstance(r, dict) and r.get("profile") in pid], "left": list(b.get("left") or [])}
    for n, r in (b.get("formats") or {}).items():
        if n in by and n in was_cf and was_cf[n].get("id") == r["id"]:
            new["formats"][n] = dict(r, id=by[n]["id"], spec=stable_hash(norm(by[n])) if r.get("spec") == stable_hash(
                norm(was_cf[n])) else r.get("spec"))
    for n, r in (b.get("beside") or {}).items():
        if n in by:
            new["beside"][n] = {"id": by[n]["id"], "scores": {pid[i]: s for i, s in r["scores"].items() if i in pid}}
            if r.get("ours"):
                new["beside"][n]["ours"] = {pid[i]: s for i, s in r["ours"].items() if i in pid}
    owners_write(model, name, new)
    owners_keep(bdir, name, new)


# ----------------------------------------------------------------- what the owner reads (the plan's text, Changes)
def whose_formats(model, own, held_4k, cfs, profiles, scored_profiles, renames, beside, used_4k, keep, ops, R):
    """ops["whose"]: the facts under WHOSE FORMATS and LEAVING MANAGED. Read only by people: nothing is written from it"""
    name_of = {str(p["id"]): p["name"] for p in profiles}
    scores = {n: [[p["name"], fi["score"]] for p in scored_profiles for fi in p["formatItems"]
                  if fi["name"] == n and fi["score"]] for n in beside}
    block = own["block"] or {}
    owned = ops["owned"]
    row = lambda n: {"name": n, "ours": beside[n], "scores": scores[n]}
    out = {"ours": len(own["rows"]), "yours": len(cfs) - len(own["rows"]),
           "zero": [row(n) for n in sorted(beside) if scores[n] and n not in keep],
           "kept": [row(n) for n in sorted(beside) if scores[n] and n in keep],
           "again": sorted(n for n in owned["was"] if n in (block.get("beside") or {})),
           "renamed": sorted([a, b] for a, b in renames.items()),
           "scored_4k": sorted(set(used_4k)),
           "untouched": sorted(p["name"] for p in profiles if p not in scored_profiles and any(
               fi["score"] for fi in p["formatItems"])),
           "own": [[name_of[i], v] for i, v in sorted(owned["own"].items())],
           "give": [[name_of[i], sorted([n, s] for n, s in v.items())] for i, v in sorted(owned["give"].items())]}
    left = {n for v in owned["own"].values() for n in v}
    # LQ, LQ (Release Title), Repack/Proper in a library an earlier version finished: that version made them, or another
    # tool did. While ours isn't there yet the owner may say they are Optimizearr's: then they are renamed instead
    live, shared = {c["name"] for c in cfs}, shared_names(model)
    out["ask"] = sorted(n for n, t in beside.items() if shared.get(t) == n and t not in live and n not in keep | held_4k) \
        if R["mode"] != "addon" and ops["instance"] in setup_done_libraries(model) else sorted(set(own["ask"]) - keep)
    names = left | {n for v in owned["give"].values() for n in v}
    out["pack_off"] = R["mode"] == "addon" and bool(names) and names <= {
        f["name"] for k in model.d["packs"].values() if isinstance(k, dict) for f in k["formats"]}
    out["taken"] = sorted([r["name"], r["was"]] for r in own["rows"].values()
                          if r["name"] in left and r.get("origin") == "taken" and r.get("was"))
    if out["own"] and R["mode"] == "addon":
        out["stay"] = [[p["name"], p.get("minFormatScore"), p.get("cutoffFormatScore")] for p in profiles
                       if str(p["id"]) in owned["own"]]
    return out


def _few(names, n=8):
    return ", ".join(repr(x) for x in names[:n]) + (f" and {len(names) - n} more" if len(names) > n else "")


OTHER_TOOL_WORDS = ("If another tool (Recyclarr, Configarr, Profilarr, Notifiarr) scores {profiles} too, turn its scores off "
                    "there: its next sync puts these back. Its formats may stay. Recyclarr's reset_unmatched_scores "
                    "also sets ours to 0")


def whose_lines(ops):
    """WHOSE FORMATS and LEAVING MANAGED in the plan's text; nothing for a library where every format is ours or none of
    the owner's does the same job"""
    if ops.get("unproven"):
        return ["  " + unproven_words(ops["instance"], ops)]
    w = ops.get("whose") or {}
    L = []
    if w.get("zero") or w.get("renamed") or w.get("kept") or w.get("scored_4k"):
        L.append(f"  WHOSE FORMATS: ours {w['ours']}; yours, left as they are: {w['yours']}"
                 + (" (written in round 2)" if w.get("held") else ""))
        if w["zero"]:
            profs = sorted({p for r in w["zero"] for p, _s in r["scores"]})
            L.append(f"      SET TO 0 in {_few(profs)}, because ours do the same job (their points would count twice):")
            L += [f"        '{r['name']}'  {max((s for _p, s in r['scores']), key=abs):+,d} -> 0    ours: '{r['ours']}'"
                  for r in w["zero"][:12]]
            if len(w["zero"]) > 12:
                L.append(f"        and {len(w['zero']) - 12} more")
            if w.get("again"):
                L.append(f"      !! SCORED AGAIN since the last Apply: {_few(w['again'])}")
            L.append("      " + OTHER_TOOL_WORDS.format(profiles=_few(profs)))
            L.append("      Leaving Managed puts your scores back")
        for r in w["kept"]:
            L.append(f"      '{r['name']}' keeps its {max((s for _p, s in r['scores']), key=abs):+,d} as you chose (Keep it "
                     f"scored as it is): it adds to '{r['ours']}'")
        if w["renamed"]:
            L.append("      RENAMED, ours, same scores: " + ", ".join(f"'{a}' -> '{b}'" for a, b in w["renamed"]))
        if w["scored_4k"]:
            L.append(f"      {_few(w['scored_4k'])}: ours, but a 4K profile you didn't pick scores it, so it stays as it is "
                     "and a new one is made beside it")
        if w["untouched"]:
            L.append(f"      Not touched: {_few(w['untouched'])} keeps every score it has")
    if w.get("ask"):
        one = len(w["ask"]) == 1
        does = ("goes to 0" if one else "go to 0") if ops.get("mode") == "addon" else \
            f"{'is' if one else 'are'} renamed and no second one is made"
        L.append(f"      {_few(w['ask'])}: earlier versions of Optimizearr made formats of "
                 f"{'this name' if one else 'these names'}. If {'it is' if one else 'they are'} "
                 "not yours or another tool's, press These are Optimizearr's on Changes before you apply: then "
                 f"{'it' if one else 'they'} {does}")
    if w.get("own") or w.get("give"):
        leaving = ops.get("mode") == "addon"
        L.append("  THE PACK IS OFF" if w.get("pack_off") else "  LEAVING MANAGED" if leaving else
                 "  SWITCHED OFF" if w["own"] else "  YOUR SCORES BACK")
        for p, names in w["own"]:
            L.append(f"      {plural_n(len(names), 'score')} of ours -> 0 in '{p}': {_few(names)}. The formats stay; delete "
                     "them in the app if you like")
        for p, rows in w["give"]:
            why = "as before the pack" if w.get("pack_off") else "as before Managed" if leaving else \
                "as you chose (Keep it scored as it is)"
            L.append(f"      back in '{p}', {why}: " + ", ".join(f"'{n}' {s:+,d}" for n, s in rows[:12])
                     + (f" and {len(rows) - 12} more" if len(rows) > 12 else ""))
        for p, lo, until in w.get("stay") or []:
            L.append(f"      STAY AS THEY ARE in '{p}': minimum score {lo}, until score {until}, the upgrade step and the "
                     "merged qualities. To go all the way back: Undo an apply -> Restore")
        if w.get("taken"):
            L.append(f"      !! {plural_n(len(w['taken']), 'format')} had another name before Optimizearr rewrote "
                     f"{'it' if len(w['taken']) == 1 else 'them'}: " + ", ".join(
                         f"'{n}' (was '{was}')" for n, was in w["taken"][:8]) + ". Only a Restore brings those back")
    return L


def read_only_stays(model, name, live):
    """a library set to Read only while our scores were still in it: Read only writes nothing, so they stay. By the
    record alone -> notes for the plan"""
    d, _why = owners_read(model)
    b = (d or {"libraries": {}})["libraries"].get(name) or {}
    ours = {r["id"] for r in (b.get("formats") or {}).values()}
    n = {p["name"]: sum(1 for fi in p["formatItems"] if fi["score"] and fi["format"] in ours)
         for p in live["profiles"] if str(p["id"]) in (b.get("profiles") or {})}
    n = {p: k for p, k in n.items() if k}
    if not n:
        return []
    return [f"{plural_n(sum(n.values()), 'score')} of ours stay in {_few(sorted(n))}: Read only writes nothing. To take "
            "them back, and give yours back, first set this library to Language guards only and press Apply, then set "
            "Read only"]


def unproven_words(name, ops, mark=True):
    """why a library plans nothing: a name of ours nothing proves, or a record that can't be read"""
    u, app = ops["unproven"], APP_LABEL.get(ops.get("app"), "the app")
    head = ("!! " if mark else "") + f"{name}: nothing planned. "
    if u.get("profiles"):
        p = u["profiles"]
        now_ = p.get("now") or {}
        return head + "; ".join(
            f"{words} ({k} in the config file) name {'a profile' if len(p[k]) == 1 else 'profiles'} {app} doesn't have: " + ", ".join(
                repr(n) + (f" (it is called {now_[n]!r} now)" if n in now_ else "") for n in p[k])
            for k, words in (("score_profiles", "The profiles to score"), ("quality_profiles", "The quality profile settings"))
            if p.get(k)) + (
            f". Its profiles: {', '.join(map(repr, p.get('have') or [])) or 'none'}. Pick the profile again on Settings → "
            f"Libraries, or give it its old name back in {app}, then run plan again")
    if u.get("broken"):
        return head + (f"The record of whose formats these are ({OWNERS_FILE} in the state folder) can't be used "
                       f"({u['broken']}). Put it back from a backup of that folder, or remove it: the next plan then takes "
                       "the copy kept with the newest backup. An old score of yours that no backup holds stays at 0")
    names, one = u["names"], len(u["names"]) == 1
    return head + (f"{_few(names, 4)} {'has the name of one' if one else 'have the names'} of our formats, but nothing shows "
                   f"we made {'it and its' if one else 'them and their'} conditions differ. If "
                   f"{'it is' if one else 'they are'} Optimizearr's: press These are Optimizearr's on Changes to apply (or name "
                   f"{'it' if one else 'them'} in the library's claim_formats). If another tool or you made "
                   f"{'it' if one else 'them'}: rename {'it' if one else 'them'} in {app}, then run plan again")
