# Part of arrtool.py: arrtool.py runs this file into its own namespace, in the order its PARTS list gives, so
# every part's names are arrtool's (arrtool.X, mock.patch("arrtool.X")). Not a module of its own: don't import it.
# ================================================================= 1.2.0: search by the owner's own scores (own_score)
# For libraries that keep their own custom formats: Language guards only, Managed (4K), Managed (anime), and Read only
# libraries in sweep.protected_libraries. Never a Managed library (it has the x264 and cf_score kinds). The owner sets a
# number per library (sweep.own_score_under) and searches a day (sweep.lanes.own_score, 0 by default); without both
# nothing is searched. Only today's search commands are sent, through Client._sweep_search_write on a Read only library.
# own_score_holds has every rule that stops the same release from coming in again and again: the counts, the preview
# and the search all ask it, so they say the same. What sweep.py itself needs (own_score_numbers, own_score_ok,
# own_score_note, own_score_gained) is there, and it finds own_score_targets in LANE_TARGETS.
OWN_SCORE_LIMIT = 1_000_000              # a number further from 0 than this is a typing mistake
OWN_REST_DAYS = 90                       # a round that gained nothing rests this long; the second one stays off
OWN_ROUNDS_MAX = 2
OWN_PARSE_MAX = 200                      # release names asked for (GET /parse) in one library at a time: the rest next time
OWN_PARSE_LOOK = 10                       # ... and when a title's page opens: past it the page says it isn't known yet
OWN_PARSE_NO_DAYS = 7                    # a page takes "another title's name" from this file for so long; the search asks again
OWN_PARSE_KEEP = 5000
OWN_PARSE_FILE = "own-score-parse.json"
OWN_STEPS = 4                            # round numbers the counts show
OWN_NAMES = 5                            # titles shown under a count
OWN_EPISODES = 2                         # an episode search holds this many: more is a season search
OWN_GROUP_RX = re.compile(r"\{[^{}]*release[ ._-]group[^{}]*\}", re.I)
OWN_NAMING_FIELDS = {"": "standardMovieFormat", "standard": "standardEpisodeFormat", "daily": "dailyEpisodeFormat",
                     "anime": "animeEpisodeFormat"}
# the rules' classes in the owner's words (the guards of the other kinds: SWEEP_GUARD_WORDS)
OWN_HOLD_WORDS = {
    "names": "the library's file names don't keep the release group",
    "upgrades_off": "upgrades are off in the profile",
    "no_scores": "the profile gives no format a positive score",
    "number": "the number is above the profile's until score",
}


def own_score_check(sw):
    """the config check of sweep.own_score_under: its shape only (whether a profile can reach it is the plan's)"""
    v = sw.get("own_score_under")
    if v is not None and not (isinstance(v, dict) and all(
            k.startswith("_") or (INSTANCE_NAME_RX.match(k) and _cf_int(x) and abs(x) <= OWN_SCORE_LIMIT)
            for k, x in v.items())):
        die('config: sweep.own_score_under maps a library to a whole number: files that score under it are searched, '
            'e.g. {"radarr-4k": 1600}')


def own_score_naming(cli, app):
    """rule 1: {series type ("" for a movie): why its file names may lose the release group, "" when they keep it}"""
    kinds = [k for k in OWN_NAMING_FIELDS if (k == "") == (app == "radarr")]
    who = app.capitalize()
    try:
        cur = cli.get("/config/naming")
    except Exception:                                   # noqa: BLE001
        cur = None
    if not isinstance(cur, dict):
        return dict.fromkeys(kinds, f"{who}'s naming settings weren't read, so it isn't known whether file names keep "
                                    "the release group")
    if cur.get("renameMovies" if app == "radarr" else "renameEpisodes") is not True:
        return dict.fromkeys(kinds, f"{who} doesn't rename files here, so a file name may have no release group")
    return {k: "" if OWN_GROUP_RX.search(str(cur.get(OWN_NAMING_FIELDS[k]) or "")) else
            f"{who}'s file name format{f' for {k} series' if k else ''} has no {{Release Group}}: a new file would lose "
            "its group's score" for k in kinds}


class OwnParse:
    """what a release's name scores in this library today (GET /parse, read only), kept in state/own-score-parse.json
    until the library's formats or their scores change"""

    def __init__(self, model, n, cli, plist, look=False):
        self.model, self.n, self.cli, self.left, self.changed = model, n, cli, OWN_PARSE_LOOK if look else OWN_PARSE_MAX, False
        self.look, self.short = look, False              # short: a page's look had more names than it may ask for
        try:
            cfs = cli.get("/customformat")
        except Exception:                               # noqa: BLE001
            cfs = None
        self.fp = hashlib.sha256(json.dumps([cfs, [[p.get("id"), p.get("formatItems")] for p in plist]],
                                            sort_keys=True).encode()).hexdigest()[:16] if isinstance(cfs, list) else None
        kept = self._load().get(n)
        self.got = dict(kept["got"]) if isinstance(kept, dict) and self.fp and kept.get("fp") == self.fp and \
            isinstance(kept.get("got"), dict) else {}

    def _load(self):
        d = read_json_quiet(state_path(self.model, OWN_PARSE_FILE))
        return d["libraries"] if isinstance(d, dict) and isinstance(d.get("libraries"), dict) else {}

    def score(self, release, it, app):
        """-> its score, or None when it isn't known (no answer, another title, or asked for too many this time)"""
        if not release or self.fp is None:
            return None
        k = f"{it['id']}:{it.get('qualityProfileId')}:{release}"
        if _cf_int(self.got.get(k)):
            return self.got[k]
        no = self.got.get(k)
        if self.look and isinstance(no, dict) and _plain_int(no.get("no")) and 0 <= time.time() - no["no"] < OWN_PARSE_NO_DAYS * 86400:
            return None
        if self.left <= 0:
            self.short = True
            return None
        self.left -= 1
        try:
            res = self.cli.get("/parse?title=" + urllib.parse.quote(release))
        except Exception:                               # noqa: BLE001
            return None
        if not isinstance(res, dict):
            return None
        hit = res.get("movie" if app == "radarr" else "series")
        if not isinstance(hit, dict) or hit.get("id") != it["id"] or not _cf_int(res.get("customFormatScore")):
            self.got[k], self.changed = {"no": int(time.time())}, True
            return None                                 # /parse scores a name only for the title it matches
        self.got[k], self.changed = res["customFormatScore"], True
        return self.got[k]

    def save(self):
        if not self.changed:
            return
        libs = self._load()
        libs[self.n] = {"fp": self.fp, "got": dict(list(self.got.items())[-OWN_PARSE_KEEP:])}
        try:
            write_json_atomic(state_path(self.model, OWN_PARSE_FILE), {"schema": 1, "libraries": libs})
        except OSError as e:
            print(f"  {OWN_PARSE_FILE} not written: {e}")


def own_score_known(ctx, item_id, f):
    """the import a file came from when its score then is known, else None (rule 3's "unknown past")"""
    p = file_provenance(ctx["prov"], item_id, f)
    return p if p and _cf_int(p[1]) else None


def own_score_holds(ctx, it, f, under, m=None, now_ts=None):
    """every reason why a file isn't searched for under the number `under`: [(class, words), ...], [] when it may be.
    ctx: own_score_read's; m: the title's (season's) sweep-meta.json entry. In order: the library's names (rule 1), the
    profile (rule 5), a round that gained nothing (rule 4), what the release scored when it was grabbed (rules 2 and 3),
    then the guards of the other kinds (rule 6)"""
    now_ts, app = now_ts or time.time(), ctx["app"]
    prof = ctx["pfull"].get(it.get("qualityProfileId")) or {}
    fs = f.get("customFormatScore")
    out = []
    why = ctx["naming"].get("" if app == "radarr" else str(it.get("seriesType") or "standard"),
                            "its series type isn't known, so neither is its file name format")
    if why:
        out.append(("names", why))
    if prof.get("upgradeAllowed") is not True:
        out.append(("upgrades_off", "its profile has upgrades turned off, or wasn't read"))
    if not any(s > 0 for s in _profile_scores(prof).values()):
        out.append(("no_scores", "its profile gives no custom format a positive score: no release can score higher"))
    cut = prof.get("cutoffFormatScore")
    if not _cf_int(cut) or under > cut:
        out.append(("number", f"the number {under:,} is above its profile's until score"
                              + (f" ({cut:,})" if _cf_int(cut) else "") + f": {app.capitalize()} stops upgrading there"))
    own = m.get("own") if isinstance(m, dict) and isinstance(m.get("own"), dict) else {}
    if (own.get("next") or 0) > now_ts:
        d = datetime.datetime.fromtimestamp(min(own["next"], SNOOZE_FOREVER))
        out.append(("gained", "two rounds brought nothing that scores higher: off until you press Stop skipping"
                    if own["next"] >= SNOOZE_FOREVER else
                    f"the last round brought nothing that scores higher: rests until {d:%b} {d.day}"))
    if ctx["prov"] is None:
        out.append(("unread", "the grab history wasn't read, so it isn't known what its release scored; held until it "
                              "can be read"))
    elif own_score_known(ctx, it["id"], f) is None:
        if f.get("id") in (own.get("once") or []):
            out.append(("once", "it isn't known where this file came from, and it was searched once already"))
    elif not _cf_int(fs) or own_score_known(ctx, it["id"], f)[1] > fs:
        p = own_score_known(ctx, it["id"], f)
        # the name it was grabbed by: the download client's can lack the group, and then says nothing of the release
        today = ctx["parse"].score(p[6] if p[2] != "manual" else p[4], it, app)
        if today is None or not _cf_int(fs) or today > fs:
            out.append(("grabbed", f"its release scored {p[1]:,} when it was grabbed and the file scores "
                        + (f"{fs:,}" if _cf_int(fs) else "nothing readable") + " now: the same release would come in again"
                        + ("" if today is not None else " (what that release scores today isn't known yet)")))
    return out + [h for h in hold_reasons(None, [f], [f], [f], prof, prof.get("name") or "", ctx, app, it["id"])
                  if h[0] != "unread"]


def own_score_read(model, n, cli, app, sw, index, only=None, look=False):
    """one library as this kind sees it (GETs only) -> ctx: "titles", [(its record, [its files with a score])] of the
    monitored titles the tag rules and sweep.skip_keep leave in, and what own_score_holds needs. Sonarr takes one read a
    series. index: read_provenance's for this library (None: not read). only: one title's id"""
    base = "/movie" if app == "radarr" else "/series"
    got = [cli.get(f"{base}/{only}")] if only is not None else cli.get(base)
    plist = cli.get("/qualityprofile")
    if not isinstance(plist, list) or not isinstance(got, list):
        raise RuntimeError("its titles or quality profiles weren't read")
    plist = [p for p in plist if isinstance(p, dict) and "id" in p]
    tsets = sweep_tag_sets(cli, sw)                     # raises when tags are set and can't be read: nothing is searched
    pfull = {p["id"]: p for p in plist}
    items, leaving = [], []
    for it in got:
        if not isinstance(it, dict) or not _plain_int(it.get("id")) or not it.get("monitored") or \
                (app == "radarr" and not it.get("hasFile")) or tag_skip(it.get("tags"), tsets, OWN_SCORE):
            continue
        if leaving_profile(model.inst(n), (pfull.get(it.get("qualityProfileId")) or {}).get("name")):
            leaving.append(it)
            continue
        if sw.get("skip_keep") and variant_of((pfull.get(it.get("qualityProfileId")) or {}).get("name") or "") == "Keep":
            continue
        items.append(it)
    if only is None:
        say_leaving(n, leaving, OWN_SCORE)
    ctx = {"app": app, "cli": cli, "sw": sw, "pfull": pfull, "prov": index, "compact_names": set(),
           "naming": own_score_naming(cli, app), "parse": OwnParse(model, n, cli, plist, look),
           "label_cost": label_cost_reader(model, n, app, None), "rescored": rescored_reader(model, n, plist),
           **sweep_holds_on(model, sw, n)}
    if app == "radarr":
        files = {f.get("movieId"): [f] for f in scored_movie_files(cli, [it["id"] for it in items]).values()}
    else:
        files = {}
        for it in items:
            fl = cli.get(f"/episodefile?seriesId={it['id']}")
            if not isinstance(fl, list):
                raise RuntimeError("a series' files weren't read")
            on = {s.get("seasonNumber") for s in it.get("seasons") or [] if isinstance(s, dict) and s.get("monitored")}
            files[it["id"]] = [f for f in fl if isinstance(f, dict) and f.get("seasonNumber") in on and
                               not (sw.get("skip_specials") and f.get("seasonNumber") == 0)]
    ctx["titles"] = [(it, files.get(it["id"]) or []) for it in items]
    return ctx


def _own_seasons(app, files):
    """{season ("" for a movie): its files}"""
    out = collections.defaultdict(list)
    for f in files:
        out["" if app == "radarr" else f.get("seasonNumber")].append(f)
    return out


def _own_under(f, under):
    return _cf_int(f.get("customFormatScore")) and f["customFormatScore"] < under


# ---------------------------------------------------------------- the targets
OWN_LEFT_OUT = ("names", "upgrades_off", "no_scores", "number")      # a whole library's or profile's: counted, no rows


def own_score_judge(m, now_files, now_ts):
    """rule 4, on a sweep-meta.json entry in place: once a search has ended and files came in, the lowest score of the
    files that came against the lowest of those they replaced, by what they score now. No gain: a rest of OWN_REST_DAYS,
    and at OWN_ROUNDS_MAX in a row until the owner presses Stop skipping. now_files: {"" for a movie, else an episode's
    id: its file}"""
    own = m.get("own") if isinstance(m, dict) else None
    was = own.get("files") if isinstance(own, dict) else None
    if not isinstance(was, dict) or not was or m.get("pending"):
        return
    came = [(old[1], now_files[k].get("customFormatScore")) for k, old in was.items()
            if k in now_files and now_files[k].get("id") != old[0]]
    if not came or not all(_cf_int(b) for _a, b in came):
        return
    own.pop("files")
    if min(b for _a, b in came) > min(a for a, _b in came):
        own["rounds"] = 0
        return
    own["rounds"] = (own.get("rounds") or 0) + 1
    own["next"] = SNOOZE_FOREVER if own["rounds"] >= OWN_ROUNDS_MAX else int(now_ts + OWN_REST_DAYS * 86400)


def own_score_targets(model, clients, sw, meta, prov=None, now_ts=None, only=None, notes=None, look=None):
    """the own_score lane's rows (as sweep_targets') in each library with a number. A file its own rules hold (or a guard)
    is a held row; a library or profile that can't be searched has no rows, and is said. Reads only; meta is changed in
    memory (own_score_judge), only the sweep saves it. only: (library, title id) for Why not; notes: a list that gets, in
    words, why it has no row for that title's files; look: a dict for a title's page, which asks for few release names:
    "short" in it when that wasn't enough to tell"""
    now_ts, rows, prov = now_ts or time.time(), [], prov or {}
    for n, under in own_score_numbers(sw).items():
        if n not in clients or (only and n != only[0]):
            continue
        cli, app = clients[n][:2]
        if app not in ("radarr", "sonarr") or not own_score_ok(model, n, sw):
            print(f"  {n}: own_score left out: it is for libraries with their own formats (Language guards only, 4K, "
                  "anime, or Read only and in sweep.protected_libraries)")
            continue
        index = prov[n] if n in prov else read_provenance(model, {n: clients[n]}, sw, now_ts, always=True).get(n)
        try:
            ctx = own_score_read(model, n, cli, app, sw, index, only[1] if only else None, look is not None)
            left, got = collections.Counter(), []
            for it, files in ctx["titles"]:
                got += _own_title_rows(ctx, n, it, files, under, meta, now_ts, left)
        except Abort:
            raise
        except Exception as e:                          # noqa: BLE001  one library's read error leaves only it out
            print(f"  {n}: own_score skipped ({redact(str(e))[:80]})")
            continue
        ctx["parse"].save()
        if look is not None and ctx["parse"].short:
            look["short"] = True
        rows += got
        if left and only and notes is not None:
            notes.append(f"it scores under your number ({under:,}), but that search leaves it out: "
                         + "; ".join(own_score_class_words(k) for k in left))
        if left and not only:
            print(f"  {n}: own_score leaves out {sum(left.values())} file(s) under {under:,}: {own_score_why_words(left)}")
    return rows


LANE_TARGETS[OWN_SCORE] = own_score_targets


def _own_title_rows(ctx, n, it, files, under, meta, now_ts, left):
    app, rows, eps_of = ctx["app"], [], None

    def episodes(f):
        nonlocal eps_of
        if eps_of is None:                              # one read a series, only when a season is looked at
            got = ctx["cli"].get(f"/episode?seriesId={it['id']}")
            if not isinstance(got, list):
                raise RuntimeError("a series' episodes weren't read")
            eps_of = collections.defaultdict(list)
            for e in got:
                if isinstance(e, dict) and _plain_int(e.get("id")) and e.get("episodeFileId") and e.get("monitored"):
                    eps_of[e["episodeFileId"]].append(e)
        return eps_of.get(f.get("id")) or []
    for sn, part in sorted(_own_seasons(app, files).items(), key=lambda kv: str(kv[0])):
        m = meta.get(f"{n}:{it['id']}:{sn}")
        m = m if isinstance(m, dict) else {}
        low = [f for f in part if _own_under(f, under)]
        if isinstance(m.get("own"), dict) and m["own"].get("files"):
            own_score_judge(m, {"": part[0]} if app == "radarr" else
                            {str(e["id"]): f for f in part for e in episodes(f)}, now_ts)
        if app == "sonarr":
            low = [f for f in low if episodes(f)]       # an unmonitored episode is never searched
        if not low:
            continue
        holds = {f["id"]: own_score_holds(ctx, it, f, under, m, now_ts) for f in low}
        wide = next((c for c, _w in holds[low[0]["id"]] if c in OWN_LEFT_OUT), None)
        if wide:
            left[wide] += len(low)
            continue
        free = [f for f in low if not holds[f["id"]]]
        pick = free or low
        row = {"instance": n, "app": app, "id": it["id"], "title": it.get("title") or "?", "year": it.get("year"),
               "season": sn, "gbh": 0, "lane": OWN_SCORE, "gain": 0, "path": None, "tmdb": it.get("tmdbId")}
        few = ""
        if app == "radarr":
            row.update(path=low[0].get("path"), last_search=it.get("lastSearchTime"))
            files_ = {"": low[0]}
        else:
            es = {e["id"]: (e, f) for f in pick for e in episodes(f)}
            if len(es) > OWN_EPISODES and (not free or any(
                    c != "until" for f in part for c, _w in own_score_holds(ctx, it, f, under, m, now_ts))):
                # a season search would also bring the held files' releases again: a few episodes at a time, by id
                few = f", {OWN_EPISODES} episodes at a time: the season has files that are held"
                es = dict(sorted(es.items(), key=lambda x: (x[1][0].get("lastSearchTime") or "", x[0]))[:OWN_EPISODES])
            files_ = {str(i): f for i, (_e, f) in es.items()}
            row.update(tvdb=it.get("tvdbId"), episodes=sorted(es), anime=it.get("seriesType") == "anime",
                       last_search=min((e.get("lastSearchTime") or "") for e, _f in es.values()) or None)
        took = list({f["id"]: f for f in files_.values()}.values())
        score = min(f["customFormatScore"] for f in took)
        row.update(score=score, files=sorted(f["id"] for f in took), file_ids=file_id_list(part),
                   reason=f"scores {score:,}, under your number {under:,}"
                          + (f" ({len(row['episodes'])} episode(s){few})" if app == "sonarr" else ""),
                   own_files={k: [f["id"], f["customFormatScore"]] for k, f in files_.items()},
                   own_once=sorted(f["id"] for f in took if own_score_known(ctx, it["id"], f) is None))
        if not free:
            by = {}
            for f in low:
                for c, w in holds[f["id"]]:
                    by.setdefault(c, w)
            hs = [[c, w] for c, w in by.items()]
            row.update(guard=hs[0][0], guard_why=hs[0][1], holds=hs, files_fp=files_fp(part), files_n=len(part),
                       files_names=[_base_name(f.get("relativePath") or f.get("path") or "")[:200]
                                    for f in part[:SWEEP_ALLOW_NAMES]])
        rows.append(row)
    return rows


# ---------------------------------------------------------------- the counts (nothing is searched)
def own_score_steps(scores):
    """up to four round numbers from a library's own scores, each with more files under it than the one before"""
    s = sorted(scores)
    if not s:
        return []
    span = s[int(len(s) * 0.95) if len(s) > 1 else 0] - s[int(len(s) * 0.05)] or s[-1] - s[0] or 1
    unit = next(u * 10 ** e for e in range(8) for u in (1, 2, 5) if u * 10 ** e * 20 >= span)
    out, last = [], 0
    for q in range(1, OWN_STEPS + 1):
        n = (s[min(len(s) - 1, len(s) * q // (OWN_STEPS + 1))] // unit + 1) * unit
        k = sum(x < n for x in s)
        if k > last:
            out.append(n)
            last = k
    return out


def own_score_count(ctx, n, under, meta, now_ts=None):
    """one number's count in one library: {"under", "files" (scoring under it), "held", "why": {class: files}, "searches"
    (titles, or seasons, a round would search), "titles": a few of those}"""
    files = held = 0
    why, todo = collections.Counter(), {}
    for it, fs in ctx["titles"]:
        for sn, part in _own_seasons(ctx["app"], fs).items():
            m = meta.get(f"{n}:{it['id']}:{sn}")
            for f in part:
                if not _own_under(f, under):
                    continue
                files += 1
                hs = own_score_holds(ctx, it, f, under, m, now_ts)
                if hs:
                    held += 1
                    why[hs[0][0]] += 1
                else:
                    todo[it["id"], sn] = {"id": it["id"], "season": sn, "title": it.get("title") or "?",
                                          "year": it.get("year")}
    return {"under": under, "files": files, "held": held, "why": dict(why.most_common()), "searches": len(todo),
            "titles": list(todo.values())[:OWN_NAMES]}


def own_score_report(model, clients, sw, meta, now_ts=None):
    """the search report's counts: {library: {"app", "files" (with a score), "under": the owner's number or None,
    "steps": [own_score_count for four round numbers], "mine": the count for the owner's number} or {"error": why}} for
    each library this kind may look at. Reads only"""
    out, nums = {}, own_score_numbers(sw)
    libs = {n: c for n, c in clients.items() if c[1] in ("radarr", "sonarr") and own_score_ok(model, n, sw)}
    prov = read_provenance(model, libs, sw, now_ts, always=True) if libs else {}
    for n, (cli, app, *_) in libs.items():
        try:
            ctx = own_score_read(model, n, cli, app, sw, prov.get(n))
        except Exception as e:                          # noqa: BLE001  one library's read error is said, never a 0
            out[n] = {"app": app, "under": nums.get(n), "error": redact(str(e))[:160]}
            continue
        scores = [f["customFormatScore"] for _it, fs in ctx["titles"] for f in fs if _cf_int(f.get("customFormatScore"))]
        out[n] = {"app": app, "files": len(scores), "under": nums.get(n),
                  "steps": [own_score_count(ctx, n, x, meta, now_ts) for x in own_score_steps(scores)],
                  "mine": own_score_count(ctx, n, nums[n], meta, now_ts) if n in nums else None}
        ctx["parse"].save()
    return out


def own_score_round_words(searches, per_day):
    """how long one round takes at the chosen searches a day, in a sentence"""
    if not searches:
        return "Nothing to search."
    what = f"{searches:,} search{'' if searches == 1 else 'es'}"
    if not per_day:
        return f"One round is {what}. It is off: at 5 a day it would take about {plural_days(searches, 5)}."
    return f"One round is {what}: about {plural_days(searches, per_day)} at {per_day:,} a day."


def plural_days(searches, per_day):
    d = -(-searches // per_day)
    return f"{d:,} day{'' if d == 1 else 's'}"


def own_score_class_words(k):
    """a reason's class (own_score_holds) in the owner's words"""
    return OWN_HOLD_WORDS.get(k) or SWEEP_GUARD_WORDS.get(k, k)


def own_score_why_words(why):
    """{class: files} -> "12: upgrades are off in the profile; 3: hand-picked" """
    return "; ".join(f"{v:,}: {own_score_class_words(k)}" for k, v in (why or {}).items())


def print_own_score(rep, per_day):
    """the search report's counts, in the terminal"""
    for n, v in (rep or {}).items():
        if v.get("error"):
            print(f"own scores, {n}: not read ({v['error']})")
            continue
        print(f"own scores, {n}: {v['files']:,} monitored file(s) with a score; your number: "
              + (f"{v['under']:,}" if v.get("under") is not None else "not set"))
        for c in v["steps"] + ([v["mine"]] if v.get("mine") else []):
            print(f"  under {c['under']:,}: {c['files']:,} file(s), {c['held']:,} held"
                  + (f" ({own_score_why_words(c['why'])})" if c["why"] else "")
                  + (f". {own_score_round_words(c['searches'], per_day)}" if c["files"] else ""))
