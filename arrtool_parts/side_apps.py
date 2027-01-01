# Part of arrtool.py: arrtool.py runs this file into its own namespace, in the order its PARTS list gives, so
# every part's names are arrtool's (arrtool.X, mock.patch("arrtool.X")). Not a module of its own: don't import it.
# ================================================================= Force import
# A download the arr blocked only because it thinks the main file is a sample, or because it matched the title by id
# (MatchedToMovieById / MatchedToSeriesById): ask the arr to import it as the arr itself matched it (its own movie, or
# its own series and episodes: never another title, that is import-as). One ManualImport command in copy mode (a
# hardlink or a copy: the download is never moved or deleted), at most FORCE_IMPORT_MAX files, behind a danger
# confirm that lists each file and its target, journaled first. Refused on a protected library, for a file with any
# other rejection, a "sample" under FORCE_IMPORT_SAMPLE_MIN_MB (a real sample), and for a Usenet download unless its
# download client in the arr is known to have Remove Completed off (the arr would then delete the job's files after
# the import). 1.2.1: the arr deletes the title's current file BEFORE it copies the new one in, and it calls a broken file
# "Sample" (runtime 0 or too short) or "Unable to determine if file is a sample" (nothing readable in it). So a sample is
# refused over a file the library has, and any other file it replaces is named on the confirm page (tried on real apps).
# Undo: none here (delete the imported file in the arr: Delete the file).
FORCE_IMPORT_ACTIONS = ("force-import",)
FORCE_IMPORT_REASONS = ("Sample", "SampleIndeterminate", "MatchedToMovieById", "MatchedToSeriesById")
FORCE_IMPORT_SAMPLE_REASONS = ("Sample", "SampleIndeterminate")
FORCE_IMPORT_SAMPLE_MIN_MB = 300
FORCE_IMPORT_KEY_RX = re.compile(r"^[0-9a-f]{16}\Z")


def force_import_item(it, app, rec=None):
    """one /manualimport item -> (entry, why): the ManualImport entry when its only rejections are a sample or an
    id match and it carries the arr's own match (rec: the queue record, whose title it must be); else why not"""
    names = [import_reason_name(rj) or str((rj or {}).get("reason") or "rejected")[:80]
             for rj in it.get("rejections") or []]
    other = [n for n in names if n not in FORCE_IMPORT_REASONS]
    if other:
        return None, "Radarr/Sonarr also says: " + "; ".join(other[:3])
    if not names:
        return None, "nothing blocks it: Radarr/Sonarr imports it itself"
    size = it.get("size") if _qb_num(it.get("size")) else 0
    if any(n in FORCE_IMPORT_SAMPLE_REASONS for n in names) and size < FORCE_IMPORT_SAMPLE_MIN_MB * 1e6:
        return None, f"{size / 1e6:.0f} MB: small enough to be a real sample (under {FORCE_IMPORT_SAMPLE_MIN_MB} MB)"
    if not it.get("quality") or not it.get("path"):
        return None, "Radarr/Sonarr gave no quality or path for it"
    dl = str(it.get("downloadId") or (rec or {}).get("downloadId") or "")
    f = {"path": it.get("path"), "folderName": it.get("folderName") or "", "downloadId": dl,
         "quality": it.get("quality"), "languages": it.get("languages") or [],
         "releaseGroup": it.get("releaseGroup") or "", "indexerFlags": it.get("indexerFlags") or 0}
    if app == "radarr":
        mid = (it.get("movie") or {}).get("id") if isinstance(it.get("movie"), dict) else None
        if not _plain_int(mid) or (rec is not None and mid != rec.get("movieId")):
            return None, "Radarr/Sonarr matched it to no movie, or to another one than the queue's"
        f["movieId"] = mid
    else:
        sid = (it.get("series") or {}).get("id") if isinstance(it.get("series"), dict) else None
        eps = [e.get("id") for e in it.get("episodes") or [] if isinstance(e, dict) and _plain_int(e.get("id"))]
        if not _plain_int(sid) or (rec is not None and sid != rec.get("seriesId")) or not eps:
            return None, "Radarr/Sonarr matched it to no episode, or to another series than the queue's"
        f.update(seriesId=sid, episodeIds=eps, releaseType=it.get("releaseType") or "singleEpisode")
    return f, ""


def force_import_candidates(items):
    """True when at least one item is blocked only as a sample or by an id match (the queue report's hint; the
    button reads everything again)"""
    for it in items if isinstance(items, list) else []:
        if not isinstance(it, dict):
            continue
        names = [import_reason_name(rj) for rj in it.get("rejections") or []]
        if names and all(n in FORCE_IMPORT_REASONS for n in names):
            return True
    return False


def force_import_plan(cli, app, rec):
    """-> (entries, rows for the confirm page, left-out rows), read now"""
    dl = urllib.parse.quote(str(rec.get("downloadId") or ""))
    items = cli.get(f"/manualimport?downloadId={dl}&filterExistingFiles=false") or []
    entries, rows, left, held = [], [], [], None
    for it in items if isinstance(items, list) else []:
        if not isinstance(it, dict):
            continue
        name = str(it.get("relativePath") or it.get("path") or "?")[:300]
        f, why = force_import_item(it, app, rec)
        if f is None:
            left.append({"file": name, "why": why})
            continue
        held = held or force_import_held(cli, app, rec.get("movieId" if app == "radarr" else "seriesId"))
        now_there = held(f)
        if now_there and any(import_reason_name(rj) in FORCE_IMPORT_SAMPLE_REASONS for rj in it.get("rejections") or []):
            left.append({"file": name, "why": f"it would replace {now_there[0]['file']}, which your library has now, and Radarr/"
                                              "Sonarr takes this one for a sample or can't read it: it may be broken. Play it "
                                              "first; if it is fine, import it in Radarr/Sonarr by hand"})
            continue
        eps = ", ".join(f"S{_int0(e.get('seasonNumber')):02d}E{_int0(e.get('episodeNumber')):02d}"
                        for e in it.get("episodes") or [] if isinstance(e, dict))
        entries.append(f)
        rows.append({"file": name, "size": it.get("size") if _qb_num(it.get("size")) else 0,
                     "quality": str(((it.get("quality") or {}).get("quality") or {}).get("name") or "")[:40],
                     "episodes": eps[:200],
                     "blocked": "; ".join(str(import_reason_name(rj) or "")
                                          for rj in it.get("rejections") or [])[:120], "replaces": now_there})
    twins = import_twins(entries)
    left += [{"file": rows[i]["file"], "why": IMPORT_TWIN_WHY} for i in sorted(twins)]
    entries, rows = ([x for i, x in enumerate(xs) if i not in twins] for xs in (entries, rows))
    return entries, rows, left


def force_import_usenet_refusal(cli, rec):
    """"" when importing this download can't make the arr delete a Usenet job's files; else why it is refused"""
    if str(rec.get("protocol") or "").lower() == "torrent":
        return ""
    name = str(rec.get("downloadClient") or "")
    try:
        dcs = cli.get("/downloadclient") or []
    except Exception:                             # noqa: BLE001  unreadable: refused
        return "Radarr/Sonarr's download clients can't be read, so Remove Completed can't be checked"
    dc = next((d for d in dcs if isinstance(d, dict) and str(d.get("name") or "") == name), None) \
        if isinstance(dcs, list) else None
    if dc is None:
        return f"Radarr/Sonarr's download client {name or '?'} isn't found, so Remove Completed can't be checked"
    if dc.get("removeCompletedDownloads") is not False:
        return (f"a Usenet download, and {name} has Remove Completed on (or it can't be read): after the import "
                "Radarr/Sonarr would delete the job's files. Import it in Radarr/Sonarr by hand, or turn Remove Completed off")
    return ""


def act_force_import(model, args, cli, app, label, jpath, out):
    """Force import… one queued download (FORCE_IMPORT_*): --preview lists what would be imported; the import needs
    --understood and --key, the preview's fingerprint of exactly those files"""
    n = args.instance
    if model.protected(n):
        die(f"{n} is protected: import it in Radarr/Sonarr (Activity > Queue > Manual Import)")
    if app not in ("radarr", "sonarr"):
        die("Force import is for Radarr and Sonarr")
    if not _plain_int(args.queue):
        die("--queue: Radarr/Sonarr's queue id")
    rec = queue_record(cli, args.queue, app, args.item) or {}
    if rec.get("id") != args.queue or rec.get("movieId" if app == "radarr" else "seriesId") != args.item:
        die("that queued download is not for this title any more; check the Queue page again")
    if not rec.get("downloadId"):
        die("Radarr/Sonarr gives no download id for it")
    why = force_import_usenet_refusal(cli, rec)
    if why:
        die(why)
    entries, rows, left = force_import_plan(cli, app, rec)
    if not entries:
        die("nothing to force-import: " + ("; ".join(f"{x['file']}: {x['why']}" for x in left[:3]) or
                                           "Radarr/Sonarr lists no file in it"))
    if len(entries) > FORCE_IMPORT_MAX:
        die(f"{len(entries)} files: more than {FORCE_IMPORT_MAX} at once; import it in Radarr/Sonarr")
    recycle = force_import_recycle(cli) if any(r["replaces"] for r in rows) else None
    key = import_key(entries, rows, recycle)
    if getattr(args, "preview", False):
        return out(ok=True, preview={"files": rows, "left_out": left[:50], "key": key, "target": label,
                                     "protocol": str(rec.get("protocol") or "")[:10],
                                     "release": str(rec.get("title") or "")[:300], "max": FORCE_IMPORT_MAX,
                                     "recycle": recycle})
    if not getattr(args, "understood", False):
        die("tick the confirm page's box first: nothing was imported")
    if not FORCE_IMPORT_KEY_RX.match(str(getattr(args, "key", "") or "")) or args.key != key:
        die("what Radarr/Sonarr would import or replace changed since you looked; look again")
    body = {"name": "ManualImport", "importMode": "copy", "files": entries}
    cli.force_import = body
    cli.journal = _ActJournal(jpath, f"Force import: {label}: {plural_n(len(entries), 'file')} "
                                     f"({str(rec.get('title') or '?')[:120]})", {"downloadId": str(rec["downloadId"])})
    res = cli.post("/command", body) or {}
    return out(ok=True, message=f"{n}: importing {plural_n(len(entries), 'file')} of {label} (copy: the download "
                                f"stays as it is; command {res.get('id') if isinstance(res, dict) else '?'})")


# Queue: Import this edition… (1.3.0, opt-1019; the owner's yes of 2026-12-29, question 6). The first write to an album in Lidarr, tried
# on Lidarr 3.1.6. One finished download whose tracks are exactly those of one other edition: PUT /album/{id} with that edition
# monitored, then one ManualImport in copy mode. Lidarr says "successful" also when it brought nothing in, so the album is read again
LIDARR_EDITION_ACTIONS = ("lidarr-edition",)
LIDARR_EDITION_UNDERSTOOD = "I understand nothing on this page changes the edition back"
LIDARR_EDITION_STEPS = ("By hand in Lidarr: open the album → Edit, pick the edition under Release and save. Then Activity → Queue → Manual "
                        "Import. With Automatically Switch Release ticked in that same Edit window, Lidarr picks the best-fitting edition "
                        "of the album by itself.")
LIDARR_EDITION_WAIT = 60               # seconds the import may take before the button answers


def lidarr_edition_plan(cli, rec):
    """-> (entries, fit): the import of this download as the one edition that fits. Refused for everything else"""
    fit = lidarr_edition_fit(cli, rec)
    if not fit["fit"]:
        die((fit["words"] or "the edition Lidarr expects has exactly these tracks, so something else stops the import")
            + ". Pick the edition in Lidarr. Nothing was changed")
    had = (fit["album"].get("statistics") or {}).get("trackFileCount")
    if had != 0 or isinstance(had, bool):
        die("Lidarr has files for this album already, or doesn't say: with another edition they would no longer count. Do it in Lidarr. "
            "Nothing was changed")
    return lidarr_import_entries(rec, fit, True), fit


def lidarr_import_entries(rec, fit, before):
    """the ManualImport entries, from Lidarr's own answer. before: while the old edition is still the one it asks for"""
    out, new = [], fit["fit"]["id"]
    for x in fit["items"]:
        name = os.path.basename(str(x.get("path") or "?"))[:120]
        why = [str(r.get("reason") or "?")[:120] for r in x.get("rejections") or [] if isinstance(r, dict)]
        other = [w for w in why if not (before and w == "Album release not requested")]
        if x.get("albumReleaseId") != new or (x.get("album") or {}).get("id") != rec["albumId"] or len(x.get("tracks") or []) != 1:
            die(f"Lidarr itself doesn't match {name} to that edition: pick it in Lidarr. Nothing was imported")
        if other:
            die(f"Lidarr also refuses {name}: {'; '.join(other)}. Nothing was imported")
        out.append({"path": x.get("path"), "artistId": (x.get("artist") or {}).get("id"), "albumId": rec["albumId"], "albumReleaseId": new,
                    "trackIds": [x["tracks"][0].get("id")], "quality": x.get("quality"), "indexerFlags": x.get("indexerFlags") or 0,
                    "downloadId": rec["downloadId"], "disableReleaseSwitching": True})
    if not lidarr_import_body_ok({"name": "ManualImport", "importMode": "copy", "files": out}, rec["albumId"], new):
        die(f"Lidarr's list of this download can't be used ({plural_n(len(out), 'file')}): import it in Lidarr. Nothing was imported")
    return out


def act_lidarr_edition(model, args, jpath, out):
    """Import this edition…: --preview only reads; the change needs --understood and --key, the preview's fingerprint"""
    n, preview = args.instance, bool(getattr(args, "preview", False))
    if not _plain_int(args.item) or not _plain_int(args.queue):
        die("--item and --queue: Lidarr's ids for the album and the download")
    if not preview and not getattr(args, "understood", False):
        die(f"tick \"{LIDARR_EDITION_UNDERSTOOD}\" first: nothing was changed")
    found = connect_lidarr(model, only=[n]) if n else {}
    if n not in found:
        die(f"{n}: no Lidarr of that name could be read. Nothing was changed")
    cli = found[n][0]
    rec = queue_record(cli, args.queue) or {}
    if rec.get("albumId") != args.item or not rec.get("downloadId"):
        die("that download is not in Lidarr's queue for this album any more: check the queue again. Nothing was changed")
    if str(rec.get("trackedDownloadState") or "").lower() not in ("importblocked", "importfailed", "importpending"):
        die("this download isn't one Lidarr finished and couldn't import (any more). Nothing was changed")
    why = force_import_usenet_refusal(cli, dict(rec, protocol=plain_protocol_word(rec.get("protocol"))))
    if why:
        die(why.replace("Radarr/Sonarr", "Lidarr"))
    entries, fit = lidarr_edition_plan(cli, rec)
    new, old = fit["fit"], fit["now"]
    key = hashlib.sha1(json.dumps([entries, [x.get("size") for x in fit["items"]], old["id"]], sort_keys=True).encode()).hexdigest()[:16]
    names = {"new": lidarr_edition_name(new), "old": lidarr_edition_name(old)}
    if preview:
        return out(ok=True, preview=dict(names, key=key, release=str(rec.get("title") or "")[:300], files=[
            {"file": os.path.basename(e["path"])[:200], "track": str(x["tracks"][0].get("title") or "")[:200], "size": x.get("size")}
            for e, x in zip(entries, fit["items"])]))
    if getattr(args, "key", None) != key:
        die("the download, the album or its editions changed since you looked: look again. Nothing was changed")
    label = (args.title or f"#{args.item}")[:120]
    body = {"name": "ManualImport", "importMode": "copy", "files": entries}
    cli.safe_actions = True
    cli.lidarr_edition = {"album": rec["albumId"], "from": old["id"], "to": new["id"], "import": body, "step": 0}
    cli.journal = _ActJournal(jpath, f"Import this edition: {label}: {names['new']}, before it {names['old']}",
                              {"downloadId": str(rec["downloadId"]), "old_edition": {"id": old["id"], "name": names["old"]}})
    cli.put(f"/album/{rec['albumId']}", dict(fit["album"], releases=[dict(r, monitored=r["id"] == new["id"]) for r in fit["album"]["releases"]]))
    did = f"{n}: {label} is set to {names['new']} (it was {names['old']})"
    # 1.3.1 (S6): the new edition is the album's own from now on, so this button isn't offered again
    by_hand = "Finish it in Lidarr: Activity → Queue, then Manual Import at this download"
    _ActJournal.part, _ActJournal.by_hand = did, f"If nothing was imported: {by_hand[0].lower()}{by_hand[1:]}"
    try:
        again = lidarr_edition_fit(cli, rec)              # Lidarr answers for the new edition now: it must accept every file
        same = lidarr_import_entries(rec, dict(again, fit=new), False) == entries and (again["now"] or {}).get("id") == new["id"]
    except (Abort, RuntimeError, OSError, http.client.HTTPException) as e:
        return out(ok=False, message=f"{did}, but nothing was imported: {redact(str(e))[:200]}. {by_hand}")
    if not same:
        return out(ok=False, message=f"{did}, but nothing was imported: Lidarr now matches the files in another way. {by_hand}")
    cmd, state = cli.post("/command", body), ""
    for _ in range(LIDARR_EDITION_WAIT // 2):
        cli._sleep(2)
        try:
            state = str((lidarr_read(cli, f"/command/{int(cmd['id'])}") or {}).get("status") or "").lower()
        except (RuntimeError, OSError, http.client.HTTPException, KeyError, TypeError, ValueError, Abort):
            break
        if state in ("completed", "failed", "aborted", "cancelled", "orphaned"):
            break
    try:
        got = (lidarr_read(cli, f"/album/{rec['albumId']}").get("statistics") or {}).get("trackFileCount")
    except (RuntimeError, OSError, http.client.HTTPException, AttributeError):
        got = None
    if got == len(entries):
        return out(ok=True, message=f"{did}, and {plural_n(got, 'track')} were imported. The download stays as it is")
    if state != "completed":
        return out(ok=not state or state in ("queued", "started"), message=f"{did}. Lidarr is importing the download: look there in a few minutes"
                   if not state or state in ("queued", "started") else f"{did}, but Lidarr's import failed. Its log says why. {by_hand}")
    return out(ok=False, message=f"{did}, but Lidarr brought in {got if _plain_int(got) or got == 0 else 'an unknown number'} of "
                                 f"{plural_n(len(entries), 'track')}. Its log (System → Events) says why. {by_hand}")


_ACT_WHO_RX = re.compile(r"(Plex|Jellyfin|Emby|qBittorrent|Transmission|Deluge|rTorrent|NZBGet|SABnzbd|Seerr|Bazarr|"
                         r"Prowlarr|Tautulli)\b")


def arr_message(text):
    """the app's own words in a Client error ("POST /command: HTTP 400 [{"errorMessage": …}]"): its message or
    errorMessage fields when the body is JSON, else the body as it is (short, redacted)"""
    t = str(text or "")
    m = re.search(r"\bHTTP \d{3}\b(.*)\Z", t, re.S)
    # Client._send's own hint after the code ("(wrong API key, or a proxy …)") is ours, never the app's words
    body = re.sub(r"^ \([^)]{0,200}\)", "", m.group(1) if m else "").strip()
    if re.match(r"<(?:!doctype|html|head|body|\?xml)\b", body, re.I):
        return ""                       # a proxy's or a login page's html: no words of the app's own
    try:
        d = json.loads(body)
    except ValueError:
        d = None
    items = d if isinstance(d, list) else [d] if isinstance(d, dict) else []
    said = [str(x.get("errorMessage") or x.get("message") or x.get("error") or "").strip()
            for x in items if isinstance(x, dict)]
    said = "; ".join(x for x in said if x)
    return redact(re.sub(r"\s+", " ", said or body))[:200]


def _act_part_words(done):
    """how a button's failure starts when earlier writes of it went through (the button's own words in
    _ActJournal.part, else _ActJournal.sent_ok's count), or ''"""
    if _ActJournal.part:
        said = _ActJournal.part
        if _ActJournal.in_doubt == "POST /command":         # the search itself may have been taken: don't deny it
            said = said.split(", but nothing was searched")[0]
        return f"Part of it went through: {said}{f' ({_ActJournal.by_hand})' if _ActJournal.by_hand else ''}; then "
    return (f"Part of it went through: {plural_n(len(done), 'change')} {'was' if len(done) == 1 else 'were'} "
            f"made first (the Activity log lists {'it' if len(done) == 1 else 'them'}); then " if done else "")


def cmd_act(model, args):
    """cmd_act_send, with an app's refusal said as a STOP line: "{library} refused it: {its message} (POST
    /command: HTTP 400)" instead of a crash, so the page shows the app's own words. No answer at all after a write was
    sent (or to it) says so too: the file may be deleted already. Anything else is raised as it was."""
    _ActJournal.sent_ok, _ActJournal.in_doubt, _ActJournal.part, _ActJournal.by_hand = [], "", "", ""
    try:
        return cmd_act_send(model, args)
    except Terminated:
        # 1.2.9 (C10-2): the button's time limit or a stop of the service: what went through, and that the rest wasn't sent
        done, doubt = _ActJournal.sent_ok, _ActJournal.in_doubt
        if done or doubt:
            PART_WAY["words"] = "(" + ", ".join(
                ([f"{plural_n(len(done), 'change')} went through"] if done else []) +
                (["the last request has no answer yet"] if doubt else []) + ["nothing more was sent"]) + ")" + (f". {_ActJournal.by_hand}" if _ActJournal.by_hand else "")
        raise
    except NO_ANSWER_ERRORS as e:
        done, doubt = _ActJournal.sent_ok, _ActJournal.in_doubt
        if not (done or doubt):
            raise                           # a read failed and nothing was sent
        who = args.instance or "The app"
        die(_act_part_words(done) + f"{who} didn't answer" + (
            f", so it may or may not have done {'the next one' if done else 'it'}: look in {who} before pressing again"
            if doubt else ", so the rest was not sent")
            + f" ({redact((doubt + ': ' if doubt else '') + str(e) or type(e).__name__)[:200]})")
    except RuntimeError as e:
        t = str(e)
        code = re.search(r"\b(?:HTTP|status) ([345]\d\d)\b", t)
        who_m = _ACT_WHO_RX.match(t)
        if isinstance(e, BadAnswer):
            # a login page (or a proxy's), or an answer cut short: the client's own sentence, never a crash
            done, who = _ActJournal.sent_ok, who_m.group(1) if who_m else args.instance or "The app"
            if write_outcome(e) == "unknown":
                die(_act_part_words(done) + maybe_done_words(who, redact(t)[:300], "the next one" if done else "it"))
            die(_act_part_words(done) + redact(t)[:300] + (". The rest was not sent" if done else ". Nothing was changed"))
        if isinstance(e, Abort) or not code:
            part = _act_part_words([])
            if part and not isinstance(e, Abort):          # no answer at all: said in the exact error under the words
                raise RuntimeError(part + t) from e
            raise
        who = who_m.group(1) if who_m else args.instance or "The app"
        where = re.match(r"((?:[A-Za-z]+ )?(?:GET|PUT|POST|DELETE) \S{1,120}|[A-Za-z]+ \S{1,80}):", t)
        what = f"{where.group(1)}: HTTP {code.group(1)}" if where else f"HTTP {code.group(1)}"
        said = arr_message(t)
        # a button that sends more than one write (Unblock and search: the unblock, then the search) may fail after an
        # earlier one went through: say so, never "refused it" alone, which reads as if nothing changed
        done = _ActJournal.sent_ok
        first = _act_part_words(done)
        if int(code.group(1)) in GATEWAY_CODES and not what.startswith("GET "):
            # a gateway's answer (a proxy, or the app starting up): the write may have been applied all the same
            die(first + f"{who} didn't answer clearly (a proxy in front of it, or it is starting up), so it may or may "
                f"not have done {'the next one' if done else 'it'}: look in {who} before pressing again"
                + f" ({redact(what)})")
        if code.group(1).startswith("5"):
            die(first + f"{who} answered with an error of its own" + (f": {said}" if said else "") + f" ({redact(what)})")
        die(first + f"{who} refused {'the next one' if done else 'it'}" + (f": {said}" if said else "")
            + f" ({redact(what)})")


CLIENT_ARG_RX = re.compile(r"[a-z][a-z0-9_-]{0,39}\Z")      # act --client: a server's name (SERVER_NAME_RX)


def resume_target(model, blk, client):
    """sab-resume / nzbget-resume: (the server's block, its label). --client names one server of the block, checked
    against the config's own names (block_confs); without it there must be exactly one server, never a guess."""
    confs = block_confs(model, blk)
    what = MANY_LABEL[blk]
    if not confs:
        die(f"no {blk} block in the config")
    if client is None:
        if len(confs) != 1:
            die(f"--client: there are {len(confs)} {what} servers; name one ({', '.join(c['name'] for c in confs)})")
        conf = confs[0]
    else:
        if not CLIENT_ARG_RX.match(str(client)):
            die(f"--client: a {what} server's name from the config")
        conf = block_conf(model, blk, client)
        if conf is None:
            die(f"--client: no {what} server named {client!r} in the config")
    if not conf.get("url"):
        die(f"{blk} {conf['name']} has no url")
    return conf, server_label(blk, conf, len(confs) > 1)


def act_queue_keep(args, cli, app, n, label, jpath, out):
    """Queue's "Remove from the queue, keep the torrent and its files" (the owner's decision 7, 2026-12-21): the arr
    forgets one torrent's queue record; the torrent, its files and its seeding stay in the client, nothing is
    blocklisted and no search starts. Torrents only: the record is read here (and again inside the gate, right before
    the send) and anything not known to be a torrent is refused. --preview only reads (the confirm page's dry run)."""
    if not _plain_int(args.queue):
        die("--queue: Radarr/Sonarr's queue id")
    q = queue_record(cli, args.queue, app, args.item) or {}
    if q.get("id") != args.queue or q.get(("movieId" if app == "radarr" else "seriesId")) != args.item:
        die("that queued download is not for this title any more; check the Queue page again")
    if q.get("protocol") != "torrent":
        die(QUEUE_KEEP_NOT_TORRENT)
    path = (f"/queue/{args.queue}?removeFromClient=false&blocklist=false&skipRedownload=false"
            "&changeCategory=false")
    title = no_addresses(str(q.get("title") or "?"))[:160]
    if getattr(args, "preview", False):
        return out(ok=True, preview={"protocol": "torrent", "release": title, "client": str(
            q.get("downloadClient") or "")[:100], "sends": f"DELETE {path}"})
    cli.journal = _ActJournal(jpath, f"Remove from queue, keep the torrent: {label}: {title}",
                              {"downloadId": str(q.get("downloadId"))[:100]} if q.get("downloadId") else None)
    cli.queue_keep = path
    cli.delete(path)
    return out(ok=True, message=f"{n}: took {title if q.get('title') else 'the download'} off the queue; the torrent and its "
                                "files stay in the download client and keep seeding")


def cmd_act_send(model, args):
    """one safe command from the page (SAFE_ACTIONS), printed as one JSON line. Libraries must be in the config;
    protect mode is allowed (the client then takes only SAFE_COMMAND_SHAPES, a release grab, and the one item a
    confirmed command checked). snooze, unsnooze and ls-keep write only this tool's own state; plex-refresh and
    plex-fix-date one Plex item; nzbget-resume NZBGet's resumedownload. --preview (unblock, rename, plex-fix-date)
    only reads."""
    do, n = args.do, args.instance
    cfg = model.inst(n) if n else None
    _ActJournal.current_item = args.item if _plain_int(getattr(args, "item", None)) and cfg else None
    out = act_print                    # one JSON line, every string in it redacted
    jpath = state_path(model, "journals", f"actions-{now():%Y%m%d}.jsonl")
    if getattr(args, "preview", False) and do not in PREVIEW_ACTIONS + ("delete-file", "queue-remove"):
        die(f"--preview is for {', '.join(PREVIEW_ACTIONS)} only")
    bulk_why = bulk_act_refusal(do, getattr(args, "bulk", None))
    if bulk_why or (getattr(args, "bulk", None) is not None and getattr(args, "preview", False)):
        die(bulk_why or "--bulk: not with --preview")
    if getattr(args, "bulk", None) is not None and do not in BULK_ACT_NO_TICK and not getattr(args, "understood",
                                                                                              False):
        die(BULK_ACT_UNTICKED)
    if getattr(args, "bulk", None) is not None and do not in BULK_REPORT_ONLY_OK:
        report_only_gate(f"act --do={do} --bulk")
    if do in FIX_ACTIONS:
        return act_fix(model, args, jpath, out)
    if do in QBIT_ACTIONS:
        return act_qbit(model, args, jpath, out)
    if do in QUARANTINE_ACTIONS:
        return act_quarantine(model, args, jpath, out)
    if do == "add-title":
        return act_add_title(model, args, jpath, out)
    if do in REPLACE_ACTIONS:
        if getattr(args, "preview", False):
            return act_replace_corrupt(model, args, jpath, out)
        with delete_lock(model):
            return act_replace_corrupt(model, args, jpath, out)
    if do in LIDARR_EDITION_ACTIONS:
        return act_lidarr_edition(model, args, jpath, out)
    if do in REMOVE_FAKE_ACTIONS:
        return act_remove_fake(model, args, out)                 # it takes the delete lock itself
    if do in ("sab-resume", "nzbget-resume"):
        blk = "sab" if do == "sab-resume" else "nzbget"
        conf, lb = resume_target(model, blk, getattr(args, "client", None))
        if do == "sab-resume":
            side_action("SABnzbd", conf, None, "apikey", "/api", {"mode": "resume", "output": "json"},
                        _ActJournal(jpath, f"Resume {lb}"), "sabnzbd" if conf["name"] == "sab" else conf["name"])
        else:
            side_action("NZBGet", conf, None, None, "/jsonrpc", {"method": "resumedownload"},
                        _ActJournal(jpath, f"Resume {lb}"), conf["name"])
        return out(ok=True, message=f"{lb} resumed")
    if do == "ms-fix-date":
        kind = getattr(args, "server", None)
        iid, sec = str(getattr(args, "rk", None) or ""), str(getattr(args, "section", None) or "")
        if kind not in MS_KINDS:
            die("--server: jellyfin or emby")
        if not MS_ID_RX.match(iid):
            die(f"--rk: {MS_LABEL[kind]}'s id for the item")
        if not MS_SECTION_RX.match(sec):
            die(f"--section: the {MS_LABEL[kind]} library's id")
        res = ms_fix_one(model, kind, iid, sec, not getattr(args, "preview", False), os.path.dirname(jpath))
        return out(ok=True, preview=res) if getattr(args, "preview", False) else out(ok=True, message=res)
    if do == "ms-refresh":
        kind, iid = getattr(args, "server", None), str(getattr(args, "rk", None) or "")
        if kind not in MS_KINDS:
            die("--server: jellyfin or emby")
        if not MS_ID_RX.match(iid):
            die(f"--rk: {MS_LABEL[kind]}'s id for the item")
        return out(ok=True, message=ms_refresh_one(model, kind, iid, jpath))
    if do in ("plex-refresh", "plex-fix-date"):
        rk, sec = str(getattr(args, "rk", None) or ""), str(getattr(args, "section", None) or "")
        if not re.match(r"^\d{1,10}\Z", rk):
            die("--rk: Plex's ratingKey for the item")
        if do == "plex-refresh":
            return out(ok=True, message=plex_refresh_one(model, rk, jpath))
        if not re.match(r"^\d{1,6}\Z", sec):
            die("--section: the Plex section's id")
        res = plex_fix_one(model, rk, sec, not getattr(args, "preview", False), os.path.dirname(jpath))
        return out(ok=True, preview=res) if getattr(args, "preview", False) else out(ok=True, message=res)
    if not cfg:
        die(f"{n}: not a library in the config")
    if not _plain_int(args.item):
        die("--item: Radarr/Sonarr's id for the title")
    label = (args.title or f"#{args.item}")[:120]
    if do in ("snooze-series", "unsnooze-series"):
        if args.season is not None:
            die("a whole series has no --season")
        return out(ok=True, message=sweep_snooze_series(model, n, cfg.get("app"), args.item,
                                                        getattr(args, "days", None) if do == "snooze-series" else None,
                                                        label, jpath))
    if do == "sweep-allow" and getattr(args, "preview", False):
        return out(ok=True, preview=sweep_allow_preview(model, n, cfg.get("app"), args.item, args.season))
    if do == "sweep-allow" and not getattr(args, "understood", False):
        die(SWEEP_ALLOW_UNTICKED)
    if do in ("sweep-allow", "sweep-hold"):
        if do == "sweep-allow" and not getattr(args, "key", None):
            die("--key: the confirm page's fingerprint of the files and the guards it lifts")
        return out(ok=True, message=sweep_allow(model, n, cfg.get("app"), args.item, args.season,
                                                args.key if do == "sweep-allow" else None, label, jpath))
    if do in ("snooze", "unsnooze"):
        return out(ok=True, message=sweep_snooze(model, n, cfg.get("app"), args.item, args.season,
                                                 getattr(args, "days", None) if do == "snooze" else None, label, jpath))
    if do == "ls-keep":
        return out(ok=True, message=ls_keep(model, n, args.item, getattr(args, "key", None) or "", label, jpath))
    if do == "rename" and not model.rename_ok(n):
        die(f"{n} is protected without \"rename\": true: its files are not renamed from here")
    if do in ("episode-search", "episode-releases") and cfg.get("app") != "sonarr":
        die("an episode is a Sonarr thing")
    if do == "subs":
        conf = bazarr_for(model, n)
        if not conf:
            die(f"no Bazarr follows {n}")
        movie = cfg["app"] == "radarr"
        side_action("Bazarr", conf, "X-API-KEY", None, "/api/movies" if movie else "/api/series",
                    {"radarrid" if movie else "seriesid": args.item, "action": "search-missing"},
                    _ActJournal(jpath, f"Search subtitles: {label}"), conf["name"])
        return out(ok=True, message=f"{conf['name']} is searching subtitles for {label}")
    found = connect(model, only=[n])
    cli, app = found[n][0], found[n][1]
    cli.safe_actions = True
    cli.timeout = 180                     # an Interactive Search asks every indexer: it can take a minute or two
    cli.retry_waits = []
    if do == "releases":
        q = {"movieId": args.item} if app == "radarr" else {"seriesId": args.item, "seasonNumber": args.season}
        if app == "sonarr" and args.season is None:
            die("--season: Sonarr searches one season at a time")
        rows = [release_row(r) for r in cli.get("/release?" + urllib.parse.urlencode(q)) or [] if isinstance(r, dict)]
        rows.sort(key=lambda r: (r["rejected"], -(r["score"] if r["score"] is not None else -10 ** 6),
                                 -(r["seeders"] or 0)))
        cur = release_current(cli, app, args.item) if app == "radarr" else None
        return out(ok=True, releases=rows[:SAFE_RELEASES_MAX], total=len(rows), **({"current": cur} if cur else {}))
    if do in ("episode-search", "episode-releases"):
        ep_id = getattr(args, "episode", None)
        if not _plain_int(ep_id):
            die("--episode: Radarr/Sonarr's id for the episode")
        ep = episode_of(cli, args.item, ep_id)
        name = f"{label} S{_int0(ep.get('seasonNumber')):02d}E{_int0(ep.get('episodeNumber')):02d}"
        if do == "episode-releases":
            rows = [release_row(r) for r in cli.get(f"/release?episodeId={ep_id}") or [] if isinstance(r, dict)]
            rows.sort(key=lambda r: (r["rejected"], -(r["score"] if r["score"] is not None else -10 ** 6),
                                     -(r["seeders"] or 0)))
            cur = release_current(cli, app, args.item, ep.get("episodeFileId"))
            return out(ok=True, releases=rows[:SAFE_RELEASES_MAX], total=len(rows), episode=name,
                       **({"current": cur} if cur else {}))
        cli.journal = _ActJournal(jpath, f"Search: {name}")
        cli.post("/command", {"name": "EpisodeSearch", "episodeIds": [ep_id]})
        return out(ok=True, message=f"{n}: searching {name}")
    if do == "queue-grab":
        if not _plain_int(args.queue):
            die("--queue: Radarr/Sonarr's queue id")
        q = queue_record(cli, args.queue, app, args.item) or {}
        if q.get("id") != args.queue or q.get("movieId" if app == "radarr" else "seriesId") != args.item:
            die("that queued download is not for this title any more; check the Queue page again")
        if str(q.get("status") or "").lower() not in QUEUE_GRAB_STATES:
            die(f"it is not waiting on a delay any more ({q.get('status') or 'no status'}); check the Queue page again")
        gid = queue_grab_id(cli, app, q, args.item)
        if gid is None:
            die("Radarr/Sonarr lists that delayed release under another id and it could not be matched to one; check the "
                "Queue page again, or grab it from Radarr/Sonarr's own queue")
        cli.queue_grab = f"/queue/grab/{gid}"
        cli.journal = _ActJournal(jpath, f"Grab now: {label}: {str(q.get('title') or '?')[:160]}")
        cli.post(cli.queue_grab, None)
        return out(ok=True, message=f"{n}: sent {q.get('title') or 'the release'} to the download client now")
    if do == "unblock":
        blk = getattr(args, "blk", None)
        if not _plain_int(blk) or args.after not in (None, "search"):
            die("--blk: Radarr/Sonarr's blocklist id (and --after search, or nothing)")
        b = blocklist_entry(cli, app, args.item, blk)
        if getattr(args, "preview", False):
            return out(ok=True, preview={"release": str(b.get("sourceTitle") or "")[:300],
                                         "date": str(b.get("date") or "")[:25], "message": app_words(b.get("message")
                                                                                                     or "")[:300],
                                         "indexer": str(b.get("indexer") or "")[:80],
                                         "protocol": str(b.get("protocol") or "")})
        cli.unblock = f"/blocklist/{blk}"
        cli.journal = _ActJournal(jpath, f"Unblock{' + search' if args.after == 'search' else ''}: {label}: "
                                         f"{str(b.get('sourceTitle') or '?')[:160]}")
        cli.delete(cli.unblock)
        then = ""
        if args.after == "search":
            body, then = safe_command_body(app, "search", args.item), " and searched again"
            if app == "sonarr":
                # one episode: that episode; a season pack: its one season; anything else is not searched from here
                # (never the whole series)
                eps = [e for e in b.get("episodeIds") or [] if _plain_int(e)]
                body = None
                if len(eps) == 1:
                    body = {"name": "EpisodeSearch", "episodeIds": eps}
                elif eps:
                    seasons = {e.get("seasonNumber") for e in cli.get(f"/episode?seriesId={args.item}") or []
                               if isinstance(e, dict) and e.get("id") in set(eps)}
                    if len(seasons) == 1 and _plain_int(next(iter(seasons))):
                        body = safe_command_body(app, "search", args.item, next(iter(seasons)))
                if body is None:
                    then = (" (not searched: the release covers more than one season, or its episodes aren't "
                            "known; search the season you want from its page)")
            if body is not None:
                cli.post("/command", body)
        return out(ok=True, message=f"{n}: unblocked {b.get('sourceTitle') or 'the release'} for {label}{then}")
    if do == "rename":
        if app == "radarr" and args.season is not None:
            die("a movie has no season")
        prev = rename_preview(cli, app, args.item, args.season)
        # N15 / building block 8: a file with the low score set on purpose keeps its name (the naming format would
        # write the label into it); the preview names it with the reason, and the rename leaves it out
        held = rename_held_ids(model, cli, app, args.item, [r["file"] for r in prev]) if prev else set()
        kept = [dict(r, why=RENAME_HELD_WHY) for r in prev if r["file"] in held]
        prev = [r for r in prev if r["file"] not in held]
        if getattr(args, "preview", False):
            if len(prev) > SAFE_RENAME_MAX:
                die(f"{len(prev)} files to rename: more than {SAFE_RENAME_MAX} at once; rename one season at a time")
            return out(ok=True, preview={"files": prev, "held": kept[:SAFE_RENAME_MAX], "key": rename_key(prev)})
        want = [int(x) for x in str(getattr(args, "files", None) or "").split(",") if re.match(r"^\d{1,9}\Z", x)]
        if not want or len(want) != len(str(args.files).split(",")) or len(want) > SAFE_RENAME_MAX or \
                len(set(want)) != len(want):
            die("--files: the file ids the rename preview listed, comma-separated")
        if len(want) > RENAME_TICK_FILES and not getattr(args, "understood", False):
            die(RENAME_UNTICKED)
        key = getattr(args, "key", None)                   # 1.3.0: the page's: the new names must be the ones it showed too
        if sorted(want) != sorted(r["file"] for r in prev) or key is not None and key != rename_key(prev):
            die("Radarr/Sonarr's rename preview changed since you looked; look again")
        body = {"name": "RenameFiles", ("movieId" if app == "radarr" else "seriesId"): args.item, "files": want}
        cli.rename_ok = bool(model.rename_ok(n))           # the gate checks it again
        cli.rename_cmd = body
        cli.journal = _ActJournal(jpath, f"Rename {len(want)} file(s): {label}" +
                                  (f" season {args.season}" if args.season is not None else ""))
        cli.post("/command", body)
        return out(ok=True, message=f"{n}: renaming {len(want)} file(s) of {label}")
    if do == "grab":
        if getattr(args, "guid_stdin", False):
            # the page sends the guid on stdin, out of the argv; checked like the --guid= form (no control characters)
            args.guid = sys.stdin.readline().rstrip("\n")
            if any(ord(c) < 32 for c in args.guid) or len(args.guid) > SAFE_GUID_MAX:
                die("--guid-stdin: one line, at most SAFE_GUID_MAX characters, no control characters")
        if not args.guid or not _plain_int(args.indexer):
            die("--guid and --indexer: a release the Interactive Search just returned")
        cli.journal = _GrabJournal(jpath, f"Grab for {label}: {(args.release or '?')[:160]}")
        cli.release_grab = {"guid": args.guid, "indexerId": args.indexer}
        cli.post("/release", cli.release_grab)
        return out(ok=True, message=f"{n} is downloading the release you picked for {label}")
    if do in ("monitor", "unmonitor"):
        cli.journal = _ActJournal(jpath, f"{do.capitalize()}: {label}" +
                                  (f" season {args.season}" if args.season is not None else ""))
        cli.monitor_target = f"/{'movie' if app == 'radarr' else 'series'}/{args.item}"
        return out(ok=True, message=set_monitored(cli, app, args.item, do == "monitor", args.season, n, label, model))
    if do == "force-import":
        return act_force_import(model, args, cli, app, label, jpath, out)
    if do == "queue-remove":
        if not _plain_int(args.queue):
            die("--queue: Radarr/Sonarr's queue id")
        q = queue_record(cli, args.queue, app, args.item) or {}
        if q.get("id") != args.queue or q.get(("movieId" if app == "radarr" else "seriesId")) != args.item:
            die("that queued download is not for this title any more; check the Queue page again")
        # cross-seeds: a torrent whose files another torrent shares stays in the client and
        # only the arr's queue record goes; so does one whose client can't be read (fail safe)
        torrent, keep, from_client = queue_remove_keep(model, found, q, n)
        if from_client and getattr(args, "keep_torrent", False):
            # 1.1.3 (B-07): the confirm page said it stays in the client; it could go now, but nobody said yes to that
            keep, from_client = QUEUE_REMOVE_KEPT_AS_SAID, False
        bl = bool(args.blocklist) and torrent
        not_bl = ""
        if bl and keep:
            # blocklisting marks it failed, and the arr's Remove Failed would then delete it from the client
            rf = act_remove_failed(cli, q.get("downloadClient"))
            if rf is not False:
                bl, not_bl = False, ("; not blocklisted (Radarr/Sonarr's Remove Failed would delete it from the client)"
                                     if rf else "; not blocklisted (the client's Remove Failed setting is unknown)")
        if getattr(args, "preview", False):
            # 1.1.3 (B-07): the confirm page's facts, from the same checks the removal makes; nothing journaled or sent
            return out(ok=True, preview={"protocol": str(q.get("protocol") or "unknown")[:20],
                                         "release": no_addresses(str(q.get("title") or "?"))[:160],
                                         "client": str(q.get("downloadClient") or "")[:100],
                                         # 1.2.8: a row that said "downloading" may be done by now
                                         "finished": str(q.get("status") or "").lower() == "completed",
                                         "keep": keep or None, "from_client": from_client, "blocklist": bl,
                                         "not_blocklisted": not_bl.lstrip("; ") or None})
        if from_client and not getattr(args, "understood", False):
            # 8a (2026-12-21): the red confirm's tick box; the service checks it too. Nothing is journaled or sent
            die(QUEUE_REMOVE_FILES_UNTICKED)
        cli.journal = _ActJournal(jpath, f"Remove from queue{' + blocklist' if bl else ''}"
                                         f"{' (kept in the client: cross-seeded)' if keep else ''}: {label}: "
                                         f"{no_addresses(str(q.get('title') or '?'))[:160]}",
                                  {"downloadId": str(q.get("downloadId"))[:100]} if q.get("downloadId") else None)
        path = (f"/queue/{args.queue}?removeFromClient={'true' if from_client else 'false'}&blocklist="
                f"{'true' if bl else 'false'}&skipRedownload=false&changeCategory=false")
        # the category is never changed here: what Remove… keeps in the client is a cross-seed (or one that can't
        # be told apart from one), and a new category could make qBittorrent move the files the other one uses
        cli.queue_remove = path
        cli.delete(path)
        kept = f" (kept in the client: {keep}{not_bl})" if keep else ""
        return out(ok=True, kept_in_client=keep or None,
                   message=f"{n}: removed {no_addresses(str(q.get('title') or 'the download'))} from the queue" + (
                       ", blocklisted it and searched again" if bl else "" if torrent else
                       f" (the Usenet download stays in {no_addresses(str(q.get('downloadClient') or 'the download client'))[:100]}: "
                       "remove it there if you want the space back)") + kept)
    if do == "queue-keep":
        return act_queue_keep(args, cli, app, n, label, jpath, out)
    if do == "delete-file":
        if getattr(args, "preview", False):
            return act_delete_file(model, args, cli, app, n, label, jpath, out)
        with delete_lock(model):
            return act_delete_file(model, args, cli, app, n, label, jpath, out)
    body = safe_command_body(app, do, args.item, args.season)
    if not body:
        die(f"{do}: not a safe command for {app}")
    cli.journal = _ActJournal(jpath, f"{do.capitalize()}: {label}" + (f" season {args.season}" if args.season
                                                                         is not None and do == "search" else ""))
    cli.post("/command", body)
    return out(ok=True, message=f"{n}: {'searching' if do == 'search' else 'refreshing'} {label}" +
               (f" season {args.season}" if args.season is not None and do == "search" else ""))


REFUSED_MAX = 1000                   # the page keeps this much of a refusal: two names of 200 and the way out after them
OLD_ROW_WAY_OUT = "Reload this page. If it is refused again, press Check again (on a title's page: Read again)."


def not_that_file(f, fname):
    """1.2.8: why the live file record f isn't the file a button was made for (fname, its name in that row), or "". The
    numbers alone don't tell: a library that points to another app, or an app that was set up again, gives the same
    numbers to other titles' files. Only the name is compared: a row may have its folder cut or mapped"""
    now, was = _base_name(f.get("relativePath") or f.get("path")), _base_name(fname)
    if not now or not was:
        return "The name of the file under that number can't be read, so it may be another title's."
    return "" if now == was else (f"That number is another file now ({now[:200]}), not {was[:200]}: the app or its files changed "
                                  f"since this row was made. {OLD_ROW_WAY_OUT}")


# what the pages add to a title on a button: the year, the season or the episode (title_words)
ROW_TITLE_REST_RX = re.compile(r"(?: \((\d{4})\))?(?: (?:· )?S\d{1,4}(?:E\d{1,4})?| Specials)?\Z")


def not_that_title(live, title, n, year=None):
    """1.2.8: why the title the app has now under that number isn't the one a button was made for (title, as the row wrote it),
    or "". Two titles can have a file of the same name ("S01E01.mkv"). The whole title is compared, never a part of it ("It" is
    in "Split"); a row's own additions don't count: its season or episode, " in <library>", and its year, which must be the app's (year) when both are known: a remake has
    the same title."""
    live, was = str(live or "").strip(), str(title or "").strip()
    if not live:
        return "The title under that number can't be read, so the file may be another title's."
    rest = [m for x in (was, was.removesuffix(f" in {n}")) if x.startswith(live) for m in [ROW_TITLE_REST_RX.match(x[len(live):])] if m]
    if any(not m.group(1) or not year or m.group(1) == str(year) for m in rest) or \
            (len(was) >= 200 and live[:150] == was[:150]):
        return ""                                       # the page cuts a title at 200 characters
    return (f"That number is another title now ({live[:200]}{f' ({year})' if rest and year else ''}), not {was[:200]}: the app or its titles changed since this row was "
            f"made. {OLD_ROW_WAY_OUT}")


def act_delete_file(model, args, cli, app, n, label, jpath, out):
    """Delete this copy… and Replace file…: one file, checked against the other libraries now, then deleted. args.fname
    (the page always sends it): the file's name in the button's row, compared on the confirm and again here, and so is
    args.title beside it (not_that_title)"""
    if not _plain_int(args.file) or args.after not in ("search", "unmonitor"):
        die("--file: Radarr/Sonarr's file id, and --after search or unmonitor")
    fpath = f"/{'moviefile' if app == 'radarr' else 'episodefile'}/{args.file}"
    f = cli.get(fpath) or {}
    if f.get("movieId" if app == "radarr" else "seriesId") != args.item:
        die("that file is not this title's any more; check again")
    other = not_that_file(f, args.fname) if getattr(args, "fname", None) is not None else ""
    if other and getattr(args, "preview", False):
        return out(ok=True, preview={"refused": other})
    if other:
        die(f"{other} Nothing was deleted")
    copy = args.after == "unmonitor"            # Delete this copy…: only while another library has one
    it = cli.get(f"/{'movie' if app == 'radarr' else 'series'}/{args.item}") or {}
    live = str(it.get("title") or "").strip()[:200]
    if getattr(args, "fname", None) is not None and args.title:
        other = not_that_title(it.get("title"), args.title, n, it.get("year"))
        if other and getattr(args, "preview", False):
            return out(ok=True, preview={"refused": other})
        if other:
            die(f"{other} Nothing was deleted")
    if live and live.casefold() not in label.casefold():
        label = live                            # the journal and the message name the title it is, not the row's
    check = file_delete_check(model, cli, n, app, dict(it, id=args.item), f, copy, replace=not copy)
    if getattr(args, "preview", False):
        # read-only, for the confirm page: whether "also blocklist the release" may be offered
        bl = blocklist_release_check(cli, app, args.item, f) if args.after == "search" else \
            {"ok": False, "why": "only with Replace file… (delete the file, then search)"}
        mm0 = cli.get("/config/mediamanagement") or {}
        sc = f.get("customFormatScore")
        pv = {"file": os.path.basename(str(f.get("relativePath") or f.get("path") or ""))[:200], "blocklist": bl,
              "title": live + (f" ({it['year']})" if live and _plain_int(it.get("year")) and it["year"] > 0 else ""),
              "path": str(f.get("relativePath") or f.get("path") or "")[-400:],
              "size": f.get("size") if _plain_int(f.get("size")) else None,
              # the file's score now, for the confirm page's "what you'd be replacing" (read with the file)
              "score": sc if isinstance(sc, int) and not isinstance(sc, bool) else None}
        if isinstance(mm0, dict) and "recycleBin" in mm0:    # the confirm page words the delete by it
            pv["recycle"] = str(mm0.get("recycleBin") or "").strip()[:300]
            pv["recycle_days"] = mm0.get("recycleBinCleanupDays") if _plain_int(
                mm0.get("recycleBinCleanupDays")) else None
        pv["kept"] = check["kept"]
        pv["unchecked_words"] = check["unchecked_words"]
        pv["found_words"] = check["found_words"]
        ap = _arr_file_path(it, f)              # the space it really frees (hardlinks, other copies)
        if args.after == "search":
            # 1.1.3: nothing looks for an unmonitored title after the one search, and Wanted doesn't list it;
            # the confirm page also says exactly what is searched, or that nothing is deleted because the search
            # couldn't reach every episode in the file
            plan = file_search_plan(cli, app, args.item, args.file, f, mm0)
            pv.update(search=plan["search"], episodes=plan["episodes"], season=plan["season"],
                      refused=plan["refused"], one_episode=len(plan["episodes"]) == 1,
                      unmonitored=file_unmonitored(cli, app, args.item, plan["rows"], mm0))
        pv["refused"] = check["refused"] or pv.get("refused") or None
        pv["freed"] = space_freed(model, [ap]) if ap else {"unknown": "Radarr/Sonarr gave no path for it"}
        pv["freed_words"] = space_freed_words(pv["freed"], pv.get("recycle"))
        return out(ok=True, preview=pv)
    grab = None
    if args.blocklist:
        if args.after != "search":
            die("--blocklist: only with --after search (a blocklisted release is replaced by a search): "
                "nothing was deleted")
        grab = blocklist_release_check(cli, app, args.item, f)
        if not grab["ok"]:
            die(f"the release can't be blocklisted: {grab['why']}. Nothing was deleted")
    if check["refused"]:
        die(f"{check['refused']} Nothing was deleted")
    if args.after == "search" and app == "sonarr" and not _plain_int(f.get("seasonNumber")):
        die("that file has no season number in Radarr/Sonarr, so the search after it can't be one season: nothing "
            "was deleted (delete it, then search, from Radarr/Sonarr)")
    mm = cli.get("/config/mediamanagement") or {}
    if not str(mm.get("recycleBin") or "").strip() and not getattr(args, "understood", False):
        die(f"{n} has no Recycle Bin set, so the file would be gone for good: tick the box on the confirm page "
            "(or set a Recycle Bin in Radarr/Sonarr's Settings → Media Management). Nothing was deleted.")
    # read before the delete: afterwards no episode names the file
    plan = file_search_plan(cli, app, args.item, args.file, f, mm) if args.after == "search" else None
    if plan and plan["refused"]:
        die(f"{plan['refused']} Nothing was deleted")
    if plan:
        bind_file_search(cli, args.file, plan)
    cli.delete_file = fpath
    cli.journal = _ActJournal(jpath, f"Delete file{', blocklist its release' if grab else ''}, then {args.after}: "
                                     f"{label}: "
                                     f"{os.path.basename(str(f.get('relativePath') or f.get('path') or ''))[:160]}")
    cli.delete(fpath)
    blocked = ""
    if args.after == "search":
        _ActJournal.part = "the file was deleted, but nothing was searched for (press Search now for a new copy)"
    if grab:
        # marks that one grab failed: the arr blocklists the release. Radarr's and Sonarr's MarkAsFailed(id)
        # publish the failure with no tracked download, so the download client and its files are not touched
        cli.history_failed = f"/history/failed/{grab['history_id']}"
        cli.post(cli.history_failed, None)
        blocked = f"; blocklisted {grab['release'][:120] or 'its release'}"
    if args.after == "search":
        cli.post("/command", plan["body"])
        then = f"searching for {file_search_words(plan)}"
    else:
        cli.monitor_target = f"/{'movie' if app == 'radarr' else 'series'}/{args.item}"
        set_monitored(cli, app, args.item, False, None, n, label)
        then = "unmonitored it here"
        if check["unchecked"]:
            then += f". Not checked on the disk (no storage folder set for it): the copy in {', '.join(check['unchecked'])}"
    return out(ok=True, message=f"{n}: deleted the file of {label} (Radarr/Sonarr's recycle bin keeps it if one is set)"
                                f"{blocked}; {then}")


def _file_episodes(cli, item, file_id):
    """Sonarr's episodes in one file, each checked to be this series' and to name this file, in order; [] when it can't
    be told"""
    try:
        eps = cli.get(f"/episode?episodeFileId={file_id}")
    except Exception:                        # noqa: BLE001  file_search_plan decides what that means
        return []
    if not isinstance(eps, list) or not eps or not all(
            isinstance(e, dict) and _plain_int(e.get("id")) and e.get("seriesId") == item and
            e.get("episodeFileId") == file_id for e in eps):
        return []
    return sorted({e["id"]: e for e in eps}.values(), key=lambda e: (_int0(e.get("seasonNumber")),
                                                                     _int0(e.get("episodeNumber")), e["id"]))


def _season_search_reaches_all(cli, item, season, mm, rows):
    """would Sonarr's SeasonSearch look for every episode of this file? It takes monitored episodes only, and "Unmonitor
    Deleted Episodes" may turn them off before it starts. rows: the file's episodes, or [] (not known: then every
    episode of the season must be monitored). True only when Sonarr says all of it plainly"""
    if not isinstance(mm, dict) or mm.get("autoUnmonitorPreviouslyDownloadedEpisodes") is not False:
        return False
    try:
        it = cli.get(f"/series/{item}")
        if not rows:
            rows = [e for e in cli.get(f"/episode?seriesId={item}&seasonNumber={season}")
                    if e["seriesId"] == item and e["seasonNumber"] == season]
        return it["monitored"] is True and bool(rows) and all(e["monitored"] is True for e in rows)
    except Exception:                        # noqa: BLE001  not told plainly: no
        return False


def file_search_plan(cli, app, item, file_id, f, mm):
    """what Replace file… searches for once this file (f: its record) is gone, read before its delete (afterwards no episode names it) ->
    {"body": the one /command, "search": "movie" | "episodes" | "season", "episodes": ["S01E02", ...], "season",
    "rows": Sonarr's episodes in the file, "refused": why nothing may be deleted, or None}.
    Episodes: one EpisodeSearch with exactly the ids the file holds. Sonarr looks for each of those monitored or not
    (EpisodeSearchService → EpisodeSearch with monitoredOnly false), while its SeasonSearch skips unmonitored ones. So
    the season only stands in, when the ids can't be read or are too many, where it can't skip one of them"""
    if app != "sonarr":
        return {"body": safe_command_body(app, "search", item), "search": "movie", "episodes": [], "season": None,
                "rows": [], "refused": None}
    season, rows = f.get("seasonNumber"), _file_episodes(cli, item, file_id)
    out = {"season": season, "rows": rows, "refused": None, "search": "episodes",
           "episodes": [f"S{_int0(e.get('seasonNumber')):02d}E{_int0(e.get('episodeNumber')):02d}" for e in rows]}
    if 1 <= len(rows) <= FILE_SEARCH_MAX:
        return dict(out, body={"name": "EpisodeSearch", "episodeIds": [e["id"] for e in rows]})
    out.update(search="season", body=safe_command_body(app, "search", item, season))
    if not _plain_int(season) or not _season_search_reaches_all(cli, item, season, mm, rows):
        why = (f"this file holds {len(rows)} episodes, more than the {FILE_SEARCH_MAX} this can search for by "
               "episode" if rows else "Sonarr didn't say which episodes this file holds")
        out["refused"] = (f"{why[0].upper()}{why[1:]}, and a search of the whole season skips episodes that aren't "
                          "monitored, so a new copy might never be looked for. Use Interactive Search on the title's "
                          "page instead, or delete the file in Sonarr.")
    return out


def bind_file_search(cli, file_id, plan):
    """let the client send this file's EpisodeSearch of several episodes, once, after its delete (_file_search_write);
    any other search needs no binding (one id, a season, a movie: the page's own search shapes)"""
    several = plan["search"] == "episodes" and len(plan["rows"]) > 1
    cli.file_search = {"file": file_id, "body": plan["body"]} if several else None


def file_search_words(plan):
    """what the search after a file's delete looks for: "a new copy of S01E01 and S01E02" """
    if plan["search"] == "season":
        return f"a new copy in all of season {plan['season']}"
    eps = plan["episodes"]
    return "a new copy" + (" of " + " and ".join(x for x in (", ".join(eps[:-1]), eps[-1]) if x) if eps else "")


def file_unmonitored(cli, app, item, rows, mm):
    """why nothing would look for this file's title once its one search after a delete is over -> "series", "episode"
    (none of the file's episodes, rows, is monitored), "some" (not all of them), "movie" (not monitored now), "setting" (the arr stops monitoring it when its file is deleted: Media Management's
    Unmonitor Deleted Episodes / Movies), or None (it is monitored, or that can't be read)"""
    try:
        it = cli.get(f"/{'movie' if app == 'radarr' else 'series'}/{item}") or {}
    except Exception:                        # noqa: BLE001  only words on the confirm page
        it = {}
    if isinstance(it, dict) and it.get("monitored") is False:
        return "movie" if app == "radarr" else "series"
    off = [e for e in rows if e.get("monitored") is False]
    if off:
        return "episode" if len(off) == len(rows) else "some"
    key = "autoUnmonitorPreviouslyDownloaded" + ("Movies" if app == "radarr" else "Episodes")
    return "setting" if isinstance(mm, dict) and mm.get(key) is True else None


def side_conf_errors(c):
    """config problems in the bazarr, seerr, sab and sub_audit blocks ([] when fine)"""
    errs = []
    url_ok = lambda u: bool(re.match(r"^https?://[^/\s]+", str(u or "")))
    if block_raw(c, "bazarr"):
        for b in block_raw(c, "bazarr"):
            if not isinstance(b, dict) or not url_ok(b.get("url")) or not isinstance(b.get("api_key_env"), str):
                errs.append('bazarr must be {"url": "http://bazarr:6767", "api_key_env": "BAZARR_API_KEY"}, '
                            'plus "instances": [...] (optional: the libraries it serves), or a list of them')
                continue
            bad = [k for k in b if not k.startswith("_") and k not in BAZARR_KEYS]
            if bad:
                errs.append(f"unknown bazarr key(s) {sorted(bad)}")
            ins = b.get("instances")
            if ins is not None and (not isinstance(ins, list) or not all(isinstance(x, str) for x in ins)):
                errs.append("bazarr.instances is a list of Radarr/Sonarr instance names that Bazarr serves")
            elif ins:
                unknown = sorted(set(ins) - set(c.get("instances") or {}))
                if unknown:
                    errs.append(f"bazarr.instances names {unknown}, not in the config's instances")
            ms = b.get("min_score")
            if ms is not None and (isinstance(ms, bool) or not isinstance(ms, (int, float)) or not 0 <= ms <= 100):
                errs.append("bazarr.min_score is a percent from 0 to 100 (a subtitle's score as Bazarr's History "
                            f"shows it; default {BAZARR_MIN_SCORE})")
    for blk, keys, eg, bc in [("seerr", SEERR_KEYS, "http://seerr:5055", c.get("seerr"))] + [
            ("sab", SAB_KEYS, "http://sabnzbd:8080", b) for b in block_raw(c, "sab")]:
        if bc is None:
            continue
        if not isinstance(bc, dict) or not url_ok(bc.get("url")) or not isinstance(bc.get("api_key_env"), str):
            errs.append(f'{blk} must be {{"url": "{eg}", "api_key_env": "NAME_OF_THE_VARIABLE"}} (the key itself '
                        'stays in the environment)')
            continue
        bad = [k for k in bc if not k.startswith("_") and k not in keys]
        if bad:
            errs.append(f"unknown {blk} key(s) {sorted(bad)}")
        pm = bc.get("path_map")
        if pm is not None and (not isinstance(pm, dict) or not all(
                isinstance(k, str) and isinstance(v, str) for k, v in pm.items() if not k.startswith("_"))):
            errs.append(f'{blk}.path_map maps its paths to the same folders here, e.g. {{"/downloads": "/data/usenet"}}')
    errs += language_list_errors(c)
    sa = c.get("sub_audit")
    if sa is not None:
        if not isinstance(sa, dict):
            errs.append('sub_audit must be {"languages": ["English"]}')
        else:
            bad = [k for k in sa if not k.startswith("_") and k not in SUB_AUDIT_KEYS]
            if bad:
                errs.append(f"unknown sub_audit key(s) {sorted(bad)}")
            if sa.get("languages") is not None and not (isinstance(sa["languages"], list) and sa["languages"] and
                                                        all(isinstance(x, str) for x in sa["languages"])):
                errs.append('sub_audit.languages is a list of language names, e.g. ["English"]')
            si = sa.get("instances")
            if si is not None and not (isinstance(si, dict) and all(
                    isinstance(v, list) and all(isinstance(x, str) for x in v) for k, v in si.items()
                    if not k.startswith("_"))):
                errs.append('sub_audit.instances maps an instance to its languages, e.g. {"sonarr-anime": ["English"]}')
            if "low_score_real_groups" in sa and not isinstance(sa["low_score_real_groups"], bool):
                errs.append("sub_audit.low_score_real_groups must be true or false")
    return errs


# ---------------------------------------------------------------- sub-audit
def _lang_set(names):
    """language names (as the arrs write them) -> every code and lowercase name that means them"""
    out = set()
    for nm in names:
        out.add(nm.strip().lower())
        out |= ISO639_2.get(nm.strip().title(), set()) | ISO639_2.get(nm.strip(), set())
        if ISO639_1.get(nm.strip().title()):
            out.add(ISO639_1[nm.strip().title()])
    return out


def unknown_languages(names):
    """the names of a wanted-languages list that mean no language here: every file would look wrong. A name as the
    arrs write it, or a two- or three-letter code, is fine"""
    return [str(x) for x in names if str(x).strip().title() not in ISO639_2
            and not re.fullmatch(r"[A-Za-z]{2,3}", str(x).strip())]


def subtitle_langs(mi, tracks=None, forced=False):
    """the embedded subtitle languages, lowercase: Radarr 7 / Sonarr 5 subtitleStreams[] first, then the file check's
    own read of the tracks (probed_tracks), then the flat "subtitles" text ("eng/kor"). A forced track has only the
    signs and foreign lines, so it isn't a subtitle for the whole film and is left out (forced True: kept)"""
    mi = mi or {}
    for st, k in ((mi.get("subtitleStreams"), "language"), ((tracks or {}).get("subs"), "lang")):
        if isinstance(st, list) and st:
            return [str(x.get(k) or "").strip().lower() for x in st if isinstance(x, dict)
                    and (forced or not x.get("forced")) and str(x.get(k) or "").strip()]
    return [x.strip().lower() for x in re.split(r"[/,]", str(mi.get("subtitles") or "")) if x.strip()]


def _lang_hit(langs, ok):
    """any of these language tags is a wanted one: "en-gb" and "en_US" count as "en" """
    return any(x in ok or re.split(r"[-_]", str(x))[0] in ok for x in langs)


def needs_subs(f, item, wanted):
    """-> None (no subtitle needed: the audio is in a wanted language, or nothing can be told) or the language the
    audio is in, when it isn't a wanted one"""
    ok = _lang_set(wanted)
    langs = [x for x in audio_info(f.get("mediaInfo"))["languages"] if x not in UNKNOWN_LANG and x != "any"]
    ok |= {c for c, nm in CREOLE_OF.items() if nm in wanted}      # a mistyped tag (import-check says so), not a dub
    if langs:      # "en-gb" counts as "en"
        return None if _lang_hit(langs, ok) else "/".join(langs)
    orig = ((item.get("originalLanguage") or {}).get("name") or "").strip()
    if not orig or orig in ("Unknown", "Original", "Any") or orig.lower() in ok:
        return None
    return orig


def sub_row_extra(item, ok):
    """what a sub-audit row needs to say which fix it takes: the title's original language, whether that is a wanted
    one (then the file is a dub: replace it; else it's a foreign original: find a subtitle) and the arr's page slug"""
    orig = ((item.get("originalLanguage") or {}).get("name") or "").strip()
    known = orig and orig not in ("Unknown", "Original", "Any")
    return {"original": orig if known else None, "dub": bool(known and _lang_hit([orig.lower()], ok)),
            "slug": item.get("titleSlug")}


# 1.1.3 (J-01): subtitle files beside a video ("Show - S01E01.en.srt", ".en.sdh.srt", ".English.forced.ass"), read from
# the disk whether or not a Bazarr serves the library. Only a folder listing, only inside storage.path_map's folders
SIDE_SUB_EXT = (".srt", ".ass", ".ssa", ".vtt", ".sub", ".idx", ".sup", ".smi")
SIDE_SUB_FLAGS = frozenset({"sdh", "forced", "hi", "cc", "default", "foreign"})


def side_sub_reader(model):
    """-> langs(item, file): the lowercase languages (as the names write them) of the subtitle files beside an arr's
    file, a set (empty: none there), or None when it wasn't checked: no storage.path_map, a path outside it, a Usenet
    folder, a folder that can't be read, or the video itself not seen there (then the folder isn't the right one).
    A movie's folder with one video counts "<any name>.<lang>.srt" too. Lists folders, opens no file"""
    sc = _storage_conf(model)
    pm, vids = (sc or {}).get("path_map") or {}, tuple((sc or {}).get("video_ext") or STORAGE_VIDEO_EXT)
    forbid, last = usenet_client_dirs(model.c) if pm else [], {}

    def names(d):
        if d not in last:
            last.clear()                          # files come folder by folder: one listing is kept
            try:
                last[d] = os.listdir(d)
            except OSError:
                last[d] = None
        return last[d]

    def langs(it, f):
        ap = _arr_file_path(it, f)
        lp = _map_path(ap, pm) if ap and pm else None
        if not lp:
            return None
        lp = os.path.normpath(lp)
        if usenet_forbidden(lp, forbid):
            return None
        d, base = os.path.split(lp)
        ls = names(d)
        if ls is None or base not in ls:
            return None
        stem = os.path.splitext(base)[0].lower() + "."
        alone = isinstance((f or {}).get("movieId"), int) and sum(x.lower().endswith(vids) for x in ls) == 1
        out = set()
        for x in ls:
            low = x.lower()
            root, ext = os.path.splitext(low)
            if ext not in SIDE_SUB_EXT:
                continue
            if low.startswith(stem):
                tags = root[len(stem):].split(".")
            elif alone:
                tags = root.split(".")[1:]
            else:
                continue
            if {"forced", "foreign"} & set(tags):
                continue            # only signs and foreign lines: not a subtitle for the whole film
            said = [t for t in tags if t and t not in SIDE_SUB_FLAGS and not t.isdigit()][-1:]
            # 1.3.0: "hi" is "hearing impaired" beside a language, and Hindi when no other tag names one
            out |= set(said or (["hi"] if "hi" in tags else []))
        return out
    return langs


def bazarr_serves(c, conf):
    """(the libraries this Bazarr serves, True when that is worked out and not said). A block that names none
    ("instances" left out) isn't one that serves none (1.1.3, J-01): the config's only Bazarr serves its only Radarr
    and its only Sonarr (one Bazarr follows one of each). Several of an app, or several Bazarrs: nothing is guessed"""
    ins = conf.get("instances")
    if ins:
        return [n for n in ins if isinstance(n, str)], False
    c = getattr(c, "c", c)
    if len(bazarr_confs(c)) != 1:
        return [], False
    by = collections.defaultdict(list)
    for n, i in (c.get("instances") or {}).items() if isinstance(c.get("instances"), dict) else ():
        if isinstance(i, dict) and i.get("app") in ("radarr", "sonarr"):
            by[i["app"]].append(n)
    out = [v[0] for _, v in sorted(by.items()) if len(v) == 1]
    return out, bool(out)


def bazarr_for(c, n):
    """the Bazarr that serves library n (bazarr_serves), or None"""
    return next((b for b in bazarr_confs(c) if n in bazarr_serves(c, b)[0]), None)


def bazarr_fits(bc, app, items):
    """True when the titles Bazarr lists are this library's own, by id and name: checked before a Bazarr that names
    no library is read as this one's (another Radarr's ids would clear the wrong rows)"""
    idk = "radarrId" if app == "radarr" else "sonarrSeriesId"
    have = {it.get("id"): str(it.get("title") or "").casefold() for it in items if isinstance(it, dict)}
    rows = [r for r in _bazarr_paged(bc, "/api/movies" if app == "radarr" else "/api/series") if isinstance(r, dict)
            and r.get("title")]
    same = sum(have.get(r.get(idk)) == str(r["title"]).casefold() for r in rows)
    return bool(rows) and same >= 0.9 * len(rows)


SUB_FILES_MAX = 50     # per-file entries a sub-audit row keeps (the rest counted in files_more)


def _sub_done_label(model):
    """the label Let the upgrade search replace… gives (replace_label), or None without the tier data"""
    try:
        return replace_label(model)[1]
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


_SUB_EPISODE_RX = re.compile(r"(?<![A-Za-z0-9])[Ss](\d{1,4})[Ee](\d{1,4})(?!\d)")


def sub_file_entries(files, done_label=None):
    """a sub-audit row's per-file entries (1.0.8 building block 7): [{"file_id", "group", "season", "episode"}] for the
    files it counts (file id in the arr, the release group the arr stores for it, its season or None, and from 1.1.6
    the episode where its name says it: To fix ends a row on the import of that episode only), at most
    SUB_FILES_MAX -> (entries, how many more). A row without this key is from a report before 1.0.8: the page offers
    no per-file button on it until the next check. done_label: files that already carry it (an earlier Let the
    upgrade search replace… press) go last, so the next check's first SUB_FILES_MAX are the ones still to do"""
    if done_label:
        files = sorted(files, key=lambda f: str(f.get("releaseGroup") or "").strip().upper()
                       == str(done_label).upper())
    out = []
    for f in files:
        fid = f.get("id")
        if not isinstance(fid, int) or isinstance(fid, bool) or fid <= 0:
            continue
        sn = f.get("seasonNumber")
        sn = sn if isinstance(sn, int) and not isinstance(sn, bool) else None
        m = _SUB_EPISODE_RX.search(os.path.basename(str(f.get("relativePath") or f.get("path") or "")))
        out.append({"file_id": fid, "group": str(f.get("releaseGroup") or "").strip()[:100], "season": sn,
                    **({"episode": int(m.group(2))} if m and int(m.group(1)) == sn else {})})
    return out[:SUB_FILES_MAX], max(0, len(out) - SUB_FILES_MAX)


def sub_languages(model, n):
    sa = model.c.get("sub_audit") or {}
    return ((sa.get("instances") or {}).get(n) or sa.get("languages") or
            (model.c.get("import_check") or {}).get("languages") or ["English"])


def block_confs(c, block):
    """every server of a block that may be several (LIST_OK_SECTIONS: Bazarr, SABnzbd, NZBGet, qBittorrent): [] for none, else one
    copy per server with its "name": the one the config gives, else the block's own name for the first and block2,
    block3, ... for the rest. c: the config or a model. The one reader of these blocks: a list never reaches code that
    expects one object (a test checks no other code reads them)."""
    c = getattr(c, "c", c)
    bz = c.get(block) if isinstance(c, dict) else None
    out = []
    # an empty qbit object is a qBittorrent too (its address from the arr's download client)
    for i, b in enumerate(bz if isinstance(bz, list) else [bz] if bz or (block == "qbit" and bz == {}) else []):
        if isinstance(b, dict):
            out.append(dict(b, name=b.get("name") or (f"{block}{i + 1}" if i else block)))
    return out


def block_raw(c, block):
    """the config checks' view of a block that may be several: each entry as written (a list's items, or the one
    value, whatever its type), [] when the key is left out"""
    c = getattr(c, "c", c)
    v = c.get(block) if isinstance(c, dict) else None
    return [] if v is None else list(v) if isinstance(v, list) else [v]


def block_is_list(c, block):
    """True when the config writes the block as a list (several servers, even a list of one)"""
    c = getattr(c, "c", c)
    return isinstance(c.get(block) if isinstance(c, dict) else None, list)


def block_conf(c, block, name=None):
    """one server of a list block by its name (block_confs), or the only one when name is None; None when there is
    no such server, or name is None and there are several (a command must then say which)"""
    xs = block_confs(c, block)
    if name is None:
        return xs[0] if len(xs) == 1 else None
    return next((x for x in xs if x["name"] == name), None)


def server_label(block, conf, many):
    """a server as a sentence names it: "SABnzbd" for the only one, "SABnzbd (sab2)" when there are several"""
    lb = MANY_LABEL.get(block, block)
    return f"{lb} ({conf.get('name') or block})" if many else lb


def qbit_conf_errors(c):
    """config problems in the qbit block: one object, or a list of them (several qBittorrents, block_confs). Each
    server's name is a client id (QBIT_SERVER_RX); with several, each needs its own url (the arr fallback picks one
    server only). `writes` (that server's buttons switch) is for a server other than "qbit", whose switch is
    qbit_writes.enabled ([] when fine)"""
    errs = []
    raw = block_raw(c, "qbit")
    for i, qc in enumerate(raw):
        if not isinstance(qc, dict):
            errs.append('qbit must be {"url": "http://host:8080"} plus optional api_key_env or user_env/pass_env '
                        "(or a list of them, one per qBittorrent)")
            continue
        badq = [k for k in qc if not k.startswith("_") and k not in QB_KNOWN_KEYS | {"torrent_roots", "name", "writes"}]
        if badq:
            errs.append(f"unknown qbit key(s) {sorted(badq)} (secrets come from environment variables: "
                        "api_key_env, user_env, pass_env)")
        pm = qc.get("path_map")
        if pm is not None and (not isinstance(pm, dict) or not all(
                isinstance(k, str) and isinstance(v, str) for k, v in pm.items() if not k.startswith("_"))):
            errs.append('qbit.path_map must map paths, e.g. {"/data": "/mnt/user/data/torrents"}')
        nm = qc.get("name")
        if nm is not None and not (isinstance(nm, str) and QBIT_SERVER_RX.match(nm)):
            errs.append('qbit: a server\'s name starts with "qbit" (then letters, digits, - and _), e.g. "qbit2"')
        if "name" in qc and not block_is_list(c, "qbit"):
            errs.append("qbit.name is for a list of qBittorrents (several servers)")
        if "writes" in qc:
            own = qc.get("name") or ("qbit" if i == 0 else f"qbit{i + 1}")
            if not isinstance(qc["writes"], bool):
                errs.append("qbit: a server's writes must be true or false")
            elif own == "qbit" or not block_is_list(c, "qbit"):
                errs.append("qbit.writes: the qBittorrent named qbit is switched by qbit_writes.enabled; writes is "
                            "for another server of the list")
    if len(raw) > 1 and not all(isinstance(q, dict) and q.get("url") for q in raw):
        errs.append("qbit: with several qBittorrents each one needs its url")
    return errs


def many_conf_errors(c):
    """config problems in a list block (several servers): an empty list, a name that isn't one plain word or one two
    servers share ([] when fine)"""
    errs = []
    for blk in sorted(LIST_OK_SECTIONS):
        v = c.get(blk)
        if not isinstance(v, list):
            continue
        if not v:
            errs.append(f"{blk} is an empty list: leave the key out for none")
            continue
        names = [x.get("name") for x in v if isinstance(x, dict)]
        # Bazarr's names were free words before SABnzbd and NZBGet could be several: any short plain name stays
        # good there; a Usenet server's name rides on a command line (act --client), so it is one plain word
        ok = (lambda n: isinstance(n, str) and BAZARR_NAME_RX.match(n)) if blk == "bazarr" else \
            (lambda n: isinstance(n, str) and QBIT_SERVER_RX.match(n)) if blk == "qbit" else \
            (lambda n: isinstance(n, str) and SERVER_NAME_RX.match(n))
        bad = [n for n in names if n is not None and not ok(n)]
        if bad:
            errs.append(f"{blk}: a server's name is one plain lower-case word (letters, digits, - and _), e.g. "
                        f'"{blk}2"')
        got = [x["name"] for x in block_confs(c, blk)]
        if len(set(got)) != len(got):
            errs.append(f"{blk}: two servers have the same name {sorted({n for n in got if got.count(n) > 1})}: "
                        "give each its own")
    return errs


def bazarr_confs(model):
    return block_confs(model, "bazarr")


def _side_obj(client, path, **params):
    """client.get() that must answer with an object (SideClient.get_obj; a test fake without it is checked here)"""
    if hasattr(client, "get_obj"):
        return client.get_obj(path, **params)
    d = client.get(path, **params)
    if d is None:
        return {}
    if not isinstance(d, dict):
        raise RuntimeError(f"{path} did not answer with a JSON object")
    return d


def _bazarr_paged(bc, path, **params):
    rows, start = [], 0
    for _ in range(500):                                  # 500,000 rows at most: never an endless loop
        d = bc.get(path, start=start, length=1000, **params) or {}
        if not isinstance(d, dict) or not isinstance(d.get("data") or [], list):
            raise RuntimeError(f"Bazarr: {path} did not answer with {{data: [...]}}")
        part = d.get("data") or []
        rows += part
        start += len(part)
        total = d.get("total") if isinstance(d, dict) else None
        # a full page with no total means "maybe more": only a short page, or a known total, ends it
        if not part or len(part) < 1000 or (isinstance(total, int) and total and start >= total):
            return rows
    return rows


def _sidecars(rows, id_key):
    """{arr id: {lowercase codes and names of the external, not forced subtitles Bazarr knows}} (embedded ones have no path)"""
    out = {}
    for r in rows:
        s = out.setdefault(r.get(id_key), set())
        for sub in r.get("subtitles") or []:
            if isinstance(sub, dict) and sub.get("path") and not sub.get("forced"):    # forced: signs only
                s |= {str(sub.get(k) or "").lower() for k in ("code2", "code3", "name") if sub.get(k)}
    return out


def bazarr_note(h):
    """one of Bazarr's health lines that is optional hardening, never a problem: its Allowed hosts list is empty (the
    arrs' AllowedHostsCheck, said the same way)"""
    return bool(re.search(r"host ?name (?:checking|check|validation) (?:is )?disabled", str(h or ""), re.I))


def bazarr_report(bc):
    """Bazarr's own view: wanted counts, health issues (notes: the optional ones), throttled providers"""
    out = {"wanted_movies": None, "wanted_episodes": None, "health": [], "notes": [], "providers": []}
    for k, path in (("wanted_movies", "/api/movies/wanted"), ("wanted_episodes", "/api/episodes/wanted")):
        try:
            d = bc.get(path, start=0, length=1) or {}
            out[k] = d.get("total") if isinstance(d, dict) else None
        except RuntimeError as e:
            out.setdefault("errors", []).append(str(e))
    try:
        h = bc.get("/api/system/health") or {}
        out["health"] = [app_words(f"{x.get('object')}: {x.get('issue')}" if isinstance(x, dict) else x)
                         for x in (h.get("data") if isinstance(h, dict) else h) or []][:20]
        out["notes"] = [x for x in out["health"] if bazarr_note(x)]
        out["health"] = [x for x in out["health"] if not bazarr_note(x)]
        if out["notes"] and address_host(getattr(bc, "base", "")):
            out["notes"].append(f"Optional. If you set Bazarr's allowed hosts, include {address_host(bc.base)}: "
                                "Optimizearr calls Bazarr by it, and is refused if it is missing.")
    except RuntimeError as e:
        out.setdefault("errors", []).append(str(e))
    try:
        pv = bc.get("/api/providers") or {}
        # every provider is listed, healthy ones with status "Good": only the others are findings
        out["providers"] = [{"name": x.get("name"), "status": x.get("status"), "retry": x.get("retry")}
                            for x in (pv.get("data") if isinstance(pv, dict) else pv) or [] if isinstance(x, dict)
                            and str(x.get("status") or "").strip().lower() not in ("", "good")]
    except RuntimeError as e:
        out.setdefault("errors", []).append(str(e))
    return out


# ---------------------------------------------------------------- Bazarr score and
# language-profile drift. GETs only (the history, the series/movies lists and the language profiles); never
# /api/system/settings (it carries the providers' passwords and keys). Findings only: nothing is changed.
BAZARR_HISTORY_PAGES = 20      # 20,000 history rows per library at most
BAZARR_FINDINGS_MAX = 200      # rows of each kind per library
BAZARR_DRIFT_MIN_GROUP = 3     # titles of one root folder and original language before a "usual" profile counts
BAZARR_DRIFT_SHARE = 0.6       # the usual profile holds at least this share of its group
BAZARR_DELETED_ACTION = 0      # a history row that removed the subtitle


def bazarr_min_score(conf):
    v = (conf or {}).get("min_score")
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else float(BAZARR_MIN_SCORE)


def _bazarr_score(v):
    """a history row's score as a percent: Bazarr's API sends "92.5%" (or a bare number); None when there is none"""
    if isinstance(v, str):
        m = re.fullmatch(r"\s*(\d{1,3}(?:\.\d+)?)\s*%?\s*", v)
        v = float(m.group(1)) if m else None
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v) if 0 <= v <= 100 else None


def _bazarr_history(bc, path):
    """the newest BAZARR_HISTORY_PAGES pages of a Bazarr history (newest first, as Bazarr sends it)"""
    rows, start = [], 0
    for _ in range(BAZARR_HISTORY_PAGES):
        d = bc.get(path, start=start, length=1000) or {}
        part = [r for r in (d.get("data") or [] if isinstance(d, dict) else []) if isinstance(r, dict)]
        rows += part
        start += len(part)
        total = d.get("total") if isinstance(d, dict) else None
        if not part or len(part) < 1000 or (isinstance(total, int) and total and start >= total):
            break
    return rows


def _bazarr_lang(lg):
    """(code, forced, hi) of a Bazarr language field, and its name"""
    if isinstance(lg, dict):
        code = str(lg.get("code2") or lg.get("code3") or lg.get("name") or "").lower()
        return (code, bool(lg.get("forced")), bool(lg.get("hi"))), str(lg.get("name") or code)
    return (str(lg or "").lower(), False, False), str(lg or "")


def bazarr_low_scores(rows, app, min_score, current=None, missing=None):
    """the subtitles whose newest history entry scored under min_score (percent). Movies: one row per movie;
    series: one row per series (its episodes counted). current: {arr id: set of subtitle paths Bazarr lists now}
    (a subtitle no longer there is left out); missing: {arr id: True} where Bazarr still wants a subtitle."""
    idk = "radarrId" if app == "radarr" else "sonarrSeriesId"
    newest, out = set(), {}
    for r in rows:
        lk, lname = _bazarr_lang(r.get("language"))
        k = (r.get(idk), r.get("sonarrEpisodeId"), lk)
        if k in newest:
            continue
        newest.add(k)
        sc = _bazarr_score(r.get("score"))
        if r.get("action") == BAZARR_DELETED_ACTION or sc is None or sc >= min_score or \
                not isinstance(r.get(idk), int) or isinstance(r.get(idk), bool):
            continue
        sp = r.get("subtitles_path")
        if current is not None and sp and r[idk] in current and sp not in current[r[idk]]:
            continue
        o = out.setdefault(r[idk], {"id": r[idk], "title": str((r.get("title") if app == "radarr" else
                                                                 r.get("seriesTitle")) or "?")[:200],
                                    "score": sc, "languages": [], "episodes": 0, "providers": [],
                                    "missing": bool((missing or {}).get(r[idk]))})
        o["score"] = min(o["score"], sc)
        o["episodes"] += 1 if app == "sonarr" else 0
        if lname and lname not in o["languages"]:
            o["languages"].append(lname[:40])
        pv = str(r.get("provider") or "")[:40]
        if pv and pv not in o["providers"]:
            o["providers"].append(pv)
    return sorted(out.values(), key=lambda x: (x["score"], x["title"]))[:BAZARR_FINDINGS_MAX]


def bazarr_language_profiles(bc):
    """{profile id: {"name", "langs": [[code, forced, hi], ...]}} from /api/system/languages/profiles"""
    d = bc.get("/api/system/languages/profiles") or []
    rows = d.get("data") if isinstance(d, dict) else d
    out = {}
    for p in rows or []:
        if not isinstance(p, dict) or p.get("profileId") is None:
            continue
        langs = sorted({(str(i.get("language") or "").lower(), str(i.get("forced")).lower() in ("true", "1"),
                         str(i.get("hi")).lower() in ("true", "1")) for i in p.get("items") or [] if isinstance(i, dict)})
        out[p["profileId"]] = {"name": str(p.get("name") or f"#{p['profileId']}")[:80], "langs": [list(x) for x in langs]}
    return out


def _root_of(it):
    r = it.get("rootFolderPath")
    if isinstance(r, str) and r:
        return r.rstrip("/")
    return os.path.dirname(str(it.get("path") or "").rstrip("/"))


def bazarr_profile_drift(items, bz_rows, app, profiles):
    """titles whose Bazarr language profile differs from the usual one of their siblings (the titles in the same root
    folder with the same original language, when one profile holds BAZARR_DRIFT_SHARE of them), or that have none
    while their siblings do. -> rows"""
    idk = "radarrId" if app == "radarr" else "sonarrSeriesId"
    prof = {}
    for r in bz_rows or []:
        if isinstance(r, dict) and isinstance(r.get(idk), int):
            prof[r[idk]] = r.get("profileId")
    groups = collections.defaultdict(list)
    for it in items or []:
        if isinstance(it, dict) and it.get("id") in prof:
            lang = str((it.get("originalLanguage") or {}).get("name") or "?")
            groups[(_root_of(it), lang)].append(it)
    out = []
    pname = lambda i: (profiles.get(i) or {}).get("name") if i is not None else None   # noqa: E731
    for (root, lang), its in sorted(groups.items()):
        if len(its) < BAZARR_DRIFT_MIN_GROUP:
            continue
        cnt = collections.Counter(prof[i["id"]] for i in its)
        usual, k = cnt.most_common(1)[0]
        if usual is None or k / len(its) < BAZARR_DRIFT_SHARE:
            continue
        for it in its:
            have = prof[it["id"]]
            if have == usual:
                continue
            out.append({"id": it["id"], "title": str(it.get("title") or "?")[:200], "year": it.get("year"),
                        "profile": pname(have), "usual": pname(usual) or f"#{usual}", "root": root[:200],
                        "language": lang[:40], "share": f"{k} of {len(its)}"})
    return out[:BAZARR_FINDINGS_MAX]


def bazarr_instance_drift(profiles_by):
    """language profiles with the same name but other languages in two Bazarrs: {name: {bazarr: langs}} -> rows"""
    names = collections.defaultdict(dict)
    for bname, profs in sorted(profiles_by.items()):
        for p in (profs or {}).values():
            names[p["name"]].setdefault(bname, p["langs"])
    out = []
    for n, by in sorted(names.items()):
        if len(by) > 1 and len({json.dumps(v) for v in by.values()}) > 1:
            out.append({"profile": n, "bazarr": {b: ["+".join([x[0]] + (["forced"] if x[1] else []) +
                                                              (["hi"] if x[2] else [])) for x in v]
                                                 for b, v in by.items()}})
    return out


def bazarr_extras(res, app, items, bc, bname, conf, profiles, bz_rows=None):
    """sub-audit's Bazarr findings for one library (in res): low_scores, profile_drift. Errors go in a note."""
    try:
        if bz_rows is None:
            bz_rows = _bazarr_paged(bc, "/api/movies" if app == "radarr" else "/api/series")
        idk = "radarrId" if app == "radarr" else "sonarrSeriesId"
        current = {r[idk]: {str(s.get("path")) for s in r.get("subtitles") or [] if isinstance(s, dict)
                            and s.get("path")} for r in bz_rows if isinstance(r, dict) and r.get(idk) is not None} \
            if app == "radarr" else None
        missing = {r.get(idk): bool(r.get("missing_subtitles") if app == "radarr" else r.get("episodeMissingCount"))
                   for r in bz_rows if isinstance(r, dict)}
        hist = _bazarr_history(bc, "/api/movies/history" if app == "radarr" else "/api/episodes/history")
        res["min_score"] = bazarr_min_score(conf)
        res["low_scores"] = bazarr_low_scores(hist, app, res["min_score"], current, missing)
        if profiles is not None:
            res["profile_drift"] = bazarr_profile_drift(items, bz_rows, app, profiles)
    except (RuntimeError, AttributeError, TypeError) as e:
        res["bazarr_note"] = f"{bname}: scores and language profiles not read ({redact(str(e))[:100]})"


def sub_audit(model, clients, make_bazarr=None):
    """files whose audio isn't in a wanted language and that have no wanted-language subtitle, embedded or (from
    Bazarr) external. Read-only."""
    make_bazarr = make_bazarr or (lambda conf: SideClient("Bazarr", conf, header="X-API-KEY"))
    skip = set((model.c.get("sub_audit") or {}).get("skip_instances") or [])
    baz, served, guessed, side_of = {}, {}, set(), side_sub_reader(model)
    tracks_of = probed_tracks(model)
    for conf in bazarr_confs(model):
        try:
            baz[conf["name"]] = {"client": make_bazarr(conf), "conf": conf}
        except RuntimeError as e:
            baz[conf["name"]] = {"error": str(e), "conf": conf}
        ns, said = bazarr_serves(model, conf)
        for n in ns:
            served[n] = conf["name"]
        guessed |= set(ns) if said else set()
    rep = {"at": now().isoformat(timespec="seconds"), "instances": {}, "bazarr": {}}
    for name, b in baz.items():
        rep["bazarr"][name] = {"error": b["error"]} if "error" in b else bazarr_report(b["client"])
        if "error" not in b:
            try:
                b["profiles"] = bazarr_language_profiles(b["client"])
            except (RuntimeError, AttributeError) as e:
                b["profiles"] = None
                rep["bazarr"][name].setdefault("errors", []).append(
                    f"language profiles not read: {redact(str(e))[:100]}")
    rep["profile_drift"] = bazarr_instance_drift({k: b.get("profiles") for k, b in baz.items() if b.get("profiles")})
    for n, (cli, app, ver) in sorted(clients.items()):
        if n in skip:
            continue
        wanted = sub_languages(model, n)
        ok = _lang_set(wanted)
        bname = served.get(n)
        bc = (baz.get(bname) or {}).get("client") if bname else None
        res = {"app": app, "languages": wanted, "bazarr": bname, "checked": 0, "need": 0, "embedded": 0,
               "sidecar": 0, "missing": [], "note": None,
               # 1.1.3 (J-01): files whose subtitle files beside the video weren't checked (no Bazarr read them and the
               # folder isn't readable here); each row says its own (side_unchecked)
               "side_unchecked": 0}
        rep["instances"][n] = res
        if bname and not bc:
            res["note"] = f"{bname} not read ({baz[bname]['error'][:100]}): external subtitles are not counted"
        try:
            items = cli.get("/movie" if app == "radarr" else "/series") or []
            if bc and n in guessed:
                try:
                    fits = bazarr_fits(bc, app, items)
                except (RuntimeError, AttributeError, TypeError):
                    fits = False
                if not fits:
                    bc = bname = res["bazarr"] = None
            bz_read = bool(bc)
            if app == "radarr":
                side, bz_rows = {}, None
                if bc:
                    try:
                        bz_rows = _bazarr_paged(bc, "/api/movies")
                        side = _sidecars(bz_rows, "radarrId")
                    except RuntimeError as e:
                        bz_read = False
                        res["note"] = f"{bname}: {str(e)[:100]}; external subtitles are not counted"
                    if bz_rows is not None:
                        bazarr_extras(res, app, items, bc, bname, baz[bname]["conf"], baz[bname].get("profiles"),
                                      bz_rows)
                byid = {it["id"]: it for it in items}
                ids = [it["id"] for it in items if it.get("hasFile")]
                for i in range(0, len(ids), 200):
                    for f in cli.get("/moviefile?" + "&".join(f"movieId={x}" for x in ids[i:i + 200])) or []:
                        it = byid.get(f.get("movieId")) or {}
                        res["checked"] += 1
                        aud = needs_subs(f, it, wanted)
                        if not aud:
                            continue
                        res["need"] += 1
                        if _lang_hit(subtitle_langs(f.get("mediaInfo"), tracks_of(it, f)), ok):
                            res["embedded"] += 1
                        elif _lang_hit(side.get(it.get("id"), set()), ok):
                            res["sidecar"] += 1
                        else:
                            here = side_of(it, f)
                            if here and _lang_hit(here, ok):
                                res["sidecar"] += 1
                                continue
                            un = int(here is None and not bz_read)
                            res["side_unchecked"] += un
                            ents, more = sub_file_entries([f])
                            res["missing"].append(dict({"title": it.get("title"), "year": it.get("year"),
                                                        "id": it.get("id"), "audio": aud, "files": 1, "seasons": [],
                                                        "side_unchecked": un,
                                                        "subs": "/".join(subtitle_langs(f.get("mediaInfo"),
                                                                                         tracks_of(it, f))) or "none",
                                                        "file_rows": ents, "files_more": more},
                                                       **sub_row_extra(it, ok)))
                res["missing"].sort(key=lambda r: (-r["files"], str(r["title"])))
                continue
            if bc:
                bazarr_extras(res, app, items, bc, bname, baz[bname]["conf"], baz[bname].get("profiles"))
            for it in items:
                if not (it.get("statistics") or {}).get("episodeFileCount", 1):
                    continue
                files = cli.get(f"/episodefile?seriesId={it['id']}") or []
                lack = []
                for f in files:
                    res["checked"] += 1
                    aud = needs_subs(f, it, wanted)
                    if not aud:
                        continue
                    res["need"] += 1
                    if _lang_hit(subtitle_langs(f.get("mediaInfo"), tracks_of(it, f)), ok):
                        res["embedded"] += 1
                    else:
                        lack.append((f, aud))
                bz_ok = bool(bc)
                if lack and bc:
                    try:
                        eps = cli.get(f"/episode?seriesId={it['id']}") or []
                        side = _sidecars(_side_obj(bc, "/api/episodes", **{"seriesid[]": it["id"]}).get("data")
                                         or [], "sonarrEpisodeId")
                        have = {e.get("episodeFileId") for e in eps if _lang_hit(side.get(e.get("id"), set()), ok)}
                        res["sidecar"] += sum(1 for f, _ in lack if f.get("id") in have)
                        lack = [(f, a) for f, a in lack if f.get("id") not in have]
                    except (RuntimeError, AttributeError) as e:
                        bz_ok = False
                        res["note"] = f"{bname}: {str(e)[:100]}; external subtitles are not counted"
                un, still = 0, []
                for f, a in lack:
                    here = side_of(it, f)
                    if here and _lang_hit(here, ok):
                        res["sidecar"] += 1
                        continue
                    un += here is None and not bz_ok
                    still.append((f, a))
                lack = still
                res["side_unchecked"] += un
                if lack:
                    ents, more = sub_file_entries(sorted((f for f, _ in lack), key=lambda f: (
                        f.get("seasonNumber") if isinstance(f.get("seasonNumber"), int) else -1,
                        f.get("id") if isinstance(f.get("id"), int) else 0)), done_label=_sub_done_label(model))
                    res["missing"].append({**sub_row_extra(it, ok), "title": it.get("title"), "year": it.get("year"),
                                           "file_rows": ents, "files_more": more,
                                           "id": it.get("id"),
                                           "audio": collections.Counter(a for _, a in lack).most_common(1)[0][0],
                                           "files": len(lack), "side_unchecked": un,
                                           "seasons": sorted({f.get("seasonNumber") for f, _ in lack
                                                              if f.get("seasonNumber") is not None}),
                                           "subs": "/".join(sorted({x for f, _ in lack
                                                                    for x in subtitle_langs(f.get("mediaInfo"), tracks_of(it, f))}))
                                           or "none"})
        except Exception as e:                  # one library that can't be read mustn't stop the audit
            res["note"] = f"not read ({redact(str(e))[:100]}): its files were not checked"
            res["unread"] = redact(str(e))[:200]
            continue
        res["missing"].sort(key=lambda r: (-r["files"], str(r["title"])))
    return rep


def sub_audit_keep(model, rep, old):
    """a library this run couldn't read keeps its last results, with their own date (kept_at), and is named: it never
    looks as if every file had a subtitle"""
    skip = set((model.c.get("sub_audit") or {}).get("skip_instances") or [])
    unread = {n: why for n, why in unread_libraries(model).items() if n not in skip}
    unread.update({n: r.pop("unread") for n, r in rep["instances"].items() if "unread" in r})
    was = old.get("instances") if isinstance(old, dict) and isinstance(old.get("instances"), dict) else {}
    for n in unread:
        r = was.get(n)
        if isinstance(r, dict) and isinstance(r.get("missing"), list) and isinstance(r.get("languages"), list):
            rep["instances"][n] = dict(r, kept_at=str(r.get("kept_at") or old.get("at") or ""))
    rep.update(not_read=sorted(unread), unread=unread)


def cmd_sub_audit(model, args):
    banner(model, "sub-audit")
    clients = connect(model, args.only)
    rep = sub_audit(model, clients)
    sub_audit_keep(model, rep, read_json_quiet(state_path(model, "sub-audit.json")))
    write_json_atomic(state_path(model, "sub-audit.json"), rep)
    lacking = unknown = 0
    for n, why in rep["unread"].items():
        print(f"\n## {n}: NOT READ: {why}" + (f"; its results from {rep['instances'][n]['kept_at'][:10]} are kept"
                                             if (rep["instances"].get(n) or {}).get("kept_at") else ""))
    for n, r in rep["instances"].items():
        un = r.get("side_unchecked") or 0
        miss = sum(x["files"] for x in r["missing"]) - un
        lacking += miss
        unknown += un
        print(f"\n## {n} ({'/'.join(r['languages'])}): {r['checked']} files; {r['need']} not in a wanted language: "
              f"{r['embedded']} with an embedded subtitle, {r['sidecar']} with an external one"
              f"{' (' + r['bazarr'] + ')' if r['bazarr'] else ''}, {miss} with none"
              + (f", {un} not checked for a subtitle file beside the video" if un else ""))
        if r["note"]:
            print(f"  note: {r['note']}")
        if un and not r["bazarr"]:
            print("  note: no Bazarr is listed for this library and its media folder can't be read here "
                  "(storage.path_map), so its .srt files were not checked")
        if r.get("bazarr_note"):
            print(f"  note: {r['bazarr_note']}")
        for x in (r.get("low_scores") or [])[:args.show]:
            print(f"  LOW SCORE {x['title']}: {x['score']:g}% (under {r.get('min_score', BAZARR_MIN_SCORE):g}%)"
                  + (f", {x['episodes']} episode(s)" if x.get("episodes") else "") +
                  f"; {'/'.join(x['languages']) or '?'}" + (f" from {'/'.join(x['providers'])}" if x["providers"] else ""))
        for x in (r.get("profile_drift") or [])[:args.show]:
            print(f"  PROFILE   {x['title']}: Bazarr language profile {x['profile'] or 'none'}, its siblings use "
                  f"{x['usual']} ({x['share']} in {x['root']}, {x['language']})")
        for x in r["missing"][:args.show]:
            where = f" S{','.join(str(s) for s in x['seasons'][:6])}" if x["seasons"] else ""
            yr = "" if not x["year"] or _SHOW_YEAR.search(str(x["title"])) else f" ({x['year']})"
            print(f"  {'DUBBED ' if x.get('dub') else 'NO SUBS'}  {x['title']}{yr}{where}: audio {x['audio']}"
                  + (f" (original {x['original']})" if x.get("original") else "")
                  + (f", {x['files']} file(s)" if x["files"] > 1 else "") + f"; embedded subs: {x['subs']}")
        if len(r["missing"]) > args.show:
            print(f"  ... {len(r['missing']) - args.show} more title(s) in sub-audit.json")
    bad = sum(len(r.get("low_scores") or []) + len(r.get("profile_drift") or []) for r in rep["instances"].values())
    for d in rep.get("profile_drift") or []:
        bad += 1
        print(f"\n## Bazarr language profile '{d['profile']}' differs between Bazarrs: " +
              "; ".join(f"{b}: {', '.join(v) or 'none'}" for b, v in sorted(d["bazarr"].items())))
    for name, b in rep["bazarr"].items():
        if b.get("error"):
            bad += 1
            print(f"\n## Bazarr {name}: NOT READ: {b['error']}")
            continue
        print(f"\n## Bazarr {name}: wanted {b['wanted_movies']} movie(s), {b['wanted_episodes']} episode(s)")
        for h in b["health"]:
            bad += 1
            print(f"  HEALTH  {h}")
        for h in b.get("notes") or []:
            print(f"  NOTE    {h}")
        for pv in b["providers"]:
            bad += 1
            print(f"  PROVIDER {pv['name']}: {pv['status']}" + (f" (retry {pv['retry']})" if pv.get("retry") else ""))
        for e in b.get("errors") or []:
            bad += 1
            print(f"  note: {e}")
    print(f"\nSUB AUDIT: {lacking} file(s) with no subtitle in a wanted language; "
          + (f"{unknown} not checked for a subtitle file; " if unknown else "") + f"{bad} Bazarr finding(s)"
          + not_read_words(rep["not_read"], [n for n in rep["not_read"] if (rep["instances"].get(n) or {}).get("kept_at")])
          + ". It only reads.")
    return 1 if lacking or bad or rep["not_read"] else 0


# ---------------------------------------------------------------- requests-audit (Seerr / Overseerr / Jellyseerr)
SEERR_REQ = {1: "pending approval", 2: "approved", 3: "declined", 4: "failed", 5: "completed"}
SEERR_MEDIA = {1: "unknown", 2: "pending", 3: "processing", 4: "partially available", 5: "available",
               6: "blocklisted", 7: "deleted"}


def _seerr_media_status(r):
    """the media status this request is about: a 4K request follows status4k (the 1080p copy has its own status)"""
    media = r.get("media") or {}
    return media.get("status4k") if r.get("is4k") else media.get("status")


def seerr_requests(sc, days, now_ts=None):
    """open requests from the last `days`: not declined, not completed, media not fully available"""
    now_ts = now_ts or time.time()
    cut = utc_from_ts(now_ts - days * 86400).strftime("%Y-%m-%dT%H:%M:%S")
    out, skip = [], 0
    for _ in range(SEERR_MAX_PAGES):
        d, rows = _seerr_page(sc, skip)
        for r in rows:
            if not isinstance(r, dict):
                continue
            created = str(r.get("createdAt") or "")[:19]
            if created and created < cut:          # newest first; one without a date doesn't end the paging
                return out
            if r.get("status") in (3, 5) or _seerr_media_status(r) == 5:
                continue
            out.append(r)
        skip += len(rows)
        if _seerr_last_page(d, rows, skip):
            return out
    return out                                    # a Seerr that ignores skip would page forever: stop at the cap


SEERR_MAX_PAGES = 200


def request_seasons_state(eps, seasons, now_ts):
    """1.1.3 (MEDIA-5): where a TV request's seasons stand, from Sonarr's own episode records -> {"have", "missing" (aired,
    no file), "unmonitored" (still to come, and nothing will grab them), "coming", "next" (the first air date still to
    come, or "")}; None when a requested season has no episode there (no claim)"""
    out, dates, seen = {"have": 0, "missing": 0, "unmonitored": 0, "coming": 0, "next": ""}, [], set()
    for e in eps or []:
        if not isinstance(e, dict) or e.get("seasonNumber") not in seasons:
            continue
        seen.add(e["seasonNumber"])
        air = _iso_ts(e.get("airDateUtc"))
        if e.get("hasFile"):
            out["have"] += 1
        elif air is not None and air <= now_ts:
            out["missing"] += 1
        elif not e.get("monitored"):
            out["unmonitored"] += 1
        else:
            out["coming"] += 1
            if air is not None:
                dates.append(air)
    out["next"] = _day(min(dates)) if dates else ""
    return out if seen == set(seasons) else None


def requests_audit(model, clients, sc, days=60, now_ts=None, title_lookup=50):
    """one blocker per open Seerr request: Seerr itself (approval, failed send), the arr (not added, not monitored),
    the sweep's view (why-not), the queue, or Plex not showing a file the arr has"""
    now_ts = now_ts or time.time()
    reqs = seerr_requests(sc, days, now_ts)
    lists, out, cli_of = {}, [], {n: c[0] for n, c in clients.items()}
    unread = unread_libraries(model)
    for n, (cli, app, ver) in sorted(clients.items()):
        try:
            lists[n] = (app, cli.get("/movie" if app == "radarr" else "/series") or [])
        except Exception as e:
            lists[n] = (app, None)
            unread[n] = redact(str(e))[:200]
    for n, why in sorted(unread.items()):
        print(f"  note: {n} not read ({why[:80]}); a request it may have is not called missing")
    down = {a: [n for n in sorted(unread) if (lists.get(n) or (model.c["instances"][n].get("app"),))[0] == a]
            for a in ("radarr", "sonarr")}
    lookups = 0
    on = [v for k, v in LS_LABEL.items() if isinstance(model.c.get(k), dict)]
    server = on[0] if len(on) == 1 else "your media server"
    for r in reqs:
        media = r.get("media") or {}
        kind = r.get("type") or media.get("mediaType")
        app = "radarr" if kind == "movie" else "sonarr"
        tmdb, tvdb = media.get("tmdbId"), media.get("tvdbId")
        hits = []
        for n, (a, items) in lists.items():
            if a != app or not items:
                continue
            for it in items:
                if (app == "radarr" and tmdb and it.get("tmdbId") == tmdb) or \
                        (app == "sonarr" and ((tvdb and it.get("tvdbId") == tvdb) or (tmdb and it.get("tmdbId") == tmdb))):
                    hits.append((n, it))
        title = year = None
        if hits:
            title, year = hits[0][1].get("title"), hits[0][1].get("year")
        elif tmdb and lookups < title_lookup:
            lookups += 1
            try:
                info = _side_obj(sc, f"/api/v1/{'movie' if app == 'radarr' else 'tv'}/{int(tmdb)}")
                title = info.get("title") or info.get("name")
                year = str(info.get("releaseDate") or info.get("firstAirDate") or "")[:4] or None
            except (RuntimeError, ValueError):
                pass
        row = {"id": r.get("id"), "type": kind, "title": title or f"tmdb {tmdb}", "year": year,
               "is4k": bool(r.get("is4k")), "requested_by": ((r.get("requestedBy") or {}).get("displayName") or ""),
               "created": str(r.get("createdAt") or "")[:10], "status": SEERR_REQ.get(r.get("status"), "?"),
               "media_status": SEERR_MEDIA.get(_seerr_media_status(r), "?"),
               "seasons": sorted(s["seasonNumber"] for s in r.get("seasons") or []
                                  if isinstance(s, dict) and isinstance(s.get("seasonNumber"), int)),
               "instances": [n for n, _ in hits], "blocker": "", "detail": []}
        out.append(row)
        if r.get("status") == 1:
            row["blocker"] = "waiting for approval in Seerr"
            continue
        if r.get("status") == 4:
            row["blocker"] = "Seerr could not send it to Radarr/Sonarr (request failed): retry it in Seerr"
            continue
        if not hits and down[app]:
            row.update(note="unread", blocker=f"not known: {', '.join(down[app])} couldn't be read, and no other "
                                              f"{'Radarr' if app == 'radarr' else 'Sonarr'} has it")
            continue
        if not hits:
            row["blocker"] = (f"approved, but no {'Radarr' if app == 'radarr' else 'Sonarr'} has it: Seerr's send "
                              "failed or the title was removed from Radarr/Sonarr")
            continue
        picks = hits
        if row["is4k"]:
            k4 = [h for h in hits if is_4k(h[0], model)]
            picks = k4 or hits
        else:
            picks = [h for h in hits if not is_4k(h[0], model)] or hits
        # the library that has the file, then one that looks for it: a spare copy elsewhere is not what's missing
        n, it = max(picks, key=lambda h: (bool(h[1].get("hasFile") if app == "radarr" else
                                               (h[1].get("statistics") or {}).get("episodeFileCount")),
                                          bool(h[1].get("monitored"))))
        if not it.get("monitored") and not (app == "radarr" and it.get("hasFile")):
            row["blocker"] = f"{n} has it but it isn't monitored"
            continue
        if app == "radarr" and it.get("hasFile"):
            row["blocker"] = (f"{n} has the file; {server} hasn't shown it yet or Seerr hasn't synced (Seerr scans "
                              f"{server} on a schedule)")
            continue
        if app == "sonarr" and row["seasons"]:
            at = request_seasons_state(_safe_get(cli_of[n], f"/episode?seriesId={it.get('id')}", []), row["seasons"], now_ts)
            if at and at["coming"] and not at["missing"] and not at["unmonitored"]:
                when = f"the next one airs {at['next']}" if at["next"] else "the next one has no air date yet"
                if not at["have"]:
                    # nothing to find yet, as a film that isn't released yet: a note, not a stuck request
                    row.update(note="unaired", blocker=f"{n}: no episode has aired yet; " + when)
                    continue
                if row["media_status"] == "partially available":
                    row.update(note="airing", blocker=f"{n} has every episode that has aired; {when}")
                    continue
            if at and at["unmonitored"] and not at["missing"]:
                row["blocker"] = (f"{n}: {plural_n(at['unmonitored'], 'episode')} still to come "
                                  f"{'is' if at['unmonitored'] == 1 else 'are'} not monitored, so nothing will grab "
                                  f"{'it' if at['unmonitored'] == 1 else 'them'}")
                continue
            st = {s.get("seasonNumber"): s.get("statistics") or {} for s in it.get("seasons") or []}
            done = [sn for sn in row["seasons"] if (st.get(sn) or {}).get("episodeFileCount") and
                    (st[sn].get("episodeFileCount") or 0) >= (st[sn].get("episodeCount") or 1)]
            if done and len(done) == len(row["seasons"]):
                row["blocker"] = (f"{n} has every requested season; {server} hasn't shown them yet or Seerr hasn't "
                                  "synced")
                continue
        if app == "radarr" and it.get("isAvailable") is False:
            # 1.1.6 (S4-3): before the upgrade search's view, which says "a protected library" of a Read only one first
            row["blocker"] = f"{n}: not released yet as Radarr counts it"
            continue
        try:
            w = why_not(model, clients, row["title"], now_ts=now_ts, picks=[(n, it)])
        except Exception as e:                        # one title the arr can't explain mustn't stop the audit
            row["blocker"] = f"{n} has it, but its state could not be read ({redact(str(e))[:100]})"
            continue
        t = (w["titles"] or [{}])[0]
        row["blocker"] = f"{n}: {t.get('verdict') or 'no verdict'}"
        for x in t.get("targets") or []:
            nm = x.get("near_miss") or {}
            if nm.get("reasons"):
                row["detail"].append((f"S{x['season']} " if x["season"] != "" else "") +
                                     f"releases rejected for: {nm['reasons'][0][0][:90]}")
    return {"at": now().isoformat(timespec="seconds"), "days": days, "requests": out,
            "not_read": sorted(unread), "unread": unread}


def cmd_requests_audit(model, args):
    banner(model, "requests-audit")
    conf = model.c.get("seerr")
    if not conf:
        print('requests-audit needs a seerr block: {"url": "http://seerr:5055", "api_key_env": "SEERR_API_KEY"} '
              "(Seerr, Overseerr and Jellyseerr all work; the key is in Settings > General)")
        return 0
    try:
        sc = SideClient("Seerr", conf, header="X-Api-Key")
        clients = connect(model, args.only)
        rep = requests_audit(model, clients, sc, args.days or conf.get("days") or 60)
    except RuntimeError as e:
        print(f"STOP: {e}")
        return 2
    write_json_atomic(state_path(model, "requests-audit.json"), rep)
    for r in rep["requests"]:
        what = f"{r['title']}" + (f" ({r['year']})" if r["year"] else "") + (" [4K]" if r["is4k"] else "") + \
            (f" S{','.join(str(s) for s in r['seasons'])}" if r["seasons"] else "")
        # never who asked: this is kept in the job's log, which every reader of the page can open
        print(f"\n  #{r['id']} {r['type']} {what}: requested {r['created']}; Seerr: {r['status']}, {r['media_status']}")
        print(f"     WHY  {r['blocker']}")
        for d in r["detail"][:3]:
            print(f"          {d}")
    print(f"\nREQUESTS AUDIT: {len(rep['requests'])} open request(s) from the last {rep['days']:g} days"
          f"{not_read_words(rep['not_read'])}. It only reads.")
    return 1 if rep["requests"] or rep["not_read"] else 0


# ---------------------------------------------------------------- usenet-audit (SABnzbd)
SAB_BUSY = ("Verifying", "Repairing", "Extracting", "Moving", "Running", "QuickCheck", "Fetching")


def _sab_mb(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def _sab_get(sab, **params):
    """one SABnzbd API call. SABnzbd answers a wrong key or a bad call with HTTP 200 and {"status": false, "error"}:
    that is an error here, not an empty answer"""
    d = sab.get("/api", output="json", **params)
    if d is None:                                    # an empty answer: nothing there
        return {}
    if not isinstance(d, dict) or d.get("error") or d.get("status") is False:
        why = str(d.get("error") or "status false")[:100] if isinstance(d, dict) else "not a JSON object"
        raise RuntimeError(f"SABnzbd: {redact(why)}")
    return d


def sab_snapshot(sab, days=7):
    """SABnzbd's queue, recent history, warnings and a few settings. get_config is asked for each SAB_MISC_KEEP
    keyword on its own, so SABnzbd's own API keys and password are never read."""
    snap = {"ok": True, "version": None, "queue": {}, "history": [], "warnings": [], "settings": {}}
    try:
        snap["version"] = _sab_get(sab, mode="version").get("version")
        snap["queue"] = _sab_get(sab, mode="queue", limit=500).get("queue") or {}
        h = _sab_get(sab, mode="history", limit=500).get("history") or {}
        cut = time.time() - days * 86400
        snap["history"] = [x for x in h.get("slots") or [] if (x.get("completed") or 0) >= cut or
                           x.get("status") in SAB_BUSY or not x.get("completed")]
        w = _sab_get(sab, mode="warnings").get("warnings") or []
        snap["warnings"] = [redact(str((x.get("text") if isinstance(x, dict) else x) or ""))[:200] for x in w
                            if x][-20:]
        for k in SAB_MISC_KEEP:
            # one keyword at a time: the whole misc section would also bring SABnzbd's own API keys and password
            misc = (_sab_get(sab, mode="get_config", section="misc", keyword=k).get("config") or {}).get("misc")
            if isinstance(misc, dict) and k in misc:
                snap["settings"][k] = misc[k]
    except RuntimeError as e:
        snap.update(ok=False, why=str(e))
    return snap


def usenet_findings(snap, arr_queue, arr_imported, path_map=None, stuck_hours=6, now_ts=None, exists=os.path.exists,
                    all_read=True, removed=None):
    """-> [{"kind", "text"}] from a SABnzbd snapshot plus the arrs' usenet queue rows and imported download ids.
    all_read False (a library couldn't be read, it may have imported it): nothing is called "no app imported it".
    removed: {download id in lower case: why queue cleaning took it off the arr's queue}: no app will import those"""
    now_ts = now_ts or time.time()
    out = []
    q = snap.get("queue") or {}
    if q.get("paused") in (True, "True", "true", 1):
        free = _sab_mb(q.get("diskspace1"))
        why = f"{free:.1f} GB free on its download disk" if q.get("diskspace1") is not None else ""
        out.append({"kind": "paused", "key": "paused", "text": "SABnzbd is paused" + (f" ({why})" if why else "") +
                    (f"; resumes in {q['pause_int']} min" if str(q.get("pause_int") or "0") not in ("0", "") else "")})
    for s in q.get("slots") or []:
        if s.get("status") == "Paused":
            out.append({"kind": "item_paused", "key": str(s.get("nzo_id") or s.get("filename") or "")[:200],
                        "text": f"queued download paused: {s.get('filename')}"})
        elif s.get("status") in ("Fetching", "Propagating", "Grabbing"):
            out.append({"kind": "waiting", "key": str(s.get("nzo_id") or s.get("filename") or "")[:200],
                        "text": f"{s.get('status')}: {s.get('filename')}"})
    busy, fails = [], collections.Counter()
    imported = set(arr_imported)
    for h in snap.get("history") or []:
        st = h.get("status")
        if st == "Failed":
            msg = re.sub(r"\d+", "#", app_words(h.get("fail_message") or "failed"))[:90]
            fails[msg] += 1
        elif st in SAB_BUSY:
            busy.append(h)
        elif all_read and st == "Completed" and h.get("category") not in (None, "", "*", "Default") and \
                h.get("nzo_id") not in imported and str(h.get("nzo_id") or "").lower() not in imported and (now_ts - (h.get("completed") or now_ts)) > stuck_hours * 3600:
            path = h.get("storage") or ""
            loc = _map_path(path, path_map) if path_map and path else None
            there = exists(loc) if loc else None
            if there is False:
                continue                       # gone from complete/: imported by another route or cleaned by hand
            size = _num_or_none(h.get("bytes"))
            why = (removed or {}).get(str(h.get("nzo_id") or "").lower())
            out.append({"kind": "not_imported", "key": str(h.get("nzo_id") or h.get("name") or "")[:200],
                        "text": f"completed {int((now_ts - h['completed']) / 3600)} h ago "
                        f"and no app imported it: {h.get('name')} [{h.get('category')}]" +
                        (f", {size / 1e9:.1f} GB" if size else "") + (" (still in complete/)" if there else ""),
                        **({"removed": why} if why else {})})
    for msg, c in fails.most_common(8):
        out.append({"kind": "failed", "key": msg, "text": f"{c} failed download(s): {msg}"})
    if busy:
        out.append({"kind": "post_processing", "key": "post_processing",
                    "text": f"{len(busy)} download(s) in post-processing: " +
                    ", ".join(f"{h.get('status')} {str(h.get('name'))[:50]}" for h in busy[:4])})
    for w in snap.get("warnings") or []:
        out.append({"kind": "warning", "key": str(w)[:200], "text": w})
    for r in arr_queue:
        st = r.get("trackedDownloadState") or ""
        if r.get("trackedDownloadStatus") in ("warning", "error") or st in ("importBlocked", "failedPending",
                                                                              "importPending"):
            msgs = "; ".join(m for x in r.get("statusMessages") or [] for m in x.get("messages") or [])
            msgs = app_words(msgs)[:120]
            if unpack_wait(r):
                out.append({"kind": "unpacking", "key": f"{r.get('instance')}:{r.get('downloadId') or r.get('title')}"[:200],
                            "text": f"{r.get('instance')}: {r.get('title')} is waiting to unpack"
                            + (f": {msgs}" if msgs else "")})
                continue
            out.append({"kind": "arr_stuck", "key": f"{r.get('instance')}:{r.get('downloadId') or r.get('title')}"[:200],
                        "text": f"{r.get('instance')}: {r.get('title')} is {st or 'stuck'}"
                        + (f": {msgs}" if msgs else "")})
    s = snap.get("settings") or {}
    if str(s.get("direct_unpack")) in ("0", "False", "false"):
        out.append({"kind": "setting", "key": "direct_unpack",
                    "text": "Direct Unpack is off: imports wait for the whole download to unpack"})
    return out


def _num_or_none(v):
    """a number from a client's reply (SABnzbd sends "1234.5" strings), else None"""
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).strip())
    except (TypeError, ValueError):
        return None


def usenet_dead_posts(snap, label, prev, now_ts=None):
    """report only: queued Usenet jobs that look like dead posts. A job missing more than USENET_DEAD_MISSING of its
    articles (SABnzbd's mbmissing, NZBGet's Health under CriticalHealth), and the job at the head of the queue when it
    moved less than USENET_STALL_MB in USENET_STALL_MIN minutes while the client wasn't paused. prev: the last run's
    {id: {"mbleft", "at"}} for the head job. -> (findings, progress to keep). Never removes, pauses or blocklists."""
    now_ts = now_ts or time.time()
    out, keep = [], {}
    q = snap.get("queue") or {}
    slots = [x for x in q.get("slots") or [] if isinstance(x, dict)]
    for x in slots:
        name = str(x.get("filename") or "?")[:120]
        mb, miss = _num_or_none(x.get("mb")), _num_or_none(x.get("mbmissing"))
        h, ch = _num_or_none(x.get("health")), _num_or_none(x.get("critical_health"))
        if mb and miss is not None and miss / mb > USENET_DEAD_MISSING:
            out.append({"kind": "dead_post", "key": str(x.get("nzo_id") or name)[:200],
                        "text": f"{label}: {name} is missing {miss / mb:.0%} of its articles: "
                        "likely a dead or taken-down post; it may fail. Radarr/Sonarr grabs another release when it does"})
        elif h is not None and ch is not None and h < ch:
            out.append({"kind": "dead_post", "key": str(x.get("nzo_id") or name)[:200],
                        "text": f"{label}: {name} health {h / 10:.1f}% is under its critical "
                        f"{ch / 10:.1f}%: it can't be repaired (a dead or taken-down post)"})
    paused = q.get("paused") in (True, "True", "true", 1)
    head = next((x for x in slots if x.get("status") in ("Downloading", "Queued", "Fetching") or not x.get("status")),
                None)
    hid = str((head or {}).get("nzo_id") or "")
    left = _num_or_none((head or {}).get("mbleft"))
    if head and hid and left is not None and not paused and head.get("status") == "Downloading":
        p = (prev or {}).get(hid) if isinstance((prev or {}).get(hid), dict) else None
        if p and _num_or_none(p.get("mbleft")) is not None and now_ts - float(p.get("at") or now_ts) >= \
                USENET_STALL_MIN * 60:
            if float(p["mbleft"]) - left < USENET_STALL_MB:
                out.append({"kind": "stalled_post", "key": hid[:200],
                            "text": f"{label}: {str(head.get('filename'))[:120]} at the head "
                            f"of the queue moved {max(0.0, float(p['mbleft']) - left):.1f} MB in "
                            f"{int((now_ts - float(p['at'])) / 60)} min: likely stuck on a dead post"})
            keep[hid] = {"mbleft": left, "at": now_ts}       # a new window from here
        else:
            keep[hid] = p if p else {"mbleft": left, "at": now_ts}
    if label.startswith("SABnzbd") and str((snap.get("settings") or {}).get("fail_hopeless_jobs")) in ("0", "False",
                                                                                                    "false"):
        out.append({"kind": "setting", "key": "fail_hopeless_jobs",
                    "text": f"{label}'s \"Abort jobs that cannot be completed\" is off (Config > "
                    "Switches): a dead post keeps downloading until the end before it fails, and Radarr/Sonarr waits for it"})
    return out, keep


def sab_guard(model, sw, make_sab=None, make_nzbget=None):
    """None, or why the batch waits on SABnzbd or NZBGet (paused: grabs would pile up). Only with a sab or nzbget
    block and sweep.sab_guard not false. Every server of each is read (block_confs): one paused or unreadable holds
    the batch. Fails closed like every guard: a client that can't be read holds the batch (set sweep.sab_guard to
    false to sweep without it)."""
    c = getattr(model, "c", None) or {}
    sabs, ngs = block_confs(c, "sab"), block_confs(c, "nzbget")
    if (not sabs and not ngs) or sw.get("sab_guard") is False:
        return None
    for conf in sabs:
        lb = server_label("sab", conf, len(sabs) > 1)
        try:
            sab = (make_sab or (lambda c: SideClient("SABnzbd", c, query="apikey")))(conf)
            q = _sab_get(sab, mode="queue", limit=1).get("queue")
            if not isinstance(q, dict) or "paused" not in q:
                raise RuntimeError("its answer isn't a queue")
        except RuntimeError as e:
            return f"{lb} can't be read ({str(e)[:240]})"        # room for the reason: a refused host name
        if q.get("paused") in (True, "True", "true", 1):
            return f"{lb} is paused"
    for ngc in ngs:
        lb = server_label("nzbget", ngc, len(ngs) > 1)
        try:
            st = (make_nzbget or (lambda c: _dl_reader("nzbget", c)))(ngc).call("status")
        except (RuntimeError, PermissionError, KeyError) as e:
            return f"{lb} can't be read ({str(e)[:120]})"
        if not isinstance(st, dict) or "DownloadPaused" not in st:
            return f"{lb} can't be read (its status doesn't say whether it is paused)"
        if st.get("DownloadPaused") or st.get("Download2Paused"):
            return f"{lb} is paused"
    return None


def cmd_usenet_audit(model, args):
    banner(model, "usenet-audit")
    sabs, ngs = block_confs(model, "sab"), block_confs(model, "nzbget")
    if not sabs and not ngs:
        print('usenet-audit needs a sab block: {"url": "http://sabnzbd:8080", "api_key_env": "SAB_API_KEY"} '
              "(SABnzbd > Config > General > API Key), or an nzbget block: {\"url\": \"http://nzbget:6789\", "
              "\"user_env\": \"NZBGET_USER\", \"pass_env\": \"NZBGET_PASSWORD\"}. Optional: path_map to check "
              "complete/ folders, only reads.")
        return 0
    # one reader per server (block_confs: a list block is several); each reads its own history window (nzbget.days
    # counts even when a sab block is there too); the arrs' history covers the longest of them
    readers, cdays = [], {}
    for blk, confs in (("sab", sabs), ("nzbget", ngs)):
        for conf in confs:
            label = server_label(blk, conf, len(confs) > 1)
            cdays[label] = args.days or conf.get("days") or 7
            if blk == "sab":
                try:
                    sab = SideClient("SABnzbd", conf, query="apikey")
                except RuntimeError as e:
                    print(f"STOP: {label}: {e}")
                    return 2
                readers.append((label, conf, blk, lambda sab=sab, d=cdays[label]: sab_snapshot(sab, d)))
            else:
                if not conf.get("url"):
                    print(f"STOP: {label} not read: no url")
                    return 2
                ng = _dl_reader("nzbget", conf)
                readers.append((label, conf, blk, lambda ng=ng, d=cdays[label]: nzbget_snapshot(ng, d)))
    days = max(cdays.values())
    snaps = []
    for label, c, blk, read in readers:
        s = read()
        if not s["ok"]:
            print(f"STOP: {label} not read: {s['why']}")
            return 2
        snaps.append((label, c, s))
    conf, snap = snaps[0][1], snaps[0][2]
    clients = connect(model, args.only)
    since = utc_from_ts(time.time() - (days + 1) * 86400).strftime("%Y-%m-%dT%H:%M:%SZ")
    arr_q, imported, unread = [], set(), unread_libraries(model)
    for n, (cli, app, ver) in sorted(clients.items()):
        try:
            for r in queue_read(cli, app).get("records") or []:
                if r.get("protocol") == "usenet":
                    arr_q.append(dict(r, instance=n))
            for r in history_since(cli, since, ["downloadFolderImported"]):
                if r.get("downloadId"):
                    imported.add(r["downloadId"])
                    imported.add(str(r["downloadId"]).lower())
        except Exception as e:
            unread[n] = redact(str(e))[:200]
    for n, why in sorted(unread.items()):
        print(f"  note: {n} not read ({why[:80]}); finished downloads no app imported are not listed this time")
    found = []
    pp = state_path(model, USENET_PROGRESS)
    prog = read_json_quiet(pp)
    prog = prog if isinstance(prog, dict) else {}
    new_prog = {}
    for label, c, s in snaps:
        dead, keep = usenet_dead_posts(s, label, prog.get(label) if isinstance(prog.get(label), dict) else {})
        for f in dead:
            f["client"] = c["name"]
        found += dead
        new_prog[label] = keep
    try:
        write_json_atomic(pp, new_prog)
    except OSError:
        pass
    removed = {str(r["downloadId"]).lower(): str(r.get("category") or "a rule")
               for r in queue_clean_removals(model) if r.get("downloadId")}
    for i, (label, c, s) in enumerate(snaps):
        pm = {k: v for k, v in (c.get("path_map") or {}).items() if not k.startswith("_")}
        # the arrs' stuck rows belong to no one client: listed once
        for f in usenet_findings(s, arr_q if i == 0 else [], imported, pm, c.get("stuck_hours") or 6,
                                 all_read=not unread, removed=removed):
            if label != "SABnzbd" and f["kind"] != "arr_stuck":
                f["text"] = (f["text"].replace("SABnzbd", label) if "SABnzbd" in f["text"] else
                             f"{label}: {f['text']}")
            if f["kind"] != "arr_stuck":
                f["client"] = c["name"]          # the server it is about: the page's Resume names it (--client)
            found.append(f)
    found = no_addresses(found)          # SABnzbd can name an item added by address after it, the indexer's key included
    q = snap["queue"]
    rep = {"at": now().isoformat(timespec="seconds"), "version": snap["version"], "status": q.get("status"),
           "queue": len(q.get("slots") or []), "history": len(snap["history"]), "settings": snap["settings"],
           "findings": found, "not_read": sorted(unread), "unread": unread, "clients": [{"client": label, "version": s["version"], "status": s["queue"].get("status"),
                                           "queue": len(s["queue"].get("slots") or []), "history": len(s["history"])}
                                          for label, c, s in snaps]}
    write_json_atomic(state_path(model, "usenet-audit.json"), rep)
    for label, c, s in snaps:
        sq = s["queue"]
        print(f"{label} {s['version']}: {sq.get('status') or '?'}, {len(sq.get('slots') or [])} queued, "
              f"{len(s['history'])} in the last {cdays[label]:g} days' history; {_sab_mb(sq.get('diskspace1')):.1f} GB free")
    for f in found:
        print(f"  {f['kind'].upper():16} {f['text']}")
    print(f"\nUSENET AUDIT: {len(found)} finding(s){not_read_words(rep['not_read'])}. It only reads: nothing in {' or '.join(x[0] for x in snaps)} or the "
          "usenet folders was changed.")
    return 1 if found or unread else 0


