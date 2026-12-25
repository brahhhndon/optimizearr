# Part of arrtool.py: arrtool.py runs this file into its own namespace, in the order its PARTS list gives, so
# every part's names are arrtool's (arrtool.X, mock.patch("arrtool.X")). Not a module of its own: don't import it.
# ================================================================= setup preview (1.2.0; only reads)
# What the setup wizard's Review step says about the owner's files before Save: how many sit on which rank, and how many
# x265 files a ranked encoder made that their name keeps off it. The wizard writes the config Save would write to a
# folder of its own and names it with --config. A Radarr or Sonarr that has none of Optimizearr's formats yet can't say
# how a file would score, so each name is scored here, offline, with the formats that config builds, as the Ladder's
# file counts do. GETs only, with a client that can't write; the one file written is --out.
SETUP_PREVIEW_RANKS = 60             # ranks one library's answer holds
# the causes (mismatch_cause) that are about the file's name; "no_tier_match" isn't
SETUP_PREVIEW_NAME_CAUSES = ("scores_as_x264", "no_release_name", "name_lacks_group")


def setup_preview_files(app, cli, wanted):
    """([(item, file)] in the profiles `wanted` scores, how many files are in other profiles)"""
    profs = {p.get("id"): p.get("name") for p in cli.get("/qualityprofile") or [] if isinstance(p, dict)}
    out, other = [], 0
    for it in cli.get("/movie" if app == "radarr" else "/series") or []:
        if not isinstance(it, dict) or it.get("id") is None:
            continue
        scored = scored_by_name(profs.get(it.get("qualityProfileId")), wanted)
        if app == "radarr":
            files = [it["movieFile"]] if isinstance(it.get("movieFile"), dict) else []
        elif scored and (it.get("statistics") or {}).get("episodeFileCount", 1):
            files = [f for f in cli.get(f"/episodefile?seriesId={it['id']}") or [] if isinstance(f, dict)]
        else:
            files = []
            k = (it.get("statistics") or {}).get("episodeFileCount")
            other += k if isinstance(k, int) else 0
        if scored:
            out += [(it, f) for f in files]
        elif app == "radarr":
            other += len(files)
    return out, other


def setup_preview_counts(model, name, app, pairs):
    """{"files", "of", "ranks": [[rank, files], best first], "name_costs", "causes": {cause: files}} for one Managed
    library's (item, file) pairs, scored offline with the formats `model` builds"""
    model = library_model(model, name)
    b = Builder(model, name)
    R = b.build()
    tier_names = set(R["tier_cf"].values())
    pairs = [(it, f) for it, f in pairs if isinstance(f.get("size"), (int, float)) and not isinstance(f["size"], bool)]
    m = ladder_file_matches(model, name, [snapshot_file(it, f, {}) for it, f in pairs], built=(b, R))
    ranks, causes = collections.Counter(), collections.Counter()
    for (i, _prof), (_it, f) in zip(m["files"], pairs):
        names = m["sets"][i]
        ranks[ladder_row_label(names, R)] += 1
        if tool_set_label(model, f.get("releaseGroup")):
            continue
        bad, _tier, x264hit = file_misscored(model, tier_names, dict(f, customFormats=[{"name": n} for n in names]))
        if bad:
            c = mismatch_cause(app, {"sceneName": f.get("sceneName"), "path": f.get("relativePath") or f.get("path"),
                                     "x264_formats": sorted(x264hit), "group": f.get("releaseGroup")})
            if c in SETUP_PREVIEW_NAME_CAUSES:
                causes[c] += 1
    scores = R.get("scores") or {}
    rows = sorted(ranks.items(), key=lambda kv: ladder_key(kv[0], kv[1], scores))
    return {"files": len(m["files"]), "of": m["of"], "ranks": [[k, v] for k, v in rows[:SETUP_PREVIEW_RANKS]],
            "name_costs": sum(causes.values()), "causes": dict(causes)}


def cmd_setup_preview(model, args):
    """read-only: for each Managed library of the config, its files by rank and those whose name costs them score, as
    JSON in --out. Written again after each library, so a run that is stopped leaves the ones it finished"""
    names = [n for n, i in (model.c.get("instances") or {}).items() if isinstance(i, dict) and i.get("mode") == "tiered"]
    os.environ[INTERACTIVE_ENV] = "1"         # someone waits on the page: a library that is down is said at once
    out = {"at": now().isoformat(timespec="seconds"), "libraries": {}}
    write_json_atomic(args.out, out)
    for n in names:
        row = {"error": None}
        try:
            model.discover_only = [n]
            try:
                disc = discover(model)
            finally:
                model.discover_only = None
            if n not in disc:
                raise RuntimeError("not found")
            base, st = _status_v3_or_v1(disc[n][0], disc[n][1], n)
            app = str(st.get("appName") or "").lower()
            if app != model.inst(n)["app"]:
                raise RuntimeError(f"answers as {app or 'another app'}")
            cli = Client(base, disc[n][1], app, n, True, retry_waits=[], timeout=30)
            pairs, other = setup_preview_files(app, cli, model.inst(n).get("score_profiles") or [])
            row.update(setup_preview_counts(model, n, app, pairs), app=app, other=other)
        except (Abort, Exception) as e:         # noqa: BLE001  said on the page instead of a traceback
            row["error"] = redact(str(e))[:160]
        out["libraries"][n] = row
        write_json_atomic(args.out, out)
        print(f"  {n}: {'not read' if row['error'] else 'read'}", flush=True)
    return 0


UI_EXTRA_CMDS["setup-preview"] = cmd_setup_preview
