# Part of arrtool.py: arrtool.py runs this file into its own namespace, in the order its PARTS list gives, so
# every part's names are arrtool's (arrtool.X, mock.patch("arrtool.X")). Not a module of its own: don't import it.
# ================================================================= storage-audit (read-only: arr API and the file system)
STORAGE_KEYS = {"path_map", "torrent_roots", "video_ext", "max_files"}
STORAGE_VIDEO_EXT = (".mkv", ".mp4", ".m4v", ".avi", ".ts", ".m2ts", ".mov", ".wmv", ".mpg", ".mpeg", ".webm", ".iso")
STORAGE_MAX_FILES = 500000
STORAGE_MIN_BYTES = 50 * 1000 * 1000          # untracked video files under 50 MB are samples or junk: not reported
# sample folders and Plex/Kodi local-extras folders: their files are never "untracked"
STORAGE_SKIP_DIRS = {"sample", "samples", "trailer", "trailers", "extra", "extras", "featurette", "featurettes",
                     "behind the scenes", "behindthescenes", "deleted scenes", "deletedscenes", "interview",
                     "interviews", "scene", "scenes", "short", "shorts", "other", "others", "bonus"}
_STORAGE_EXTRA_NAME = re.compile(r"(^|[-._ ])(sample|trailer|featurette|behindthescenes|deleted|interview|scene|short"
                                 r"|other|extra)$", re.I)
# the Usenet download folders' names: never entered from a library root or a recycle bin (owner's hard rule)
_USENET_DIR_NAMES = {"complete", "incomplete"}


def storage_set(sc):
    """the storage block says something: a dict with a key other than "_" comments (one holding only comments, which
    Settings → General → Folders leaves when its field is blanked, is as good as none)"""
    return isinstance(sc, dict) and any(not str(k).startswith("_") for k in sc)


def storage_conf_errors(c):
    """config problems in the storage block ([] when fine)"""
    sc = c.get("storage")
    if sc is None or isinstance(sc, dict) and sc and not storage_set(sc):
        return []                                    # only "_" notes: as good as no block
    if not isinstance(sc, dict):
        return ['storage must be {"path_map": {"/data": "/mnt/user/data"}} plus optional torrent_roots, '
                'video_ext and max_files']
    errs = []
    bad = [k for k in sc if not k.startswith("_") and k not in STORAGE_KEYS]
    if bad:
        errs.append(f"unknown storage key(s) {sorted(bad)}")
    pm = sc.get("path_map")
    if not isinstance(pm, dict) or not [k for k in pm if not k.startswith("_")] or not all(
            isinstance(k, str) and isinstance(v, str) and k.strip() and v.strip()
            for k, v in pm.items() if not k.startswith("_")):
        errs.append('storage.path_map maps Radarr\'s and Sonarr\'s paths to the same folders here (mounted read-only), e.g. '
                    '{"/data": "/mnt/user/data"}')
    tr = sc.get("torrent_roots")
    if tr is not None and not (isinstance(tr, list) and all(isinstance(x, str) and x.strip() for x in tr)):
        errs.append('storage.torrent_roots is a list of folders here, e.g. ["/mnt/user/data/torrents"]')
    ve = sc.get("video_ext")
    if ve is not None and not (isinstance(ve, list) and ve and all(
            isinstance(x, str) and re.match(r"^\.?[A-Za-z0-9]{1,6}\Z", x) for x in ve)):
        errs.append('storage.video_ext is a list of extensions, e.g. [".mkv", ".mp4"]')
    mf = sc.get("max_files")
    if mf is not None and (isinstance(mf, bool) or not isinstance(mf, int) or mf < 1):
        errs.append("storage.max_files is a whole number above 0 (default 500000)")
    return errs


def _storage_conf(model):
    sc = model.c.get("storage")
    if not storage_set(sc):
        return None
    ext = tuple(("." + x.lstrip(".")).lower() for x in (sc.get("video_ext") or STORAGE_VIDEO_EXT))
    return {"path_map": {k: v for k, v in sc["path_map"].items() if not k.startswith("_")},
            "torrent_roots": list(sc.get("torrent_roots") or []), "video_ext": ext,
            "max_files": sc.get("max_files") or STORAGE_MAX_FILES}


class StorageWalker:
    """os.walk with one file budget (max_files) for the whole run, and the Usenet folders pruned before they are
    entered. Reads only (lstat); symlinks are not followed."""

    def __init__(self, max_files, forbid=()):
        self.max_files, self.seen, self.stopped = max_files, 0, False
        self.forbid = [os.path.normpath(x) for x in forbid]
        self.entered = []                  # every folder walked, for the tests
        self.unread = {}                   # 1.2.6: the folders that couldn't be read, or not whole, in the order met

    def failed(self, e, folder=None):
        """os.walk's onerror, and a file of folder that can't be looked at: gone since it was listed is no failure"""
        if not not_there(e):
            self.unread[os.path.normpath(str(folder or e.filename))] = True

    def forbidden(self, path):
        return usenet_forbidden(path, self.forbid) or \
            usenet_forbidden(path, [os.path.realpath(x) for x in self.forbid])

    def files(self, root, skip_dir=None, prune=()):
        """yield (path, stat) for each regular file under root. prune: folders not to enter (with all below them).
        A root that is a symlink is not walked (os.walk would follow it), and the Usenet check also runs on the
        root's real path."""
        if self.stopped or os.path.islink(root) or self.forbidden(root) or \
                self.forbidden(os.path.realpath(root)) or not os.path.isdir(root):
            return
        prune = {os.path.normpath(x) for x in prune}
        for d, dirs, files in os.walk(root, followlinks=False, onerror=self.failed):
            self.entered.append(d)
            dirs[:] = sorted(x for x in dirs if not self.forbidden(os.path.join(d, x))
                             and os.path.normpath(os.path.join(d, x)) not in prune
                             and not (skip_dir and skip_dir(x)))
            for f in sorted(files):
                if self.seen >= self.max_files:
                    self.stopped = True
                    return
                self.seen += 1
                p = os.path.join(d, f)
                try:
                    st = os.lstat(p)
                except OSError as e:
                    self.failed(e, d)
                    continue
                if (st.st_mode & 0o170000) == 0o100000:
                    yield p, st


def storage_parity_running(model):
    """why disk-walking jobs hold off: "parity check running", or "parity state unknown (...)" when the parity guard
    can't be evaluated (walking every disk during a check is what this avoids, so unknown holds off too); "" to go.
    A parity guard that is n/a (static connection, or sweep.skip_guards) never holds them off. model.parity_words: what the
    guard says it is doing now ("disk rebuild is running")"""
    model.parity_words = ""
    try:
        par = [g for g in host_guards(model, dict({"max_cache_pct": 101}, **(model.c.get("sweep") or {})))
               if g["guard"] == "parity"]
    except Exception as e:
        return f"parity state unknown ({type(e).__name__})"
    if not par or par[0]["state"] != "wait" or par[0].get("disabled"):      # a disabled disk holds only searches
        return ""
    model.parity_words = str(par[0]["detail"])
    return f"parity state unknown ({par[0]['detail']})" if str(par[0]["detail"]).startswith("cannot") else \
        "parity check running"


UHD_NAME_RX = re.compile(r"4k|uhd|2160p?", re.I)


TIERED_4K_MSG = ('config: instance {inst} is a 4K library and can\'t be "mode": "tiered": the 1080p ladder blocks '
                 'every HDR/DV release (-20000). For 4K use "mode": "addon" (Language guards only), optionally with '
                 '"pack": "uhd", or "mode": "protect". A library named 4K that is really 1080p: set "uhd": false')


UHD_PACK_1080_MSG = ('config: instance {inst} names "pack": "uhd" but is not a 4K library: the 4K pack refuses SDR '
                     'Blu-ray encodes and ranks HDR/DV, which is wrong for a 1080p library. A library that really is '
                     '4K: put 4K, UHD or 2160p in its name or set "uhd": true. A 1080p library: use "mode": "tiered" '
                     '(Managed) instead')


def uhd_pack_fits(name, cfg):
    """the uhd pack may go on this library: it says it is 4K by "uhd": true, or by its name, ladder or scored
    profiles (is_4k_conf) with no "uhd": false. The pack itself doesn't count (is_4k counts it, so a 1080p library
    would turn "4K" everywhere)"""
    cfg = cfg if isinstance(cfg, dict) else {}
    return is_4k_conf(name, {k: v for k, v in cfg.items() if k != "pack"})


HDR_BLOCK_CF = "HDR/DV (block)"       # Managed's own format: -20000 for every HDR or Dolby Vision release
UHD_PROFILE_RX = re.compile(r"(?i)4k|uhd|2160p?|ultra[- ]?hd")


def is_4k_conf(name, cfg):
    """the one 4K rule (the config check, plan, every command and the page's types all use it): "uhd" true/false
    wins, then the uhd pack, then the name (4k, uhd, 2160p), then its ladder's name, then the quality profiles it
    scores when every one of them is a 4K one (Ultra-HD, 2160p, 4K: a 1080p library that also scores Radarr's stock
    Ultra-HD profile stays 1080p). A library this rule calls 4K that is really 1080p sets "uhd": false"""
    cfg = cfg if isinstance(cfg, dict) else {}
    if isinstance(cfg.get("uhd"), bool):
        return cfg["uhd"]
    if cfg.get("pack") == "uhd" or UHD_NAME_RX.search(str(name)):
        return True
    profs = [p for p in cfg.get("score_profiles") if isinstance(p, str)] \
        if isinstance(cfg.get("score_profiles"), list) else []
    lad = cfg.get("ladder") if isinstance(cfg.get("ladder"), str) else ""
    if lad and UHD_PROFILE_RX.search(lad):
        return True
    return bool(profs) and all(UHD_PROFILE_RX.search(x) for x in profs)


def is_4k(name, model=None):
    """a 4K library, by is_4k_conf on its config"""
    return is_4k_conf(name, (model.inst(name) or {}) if hasattr(model, "inst") else {})


def _profile_resolutions(p):
    """the resolutions a quality profile allows, from the arr's own record (its items) or the Apps check's row (its
    "allowed" list) -> set; empty when none can be read"""
    if isinstance(p.get("allowed"), list):
        names = [q for a in p["allowed"] if isinstance(a, (list, tuple)) and len(a) == 2 
                 for q in (a[1] if isinstance(a[1], (list, tuple)) and a[1] else [a[0]])]
        return {quality_res(q) for q in names} - {0}
    out = set()
    for it in p.get("items") or []:
        if not isinstance(it, dict) or not it.get("allowed"):
            continue
        for q in it.get("items") or [it]:
            q = q.get("quality") if isinstance(q, dict) else None
            if isinstance(q, dict):
                r = q.get("resolution")
                out.add(r if isinstance(r, int) and not isinstance(r, bool) and r else quality_res(q.get("name")))
    return out - {0}


def is_4k_profile(p):
    """1.1.3: is this one quality profile for 4K? Yes when every quality it allows is 2160p, and when it is named so
    ("Ultra-HD") and allows 2160p beside a lower fallback. A profile that allows everything ("Any") is not. With no
    qualities to read, the name decides. p: the arr's record, or the Apps check's row"""
    if not isinstance(p, dict):
        return False
    name, res = str(p.get("name") or ""), _profile_resolutions(p)
    if res and (min(res) >= 2160 or max(res) < 2160):
        return min(res) >= 2160
    return bool(UHD_PROFILE_RX.search(name)) and "1080" not in name


def left_out_4k(cfg, p):
    """1.1.3 (the owner's decision of 2026-12-22): a 4K profile of a Managed library that score_profiles doesn't name
    (nor its base, for a copy) is left alone even when it carries format scores: Managed's ranks are for 1080p and
    refuse every HDR and Dolby Vision release. Plan, apply, verify and the page all ask this. cfg: the library's
    config block"""
    cfg = cfg if isinstance(cfg, dict) else {}
    return cfg.get("mode") == "tiered" and is_4k_profile(p) and \
        not scored_by_name(p.get("name"), cfg.get("score_profiles") if isinstance(cfg.get("score_profiles"), list)
                           else [])


def uhd_profile_notes(cfg, app, profiles, ops=None):
    """1.1.3: what plan and verify say about a Managed library's 4K profiles -> [note]: one picked (HDR is refused
    there), one left alone although it carries scores (why), one that still holds this tool's scores from an earlier
    version, and (ops) the formats a left-alone profile scores that this plan changes: formats are shared by every
    profile. Nothing for a library without a scored or picked 4K profile"""
    if not isinstance(cfg, dict) or cfg.get("mode") != "tiered":
        return []
    arr = "Radarr" if app == "radarr" else "Sonarr"
    out = []
    for p in profiles or []:
        if not is_4k_profile(p):
            continue
        name = p.get("name")
        sc = {fi.get("name"): fi.get("score") for fi in p.get("formatItems") or [] if isinstance(fi, dict)
              and fi.get("score")}
        if not left_out_4k(cfg, p):
            out.append(f"!! '{name}' is a 4K profile and it is picked: Managed's ranks are for 1080p, so every HDR and "
                       f"Dolby Vision release is refused in it ('{HDR_BLOCK_CF}'). Untick it on Settings → Libraries "
                       f"to leave it alone, and keep 4K in a {arr} of its own as Managed (4K)")
            continue
        if not sc:
            continue
        if HDR_BLOCK_CF in sc:
            out.append(f"!! '{name}' is a 4K profile that this tool scored before: '{HDR_BLOCK_CF}' is still "
                       f"{sc[HDR_BLOCK_CF]} there, so {arr} keeps refusing HDR and Dolby Vision in it. It isn't picked, so "
                       "it is left alone now: its scores, minimum, cutoff and language stay as they are and nothing "
                       f"is put back. To take HDR again, set '{HDR_BLOCK_CF}' to 0 in that profile in {arr}")
        else:
            out.append(f"'{name}' is left alone: it is a 4K profile and it isn't picked. Managed's ranks are for 1080p "
                       "and would refuse every HDR and Dolby Vision release there. Its scores, minimum, cutoff and "
                       "language stay as they are")
        hit = [f"'{u['old_name']}'" for u in (ops or {}).get("cf_update") or [] if u.get("old_name") in sc] + \
              [f"'{c['name']}' (deleted)" for c in (ops or {}).get("cf_delete") or [] if c.get("name") in sc]
        if hit:
            out.append(f"!! every profile shares the library's formats, so this plan still changes {len(hit)} that "
                       f"'{name}' scores: {', '.join(hit[:8])}" + (f" and {len(hit) - 8} more" if len(hit) > 8 else ""))
    return out


def _arr_file_path(it, f):
    if f.get("path"):
        return f["path"]
    if it and it.get("path") and f.get("relativePath"):
        return it["path"].rstrip("/") + "/" + f["relativePath"]
    return None


# 1.1.4: before anything deletes a file or a title's folder, the other libraries are read now. Two libraries can list one
# file or one folder (a 4K library on the same share), and a copy the storage report still names may be gone since.
def others_now(model, n, app=None):
    """every other configured library's titles, read now -> ({library: (client, app, titles)}, [the ones that couldn't be
    read]). app: that app's libraries only"""
    waits, model.probe_waits = getattr(model, "probe_waits", None), []          # a library that is down: said at once
    try:
        found = connect(model)
    finally:
        model.probe_waits = waits
    unread = [x for x, c in (model.c.get("instances") or {}).items()
              if x != n and x not in found and (app is None or (c or {}).get("app") == app)]
    out = {}
    for x, (cli, a, _v) in sorted(found.items()):
        if x == n or app not in (None, a):
            continue
        try:
            out[x] = (cli, a, get_list(cli, "/movie" if a == "radarr" else "/series"))
        except Exception:                        # noqa: BLE001  not read: the caller refuses and names it
            unread.append(x)
    return out, sorted(unread)


def _both_paths(sc, p):
    """an arr path as the arr writes it and, through storage.path_map, the real one on this machine (links followed)"""
    p = os.path.normpath(str(p))
    lp = _map_path(p, sc["path_map"]) if sc else None
    return {p} | ({os.path.realpath(lp)} if lp else set())


def _paths_meet(a, b):
    """is a path of a the same as one of b, inside it or around it?"""
    return any(_path_under(x, y) or _path_under(y, x) for x in a for y in b)


def _title_files(cli, app, it):
    """[(arr path, file record)] of one title, as its app lists them now. Raises when the answer is no list, or holds no
    file while the title says it has one: the callers then refuse (not read)"""
    has = it.get("hasFile") if app == "radarr" else (it.get("statistics") or {}).get("episodeFileCount")
    if app == "radarr":
        fs = [it["movieFile"]] if isinstance(it.get("movieFile"), dict) else \
            get_list(cli, f"/moviefile?movieId={int(it['id'])}") if has else []
    else:
        fs = get_list(cli, f"/episodefile?seriesId={int(it['id'])}")
    if has and not fs:
        raise RuntimeError("it says it has files, and lists none")
    return [(_arr_file_path(it, f), f) for f in fs]


def on_disk(sc, path, size):
    """is this file of an app here on the disk, whole? "" (yes), "gone", "unread" (its disk doesn't answer), "cut" (empty,
    no plain file, or not the size the app gives it), or None when no storage folder covers its path"""
    lp = _map_path(str(path), sc["path_map"]) if sc and path else None
    if not lp:
        return None
    try:
        st = os.stat(lp)
    except (FileNotFoundError, NotADirectoryError):
        return "gone"
    except OSError:
        return "unread"
    return "" if stat.S_ISREG(st.st_mode) and st.st_size > 0 and st.st_size == size else "cut"


def _disk_name(p):
    """a path's last name, to compare: upper and lower case, an accent written as one sign or two, and a Windows app's own
    slashes make no other name"""
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", re.split(r"[\\/]", str(p).rstrip("\\/"))[-1]).casefold())


def _same_name(sc, pa, pb):
    """can two apps' paths be one name on the disk? Their own names and, through the storage folders, those of the files
    they lead to (a symlink)"""
    x, y = ({_disk_name(q) for q in (p, lp and os.path.realpath(lp)) if q} for p, lp in
            ((p, _map_path(str(p), sc["path_map"]) if sc else None) for p in (pa, pb)))
    return bool(x & y)


def _lies_in(a, b):
    """is the folder a inside the folder b, or b itself, through two mounts too? On two file systems the names have to tell"""
    try:
        a, y = os.path.realpath(a), os.stat(b)
        while True:
            x = os.stat(a)
            if x.st_ino == y.st_ino if x.st_dev == y.st_dev else _disk_name(a) == _disk_name(os.path.realpath(b)):
                return True
            if a == os.path.dirname(a):
                return False
            a = os.path.dirname(a)
    except OSError:
        return False


def _was_here(la, lb, top=None):
    """can the file la be the one another library still lists as lb, which isn't there: renamed, and not read again by that
    app? Then la is in lb's own folder, also through two mounts, anywhere in the folder of lb's title (top: that folder here, whatever
    is left of a season's old folder), or, when that has a new name too, beside it. Never further up: a whole library that isn't there is a disk that is away. On two file systems
    the folders are compared by name, and when lb's folder is gone nothing tells, so yes. The size isn't asked: what that app read last can be old (1.2.8, 108)"""
    a, b, stop = (os.path.realpath(x) for x in (os.path.dirname(la), os.path.dirname(lb), os.path.dirname(top or lb)))
    if top and _lies_in(a, top):
        return True
    try:
        while not os.path.lexists(b) and _path_under(os.path.dirname(b), stop) and b != os.path.dirname(b):
            b = os.path.dirname(b)
        if b != os.path.realpath(os.path.dirname(lb)) and os.stat(a).st_dev != os.stat(b).st_dev:
            return True                          # one folder can have another name on each mount
    except OSError:
        return False
    return _lies_in(a, b)


def _beside(a, b):
    """can the folder a be the folder b of the same title under a new name, though b is still there: both in one folder, or on
    two file systems, where nothing tells (1.2.8, L4-1)"""
    try:
        return _disk_name(a) != _disk_name(b) and (os.stat(a).st_dev != os.stat(b).st_dev or
                                                   os.path.samefile(os.path.dirname(os.path.realpath(a)), os.path.dirname(os.path.realpath(b))))
    except OSError:
        return False


# 1.3.2: an app that doesn't find a file forgets it, and then nothing here refuses any more: every refusal that asks for a scan says so
SCAN_LAST = ("Press Refresh & Scan on the title there only once the folder is right and its disk is there, or when you are sure that the file is gone for good: "
             "a scan that doesn't find it makes that library forget the file, and then this delete goes ahead")


def _read_again(here, top):
    """what makes the other library find its files again: here is the folder they can be in, top its title's folder as this
    machine sees it. A scan looks only in the title's own folder: with a new name for that one it would find nothing, forget the
    files, and the next delete would take them (1.2.8, L4-1)"""
    return "Rescan it there first" if _lies_in(here, top) else f"Set its new folder there first (Edit → Path). {SCAN_LAST}"


def same_file(sc, a, b, top=None):
    """are two libraries' files, each (arr path, size), one file on the disk? "yes", "" (no: with storage folders for both,
    b is proven to be another file, and whole), "half" (only one of them has a storage folder, so nobody can look, and
    an app can list an old name), "unsure" (neither has one and the name is the same: an app can list
    an old size), "alike" (they can be one file
    seen through two file systems, such as a pool and one of its disks), "moved" (b isn't there, and a can be that file under
    a new name) or "refiled" (so too, in another folder than b's title has there), or on_disk's "gone", "unread" or "cut" (b is no copy of anything). A hardlink is a file of its own (deleting one name keeps the other), but one name reached through two mounts is not. The sizes are what each app
    last read, so another size never proves another file. top: the folder of b's title, as its app writes it"""
    (pa, _sa), (pb, sb) = a, b
    if not pa or not pb:
        return "unsure"
    if _both_paths(sc, pa) & _both_paths(sc, pb):
        return "yes"
    la, lb = (_map_path(str(x), sc["path_map"]) if sc else None for x in (pa, pb))
    there = on_disk(sc, pb, sb)
    if there == "gone" and not la:               # this file's own place isn't known: it can be that one, renamed
        return "half"
    lt = _map_path(str(top), sc["path_map"]) if sc and top else None
    if there == "gone" and _was_here(la, lb, lt):
        return "moved" if not lt or _lies_in(os.path.dirname(la), lt) else "refiled"
    if there in ("gone", "unread"):
        return there
    if bool(la) != bool(lb):
        return "half"
    named = _same_name(sc, pa, pb)
    if la and lb:
        ra, rb = os.path.realpath(la), os.path.realpath(lb)
        try:
            x, y = os.stat(ra), os.stat(rb)
            if (x.st_dev, x.st_ino) == (y.st_dev, y.st_ino):
                # one name, or the same name in the same folder: one file, whatever else is linked to it
                if x.st_nlink == 1 or named and os.path.samefile(os.path.dirname(ra), os.path.dirname(rb)):
                    return "yes"
            elif x.st_dev != y.st_dev and named and x.st_size == y.st_size:
                return "alike"
        except OSError:                          # a's own file can't be seen here, so nothing tells it from b's
            if named:
                return "alike"
        return there
    return "unsure" if named else ""


def _not_there(sc, p, size, here):
    """1.3.2: is the file that another library lists for the same title not at its place? Then any file of that title can be it, renamed or
    moved, wherever it lies. True also for an empty one, for no plain file, and for a file of another size when here(size) finds one of the listed
    size in what would be deleted. None: nobody can look (no storage folder, or its disk doesn't answer)"""
    there = on_disk(sc, p, size)
    if there in (None, "unread"):
        return None
    if there == "cut":
        try:
            st = os.stat(_map_path(str(p), sc["path_map"]))
        except OSError:
            return None
        return not stat.S_ISREG(st.st_mode) or not st.st_size or here(size)
    return there == "gone"


def _missing_names(paths):
    """the files that aren't at their place, by name: the first one, and how many more"""
    names = [os.path.basename(str(p)) for p in paths]
    return f"The missing file: {names[0]}{f' and {len(names) - 1} more' if len(names) > 1 else ''}"


def _missing_words(lost, scan=True):
    """which files aren't there ({library: [names]}), and what to do about it. scan: False where the file that stays may be the only copy: a scan while
    a disk is away makes the app forget the file, and then nothing would refuse any more"""
    return ("The missing file: " + ", ".join(f"{names[0]}{f' and {len(names) - 1} more' if len(names) > 1 else ''} ({x})" for x, names in lost.items()) +
            ". Look for it first, and check that its disk is there. If its folder was renamed or moved, set the right one there (Edit → Path)." +
            (f" {SCAN_LAST}." if scan else ""))


def _on_windows(p):
    """is this path of an app one of Windows ("D:\\Movies", or a share)? No storage folder can cover it: those need paths with "/" """
    return re.match(r"[A-Za-z]:|\\\\", str(p or "")) is not None


def _windows_words(names):
    """why nobody can look at a file of these libraries"""
    return f"{', '.join(names)} give{'s' if len(names) == 1 else ''} Windows paths, which no storage folder can cover"


def _bare(s):
    """letters and digits only, to compare a title with a folder's name"""
    return "".join(c for c in unicodedata.normalize("NFC", str(s)).casefold() if c.isalnum())


def _may_be_anothers(sc, o, folder, places):
    """can the folder here be the one of this title (a record of an app)? Anything that can't be told is a yes"""
    if not o.get("path"):
        return True
    lp = _map_path(str(o["path"]), sc["path_map"])
    if _paths_meet(_both_paths(sc, o["path"]), {folder, os.path.realpath(folder)}) or lp and _mounts_meet(lp, folder, places):
        return True
    if _disk_name(o["path"]) != _disk_name(folder):
        return False
    try:                                         # one name: another folder only when both are seen on one file system
        return not lp or os.stat(lp).st_dev != os.stat(folder).st_dev
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError:
        return True


def renamed_home(sc, ap, o, b, titles, places):
    """1.3.2 (opt-167): the folder that holds another library's own file of a movie now, when that movie's folder got a new
    name its app doesn't know; None when that isn't certain (the callers then refuse as before). ap: the path of the file that
    would go. o: the other library's movie. b: its file, (arr path, size). titles: every other title of every library.
    Certain means: b isn't where its app lists it, and the folder around its title's old one is there; exactly one folder beside it holds a whole file of b's
    own name and exact size; that folder is called after the movie, with its year; no other title can have it; and the
    file that would go has another name and another size, so it can't be b's"""
    (pb, size), (la, lb, old) = b, (_map_path(str(x), sc["path_map"]) if sc and x else None for x in (ap, b[0], o.get("path")))
    name, year = _bare(o.get("title") or ""), o.get("year")
    if not (la and lb and old and name and _plain_int(year) and year > 0 and _plain_int(size) and size > 0):
        return None
    old = os.path.normpath(old)
    if not _path_under(os.path.normpath(lb), old) or _same_name(sc, ap, pb):
        return None
    rel, root, hits = os.path.relpath(lb, old), os.path.dirname(old), []
    try:
        mine = os.stat(la)
        if os.path.lexists(lb) or not stat.S_ISREG(mine.st_mode) or mine.st_size == size:
            return None
        for x in sorted(os.listdir(root)):
            try:
                st = os.lstat(os.path.join(root, x, rel))
            except (FileNotFoundError, NotADirectoryError):
                continue
            if st.st_size == size:
                hits.append((x, st))
        if len(hits) != 1:
            return None
        home = os.path.join(root, hits[0][0])
        if not stat.S_ISREG(hits[0][1].st_mode) or os.path.realpath(os.path.join(home, rel)) != os.path.join(os.path.realpath(root), hits[0][0], rel):
            return None                          # a link, or through one: what it leads to can be anything
        if not _bare(hits[0][0]).startswith(name) or str(year) not in hits[0][0] or _lies_in(os.path.dirname(la), home):
            return None
        return None if any(_may_be_anothers(sc, t, home, places) for t in titles) else home
    except OSError:                              # one of them couldn't be looked at
        return None


def _renamed_home_of(sc, cli, ap, o, b, others, x, places):
    """renamed_home for the movie o of the library x, against the titles of every library as they are now"""
    try:
        return renamed_home(sc, ap, o, b, get_list(cli, "/movie") + [
            t for y, (_c, _a, ts) in others.items() for t in ts if y != x or t.get("id") != o.get("id")], places)
    except Exception:                            # noqa: BLE001  not read: not certain
        return None


def file_delete_check(model, cli, n, app, it, f, copy=False, replace=False):
    """what the app's other libraries say, read now, before one file of title it goes -> {"refused": why not ("" when it
    may; always for one in a Usenet folder), "kept": [[library, quality, bytes]], "unchecked_words": what nobody checked of those}. Refused when another library lists this same file, lists a file of the same title that isn't
    at its place or that nobody can look for (1.3.2), or can't be read; for
    Delete this copy… (copy) also when no other library has a copy of all of it now, or only one that failed the last
    integrity scan. replace: Replace file… of a movie, which may go on when the other library's own file is found in its renamed
    folder (renamed_home); "found_words" then says where. Delete this copy… stays refused and names that folder"""
    others, unread = others_now(model, n, app)
    places = {}
    sc, key, ap = _storage_conf(model), WATCH_ID[app], _arr_file_path(it, f)
    mine, folders = _both_paths(sc, ap) if ap else set(), {_disk_name(x) for x in re.split(r"[\\/]", str(ap or ""))[:-1] if x}
    eps = {(e.get("seasonNumber"), e.get("episodeNumber")) for e in _file_episodes(cli, it.get("id"), f.get("id"))} \
        if copy and app == "sonarr" else set()
    found, lost, hollow, kept, unscanned = *(collections.defaultdict(list) for _ in range(3)), [], []      # unscanned: 1.2.10, of a damaged movie
    scan = read_json_quiet(state_path(model, INTEGRITY_CACHE)) if copy and sc else None
    homes = {}                                   # {library: the new name of its folder}
    windows = [n] if _on_windows(ap) else []     # the libraries whose paths no storage folder can cover
    lp = _map_path(str(ap), sc["path_map"]) if sc and ap else None
    try:
        sizes = {f.get("size"), os.path.getsize(lp) if lp else None}      # as the app lists it, and as it is: None, not known
    except OSError:
        sizes = {None}
    no_id = [x for x, (_c, _a, items) in others.items() if items and not it.get(key)]
    for x, (c, _a, items) in others.items():
        try:
            for o in items:
                twin = bool(it.get(key)) and o.get(key) == it[key]
                maybe = twin or not o.get(key)   # a title without an id can be this one
                if not maybe and not (mine and o.get("path") and (_paths_meet(mine, _both_paths(sc, o["path"])) or
                                                                 _mapped_meet(sc, ap, o["path"], places) or
                                                                 _disk_name(o["path"]) in folders)):
                    continue
                fs = _title_files(c, app, o)
                said = [same_file(sc, (ap, f.get("size")), (p, g.get("size")), o.get("path")) for p, g in fs]
                windows += [x] if x not in windows and any(_on_windows(p) for p, _g in fs) else []
                if twin and app == "radarr" and (copy or replace) and len(fs) == 1 and said[0] in ("refiled", "gone"):
                    home = _renamed_home_of(sc, cli, ap, o, (fs[0][0], fs[0][1].get("size")), others, x, places)
                    if home:
                        homes[x] = os.path.basename(home)
                        said = [""] if replace else said
                for i, (p, g) in enumerate(fs):
                    if said[i] in ("", "cut") and maybe and x not in homes:
                        gone = _not_there(sc, p, g.get("size"), lambda size: size in sizes or None in sizes)
                        said[i] = "unseen" if gone is None else said[i]
                        if gone:                 # something lies at its place that isn't it
                            hollow[x].append(os.path.basename(str(p)))
                    elif said[i] == "gone" and not maybe:
                        said[i] = ""             # another title's
                    if said[i] in ("gone", "moved", "refiled"):
                        lost[x].append(os.path.basename(str(p)))
                found[next((w for w in ("yes", "refiled", "moved", "half", "unsure", "alike", "unread", "unseen", "gone", "cut") if w in said), "")].append(x)
                own = {g.get("id"): g for (_p, g), s in zip(fs, said) if not s}
                if not twin or not own or not copy:
                    continue
                bad = {g.get("id") for p, g in fs if g.get("id") in own and sc and
                       integrity_failed(scan, _map_path(str(p), sc["path_map"]) or "")}
                if app == "sonarr":
                    have = {(e.get("seasonNumber"), e.get("episodeNumber")): e["episodeFileId"]
                            for e in c.get(f"/episode?seriesId={int(o['id'])}") or []
                            if isinstance(e, dict) and e.get("episodeFileId") in own}
                    if not eps or not eps <= set(have):
                        continue
                    bad &= {have[e] for e in eps}
                elif set(own) - bad:                 # another file of the movie there is fine
                    own, bad = {i: g for i, g in own.items() if i not in bad}, set()
                if bad:
                    found["bad"].append(x)
                    continue
                big = max(own.values(), key=lambda g: g.get("size") or 0)
                q = ((big.get("quality") or {}).get("quality") or {}) if isinstance(big.get("quality"), dict) else {}
                kept.append([x, str(q.get("name") or "")[:60], sum(g.get("size") or 0 for g in own.values())])
                if app == "radarr" and sc and integrity_failed(scan, _map_path(ap, sc["path_map"]) or "") and integrity_not_scanned(
                        scan, _map_path(str(next((p for p, g in fs if g is big), "")), sc["path_map"]) or ""):
                    unscanned.append(x)
        except Exception:                        # noqa: BLE001  half read: not read
            unread.append(x)
    maps = sc["path_map"] if sc else {}
    why, usenet = "", usenet_place(model, [ap, _map_path(ap, maps)], list(maps.values())) if ap else ""
    if usenet:
        why = f"This file is {usenet}{'' if usenet.endswith(')') else ', and Optimizearr never deletes anything there'}."
    elif found["yes"]:
        why = f"{', '.join(found['yes'])} lists this same file, so deleting it here would delete that library's file too."
    elif no_id:
        why = (f"This title has no {'TMDB' if app == 'radarr' else 'TVDB'} id in {n}, so nobody can tell whether {', '.join(no_id)} has it too and lists this same file. "
               "Refresh it there first.")
    elif copy and not kept and homes and not found["moved"] and set(found["refiled"] + found["gone"]) <= set(homes):
        why = (f"{', '.join(homes)} doesn't know the new name of its folder yet, so its copy can't be counted on. Set the folder there first "
               f"(Edit → Path): {', '.join(dict.fromkeys(homes.values()))}. Then press Refresh & Scan on the title there.")
    elif found["refiled"] or found["moved"]:
        why = (f"{', '.join(found['refiled'] or found['moved'])} still lists another name for it, and that file isn't there, so this may be its "
               "file, renamed. " + (f"Set its new folder there first (Edit → Path). {SCAN_LAST}." if found["refiled"] else
                                    "Rescan it there first (Refresh & Scan on the title).") + f" {_missing_names(lost[(found['refiled'] or found['moved'])[0]])}.")
    elif found["gone"] and (kept or not copy):
        why = (f"{', '.join(found['gone'])} lists a file of it that isn't there, so this may be that file, renamed or moved. " +
               _missing_words({x: lost[x] for x in found["gone"]}))
    elif hollow and (kept or not copy):
        why = (f"{', '.join(hollow)} lists a file of it, but what lies there now is empty or not the size its app gives, so this may be that file, renamed or moved. " +
               _missing_words(hollow))
    elif unread:
        why = (f"{', '.join(sorted(set(unread)))} couldn't be read just now, and it may list this same file" +
               (" or no longer have its copy." if copy else "."))
    elif windows and (found["half"] or found["unsure"] or found["unseen"]):
        why = (f"{', '.join(found['half'] + found['unsure'] + found['unseen'])} lists a file of it, and nobody can look whether that is this same file: {_windows_words(windows)}. "
               "If you know that they are two, delete it in Radarr or Sonarr.")
    elif found["half"]:
        bare = found["half"] if _map_path(ap, maps) else [n]
        why = (f"{', '.join(bare)} {'has' if len(bare) == 1 else 'have'} no storage folder set, so nobody can look whether {n} and {', '.join(found['half'])} list this "
               f"same file. Set the folder for {', '.join(bare)} first: Settings → General → Folders.")
    elif found["unsure"]:
        why = (f"{', '.join(found['unsure'])} has a file of the same name, and it can't be told from here whether it is this "
               "same file: set the storage folders first (Settings, storage.path_map).")
    elif found["alike"]:
        why = (f"{', '.join(found['alike'])} has a file of the same name, and nothing here proves that it is another file and "
               "not this same one seen through a second mount. If you know that they are two, delete it in Radarr/Sonarr.")
    elif found["unread"]:
        why = (f"{', '.join(found['unread'])} lists a file of it that can't be read here just now, so it may be this same file, or "
               "this may be your only copy. Check that disk first.")
    elif found["unseen"]:
        why = (f"{', '.join(found['unseen'])} lists a file of it, and nobody can look whether that one is there or is this same file, because no storage folder is set for it. "
               f"Set the folders for {n} and {', '.join(found['unseen'])} first: Settings → General → Folders.")
    elif copy and not kept and found["bad"]:
        why = (f"The copy in {', '.join(found['bad'])} failed the last integrity scan, so this may be your only good copy. See "
               "To fix → Files that won't play.")
    elif copy and not kept and found["gone"]:
        why = (f"{', '.join(found['gone'])} lists a copy of it, but that file isn't on the disk here, so this may be your only copy. "
               "Check first that the disk it should be on is there. " + _missing_words({x: lost[x] for x in found["gone"]}, scan=False))
    elif copy and not kept and found["cut"]:
        why = (f"{', '.join(found['cut'])} lists a copy of it, but that file is empty or not the size its app gives, so "
               "this may be your only whole copy. Play the other one to the end first. If it is fine, press Refresh & Scan on "
               "the title there.")
    elif copy and not kept:
        why = "No other library has a copy of it now, so this may be your only copy."
    return {"refused": why, "kept": kept, "found_words": "" if why or copy else renamed_home_words(homes),
            "unchecked_words": copies_unscanned_words(unscanned)}


def renamed_home_words(homes):
    """Replace file…: where the other libraries' own file was found, though they still list the old folder ({library: folder}),
    or "" """
    return " ".join(f"{x} still lists an old folder for this movie. Its own file is there under the new name, {h}, so it stays. "
                    f"Set that folder in {x} too (Edit → Path), then press Refresh & Scan there." for x, h in homes.items())


def copies_unscanned_words(libs):
    """a damaged movie's other copy that the integrity scan hasn't read yet (libs: where it is), or "" """
    return (f"The other copy ({', '.join(libs)}) hasn't been scanned yet, so it may be damaged too: play it first."
            if libs else "")


def _mounts_meet(a, b, seen):
    """is a folder here the same as another, inside it or around it, whatever they are called? One folder mounted at two
    places has two paths and one device and inode. seen: what was looked up already"""
    def chain(p):
        out = []
        while True:
            if p not in seen:
                try:
                    st = os.stat(p)
                    seen[p] = (st.st_dev, st.st_ino)
                except OSError:
                    seen[p] = None
            out.append(seen[p])
            if p == os.path.dirname(p):
                return out
            p = os.path.dirname(p)
    x, y = chain(os.path.realpath(a)), chain(os.path.realpath(b))
    return bool(x[0] and x[0] in y or y[0] and y[0] in x)


def _mapped_meet(sc, a, b, seen):
    """_mounts_meet for two paths as the apps write them; False when no storage folder covers one of them"""
    la, lb = (_map_path(str(x), sc["path_map"]) if sc else None for x in (a, b))
    return bool(la and lb) and _mounts_meet(la, lb, seen)


def _holds_size(lp, fs):
    """is a file of a size that these files are listed with in the folder lp? Then it can be one of them under a new name.
    Not readable: yes"""
    sizes, bad = {f.get("size") for _p, f in fs if f.get("size")}, []
    try:
        return bool(sizes) and (any(os.stat(os.path.join(r, x)).st_size in sizes for r, _d, xs in os.walk(lp, onerror=bad.append)
                                    for x in xs) or bool(bad))
    except OSError:
        return True


def _held_alike(lp, lo, top, fs):
    """does the folder lp hold one of a title's files (top: the title's folder, fs: _title_files) by the same name? Then it
    can be that title's own folder, seen through another file system (lo: that folder there, or None when no storage folder
    covers it), unless the two files differ in size on the disk. The file may lie deeper in either folder"""
    for p, _f in fs:
        if not p or not _path_under(str(p), str(top).rstrip("/")):
            continue
        rel, parts = os.path.relpath(str(p), str(top)), str(p).strip("/").split("/")
        for i in range(len(parts)):
            try:
                x = os.stat(os.path.join(lp, *parts[i:]))
            except OSError:
                continue
            try:
                if not lo or os.stat(os.path.join(lo, rel)).st_size == x.st_size:
                    return True
            except (FileNotFoundError, NotADirectoryError):
                pass
            except OSError:                      # it can't be read there: nothing tells the two apart
                return True
    return False


def folder_delete_refusal(model, path, others, unread, key=None):
    """why a title's folder (or files in it) must not be deleted because of the other libraries (others_now), or "": one
    has files of its own in it, inside it or around it, or couldn't be read. key: the title's own ("tmdb:1"), for a library whose
    folder of the same title isn't there, or is there without the listed files: this one can be it, renamed"""
    if unread:
        return f"{', '.join(unread)} couldn't be read, and it may use the same folder"
    sc = _storage_conf(model)
    mine = _both_paths(sc, path)
    lp = _map_path(str(path), sc["path_map"]) if sc else None
    here, places = bool(lp) and os.path.isdir(lp), {}
    if lp and not here and any(o.get("path") for _c, _a, items in others.values() for o in items):
        try:
            os.stat(lp)
        except OSError as e:                         # 1.2.6: it is there and can't be looked at: the checks below would see nothing
            if not not_there(e):
                return "its folder can't be read here, and another library may use the same one"
    for x, (cli, app, items) in others.items():
        for o in items:
            if not o.get("path"):
                continue
            lo = _map_path(str(o["path"]), sc["path_map"]) if here else None
            meet = _paths_meet(mine, _both_paths(sc, o["path"])) or bool(lo) and _mounts_meet(lp, lo, places)
            # another file system (a pool and one of its disks) has inodes of its own, and a folder that isn't mapped here
            # has none to read: there the names have to tell, of the folder, one inside it or one around it
            named = here and (_disk_name(lp) in map(_disk_name, str(o["path"]).split("/")) or
                              _disk_name(o["path"]) in map(_disk_name, str(path).split("/")))
            lost_dir = here and not meet and key and key == f"{'tmdb' if app == 'radarr' else 'tvdb'}:{o.get(WATCH_ID.get(app))}" and \
                lo and (_beside(lp, lo) if os.path.lexists(lo) else _was_here(os.path.join(lp, "x"), os.path.join(lo, "x"), lo))
            if not meet and not named and not lost_dir:
                continue
            try:
                fs = _title_files(cli, app, o)
            except Exception:                    # noqa: BLE001
                return f"{x} couldn't be read, and it may use the same folder"
            if not meet:
                # on one file system two folders are two (_mounts_meet)
                far = not lo or places[os.path.realpath(lp)][0] != (places[os.path.realpath(lo)] or (0,))[0]
                lost = [(p, f) for p, f in fs if not (lo and p and os.path.lexists(_map_path(str(p), sc["path_map"]) or ""))]
                if lost and lost_dir:
                    own = "doesn't hold all of them" if os.path.lexists(lo) else "isn't there"
                    return (f"{x} may keep its files of {str(o.get('title') or '?')[:80]} in the same folder, under a new name: its own "
                            f"{own}. {_read_again(lp, lo)}. {_missing_names(p for p, _f in lost)}")
                # 1.2.8 (108): a file that isn't where its app says can be here under a new name, whatever its size was
                if far and (_held_alike(lp, lo, o["path"], fs) or lo and lost or _holds_size(lp, lost)):
                    return (f"{x} may keep its files of {str(o.get('title') or '?')[:80]} in the same folder, seen through a second mount"
                            + (f". {_read_again(lp, lo) if lo else f'Check its folder there first (Edit → Path). {SCAN_LAST}'}. {_missing_names(p for p, _f in lost)}" if lost else ""))
                continue
            fs = [p for p, _f in fs]
            seen = [_map_path(str(p), sc["path_map"]) if p and here else None for p in fs]
            if any(p is None or os.path.lexists(p) for p in seen):
                return f"{x} keeps its files of {str(o.get('title') or '?')[:80]} in the same folder"
            # the folder is there and its files aren't: they can have a new name, and size, that x hasn't read yet
            if fs:
                return (f"{x} may keep its files of {str(o.get('title') or '?')[:80]} in the same folder, under a new name. "
                        # 1.2.8 (L4-4): two apps can each call a folder of their own by this path; no scan ever ends that
                        f"{_read_again(lp, lo) if lo else 'Rescan it there first'}. {_missing_names(fs)}" +
                        (f". If {x} means another folder by this path, delete the title in Radarr/Sonarr instead"
                         if _paths_meet({str(path)}, {str(o['path'])}) else ""))
    return _same_title_lost(sc, path, lp, others, key)


def _same_title_lost(sc, path, lp, others, key):
    """1.3.2: why a title's folder (path, lp: as it is here) must stay, or "": another library lists a file of the same title (key: "tmdb:1") that isn't at its
    place, that nobody can look for, or that is only a link into it. It can be one in this folder, wherever that lies"""
    for x, (cli, app, items) in others.items():
        pre = "tmdb:" if app == "radarr" else "tvdb:"
        for o in items if str(key or "").startswith(pre) else ():
            if o.get(WATCH_ID[app]) and f"{pre}{o[WATCH_ID[app]]}" != key:
                continue
            try:
                fs = _title_files(cli, app, o)
            except Exception:                    # noqa: BLE001
                return f"{x} couldn't be read, and it may use the same files"
            gone = [_not_there(sc, p, f.get("size"), lambda size: _holds_size(lp, [(p, f)])) if lp and p else None for p, f in fs]
            what = f"{x} lists a file of {str(o.get('title') or '?')[:80]}"
            # its name is there, and the file behind it is in this folder (a symlink)
            if lp and any(_lies_in(os.path.dirname(os.path.realpath(_map_path(str(p), sc["path_map"]) or "/")), lp) for (p, _f), g in zip(fs, gone) if g is False):
                return f"{what} that is only a link to one in this folder. Put a file of its own there first"
            if True in gone:
                return (f"{what} that isn't there, so it may be one in this folder, renamed or moved. " +
                        _missing_words({x: [os.path.basename(str(p)) for (p, _f), g in zip(fs, gone) if g]}))
            if None in gone and (_on_windows(path) or any(_on_windows(p) for p, _f in fs)):
                return (f"{what}, and nobody can look whether that is one in this folder: {_windows_words(['this library'] if _on_windows(path) else [x])}. "
                        "If you know that it isn't, delete the title in Radarr or Sonarr")
            if None in gone:
                return (f"{what}, and nobody can look whether it is there or is one in this folder. Check that its disk answers, and that the storage folders of "
                        "both libraries are set (Settings → General → Folders)")
    return ""


STORAGE_ITEM_DROP = ("images", "alternateTitles", "overview", "ratings", "genres", "seasons", "movieFile",
                     "collection", "keywords", "certification", "remotePoster", "addOptions")
STORAGE_FILE_DROP = ("customFormats", "languages", "qualityCutoffNotMet")
STORAGE_MEDIAINFO_DROP = ("subtitles", "audioLanguages")


def _storage_slim(rec, drop, mi_drop=()):
    """the record without the fields no storage reader uses (images, alternate titles, format lists, subtitle
    lists): a 150,000-file library held every full record for the whole run"""
    if not isinstance(rec, dict):
        return rec
    out = {k: v for k, v in rec.items() if k not in drop}
    if mi_drop and isinstance(out.get("mediaInfo"), dict):
        out["mediaInfo"] = {k: v for k, v in out["mediaInfo"].items() if k not in mi_drop}
    return out


def _search_ends(it, plist):
    """1.2.7 (M5-3): what storage_search_out needs of a title before it is slimmed: "off" (not monitored), "seasons" (those that
    aren't), "stays" (its profile never upgrades), "until" (the score where that profile's upgrades stop, None: not known)"""
    p = next((p for p in plist if isinstance(p, dict) and p.get("id") == it.get("qualityProfileId")), {})
    return {"off": it.get("monitored") is False, "stays": p.get("upgradeAllowed") is False,
            "seasons": [s.get("seasonNumber") for s in it.get("seasons") or [] if isinstance(s, dict) and s.get("monitored") is False],
            "until": p.get("cutoffFormatScore") if _cf_int(p.get("cutoffFormatScore")) else None}


def storage_search_out(it, f):
    """why the upgrade search leaves this x264 file alone, by the Estimate's rule: "off" (not monitored) or "stays" (its
    profile doesn't upgrade, or its score is where upgrades stop); "" when it takes it, or when that isn't known"""
    e = it.get("search_ends") if isinstance(it, dict) and isinstance(it.get("search_ends"), dict) else {}
    if e.get("off") or f.get("seasonNumber") is not None and f.get("seasonNumber") in (e.get("seasons") or ()):
        return "off"
    sc = f.get("customFormatScore")
    return "stays" if e.get("stays") or _cf_int(sc) and _cf_int(e.get("until")) and sc >= e["until"] else ""


def storage_read(cli, app, chunk=200):
    """-> (items, [(item, file)], {profileId: name}, root folder paths, recycle bin or None). GET only. Records are
    slimmed as they are read (_storage_slim). An answer that is no list raises (get_list): a library that reads as empty
    would make every file of it look like nobody's."""
    raw = get_list(cli, "/movie" if app == "radarr" else "/series")
    # which movies have a file, before movieFile is dropped
    with_file = {it.get("id") for it in raw if isinstance(it, dict) and (it.get("hasFile") or it.get("movieFile"))}
    items = [_storage_slim(it, STORAGE_ITEM_DROP) for it in raw]
    plist = cli.get("/qualityprofile") or []
    profs = {p.get("id"): p.get("name") or "" for p in plist}
    for it, full in zip(items, raw):
        if isinstance(it, dict):
            it["search_ends"] = _search_ends(full, plist)
    raw = None
    by_id = {it.get("id"): it for it in items}
    files = []
    if app == "radarr":
        ids = [it["id"] for it in items if it.get("id") is not None and it.get("id") in with_file]
        for i in range(0, len(ids), chunk):
            part = ids[i:i + chunk]
            for f in get_list(cli, "/moviefile?" + "&".join(f"movieId={x}" for x in part)):
                files.append((by_id.get(f.get("movieId")), _storage_slim(f, STORAGE_FILE_DROP, STORAGE_MEDIAINFO_DROP)))
    else:
        for it in items:
            if (it.get("statistics") or {}).get("episodeFileCount", 1) == 0:
                continue                         # no files: one request per empty series saved
            for f in get_list(cli, f"/episodefile?seriesId={it['id']}"):
                files.append((it, _storage_slim(f, STORAGE_FILE_DROP, STORAGE_MEDIAINFO_DROP)))
    roots = [r.get("path") for r in get_list(cli, "/rootfolder") if r.get("path")]
    rb = (cli.get("/config/mediamanagement") or {}).get("recycleBin") or None
    return items, files, profs, roots, rb


def _listed_pairs(per):
    """each two files of one size that two libraries list for one title id, or on one path -> (library, file record, path,
    library, file record, path)"""
    by = collections.defaultdict(list)
    for n, d in sorted(per.items()):
        for it, f in d["files"]:
            p = _arr_file_path(it, f) if isinstance(f, dict) else None
            if p:
                k = (it or {}).get(WATCH_ID.get(d["app"]))
                row = (n, f, p)
                for g in ({("id", d["app"], k, f.get("seasonNumber"))} if k else set()) | {("path", p)}:
                    by[g].append(row)
    for rows in by.values():
        for i, (n, f, p) in enumerate(rows):
            for m, g, q in rows[i + 1:]:
                # one file has one size (two apps can each call another folder "/movies")
                if m != n and f.get("size") == g.get("size"):
                    yield n, f, p, m, g, q


# why a listed file is no copy (storage_disk): storage-audit's log, and the one line on Copies
LEFT_OUT_WORDS = {"gone": "not found in the storage folders", "unread": "on a disk that couldn't be read",
                  "cut": "empty or not the size its app gives", "alike": "maybe the other library's own file, seen through a second mount",
                  "half": "of a title where only one library has a storage folder (set the other's under Settings → General → Folders)"}


def storage_disk(per, sc):
    """1.2.1: of the titles two libraries have, the files that aren't sure to be a whole file of their own on the disk ->
    {(library, file id): "gone", "unread", "cut" (on_disk), "alike" (same_file: it may be the other library's own) or "half"
    (only one of the title's libraries has a storage folder): no copy of anything, or None: none of them has one, so nobody
    looked}"""
    libs, seen, blind = (collections.defaultdict(set) for _ in range(3))
    key = lambda d, it: (d["app"], (it or {}).get(WATCH_ID.get(d["app"])))       # noqa: E731
    for n, d in per.items():
        for it, _f in d["files"]:
            libs[key(d, it)].add(n)
    out = {}
    for n, d in per.items():
        for it, f in d["files"]:
            if isinstance(f, dict) and key(d, it)[1] and len(libs[key(d, it)]) > 1:
                there = on_disk(sc, _arr_file_path(it, f), f.get("size"))
                (blind if there is None else seen)[key(d, it)].add(n)
                if there != "":
                    out[(n, f.get("id"))] = there
    half = {k for k, ns in blind.items() if any(a != b for a in ns for b in seen.get(k) or ())}
    for n, d in per.items():
        for it, f in d["files"]:
            if isinstance(f, dict) and key(d, it) in half:
                out[(n, f.get("id"))] = out.get((n, f.get("id"))) or "half"
    for n, f, p, m, g, q in _listed_pairs(per):
        if same_file(sc, (p, f.get("size")), (q, g.get("size"))) == "alike":
            for x in ((n, f.get("id")), (m, g.get("id"))):
                out[x] = out.get(x) or "alike"
    return out


def storage_episodes(per, clients):
    """1.2.8 (101): which episodes each file of a series kept in two libraries holds, as its own Sonarr says -> each such file
    gets "eps": [[season, episode]], sorted. A name can say less ("S01E01 Folge2"). One read for each of those series, until that Sonarr gives no answer at all. [] when
    Sonarr named none for the file or didn't answer: nobody can tell, so it is never held by the other copy and holds nothing.
    -> {library: [series that weren't read]}"""
    libs, out = collections.defaultdict(set), collections.defaultdict(list)
    key = lambda it: (it or {}).get("tvdbId")    # noqa: E731
    for n, d in per.items():
        if d["app"] == "sonarr":
            for it, _f in d["files"]:
                libs[key(it)].add(n)
    for n, d in per.items():
        mine, off = {}, False
        for it, f in d["files"] if d["app"] == "sonarr" else ():
            if isinstance(f, dict) and key(it) and len(libs[key(it)]) > 1:
                mine.setdefault(it.get("id"), (it, []))[1].append(f)
        for i, (it, fs) in mine.items():
            held = collections.defaultdict(set)
            try:
                if off:
                    raise BadAnswer("not asked")
                for e in get_list(clients[n][0], f"/episode?seriesId={int(i)}"):
                    if isinstance(e, dict) and _plain_int(e.get("seasonNumber")) and _plain_int(e.get("episodeNumber")):
                        held[e.get("episodeFileId")].add((e["seasonNumber"], e["episodeNumber"]))
            except Exception as e:               # noqa: BLE001  can't tell
                held.clear()
                off = off or isinstance(e, NO_ANSWER_ERRORS)     # it hangs or is gone: each next series would wait as long (L4-7)
                out[n].append(str(it.get("title") or "?"))
            for f in fs:
                f["eps"] = sorted(map(list, held.get(f["id"], ()) if _plain_int(f.get("id")) and f["id"] > 0 else ()))
    return dict(out)


def storage_damaged(per, model):
    """1.2.8 (124): the files of a title kept in two libraries that the last integrity scan found damaged, and that are unchanged
    since -> each gets "bad": True. The scan knows a file by its path here, so without storage folders nothing is marked"""
    cache, pm = read_json_quiet(state_path(model, INTEGRITY_CACHE)), (_storage_conf(model) or {}).get("path_map")
    if not pm or not isinstance(cache, dict) or not any(isinstance(c, dict) and c.get("kind") in INTEGRITY_FAIL_KINDS for c in cache.values()):
        return
    key = lambda d, it: (d["app"], (it or {}).get("tmdbId" if d["app"] == "radarr" else "tvdbId"))   # noqa: E731
    libs = collections.defaultdict(set)
    for n, d in per.items():
        for it, _f in d["files"]:
            libs[key(d, it)].add(n)
    for d in per.values():
        for it, f in d["files"]:
            if isinstance(f, dict) and key(d, it)[1] and len(libs[key(d, it)]) > 1 and \
                    integrity_failed(cache, _map_path(_arr_file_path(it, f) or "", pm) or ""):
                f["bad"] = True
    hurt = {key(d, it) for d in per.values() for it, f in d["files"] if isinstance(f, dict) and f.get("bad")}
    for d in per.values():
        for it, f in d["files"] if d["app"] == "radarr" else ():       # 1.2.10: the movie's other copy may be no better
            if isinstance(f, dict) and key(d, it) in hurt and not f.get("bad") and \
                    integrity_not_scanned(cache, _map_path(_arr_file_path(it, f) or "", pm) or ""):
                f["unscanned"] = True


def _named_file(r):
    """a file (an app's record or a row of the storage check's list) as files_kept_twice takes it"""
    s = r.get("season") if "season" in r else r.get("seasonNumber")
    return s, os.path.basename(str(r.get("relativePath") or r.get("path") or "")), r.get("eps"), r.get("bad") is True


def storage_shared(per, sc):
    """1.1.4: the files two libraries list as one file on the disk (same_file) -> {(library, file id): [the other
    libraries]}. Compared within one title id, or on one path"""
    out = collections.defaultdict(set)
    for n, f, p, m, g, q in _listed_pairs(per):
        if same_file(sc, (p, f.get("size")), (q, g.get("size"))) == "yes":
            out[(n, f.get("id"))].add(m)
            out[(m, g.get("id"))].add(n)
    return {k: sorted(v) for k, v in out.items()}


# SxxEyy with every episode written after it: E02, -E02, " - E02", "+E02", " & E02" and -02 (two to four digits, nothing
# glued on: not 720p or 10bit)
_EP_SPAN_RX = re.compile(r"(?<![A-Za-z0-9])S(\d{1,4})[ ._-]{0,3}(E\d{1,4}(?:[ ._+&,-]{0,3}E\d{1,4}|[-+&]\d{2,4}(?![A-Za-z0-9]))*)",
                         re.I)
# 1x05, 1x05-06, 1x05x06, 1x05-1x06: Sonarr's other style (never x264 or DD5.1x265)
_EP_X_RX = re.compile(r"(?<![A-Za-z0-9])(\d{1,2})(x(?!26[456](?!\d))\d{2,4}(?:[ ._+&,-]{0,3}x(?!26[456](?!\d))\d{2,4}(?!\d))*)"
                      r"(?!\d|[pi]\b)", re.I)
_EP_SIZE_RX = re.compile(r"(?<![A-Za-z0-9])\d{3,4}x\d{3,4}(?![A-Za-z0-9])", re.I)        # 1920x1080: a picture size
# the name clearly ends after "-10", or goes on with a resolution, a bracket or " - ": a range, not a title's first number
_EP_CLEAR_RX = re.compile(r"(?:\.(?:mkv|mp4|m4v|avi|m?2?ts|mov|wmv|webm|mpe?g|flv|iso))?$|[ ._]+\(?\d{3,4}[pi]\b|[ ._]*\[|[ _]-[ _]", re.I)
# a number right after the last episode read (S01E01,02, S01E01v2-05 or S01E01 to 05) that is no resolution, 10bit or 4K
_EP_MORE_RX = re.compile(r"(?:v\d(?!\d)|[a-z](?!\d))?[\W_]{0,5}(?:(?:to|and|thru|through)[\W_]{0,3})?E?"
                         r"(?!\d{3,4}[pi]\b|\d\d?[ ._-]?bit|\dk\b)(\d+)", re.I)
# an episode mark anywhere later in the name: E05, ep05, Episode 5 or x05 (not x264)
_EP_MARK_RX = re.compile(r"(?<![A-Za-z0-9])(?:E|(?:ep|eps|episodes?)[ ._-]{0,3})(\d{1,4})(?!\d)"
                         r"|(?<![A-Za-z])x(?!26[456](?!\d))(\d{2,4})(?!\d)", re.I)

# where a name stops being words: a resolution, a bit depth, a source, codec or audio word, or a channel count (5.1)
_EP_WORDS_END_RX = re.compile(
    r"(?<![^\W_])(?:\d{3,4}[pi]|\dk|\d\d?[ ._-]?bits?|[xh][ ._]?26[456]|web[ ._-]?(?:dl|rip)|blu[ ._-]?ray|(?:bd|br|dvd|hd)[ ._-]?rip"
    r"|[hps]dtv|dvd|remux|hevc|avc|av1|vp9|xvid|divx|(?:dts|aac|flac|truehd|e?ac[ ._-]?3|ddp?)(?:[ ._-]?\d\.\d)?|[1-9]\.[01])(?![^\W_])", re.I)
# a part of a title in brackets, "(2)" or "(Part 2)", and whole square brackets: no episode number
_EP_ASIDE_RX = re.compile(r"\[[^\]]*\]|\{[^}]*\}|\((?:(?:part|pt)[ ._]?)?\d{1,4}\)", re.I)
_EP_FILE_EXT_RX = re.compile(r"\.(?:mkv|mp4|m4v|avi|m?2?ts|mov|wmv|webm|mpe?g|flv|iso)\Z", re.I)
# a number on its own among the words: "und 02", "Pilot + 02 Two", "02v2"
_EP_LONE_RX = re.compile(r"(?<![^\W_])(\d{1,4})(?:v\d)?(?![^\W_])", re.I)
# a number joined on by a sign or a short word, anywhere after the episode: "1080p + 02", "[und 02]", "und02", "und 02a"
# (not DD+ 5.1 or HDR10+ 10bit)
_EP_JOINED_RX = re.compile(r"(?:[+&][\W_]{0,3}|(?<![^\W_])(?:(?:und|and|et|en|och|og|plus|to|bis|til|till)[\W_]{0,3}|[eiy][\W_]{1,3}))"
                           r"(\d{1,3})(?:v\d|[a-z])?(?![^\W_]|\.\d(?!\d))", re.I)
_EP_SAID_RX = re.compile(r"[^\W_]+|[+&]|(?<=\d)[ ._]*[-/~\u2013\u2014][ ._]*(?=\d)")


def _title_words(rest, asides=False):
    """the words after an episode, up to the first resolution, source or audio word, without what is in brackets; asides:
    with a bracket that has a number of its own in it"""
    end = _EP_WORDS_END_RX.search(rest)
    return _EP_ASIDE_RX.sub(lambda m: m.group(0) if asides and _EP_LONE_RX.search(m.group(0)) else " ", rest[:end.start()] if end else rest)


def _episodes_read(name, sure=False):
    """(episodes_in_name's list, whether the name may hold one more episode that wasn't read, the title's words when a number
    in them is the only reason, the numbers that may be it). One more: a number right after the last one, on its own in the title ("S01E01 und 02") or
    joined on anywhere, an episode mark later on, or two marks with a gap between them that nothing explains"""
    out, name, last, more, rest, words, nums = [], _EP_SIZE_RX.sub("1080p", str(name or "")), 0, False, [], "", set()
    if not _EP_SPAN_RX.search(name):
        name = _EP_X_RX.sub(lambda m: f"S{m.group(1)}" + re.sub("x", "E", m.group(2), flags=re.I), name)
    for m in _EP_SPAN_RX.finditer(name):
        eps, end, used, long, season = [], 0, 0, False, int(m.group(1))
        for x in re.finditer(r"(E?)(\d+)", m.group(2), re.I):
            n, sep = int(x.group(2)), m.group(2)[end:x.start()]
            end = x.end()
            if eps and sure and not x.group(1) and not _EP_CLEAR_RX.match(name, m.end()):
                break
            if eps and not x.group(1) and len(x.group(2)) == 4 and not long and eps[-1] < 900:
                break                                   # S01E05-2019: a year, or not known
            if eps and "-" in sep and 0 < n - eps[-1] < 50:
                eps += range(eps[-1] + 1, n + 1)        # a range: the ones between are in the file too
            elif not eps or x.group(1) or sep in ("+", "&"):      # any other number with no E is something else
                more = more or bool(eps) and abs(n - eps[-1]) > 1 and not re.search("[+&,.]", sep)
                eps.append(n)
            else:
                more = True
                continue
            used, long = end, len(x.group(2)) == 4
        between, last = name[last:m.start()], m.start(2) + used
        if out:
            rest.append(between)
            if out[-1][0] == season and 1 < eps[0] - out[-1][1] < 50 and re.fullmatch(r"[ ._]*-[ ._]*", between):
                eps = [*range(out[-1][1] + 1, eps[0]), *eps]          # S01E01-S01E03: a range too
            elif (out[-1][0] != season or abs(eps[0] - out[-1][1]) > 1) and not re.fullmatch(r"[ ._]*[+&,.][ ._]*", between):
                more = True
        x = _EP_MORE_RX.match(name, last)
        more = more or bool(x) and (long or not re.fullmatch(r"(?:19|20)\d\d", x.group(1)))
        out += [(season, e) for e in eps]
    if out:
        read = {e for _s, e in out}
        more = more or any(int(x.group(1) or x.group(2)) not in read for r in (*rest, name[last:]) for x in _EP_MARK_RX.finditer(r))
        big = max(read) >= 900                         # four digits are a year, unless the episodes are that high themselves
        parts = (*rest, _EP_FILE_EXT_RX.sub("", name[last:]))
        nums = {int(x) for r in parts for x in _EP_LONE_RX.findall(_title_words(r)) if big or len(x) < 4} - read
        joined = {int(x) for r in parts for x in _EP_JOINED_RX.findall(r)} - read
        if nums and not more and joined <= nums:
            words = " ".join("".join(x.split()) for x in _EP_SAID_RX.findall(" ".join(_title_words(r, True) for r in parts).casefold()))
        nums |= joined
        more = more or bool(nums)
    return list(dict.fromkeys(out)), more, words, nums


def episodes_in_name(name, sure=False, may=False):
    """[(season, episode)] a file's name says it holds, in the order written, in each of Sonarr's six multi-episode styles:
    S01E01-02-03, S01E01.S01E02.S01E03, S01E01E02E03, S01E01-E02-E03, S01E01-03 and S01E01-E03; and as 1x05. 1.1.10: one
    reader for every check, so a file is never taken for its first episode only. sure: only what the name surely holds,
    so a number that may begin the title (S01E01-10.Things) ends no range. may: also each number in the title that may be
    one more episode ("S01E01 und 02")"""
    eps, _more, _words, nums = _episodes_read(name, sure)
    return eps + [(s, e) for s in dict.fromkeys(s for s, _e in eps) for e in sorted(nums)] if may else eps


def name_episodes(name):
    """(season, [episode numbers]) a file's name says it holds, or None; the first season's, should it name two"""
    got = episodes_in_name(name)
    return (got[0][0], sorted(e for s, e in got if s == got[0][0])) if got else None


def files_kept_twice(files, others):
    """which of one library's files of a series the other copy holds too: files and others are [(season or None, file
    name, the episodes Sonarr says it holds (storage_episodes) or None: a list from before 1.2.8, is it damaged (storage_damaged))] ->
    [True or False, one per file]. A damaged file holds nothing for the others. 1.2.8 (101): the names AND Sonarr's episodes must both say so. Delete advice comes from this, so only a proof counts: a name with no episode
    we can read is never held and holds nothing. A name that can be read two ways counts as the most for the file itself
    (and as not held when it may name an episode that wasn't read) and as the least for the other copy. 1.2.1: a number in
    the title ("Chapter 9", "und 02") may be one more episode, so that file is held only by one with the same episodes and the
    same title, word for word. And only a file of the same season in the app counts: a name can keep another numbering"""
    have, same = collections.defaultdict(set), set()
    files, others = ([(*x, None, False)[:4] for x in xs] for xs in (files, others))
    asked = any(x[2] is not None for x in (*files, *others))
    others = [x for x in others if not x[3]]
    told = {tuple(e) for x in others for e in x[2] or ()}
    for s, n, *_ in others:
        eps, _more, words, _nums = _episodes_read(n, True)
        have[s].update(eps)
        if words:
            same.add((s, frozenset(eps), words))

    def twice(s, name):
        eps, more, words, _nums = _episodes_read(name)
        return bool(eps) and (have[s].issuperset(eps) if not more else (s, frozenset(eps), words) in same)
    return [twice(s, n) and (not asked or bool(e) and told.issuperset(map(tuple, e))) for s, n, e, _bad in files]


def season_files_words(files):
    """[(season, name, ...)] -> 'season 4 (8 files), season 5 (2 files)'"""
    by = collections.Counter((name_episodes(n) or (s,))[0] for s, n, *_ in files)
    return ", ".join(("specials" if s == 0 else "season ?" if s is None else f"season {s}")
                     + f" ({n} file{'' if n == 1 else 's'})"
                     for s, n in sorted(by.items(), key=lambda kv: (kv[0] is None, kv[0] or 0)))


def episodes_words(rs, most=5):
    """files of a series (rows of the storage check) -> "S01E05, S02E01 and 3 more", as Sonarr numbers them, else as their names do"""
    said = []
    for r in rs:
        s, es = name_episodes(os.path.basename(str(r.get("path") or ""))) or (0, [])
        eps = r.get("eps") or [[s, e] for e in es]
        said += ["+".join(f"S{s:02d}E{e:02d}" for s, e in eps)] if eps else ["one episode"]
    return ", ".join(said[:most]) + (f" and {len(said) - most} more" if len(said) > most else "")


def _copy_res(r):
    """a copy's resolution class (2160, 1080, 720, 480; 0: not known), its measured frame first"""
    m = re.search(r"(?<!\d)(2160|1080|720|576|540|480)(?!\d)", f"{r.get('res') or ''} {r.get('quality') or ''}")
    label = int(m.group(1)) if m else 0
    return measured_res({"resolution": r.get("res")}, 480 if 0 < label < 720 else label)


def copies_points(cli, app, items):
    """1.2.6: how each movie's score is made up, as a short mark on its item ("points"): the same mark in two libraries means
    that their profiles give the same points to the same conditions, so the two scores can be compared. "": the profile gives
    no points at all. None: not known. GET only"""
    if app != "radarr":
        return
    try:
        cfs = {c["id"]: norm(c)[1] for c in get_list(cli, "/customformat")}
        marks = {}
        for p in get_list(cli, "/qualityprofile"):
            pts = [(cfs[fi["format"]], fi["score"]) for fi in p["formatItems"] if fi["score"]]
            marks[p["id"]] = stable_hash(sorted(pts, key=repr)) if pts else ""
    except Exception as e:                               # noqa: BLE001  not known: then no copy is called the worse one
        print(f"  note: custom formats not read ({redact(str(e))[:80]}): copies in two libraries aren't compared by score")
        return
    for it in items:
        it["points"] = marks.get(it.get("qualityProfileId"))


def copies_rule(app, by):
    """1.2.6: the one rule for which copy of a title can go, for To fix, Storage → Copies and the audit's own report. by:
    {library: [its file rows (storage_file_row, with "shared" and "lib_4k")]}. HD and 4K copies are never compared.
    1.2.8: a copy that failed the last integrity scan ("bad") goes before any that didn't, whatever the scores are; when all of
    them failed, nothing is named ("bad").
    A movie: the copy with the lower score goes; equal scores: the smaller one. Nothing is named ("doubt") when a score
    or a resolution isn't known ("score", "res"), when the libraries don't give the same points (copies_points: "points", none
    at all: "none", not known: "unread") or when the copy with the best score has the lower resolution ("less"): the
    space is then what keeping the biggest would give back, the least there is. A series: the biggest is kept (one with nothing
    but damaged files only when all are so), and only a file it holds too can go. Its damaged files that another copy holds whole are
    named, to replace first ("replace": {library: [their names, [the libraries with a good one]]}): one bad episode never makes the better copy the one to go. A file another library lists too (shared) is no copy of its own: nothing comes back.
    -> {"kept": [libraries], "goes": [libraries, the one to go first in front], "doubt": "" or one of those words, "twice": {library:
    (its files that can go, its files no other copy at its resolution holds)}}"""
    marks = {n: storage_rows_uhd(rs) for n, rs in by.items()}
    size = {n: sum(_num(r.get("size")) or 0 for r in rs) for n, rs in by.items()}
    out = {"kept": [], "goes": [], "doubt": "", "twice": {}, "replace": {}}
    for kind in (False, True):
        ns = sorted((n for n in by if marks[n] == kind), key=lambda n: size[n])
        if not ns:
            continue
        doubt, bad = "", []
        if app == "sonarr" and len(ns) > 1:
            ns.sort(key=lambda n: not all(r.get("bad") for r in by[n]))
            hurt, good = [r for r in by[ns[-1]] if r.get("bad")], {}
            for o in ns[:-1]:
                for r, t in zip(hurt, files_kept_twice([_named_file(r) for r in hurt], [_named_file(r) for r in by[o]])):
                    if t:
                        good.setdefault(id(r), []).append(o)
            if good:
                out["replace"][ns[-1]] = [episodes_words([r for r in hurt if id(r) in good]), sorted({o for x in good.values() for o in x})]
        elif len(ns) > 1:
            bad = [n for n in ns if any(r.get("bad") for r in by[n])]
            ns = [n for n in ns if n not in bad] or ns
        if bad and set(bad) == set(ns):
            doubt = "bad"
        elif app != "sonarr" and len(ns) > 1:
            top = {n: max(by[n], key=lambda r: _num(r.get("size")) or 0) for n in ns}
            points = {r.get("points") for r in top.values()}
            if not all(_cf_int(r.get("score")) for r in top.values()):       # one below 0 is a score as any other
                doubt = "score"
            elif None in points:
                doubt = "unread"
            elif len(points) > 1:
                doubt = "points"
            elif "" in points:
                doubt = "none"
            elif not all(_copy_res(r) for r in top.values()):
                doubt = "res"
            else:
                best = sorted(ns, key=lambda n: (top[n]["score"], size[n]))
                if _copy_res(top[best[-1]]) < max(_copy_res(r) for r in top.values()):
                    doubt = "less"
                else:
                    ns = best
        ns = [n for n in bad if n not in ns] + ns
        keep = ns[-1]
        out["kept"].append(keep)
        out["doubt"] = out["doubt"] or doubt
        names = {n: [_named_file(r) for r in by[n]] for n in ns}
        for n in ns[:-1]:
            if app != "sonarr":
                # a file two libraries list can't go from one of them, whichever copy is kept
                rs = [] if any(r.get("shared") for r in by[n]) else list(by[n])
                out["twice"][n] = (rs, [])
            else:
                rs = [r for r in by[n] if keep not in (r.get("shared") or ())]
                names[n] = [_named_file(r) for r in rs]
                both = files_kept_twice(names[n], names[keep])
                any_ = files_kept_twice(names[n], [x for o in ns if o != n for x in names[o]])
                out["twice"][n] = ([r for r, t in zip(rs, both) if t], [e for e, t in zip(names[n], any_) if not t])
            if out["twice"][n][0] and not doubt:
                out["goes"].append(n)
    return out


def copies_by_title(files):
    """the storage check's file rows of the titles with files in more than one library (the same TMDB or TVDB id), for Storage →
    Copies and Free up space -> {(app, id): {library: [rows]}}"""
    groups = collections.OrderedDict()
    for r in files or []:
        if r.get("gone"):
            continue                             # listed, but not on the disk when the check looked: no copy of anything
        app = r.get("app")
        k = r.get("tmdb") if app == "radarr" else r.get("tvdb") if app == "sonarr" else None
        if _plain_int(k) and k > 0:
            groups.setdefault((app, k), collections.OrderedDict()).setdefault(str(r.get("lib")), []).append(r)
    return collections.OrderedDict((k, by) for k, by in groups.items() if len(by) > 1)


def copies_doubt_words(doubt):
    """why no copy of a movie is called the one to go"""
    return {"bad": "every copy failed the last integrity scan, so Optimizearr can't tell which one to keep",
            "score": "a copy has no score, so Optimizearr can't tell which one is better",
            "points": "the libraries don't give the same points, so their scores can't be compared",
            "none": "the libraries give no points, so Optimizearr can't tell which one is better",
            "unread": "this check didn't read how the libraries give points, so their scores can't be compared",
            "res": "the resolution of a copy isn't known, so Optimizearr can't tell which one is better",
            "less": "the copy with the best score has the lower resolution, so Optimizearr can't tell which one is better",
            "uhd": "one is 4K and the other isn't: often kept on purpose"}.get(doubt, "")


def _gb_once(side, shared):
    """GB of these copies with each file once (1.2.10): a file that two of the libraries list was added for both. By file, as
    a series can share only some"""
    seen, twice = set(), 0
    for r in side:
        twice += sum(f.get("size") or 0 for _it, f in r["raw"] if seen & set(shared.get((r["instance"], f.get("id"))) or ()))
        seen.add(r["instance"])
    return round(sum(r["gb"] for r in side) - twice / 1e9, 2)


def storage_duplicates(per, model=None, shared=None, disk=None):
    """per: {instance: {"app", "items", "files"}} -> (duplicates, 4K copies). The same tmdbId (Radarr) or tvdbId
    (Sonarr) with files in two instances. Two non-4K (or two 4K) instances: a duplicate, unless it is a series whose
    libraries hold different episodes; "only" on a copy names the seasons no other copy has, "all" says it holds every
    file of the others, and "split" that there are three or more and none does. A 4K instance (is_4k) next
    to a non-4K one is expected: a 4K copy. shared (storage_shared): a copy with a file another library lists too says
    so ("shared": those libraries), and a duplicate where nothing else is left is "one_file": no second copy at all.
    disk (storage_disk): a file that isn't proven to be a whole one of its own counts for nothing; a copy with one nobody could look for says
    "unchecked". 1.2.6 (copies_rule): each copy of a duplicate says how much its delete gives back ("back_gb") and if it
    is the one to go ("goes"); the duplicate says which are "kept", or the "doubt" that keeps the check from choosing"""
    shared, disk = shared or {}, disk or {}
    groups = collections.defaultdict(list)
    for n, d in sorted(per.items()):
        key = "tmdbId" if d["app"] == "radarr" else "tvdbId"
        size, fids, names = collections.Counter(), collections.defaultdict(list), collections.defaultdict(list)
        raw = collections.defaultdict(list)
        for it, f in d["files"]:
            if it and not disk.get((n, f.get("id"))):
                size[it.get("id")] += f.get("size") or 0
                fids[it.get("id")].append(f.get("id"))
                raw[it.get("id")].append((it, f))
                names[it.get("id")].append(_named_file(f))
        for it in d["items"]:
            k = it.get(key)
            if not k or not size.get(it.get("id")):
                continue
            groups[(d["app"], k)].append({"instance": n, "title": it.get("title"), "year": it.get("year"),
                                          "path": it.get("path"), "gb": round(size[it["id"]] / 1e9, 2),
                                          "item": it.get("id"), "names": names[it["id"]], "raw": raw[it["id"]],
                                          "file": fids[it["id"]][0] if len(fids[it["id"]]) == 1 else None})
            both = sorted({x for i in fids[it["id"]] for x in shared.get((n, i)) or ()})
            if both:
                groups[(d["app"], k)][-1].update(shared=both, whole=set.intersection(*(set(shared.get((n, i)) or ()) for i in fids[it["id"]])))
            if any((n, i) in disk for i in fids[it["id"]]):
                groups[(d["app"], k)][-1]["unchecked"] = True
    dups, copies = [], []
    for (app, k), rows in sorted(groups.items(), key=lambda kv: (kv[0][0], str(kv[0][1]))):
        if len(rows) < 2:
            continue
        hd = [r for r in rows if not is_4k(r["instance"], model)]
        uhd = [r for r in rows if is_4k(r["instance"], model)]
        base = {"app": app, "id": k, "title": rows[0]["title"], "year": rows[0]["year"]}
        by = {r["instance"]: [dict(x, path=x["path"] or str(f.get("relativePath") or ""), lib_4k=is_4k(r["instance"], model),
                                   shared=shared.get((r["instance"], f.get("id"))))
                              for it, f in r["raw"] for x in (storage_file_row(r["instance"], app, it, f),)] for r in rows}
        rule = copies_rule(app, by)
        for r in rows:
            r["back_gb"] = round(sum(x["size"] for x in rule["twice"].get(r["instance"], ((), ()))[0]) / 1e9, 2)
            if r["instance"] in rule["goes"]:
                r["goes"] = True
            if r["instance"] in rule["replace"]:
                r["replace"] = rule["replace"][r["instance"]]
            if app == "radarr":
                one_ = max(by[r["instance"]], key=lambda x: x["size"])
                r.update(quality=one_["quality"], codec=one_["codec"], score=one_["score"], **{k: True for k in ("bad", "unscanned") if one_.get(k)})
        for side in (hd, uhd):
            split = {}
            if app == "sonarr" and len(side) >= 2:
                for r in side:
                    if all(files_kept_twice([x for o in side if o is not r for x in o["names"]], r["names"])):
                        r["all"] = True
                    r["twice"] = files_kept_twice(r["names"], [x for o in side if o is not r for x in o["names"]])
                    own = [x for x, t in zip(r["names"], r["twice"]) if not t]
                    if own:
                        r["only"] = season_files_words(own)
                if len(side) > 2 and not any(r.get("all") for r in side):
                    split = {"split": True}
                whole = {r["instance"]: [x[:3] for x in r["names"]] for r in side}     # the good copy of a damaged file stays in the row
                side = [r for r in side if any(files_kept_twice(whole[r["instance"]], [x for n, xs in whole.items() if n != r["instance"]
                                                                                     for x in xs]))]
            if len(side) >= 2:
                # one file only when each copy is the same file as every other: four libraries can share two files in pairs
                libs = {r["instance"] for r in side}
                one = all(libs - {r["instance"]} <= r.get("whole", set()) for r in side)
                kinds = {storage_rows_uhd(by[n]) for n in libs}
                doubt = "uhd" if len(kinds) > 1 and len(side) == 2 else rule["doubt"]
                dups.append(dict(base, copies=side, kept=[n for n in rule["kept"] if n in libs],
                                 **({"doubt": doubt} if doubt else {}), gb=round(max(r["gb"] for r in side), 2) if one else
                                 _gb_once(side, shared), **split,
                                 **({"one_file": True} if one else {})))
        if hd and uhd:
            copies.append(dict(base, copies=hd + uhd, gb_4k=_gb_once(uhd, shared)))
        for r in rows:
            if app == "radarr" and r["file"] is not None:
                r["name"] = r["names"][0][1]            # 1.2.8: Delete this copy… names the file it is about (path is the folder)
            r.pop("names")
            r.pop("raw")
            r.pop("twice", None)
            r.pop("whole", None)
    return dups, copies


def storage_space(app, files, profs, items):
    """GB by codec (file_codec) and by profile variant (Keep / Efficient / Lossless / Standard)"""
    prof_of = {it.get("id"): profs.get(it.get("qualityProfileId"), "") for it in items}
    by_codec, by_var, total = collections.Counter(), collections.Counter(), 0
    for it, f in files:
        s = f.get("size") or 0
        total += s
        by_codec[file_codec(f)] += s
        by_var[variant_of(prof_of.get((it or {}).get("id"), "")) or "Standard"] += s
    gb = lambda c: {k: round(v / 1e9, 2) for k, v in sorted(c.items(), key=lambda kv: -kv[1])}
    return {"app": app, "files": len(files), "gb": round(total / 1e9, 2), "by_codec": gb(by_codec),
            "by_variant": gb(by_var)}


_PART_IN_NAME_RX = re.compile(r"(?<![a-z0-9])(?:cd|dis[ck]|part|pt)[ ._-]?(?:\d{1,2}|[ivx]{1,4})(?![a-z0-9])", re.I)
_EP_TITLE_GENERIC_RX = re.compile(r"(?:pilot|premiere|finale|tba|tbd|(?:episode|chapter|part|ep)[\W_]*(?:\d+|[ivx]+|one|two|three))\Z")
# 1.1.3 (SAFE-2, TOOL-2, TOOL-3): the words a release name may hold after the title and the year. A word that is in none
# of these lists is a word this check doesn't understand, and a name with one is never called a second copy
_COPY_QUALITY_RX = re.compile(r"(?<![a-z0-9])(?:" + "|".join((
    r"(?:2160|1440|1080|720|576|540|480|360)[pi]", r"4k", r"uhd", r"sd", r"hd", r"fhd",
    r"(?:uhd[ ._-]?)?(?:blu[ ._-]?ray|bd|br)(?:[ ._-]?(?:rip|remux|mux))?(?:[ ._-]?\d{2,3})?", r"remux", r"bdmv",
    r"web(?:[ ._-]?(?:dl|rip|mux|cap))?", r"(?:dl|hd|uhd|hd[ ._-]?tv|tv|pd|ds|sat|dvb|dvd|vhs|cam)[ ._-]?rip", r"hdtv", r"pdtv",
    r"sdtv", r"raw[ ._-]?hd", r"dvd(?:[ ._-]?(?:r|5|9|scr|remux))?", r"ntsc", r"pal", r"hd[ ._-]?dvd",
    r"[xh][ ._-]?26[456]", r"hevc", r"avc", r"av1", r"vp9", r"vc[ ._-]?1", r"mpeg[ ._-]?[24]?", r"xvid", r"divx",
    r"(?:8|10|12)[ ._-]?bits?", r"hi10p?", r"hdr(?:10)?(?:\+|plus)?", r"dv", r"dovi", r"dolby[ ._-]?vision", r"sdr", r"hlg", r"pq",
    r"wcg", r"\d{2}[ ._-]?fps",
    r"(?:dts(?:[ ._-]?(?:hd|x|es))?(?:[ ._-]?(?:ma|hra?))?|true[ ._-]?hd|atmos|e[ ._-]?ac[ ._-]?3|ac[ ._-]?3|ddp?a?|ddpa|dd\+|"
    r"(?:he[ ._-]?)?aac|flac|l?pcm|opus|mp3|vorbis|ma)(?:[ ._-]?[1-9][ .][0-2](?:[ .][24])?)?",
    r"[1-9]\.[0-2](?:\.[24])?(?:[ ._-]?ch)?", r"[268]ch", r"ch",
    r"amzn", r"nf", r"dsnp", r"hmax", r"hulu", r"atvp", r"pcok", r"pmtp", r"itunes", r"crav",
    r"proper\d?", r"repack\d?", r"rerip", r"internal", r"hybrid", r"read[ ._-]?nfo", r"v[2-4]",
    r"(?:yts|yify)(?:[ .](?:mx|am|lt|ag|bz))?", r"rarbg", r"rartv", r"eztvx?(?:[ .](?:re|to|io))?", r"tgx", r"qxr", r"d-z0n3",
    r"old", r"copy", r"backup")) + r")(?![a-z0-9])")
_COPY_CUT_RX = re.compile(r"(?<![a-z0-9])(?:directors?|theatrical|extended|unrated|uncut|uncensored|censored|final|ultimate|special|"
                          r"collectors?|anniversary|\d{1,3}(?:st|nd|rd|th)|remaster(?:ed)?|restored|restoration|criterion|imax|open|"
                          r"matte|redux|noir|black|white|chrome|colou?ri[sz]ed|b ?(?:and|n) ?w|bw|3d|h?-?sbs|h?-?ou|half|workprint|"
                          r"international|despecialized|fan|fanedit|edit|alternat(?:e|ive)|ending|rogue|assembly|recut|limited|"
                          r"festival|diamond|signature|superbit|cut|edition|version|the|and)(?![a-z0-9])")
_COPY_LANG_RX = re.compile(r"(?<![a-z0-9])(?:english|eng|french|truefrench|vostfr|vff|vfq|vf2?|vo|multi|dual(?:[ ._-]?audio)?|"
                           r"german|deutsch|dl|italian|ita|spanish|espanol|castellano|latino|esp|spa|russian|rus|polish|pl|japanese|"
                           r"jpn|korean|kor|chinese|mandarin|cantonese|chs|cht|hindi|tamil|telugu|nordic|swedish|danish|norwegian|"
                           r"finnish|dutch|flemish|portuguese|dublado|turkish|arabic|hebrew|greek|czech|hungarian|thai|dub(?:bed)?|"
                           r"sub(?:bed|s|titled)?|(?:hard|soft|multi)subs?)(?![a-z0-9])")
_COPY_NOT_GROUP = frozenset("sample trailer trailers teaser featurette featurettes behindthescenes deleted deletedscenes interview "
                            "interviews scene scenes short shorts other others extra extras bonus special specials commentary "
                            "making makingof gag gagreel bloopers outtakes promo clip clips preview recap part pt cd disc disk "
                            "vol volume sequel prequel reel intro".split())
_COPY_SPAN_RX = re.compile(r"[\W_]*s(\d{1,4})[ ._-]?(e\d{1,4}(?:[ ._]?e\d{1,4}|-e?\d{1,4}|\s+-\s+e\d{1,4})*)(?![a-z0-9])")
_COPY_ID_RX = re.compile(r"[\[{(]?(?<![a-z0-9])(?:(tmdb|tvdb|imdb)(?:id)?[-=_ :]?(tt\d{5,10}|\d{1,10})|(tt\d{7,10}))(?![a-z0-9])[\]})]?")


def _name_key(x):
    return re.sub(r"[\W_]+", "", str(x or "").casefold())


def _copy_text(x):
    """a name as this check compares it: no accents or apostrophes, small letters, "&" as "and\""""
    x = "".join(c for c in unicodedata.normalize("NFKD", str(x or "")) if not unicodedata.combining(c))
    return re.sub(r"[’‘'`´]", "", x).casefold().replace("&", " and ")


def _after_title(name, title):
    """what a name (as _copy_text gives it) says after the title it starts with, or None when it doesn't start with it.
    A year at the end of the title isn't part of it; signs between the words don't count"""
    want = re.sub(r"[\W_]+", "", _copy_text(re.sub(r"(?<=\S)\s*\(\d{4}\)\s*\Z", "", str(title or ""))))
    i = 0
    for c in want:
        while i < len(name) and not name[i].isalnum():
            i += 1
        if i >= len(name) or name[i] != c:
            return None
        i += 1
    return None if not want or name[i:i + 1].isalnum() else name[i:]


def _copy_cuts(words):
    """the words of a cut or edition as one comparable set: Directors Cut, Director's Edition -> {directors}"""
    same = {"director": "directors", "collector": "collectors", "remaster": "remastered", "restoration": "restored"}
    w = {same.get(x, x) for x in words}
    return frozenset(w - {"cut", "edition", "version", "the", "and"} or w)


def _copy_tail(t):
    """the rest of a name, after its title, year and episodes -> (cut words, language words) or None when a word in it
    isn't understood (an extra, a part, a sequel's name, a cut this check doesn't know)"""
    codes = set()
    # "[EN+JA]": the arr's own list of a file's audio languages
    t = re.sub(r"\[([a-z]{2}(?:\+[a-z]{2})*)\]", lambda m: codes.update(m.group(1).split("+")) or " ", t)
    q = _COPY_QUALITY_RX.search(t)
    if q:                                    # the release group: "-GRP" at the end, or the last word of "(1080p x265 GRP)"
        g = re.search(r"(?<=[\w\])])-([a-z0-9]*[a-z][a-z0-9]*)(?=\s*(?:\[[^\]]*\])?\s*\Z)", t) or \
            re.search(r"(?<= )([a-z0-9]*[a-z][a-z0-9]*)(?=\)\s*(?:\[[^\]]*\])?\s*\Z)", t)
        if g and g.start() > q.start() and g.group(1) not in _COPY_NOT_GROUP and not re.match(
                r"(?:cd|dis[ck]|part|pt|vol)\d", g.group(1)) and not _COPY_CUT_RX.search(g.group(1)) and \
                not _COPY_LANG_RX.search(g.group(1)):
            t = t[:g.start()] + " " + t[g.end():]
    t = _COPY_QUALITY_RX.sub(" ", t)
    cuts, langs = _COPY_CUT_RX.findall(t), _COPY_LANG_RX.findall(t)
    t = _COPY_LANG_RX.sub(" ", _COPY_CUT_RX.sub(" ", t))
    return None if re.search(r"[^\W_]", t) else (_copy_cuts(cuts), frozenset(langs), frozenset(codes))


def _copy_identity(name, movie, title, year, ids=None, cut=""):
    """what a file's own name says it is, or None when it can't be read in full as this title: {"proof": the name gives
    the title's year or id, "cuts", "langs", "codes", "eps": {(season, episode)}, "ep_title", "twin": the
    title has a year in it, so another one has the same name}. The title must be the first words of the name and nothing
    but the year may follow it"""
    ids = ids or {}
    m = re.search(r"\s*\((\d{4})\)\s*\Z", str(title or ""))
    years = {y for y in (year, int(m.group(1)) if m and m.start() else None) if _plain_int(y) and y}
    t, proof = _after_title(_copy_text(name), title), False
    if t is None:
        return None
    for k, v, tt in _COPY_ID_RX.findall(t):
        k, v = (k, v) if k else ("imdb", tt)
        mine = str(ids.get(k) or "").lower()
        if mine and mine != v:
            return None
        proof = proof or bool(mine)
    t = re.sub(r"\{edition-([^}]*)\}", r" \1 ", _COPY_ID_RX.sub(" ", t))
    y = re.match(r"[\W_]*((?:18|19|20)\d\d)(?![a-z0-9])", t)
    if y:
        if int(y.group(1)) not in years:
            return None
        t, proof = t[y.end():], True
    out = {"proof": proof, "twin": bool(m and m.start()), "eps": frozenset(), "ep_title": ""}
    if not movie:
        sp = _COPY_SPAN_RX.match(t)
        if not sp:
            return None
        nums = [int(x) for x in re.findall(r"\d+", sp.group(2))]
        eps = set(nums[:1])
        for a, b, dash in zip(nums, nums[1:], ["-" in x for x in re.findall(r"(?<=\d)[^\d]+(?=\d)", sp.group(2))]):
            if b <= a or (b != a + 1 and not dash):
                return None                      # "E01E05": the two, or all five? Not known
            eps.update(range(a, b + 1))
        out["eps"] = frozenset((int(sp.group(1)), e) for e in eps)
        t = t[sp.end():]
        ends = [x.start() for x in (re.search(r"\[", t), re.search(r"(?<![a-z0-9])\d{3,4}[pi](?![a-z0-9])", t)) if x]
        q = None if ends else _COPY_QUALITY_RX.search(t)
        end = min(ends) if ends else q.start() if q else len(t)
        said = t[:end]
        if re.search(r"[^\W_]", re.sub(r"(?<![a-z0-9])(?:proper|repack|internal|old|copy|backup)(?![a-z0-9])", " ", said)):
            out["ep_title"], t = re.sub(r"[\W_]+", " ", said).strip(), t[end:]
    tail = _copy_tail(t)
    if tail is None:
        return None
    cuts, out["langs"], out["codes"] = tail
    # the arr's own word for the kept file's cut, when its name doesn't say it
    out["cuts"] = _copy_cuts(cuts | set(re.findall(r"[^\W_]+", _copy_text(cut)))) if cut else cuts
    return out


def second_copy_of(path, kept, movie, title="", year=None, ids=None, folder=None, cuts=None):
    """1.1.3 (MEDIA-3, SAFE-2, TOOL-2, TOOL-3): the one place that decides whether a file is a second copy -> the kept
    files (paths Radarr/Sonarr has for the same title) that hold all of it, or None: "may be your only copy". The owner may
    remove a second copy, so every doubt is a None. A file is one only when its own name says so (_copy_identity):
    - it starts with the title, and gives the title's year or id. An episode's may give the kept file's episode title
      instead, unless that is one any show has ("Pilot") or the title itself has a year in it. A special always needs the
      episode title;
    - the same cut or edition and the same language words as the kept file, and no word this check doesn't know;
    - an episode's: the kept files cover exactly its episodes, each one of a range, and none of them holds another;
    - the folders between the title's folder and the file (folder) don't say something else.
    ids: the title's {"tmdb", "tvdb", "imdb"}; cuts: {kept path: the arr's own edition of it}"""
    path = str(path or "")
    me = _copy_identity(os.path.splitext(os.path.basename(path))[0], movie, title, year, ids)
    if me is None:
        return None
    special = any(s == 0 for s, _e in me["eps"])
    if not me["proof"] and (me["twin"] or not me["ep_title"] or _EP_TITLE_GENERIC_RX.match(me["ep_title"])) or \
            special and not me["ep_title"]:
        return None
    if folder:
        parent = os.path.basename(str(folder).rstrip("/"))
        rel = os.path.relpath(os.path.dirname(path), folder)
        for d in [] if rel == "." else rel.split(os.sep):
            if not movie and season_dir(d, parent) and not re.match(r"(?i)(?:extras|featurettes|subs)\Z", d):
                n = re.search(r"(\d+)\Z", d)
                if {s for s, _e in me["eps"]} != {int(n.group(1)) if n else 0}:
                    return None
                continue
            it = _copy_identity(d, movie, title, year, ids)
            if it is None or (it["eps"], it["cuts"]) != (me["eps"], me["cuts"]):
                return None
    fits = []
    for k in kept:
        if not k or k == path:
            continue
        o = _copy_identity(os.path.splitext(os.path.basename(k))[0], movie, title, year, ids, (cuts or {}).get(k) or "")
        if o is None or (o["cuts"], o["langs"]) != (me["cuts"], me["langs"]) or \
                o["codes"] and not me["codes"] <= o["codes"] or not o["eps"] <= me["eps"] or \
                (me["ep_title"] and o["ep_title"] != me["ep_title"]) or \
                (not me["ep_title"] and _PART_IN_NAME_RX.search(o["ep_title"])):
            continue
        if o["eps"] == me["eps"]:
            return [k]
        fits.append((k, o["eps"]))
    out, left = [], set(me["eps"])
    for k, eps in fits:
        if eps & left:
            out.append(k)
            left -= eps
    return None if left or not out else out


def _copy_ids(it):
    return {"tmdb": it.get("tmdbId"), "tvdb": it.get("tvdbId"), "imdb": it.get("imdbId")}


def kept_refusal(src, kept):
    """why the kept files can't stand in for src right now, or "": each is there, a file of its own (not a link to src,
    not the same file under another name), not empty and no stub"""
    try:
        me = os.stat(src)
    except OSError:
        return "not there any more"
    if not kept:
        return "no kept copy is known: it may be your only copy"
    for k in kept:
        name = os.path.basename(str(k))
        try:
            st = os.lstat(k)
        except OSError:
            return f"the kept copy ({name}) is not there any more: this may be your only copy"
        if (st.st_mode & 0o170000) != 0o100000:
            return f"the kept copy ({name}) is a link or not a file: this may be your only copy"
        if (st.st_dev, st.st_ino) == (me.st_dev, me.st_ino):
            return f"the kept copy ({name}) is this same file under another name: moving it frees nothing"
        if st.st_size <= 0:
            return f"the kept copy ({name}) is empty: this may be your only copy"
        if st.st_size * 20 < me.st_size:
            return f"the kept copy ({name}) is far smaller than this file: this may be your only copy"
    return ""


def storage_untracked_why(rows, stats, per, tracked, lib_stat, pm):
    """1.1.3 (MEDIA-3): say of each untracked file whether Radarr/Sonarr keeps another copy, on the row: "why" is
    "second" (second_copy_of proved it: "kept" names that file and "kept_files" is every kept file it rests on, each seen
    on the disk, no stub and not this same file), "not-matched" (a title has this folder, and no other copy was proven) or
    "no-title" (no title has it); "owner" and "owner_id" name that title. "linked": the file has another hardlink, so
    removing it frees nothing"""
    titles, kept = {}, {}
    for n, d in sorted(per.items()):
        for it in d["items"]:
            lp = _map_path(str(it.get("path") or "").rstrip("/"), pm) if isinstance(it, dict) and it.get("path") else None
            if lp:
                titles.setdefault(os.path.normpath(lp), []).append((n, it))
    for p, (n, it, _f) in tracked.items():
        if p in lib_stat and isinstance(it, dict):
            kept.setdefault((n, it.get("id")), []).append(p)
    for r in rows:
        p = os.path.normpath(r["path"])
        d = os.path.dirname(p)
        while d not in titles and d != os.path.dirname(d):
            d = os.path.dirname(d)
        own = titles.get(d)
        r["why"] = "not-matched" if own else "no-title"
        if stats[r["path"]].st_nlink > 1:
            r["linked"] = True
        if not own:
            continue
        r["owner"], r["owner_id"] = own[0][0], own[0][1].get("id")
        me = stats[r["path"]]
        for n, it in own:
            # a kept file far smaller than this one is a stub or a sample: no copy to rely on
            ks = [k for k in kept.get((n, it.get("id"))) or [] if lib_stat[k].st_size * 20 >= me.st_size
                  and lib_stat[k].st_size > 0 and (lib_stat[k].st_dev, lib_stat[k].st_ino) != (me.st_dev, me.st_ino)]
            hit = second_copy_of(p, sorted(ks), per[n]["app"] == "radarr", it.get("title"), it.get("year"), _copy_ids(it), d,
                                 {k: tracked[k][2].get("edition") for k in ks})
            if hit:
                r.update(why="second", kept=os.path.basename(hit[0]), kept_files=hit, owner=n, owner_id=it.get("id"))
                break


def storage_fs_audit(per, conf, forbid=(), qbit_roots=(), now_ts=None, max_untracked_share=0.5, walker=None):
    """the file-system half: untracked video files under the root folders, library files with one link while a
    torrent file of the same name and size exists, and the recycle bins.
    per: {instance: {"app", "files", "roots", "recycle_bin", "error"}}. Reads only; never deletes, moves or renames."""
    now_ts = now_ts or time.time()
    pm, exts = conf["path_map"], conf["video_ext"]
    w = walker or StorageWalker(conf["max_files"], forbid)
    rep = {"untracked": [], "not_linked": [], "recycle_bins": {}, "notes": [], "stopped": None, "files_seen": 0,
           "roots": [], "unread": [], "unread_count": 0}
    tracked = {}                           # local path -> (instance, item, file)
    for n, d in sorted(per.items()):
        for it, f in d["files"]:
            ap = _arr_file_path(it, f)
            lp = _map_path(ap, pm) if ap else None
            if lp:
                tracked[os.path.normpath(lp)] = (n, it, f)
    # the roots to walk: mapped, existing, not Usenet; a root inside another is covered by the outer walk
    roots = {}
    for n, d in sorted(per.items()):
        if d.get("error"):
            rep["notes"].append(f"{n}: not read, so its root folders were not walked")
            continue
        for r in d["roots"]:
            lr = _map_path(r, pm)
            if not lr:
                rep["notes"].append(f"{n}: root folder {r} is not in storage.path_map: not walked")
            elif w.forbidden(lr):
                rep["notes"].append(f"{n}: root folder {r} is inside the Usenet folders: never walked")
            elif not os.path.isdir(lr):
                rep["notes"].append(f"{n}: root folder {r} ({lr} here) is not a folder: not walked")
            else:
                roots.setdefault(os.path.normpath(lr), []).append(n)
    unread = sorted(n for n, d in per.items() if d.get("error"))
    if unread:
        rep["notes"].append(f"untracked files not reported: {', '.join(unread)} not read, so a file it tracks could "
                            "look untracked")
    walk_roots = []
    for lr in sorted(roots):
        if not any(lr.startswith(x + os.sep) for x in walk_roots):
            walk_roots.append(lr)
    rep["roots"] = walk_roots
    skip = lambda name: name.lower() in STORAGE_SKIP_DIRS or name.lower() in _USENET_DIR_NAMES or \
        name in QUARANTINE_DIRS                       # files already quarantined are not "untracked" again
    lib_stat, loose = {}, {}
    # 1.2.6: an app's Recycle Bin inside a library folder holds what was deleted or replaced: counted as the bin's below,
    # never listed as a file no app has. A bin that is a library folder, or holds one, hides nothing
    bins = [b for d in per.values() for b in [_map_path(d.get("recycle_bin"), pm) if d.get("recycle_bin") else None]
            if b and not any((r + os.sep).startswith(os.path.normpath(b) + os.sep) for r in roots)]
    for lr in walk_roots:
        owners = sorted({n for r, ns in roots.items() if r == lr or r.startswith(lr + os.sep) for n in ns})
        found, n_video = [], 0
        for p, st in w.files(lr, skip, prune=bins):
            if not p.lower().endswith(exts):
                continue
            n_video += 1
            np_ = os.path.normpath(p)
            if np_ in tracked:
                lib_stat[np_] = st
                continue
            if st.st_size < STORAGE_MIN_BYTES or _STORAGE_EXTRA_NAME.search(os.path.splitext(os.path.basename(p))[0]):
                continue
            loose[p] = st
            found.append({"path": p, "instances": owners, "gb": round(st.st_size / 1e9, 2),
                          "age_days": round((now_ts - st.st_mtime) / 86400)})
        if len(found) > 10 and len(found) / max(n_video, 1) > max_untracked_share:
            rep["notes"].append(f"{lr}: {len(found)} of {n_video} video files look untracked, so storage.path_map is "
                                "probably wrong for this folder. None of them reported.")
            continue
        if not unread:
            rep["untracked"].extend(found)
    storage_untracked_why(rep["untracked"], loose, per, tracked, lib_stat, pm)
    # not hardlinked: a library file with one link, and a torrent file with one link of the same name and size
    cands = {}
    for p, st in lib_stat.items():
        if st.st_nlink != 1:
            continue
        n, it, f = tracked[p]
        names = {os.path.basename(p).lower()}
        if f.get("originalFilePath"):
            names.add(os.path.basename(str(f["originalFilePath"]).replace("\\", "/")).lower())
        if f.get("sceneName"):
            names.add((f["sceneName"] + os.path.splitext(p)[1]).lower())
        for nm in names:
            cands.setdefault((nm, st.st_size), []).append((n, p, (st.st_dev, st.st_ino)))
    troots = []
    for x in sorted({os.path.normpath(x) for x in (conf["torrent_roots"] or qbit_roots)}):
        if not any(x == t or x.startswith(t + os.sep) for t in troots):      # a root inside another: walked once
            troots.append(x)
    if cands and not troots:
        rep["notes"].append("no storage.torrent_roots or qbit.path_map: the hardlink check did not run")
    elif cands:
        sizes = {s for _, s in cands}
        seen = set()
        for tr in troots:
            if w.forbidden(tr):
                rep["notes"].append(f"torrent root {tr} is inside the Usenet folders: never walked")
                continue
            if not os.path.isdir(tr):
                rep["notes"].append(f"torrent root {tr} is not a folder here: not walked")
                continue
            # a torrent root above the library (one /data mount): the library folders aren't entered at all, so they
            # don't use up max_files
            for p, st in w.files(tr, lambda name: name.lower() in _USENET_DIR_NAMES, prune=walk_roots):
                if st.st_size not in sizes or st.st_nlink != 1:
                    continue
                np_ = os.path.normpath(p)
                # a torrent root that holds the library (a /data or /data mount): the library's own files are not
                # torrent copies of themselves
                if np_ in tracked or any(np_.startswith(lr + os.sep) for lr in walk_roots):
                    continue
                for n, lp, ino in cands.get((os.path.basename(p).lower(), st.st_size), []):
                    if lp not in seen and ino != (st.st_dev, st.st_ino) and lp != np_:
                        seen.add(lp)
                        rep["not_linked"].append({"instance": n, "path": lp, "torrent": p,
                                                  "gb": round(st.st_size / 1e9, 2)})
    # recycle bins. 1.3.0 (F8-4): each file (inode) once, by the folder entries that hold it, so a bin two apps share, also
    # under two paths, isn't counted twice; and one with a hardlink outside the bins apart: emptying the bin frees none of it
    walked, entries, dirs = {}, collections.defaultdict(set), {}      # bin -> {inode: size}; inode -> its entries in the bins
    links = {}
    for n, d in sorted(per.items()):
        rb = d.get("recycle_bin")
        if not rb or d.get("error"):
            continue
        lr = _map_path(rb, pm)
        if not lr:
            rep["recycle_bins"][n] = {"path": rb, "note": "not in storage.path_map: not measured"}
            continue
        if w.forbidden(lr):
            rep["recycle_bins"][n] = {"path": rb, "note": "inside the Usenet folders: never walked"}
            continue
        if not os.path.isdir(lr):
            rep["recycle_bins"][n] = {"path": rb, "note": f"{lr} is not a folder here: not measured"}
            continue
        if os.path.islink(lr):                       # the walk never enters one: that isn't an empty bin
            rep["recycle_bins"][n] = {"path": rb, "note": f"{lr} is a symlink here: not measured"}
            continue
        count, oldest, mine = 0, None, {}
        for p, st in w.files(lr, lambda name: name.lower() in _USENET_DIR_NAMES):
            count += 1
            oldest = st.st_mtime if oldest is None else min(oldest, st.st_mtime)
            ino, up = (st.st_dev, st.st_ino), os.path.dirname(p)
            if up not in dirs:
                try:
                    ds = os.stat(up)
                    dirs[up] = (ds.st_dev, ds.st_ino)
                except OSError:
                    dirs[up] = up
            mine[ino], links[ino] = st.st_size, st.st_nlink
            entries[ino].add((dirs[up], os.path.basename(p)))
        walked[n] = mine
        rep["recycle_bins"][n] = {"path": rb, "gb": 0.0, "files": count,
                                  "oldest_days": round((now_ts - oldest) / 86400) if oldest is not None else None}
        shut = [x for x in w.unread if _path_under(x, os.path.normpath(lr))]
        if shut and not count:                       # 1.2.6: nothing of it could be read: that isn't an empty bin
            rep["recycle_bins"][n] = {"path": rb, "note": "couldn't be read: not measured"}
        elif shut:
            rep["recycle_bins"][n]["part"] = True
    told = set()
    for n, mine in walked.items():
        b = rep["recycle_bins"][n]
        if "gb" not in b:
            continue
        gb = lambda inos: round(sum(mine[i] for i in inos) / 1e9, 2)      # noqa: E731
        out_ = {i for i in mine if links[i] > len(entries[i])}
        b.update(gb=gb(mine.keys() - out_), linked_gb=gb(out_), again_gb=gb((mine.keys() - out_) & told),
                 again_linked_gb=gb(out_ & told), again_files=len(mine.keys() & told))
        told |= mine.keys()
    rep["files_seen"] = w.seen
    if w.unread:
        rep["unread"], rep["unread_count"] = list(w.unread)[:UNREAD_MAX], len(w.unread)
        rep["notes"].append(shut_folders_words(rep["unread"], len(w.unread)) + ". What is in them is missing from these lists")
    if w.stopped:
        rep["stopped"] = (f"stopped walking after storage.max_files ({conf['max_files']}) files: the results are "
                          "partial. Raise max_files to see everything.")
    return rep


# "Why isn't this hardlinked?": for each of storage-audit's not-linked rows, the likeliest reason, from what this tool
# already reads (the two files' stat, each arr's media-management setting, its recent import history). Read-only.
HARDLINK_WHY = {
    "fs": "the library file and the torrent copy are on different file systems here (another disk, pool or share): "
          "a hardlink can't cross them. Keep downloads and the library on one share or pool.",
    "copy_mode": "this app copies instead of hardlinking: Settings → Media Management → Use Hardlinks instead of Copy "
                 "is off.",
    "mounts": "Radarr/Sonarr sees the downloads and the library as two mounts ({dropped} and {imported}): to Docker those are "
              "separate file systems, even on one disk. Map one parent folder (such as /data) for both, in Radarr/Sonarr and "
              "in the download client.",
    "usenet": "Radarr/Sonarr imported this file from a Usenet download. The torrent is a second copy of the same release "
              "(a cross-seed or a second grab).",
    "other_download": "Radarr/Sonarr imported it from another download ({dropped}), not this torrent's copy: a cross-seed "
                      "client's copy or a second grab.",
    "rewritten": "the library file was changed after the import (a remux, a tag edit or a tool such as Tdarr or Unmanic "
                 "replaced it), which ends a hardlink.",
    "torrent_rewritten": "the torrent's copy was changed after the import (qBittorrent moved it across file systems, or "
                         "downloaded it again), which ends a hardlink.",
    "no_history": "Radarr/Sonarr's recent history has no download import for it: imported by hand, a disk scan or a script, "
                  "any of which may copy.",
    "unknown": "same file system, hardlinks on and an ordinary import: the reason can't be told from here.",
}
HARDLINK_HISTORY = 1000              # import events read per library
HARDLINK_SLACK = 3600                # seconds of mtime past the import that still count as "at import"


def _top(path):
    parts = [x for x in str(path or "").replace("\\", "/").split("/") if x]
    return "/" + parts[0] if parts else ""


def _tail(path, n=2):
    return "/".join([x for x in str(path or "").replace("\\", "/").split("/") if x][-n:]).lower()


def _hl_ts(v):
    try:
        return datetime.datetime.fromisoformat(str(v).replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return None


def hardlink_reason(row, arr_path, imp, copy_on, lst=os.lstat):
    """-> (code, words) for one not-linked row. arr_path: the library file as the arr names it; imp: its import event
    ({"droppedPath", "importedPath", "date"}) or None; copy_on: the arr's copyUsingHardlinks (None: unread)"""
    try:
        a, b = lst(row["path"]), lst(row["torrent"])
    except (OSError, KeyError, TypeError):
        a = b = None
    if a is not None and a.st_dev != b.st_dev:
        return "fs", HARDLINK_WHY["fs"]
    if copy_on is False:
        return "copy_mode", HARDLINK_WHY["copy_mode"]
    d = (imp or {}).get("data") if isinstance((imp or {}).get("data"), dict) else {}
    dropped, imported = str(d.get("droppedPath") or ""), str(d.get("importedPath") or arr_path or "")
    if dropped:
        if _top(dropped) and _top(imported) and _top(dropped) != _top(imported):
            return "mounts", HARDLINK_WHY["mounts"].format(dropped=_top(dropped), imported=_top(imported))
        if "usenet" in [x.lower() for x in dropped.replace("\\", "/").split("/")]:
            return "usenet", HARDLINK_WHY["usenet"]
        if _tail(dropped) != _tail(row.get("torrent")):
            return "other_download", HARDLINK_WHY["other_download"].format(dropped=_tail(dropped, 3) or dropped[:80])
    at = _hl_ts((imp or {}).get("date"))
    if a is not None and at is not None:
        if a.st_mtime > at + HARDLINK_SLACK:
            return "rewritten", HARDLINK_WHY["rewritten"]
        if b.st_mtime > at + HARDLINK_SLACK:
            return "torrent_rewritten", HARDLINK_WHY["torrent_rewritten"]
    if imp is None:
        return "no_history", HARDLINK_WHY["no_history"]
    return "unknown", HARDLINK_WHY["unknown"]


def import_of(recs, app, it, f):
    """the import (history records, newest first) that brought this arr file in, whatever it is named now: by the
    file's id, then by the name it was downloaded under, then (a movie: one file) by the movie. None: not found"""
    first = os.path.basename(str(f.get("originalFilePath") or "")).lower()

    def data(e):
        return e.get("data") if isinstance(e.get("data"), dict) else {}
    return next((e for e in recs if f.get("id") and str(data(e).get("fileId") or "") == str(f["id"])), None) or \
        next((e for e in recs if first and os.path.basename(str(data(e).get("droppedPath") or "")).lower() == first), None) or \
        next((e for e in recs if app == "radarr" and it.get("id") and e.get("movieId") == it["id"]), None)


def hardlink_reasons(rows, per, clients, pm, lst=os.lstat):
    """add "why" and "why_code" to each not-linked row (in place). Reads each arr with rows once: its
    media-management setting and its last HARDLINK_HISTORY download imports. A read that fails leaves that clue out."""
    by_inst = collections.defaultdict(list)
    for r in rows:
        by_inst[r.get("instance")].append(r)
    for n, rs in by_inst.items():
        d = per.get(n) or {}
        arr_of, file_of = {}, {}
        for it, f in d.get("files") or []:
            ap = _arr_file_path(it, f)
            lp = _map_path(ap, pm) if ap else None
            if lp:
                arr_of[os.path.normpath(lp)] = ap
                file_of[ap] = (it or {}, f)
        cli = ((clients or {}).get(n) or (None,))[0]
        copy_on, imports, recs = None, {}, []
        if cli is not None:
            try:
                mm = cli.get("/config/mediamanagement") or {}
                copy_on = mm.get("copyUsingHardlinks") if isinstance(mm.get("copyUsingHardlinks"), bool) else None
            except Exception:                    # noqa: BLE001  a clue, not a reason to stop
                copy_on = None
            try:
                h = cli.get(f"/history?page=1&pageSize={HARDLINK_HISTORY}&sortKey=date&sortDirection=descending"
                            "&eventType=3") or {}
                recs = h.get("records") if isinstance(h, dict) else h
                recs = [e for e in recs if isinstance(e, dict)] if isinstance(recs, list) else []
                for e in recs:
                    ip = (e.get("data") or {}).get("importedPath")
                    if ip and ip not in imports:
                        imports[ip] = e
            except Exception:                    # noqa: BLE001
                imports = None
        for r in rs:
            ap = arr_of.get(os.path.normpath(r["path"]))
            imp = (imports or {}).get(ap) if ap else None
            if imp is None and imports and ap:   # renamed since: the import has the name it had then
                imp = import_of(recs, d.get("app"), *file_of[ap])
            code, why = hardlink_reason(r, ap, imp, copy_on, lst)
            if imports is None and code in ("no_history", "unknown"):
                code, why = "unknown", "Radarr/Sonarr's import history couldn't be read: " + HARDLINK_WHY["unknown"]
            r["why_code"], r["why"] = code, why
    return rows


# every library file storage-audit read, slim, for the page's Storage explorer
# (largest files, GB per hour, non-x265 holdouts) and its side-by-side copies. No extra arr call: the same /moviefile
# and /episodefile reads. Titles, paths, sizes and media info only: no keys, no URLs.
STORAGE_FILES = "storage-files.json.gz"
STORAGE_FILES_MAX = 300000


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def storage_file_row(n, app, it, f, durations=None, pm=None):
    """one arr file -> the explorer's row. hours: MediaInfo's run time, else ffprobe's duration from integrity-scan's
    cache (by local path), else the title's runtime in minutes"""
    it = it if isinstance(it, dict) else {}
    mi = f.get("mediaInfo") if isinstance(f.get("mediaInfo"), dict) else {}
    q = ((f.get("quality") or {}).get("quality") or {}) if isinstance(f.get("quality"), dict) else {}
    path = _arr_file_path(it, f) or ""
    hours = runtime_hours(mi, 0)
    if hours <= 0 and durations and pm and path:
        lp = _map_path(path, pm)
        d = durations.get(os.path.normpath(lp)) if lp else None
        hours = d / 3600 if isinstance(d, (int, float)) and not isinstance(d, bool) and d > 0 else 0
    if hours <= 0:
        rt = _num(it.get("runtime")) or 0
        hours = rt / 60 if rt > 0 else 0
    ac, ch = str(mi.get("audioCodec") or ""), _num(mi.get("audioChannels"))
    out = storage_search_out(it, f) if file_codec(f) == "x264" else ""
    res = str(mi.get("resolution") or "") or (f"{q['resolution']}p" if _plain_int(q.get("resolution")) else "")
    return {"lib": n, "app": app, "item": it.get("id") if _plain_int(it.get("id")) else None,
            "file": f.get("id") if _plain_int(f.get("id")) else None,
            "title": str(it.get("title") or "?")[:200], "year": it.get("year") if _plain_int(it.get("year")) else None,
            "season": f.get("seasonNumber") if _plain_int(f.get("seasonNumber")) else None,
            "tmdb": it.get("tmdbId") if _plain_int(it.get("tmdbId")) else None,
            "tvdb": it.get("tvdbId") if _plain_int(it.get("tvdbId")) else None,
            "size": _num(f.get("size")) or 0, "hours": round(hours, 3), "codec": file_codec(f),
            "video": str(mi.get("videoCodec") or "")[:30], "res": res[:20],
            "hdr": str(mi.get("videoDynamicRangeType") or mi.get("videoDynamicRange") or "")[:30],
            "audio": (ac + (f" {ch:g}" if ch is not None else "")).strip()[:40],
            "score": f.get("customFormatScore") if isinstance(f.get("customFormatScore"), int) and
            not isinstance(f.get("customFormatScore"), bool) else None,
            "quality": str(q.get("name") or "")[:60], "path": path[:600],
            **({"no_search": out} if out else {}), **({"eps": f["eps"]} if isinstance(f.get("eps"), list) else {}),
            **({"bad": True} if f.get("bad") is True else {}), **({"unscanned": True} if f.get("unscanned") is True else {}),
            **({"points": it["points"]} if app == "radarr" and isinstance(it.get("points"), str) else {}),
            # a series' page in Sonarr (/series/<slug>): Storage → Copies links it
            **({"slug": str(it["titleSlug"])} if app == "sonarr" and isinstance(it.get("titleSlug"), str)
               and re.match(r"^[a-z0-9-]{1,200}\Z", it["titleSlug"]) else {})}


def storage_files_rows(per, durations=None, pm=None):
    """per: {instance: {"app", "files", "error"}} -> the explorer's rows (at most STORAGE_FILES_MAX)"""
    rows = []
    for n, d in sorted(per.items()):
        if d.get("error"):
            continue
        for it, f in d["files"]:
            if len(rows) >= STORAGE_FILES_MAX:
                return rows
            if isinstance(f, dict):
                rows.append(storage_file_row(n, d["app"], it, f, durations, pm))
    return rows


# a 2160p file, by its resolution or quality name: the one 4K rule the storage log and Storage → Copies count by
STORAGE_UHD_RX = re.compile(r"2160|3840|4k|uhd", re.I)


def storage_rows_uhd(rows):
    """does any of these explorer rows (one library's files of a title) hold a 2160p copy? By the files' resolution
    or quality name; when no row knows either, by the library's own 4K setting (is_4k, kept on the row as "lib_4k"
    by storage-audit)"""
    rs = [r for r in rows or () if isinstance(r, dict)]
    # 1.0.5: a measured frame (MediaInfo's WxH) decides first: a 1920x800 file Radarr labels Bluray-2160p is an HD
    # copy, so it and a real 4K copy are a pair, not two copies at the same resolution
    frames = [re.match(r"^\s*(\d+)x(\d+)\s*\Z", str(r.get("res") or "")) for r in rs]
    if any(frames):
        return any(m and measured_res({"resolution": f"{m.group(1)}x{m.group(2)}"}) >= 2160 for m in frames)
    if any(STORAGE_UHD_RX.search(f"{r.get('res') or ''} {r.get('quality') or ''}") for r in rs):
        return True
    if any(r.get("res") or r.get("quality") for r in rs):
        return False
    return any(r.get("lib_4k") is True for r in rs)


def storage_4k_pairs(rows):
    """the titles kept once in 4K and once in HD: exactly two libraries hold the same TMDB (Radarr) or TVDB (Sonarr)
    id, one of them with a 2160p file (storage_rows_uhd) and one without. The storage log's "4K copies" and Storage →
    Copies' "pairs of an HD and a 4K copy" are both this list -> [{"app", "id", "title", "year", "copies": {library:
    bytes}, "uhd": library}]"""
    groups = collections.OrderedDict()
    for r in rows or ():
        if not isinstance(r, dict) or r.get("gone"):
            continue
        app = r.get("app")
        k = r.get("tmdb") if app == "radarr" else r.get("tvdb") if app == "sonarr" else None
        if not _plain_int(k) or k <= 0:
            continue
        groups.setdefault((app, k), collections.OrderedDict()).setdefault(str(r.get("lib")), []).append(r)
    out = []
    for (app, k), by in groups.items():
        if len(by) != 2:
            continue
        marks = {n: storage_rows_uhd(rs) for n, rs in by.items()}
        if sorted(marks.values()) != [False, True]:
            continue
        first = next(iter(by.values()))[0]
        out.append({"app": app, "id": k, "title": first.get("title"), "year": first.get("year"),
                    "copies": {n: sum(_num(r.get("size")) or 0 for r in rs) for n, rs in by.items()},
                    "uhd": next(n for n, m in marks.items() if m)})
    return out


def write_storage_files(model, rows, libs=None):
    """libs: {library that was read: its files}, written before the files so a dated copy tells them without being
    read whole (storage_copy_libs)"""
    path = state_path(model, STORAGE_FILES)
    tmp = path + ".tmp"
    d = {"at": now().isoformat(timespec="seconds")}
    if libs is not None:
        d["libs"] = libs
    blob = json.dumps(dict(d, files=rows)).encode("utf-8")
    with gzip.open(tmp, "wb") as fh:               # one write, as write_snapshot
        fh.write(blob)
    os.replace(tmp, path)


# Dated copies of that list (1.2.0): the list itself is written over by the first check after a disk died, and with it
# what was on the disk. Their folder is their own, so retention never looks at them. Only keep_storage_copy removes one:
# an ordinary one, by STORAGE_COPY_RX, never one kept for good.
STORAGE_COPIES_DIR = "storage-copies"
STORAGE_COPIES_KEEP = 8                        # ordinary ones: weeks, and copies while no week needs the place
STORAGE_COPIES_WEEK = datetime.timedelta(days=6)    # a day less than the weekly check's own, which may start late
STORAGE_COPIES_KEPT_MAX = 12                   # kept for good: the copy from before a loss
STORAGE_COPIES_LOSS = 20                       # files fewer in one library, as fleet's file_loss_alarm
STORAGE_COPY_RX = re.compile(r"^file-list-(?P<ts>[0-9]{8}-[0-9]{6})(?P<kept>-kept)?\.json\.gz\Z")
STORAGE_COPY_HEAD = 256 * 1024                 # "at" and "libs" stand in here


def storage_copies(state_dir):
    """the dated copies, newest first: [{"name", "at", "size", "kept"}]. Only plain files with a name this tool
    gives, in a real folder: never a link"""
    folder = os.path.join(state_dir, STORAGE_COPIES_DIR)
    out = []
    try:
        if not stat.S_ISDIR(os.lstat(folder).st_mode):
            return out
        names = os.listdir(folder)
    except OSError:
        return out
    for n in names:
        m = STORAGE_COPY_RX.match(n)
        if not m:
            continue
        try:
            at = datetime.datetime.strptime(m.group("ts"), "%Y%m%d-%H%M%S")
            st = os.lstat(os.path.join(folder, n))
        except (OSError, ValueError):
            continue
        if stat.S_ISREG(st.st_mode):
            out.append({"name": n, "at": at.isoformat(), "size": st.st_size, "kept": bool(m.group("kept"))})
    return sorted(out, key=lambda c: (c["at"], c["name"]), reverse=True)


def read_storage_copy(state_dir, name):
    """a dated copy's bytes, as they are on disk, or None: only for a name in the list, never a path"""
    if name not in [c["name"] for c in storage_copies(state_dir)]:
        return None
    try:
        fd = os.open(os.path.join(state_dir, STORAGE_COPIES_DIR, name), os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with open(fd, "rb") as fh:
            return fh.read()
    except OSError:
        return None


STORAGE_GONE_KEEP = ("lib", "app", "item", "tmdb", "tvdb", "title", "year", "season", "size", "gone")      # what storage_gone reads, and path


def storage_slim():
    """an object_hook for json.load that keeps of a file's row only what storage_gone reads, while the list is read: a large list
    whole takes several times the memory (1.2.8, gone-1). A new one for each read: it keeps one string for each repeated title"""
    one = {}

    def hook(o):
        if not isinstance(o.get("path"), str):         # the list itself, or its count of files by library
            return o
        out = {k: one.setdefault(o[k], o[k]) if isinstance(o[k], str) else o[k] for k in STORAGE_GONE_KEEP if k in o}
        out["path"] = os.path.basename(o["path"])
        return out
    return hook


def storage_copy_files(state_dir, name):
    """a dated copy as read_storage_files(slim=True) gives the current list, or None when it isn't one or is damaged (1.2.7)"""
    data = read_storage_copy(state_dir, name)
    try:
        d = json.loads(gzip.decompress(data), object_hook=storage_slim()) if data else None
    except (OSError, ValueError, EOFError, zlib.error, RecursionError):
        return None
    if not isinstance(d, dict) or not isinstance(d.get("files"), list) or not isinstance(d.get("libs"), dict):
        return None
    return {"at": str(d.get("at") or ""), "files": [r for r in d["files"] if isinstance(r, dict)], "libs": d["libs"]}


def _files_merged(then, now_):
    """do fewer files hold every episode the season had (two files became one double episode)? Only a proof counts: each old
    name must say its episodes, and the new names surely hold them all"""
    name = lambda r: os.path.basename(str(r.get("path") or ""))  # noqa: E731
    had = [episodes_in_name(name(r), may=True) for r in then]
    return all(had) and {e for eps in had for e in eps} <= {e for r in now_ for e in episodes_in_name(name(r), sure=True)}


def _files_there(rows):
    """without those the storage check looked for and didn't find (storage_disk's "gone"). One it couldn't judge counts"""
    return [r for r in rows if r.get("gone") != "gone"]


def storage_gone(then, now_):
    """1.2.7 (I4-2): which titles and seasons have fewer files in the current list than in an older one -> {"rows": [{"lib",
    "title", "year", "season", "then", "now", "size_then", "size_now"}], the title that lost most first, "libs": {library: [files
    fewer, titles]} of each one compared, "not_then", "not_now": the libraries one list lacks, "part": those a list holds
    only a part of, "missing": {library: files the current list has and its own check didn't find on the disk}}. Such a file counts as
    not there, in either list (1.3.2). then, now_: storage_copy_files' and read_storage_files' answers. Counted per title and season, never by
    file id: an upgrade is a new id and no loss. A title is found by the app's own id while that is still the same title, else
    (the app was built new) by its TMDB or TVDB id. A library that wasn't read in one of the lists is never "all gone\""""
    def by_title(d):
        out = {}
        for r in d["files"]:
            t = out.setdefault(str(r.get("lib")), {}).setdefault(
                r.get("item") if _plain_int(r.get("item")) else ("no id", str(r.get("title")), str(r.get("year"))), {})
            t.setdefault(r.get("season") if _plain_int(r.get("season")) else None, []).append(r)
        return out
    ext = lambda r: next((r[k] for k in ("tvdb" if r.get("app") == "sonarr" else "tmdb",)  # noqa: E731
                          if _plain_int(r.get(k)) and r[k] > 0), None)
    first = lambda t: next(iter(t.values()))[0]  # noqa: E731
    name = lambda r: (str(r.get("title") or "").casefold(), r.get("year"))  # noqa: E731
    size = lambda rs: sum(r["size"] for r in rs if _num(r.get("size")) is not None and 0 <= r["size"] < 2 ** 63)  # noqa: E731
    old, new = by_title(then), by_title(now_)
    read = [d["libs"] if isinstance(d.get("libs"), dict) else {n: None for n in by} for d, by in ((then, old), (now_, new))]
    out = {"rows": [], "libs": {}, "not_then": sorted(set(read[1]) - set(read[0])), "not_now": sorted(set(read[0]) - set(read[1])), "part": [],
           "missing": {}}
    lost = []
    for lib in sorted(set(read[0]) & set(read[1])):
        have = [sum(len(rs) for t in by.get(lib, {}).values() for rs in t.values()) for by in (old, new)]
        if any(_plain_int(r[lib]) and r[lib] > n for r, n in zip(read, have)):      # past STORAGE_FILES_MAX
            out["part"].append(lib)
            continue
        titles = new.get(lib, {})
        missing = have[1] - sum(len(_files_there(rs)) for t in titles.values() for rs in t.values())
        if missing:
            out["missing"][lib] = missing
        ids = {ext(first(t)): t for t in titles.values() if ext(first(t))}
        n_files = n_titles = 0
        for k, t in old.get(lib, {}).items():
            a, same = first(t), titles.get(k)
            if same and name(a) != name(first(same)):
                same = None                                  # renamed, or the app was built new and this id is another title now
            same = same or ids.get(ext(a)) or {}
            both = [(s, _files_there(rs), _files_there(same.get(s, ()))) for s, rs in t.items()]
            rows = [{"lib": lib, "title": str(a.get("title") or "?"), "year": a.get("year"), "season": s, "then": len(rs),
                     "now": len(here), "size_then": size(rs), "size_now": size(here)}
                    for s, rs, here in both if len(here) < len(rs) and not (here and _files_merged(rs, here))]
            if rows:
                n = sum(r["then"] - r["now"] for r in rows)
                n_files, n_titles = n_files + n, n_titles + 1
                lost.append((-n, -sum(r["size_then"] - r["size_now"] for r in rows), lib, rows[0]["title"].casefold(), len(lost),
                             sorted(rows, key=lambda r: -1 if r["season"] is None else r["season"])))
        out["libs"][lib] = [n_files, n_titles]
    out["rows"] = [r for x in sorted(lost, key=lambda x: x[:5]) for r in x[5]]
    return out


def storage_copy_libs(state_dir, name):
    """{library: files} of the libraries that were read for this copy; {} when the copy can't be read"""
    try:
        with gzip.open(os.path.join(state_dir, STORAGE_COPIES_DIR, name), "rb") as fh:
            head = fh.read(STORAGE_COPY_HEAD).decode("utf-8", "ignore")
        d = json.loads(head.partition(', "files": [')[0] + "}").get("libs")      # a quote inside a name is escaped
    except (OSError, ValueError, EOFError, zlib.error, AttributeError, RecursionError):
        return {}
    return {k: v for k, v in d.items() if _plain_int(v)} if isinstance(d, dict) else {}


def storage_copies_gone(copies, new, stay):
    """which ordinary copies go, by name. copies: all, newest first; new: the one just made; stay: names that wait for
    their library and take no other copy's place. A week's copy is one made STORAGE_COPIES_WEEK or more after the one
    before it: Check again can run many times in between, and those copies go before any week's does"""
    weekly, last = [], None
    for c in reversed(copies):
        at = datetime.datetime.fromisoformat(c["at"])
        if last is None or at - last >= STORAGE_COPIES_WEEK:
            weekly.insert(0, c["name"])
            last = at
    mine = [c["name"] for c in copies if not c["kept"] and (c["name"] == new or c["name"] not in stay)]
    weeks = [n for n in mine if n in weekly]
    extra = [n for n in mine if n not in weekly and n != new]
    over = max(0, len(mine) - STORAGE_COPIES_KEEP)
    return extra[max(0, len(extra) - over):] + [n for n in weeks[STORAGE_COPIES_KEEP:] if n != new]


def keep_storage_copy(model, libs):
    """keep the file list just written as a dated copy too. libs: {library read now: its files}. When one has lost
    STORAGE_COPIES_LOSS files or more since the last copy that read it, that copy is kept for good first (a rename: it
    needs no space). Then ordinary copies go (storage_copies_gone), but never the last one that read a library still in
    the config (its app may be down for weeks after the disk died). -> notes to print"""
    sd, notes = model.state_dir, []
    folder = os.path.join(sd, STORAGE_COPIES_DIR)
    os.makedirs(folder, exist_ok=True)
    if not stat.S_ISDIR(os.lstat(folder).st_mode):
        raise OSError(f"{STORAGE_COPIES_DIR} is a link, not a folder")
    with _run_lock(os.path.join(sd, STORAGE_COPIES_DIR + ".lock"), wait=10) as mine:
        if not mine:
            raise OSError("another storage check is writing one")
        have = storage_copies(sd)
        read = {c["name"]: storage_copy_libs(sd, c["name"]) for c in have}
        kept = sum(c["kept"] for c in have)
        for lib, n in sorted(libs.items()):
            last = next((c for c in have if lib in read[c["name"]]), None)
            lost = read[last["name"]][lib] - n if last else 0
            if lost < STORAGE_COPIES_LOSS or last["kept"]:
                continue
            words = f"{lib} has {lost} fewer files than in the copy of {last['at'][:16].replace('T', ' ')}"
            if kept >= STORAGE_COPIES_KEPT_MAX:
                notes.append(f"{words}, but {kept} copies are kept for good already, so this one goes after "
                             f"{STORAGE_COPIES_KEEP} weeks. Delete one you don't need in {STORAGE_COPIES_DIR}")
                continue
            new = last["name"].replace(".json.gz", "-kept.json.gz")
            os.rename(os.path.join(folder, last["name"]), os.path.join(folder, new))
            read[new] = read.pop(last["name"])
            last.update(name=new, kept=True)
            kept += 1
            notes.append(f"{words}: that copy is kept for good")
        taken = {c["at"] for c in have}
        at = now().replace(microsecond=0, tzinfo=None)
        while at.isoformat() in taken:                  # never over another copy, also not in the same second
            at += datetime.timedelta(seconds=1)
        name = f"file-list-{at:%Y%m%d-%H%M%S}.json.gz"
        tmp = os.path.join(folder, ".new.tmp")
        try:
            with open(os.path.join(sd, STORAGE_FILES), "rb") as src:
                if os.path.lexists(tmp):                # left by a run that was stopped
                    os.unlink(tmp)
                with open(tmp, "xb") as fh:
                    fh.write(src.read())
                    fh.flush()
                    os.fsync(fh.fileno())
            os.rename(tmp, os.path.join(folder, name))
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
        have.insert(0, {"name": name, "at": at.isoformat(), "kept": False})
        read[name] = libs
        stay = {name} | {next((c["name"] for c in have if lib in read[c["name"]]), None)
                         for lib in model.c["instances"]}
        for n in storage_copies_gone(have, name, stay):
            os.unlink(os.path.join(folder, n))
    return notes


def read_storage_files(state_dir, slim=False):
    """-> {"at", "files": [rows], "libs": {library that was read: its files}, or None from an older check} or None. slim: rows
    with only what storage_gone reads"""
    try:
        with gzip.open(os.path.join(state_dir, STORAGE_FILES), "rt", encoding="utf-8") as fh:
            d = json.load(fh, object_hook=storage_slim() if slim else None)
    except (OSError, ValueError, EOFError, zlib.error, RecursionError):
        return None
    if not isinstance(d, dict) or not isinstance(d.get("files"), list):
        return None
    return {"at": str(d.get("at") or ""), "files": [r for r in d["files"] if isinstance(r, dict)],
            "libs": d["libs"] if isinstance(d.get("libs"), dict) else None}


def integrity_durations(model):
    """{local path: seconds} from integrity-scan's cache (ffprobe's duration of files it read cleanly)"""
    c = read_json_quiet(state_path(model, INTEGRITY_CACHE))
    if not isinstance(c, dict):
        return {}
    return {k: v["duration"] for k, v in c.items() if isinstance(v, dict) and v.get("ok") and
            isinstance(v.get("duration"), (int, float)) and not isinstance(v.get("duration"), bool)}


def storage_fs_kept(f, last):
    """1.1.3 (A-02): a folder check that was put off (a parity check runs) has found nothing out: its record keeps the
    last full check's lists and counts, with that check's own time ("kept_at"), instead of empty ones. f: this run's
    fs; last: the report it replaces. No earlier full check: f as it is ("ran" false: not checked yet)"""
    old = last.get("fs") if isinstance(last, dict) else None
    if not isinstance(old, dict) or not isinstance(old.get("untracked"), list) or \
            not isinstance(old.get("not_linked"), list):
        return f
    at = last.get("at") if old.get("ran") is not False else old.get("kept_at")
    if not isinstance(at, str) or not at:
        return f
    return dict(old, ran=False, skipped=f["skipped"], kept_at=at)


def cmd_storage_audit(model, args):
    """read-only: duplicates across instances, space by codec and profile variant and, with a storage block, the
    untracked and not-hardlinked files and the recycle bins. Never deletes, moves or renames anything."""
    banner(model, "storage-audit")
    conf = _storage_conf(model)
    clients = connect(model, args.only)
    per = {}
    for n, (cli, app, ver) in sorted(clients.items()):
        try:
            items, files, profs, roots, rb = storage_read(cli, app)
            copies_points(cli, app, items)
        except Exception as e:
            print(f"  note: {n} not read ({redact(str(e))[:80]}): left out")
            per[n] = {"app": app, "items": [], "files": [], "profiles": {}, "roots": [], "recycle_bin": None,
                      "error": str(e)[:80]}
            continue
        per[n] = {"app": app, "items": items, "files": files, "profiles": profs, "roots": roots,
                  "recycle_bin": rb, "error": None}
    for n in list(getattr(model, "unreachable", None) or []) + list(getattr(model, "unreachable_ro", None) or []):
        if n not in per and model.inst(n):
            per[n] = {"app": model.inst(n)["app"], "items": [], "files": [], "profiles": {}, "roots": [],
                      "recycle_bin": None, "error": "not reachable"}
    shared = storage_shared(per, conf)
    disk = storage_disk(per, conf)
    storage_damaged(per, model)
    for n, names in sorted(storage_episodes(per, clients).items()):
        print(f"  note: {n} didn't say which episodes the files of {len(names)} series hold, so none of them "
              f"counts as kept twice: {', '.join(names[:5])}{' ...' if len(names) > 5 else ''}")
    dups, copies = storage_duplicates(per, model, shared, disk)
    for word, words in LEFT_OUT_WORDS.items():
        lost = collections.Counter(n for (n, _i), there in disk.items() if there == word)
        if lost:
            print(f"  note: listed, but {words}, so not counted as a copy: "
                  + ", ".join(f"{n} {c} file(s)" for n, c in sorted(lost.items())))
    space = {n: storage_space(d["app"], d["files"], d["profiles"], d["items"]) for n, d in per.items()
             if not d["error"]}
    fs = {"ran": False, "skipped": None, "untracked": [], "not_linked": [], "recycle_bins": {}, "notes": [],
          "stopped": None, "files_seen": 0, "roots": [], "unread": [], "unread_count": 0}
    par_why = storage_parity_running(model) if conf else ""
    if not conf:
        fs["skipped"] = "no storage block, so no folder was walked"
    elif par_why:
        fs["skipped"] = f"{par_why}: no folder was walked (it would spin up every disk)"
    else:
        forbid = usenet_client_dirs(model.c)
        qroots = []
        for _cid, qc in torrent_block_confs(model):     # every qBittorrent's folders, and any other client's
            qpm = qc.get("path_map") or {}
            qroots += list(qc.get("torrent_roots") or []) or \
                sorted({v for k, v in qpm.items() if not k.startswith("_") and isinstance(v, str)})
        fs.update(storage_fs_audit(per, conf, forbid, qroots), ran=True)
        try:
            hardlink_reasons(fs["not_linked"][:2000], per, clients, conf["path_map"])
        except Exception as e:                   # noqa: BLE001  the reasons are a side product
            print(f"  note: not-hardlinked reasons not read ({redact(str(e))[:80]})")
    f = dict(fs, untracked=fs["untracked"][:2000], not_linked=fs["not_linked"][:2000],
             untracked_count=len(fs["untracked"]), untracked_gb=round(sum(x["gb"] for x in fs["untracked"]), 2),
             not_linked_count=len(fs["not_linked"]), not_linked_gb=round(sum(x["gb"] for x in fs["not_linked"]), 2))
    if par_why:
        f = storage_fs_kept(f, read_json_quiet(state_path(model, "storage-audit.json")))
    rep = {"at": now().isoformat(timespec="seconds"), "duplicates": dups, "copies_4k": copies, "space": space,
           "fs": f}
    write_json_atomic(state_path(model, "storage-audit.json"), rep)
    frows = None
    try:                                 # the Storage page's explorer: a side product, never stops the audit
        frows = storage_files_rows(per, integrity_durations(model), (conf or {}).get("path_map"))
        k4 = {n: is_4k(n, model) for n in per}
        for r in frows:                  # the 4K rule's fallback for a file whose resolution is unknown
            if k4.get(r.get("lib")):
                r["lib_4k"] = True
            if shared.get((r.get("lib"), r.get("file"))):
                r["shared"] = shared[(r["lib"], r["file"])]
            if (r.get("lib"), r.get("file")) in disk:
                r["gone" if disk[(r["lib"], r["file"])] else "unchecked"] = disk[(r["lib"], r["file"])] or True
        libs = {n: sum(isinstance(f, dict) for _, f in d["files"]) for n, d in sorted(per.items()) if not d["error"]}
        write_storage_files(model, frows, libs)
        if libs and not args.only:       # a check of some libraries only is not the whole list: no dated copy
            try:
                for note in keep_storage_copy(model, libs):
                    print(f"  note: {note}")
            except Exception as e:       # noqa: BLE001  a side product of a side product
                print("  note: no dated copy of the file list kept "
                      f"({redact(getattr(e, 'strerror', None) or str(e) or type(e).__name__)[:80]})")
    except OSError as e:
        print(f"  note: {STORAGE_FILES} not written ({e.strerror or type(e).__name__})")
    # the 4K copies counted as Storage → Copies counts them (storage_4k_pairs: one rule for both)
    pairs = storage_4k_pairs(frows) if frows is not None else None
    n4k = len(pairs) if pairs is not None else len(copies)
    for n, s in sorted(space.items()):
        print(f"\n===== {n}: {s['files']} file(s), {s['gb']:.1f} GB")
        print("  by codec:   " + (", ".join(f"{k} {v:.1f} GB" for k, v in s["by_codec"].items()) or "-"))
        print("  by variant: " + (", ".join(f"{k} {v:.1f} GB" for k, v in s["by_variant"].items()) or "-"))
    if dups:
        print(f"\nDUPLICATES ({len(dups)}): the same title with files in two libraries")
        for d in dups[:40]:
            print(f"  {d['title']} ({d['year']}) [{d['app']} {d['id']}], {d['gb']:.1f} GB: " +
                  "; ".join(f"{c['instance']} {c['gb']:.1f} GB {c['path']}"
                            + (f" (may be only here: {c['only']})" if c.get("only") else "") for c in d["copies"]) +
                  ("  (one file, listed by each of them: no second copy)" if d.get("one_file") else ""))
    if pairs:
        print(f"\n4K COPIES ({n4k}, expected): {sum(c['copies'][c['uhd']] for c in pairs) / 1e9:.1f} GB in the 4K "
              "copies")
        for c in pairs[:10]:
            print(f"  {c['title']} ({c['year']}): " + ", ".join(f"{n} {b / 1e9:.1f} GB" for n, b in c["copies"].items()))
    elif copies and pairs is None:
        print(f"\n4K COPIES ({len(copies)}, expected): {sum(c['gb_4k'] for c in copies):.1f} GB in the 4K libraries")
        for c in copies[:10]:
            print(f"  {c['title']} ({c['year']}): " + ", ".join(f"{x['instance']} {x['gb']:.1f} GB" for x in c["copies"]))
    if fs["skipped"]:
        print(f"\nfile-system checks skipped: {fs['skipped']}"
              + (f"; the lists of {f['kept_at'][:16].replace('T', ' ')} are kept" if f.get("kept_at") else ""))
    else:
        print()
        for x in f["untracked"][:40]:
            print(f"  UNTRACKED   {x['gb']:7.2f} GB {x['age_days']:5} d  {x['path']}"
                  + (f"  (second copy: {x['kept']} is kept)" if x.get("why") == "second" else "  (maybe the only copy)"))
        if f["untracked"]:
            two = [x for x in f["untracked"] if x.get("why") == "second"]
            print(f"  of the untracked files: {len(two)} second cop{'y' if len(two) == 1 else 'ies'} "
                  f"({sum(x['gb'] for x in two):.1f} GB), {len(f['untracked']) - len(two)} maybe the only copy")
        for x in f["not_linked"][:40]:
            print(f"  NO HARDLINK {x['gb']:7.2f} GB  {x['path']}  (torrent copy: {x['torrent']})")
            if x.get("why"):
                print(f"              why: {x['why'][:200]}")
        for n, b in sorted(f["recycle_bins"].items()):
            if "note" in b:
                print(f"  RECYCLE BIN {n}: {b['path']} {b['note']}")
            else:
                print(f"  RECYCLE BIN {n}: {'at least ' if b.get('part') else ''}{b['gb']:.1f} GB in {b['files']} file(s)"
                      + (f", oldest {b['oldest_days']} d" if b["oldest_days"] is not None else "")
                      + (f"; {b['linked_gb']:.1f} GB more is also linked outside the bins, so emptying it frees none of that"
                         if b.get("linked_gb") else ""))
        for note in f["notes"]:
            print(f"  note: {note}")
        if f["stopped"]:
            print(f"  STOPPED WALKING: {f['stopped']}")
        print(f"  {f['files_seen']} file(s) looked at")
    found = bool(dups or fs["ran"] and (f["untracked_count"] or f["not_linked_count"]))
    print(f"\nSTORAGE AUDIT: {len(dups)} duplicate(s), {n4k} 4K cop{'y' if n4k == 1 else 'ies'}, "
          + (f"{f['untracked_count']} untracked file(s) ({f['untracked_gb']:.1f} GB), {f['not_linked_count']} not "
             f"hardlinked ({f['not_linked_gb']:.1f} GB on disk twice)"
             + (f", {plural_n(f['unread_count'], 'folder')} not read" if f["unread_count"] else "")
             if fs["ran"] else "file-system checks not run")
          + ". It only reads: nothing was deleted, moved or renamed.")
    return 1 if found else 0


# ================================================================= quarantine
# storage-audit's untracked files and torrent-audit's orphaned files may be MOVED (a link + unlink on the same file
# system: never a copy and a delete) into <root>/.optimizearr-quarantine/<YYYYMMDD>/<the path below the root>, after a
# danger confirm, capped, journaled (source, destination, size, mtime), and moved back by Undo. The mover itself
# refuses Usenet folders, anything outside the media roots, anything a torrent or an arr still uses, folders and
# symlinks. Off until quarantine.enabled. Never scheduled.
QUARANTINE_DIR = ".optimizearr-quarantine"
# an older folder name: files already moved there are still listed, kept out of the
# walks, moved back and expired the same way; new moves go to QUARANTINE_DIR
QUARANTINE_DIRS = (QUARANTINE_DIR, ".optimize-arr-quarantine")


def _in_quarantine_dir(path, root):
    """the quarantine folder (either name) of this root that path is under, or None"""
    return next((d for d in QUARANTINE_DIRS if _path_under(path, os.path.join(root, d))), None)
QUARANTINE_DEFAULTS = {"enabled": False, "max_per_confirm": 20, "roots": None,
                       # Empty expired… permanently deletes quarantined files whose
                       # dated folder is older than expire_days. Off until cleanup_enabled; a page button only
                       "cleanup_enabled": False, "expire_days": 30}
QUARANTINE_HARD_MAX = 100
QUARANTINE_EXPIRE_MIN, QUARANTINE_EXPIRE_MAX = 7, 3650
QUARANTINE_ACTIONS = ("quarantine", "quarantine-undo", "quarantine-expire")
QUARANTINE_BATCH_RX = re.compile(r"^qr\d{14}[0-9a-f]{4}\Z")
QUARANTINE_ID_RX = re.compile(r"^[0-9a-f]{16}\Z")
# the page's buttons for both: confirm pages with a read-only --preview; a danger confirm with
# a required tick box where torrent files are deleted or files are moved out of the library
CLIENT_ACTIONS = QBIT_ACTIONS + QUARANTINE_ACTIONS
CLIENT_DANGER_ACTIONS = QBIT_DANGER_ACTIONS + ("quarantine", "quarantine-expire")
# Replace corrupt file… (integrity-scan's failing file: delete it through the arr, then search): a danger confirm
REPLACE_ACTIONS = ("replace-corrupt",)
DANGER_ACTIONS = FIX_DANGER_ACTIONS + CLIENT_DANGER_ACTIONS + REPLACE_ACTIONS + REMOVE_FAKE_ACTIONS + FORCE_IMPORT_ACTIONS + LIDARR_EDITION_ACTIONS
SAFE_ACTIONS += CLIENT_ACTIONS + REPLACE_ACTIONS + REMOVE_FAKE_ACTIONS + FORCE_IMPORT_ACTIONS + LIDARR_EDITION_ACTIONS
CONFIRM_ACTIONS += CLIENT_ACTIONS + REPLACE_ACTIONS + REMOVE_FAKE_ACTIONS + FORCE_IMPORT_ACTIONS + LIDARR_EDITION_ACTIONS
PREVIEW_ACTIONS += CLIENT_ACTIONS + REPLACE_ACTIONS + REMOVE_FAKE_ACTIONS + FORCE_IMPORT_ACTIONS + LIDARR_EDITION_ACTIONS


def quarantine_conf_errors(c):
    q = c.get("quarantine")
    if q is None:
        return []
    if not isinstance(q, dict):
        return ['quarantine must be {"enabled": false, "max_per_confirm": 20}']
    errs = []
    bad = [k for k in q if not k.startswith("_") and k not in QUARANTINE_DEFAULTS]
    if bad:
        errs.append(f"unknown quarantine key(s) {sorted(bad)}")
    if "enabled" in q and not isinstance(q["enabled"], bool):
        errs.append("quarantine.enabled must be true or false")
    m = q.get("max_per_confirm")
    if m is not None and (isinstance(m, bool) or not isinstance(m, int) or not 1 <= m <= QUARANTINE_HARD_MAX):
        errs.append(f"quarantine.max_per_confirm is a whole number from 1 to {QUARANTINE_HARD_MAX}")
    r = q.get("roots")
    if r is not None and not (isinstance(r, list) and r and all(isinstance(x, str) and x.startswith("/") and
                                                               x.strip("/") for x in r)):
        errs.append('quarantine.roots is a list of media folders here, e.g. ["/host/media"]')
    if "cleanup_enabled" in q and not isinstance(q["cleanup_enabled"], bool):
        errs.append("quarantine.cleanup_enabled must be true or false")
    d = q.get("expire_days")
    if d is not None and (isinstance(d, bool) or not isinstance(d, int) or
                          not QUARANTINE_EXPIRE_MIN <= d <= QUARANTINE_EXPIRE_MAX):
        errs.append(f"quarantine.expire_days is a whole number from {QUARANTINE_EXPIRE_MIN} to "
                    f"{QUARANTINE_EXPIRE_MAX} (days a file stays in the quarantine before Empty expired… may delete it)")
    return errs


def quarantine_conf(model_or_c):
    c = model_or_c.c if hasattr(model_or_c, "c") else (model_or_c or {})
    q = c.get("quarantine") if isinstance(c.get("quarantine"), dict) else {}
    out = dict(QUARANTINE_DEFAULTS, **{k: v for k, v in q.items() if not k.startswith("_")})
    m = out.get("max_per_confirm")
    out["max_per_confirm"] = max(1, min(QUARANTINE_HARD_MAX, m if _plain_int(m) else 20))
    out["enabled"] = out.get("enabled") is True
    out["cleanup_enabled"] = out.get("cleanup_enabled") is True
    d = out.get("expire_days")
    out["expire_days"] = max(QUARANTINE_EXPIRE_MIN, min(QUARANTINE_EXPIRE_MAX, d if _plain_int(d) else 30))
    out["roots"] = quarantine_roots(c)
    return out


def quarantine_roots(c):
    """the media roots files may be quarantined in (and only below): quarantine.roots, else the local side of
    storage.path_map and of every torrent client's path_map. Outermost only, Usenet folders never."""
    q = c.get("quarantine") if isinstance(c.get("quarantine"), dict) else {}
    cand = list(q.get("roots") or [])
    if not cand:
        for b in [c.get("storage") if isinstance(c.get("storage"), dict) else {}] + \
                [x for _i, x in torrent_block_confs(c)]:
            cand += [v for k, v in (b.get("path_map") or {}).items() if not k.startswith("_") and isinstance(v, str)]
    roots = sorted({os.path.normpath(x) for x in cand if isinstance(x, str) and x.startswith("/") and x.strip("/")})
    roots = [r for r in roots if not usenet_forbidden(r)]
    return [r for r in roots if not any(o != r and _path_under(r, o) for o in roots)]


def quarantine_writable(root):
    """True when this process may create the quarantine folder in root (the container's mount is read/write)"""
    return os.path.isdir(root) and os.access(root, os.W_OK)


def quarantine_refusal(path, roots, referenced=frozenset(), forbid=()):
    """the mover's own checks for one file -> (root, real path, lstat, "") or (None, None, None, why). Refuses: a
    Usenet folder (any case, the real path too), a symlink or a symlinked folder on the way, anything but a regular
    file, anything outside the roots or already in the quarantine, and anything a torrent or an arr references."""
    p = str(path or "")
    if not p.startswith("/"):
        return None, None, None, "not an absolute path"
    np_ = os.path.normpath(p)
    real = os.path.realpath(np_)
    if usenet_forbidden(np_, forbid) or usenet_forbidden(real, forbid) or \
            usenet_forbidden(real, [os.path.realpath(x) for x in forbid]):
        return None, None, None, "inside a Usenet download folder: never moved"
    if os.path.islink(np_):
        return None, None, None, "a symlink: never moved"
    if real != np_:
        return None, None, None, "a folder on its path is a symlink: never moved"
    try:
        st = os.lstat(np_)
    except OSError:
        return None, None, None, "not there any more"
    if (st.st_mode & 0o170000) != 0o100000:
        return None, None, None, "not a file (folders are never moved)"
    rr = [os.path.realpath(r) for r in roots]
    root = next((r for r in sorted(rr, key=len, reverse=True) if real != r and _path_under(real, r)), None)
    if root is None:
        return None, None, None, "outside the media roots (quarantine.roots)"
    if _in_quarantine_dir(real, root):
        return None, None, None, "already in the quarantine"
    for a in [real, np_] + list(_ancestors(real)):
        if a in referenced:
            return None, None, None, ("still used by a torrent or an app" if a in (real, np_) else
                                      f"inside {a}, which a torrent still uses")
    return root, real, st, ""


def _existing_parent(p):
    p = os.path.dirname(p)
    while p and not os.path.exists(p):
        p = os.path.dirname(p)
    return p or "/"


def quarantine_dest(root, real, day):
    return os.path.join(root, QUARANTINE_DIR, day, os.path.relpath(real, root))


def quarantine_row(path, roots, referenced, day, forbid=()):
    """one file -> the confirm page's row: {"src", "dst", "size", "mtime", "ok", "why"}"""
    root, real, st, why = quarantine_refusal(path, roots, referenced, forbid)
    row = {"src": str(path), "dst": None, "size": None, "mtime": None, "ok": False, "why": why}
    if why:
        return row
    dst = quarantine_dest(root, real, day)
    row.update(src=real, dst=dst, size=st.st_size, mtime=int(st.st_mtime))
    if not quarantine_writable(root):
        row["why"] = f"{root} is mounted read-only in this container (see the To fix page for the mount change)"
    elif os.path.lexists(dst):
        row["why"] = "something is already at its place in the quarantine"
    else:
        try:
            same = os.stat(_existing_parent(dst)).st_dev == st.st_dev
        except OSError:
            same = False
        row["why"] = "" if same else "the quarantine folder is on another file system: never copied, so not moved"
    row["ok"] = not row["why"]
    return row


def quarantine_candidates(model):
    """{id: {"path", "gb", "source"}}: storage-audit's untracked files and torrent-audit's orphaned files (files only:
    a folder is never moved). id: sha1 of the path, 16 hex"""
    out = {}
    inq = lambda p: bool(set(QUARANTINE_DIRS) & set(str(p).split("/")))     # already quarantined: never offered again
    st = read_json_quiet(state_path(model, "storage-audit.json")) or {}
    fs = st.get("fs") if isinstance(st.get("fs"), dict) else {}
    for r in fs.get("untracked") or [] if isinstance(fs.get("untracked"), list) else []:
        if isinstance(r, dict) and isinstance(r.get("path"), str) and not inq(r["path"]):
            out[quarantine_id(r["path"])] = {"path": r["path"], "gb": r.get("gb"), "source": "storage-audit",
                                             "why": untracked_why(r)}
    listed = {os.path.normpath(c["path"]) for c in out.values()}         # what the storage check said of a file stands
    ta = read_json_quiet(state_path(model, "torrent-audit.json")) or {}
    for r in ta.get("orphans") or [] if isinstance(ta.get("orphans"), list) else []:
        if isinstance(r, dict) and isinstance(r.get("path"), str) and not inq(r["path"]) and \
                os.path.normpath(r["path"]) not in listed:
            out.setdefault(quarantine_id(r["path"]), {"path": r["path"], "gb": r.get("gb"), "source": "torrent-audit"})
    return out


def untracked_why(r):
    """what a storage-audit row says of its file. "second" only from a check that also says which kept files it rests on
    ("kept_files"): an earlier one called other films, cuts and shows a second copy, so its word doesn't count ("")"""
    w = str(r.get("why") or "")
    return "" if w == "second" and not (isinstance(r.get("kept_files"), list) and r["kept_files"]) else w


QUARANTINE_NOT_SECOND = {
    "not-matched": "it may be your only copy: the storage check could not prove that Radarr/Sonarr keeps another one",
    "no-title": "it may be your only copy: no Radarr/Sonarr title has its folder",
    "": "it may be your only copy: the last storage check didn't look for another one. Press Check again on Storage first"}


def quarantine_second(c, per, pm):
    """is a file of the storage check a second copy, by that check and again by what Radarr/Sonarr and the disk say now
    (per: quarantine_references' reads) -> (the kept files, "") or ([], why not)"""
    if c.get("why") != "second":
        return [], QUARANTINE_NOT_SECOND.get(c.get("why"), QUARANTINE_NOT_SECOND[""])
    p = os.path.normpath(c["path"])
    try:
        st = os.lstat(p)
    except OSError:
        return [], "not there any more"
    tracked, lib_stat = {}, {}
    for n, d in per.items():
        for it, f in d["files"]:
            top = _map_path(str(it.get("path") or "").rstrip("/"), pm) if isinstance(it, dict) and it.get("path") else None
            if not top or not _path_under(p, os.path.normpath(top)):
                continue
            ap = _arr_file_path(it, f)
            lp = _map_path(ap, pm) if ap else None
            if not lp:
                continue
            lp = os.path.normpath(lp)
            try:
                k = os.lstat(lp)
            except OSError:
                continue
            if (k.st_mode & 0o170000) == 0o100000:
                tracked[lp], lib_stat[lp] = (n, it, f), k
    row = {"path": p}
    storage_untracked_why([row], {p: st}, per, tracked, lib_stat, pm)
    if row["why"] != "second":
        return [], "it may be your only copy: Radarr/Sonarr has no second copy of it on the disk now"
    return row["kept_files"], kept_refusal(p, row["kept_files"])


def quarantine_id(path):
    return hashlib.sha1(str(path).encode("utf-8", "surrogatepass")).hexdigest()[:16]


# Add to Radarr/Sonarr… for an untracked title folder of storage-audit. One POST /movie or /series with
# a fixed set of fields, searching nothing; refused on protected libraries, under the Usenet folders, for a folder no
# root folder of that library holds, and for a title (or a folder) the library already has. Undo: by hand, remove it
# in the arr without ticking "delete files".
_TITLE_SEASON_DIR_RX = re.compile(r"^(season ?\d+|specials|s\d{1,3}|extras|featurettes|subs)\Z", re.I)
ADD_TITLE_KEY_RX = {"radarr": re.compile(r"^tmdb:(\d{1,10})\Z"), "sonarr": re.compile(r"^tvdb:(\d{1,10})\Z")}
ADD_TITLE_MATCHES = 10
ADD_TITLE_UNDO = "remove it in Radarr/Sonarr (the title → Delete), and don't tick Delete files"


# "{Series} Season 4", "{Series} Specials": a season's folder too, when {Series} is the parent folder's own name
_NAMED_SEASON_DIR_RX = re.compile(r"^(.*\S)[ ._-]+(?:season[ ._-]?\d+|specials)\Z", re.I)


def season_dir(name, parent):
    """is a folder of this name, inside the folder parent, a season's: "Season 4", "Specials", or "Show Season 4" in
    "Show (2001)" (never "Open Season 2006" in "Movies")"""
    if _TITLE_SEASON_DIR_RX.match(name):
        return True
    m = _NAMED_SEASON_DIR_RX.match(name)
    bare = lambda x: _name_key(re.sub(r"[\[({][^\])}]*[\])}]", "", str(x)))  # noqa: E731
    return bool(m and bare(m.group(1)) and bare(m.group(1)) == bare(parent))


def title_folder(path):
    """the folder a file belongs to as a title: /tv/Show/Season 1/x.mkv -> /tv/Show (the page's title_folder)"""
    d = os.path.dirname(str(path).rstrip("/"))
    while os.path.dirname(d) not in ("", "/") and season_dir(os.path.basename(d), os.path.basename(os.path.dirname(d))):
        d = os.path.dirname(d)
    return d


def add_title_candidates(model):
    """{id: {"folder", "instances", "files", "gb"}}: the title folders of storage-audit's untracked files (id: sha1 of
    the folder, 16 hex). Quarantined files are not offered."""
    out = {}
    inq = lambda p: bool(set(QUARANTINE_DIRS) & set(str(p).split("/")))     # noqa: E731
    st = read_json_quiet(state_path(model, "storage-audit.json")) or {}
    fs = st.get("fs") if isinstance(st.get("fs"), dict) else {}
    for r in fs.get("untracked") or [] if isinstance(fs.get("untracked"), list) else []:
        if not (isinstance(r, dict) and isinstance(r.get("path"), str) and r["path"].startswith("/")) or inq(r["path"]):
            continue
        folder = title_folder(r["path"])
        c = out.setdefault(quarantine_id(folder), {"folder": folder, "instances": [], "files": 0, "gb": 0.0})
        c["files"] += 1
        c["gb"] = round(c["gb"] + (r.get("gb") if isinstance(r.get("gb"), (int, float)) else 0), 2)
        for n in r.get("instances") or [] if isinstance(r.get("instances"), list) else []:
            if isinstance(n, str) and n not in c["instances"]:
                c["instances"].append(n)
    return out


def _add_title_term(name):
    """a folder's name -> (lookup term, year or None): an id in the name ({tmdb-603}, [tvdbid-81189]) is looked up
    as tmdb:603 / tvdb:81189; otherwise the name without its year and bracketed tags"""
    m = re.search(r"[\[{](tmdb|tvdb|imdb)(?:id)?[-=](tt\d{1,10}|\d{1,10})[\]}]", name, re.I)
    ym = re.search(r"\((\d{4})\)", name)
    year = int(ym.group(1)) if ym else None
    if m:
        return f"{m.group(1).lower()}:{m.group(2)}", year
    t = re.sub(r"[\[{][^\]}]*[\]}]", " ", name)
    t = re.sub(r"\(\d{4}\)", " ", t)
    return re.sub(r"\s+", " ", t.replace(".", " ").replace("_", " ")).strip()[:200], year


def act_add_title(model, args, jpath, out):
    """Add to Radarr/Sonarr… for one untracked title folder of the last storage-audit. --preview reads only: the
    folder, the root folder it is under, the arr's own lookup of its name, the quality profiles. Without it: the
    owner's pick (--key tmdb:N / tvdb:N, --profile, --monitored) is looked up again and added with search off."""
    n = args.instance
    cfg = model.inst(n) if n else None
    if not cfg:
        die(f"{n}: not a library in the config")
    app = cfg.get("app")
    if app not in ADD_TITLE_PATH:
        die(f"{n}: only a Radarr or Sonarr library takes a title from here")
    if cfg.get("mode") == "protect":
        die(f"{n} is protected: add the title in Radarr/Sonarr itself")
    tgt = str(getattr(args, "target", None) or "")
    if not QUARANTINE_ID_RX.match(tgt):
        die("--target: the id of an untracked folder from the last storage-audit")
    c = add_title_candidates(model).get(tgt)
    if not c:
        die("that folder is not in the last storage-audit's untracked files (run storage-audit again)")
    if n not in c["instances"]:
        die(f"that folder is not under one of {n}'s root folders")
    local = os.path.normpath(c["folder"])
    forbid = _sab_forbid(model)
    if usenet_forbidden(local, forbid) or usenet_forbidden(os.path.realpath(local), forbid):
        die("that folder is inside the Usenet download folders: never added from here")
    if not os.path.isdir(local) or os.path.islink(local):
        die("that folder is not there any more (or is a link)")
    conf = _storage_conf(model)
    if not conf:
        die("no storage.path_map in the config, so the folder can't be matched to a root folder")
    found = connect(model, only=[n])
    if n not in found:
        die(f"{n} could not be read")
    cli, ver = found[n][0], str(found[n][2] if len(found[n]) > 2 else "")
    if app == "sonarr" and ver.split(".")[0] == "3":
        die("Sonarr 3 needs a language profile for a new series: add it in Sonarr")
    cli.safe_actions = True
    cli.retry_waits = []
    root = arr_folder = None
    for r in cli.get("/rootfolder") or []:
        rp = str((r or {}).get("path") or "").rstrip("/") if isinstance(r, dict) else ""
        lr = _map_path(rp, conf["path_map"]) if rp else None
        if not lr:
            continue
        lr = os.path.normpath(lr)
        if local.startswith(lr.rstrip("/") + "/"):
            if root is None or len(rp) > len(root):
                root, arr_folder = rp, rp + "/" + os.path.relpath(local, lr).replace(os.sep, "/")
    if not root:
        die(f"that folder is not inside any of {n}'s root folders")
    # 1.2.6: never a folder in a Recycle Bin: that app empties it by itself. This app's bin now, the others' by the check
    fs_ = (read_json_quiet(state_path(model, "storage-audit.json")) or {}).get("fs")
    fs_ = fs_.get("recycle_bins") if isinstance(fs_, dict) and isinstance(fs_.get("recycle_bins"), dict) else {}
    bins = [str(b.get("path") or "") for b in fs_.values() if isinstance(b, dict)]
    bins.append(str((cli.get("/config/mediamanagement") or {}).get("recycleBin") or ""))
    for b in {_map_path(x.rstrip("/"), conf["path_map"]) for x in bins if x.strip("/ ")} - {None}:
        if any(_path_under(x, y) for x in (local, os.path.realpath(local)) for y in (os.path.normpath(b), os.path.realpath(b))):
            die("that folder is in a Recycle Bin, which its app empties by itself: move it out first, if you want to keep it")
    if usenet_forbidden(arr_folder) or ".." in arr_folder.split("/"):
        die("that folder is inside the Usenet download folders: never added from here")
    idk = ADD_TITLE_IDK[app]
    have = [x for x in cli.get(ADD_TITLE_PATH[app]) or [] if isinstance(x, dict)]
    norm = lambda p: str(p or "").rstrip("/").lower()          # noqa: E731
    af = norm(arr_folder)
    for x in have:
        xp = norm(x.get("path"))
        if xp and (xp == af or af.startswith(xp + "/") or xp.startswith(af + "/")):
            die(f"{n} already has {x.get('title')} in that folder")
    have_ids = {x.get(idk) for x in have}
    name = os.path.basename(local)
    kind = "movie" if app == "radarr" else "series"
    profiles = [{"id": p.get("id"), "name": str(p.get("name") or "")[:100]} for p in cli.get("/qualityprofile") or []
                if isinstance(p, dict) and _plain_int(p.get("id"))]

    def row(x):
        return {"key": f"{idk[:4]}:{x.get(idk)}", "title": str(x.get("title") or "")[:200],
                "year": x.get("year") if _plain_int(x.get("year")) else None,
                "in_library": x.get(idk) in have_ids, "overview": str(x.get("overview") or "")[:240]}

    if getattr(args, "preview", False):
        term, year = _add_title_term(name)
        found_ = [x for x in cli.get(f"/{kind}/lookup?" + urllib.parse.urlencode({"term": term})) or []
                  if isinstance(x, dict) and _plain_int(x.get(idk)) and x.get(idk) > 0]
        found_.sort(key=lambda x: 0 if year and x.get("year") == year else 1)        # the folder's year first
        return out(ok=True, preview={
            "folder": local, "arr_path": arr_folder, "root": root, "term": term, "files": c["files"], "gb": c["gb"],
            "matches": [row(x) for x in found_[:ADD_TITLE_MATCHES]], "profiles": profiles,
            "app": app, "undo": ADD_TITLE_UNDO})
    m = ADD_TITLE_KEY_RX[app].match(str(getattr(args, "key", None) or ""))
    if not m:
        die(f"--key: {idk[:4]}:<id>, one of the matches the confirm page listed")
    tid = int(m.group(1))
    if not _plain_int(getattr(args, "profile", None)) or args.profile not in {p["id"] for p in profiles}:
        die(f"--profile: one of {n}'s quality profiles")
    if getattr(args, "monitored", None) not in ("yes", "no"):
        die("--monitored: yes or no")
    if tid in have_ids:
        die(f"{n} already has that title")
    look = cli.get(f"/{kind}/lookup?" + urllib.parse.urlencode({"term": f"{idk[:4]}:{tid}"})) or []
    it = next((x for x in look if isinstance(x, dict) and x.get(idk) == tid), None)
    if not it or not isinstance(it.get("title"), str) or not it["title"]:
        die(f"{app.capitalize()}'s lookup does not know {idk[:4]}:{tid}")
    mon = args.monitored == "yes"
    body = {"title": it["title"][:300], idk: tid, "year": it.get("year") if _plain_int(it.get("year")) else 0,
            "qualityProfileId": args.profile, "rootFolderPath": root, "path": arr_folder, "monitored": mon}
    if isinstance(it.get("titleSlug"), str) and it["titleSlug"]:
        body["titleSlug"] = it["titleSlug"][:300]
    if app == "radarr":
        body.update(minimumAvailability="released", addOptions=dict(ADD_TITLE_OPTIONS["radarr"]))
    else:
        st = it.get("seriesType") if it.get("seriesType") in ("standard", "daily", "anime") else "standard"
        seasons = [{"seasonNumber": x["seasonNumber"], "monitored": mon and x["seasonNumber"] > 0}
                   for x in it.get("seasons") or [] if isinstance(x, dict) and _plain_int(x.get("seasonNumber"))]
        body.update(seasonFolder=True, seriesType=st, seasons=seasons[:300],
                    addOptions=dict(ADD_TITLE_OPTIONS["sonarr"], monitor="all" if mon else "none"))
    if not add_title_body_ok(app, body):
        die("Radarr/Sonarr's lookup gave something this button can't send: add it in Radarr/Sonarr")
    if not os.path.isdir(local):                       # checked again right before the send
        die("that folder is not there any more")
    label = f"{body['title']} ({body['year']})" if body["year"] else body["title"]
    cli.journal = _ActJournal(jpath, f"Add to {n}: {label}")
    cli.add_title = body
    try:
        res = cli.post(ADD_TITLE_PATH[app], body) or {}
    finally:
        cli.add_title = None
    new_id = res.get("id") if isinstance(res, dict) and _plain_int(res.get("id")) else None
    return out(ok=True, item=new_id, message=f"{n}: added {label} in {arr_folder}, "
               f"{'monitored' if mon else 'not monitored'}, nothing searched. Refresh it there to import the files. "
               "Undo: " + ADD_TITLE_UNDO)


def quarantine_references(model, clients, snap, per=None):
    """(every local path a torrent or an arr references, "") or (None, why): fails closed when an arr or the torrent
    clients can't be read in full, or a path can't be mapped here. per (a dict): filled with what each arr answered,
    {library: {"app", "items", "files"}}"""
    refs = set()
    conf = _storage_conf(model)
    if not conf:
        return None, "no storage.path_map, so Radarr and Sonarr's files can't be checked"
    for n, ic in sorted((model.c.get("instances") or {}).items()):
        if ic.get("app") not in ("radarr", "sonarr"):
            continue
        if n not in clients:
            return None, f"{n} could not be read, so a file it uses can't be ruled out"
    for n, (cli, app, ver) in sorted(clients.items()):
        try:
            items, files, _, _, _ = storage_read(cli, app)
        except Exception as e:
            return None, f"{n} could not be read ({redact(str(e))[:60]})"
        if per is not None:
            per[n] = {"app": app, "items": items, "files": files}
        for it, f in files:
            ap = _arr_file_path(it, f)
            lp = _map_path(ap, conf["path_map"]) if ap else None
            if not lp:
                return None, (f"{n} has a file whose path " + ("isn't given" if not ap else "is outside "
                              "storage.path_map") + ", so a file it uses can't be ruled out")
            refs.add(os.path.normpath(lp))
            refs.add(os.path.realpath(lp))
    if snap.get("configured"):
        if not snap.get("ok"):
            return None, f"{snap.get('label') or 'the torrent client'} not readable, so a torrent using it can't be " \
                         "ruled out"
        pms = snap.get("path_maps") or {}
        for h, t in torrent_rows_all(snap):          # every client's copy of a torrent in several clients
            lp = _local_payload(t, pms.get(tid(t)))
            if not lp:
                return None, f"torrent {str(t.get('name') or h)[:60]} is outside the path_map, so it can't be ruled out"
            refs.add(os.path.normpath(lp))
            refs.add(os.path.realpath(lp))
            refs.update(os.path.normpath(lp) + x for x in UNFINISHED_EXTS)
        why = _deluge_references(snap, refs) or _transmission_references(snap, refs)
        if why:
            return None, why
    return refs, ""


def _deluge_references(snap, refs):
    """1.2.10 (H6-3): adds every file Deluge lists for its torrents to refs -> "" or why it can't be told"""
    paths, why, _which = _deluge_paths(snap, (snap.get("path_maps") or {}).get("deluge"))
    for name, p in paths:
        if not p:
            return f"Deluge's torrent {name} has a file with no path here, so a file it uses can't be ruled out"
        refs.update((os.path.normpath(p), os.path.realpath(p)))
    return why


def _transmission_references(snap, refs):
    """1.3.2: adds what Transmission's torrents are called in its folder for unfinished ones to refs -> "" or why it can't be told"""
    tr, why = _transmission_places(snap, (snap.get("path_maps") or {}).get("transmission"))
    if why or not tr["folder"]:
        return why
    if not tr["here"]:
        return (f"Transmission keeps the unfinished torrent {tr['unfinished']} in a folder outside the path_map, so it can't be "
                "ruled out") if tr["unfinished"] else ""
    for x in tr["names"]:
        refs.update((f"{tr['here']}/{x}", os.path.realpath(f"{tr['here']}/{x}")))
    return ""


def _move_no_replace(src, dst):
    """move one file on the same file system without ever replacing what is at dst: os.link (fails when dst exists,
    and across file systems: EXDEV) then os.unlink(src). Never a copy. Raises OSError; if the second step fails, the
    new link is taken away again so the file stays where it was."""
    report_only_gate("a quarantine move")
    os.link(src, dst, follow_symlinks=False)
    try:
        os.unlink(src)
    except OSError:
        try:
            os.unlink(dst)
        except OSError:
            pass
        raise


def quarantine_move(row, journal, batch):
    """one checked row -> moved (True) or why not. A link + unlink on the same file system (_move_no_replace): never
    a copy, never over something already at dst"""
    report_only_gate("a quarantine move")
    src, dst = row["src"], row["dst"]
    if os.path.lexists(dst):
        return "something is already at its place in the quarantine"
    if "kept_files" in row:              # a second copy: what it is a copy of, looked at once more right before the move
        why = kept_refusal(src, row["kept_files"])
        if why:
            return why
    try:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
    except OSError as e:
        return f"not moved ({e.strerror or type(e).__name__})"
    summ = {"batch": batch, "src": src, "dst": dst, "size": row["size"], "mtime": row["mtime"]}
    if "kept_files" in row:
        summ["kept_files"] = row["kept_files"]               # Empty expired… looks at them again before its delete
    journal.write("quarantine", "MOVE", "rename", None, phase="attempt", quarantine=summ)
    try:
        _move_no_replace(src, dst)
    except OSError as e:
        journal.write("quarantine", "MOVE", "rename", None, phase="error", error=type(e).__name__, quarantine=summ)
        return f"not moved ({e.strerror or type(e).__name__})"
    journal.write("quarantine", "MOVE", "rename", None, phase="ok", quarantine=summ)
    return True


def _quarantine_undo(model, jpath, b, preview, out, batch, roots, forbid):
    rows_j = journal_rows(os.path.dirname(jpath), "quarantine", interrupted=True)
    rows_j = [(e, q) for e, q in rows_j if e.get("phase") == "ok" or (not q.get("undo_of") and quarantine_moved(q))]
    done = [q for _, q in rows_j if q.get("batch") == b and not q.get("undo_of")]
    if not done:
        die("no quarantine move with that id in the journals: nothing to undo")
    back = {str(q.get("src") or "") for _, q in rows_j if q.get("undo_of") == b}    # moved back already
    done = [q for q in done if str(q.get("dst") or "") not in back]
    if not done:
        die("that quarantine was undone already")
    rows = []                          # a part-done undo (a file was in the way) can be pressed again for the rest
    for q in done[:QUARANTINE_HARD_MAX]:
        src, dst = str(q.get("src") or ""), str(q.get("dst") or "")
        row = {"src": dst, "dst": src, "size": q.get("size"), "mtime": q.get("mtime"), "ok": False, "why": ""}
        rr = [os.path.realpath(r) for r in roots]
        # the real path is checked against the Usenet folders' real paths too (a symlinked download folder)
        fr = list(forbid) + [os.path.realpath(x) for x in forbid]
        if not src.startswith("/") or usenet_forbidden(src, forbid) or usenet_forbidden(os.path.realpath(
                os.path.dirname(src)), fr) or not any(_path_under(os.path.realpath(os.path.dirname(src)), r)
                                                          for r in rr):
            row["why"] = "its old place is outside the media roots now: not moved back"
        elif os.path.lexists(src):
            row["why"] = "a file is at its old place again: not moved back over it"
        elif os.path.islink(dst) or not os.path.isfile(dst):
            row["why"] = "not in the quarantine any more"
        elif not any(_in_quarantine_dir(os.path.realpath(dst), r) for r in rr):
            row["why"] = "not in a quarantine folder"
        else:
            row["ok"] = True
        rows.append(row)
    if preview:
        return out(ok=True, preview={"do": "quarantine-undo", "rows": rows, "batch": b})
    report_only_gate("a quarantine move back")
    j = _ActJournal(jpath, f"Quarantine undo {b}: {plural_n(sum(r['ok'] for r in rows), 'file')}")
    moved, failed = 0, [f"{os.path.basename(r['dst'])}: {r['why']}" for r in rows if not r["ok"]]   # 1.2.10: said too
    for r in [x for x in rows if x["ok"]]:
        if os.path.lexists(r["dst"]):
            failed.append(f"{os.path.basename(r['dst'])}: a file is at its old place again")
            continue
        summ = {"batch": batch, "undo_of": b, "src": r["src"], "dst": r["dst"], "size": r["size"], "mtime": r["mtime"]}
        try:
            os.makedirs(os.path.dirname(r["dst"]), exist_ok=True)
        except OSError as e:
            failed.append(f"{os.path.basename(r['dst'])}: {e.strerror or type(e).__name__}")
            continue
        j.write("quarantine", "MOVE", "rename", None, phase="attempt", quarantine=summ)
        try:
            _move_no_replace(r["src"], r["dst"])
        except OSError as e:
            j.write("quarantine", "MOVE", "rename", None, phase="error", error=type(e).__name__, quarantine=summ)
            failed.append(f"{os.path.basename(r['dst'])}: {e.strerror or type(e).__name__}")
            continue
        j.write("quarantine", "MOVE", "rename", None, phase="ok", quarantine=summ)
        moved += 1
    return out(ok=moved > 0, message=(f"Moved {plural_n(moved, 'file')} back from the quarantine" if moved else
                                      "Nothing was moved back from the quarantine") +
               (f"; not moved: {'; '.join(failed[:3])}" + (f"; and {len(failed) - 3} more" if len(failed) > 3 else "")
                if failed else ""))


# subtitle files that belong to a video beside it (Movie.srt, Movie.en.srt, Movie.en.forced.srt): a quarantined video
# takes them along, so no subtitle is left behind without its video (Bazarr writes them next to the file)
QUARANTINE_SIDECAR_EXT = (".srt", ".ass", ".ssa", ".sub", ".idx", ".vtt", ".sup", ".smi")
QUARANTINE_SIDECARS_MAX = 30            # per video
QUARANTINE_SUB_ID = 10                  # 1.2.8: characters of quarantine_id for each subtitle a confirm says goes along
QUARANTINE_SUBS_MAX = 500               # and how many of them one confirm takes: its form stays small
QUARANTINE_SUBS_RX = re.compile(r"s(?:[0-9a-f]{%d}){0,%d}\Z" % (QUARANTINE_SUB_ID, QUARANTINE_SUBS_MAX))
QUARANTINE_NO_WORD = ("that confirm page doesn't say which subtitles go along (it is from before an update): nothing was moved. "
                      "Reload the page it came from and press the button again")
QUARANTINE_SUB_UNSAID = "the confirm page didn't say it goes along"


def quarantine_sidecars(src):
    """the subtitle sidecars of one video file: regular files in its folder named the video's name (without its
    extension), then nothing or "." and more, with a subtitle extension. Symlinks are left out (the mover refuses
    them anyway). [] for a file that isn't a video, a folder that can't be read, or when another video there has the same
    name but for its extension (1.2.8, H1-3): the subtitles may be that one's."""
    if not str(src).lower().endswith(STORAGE_VIDEO_EXT):
        return []
    d, me = os.path.dirname(src), os.path.basename(src)
    base = os.path.splitext(me)[0]
    try:
        names = sorted(os.listdir(d))
    except OSError:
        return []
    if any(x != me and x.lower().endswith(STORAGE_VIDEO_EXT) and os.path.splitext(x)[0] == base for x in names):
        return []
    # another video here whose longer name starts with this one's: the subtitles named after it are its own
    longer = [os.path.splitext(x)[0] for x in names if x.lower().endswith(STORAGE_VIDEO_EXT) and x.startswith(base + ".")
              and x != me]
    out = []
    for nm in names:
        if nm == me or not nm.lower().endswith(QUARANTINE_SIDECAR_EXT):
            continue
        stem = os.path.splitext(nm)[0]
        if stem != base and not stem.startswith(base + "."):
            continue
        if any(len(b) > len(base) and (stem == b or stem.startswith(b + ".")) for b in longer):
            continue
        p = os.path.join(d, nm)
        if os.path.islink(p) or not os.path.isfile(p):
            continue
        out.append(p)
        if len(out) >= QUARANTINE_SIDECARS_MAX:
            break
    return out


def quarantine_with_sidecars(rows, roots, refs, day, forbid=(), said=None):
    """each video row that may move, followed by its subtitle sidecars (quarantine_sidecars), each checked by
    quarantine_row like any file (a sidecar an arr or a torrent still uses stays). A sidecar already in the list is
    not added twice; a video that may not move takes none along. said (1.2.8): act --subs, the subtitles the confirm page said
    go along ("s", then each one's "sub"): any other stays. None: no page was shown (the preview, the command line)"""
    seen = {r.get("src") for r in rows}
    out, n = [], 0
    ids = None if said is None else {said[i:i + QUARANTINE_SUB_ID] for i in range(1, len(said), QUARANTINE_SUB_ID)}
    for r in rows:
        out.append(r)
        if not r.get("ok"):
            continue
        for p in quarantine_sidecars(r["src"]):
            sr = dict(quarantine_row(p, roots, refs, day, forbid), source=r.get("source"), sidecar_of=r["src"])
            if "kept_files" in r:
                sr["kept_files"] = r["kept_files"]           # it goes for good only as its video does
            if sr.get("src") in seen:
                continue
            seen.add(sr.get("src"))
            sr["sub"] = quarantine_id(p)[:QUARANTINE_SUB_ID]
            n += bool(sr.get("ok"))
            if sr.get("ok") and ids is not None and sr["sub"] not in ids:
                sr.update(ok=False, why=QUARANTINE_SUB_UNSAID)
            elif sr.get("ok") and n > QUARANTINE_SUBS_MAX:
                sr.update(ok=False, why=f"one press takes at most {QUARANTINE_SUBS_MAX} subtitles")
            out.append(sr)
    return out


def act_quarantine(model, args, jpath, out, clients=None, snap=None, day=None):
    """Quarantine (move untracked/orphaned files into the quarantine folder) or its Undo. --preview reads only"""
    do = args.do
    if do == "quarantine-expire":
        if getattr(args, "preview", False):
            return act_quarantine_expire(model, args, jpath, out)
        with delete_lock(model):                       # else a Replace could take the kept copy after it was looked for
            return act_quarantine_expire(model, args, jpath, out)
    preview = bool(getattr(args, "preview", False))
    conf = quarantine_conf(model)
    if not conf["enabled"]:
        die("quarantine is off (quarantine.enabled in the config): nothing was moved")
    if not conf["roots"]:
        die("no media roots: set quarantine.roots (or storage.path_map): nothing was moved")
    forbid = usenet_client_dirs(model.c)
    raw = str(getattr(args, "target", None) or "")
    batch = f"qr{now():%Y%m%d%H%M%S}{os.urandom(2).hex()}"
    if do == "quarantine-undo":
        if not QUARANTINE_BATCH_RX.match(raw):
            die("--target: the id of a quarantine move (qr…)")
        return _quarantine_undo(model, jpath, raw, preview, out, batch, conf["roots"], forbid)
    if not preview and not getattr(args, "understood", False):
        die("tick \"I understand these files leave the library folders\" first: nothing was moved")
    said = getattr(args, "subs", None)
    if said is not None and (preview or not QUARANTINE_SUBS_RX.match(str(said))):
        die("--subs: s, then the subtitles the confirm page listed, with a Quarantine press: nothing was moved")
    ids = [x.strip() for x in raw.split(",") if x.strip()]
    if not ids or len(set(ids)) != len(ids) or not all(QUARANTINE_ID_RX.match(x) for x in ids):
        die("--target: the ids of files from the last storage-audit or torrent-audit")
    if len(ids) > conf["max_per_confirm"]:
        die(f"--target: {len(ids)} files, more than one confirm takes (quarantine.max_per_confirm "
            f"{conf['max_per_confirm']})")
    cands = quarantine_candidates(model)
    missing = [x for x in ids if x not in cands]
    if missing:
        die(f"{plural_n(len(missing), 'file')} not in the last storage-audit or torrent-audit: look at the page again")
    if clients is None:
        clients = connect(model)
    if snap is None:
        snap = qbit_snapshot(model, clients)
    per = {}
    refs, why = quarantine_references(model, clients, snap, per)
    if refs is None:
        die(f"{why}: nothing was moved")
    day = day or f"{now():%Y%m%d}"
    rows, doubt = [], _orphan_doubt(snap) if any(cands[x]["source"] == "torrent-audit" for x in ids) else ""
    for x in ids:
        r = dict(quarantine_row(cands[x]["path"], conf["roots"], refs, day, forbid), id=x, source=cands[x]["source"])
        if r["source"] == "storage-audit":             # only a second copy leaves the library, and never on an old word
            r["kept_files"], why = quarantine_second(cands[x], per, _storage_conf(model)["path_map"])
            if r["ok"] and why:
                r.update(ok=False, why=why)
        elif r["ok"]:                                  # an orphan in a torrent folder: nothing looked for another copy
            r["no_kept"] = True
            if doubt:
                r.update(ok=False, why=doubt)
        rows.append(r)
    rows = quarantine_with_sidecars(rows, conf["roots"], refs, day, forbid, said)
    if preview:
        return out(ok=True, preview={"do": do, "rows": rows, "cap": conf["max_per_confirm"]})
    go = [r for r in rows if r["ok"]]
    if not go:
        die("none of them may be moved: " + "; ".join(f"{os.path.basename(r['src'])}: {r['why']}" for r in rows[:3]))
    j = _ActJournal(jpath, f"Quarantine: {plural_n(len(go), 'file')}")
    moved, failed, subs, done = 0, [], 0, set()
    for r in go:
        if r.get("sidecar_of") and r["sidecar_of"] not in done:
            continue                                   # its video stayed: so does its subtitle
        res = quarantine_move(r, j, batch)
        if res is True:
            moved += 1
            subs += bool(r.get("sidecar_of"))
            done.add(r["src"])
        else:
            failed.append(f"{os.path.basename(r['src'])}: {res}")
    return out(ok=True, batch=batch, message=f"Moved {plural_n(moved, 'file')} into the quarantine ({QUARANTINE_DIR}/"
               f"{day})" + (f", {plural_n(subs, 'subtitle')} among them" if subs else "") +
               f". Undo id: {batch}" + (f"; not moved: {'; '.join(failed[:3])}" if failed else "") +
               (f"; {len(rows) - len(go)} refused" if len(rows) > len(go) else ""))


# ---------------------------------------------------------------- quarantine browser and Empty expired…
# The page lists each <root>/.optimizearr-quarantine/<YYYYMMDD>/ folder (read-only), and
# Empty expired… PERMANENTLY deletes the files of folders older than quarantine.expire_days (30, at least 7). Off until
# quarantine.cleanup_enabled; a page button behind a danger confirm with a tick box (the service and this code both
# check it); at most quarantine.max_per_confirm files a confirm; every file re-checked right before its unlink;
# journaled (attempt, then ok / error) before each; never scheduled, never Run now or a webhook. No undo.
QUARANTINE_DAY_RX = re.compile(r"^\d{8}\Z")
QUARANTINE_LIST_MAX = 5000                 # files the browser lists (the folders' counts and sizes stay exact past it)
QUARANTINE_EXPIRE_UNDERSTOOD = "I understand these files are deleted for good: this can't be undone"


def quarantine_day(name):
    """a dated folder's name (YYYYMMDD) -> datetime.date, or None"""
    if not QUARANTINE_DAY_RX.match(str(name or "")):
        return None
    try:
        return datetime.date(int(name[:4]), int(name[4:6]), int(name[6:8]))
    except ValueError:
        return None


def quarantine_forbid(model_or_c):
    """the Usenet clients' local folders (sab and nzbget path_map): never walked, moved or deleted in"""
    return usenet_client_dirs(model_or_c.c if hasattr(model_or_c, "c") else (model_or_c or {}))


def quarantine_inventory(roots, forbid=(), today=None, expire_days=30, list_max=QUARANTINE_LIST_MAX, unread=None):
    """read-only: every dated quarantine folder under the media roots -> [{"root", "day", "date", "age_days",
    "expired", "files", "bytes", "linked" and "linked_bytes": those of them with another hardlink, "rows": [{"id", "path",
    "rel", "size", "mtime", "links"}], "listed_all"}], oldest first. unread: a list that gets each folder that couldn't be
    read, or not whole (1.2.6): a media root that isn't here, its quarantine, a dated folder or one inside it.
    Symlinked folders are not entered, symlinks are not listed, Usenet folders are never walked."""
    today = today or datetime.date.today()
    out, listed, shut = [], 0, {}

    def is_dir(p):
        """a folder that is here; one that can't be looked at is named"""
        try:
            return stat.S_ISDIR(os.lstat(p).st_mode)
        except OSError as e:
            if not not_there(e):
                shut[p] = True
            return False
    for x in sorted({os.path.realpath(x) for x in roots}):
        if not os.path.isdir(x):
            shut[x] = True
    for root, qname in [(r, d) for r in sorted({os.path.realpath(x) for x in roots}) for d in QUARANTINE_DIRS]:
        qd = os.path.join(root, qname)
        if usenet_forbidden(qd, forbid) or not is_dir(qd):
            continue
        try:
            days = sorted(os.listdir(qd))
        except OSError:
            shut[qd] = True
            continue
        for day in days:
            dd = os.path.join(qd, day)
            dt = quarantine_day(day)
            if dt is None or not is_dir(dd):
                continue
            age = (today - dt).days
            f = {"root": root, "dir": qname, "day": day, "date": dt.isoformat(), "age_days": age,
                 "expired": age > expire_days,
                 "files": 0, "bytes": 0, "linked": 0, "linked_bytes": 0, "rows": [], "listed_all": True}
            w = StorageWalker(10 ** 9, forbid)
            for p, st in w.files(dd):
                f["files"] += 1
                f["bytes"] += st.st_size
                if st.st_nlink > 1:                  # deleting it frees nothing
                    f["linked"], f["linked_bytes"] = f["linked"] + 1, f["linked_bytes"] + st.st_size
                if listed < list_max:
                    listed += 1
                    f["rows"].append({"id": quarantine_id(p), "path": p, "rel": os.path.relpath(p, dd),
                                      "size": st.st_size, "mtime": int(st.st_mtime), "links": st.st_nlink})
                else:
                    f["listed_all"] = False
            if w.unread:
                f["unread"] = len(w.unread)
                shut.update(w.unread)
            out.append(f)
    out.sort(key=lambda x: (x["day"], x["root"]))
    if unread is not None:
        unread += list(shut)
    return out


def quarantine_expire_refusal(path, roots, forbid=(), today=None, expire_days=30):
    """the delete's own checks for one file, run at the confirm page and again right before its unlink -> (day, lstat,
    "") or (None, None, why). Only a regular file (not a symlink, no symlink on its path) inside
    <a media root>/.optimizearr-quarantine/<YYYYMMDD>/, that dated folder older than expire_days; never in a Usenet or
    sab.path_map folder."""
    today = today or datetime.date.today()
    p = str(path or "")
    if not p.startswith("/"):
        return None, None, "not an absolute path"
    np_ = os.path.normpath(p)
    real = os.path.realpath(np_)
    if usenet_forbidden(np_, forbid) or usenet_forbidden(real, forbid) or \
            usenet_forbidden(real, [os.path.realpath(x) for x in forbid]):
        return None, None, "inside a Usenet download folder: never deleted"
    if os.path.islink(np_):
        return None, None, "a symlink: never deleted"
    if real != np_:
        return None, None, "a folder on its path is a symlink: never deleted"
    day = None
    for r, qname in [(r, d) for r in sorted({os.path.realpath(x) for x in roots}, key=len, reverse=True)
                     for d in QUARANTINE_DIRS]:
        qd = os.path.join(r, qname)
        if real == qd or not _path_under(real, qd):
            continue
        parts = os.path.relpath(real, qd).split(os.sep)
        if len(parts) >= 2 and ".." not in parts and quarantine_day(parts[0]):
            day = parts[0]
            break
    if day is None:
        return None, None, f"not inside a {QUARANTINE_DIR}/<date> folder of a media root: never deleted"
    try:
        st = os.lstat(np_)
    except OSError:
        return None, None, "not there any more"
    if (st.st_mode & 0o170000) != 0o100000:
        return None, None, "not a file (folders are never deleted)"
    age = (today - quarantine_day(day)).days
    if age <= expire_days:
        return None, None, f"in the quarantine {age} day(s): not past quarantine.expire_days ({expire_days}) yet"
    return day, st, ""


def _unlink_checked(path, st):
    """unlink one file through its folder opened without following a symlink, only while it is still the same file
    (device and inode) as checked a moment ago"""
    report_only_gate("a quarantine delete")
    parent, name = os.path.split(path)
    if os.unlink not in os.supports_dir_fd or os.lstat not in os.supports_dir_fd:
        cur = os.lstat(path)
        if (cur.st_dev, cur.st_ino) != (st.st_dev, st.st_ino) or (cur.st_mode & 0o170000) != 0o100000:
            raise OSError(errno.ESTALE, "the file changed since it was checked")
        os.unlink(path)
        return
    fd = os.open(parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0))
    try:
        cur = os.lstat(name, dir_fd=fd)
        if (cur.st_dev, cur.st_ino) != (st.st_dev, st.st_ino) or (cur.st_mode & 0o170000) != 0o100000:
            raise OSError(errno.ESTALE, "the file changed since it was checked")
        os.unlink(name, dir_fd=fd)
    finally:
        os.close(fd)


def _rmdir_empty_up_to(start, stop):
    """remove start and its parents while each is an empty folder (os.rmdir refuses one that isn't), up to and
    including stop (the dated quarantine folder), never above it and never a symlink"""
    d, stop = os.path.normpath(start), os.path.normpath(stop)
    while d == stop or _path_under(d, stop):
        if os.path.islink(d):
            return
        try:
            os.rmdir(d)
        except OSError:
            return
        if d == stop:
            return
        d = os.path.dirname(d)


QUARANTINE_NO_KEPT = "no kept copy of it is on record: it may be your only copy"


def quarantine_kept(jdir):
    """1.2.3: {a file's place in the quarantine: the journaled move that brought it there}, every journal read. Its
    "kept_files" are the library files it was a second copy of; a move without them never showed that there was one"""
    out = {}
    for e, q in sorted(journal_rows(jdir, "quarantine", days=10 ** 6, interrupted=True), key=lambda x: str(x[0].get("at") or "")):
        if not q.get("undo_of"):
            out[str(q.get("dst") or "")] = q
    return out


def quarantine_only_copy(path, st, moves, scan):
    """why a quarantined file (st: its lstat) may be the last copy, or "": the move on record is this very file's and
    every kept file it names is on the disk now, whole (kept_refusal), and not one the integrity scan (scan: its cache)
    found damaged. Not known is a no"""
    q = moves.get(path) or {}
    kept = q.get("kept_files")
    if not isinstance(kept, list) or not kept or not all(isinstance(k, str) for k in kept) or \
            (q.get("size"), q.get("mtime")) != (st.st_size, int(st.st_mtime)):
        return QUARANTINE_NO_KEPT
    bad = next((k for k in kept if integrity_failed(scan, k)), None)
    return kept_refusal(path, kept) or (f"the kept copy ({os.path.basename(bad)}) failed the last integrity scan: this may be "
                                        "your only good copy" if bad else "")


def quarantine_stays(rows, jdir):
    """the rows of expired files, one after the other as they are asked for, each saying why Empty expired… would leave it
    ("stays"), or nothing"""
    moves = quarantine_kept(jdir) if rows else {}
    scan = read_json_quiet(os.path.join(os.path.dirname(jdir), INTEGRITY_CACHE)) if rows else None
    for r in rows:
        try:
            r["stays"] = quarantine_only_copy(r["path"], os.lstat(r["path"]), moves, scan)
        except OSError:
            r["stays"] = "not there any more"
        yield r


def quarantine_mark_kept(folders, jdir):
    """for the page: each listed file of an expired folder says why Empty expired… would leave it ("stays"), or nothing"""
    collections.deque(quarantine_stays([r for f in folders if f.get("expired") for r in f["rows"]], jdir), 0)
    return folders


def quarantine_for_page(folders, jdir=None, cap=0):
    """1.2.11 (117): cut quarantine_inventory's folders (every file listed, oldest day first) to the QUARANTINE_LIST_MAX files a
    page shows -> what it must know of the expired files past those: {"go": the rows Empty expired… may take, "stay": how many it
    leaves, "stay_bytes", "unknown": how many weren't looked at}. With jdir (cleanup is on) the listed ones say "stays"
    too, and those past them are looked at, oldest first, only until one press (cap) is full"""
    rest = {"go": [], "stay": 0, "stay_bytes": 0, "unknown": 0}
    rows, list_max, seen, ready = [r for f in folders if f["expired"] for r in f["rows"]], QUARANTINE_LIST_MAX, 0, 0
    for r in quarantine_stays(rows, jdir) if jdir else ():
        seen += 1
        ready += not r["stays"]
        if seen > list_max and r["stays"]:
            rest["stay"], rest["stay_bytes"] = rest["stay"] + 1, rest["stay_bytes"] + r["size"]
        elif seen > list_max:
            rest["go"].append(r)
        if seen >= list_max and ready >= cap:
            break
    rest["unknown"] = len(rows) - seen if jdir else 0
    for f in folders:
        if len(f["rows"]) > list_max:
            f["rows"], f["listed_all"] = f["rows"][:list_max], False
        list_max -= len(f["rows"])
    return rest


def act_quarantine_expire(model, args, jpath, out, today=None):
    """Empty expired…: permanently delete quarantined files whose dated folder is past quarantine.expire_days.
    --preview reads only (each file with its age and what happens); without it, needs --understood."""
    preview = bool(getattr(args, "preview", False))
    conf = quarantine_conf(model)
    if not conf["cleanup_enabled"]:
        die("Empty expired is off (quarantine.cleanup_enabled in the config): nothing was deleted")
    if not conf["roots"]:
        die("no media roots: set quarantine.roots (or storage.path_map): nothing was deleted")
    if not preview and not getattr(args, "understood", False):
        die(f"tick \"{QUARANTINE_EXPIRE_UNDERSTOOD}\" first: nothing was deleted")
    raw = str(getattr(args, "target", None) or "")
    ids = [x.strip() for x in raw.split(",") if x.strip()]
    if not ids or len(set(ids)) != len(ids) or not all(QUARANTINE_ID_RX.match(x) for x in ids):
        die("--target: the ids of expired files in the quarantine, from the Storage page")
    if len(ids) > conf["max_per_confirm"]:
        die(f"--target: {len(ids)} files, more than one confirm takes (quarantine.max_per_confirm "
            f"{conf['max_per_confirm']})")
    forbid, exp = quarantine_forbid(model), conf["expire_days"]
    found = {}
    for fo in quarantine_inventory(conf["roots"], forbid, today, exp, list_max=10 ** 9):
        if fo["expired"]:
            for r in fo["rows"]:
                found.setdefault(r["id"], dict(r, day=fo["day"], age_days=fo["age_days"]))
    missing = [x for x in ids if x not in found]
    if missing:
        die(f"{plural_n(len(missing), 'file')} not an expired file in the quarantine now: look at the page again")
    rows, moves = [], quarantine_kept(os.path.dirname(jpath))
    scan = read_json_quiet(state_path(model, INTEGRITY_CACHE))
    for x in ids:
        day, st, why = quarantine_expire_refusal(found[x]["path"], conf["roots"], forbid, today, exp)
        why = why or quarantine_only_copy(found[x]["path"], st, moves, scan)
        rows.append({"id": x, "path": found[x]["path"], "day": found[x]["day"], "age_days": found[x]["age_days"],
                     "size": st.st_size if st else found[x]["size"], "links": st.st_nlink if st else None,
                     "ok": not why, "why": why})
    if preview:
        return out(ok=True, preview={"do": "quarantine-expire", "rows": rows, "cap": conf["max_per_confirm"],
                                     "expire_days": exp})
    if not any(r["ok"] for r in rows):
        die("none of them may be deleted: " + "; ".join(f"{os.path.basename(r['path'])}: {r['why']}" for r in rows[:3]))
    batch = f"qx{now():%Y%m%d%H%M%S}{os.urandom(2).hex()}"
    report_only_gate("a quarantine delete")
    j = _ActJournal(jpath, f"Quarantine: emptied {plural_n(sum(r['ok'] for r in rows), 'expired file')}")
    qroots = sorted({os.path.realpath(x) for x in conf["roots"]}, key=len, reverse=True)
    deleted, freed, failed, refused = 0, 0, [], 0
    for r in rows:
        if not r["ok"]:
            refused += 1
            continue
        day, st, why = quarantine_expire_refusal(r["path"], conf["roots"], forbid, today, exp)  # again, right before
        why = why or quarantine_only_copy(r["path"], st, moves, scan)
        if why:
            failed.append(f"{os.path.basename(r['path'])}: {why}")
            continue
        summ = {"batch": batch, "path": r["path"], "day": day, "size": st.st_size, "mtime": int(st.st_mtime)}
        j.write("quarantine", "DELETE", "unlink", None, phase="attempt", quarantine_delete=summ)
        try:
            _unlink_checked(r["path"], st)
        except OSError as e:
            j.write("quarantine", "DELETE", "unlink", None, phase="error", error=type(e).__name__,
                    quarantine_delete=summ)
            failed.append(f"{os.path.basename(r['path'])}: {e.strerror or type(e).__name__}")
            continue
        j.write("quarantine", "DELETE", "unlink", None, phase="ok", quarantine_delete=summ)
        deleted += 1
        freed += st.st_size if st.st_nlink <= 1 else 0
        root = next((rt for rt in qroots if _in_quarantine_dir(r["path"], rt)), None)
        if root:
            _rmdir_empty_up_to(os.path.dirname(r["path"]), os.path.join(root, _in_quarantine_dir(r["path"], root), day))
    return out(ok=True, batch=batch, message=f"Deleted {plural_n(deleted, 'expired file')} from the quarantine for "
               f"good ({freed / 1e9:.1f} GB freed)" + (f"; not deleted: {'; '.join(failed[:3])}" if failed else "") +
               (f"; {refused} refused" if refused else ""))


# ================================================================= integrity-scan (ffprobe, read-only; Checkrr's idea)
# The one allowed exception to "standard library only": ffprobe, an external binary, run as a
# subprocess with a timeout on library files the arrs list. Results are cached by path, size and mtime, so a file is
# probed once. Read-only: a failure goes to To fix ("Files that won't play") with the usual Replace file… (delete the file,
# then search) button. Off until service.jobs.integrity-scan.enabled; Run now may run it.
INTEGRITY_DEFAULTS = {"files_per_run": 200, "timeout": 60, "count_packets_every": 0, "max_minutes": None,
                      # decode this many seconds at the start and at the end of each file with ffmpeg (0 = off):
                      # the end catches a copy cut short by an interrupted move or download
                      "decode_seconds": 0,
                      # 1.3.0 (M2-3): once every file was checked, read this many of the files read longest ago again, a run (0 = off)
                      "recheck_per_run": 0,
                      # also probe Lidarr's track files (read-only; Lidarr found by discovery, as queue-clean finds it)
                      "lidarr": False,
                      # Replace corrupt file… on To fix: delete one failing file through the arr and search for it
                      # (a danger confirm, one file a confirm). Off until the owner turns it on
                      "replace_corrupt": False}
# stderr lines that say nothing about a broken file (Dolby Vision and HDR side data, subtitle streams ffmpeg can't
# size, chapter quirks): never a failure on their own. Matched case-insensitively against each line.
INTEGRITY_HARMLESS = (r"dovi|dolby vision|side data|rpu", r"could not find codec parameters for stream \d+ \(subtitle",
                      r"referenced qt chapter track not found", r"timescale not set", r"last message repeated",
                      r"invalid frame dimensions 0x0", r"unknown (?:cuvid|hwaccel)", r"estimating duration from bitrate",
                      r"no accelerated colorspace conversion", r"stream #\d+:\d+.*hdmv_pgs_subtitle")
_INTEGRITY_HARMLESS_RX = re.compile("|".join(f"(?:{x})" for x in INTEGRITY_HARMLESS), re.I)
IMAGE_SUB_CODECS = ("hdmv_pgs_subtitle", "dvd_subtitle", "dvb_subtitle", "xsub")
# only these kinds are "fails to decode" (To fix, with Delete the file): a timeout or an ffprobe that could not open the
# file says nothing certain about the file, so it shows as "couldn't check", is not cached, and is tried again
INTEGRITY_FAIL_KINDS = ("zero_duration", "decode_errors")


def integrity_failed(cache, path):
    """1.2.6: did the last integrity scan find this very file (path: here on the disk) failing to play, and is it unchanged
    since (size and time)? cache: INTEGRITY_CACHE as read. A "couldn't check", a file not scanned or no scan is a no"""
    for p in dict.fromkeys((os.path.normpath(path), os.path.realpath(path))) if isinstance(cache, dict) else ():
        c = cache.get(p)
        if isinstance(c, dict) and not c.get("ok") and c.get("kind") in INTEGRITY_FAIL_KINDS:
            try:
                st = os.stat(p)
            except OSError:
                continue
            if c.get("key") == f"{st.st_size}:{int(st.st_mtime)}":
                return True
    return False


def integrity_not_scanned(cache, path):
    """1.2.10 (L4-3): this very file (path: here on the disk) has no answer from the integrity scan yet: not scanned, changed
    since, or it couldn't be checked"""
    for p in dict.fromkeys((os.path.normpath(path), os.path.realpath(path))):
        c = cache.get(p) if isinstance(cache, dict) else None
        if isinstance(c, dict) and (c.get("ok") or c.get("kind") in INTEGRITY_FAIL_KINDS):
            try:
                st = os.stat(p)
            except OSError:
                continue
            if c.get("key") == f"{st.st_size}:{int(st.st_mtime)}":
                return False
    return True


INTEGRITY_SAVE_SECS = 60               # the cache is written this often while it probes, so a killed run keeps its work
INTEGRITY_JOB_SHARE = 0.8              # a run stops by itself at this share of the service's job timeout
INTEGRITY_CACHE = "integrity-scan-cache.json"
# 1.3.0: files that couldn't be checked, by path ("tries"), and when each library's files were all last looked at ("full")
INTEGRITY_STATE = "integrity-scan-state.json"
INTEGRITY_STEP = "integrity-scan-step.json"        # a run's own new results until it ends; a killed run's are taken in by the next
INTEGRITY_FULL_DAYS = 7                # in between, a file whose record in the app is unchanged isn't asked for on the disk
INTEGRITY_SAMPLES = 16                 # pieces of 64 KB in a file's fingerprint
INTEGRITY_NIGHT = 12 * 3600            # two tries this far apart are two nights
# ffprobe's answers that say the data isn't a video it can read; a refused, missing or failing disk answers otherwise
_INTEGRITY_WONT_OPEN_RX = re.compile(r"moov atom not found|invalid data found when processing input|ebml header parsing failed", re.I)


def integrity_conf_errors(c):
    q = c.get("integrity_scan")
    if q is None:
        return []
    if not isinstance(q, dict):
        return ['integrity_scan must be {"files_per_run": 200, "timeout": 60}']
    bad = sorted(k for k in q if not k.startswith("_") and k not in INTEGRITY_DEFAULTS)
    errs = [f"unknown integrity_scan key(s) {bad}"] if bad else []
    for k, lo, hi in (("files_per_run", 1, 100000), ("timeout", 5, 3600), ("count_packets_every", 0, 100000),
                      ("max_minutes", 1, 1440), ("decode_seconds", 0, 600), ("recheck_per_run", 0, 1000)):
        v = q.get(k)
        if v is not None and (isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi):
            errs.append(f"integrity_scan.{k} is a whole number from {lo} to {hi}")
    for k in ("lidarr", "replace_corrupt"):
        if k in q and not isinstance(q[k], bool):
            errs.append(f"integrity_scan.{k} must be true or false")
    return errs


def lidarr_files(cli):
    """[(artist, track file)] for integrity-scan: every Lidarr track file with its path. GETs only: /artist, then
    /trackfile per artist that has files (Lidarr's /trackfile needs an artistId)."""
    arts = cli.get("/artist") or []
    out = []
    for a in arts if isinstance(arts, list) else []:
        if not isinstance(a, dict) or not _plain_int(a.get("id")):
            continue
        st = a.get("statistics") if isinstance(a.get("statistics"), dict) else {}
        if st.get("trackFileCount", 1) == 0:
            continue                                # no files: one request per empty artist saved
        it = {"id": a["id"], "title": str(a.get("artistName") or "?")[:200], "path": a.get("path")}
        fs = cli.get(f"/trackfile?artistId={int(a['id'])}") or []
        for f in fs if isinstance(fs, list) else []:
            if isinstance(f, dict) and isinstance(f.get("path"), str) and f["path"]:
                out.append((it, {"id": f.get("id"), "path": f["path"], "size": f.get("size"),
                                 "dateAdded": f.get("dateAdded")}))
    return out


INTEGRITY_JOB_TIMEOUT_MIN = 120           # service.py's JOB_TIMEOUT_MIN["integrity-scan"]


def integrity_conf(model):
    q = model.c.get("integrity_scan") if isinstance(model.c.get("integrity_scan"), dict) else {}
    return dict(INTEGRITY_DEFAULTS, **{k: v for k, v in q.items() if not k.startswith("_") and v is not None})


def ffprobe_env():
    """the environment ffprobe runs with: PATH, the locale and the time zone only"""
    return {k: v for k, v in os.environ.items() if k in ("PATH", "LANG", "LC_ALL", "LC_CTYPE", "TZ", "HOME")}


def real_errors(err):
    """stderr lines left once the harmless ones (INTEGRITY_HARMLESS) are dropped"""
    return [x for x in (err or "").splitlines() if x.strip() and not _INTEGRITY_HARMLESS_RX.search(x)]


def stream_tracks(d):
    """the per-track facts import-check and To fix use, from ffprobe's -show_streams: each audio track's language and
    default flag, each subtitle's codec, language and flags (image_only for PGS/VobSub/DVB), and the Dolby Vision
    profile and enhancement layer. Compact: no titles, no paths."""
    out = {"audio": [], "subs": [], "dv": None}
    for s in (d.get("streams") or []) if isinstance(d, dict) else []:
        if not isinstance(s, dict):
            continue
        disp = s.get("disposition") if isinstance(s.get("disposition"), dict) else {}
        lang = str((s.get("tags") or {}).get("language") or "und")[:8] if isinstance(s.get("tags"), dict) else "und"
        kind = s.get("codec_type")
        if kind == "audio":
            a = {"lang": lang, "default": disp.get("default") == 1}
            # 1.1.3 (R-02): a commentary isn't the film's own audio in that language (only the yes is kept, no title)
            if disp.get("comment") == 1 or re.search(r"\bcommentar", str(
                    (s.get("tags") or {}).get("title") if isinstance(s.get("tags"), dict) else ""), re.I):
                a["comment"] = True
            out["audio"].append(a)
        elif kind == "subtitle":
            codec = str(s.get("codec_name") or "")[:40]
            out["subs"].append({"lang": lang, "codec": codec, "image_only": codec in IMAGE_SUB_CODECS,
                                "default": disp.get("default") == 1, "forced": disp.get("forced") == 1})
        elif kind == "video":
            for sd in s.get("side_data_list") or []:
                if isinstance(sd, dict) and sd.get("dv_profile") is not None:
                    out["dv"] = {"profile": sd.get("dv_profile"), "el": sd.get("el_present_flag") == 1,
                                 "bl_compat": sd.get("dv_bl_signal_compatibility_id")}
    return out


def default_audio_lang(tracks):
    """the language of the audio track flagged default (what a player picks), or None; never a commentary's"""
    for a in (tracks or {}).get("audio") or []:
        if a.get("default") and not a.get("comment"):
            return a.get("lang")
    return None


def ffmpeg_decode(exe, path, seconds, timeout, run=subprocess.run):
    """decode the first and the last `seconds` of a file (ffmpeg -t / -sseof, output thrown away) -> ("" | "timeout" |
    "probe_failed" | "decode_errors", first real error line)"""
    for where, pos in (("start", ["-t", str(seconds)]), ("end", ["-sseof", f"-{seconds}"])):
        args = [exe, "-nostdin", "-hide_banner", "-v", "error", "-protocol_whitelist", "file"] + \
            (pos if where == "end" else []) + ["-i", path] + (pos if where == "start" else []) + ["-f", "null", "-"]
        try:
            r = run(args, capture_output=True, text=True, errors="replace", timeout=timeout, env=ffprobe_env())
        except subprocess.TimeoutExpired:
            return "timeout", f"ffmpeg took longer than {timeout} s decoding the {where}"
        except OSError as e:
            return "probe_failed", f"ffmpeg could not run ({type(e).__name__})"
        bad = real_errors(r.stderr)
        if bad:
            return "decode_errors", f"the {where} fails to decode: {bad[0][:180]}"
        if r.returncode != 0:
            return "probe_failed", f"ffmpeg exit {r.returncode} at the {where}"
    return "", ""


def ffprobe_file(exe, path, timeout, count_packets=False, run=subprocess.run):
    """-> {"ok", "kind" ("" | "probe_failed" | "zero_duration" | "decode_errors" | "timeout"), "error", "duration",
    "tracks"}"""
    args = [exe, "-v", "error", "-protocol_whitelist", "file"] + (["-count_packets"] if count_packets else []) + \
        ["-show_entries", "format=duration", "-show_streams", "-of", "json", path]
    try:
        # a minimal environment: ffprobe parses untrusted media and never needs the API keys or the page token
        r = run(args, capture_output=True, text=True, errors="replace", timeout=timeout, env=ffprobe_env())
    except subprocess.TimeoutExpired:
        return {"ok": False, "kind": "timeout", "error": f"ffprobe took longer than {timeout} s", "duration": None}
    except OSError as e:
        return {"ok": False, "kind": "probe_failed", "error": f"ffprobe could not run ({type(e).__name__})",
                "duration": None}
    err = (r.stderr or "").strip()
    if r.returncode != 0:
        return {"ok": False, "kind": "probe_failed", "error": (err.splitlines() or [f"exit {r.returncode}"])[0][:200],
                "duration": None}
    try:
        d = json.loads(r.stdout or "{}")
        dur = float(((d.get("format") or {}).get("duration")) or 0)
    except (ValueError, TypeError, AttributeError):
        d, dur = {}, 0.0
    if not dur > 0:
        return {"ok": False, "kind": "zero_duration", "error": "no duration (zero or missing)", "duration": dur}
    tracks = stream_tracks(d)
    if count_packets:
        pk = [s.get("nb_read_packets") for s in d.get("streams") or [] if isinstance(s, dict)]
        if pk and all(str(x or "0") in ("0", "") for x in pk):
            return {"ok": False, "kind": "decode_errors", "error": "no packet could be read", "duration": dur,
                    "tracks": tracks}
    bad = real_errors(err)
    if bad:
        return {"ok": False, "kind": "decode_errors", "error": bad[0][:200], "duration": dur, "tracks": tracks}
    return {"ok": True, "kind": "", "error": "", "duration": dur, "tracks": tracks}


def integrity_samples(path, size):
    """1.3.0 (M2-3): a short fingerprint of a file: INTEGRITY_SAMPLES pieces of 64 KB, spread evenly over it. Samples only: damage
    between two of them isn't seen. None: the file can't be read"""
    piece, h = 1 << 16, hashlib.sha1(str(size).encode())
    try:
        with open(path, "rb") as fh:
            for i in range(INTEGRITY_SAMPLES):
                fh.seek(max(0, size - piece) * i // (INTEGRITY_SAMPLES - 1))
                h.update(fh.read(piece))
    except OSError:
        return None
    return h.hexdigest()[:20]


def integrity_again(old, res, key, samples, now_ts):
    """what the cache keeps of a file read a second time. Its first fingerprint stays: a file that reads as it did then again was a
    disk that stumbled. One that couldn't be read now keeps its old result, and waits for its next turn"""
    if not res["ok"] and res["kind"] not in INTEGRITY_FAIL_KINDS or samples is None:
        return dict(old, again=int(now_ts))
    out = {k: v for k, v in dict(old, **res).items() if k != "changed"}
    out.update(key=key, at=int(now_ts), fp=old.get("fp") or samples)
    if out["fp"] != samples:
        out["changed"] = old.get("changed") or int(now_ts)
    return out


def _integrity_arr_key(f):
    """the app's own record of a file (its number, size and the date it was added), or None when one is missing"""
    got = [f.get(k) for k in ("id", "size", "dateAdded")]
    return "|".join(map(str, got)) if all(got) else None


def _integrity_mounted(files, pm):
    """is there something in every folder of the map that these files are in? An empty or missing one may not be mounted"""
    for d in {pm[k] for k in pm if any(_map_path(p, {k: pm[k]}) for p in files)}:
        try:
            with os.scandir(d) as it:
                if next(it, None) is None:
                    return False
        except OSError:
            return False
    return True


def _integrity_try(old, key, res, path, now_ts):
    """the record of a file that couldn't be checked: how often it was tried, and on how many nights in a row (nights) this app
    could read it from the disk while ffprobe said that it isn't a video"""
    old = old if isinstance(old, dict) and old.get("key") == key else {}
    out = {"key": key, "n": int(old.get("n") or 0) + 1, "kind": res["kind"], "error": res["error"], "at": int(now_ts)}
    if res["kind"] == "probe_failed" and _INTEGRITY_WONT_OPEN_RX.search(str(res["error"] or "")):
        try:
            with open(path, "rb") as fh:
                readable = bool(fh.read(1 << 16))
        except OSError:
            readable = False
        if readable:
            far = now_ts - (old.get("night") or 0) >= INTEGRITY_NIGHT
            out.update(nights=int(old.get("nights") or 0) + far, night=int(now_ts) if far else old["night"])
    return out


def integrity_scan(per, pm, cache, exe, conf, run=subprocess.run, forbid=(), now_ts=None, save=None, deadline=None,
                   clock=time.monotonic, followups=None, index=None, state=None, hold=None):
    """per: {instance: {"app", "files": [(item, file)]}}. Probes at most files_per_run files not in the cache (keyed
    by local path; a changed size or mtime probes again). Only INTEGRITY_FAIL_KINDS are failures (cached); a timeout
    or probe_failed is "unchecked" (not cached, tried again after the files never tried). save(results): called every
    INTEGRITY_SAVE_SECS with this run's own new entries; deadline (clock() value): the run stops before it. state:
    INTEGRITY_STATE's content, brought up to date in place. hold(): called before each file, it returns once the run may go on
    (watching_hold). -> (report, new cache)"""
    now_ts = now_ts or time.time()
    new_cache, todo, failures, notes, unchecked = {}, [], [], [], []
    budget = conf["files_per_run"]
    n_files = 0
    follow = dict(followups or {})            # {"inst|item|season": a failed file deleted since (Delete & search)}
    # coverage per library: its files this run could see, and how many of them have a cached result
    lib_cov = {n: {"files": 0, "checked": 0} for n in sorted(per)}
    lost = collections.Counter()              # files the library lists that aren't on this disk now
    state = {} if state is None else state
    for k in ("tries", "full"):
        state[k] = state[k] if isinstance(state.get(k), dict) else {}
    tries, fresh, tried, away = state["tries"], {}, {}, set()
    known = {}                                # {path: (its ref, the app's record)} of every file checked before and still there
    for n, d in sorted(per.items()):
        # every file is asked for on the disk once a week; in between only new or changed ones, and those not read yet
        week = 0 <= now_ts - (state["full"].get(n) or 0) < INTEGRITY_FULL_DAYS * 86400
        light = week and _integrity_mounted([p for p in (_arr_file_path(it, f) for it, f in d["files"]) if p], pm)
        for it, f in d["files"]:
            ap = _arr_file_path(it, f)
            lp = _map_path(ap, pm) if ap else None
            if not lp:
                continue
            lp = os.path.normpath(lp)
            if usenet_forbidden(lp, forbid):
                continue
            n_files += 1
            lib_cov[n]["files"] += 1
            ref = {"instance": n, "item": (it or {}).get("id"), "file": f.get("id"), "app": d["app"],
                   "title": str((it or {}).get("title") or "?")[:200], "year": (it or {}).get("year"),
                   "season": f.get("seasonNumber"), "path": lp}
            if index is not None:
                index[lp] = (_integrity_follow_key(ref), _iso_ts(f.get("dateAdded")))
            c = cache.get(lp)
            ak = _integrity_arr_key(f)
            known[lp] = (ref, ak)
            if light and ak and isinstance(c, dict) and c.get("arr") == ak and (
                    c.get("kind") in INTEGRITY_FAIL_KINDS and not c.get("ok") or c.get("ok") and not (
                        conf.get("decode_seconds") and conf.get("_ffmpeg") and (c.get("decoded") or 0) < conf["decode_seconds"])):
                new_cache[lp] = c if c.get("ok") else dict(c, ref=_integrity_ref(ref))
                lib_cov[n]["checked"] += 1
                if not c.get("ok"):
                    failures.append(dict(ref, kind=c.get("kind"), error=c.get("error"), at=c.get("at")))
                continue
            try:
                st = os.stat(lp)
            except OSError:
                # the library still lists it: the folder may not be mounted, so what is known of it stays
                lost[n] += 1
                away.add(lp)
                if isinstance(c, dict):
                    new_cache[lp] = c
                    lib_cov[n]["checked"] += 1
                    if c.get("kind") in INTEGRITY_FAIL_KINDS and not c.get("ok"):
                        failures.append(dict(ref, kind=c.get("kind"), error=c.get("error"), at=c.get("at")))
                continue
            key = f"{st.st_size}:{int(st.st_mtime)}"
            added = _iso_ts(f.get("dateAdded")) or st.st_mtime
            redecode = bool(conf.get("decode_seconds") and conf.get("_ffmpeg") and isinstance(c, dict) and c.get("ok")
                            and (c.get("decoded") or 0) < conf["decode_seconds"])
            if isinstance(c, dict) and c.get("key") == key and not redecode and \
                    (c.get("ok") or c.get("kind") in INTEGRITY_FAIL_KINDS):
                if ak and c.get("arr") != ak:
                    c = dict(c, arr=ak)
                new_cache[lp] = c if c.get("ok") else dict(c, ref=_integrity_ref(ref))
                lib_cov[n]["checked"] += 1
                if not c.get("ok"):
                    failures.append(dict(ref, kind=c.get("kind"), error=c.get("error"), at=c.get("at")))
                continue
            t = tries.get(lp)
            if isinstance(t, dict) and t.get("key") == key:
                tried[lp] = t
            todo.append((lp, key, ref, added, ak))
        if not light and 2 * lost[n] <= lib_cov[n]["files"]:
            state["full"][n] = int(now_ts)
    # what to probe first: the new copy of a file that failed and was deleted (Delete & search), then the newest
    # imports, then the rest of the library, newest first (a scan that never ends still checks what just arrived)
    todo.sort(key=lambda x: (0 if _integrity_follow_key(x[2]) in follow else 1, -x[3], x[0]))
    # 1.3.0: files that couldn't be checked before come after those never tried, the longest ago first. They get a tenth of the
    # run, or what the others leave
    again = sorted((x for x in todo if x[0] in tried), key=lambda x: (tried[x[0]].get("at") or 0, x[0]))
    todo = [x for x in todo if x[0] not in tried]
    room = min(len(again), max(budget // 10, budget - len(todo)))
    todo = todo[:budget - room] + again[:room] + todo[budget - room:] + again[room:]
    seen = {x[0] for x in todo} | set(new_cache)
    for k, t in list(tries.items()):          # checked or changed since, or not seen for two months (a deleted file)
        if k not in tried and k not in away and (k in seen or not isinstance(t, dict) or now_ts - (t.get("at") or 0) > 60 * 86400):
            del tries[k]
    for n, k in sorted(lost.items()):
        if 2 * k > lib_cov[n]["files"]:
            lib_cov[n]["unreadable"] = k
            notes.append(f"{n}: folder not readable, {k} of its {lib_cov[n]['files']} files are not there on this "
                         "machine. Is it mounted? What earlier runs found is kept")
    # 1.3.0 (M2-3): with no file left to check for the first time, a few of those read longest ago are read again
    old = []
    if conf.get("recheck_per_run") and len(todo) < budget:
        age = lambda lp: max(cache[lp].get("at") or 0, cache[lp].get("again") or 0)  # noqa: E731
        for lp in sorted((lp for lp in known if lp not in away and new_cache.get(lp, {}).get("ok")
                          and now_ts - age(lp) >= INTEGRITY_FULL_DAYS * 86400), key=lambda lp: (age(lp), lp)):
            old.append((lp, new_cache[lp].get("key"), known[lp][0], 0, known[lp][1]))
            if len(old) >= min(conf["recheck_per_run"], budget - len(todo)):
                break
    before, reread = {x[0] for x in old}, 0
    scanned, cached_new, stopped = 0, 0, False
    saved = clock() if save is not None else 0
    every = conf.get("count_packets_every") or 0
    dsec = conf.get("decode_seconds") or 0
    fexe = conf.get("_ffmpeg") if dsec else None
    if dsec and not fexe:
        notes.append("decode_seconds is set but ffmpeg is not installed: files are only probed")
    for lp, key, ref, _added, ak in todo[:budget] + old:
        if hold is not None:
            hold()
        if deadline is not None and clock() >= deadline:
            stopped = True
            notes.append("stopped early to finish before the job's time limit; the rest is probed next run")
            break
        cp = bool(every) and int(hashlib.sha1(lp.encode("utf-8", "surrogatepass")).hexdigest()[:8], 16) % every == 0
        # a Lidarr FLAC is small and cheap to read through: every one is probed with -count_packets, so a
        # truncated or garbled track (headers fine, frames unreadable) shows up, not only a broken header
        cp = cp or (ref.get("app") == "lidarr" and lp.lower().endswith(".flac"))
        res = ffprobe_file(exe, lp, conf["timeout"], cp, run)
        if res["ok"] and fexe:
            k2, e2 = ffmpeg_decode(fexe, lp, dsec, conf["timeout"], run)
            if k2:
                res = dict(res, ok=False, kind=k2, error=e2)
            else:
                res["decoded"] = dsec
        if lp in before:
            reread += 1
            try:
                st = os.stat(lp)
            except OSError:
                continue
            same = key == f"{st.st_size}:{int(st.st_mtime)}"
            c = new_cache[lp] if same else {}              # another file by now: what was known of the old one is gone
            c = integrity_again(c, res, f"{st.st_size}:{int(st.st_mtime)}", integrity_samples(lp, st.st_size), now_ts)
            if not c.get("key"):
                del new_cache[lp]                           # couldn't be read, and never was as it is now: a file to check
                continue
            if ak:
                c["arr"] = ak
            if not c.get("ok") or c.get("changed"):
                c["ref"] = _integrity_ref(ref)
            new_cache[lp] = fresh[lp] = c
            if not c.get("ok"):
                failures.append(dict(ref, kind=c["kind"], error=c.get("error"), at=int(now_ts)))
            continue
        scanned += 1
        if res["ok"] or res["kind"] in INTEGRITY_FAIL_KINDS:
            new_cache[lp] = fresh[lp] = dict(res, key=key, at=int(now_ts), **({"arr": ak} if ak else {}))
            if conf.get("recheck_per_run") and res["ok"]:
                new_cache[lp]["fp"] = integrity_samples(lp, int(key.split(":")[0]))
            tries.pop(lp, None)
            tried.pop(lp, None)
            if not res["ok"]:                  # who it belonged to, so its replacement can be followed
                new_cache[lp]["ref"] = _integrity_ref(ref)
            cached_new += 1
            if ref["instance"] in lib_cov:
                lib_cov[ref["instance"]]["checked"] += 1
            if not res["ok"]:
                failures.append(dict(ref, kind=res["kind"], error=res["error"], at=int(now_ts)))
        else:
            t = tries[lp] = _integrity_try(tries.get(lp), key, res, lp, now_ts)
            tried.pop(lp, None)
            unchecked.append(dict(ref, kind=res["kind"], error=res["error"], at=int(now_ts), nights=t.get("nights") or 0))
        if save is not None and clock() - saved >= INTEGRITY_SAVE_SECS:
            save(fresh)
            saved = clock()
    refs = {x[0]: x[2] for x in todo}
    for lp, t in sorted(tried.items()):       # not tried again this time: still not checked
        unchecked.append(dict(refs[lp], kind=t.get("kind"), error=t.get("error"), at=t.get("at"), nights=t.get("nights") or 0))
    # what the probes saw per track (report only): files whose only subtitles are images (PGS, VobSub: a player
    # must burn them in, often a transcode), and Dolby Vision profiles (5: no HDR10 base layer to fall back to)
    tsum = {"probed": 0, "image_subs_only": 0, "dv_profiles": {}, "dv_no_fallback": []}
    for lp, c in new_cache.items():
        t = c.get("tracks") if isinstance(c, dict) else None
        if not isinstance(t, dict):
            continue
        tsum["probed"] += 1
        subs = t.get("subs") or []
        if subs and all(s.get("image_only") for s in subs):
            tsum["image_subs_only"] += 1
        dv = t.get("dv") if isinstance(t.get("dv"), dict) else None
        if dv and dv.get("profile") is not None:
            p = str(dv["profile"])
            tsum["dv_profiles"][p] = tsum["dv_profiles"].get(p, 0) + 1
            if p == "5" and len(tsum["dv_no_fallback"]) < 500:
                tsum["dv_no_fallback"].append(lp)
    rep = {"files": n_files, "scanned": scanned, "cached": len(new_cache) - cached_new,
           "left": max(0, len(todo) - scanned), "failures": failures[:5000], "unchecked": unchecked[:5000],
           "notes": notes, "stopped_early": stopped, "per_library": lib_cov, "tracks": tsum, "reread": reread,
           "changed": [dict(known[lp][0], kind="changed", at=c["changed"]) for lp, c in sorted(new_cache.items())
                       if lp in known and c.get("changed") and c.get("ok")][:5000]}
    return rep, new_cache


INTEGRITY_FOLLOW = "integrity-followups.json"
INTEGRITY_FOLLOW_DAYS = 30            # a deleted bad file whose replacement never arrives is dropped after this
INTEGRITY_FOLLOW_KEEP_DAYS = 14       # how long a follow-up's result stays in the report


def _integrity_ref(ref):
    """who a failing file belongs to, as the cache keeps it"""
    return {k: ref.get(k) for k in ("instance", "app", "item", "file", "season", "title", "year")}


def _name_episodes(path):
    """the (season, episode) numbers a file name gives; empty when it gives none"""
    return set(episodes_in_name(os.path.basename(str(path or ""))))


def _integrity_follow_key(ref):
    return f"{ref.get('instance')}|{ref.get('item')}|{ref.get('season') if ref.get('season') is not None else ''}"


def integrity_followups(old_cache, new_cache, keys, read, prev, now_ts, exists=os.path.exists):
    """follow the replacement of a file that failed to decode and has since left the library (Delete the file and
    search). keys: {local path: follow key} of every file the libraries list now; read: the libraries read this run;
    prev: the last run's {key: entry}. keys' values: (follow key, when the library added the file). -> (follow-ups still waiting, results to report this run).
    A failed file in the old cache that is gone from disk and from the libraries starts a follow-up for its title (its
    season for Sonarr); a file added since the bad one was probed resolves it: "ok" or "fails too". For an episode it
    must be the same one, when both names say which. Libraries not read this run keep their follow-ups as they are."""
    def replaces(p, c, k, e):
        key, added = keys.get(p) or (None, None)
        if key != k or p == e.get("old_path") or not isinstance(c, dict):
            return False
        mine, old = _name_episodes(p), _name_episodes(e.get("old_path"))
        if mine and old and not mine & old:
            return False
        since = int(e.get("since") or 0)
        return added >= int(e.get("failed_at") or since) if added else int(c.get("at") or 0) >= since
    out = {k: v for k, v in (prev or {}).items() if isinstance(v, dict)}
    for path, c in (old_cache or {}).items():
        if not isinstance(c, dict) or c.get("ok") or not isinstance(c.get("ref"), dict) or path in keys:
            continue
        ref = c["ref"]
        if ref.get("instance") not in read or not _plain_int(ref.get("item")) or exists(path):
            continue
        out.setdefault(_integrity_follow_key(ref), {
            "instance": ref.get("instance"), "item": ref.get("item"), "season": ref.get("season"),
            "title": str(ref.get("title") or "?")[:200], "old_path": path, "kind": c.get("kind"),
            "failed_at": c.get("at"),
            "since": int(now_ts)})
    results = []
    for k, e in list(out.items()):
        if e.get("instance") not in read:
            continue
        hits = [c for p, c in new_cache.items() if replaces(p, c, k, e)]
        if hits:
            results.append(dict(e, result="ok" if all(h.get("ok") for h in hits) else "fails too", at=int(now_ts)))
            del out[k]
        elif now_ts - int(e.get("since") or now_ts) > INTEGRITY_FOLLOW_DAYS * 86400:
            results.append(dict(e, result="no replacement arrived", at=int(now_ts)))
            del out[k]
    return out, results


WATCHING_LOOK = 300              # the file check asks what is playing this often


def watching_hold(model, most, clock=time.monotonic, sleep=time.sleep):
    """1.3.0 (I5-7): integrity_scan's hold: a function that waits while people are watching (sweep.wait_while_watching), at most
    `most` seconds in the whole run, so that the rest of its time is left for files. None: not turned on"""
    sw = model.c.get("sweep") if isinstance(model.c.get("sweep"), dict) else {}
    if sw.get("wait_while_watching") is not True:
        return None
    st = {"looked": None, "waited": 0}

    def hold():
        if st["looked"] is not None and clock() - st["looked"] < WATCHING_LOOK:
            return
        said = False
        while st["waited"] < most:
            why = watching_guard(model, sw)
            if not why:
                break
            if not said:
                print(f"  waiting: {why}", flush=True)
                said = True
            t0 = clock()
            sleep(min(60, most - st["waited"]))
            st["waited"] += max(1, clock() - t0)
        st["looked"] = clock()
    return hold


def cmd_integrity_scan(model, args, run=subprocess.run):
    """read-only: ffprobe each library file once (files_per_run a run) and list the ones that fail to decode"""
    import shutil
    banner(model, "integrity-scan")
    rp = state_path(model, "integrity-scan.json")
    exe = shutil.which("ffprobe")
    base = {"at": now().isoformat(timespec="seconds"), "ffprobe": bool(exe)}

    def skip(why):
        """nothing scanned: what earlier runs found stays in the report, each with its own date"""
        old = read_json_quiet(rp)
        write_json_atomic(rp, dict(dict({"failures": []}, **(old if isinstance(old, dict) else {})), skipped=why, **base))
    if not exe:
        skip("ffprobe not installed")
        print("INTEGRITY SCAN: ffprobe not installed; nothing scanned (the container image has it; on another machine "
              "install ffmpeg)")
        return 0                                # not a failed run: a scheduled job just has nothing to do
    conf, sc = integrity_conf(model), _storage_conf(model)
    conf["_ffmpeg"] = shutil.which("ffmpeg") if conf.get("decode_seconds") else None
    if not sc:
        skip("no storage.path_map")
        print("INTEGRITY SCAN: needs storage.path_map (Radarr and Sonarr's paths as this machine sees them); nothing scanned")
        return 2
    par_why = storage_parity_running(model)
    if par_why:
        if "disk rebuild" in model.parity_words:        # the page offers to read files again after it
            st = read_json_quiet(state_path(model, INTEGRITY_STATE))
            write_json_atomic(state_path(model, INTEGRITY_STATE), dict(st if isinstance(st, dict) else {}, rebuilt=int(time.time())))
        skip(par_why)
        print(f"INTEGRITY SCAN: {par_why}; nothing scanned (it would spin up every disk)")
        return 0
    clients = connect(model, args.only)
    per = {}
    for n, (cli, app, ver) in sorted(clients.items()):
        try:
            items, files, _, _, _ = storage_read(cli, app)
        except Exception as e:
            print(f"  note: {n} not read ({redact(str(e))[:80]})")
            continue
        per[n] = {"app": app, "files": files}
    lidarr_down = False
    if conf.get("lidarr"):
        # Lidarr is never written to: these clients only GET, and a failure gets no Delete button (fix it in Lidarr)
        missed = []
        lid = connect_lidarr(model, args.only, missed=missed)
        if not lid and not missed and (model.c.get("connection") or {}).get("method") not in ("local", "ssh-discovery"):
            print("  note: integrity_scan.lidarr needs a local or ssh-discovery connection to find Lidarr")
        lidarr_down = bool(missed)
        for n in missed:
            print(f"  note: Lidarr {n} not read; its files are not probed this run")
        for n, (cli, app, ver) in sorted(lid.items()):
            try:
                per[n] = {"app": "lidarr", "files": lidarr_files(cli)}
            except Exception as e:                  # noqa: BLE001  one library not read: the others still run
                lidarr_down = True
                print(f"  note: {n} not read ({redact(str(e))[:80]})")
    cp = state_path(model, INTEGRITY_CACHE)
    cache = read_json_quiet(cp)
    cache = cache if isinstance(cache, dict) else {}
    on_disk, stepp, statep = dict(cache), state_path(model, INTEGRITY_STEP), state_path(model, INTEGRITY_STATE)
    step, state = read_json_quiet(stepp), read_json_quiet(statep)
    step, state = step if isinstance(step, dict) else {}, state if isinstance(state, dict) else {}
    was = json.dumps(state, sort_keys=True)
    if isinstance(step.get("new"), dict):      # the last run was killed: what it found counts
        cache = dict(cache, **step["new"])
    if isinstance(step.get("tries"), dict):
        state["tries"] = step["tries"]
    forbid = usenet_client_dirs(model.c)
    only = bool(getattr(args, "only", None))
    # a library not read this run (unreachable: connect() leaves it out, or its files couldn't be listed) keeps its
    # cached results too, so it isn't probed again from the start
    partial = only or lidarr_down or any(isinstance(ic, dict) and ic.get("app") in ("radarr", "sonarr") and nm not in per
                          for nm, ic in (model.c.get("instances") or {}).items())

    def save_step(new):
        """1.3.0: while it runs only this run's own results are written. A file found bad goes to the cache itself at once: the
        deletes that ask the cache for a damaged copy must know it"""
        bad = {k: v for k, v in new.items() if not v.get("ok") and k not in told}
        if bad:
            told.update(bad)
            on_disk.update(new)
            write_json_atomic(cp, on_disk)
        write_json_atomic(stepp, {"new": new, "tries": state["tries"]})
    told = {}

    def save(nc):
        nc = dict(nc)
        if partial:                            # a --only or partial run keeps the other libraries' cached results
            nc.update({k: v for k, v in cache.items() if k not in nc and
                       not (isinstance(v, dict) and (v.get("ref") or {}).get("instance") in per)})
        if nc != on_disk or not os.path.exists(cp):
            write_json_atomic(cp, nc)
        if json.dumps(state, sort_keys=True) != was:
            write_json_atomic(statep, state)
        try:
            os.remove(stepp)
        except OSError:
            pass
    jt = ((((model.c.get("service") or {}).get("jobs") or {}).get("integrity-scan") or {}).get("timeout_min")
          if isinstance(model.c.get("service"), dict) else None)
    jt = jt if isinstance(jt, (int, float)) and not isinstance(jt, bool) and jt > 0 else INTEGRITY_JOB_TIMEOUT_MIN
    minutes = conf.get("max_minutes") or jt * INTEGRITY_JOB_SHARE
    fp = state_path(model, INTEGRITY_FOLLOW)
    fol = read_json_quiet(fp)
    fol = fol if isinstance(fol, dict) else {}
    waiting = fol.get("waiting") if isinstance(fol.get("waiting"), dict) else {}
    index = {}
    rep, new_cache = integrity_scan(per, sc["path_map"], cache, exe, conf, run, forbid, save=save_step, state=state,
                                    deadline=time.monotonic() + minutes * 60, followups=waiting, index=index,
                                    hold=watching_hold(model, min(WATCHING_WAIT, minutes * 30)))
    save(new_cache)
    # the bad files known of a library that wasn't read this time stay in the report, with the date they were found
    known = set(model.c.get("instances") or {})
    for lp, c in sorted(cache.items()) if partial else []:
        ref = c.get("ref") if isinstance(c, dict) and not c.get("ok") else None
        if isinstance(ref, dict) and ref.get("instance") not in per and \
                (ref.get("instance") in known or conf.get("lidarr") and ref.get("app") == "lidarr"):
            rep["failures"].append(dict(ref, path=lp, kind=c.get("kind"), error=c.get("error"), at=c.get("at"),
                                        not_read=True))
    now_ts = time.time()
    waiting, done = integrity_followups(cache, new_cache, index, set(per), waiting, now_ts)
    recent = [r for r in (fol.get("results") or []) if isinstance(r, dict)
              and now_ts - int(r.get("at") or 0) < INTEGRITY_FOLLOW_KEEP_DAYS * 86400]
    recent = (done + recent)[:200]
    write_json_atomic(fp, {"waiting": waiting, "results": recent})
    rep["replacements"] = recent
    rep["replacements_waiting"] = len(waiting)
    rep["rebuilt"] = state.get("rebuilt")
    write_json_atomic(rp, dict(base, **rep))
    for x in done:
        print(f"  REPLACEMENT {x['result'].upper()}  {x['instance']} {x['title']}"
              + (f" season {x['season']}" if x.get("season") is not None else "")
              + f" (the copy that failed was {x['old_path']})")
    for x in rep["notes"]:
        print(f"  note: {x}")
    for x in rep["failures"][:60]:
        print(f"  FAILS  [{x['kind']}] {x['instance']} {x['title']}: {str(x.get('error') or '')[:90]}\n         {x['path']}"
              + (f"\n         found {datetime.datetime.fromtimestamp(x['at']):%Y-%m-%d}; its library was not read this time"
                 if x.get("not_read") and _plain_int(x.get("at")) else ""))
    for x in rep["changed"][:20]:
        print(f"  CHANGED ON THE DISK  {x['instance']} {x['title']}: its size and date are as before\n         {x['path']}")
    ts = rep["tracks"]
    if ts["probed"]:
        print(f"  tracks: {ts['image_subs_only']} of {ts['probed']} probed file(s) have only image subtitles (PGS, "
              f"VobSub); Dolby Vision profiles {ts['dv_profiles'] or 'none'}"
              + (f"; {len(ts['dv_no_fallback'])} profile 5 (no HDR10 fallback)" if ts["dv_no_fallback"] else ""))
    for x in rep["unchecked"][:20]:
        print(f"  NOT CHECKED  [{x['kind']}] {x['instance']} {x['title']}: {x['error'][:90]}")
    print(f"\nINTEGRITY SCAN: {rep['scanned']} file(s) probed now, {rep['cached']} known from earlier runs, "
          f"{rep['left']} left for later runs; {len(rep['failures'])} fail to decode, {len(rep['unchecked'])} couldn't "
          f"be checked (tried again next run)" + ("; stopped early before the job's time limit" if rep["stopped_early"]
                                                 else "") +
          (f"; {plural_n(rep['reread'], 'old file')} read again, {len(rep['changed'])} changed on the disk (samples only: "
           "most small damage is missed)" if conf.get("recheck_per_run") else "") +
          (f"; {plural_n(len(done), 'replacement')} of a deleted bad file checked" if done else "") +
          (f"; {rep['replacements_waiting']} waiting for a new copy" if rep["replacements_waiting"] else "") +
          ". New imports are probed first. It only reads: nothing was changed.")
    return 1 if rep["failures"] else 0


# ---------------------------------------------------------------- Replace corrupt file… (Checkrr's loop, one file)
# From a To fix "Files that won't play" row: delete that one file through the arr, then search for its title (a
# movie) or the episodes it held (a series; file_search_plan), as one confirmed action. Off until integrity_scan.replace_corrupt; a danger
# confirm (the service and this code both check its tick box); one file a confirm; the finding, the file and the arr's
# record checked again right before the delete; refused for a protected library and anything in a Usenet folder;
# journaled step by step (the delete, then the search). Undo: the arr's Recycle Bin when one is set, else none.
REPLACE_CORRUPT_UNDERSTOOD = "I understand the file is deleted, then a new copy is searched for"
REPLACE_CORRUPT_MAX = 1               # files one confirm may replace


def replace_corrupt_finding(model, n, item, file_id):
    """integrity-scan's finding for one arr file, checked again now -> (finding, local path, os.stat). Refuses
    (Abort) unless the last report lists this file as failing to decode (INTEGRITY_FAIL_KINDS, never a "couldn't
    check"), the cache holds the same failure, and the file on disk is still the one probed (size and mtime)."""
    rep = read_json_quiet(state_path(model, "integrity-scan.json"))
    rep = rep if isinstance(rep, dict) else {}
    hits = [r for r in rep.get("failures") or [] if isinstance(r, dict) and r.get("instance") == n and
            r.get("item") == item and r.get("file") == file_id and r.get("kind") in INTEGRITY_FAIL_KINDS and
            r.get("app") in ("radarr", "sonarr")]
    if len(hits) != 1:
        die("that file is not one the last integrity scan found failing to decode: run integrity-scan again and "
            "look at To fix. Nothing was deleted")
    lp = os.path.normpath(str(hits[0].get("path") or ""))
    if not lp.startswith("/"):
        die("the integrity scan gave no path for that file: nothing was deleted")
    cache = read_json_quiet(state_path(model, INTEGRITY_CACHE))
    c = cache.get(lp) if isinstance(cache, dict) else None
    if not isinstance(c, dict) or c.get("ok") or c.get("kind") not in INTEGRITY_FAIL_KINDS:
        die("the integrity scan's cache no longer lists that file as failing: run integrity-scan again. Nothing was "
            "deleted")
    try:
        st = os.stat(lp)
    except OSError:
        die("the file is not there any more (already replaced or moved?): nothing was deleted")
    if c.get("key") != f"{st.st_size}:{int(st.st_mtime)}":
        die("the file changed since the integrity scan probed it: run integrity-scan again. Nothing was deleted")
    return hits[0], lp, st


def act_replace_corrupt(model, args, jpath, out):
    """Replace corrupt file…: --preview reads only (the confirm page); without it, the one file is deleted through
    the arr and a search for its movie or its episodes (file_search_plan) is sent. Both are journaled, each its own row."""
    n = args.instance
    cfg = model.inst(n) if n else None
    preview = bool(getattr(args, "preview", False))
    if not integrity_conf(model).get("replace_corrupt"):
        die("Replace corrupt file is off (integrity_scan.replace_corrupt in the config): nothing was deleted. Delete "
            "the file and search… still works as before")
    if not cfg:
        die(f"{n}: not a library in the config")
    if cfg.get("mode") == "protect":
        die(f"{n} is protected: its files are not replaced from here (delete the file in Radarr/Sonarr). Nothing was deleted")
    if cfg.get("app") not in ("radarr", "sonarr"):
        die("only a Radarr or Sonarr library's file can be replaced")
    if not _plain_int(args.item) or not _plain_int(args.file) or getattr(args, "after", None) not in (None, "search"):
        die("--item and --file: Radarr/Sonarr's ids for the title and its file")
    if not preview and not getattr(args, "understood", False):
        die(f"tick \"{REPLACE_CORRUPT_UNDERSTOOD}\" first: nothing was deleted")
    finding, lp, st = replace_corrupt_finding(model, n, args.item, args.file)
    forbid = list(usenet_client_dirs(model.c))
    real = os.path.realpath(lp)
    if usenet_forbidden(lp, forbid) or usenet_forbidden(real, forbid + [os.path.realpath(x) for x in forbid]):
        die("that file is inside a Usenet download folder: never deleted from here")
    sc = _storage_conf(model)
    if not sc:
        die("needs storage.path_map (Radarr and Sonarr's paths as this machine sees them): nothing was deleted")
    found = connect(model, only=[n])
    if n not in found:
        die(f"{n} could not be read: nothing was deleted")
    cli, app = found[n][0], found[n][1]
    cli.safe_actions = True
    cli.retry_waits = []
    if app != cfg.get("app"):
        die("only a Radarr or Sonarr library's file can be replaced")
    fpath = f"/{'moviefile' if app == 'radarr' else 'episodefile'}/{args.file}"
    f = cli.get(fpath) or {}
    if not isinstance(f, dict) or f.get("id") != args.file or \
            f.get("movieId" if app == "radarr" else "seriesId") != args.item:
        die("that file is not this title's any more; check again. Nothing was deleted")
    it = cli.get(f"/{'movie' if app == 'radarr' else 'series'}/{args.item}") or {}
    it = it if isinstance(it, dict) else {}
    ap = _arr_file_path(it, f)
    if not ap or usenet_forbidden(ap, forbid):
        die("Radarr/Sonarr gives no usable path for that file (or it is in a Usenet folder): nothing was deleted")
    mapped = _map_path(ap, sc["path_map"])
    if not mapped or os.path.normpath(mapped) != lp:
        die("Radarr/Sonarr's file is not the one the integrity scan probed any more: run integrity-scan again. Nothing was "
            "deleted")
    if _plain_int(f.get("size")) and f["size"] != st.st_size:
        die("Radarr/Sonarr lists another size for that file than the one on disk: refresh the title, then run "
            "integrity-scan again. Nothing was deleted")
    why = file_delete_check(model, cli, n, app, dict(it, id=args.item), f)["refused"]
    if why:
        die(f"{why} Nothing was deleted")
    season = f.get("seasonNumber") if app == "sonarr" else None
    if app == "sonarr" and not _plain_int(season):
        die("that file has no season number in Radarr/Sonarr, so the search after it can't be one season: nothing was "
            "deleted")
    mm = cli.get("/config/mediamanagement") or {}
    plan = file_search_plan(cli, app, args.item, args.file, f, mm)       # before the delete: afterwards it can't be told
    if plan["refused"]:
        die(f"{plan['refused']} Nothing was deleted")
    recycle = str(mm.get("recycleBin") or "").strip() if isinstance(mm, dict) else ""
    name = os.path.basename(str(f.get("relativePath") or ap))[:200]
    label = (getattr(args, "title", None) or str(it.get("title") or "") or f"#{args.item}")[:120]
    if preview:
        pv = {"file": name, "path": lp, "kind": str(finding.get("kind") or ""),
              "error": str(finding.get("error") or "")[:300], "size": st.st_size, "recycle": recycle[:300],
              "cap": REPLACE_CORRUPT_MAX, "season": season, "search": plan["search"], "episodes": plan["episodes"],
              "unmonitored": file_unmonitored(cli, app, args.item, plan["rows"], mm)}
        if isinstance(mm, dict) and _plain_int(mm.get("recycleBinCleanupDays")):
            pv["recycle_days"] = mm["recycleBinCleanupDays"]
        pv["freed"] = space_freed(model, [ap])
        pv["freed_words"] = space_freed_words(pv["freed"], recycle or None)
        return out(ok=True, preview=pv)
    bind_file_search(cli, args.file, plan)
    cli.replace_corrupt = {"delete": fpath, "search": plan["body"], "step": 0}
    cli.journal = _ActJournal(jpath, f"Replace corrupt file, step 1 of 2 (delete the file): {label}: {name}",
                              {"replace": "delete", "kind": str(finding.get("kind") or "")[:40]})
    cli.delete(fpath)
    cli.journal = _ActJournal(jpath, f"Replace corrupt file, step 2 of 2 (search): {label}" +
                              (f" season {season}" if plan["search"] == "season" else
                               f" {', '.join(plan['episodes'])}" if plan["episodes"] else ""), {"replace": "search"})
    try:
        cli.post("/command", plan["body"])
    except (RuntimeError, OSError) as e:
        lost = "got no clear answer (it may have started)" if write_outcome(e) == "unknown" else "was not sent"
        return out(ok=False, message=f"{n}: deleted the corrupt file of {label}, but the search {lost} "
                                     f"({redact(str(e))[:120]}): search for it from its page")
    return out(ok=True, message=f"{n}: deleted the corrupt file of {label} ("
                                + ("Radarr/Sonarr's Recycle Bin keeps it" if recycle else "no Recycle Bin: gone for good")
                                + f") and searched for {file_search_words(plan)}"
                                + ". The next integrity scan checks the new copy first.")


# ---------------------------------------------------------------- watch-audit (Tautulli watch history, suggestions only)
WATCH_AUDIT_DEFAULTS = {"unwatched_days": 730, "min_gbh": 4, "efficient_gbh": 1.5, "rewatch_plays": 3}
WATCH_AUDIT_KEYS = set(WATCH_AUDIT_DEFAULTS)
WATCH_ID = {"radarr": "tmdbId", "sonarr": "tvdbId"}


def watch_audit_conf(model):
    wa = {k: v for k, v in (model.c.get("watch_audit") or {}).items() if not k.startswith("_")}
    return dict(WATCH_AUDIT_DEFAULTS, **{k: v for k, v in wa.items() if v is not None})


# watch_audit.variant_rules: the owner's own "when this, suggest that" rules. watch-audit only lists the titles a rule
# matches; the page offers to stage them (into the pending overlay.json, at most VARIANT_RULE_STAGE_MAX a press)
VARIANT_RULES_MAX = 20
VARIANT_RULE_STAGE_MAX = 50
VARIANT_RULE_STAGES = {"efficient": "Efficient", "keep": "Keep"}
# condition -> (whole number?, lowest allowed, lowest is allowed itself?). unwatched_days: no finished play for that
# long (and in the library that long); min_gbh / max_gbh: GB per hour of the copy; min_gb: its size; plays_min /
# plays_max: finished plays in watch-audit's window
VARIANT_RULE_WHEN = {"unwatched_days": (True, 1, True), "min_gbh": (False, 0, False), "max_gbh": (False, 0, False),
                     "min_gb": (False, 0, False), "plays_min": (True, 1, True), "plays_max": (True, 0, True)}
# 1.3.0 (M2-4): condition -> (is this value one?, what it is). What isn't known of a title never meets one of these
VARIANT_RULE_FACTS = {
    "ended": (lambda v: isinstance(v, bool), "true (the series has ended) or false (it goes on)"),
    "codec": (lambda v: isinstance(v, str) and bool(ls_codec(v)), "a video codec, such as x264, x265 or av1"),
    "added_before": (lambda v: isinstance(v, str) and _iso_ts(f"{v}T00:00:00Z") is not None and len(v) == 10,
                     'a date like "2024-01-31"')}


def variant_facts(app, it, files):
    """{"ended": True, False or None (a movie, or a series whose status says neither), "codecs": its files' codecs, None among
    them for a file whose codec isn't known}, for variant_rule_match"""
    st = str(it.get("status") or "").lower() if app == "sonarr" else ""
    return {"ended": True if st == "ended" else False if st in ("continuing", "upcoming") else None,
            "codecs": {ls_codec((f.get("mediaInfo") or {}).get("videoCodec")) for f in files}}


def variant_rules_errors(rules, instances):
    """-> config errors in watch_audit.variant_rules (a list of {"name", "when": {...}, "stage", "libraries"})"""
    if rules is None:
        return []
    shape = ('watch_audit.variant_rules is a list of rules like {"name": "big and unwatched", "when": '
             '{"unwatched_days": 730, "min_gbh": 4}, "stage": "efficient"}')
    if not isinstance(rules, list):
        return [shape]
    if len(rules) > VARIANT_RULES_MAX:
        return [f"watch_audit.variant_rules has at most {VARIANT_RULES_MAX} rules"]
    errs, names = [], set()
    for i, r in enumerate(rules):
        at = f"watch_audit.variant_rules[{i}]"
        if not isinstance(r, dict):
            errs.append(shape)
            continue
        bad = sorted(k for k in r if not k.startswith("_") and k not in ("name", "when", "stage", "libraries"))
        if bad:
            errs.append(f"{at}: unknown key(s) {bad}")
        nm = r.get("name")
        if nm is not None:
            if not (isinstance(nm, str) and re.match(r"^[A-Za-z0-9][A-Za-z0-9 ._+-]{0,59}\Z", nm)):
                errs.append(f"{at}.name is a short label (letters, digits, space . _ + -, up to 60 characters)")
            elif nm in names:
                errs.append(f"{at}.name {nm!r} is used twice")
            names.add(nm)
        if r.get("stage") not in VARIANT_RULE_STAGES:
            errs.append(f'{at}.stage is "efficient" or "keep"')
        w = r.get("when")
        if not isinstance(w, dict) or not [k for k in w if not str(k).startswith("_")]:
            errs.append(f"{at}.when needs at least one of {sorted([*VARIANT_RULE_WHEN, *VARIANT_RULE_FACTS])}")
            continue
        for k, v in w.items():
            if str(k).startswith("_"):
                continue
            if k in VARIANT_RULE_FACTS:
                if not VARIANT_RULE_FACTS[k][0](v):
                    errs.append(f"{at}.when.{k} is {VARIANT_RULE_FACTS[k][1]}")
                continue
            if k not in VARIANT_RULE_WHEN:
                errs.append(f"{at}.when: unknown condition {k!r} (one of {sorted([*VARIANT_RULE_WHEN, *VARIANT_RULE_FACTS])})")
                continue
            whole, lo, incl = VARIANT_RULE_WHEN[k]
            num = _plain_int(v) if whole else (isinstance(v, (int, float)) and not isinstance(v, bool))
            if not (num and (v >= lo if incl else v > lo) and v < 10 ** 6):
                errs.append(f"{at}.when.{k} is " + ("a whole number" if whole else "a number") +
                            (f" of at least {lo}" if incl else f" above {lo}"))
        pmin, pmax = w.get("plays_min"), w.get("plays_max")
        if _plain_int(pmin) and _plain_int(pmax) and pmin > pmax:
            errs.append(f"{at}.when: plays_min is above plays_max")
        if _plain_int(pmin) and "unwatched_days" in w:
            errs.append(f"{at}.when: plays_min and unwatched_days can't both hold (a play in the window is a recent "
                        "play)")
        libs = r.get("libraries")
        if libs is not None:
            if not (isinstance(libs, list) and libs and all(isinstance(x, str) for x in libs)):
                errs.append(f"{at}.libraries is a list of library names")
            else:
                unknown = sorted(set(libs) - set(instances))
                off = sorted(x for x in libs if x in instances and (instances.get(x) or {}).get("mode") != "tiered")
                if unknown:
                    errs.append(f"{at}.libraries names {unknown}, not in the config's instances")
                if off:
                    errs.append(f"{at}.libraries: {off} not tiered (only tiered libraries take Keep or Efficient)")
    return errs


def variant_rule_match(rule, w, gb, gbh, added, now_ts, unknown=False, facts=None):
    """does one title meet every condition of a variant rule? w: its watch stats (None: no play in the window).
    unknown: some of its plays weren't read or matched, so it is never called unwatched or little played. facts: variant_facts"""
    cond = {k: v for k, v in (rule.get("when") or {}).items() if not str(k).startswith("_")}
    plays = (w or {}).get("plays", 0) or 0
    if "unwatched_days" in cond:
        cut = now_ts - float(cond["unwatched_days"]) * 86400
        if unknown or (w and (w.get("last") or 0) >= cut) or added is None or added >= cut:
            return False
    if "min_gbh" in cond and not (gbh and gbh > cond["min_gbh"]):
        return False
    if "max_gbh" in cond and not (gbh and gbh <= cond["max_gbh"]):
        return False
    if "min_gb" in cond and not gb >= cond["min_gb"]:
        return False
    if "plays_min" in cond and plays < cond["plays_min"]:
        return False
    if "plays_max" in cond and (unknown or plays > cond["plays_max"]):
        return False
    if "ended" in cond and (facts or {}).get("ended") is not cond["ended"]:
        return False
    if "codec" in cond and (facts or {}).get("codecs") != {ls_codec(cond["codec"])}:
        return False
    if "added_before" in cond and (added is None or added >= _iso_ts(f"{cond['added_before']}T00:00:00Z")):
        return False
    return True


def _counts_as_play(h):
    """a finished viewing: Tautulli's watched_status 1 (past its watched threshold). Rows without it count when at
    least half was played; a row with neither counts."""
    ws = h.get("watched_status")
    if isinstance(ws, (int, float)) and not isinstance(ws, bool):
        return ws >= 1
    pc = h.get("percent_complete")
    if isinstance(pc, (int, float)) and not isinstance(pc, bool):
        return pc >= 50
    return True


PICTURE_CACHE = "tautulli-picture.json"      # {a play's number in Tautulli: was the picture converted}: numbers only
PICTURE_ASK_MAX = 100                         # plays asked about a run, and of one title
PICTURE_ASK_TITLE = 5


def tautulli_picture(conf, row_id):
    """was the picture converted in this play (get_stream_data)? True, False ("copy" and "direct play": only the sound,
    the subtitles or the container were) or None when Tautulli doesn't say. Raises RuntimeError when it can't be read"""
    key = os.environ.get(conf["api_key_env"]) or ""
    if not key:
        raise RuntimeError(f"environment variable {conf['api_key_env']} (the Tautulli API key) is not set")
    add_secret(key)
    q = urllib.parse.urlencode({"apikey": key, "cmd": "get_stream_data", "row_id": row_id})
    try:
        with _SIDE_OPENER.open(conf["url"].rstrip("/") + "/api/v2?" + q, timeout=min(conf.get("timeout") or 20, 20)) as r:
            body = json.loads(r.read() or b"{}")
        resp = body["response"]
        if resp["result"] != "success":
            raise RuntimeError("Tautulli: get_stream_data was refused")
        said = str(resp["data"].get("stream_video_decision") or resp["data"].get("video_decision") or "").strip().lower()
    except (http.client.HTTPException, OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise RuntimeError("Tautulli: " + redact(str(e)).replace(key, "[redacted]")) from None
    return {"transcode": True, "copy": False, "direct play": False}.get(said)


def watch_pictures(model, rows):
    """1.3.0 (F12-5): Tautulli calls a play "transcode" when the picture or only the sound was converted. A 1080p copy helps
    with the picture only, so each listed 4K title's plays are asked about (cached, capped). -> the rows without the titles
    whose every such play kept its picture; "picture": True when one didn't, None when that isn't known"""
    p = state_path(model, PICTURE_CACHE)
    known, conf = read_json_quiet(p), model.c.get("tautulli")
    known, left, out, used = known if isinstance(known, dict) else {}, PICTURE_ASK_MAX, [], {}
    for r in rows:
        ids = r.pop("tr", None) or []
        if r["kind"] != "transcoded_4k":
            out.append(r)
            continue
        said = []
        for i in ids[:PICTURE_ASK_TITLE]:
            got = known.get(str(i))
            if not isinstance(got, bool) and conf and left:
                left -= 1
                try:
                    got = tautulli_picture(conf, i)
                except RuntimeError as e:
                    print(f"  note: whether the picture was converted isn't known ({redact(str(e))[:100]})")
                    left = 0
            if isinstance(got, bool):
                used[str(i)] = got
            said.append(got)
            if got:
                break
        if any(said):
            r["picture"] = True
        elif said and len(said) == r["transcodes"] and all(x is False for x in said):
            continue
        else:
            r["picture"] = None
        out.append(r)
    if used != known:
        write_json_atomic(p, used)
    return out


def tautulli_watch_stats(conf, days, now_ts=None):
    """{watch key: {"last": epoch, "plays": n, "transcodes": n}} over the last `days`. Same hashed keys as
    tautulli_history, and each movie or show once more under its Plex item (_plex_key). A movie's plays are its finished viewings; a show's are the finished plays of its episodes
    divided by the episodes played (about how many times the part that was watched was seen). transcodes: rows whose
    transcode_decision is "transcode" ("copy" and "direct play" are not). "tr", only with a transcode: the numbers of
    the latest of those plays, for watch_pictures."""
    now_ts = now_ts or time.time()
    out, eps = {}, collections.defaultdict(set)
    # grouping=1: a viewing paused and resumed later is one row, not two plays
    for rows in _tautulli_rows(conf, days, now_ts, {"grouping": 1}):
        for h in rows:
            rk = {"movie": "rating_key", "episode": "grandparent_rating_key"}.get(h.get("media_type"))
            for k in (_history_key(h), _plex_key(h.get(rk)) if rk else None):
                if k is None:
                    continue
                s = out.setdefault(k, {"last": 0, "plays": 0, "transcodes": 0})
                s["last"] = max(s["last"], int(h.get("date") or h.get("stopped") or 0))
                if str(h.get("transcode_decision") or "").strip().lower() == "transcode":
                    s["transcodes"] += 1
                    if _plain_int(h.get("row_id")) and len(s.setdefault("tr", [])) < PICTURE_ASK_TITLE + 1:
                        s["tr"].append(h["row_id"])
                if _counts_as_play(h):
                    s["plays"] += 1
                    if h.get("media_type") == "episode":
                        eps[k].add((h.get("parent_media_index"), h.get("media_index"))
                                   if h.get("media_index") not in (None, "") else ("rk", h.get("rating_key")))
    for k, e in eps.items():
        out[k]["plays"] = out[k]["plays"] // max(1, len(e))
    return out


def watch_stats(model, days, now_ts=None, fresh=False):
    """the cached stats (refreshed every 6 h, when the window changes, or when fresh). Raises RuntimeError when Tautulli
    can't be read. The cache holds hashed keys and numbers only: no titles, no users."""
    now_ts = now_ts or time.time()
    p = state_path(model, "tautulli-watch-stats.json")
    try:
        with open(p) as fh:
            cache = json.load(fh)
        if isinstance(cache, dict) and cache.get("kv") == WATCH_KEY_VERSION and \
                isinstance(cache.get("at"), (int, float)) and cache.get("days") == days and \
                0 <= now_ts - cache["at"] < WATCH_TTL and isinstance(cache.get("stats"), dict) and not fresh:
            return cache["stats"]
    except (OSError, ValueError):
        pass
    stats = tautulli_watch_stats(model.c["tautulli"], days, now_ts)
    write_json_atomic(p, {"at": now_ts, "kv": WATCH_KEY_VERSION, "days": days, "stats": stats})
    return stats


def watch_history_since(model, now_ts=None):
    """when Tautulli's history starts (its oldest row; now, when it holds none), cached like its plays. "Not watched
    in N days" is only true when the history is older than N days. None without Tautulli. Raises RuntimeError when it
    can't be read"""
    if not model.c.get("tautulli"):
        return None
    now_ts = now_ts or time.time()
    p = state_path(model, "tautulli-history-start.json")
    c = read_json_quiet(p)
    if isinstance(c, dict) and _ts(c.get("since")) and isinstance(c.get("at"), (int, float)) and \
            0 <= now_ts - c["at"] < WATCH_TTL:
        return c["since"]
    rows = next(iter(_tautulli_rows(model.c["tautulli"], None, now_ts, {"order_dir": "asc", "length": 1})), [])
    ts = [t for h in rows if isinstance(h, dict) for t in [_ts(h.get("date")) or _ts(h.get("stopped"))] if t]
    since = int(min(ts)) if ts else int(now_ts)
    write_json_atomic(p, {"at": now_ts, "since": since})
    return since


def history_too_young(since, days, now_ts, who="Tautulli's watch history starts"):
    """"" when the watch history reaches back `days`, else a sentence: when it starts, and when it is long enough. who:
    the sentence's first words (Tautulli's history has a first play; of Plex, Jellyfin and Emby the oldest play is known)"""
    if since is None or since <= now_ts - float(days) * 86400:
        return ""
    day = lambda ts: utc_from_ts(ts).strftime("%Y-%m-%d")                     # noqa: E731
    return (f"{who} {day(since)}, so \"not watched in {float(days):g} days\" can't be said "
            f"before {day(since + float(days) * 86400)}")


def _watch_lookup(stats, app, title, year, rk=None):
    """a title's watch stats by its name; rk (its Plex item, only where the stats are Tautulli's): the later play of
    the two, since the arr's title and Plex's can differ. "named": the last play under its own name. A play only its item
    has can be another title's (a rebuilt Plex library gives its ids out again): it may keep a title, never condemn it"""
    w, own = _watch_by_title(stats, app, title, year), stats.get(_plex_key(rk)) if rk else None
    best = max((x for x in (own, w) if x), key=lambda x: x.get("last") or 0, default=None)
    return dict(best, named=(w or {}).get("last") or None) if best else None


def server_plays(model):
    """what the configured media servers say of their own titles, for watch-audit -> {"titles": {("radarr", TMDB id) or
    ("sonarr", TVDB id): [{"srv": "plex", "jellyfin" or "emby", "rk", "last", "played", "added", "unread", "undated"}]},
    "servers": those that were read, "why": why some plays aren't known ("" when all are), "names": why only names can
    match them ("" when the ids can)}. Every movie and TV library is read (GET), as plex-check, media-check and Leaving Soon read them; a list cut short is a failed read"""
    kinds = (["plex"] if isinstance(model.c.get("plex"), dict) else []) + ms_configured(model)
    out = {"titles": collections.defaultdict(list), "servers": [], "why": "", "names": ""}
    if "plex" in kinds and not model.c.get("tautulli"):
        out["why"] = "Plex's plays aren't read: Tautulli has them, and it isn't connected"
    elif "plex" not in kinds and model.c.get("tautulli"):
        out["names"] = "Tautulli's plays can't be matched to your titles for certain: connect Plex too"
    off = [k for k in kinds if model.c[k].get("watch_history") is False]
    if off and not out["why"]:
        out["why"] = f"{LS_LABEL[off[0]]}'s plays aren't read: Read watch history is off for it"
    for k in kinds:
        label = "Plex" if k == "plex" else MS_LABEL[k]
        if out["why"]:
            break                                # nothing is said of a title when some plays aren't known: no read
        try:
            srv = PlexClient(model.c[k]) if k == "plex" else MediaServerClient(k, model.c[k])
            srv.whole = True
            if k == "plex":
                secs = [{"key": str(d.get("key")), "title": d.get("title"), "type": d["type"]}
                        for d in srv.get("/library/sections").get("Directory") or [] if d.get("type") in ("movie", "show")]
            else:
                secs = ms_libraries(srv)
            for sec in secs:
                app = "radarr" if sec["type"] == "movie" else "sonarr"
                for key, r in ls_plex_section(srv, sec).items():
                    if key.split(":")[1].isdecimal():
                        out["titles"][(app, int(key.split(":")[1]))] += [dict(x, srv=k) for x in r.get("rows") or [r]]
            out["servers"].append(k)
        except (RuntimeError, Abort, OSError, ValueError, AttributeError, TypeError) as e:
            out["why"] = f"{label}'s libraries couldn't be read ({redact(str(e))[:120]})"
    return out


def _plays_unknown(rows):
    """can't the plays of a title be told? rows: its items in the media servers (server_plays). True with none, with one
    whose plays nobody's list holds, and with one that was played on a day nobody knows"""
    return not rows or any(r.get("unread") or r.get("undated") or (r.get("played") and not r.get("last")) for r in rows)


def _watch_seen(stats, app, title, year, rows=()):
    """a title's watch stats by its name and by each of its items in the media servers (server_plays' rows): the latest
    play of them all, since the arr's title and the server's can differ"""
    ws = [_watch_lookup(stats, app, title, year, r.get("rk") if r.get("srv") == "plex" else None) for r in rows or ({},)]
    w = max((x for x in ws if x), key=lambda x: x.get("last") or 0, default=None)
    last = max([r.get("last") or 0 for r in rows] or [0])
    return dict(w or {"plays": 0, "transcodes": 0}, last=int(last)) if last > ((w or {}).get("last") or 0) else w


def _watch_by_title(stats, app, title, year):
    kind = "movie" if app == "radarr" else "show"
    w = stats.get(_watch_key(kind, title, year if kind == "movie" else None))
    if w is None and kind == "show" and _SHOW_YEAR.search(title or ""):     # Sonarr "Show (2018)", Plex "Show"
        w = stats.get(_watch_key(kind, _SHOW_YEAR.sub("", title)))
    if w is None and kind == "movie" and year:
        near = [stats.get(_watch_key(kind, title, int(year) + d)) for d in (-1, 1)]
        near = [x for x in near if x]
        w = max(near, key=lambda x: x.get("last") or 0) if near else None
    return w


def _overlay_variant(model, name, app, it, any_keep=False):
    """the Keep/Efficient list overlay.json puts this title in (None: neither), the first in the file. any_keep (1.2.10):
    "Keep" when any Keep entry names it: a hand edit can have it in Efficient first, and what asks before a delete or an
    unmonitor must not read only that"""
    lists = list(_overlay_lists_of(model, name, app, it))
    return "Keep" if any_keep and "Keep" in lists else lists[0] if lists else None


def _overlay_lists_of(model, name, app, it):
    """each list of overlay.json with an entry that names this title, in the file's order"""
    block = ((model.o.get("instances") or {}).get(name) or {}).get("variants") or {}
    idk = WATCH_ID[app]
    for v, lst in block.items() if isinstance(block, dict) else []:
        for e in lst if isinstance(lst, list) else []:
            if not isinstance(e, dict):
                continue
            if e.get(idk) and it.get(idk):
                if e[idk] == it[idk]:
                    yield v
                continue
            if str(e.get("title") or "").lower() == str(it.get("title") or "").lower() and \
                    (e.get("year") is None or e.get("year") == it.get("year")):
                yield v


def _has_copy(app, it):
    if app == "radarr":
        return bool(it.get("hasFile") or it.get("movieFile"))
    st = it.get("statistics")
    return True if not isinstance(st, dict) else (st.get("episodeFileCount") or 0) > 0


def keep_moot(cli, app, it, prof, files=None):
    """does nothing replace this title's copy anyway (1.1.3), so a Keep suggestion would gain nothing? It isn't
    monitored, its profile's upgrades are off, or every regular file is at the profile's upgrade-until score and
    quality cutoff. files: a series' /episodefile list (a movie's scored record is read here). Unsure: False"""
    if it.get("monitored") is False or (prof or {}).get("upgradeAllowed") is False:
        return True
    until = (prof or {}).get("cutoffFormatScore")
    if not _cf_int(until):
        return False
    if app == "radarr":
        try:
            files = cli.get(f"/moviefile?movieId={it['id']}")
        except Exception:                            # one read more, for the row only: unread, the row stays
            return False
    fs = [f for f in files or [] if isinstance(f, dict) and f.get("seasonNumber") != 0]
    sc = _mr_scored(fs)
    ranks, cut = profile_quality_ranks(prof)
    return bool(sc and min(sc) >= until and _mr_meets(fs, ranks, cut))


def efficient_settled(cli, app, it, prof, eff, effs, files=None):
    """the ids of a title's files the Efficient copy would not replace: at or over the score where Efficient stops, and
    at the quality cutoff. An Efficient copy asks for a smaller file only below that score, so staging frees nothing
    there. eff: (its scores, its until score) from Builder.variant_scores, as the next Apply writes it. effs: the
    library's Efficient profiles as they are now; a file settled in all of them counts too. files: as keep_moot.
    Unsure: not in it"""
    if app == "radarr":
        try:
            files = cli.get(f"/moviefile?movieId={it['id']}")
        except Exception:                            # unread: the row stays as it was
            return set()
    sc, stop = eff
    ranks, cut = profile_quality_ranks(prof)
    now_ = profile_format_scores(prof or {})
    live = [(p.get("cutoffFormatScore"), profile_format_scores(p), profile_quality_ranks(p)) for p in effs]
    out = set()
    for f in files or []:
        if not isinstance(f, dict):
            continue
        s, fmts = _mr_int(f.get("customFormatScore")), f.get("customFormats")
        names = [c.get("name") for c in fmts or [] if isinstance(c, dict)]
        built = _cf_int(stop) and s is not None and _mr_meets([f], ranks, cut) and \
            s + sum(sc[x] - (_mr_int(now_.get(x)) or 0) for x in names if x in sc) >= stop
        if built or (live and isinstance(fmts, list) and all(
                _cf_int(until) and _mr_meets([f], *rc) and sum(psc.get(x, 0) for x in names) >= until
                for until, psc, rc in live)):
            out.add(f.get("id"))
    return out


def watch_audit(model, clients, stats, now_ts=None, since=None, who="Tautulli's watch history starts", plays=None):
    """-> {"rows": [...], "skipped": [...]}: EFFICIENT, KEEP and TRANSCODED 4K suggestions. Reads only. Suggestions
    are made for tiered libraries; a 4K library is only read, to suggest a 1080p copy in the tiered library.
    since: when the watch history starts (all_history_since); nothing is called unwatched for longer than that. who:
    history_too_young's first words. plays: server_plays' answer; a title whose plays aren't known is never called
    unwatched (without the servers' ids, titles go by their names only)."""
    now_ts = now_ts or time.time()
    wa = watch_audit_conf(model)
    plays = plays or {"titles": {}, "why": "", "names": "not read"}
    young = plays["why"] or history_too_young(since, wa["unwatched_days"], now_ts, who)
    items_of = lambda app, it: plays["titles"].get((app, it.get(WATCH_ID[app]))) or []      # noqa: E731
    cut = now_ts - float(wa["unwatched_days"]) * 86400
    rules = [r for r in (wa.get("variant_rules") or []) if isinstance(r, dict) and r.get("stage") in VARIANT_RULE_STAGES]
    lists, skipped, profs = {}, [], {}
    by_name = {"by_name": True} if plays["names"] else {}      # Tautulli without Plex: another name is another title
    if young:
        skipped.append(f"Efficient ideas: {young}")
    for i, r in enumerate(rules):
        idle = (r.get("when") or {}).get("unwatched_days") or 0
        why = (plays["why"] if idle or "plays_max" in (r.get("when") or {}) else "") or history_too_young(since, idle, now_ts, who)
        if why:
            skipped.append(f"{r.get('name') or f'rule {i + 1}'}: {why}")
    for n, (cli, app, ver) in sorted(clients.items()):
        cfg = model.inst(n) or {}
        is4k = is_4k(n, model)
        tiered = cfg.get("mode") == "tiered"
        try:
            items = cli.get("/movie" if app == "radarr" else "/series") or []
            full = {p["id"]: p for p in (cli.get("/qualityprofile") or [])} if tiered or is4k else {}
        except Exception as e:
            skipped.append(f"{n}: not read ({redact(str(e))[:80]})")
            continue
        profs[n] = full
        lists[n] = (app, items, {k: p["name"] for k, p in full.items()}, cfg, is4k, tiered)
    rows = []

    def row(kind, n, app, it, profile, w, gb, reclaim, **extra):
        r = {"kind": kind, "instance": n, "app": app, "id": it.get("id"), "title": it.get("title"),
             "year": it.get("year"), "tmdbId": it.get("tmdbId"), "tvdbId": it.get("tvdbId"),
             "gb": round(gb, 2), "gb_reclaimable": round(reclaim, 2),
             "last_watched": utc_from_ts(w["last"]).strftime("%Y-%m-%d")
             if w and w.get("last") else None,
             "plays": (w or {}).get("plays", 0), "transcodes": (w or {}).get("transcodes", 0), "profile": profile}
        r.update(extra)
        rows.append(r)

    for n, (app, items, profiles, cfg, is4k, tiered) in lists.items():
        if not tiered:
            if not is4k:
                skipped.append(f"{n}: {cfg.get('mode') or 'not in the config'} (only tiered libraries get suggestions)")
            continue
        cli = clients[n][0]
        vars_on = set((cfg.get("features") or {}).get("variants") or [])
        unread = unsure = 0
        unruled = set()
        small = small_file_profiles(model, n, profs[n].values())
        effs = [p for p in profs[n].values() if variant_of(p.get("name")) == "Efficient"]
        b = Builder(model, n)
        esc, eth, _f = b.variant_scores(b.build(), "Efficient")
        eff = (esc, eth.get("cutoffFormatScore"))
        # 1.2.5: a "Smallest files" library's own profile already asks for a compact file: Efficient would free nothing more
        small_first = size_first(model, n)
        small_styles = {"Efficient"} | {k for k, v in styles_of(cfg).items() if style_from(v) == "Efficient"}
        for it in items:
            fs = None
            if app == "radarr":
                mf = it.get("movieFile")
                if not mf:
                    continue
                gb = (mf.get("size") or 0) / 1e9
                hrs = runtime_hours(mf.get("mediaInfo"), it.get("runtime"))
            else:
                if not _has_copy(app, it):
                    continue
                try:
                    fs = cli.get(f"/episodefile?seriesId={it['id']}") or []
                except Exception:
                    unread += 1
                    continue
                if not fs:
                    continue
                gb = sum(f.get("size") or 0 for f in fs) / 1e9
                hrs = sum(runtime_hours(f.get("mediaInfo"), it.get("runtime")) for f in fs)
            profile = profiles.get(it.get("qualityProfileId"), "")
            variant = variant_of(profile)
            listed = _overlay_variant(model, n, app, it, any_keep=True)
            w = _watch_seen(stats, app, it.get("title"), it.get("year"), items_of(app, it))
            unknown = bool(plays["why"]) or not plays["names"] and _plays_unknown(items_of(app, it))
            gbh = gb / hrs if hrs else 0

            def replaceable():
                """the files an Efficient copy could replace"""
                done = efficient_settled(cli, app, it, profs[n].get(it.get("qualityProfileId")), eff, effs, fs)
                return [f for f in fs or [] if f.get("id") not in done] if app == "sonarr" else \
                    [] if done else [it["movieFile"]]

            def back(files):
                """the GB an Efficient copy of these files would give back"""
                return sum((f.get("size") or 0) / 1e9 - runtime_hours(f.get("mediaInfo"), it.get("runtime")) *
                           wa["efficient_gbh"] for f in files)
            added = _iso_ts(it.get("added"))
            facts = variant_facts(app, it, [it["movieFile"]] if app == "radarr" else fs) if rules else None
            # unwatched for the whole window, and in the library that long: a title added last week isn't
            # "not watched in 730 days"
            if not young and variant in (None, "Lossless") and not (small_first and variant is None) and \
                    listed not in ("Keep", "Efficient") and \
                    (not w or (w.get("last") or 0) < cut) and (added is None or added < cut) and hrs and \
                    gbh > wa["min_gbh"]:
                reclaim = back(replaceable())
                if reclaim > 0 and unknown:
                    unsure += 1
                elif reclaim > 0:
                    row("efficient", n, app, it, profile, w, gb, reclaim, gbh=round(gbh, 2), variant="Efficient",
                        stageable="Efficient" in vars_on, **by_name)
            # 1.1.3: never against a small-files choice (Efficient, or a style built from it), nor where nothing
            # would replace the copy anyway
            if w and (w.get("plays") or 0) >= wa["rewatch_plays"] and variant != "Keep" and listed != "Keep" and \
                    it.get("qualityProfileId") not in small and listed not in small_styles and \
                    not keep_moot(cli, app, it, profs[n].get(it.get("qualityProfileId")), fs):
                row("keep", n, app, it, profile, w, gb, 0, gbh=round(gbh, 2), variant="Keep",
                    stageable="Keep" in vars_on)
            for ri, rule in enumerate(rules):
                target = VARIANT_RULE_STAGES[rule["stage"]]
                if rule.get("libraries") and n not in rule["libraries"]:
                    continue
                # already there, or (for Efficient) kept by the owner: a Keep title is never suggested as Efficient
                if variant == target or listed == target or (target == "Efficient" and "Keep" in (variant, listed)):
                    continue
                if not variant_rule_match(rule, w, gb, gbh, added, now_ts, facts=facts) or \
                        history_too_young(since, rule["when"].get("unwatched_days") or 0, now_ts):
                    continue
                if unknown and not variant_rule_match(rule, w, gb, gbh, added, now_ts, True, facts):
                    unruled.add(it.get("id"))
                    continue
                left = replaceable() if target == "Efficient" else []
                if target != "Efficient" or left:                # nothing an Efficient copy would replace: no row
                    reclaim = max(0.0, back(left)) if hrs else 0
                    row("rule", n, app, it, profile, w, gb, reclaim, gbh=round(gbh, 2), variant=target,
                        stageable=target in vars_on, rule=rule.get("name") or f"rule {ri + 1}", rule_index=ri,
                        **(by_name if {"unwatched_days", "plays_max"} & set(rule["when"]) else {}))
        if unread:
            skipped.append(f"{n}: {unread} series whose files could not be read (left out)")
        for k, what in ((unsure, "the Efficient ideas"), (0 if plays["why"] else len(unruled), "your own rules")):
            if not k:
                continue
            skipped.append(f"{n}: {k} title(s) left out of {what}: your media server doesn't have them "
                           "under their TMDB or TVDB id, or not when they were played, so their plays aren't known")
    # 4K titles Plex had to transcode that have no 1080p copy: suggest one in the tiered 1080p library of that app
    for n, (app, items, profiles, cfg, is4k, tiered) in lists.items():
        if not is4k:
            continue
        others = [(m, x) for m, x in lists.items() if x[0] == app and not x[4]]
        targets = [m for m, x in others if x[5]]
        unread_peers = [m for m, (_c, a, _v) in clients.items() if a == app and not is_4k(m, model) and m not in lists]
        if not targets or unread_peers:
            if unread_peers:
                skipped.append(f"{n}: transcoded-4K check skipped ({', '.join(sorted(unread_peers))} not read)")
            continue
        idk = WATCH_ID[app]
        have = {it.get(idk) for _, x in others for it in x[1] if it.get(idk) and _has_copy(app, it)}
        # a 1080p copy the arr holds under another entry (another id, the same folder, IMDb id, or title and year)
        # is a copy too: the 4K and 1080p coverage lookup
        elsewhere = _CovIndex(app, [it for _, x in others for it in x[1]], _has_copy)
        for it in items:
            if not _has_copy(app, it) or (it.get(idk) and it[idk] in have):
                continue
            if elsewhere.find(it)[0] is not None:
                continue
            w = _watch_seen(stats, app, it.get("title"), it.get("year"), items_of(app, it))
            if not w or (w.get("transcodes") or 0) < 1:
                continue
            size = (it.get("movieFile") or {}).get("size") if app == "radarr" else \
                (it.get("statistics") or {}).get("sizeOnDisk")
            row("transcoded_4k", n, app, it, profiles.get(it.get("qualityProfileId"), ""), w,
                (size or it.get("sizeOnDisk") or 0) / 1e9, 0, suggest_in=targets, tr=w.get("tr"))
    order = {"efficient": 0, "keep": 1, "rule": 2, "transcoded_4k": 3}
    rows.sort(key=lambda r: (order[r["kind"]], -r["gb_reclaimable"], -r["plays"], -r["transcodes"], -r["gb"],
                             str(r["title"] or "")))
    names = plays["names"] if any(r.get("by_name") for r in rows) else ""
    return {"rows": rows, "skipped": skipped, "by_name": names}


# {key in watch-audit.json: (the function that makes the list, the one that prints it)}, from a later part (space.py)
WATCH_LISTS = {}


def cmd_watch_audit(model, args):
    banner(model, "watch-audit")
    conf = model.c.get("tautulli")
    if not conf and not ms_watch_sources(model):
        print('watch-audit needs a tautulli block: {"url": "http://tautulli:8181", "api_key_env": "TAUTULLI_API_KEY"} '
              "(Tautulli > Settings > Web Interface > API key, exported in that variable), or a jellyfin or emby "
              "block (their own play data). An optional watch_audit block sets unwatched_days, min_gbh, "
              "efficient_gbh and rewatch_plays.")
        return 0
    wa = watch_audit_conf(model)
    days = max(float((conf or {}).get("days", 365)), float(wa["unwatched_days"]))
    now_ts = time.time()
    unread = []
    try:
        stats = all_watch_stats(model, days, now_ts, errors=unread)
    except RuntimeError as e:
        print(f"STOP: {e}")
        return 2
    try:
        since, who = all_history_since(model, days, now_ts, unread)
    except RuntimeError as e:                        # not known how far back it goes: nothing is called unwatched
        since, who = now_ts, "the known watch history starts"
        if not unread:
            unread.append(("Tautulli's oldest play", str(e)))
    for src, why in unread:
        print(f"  NOT READ: {src}: {redact(why)} (its plays are left out of this audit)")
    plays = server_plays(model)
    clients = connect(model, args.only)
    rep = watch_audit(model, clients, stats, now_ts, since, who, plays)
    rows = watch_pictures(model, rep["rows"])
    eff = [r for r in rows if r["kind"] == "efficient"]
    keep = [r for r in rows if r["kind"] == "keep"]
    k4 = [r for r in rows if r["kind"] == "transcoded_4k"]
    ruled = [r for r in rows if r["kind"] == "rule"]
    gb = sum(r["gb_reclaimable"] for r in eff)
    out = {"at": now().isoformat(timespec="seconds"), "window_days": days, "settings": wa,
           "totals": {"efficient": len(eff), "keep": len(keep), "transcoded_4k": len(k4), "rules": len(ruled),
                      "gb_reclaimable": round(gb, 1)},
           "skipped": rep["skipped"], "by_name": rep["by_name"], "rows": rows,
           **{k: f(model, clients, stats, days, now_ts, since, who, plays) for k, (f, _lines) in WATCH_LISTS.items()}}
    write_json_atomic(state_path(model, "watch-audit.json"), out)
    for s in rep["skipped"]:
        print(f"  skipped {s}")
    if rep["by_name"]:
        print(f"  note: titles are called unwatched by their name only. {rep['by_name']}")

    def what(r):
        t = r.get("title") or "?"
        return t + (f" ({r['year']})" if r.get("year") and not _SHOW_YEAR.search(t) else "")

    def seen(r):
        return f"last watched {r['last_watched']}" if r["last_watched"] else f"not watched in {days:g} days"
    show = max(0, getattr(args, "show", 25))
    if eff:
        print(f"\n## EFFICIENT: {len(eff)} title(s) not watched in {wa['unwatched_days']:g} days and above "
              f"{wa['min_gbh']:g} GB/h; about {gb:.0f} GB back at {wa['efficient_gbh']:g} GB/h")
        for r in eff[:show]:
            print(f"  {r['gb_reclaimable']:7.1f} GB  {r['instance']:14} {what(r)}: {r['gb']:.1f} GB, {r['gbh']:.1f} "
                  f"GB/h, {seen(r)} [{r['profile'] or '?'}]" +
                  ("" if r["stageable"] else " (this library has no Efficient variant)"))
    if keep:
        print(f"\n## KEEP: {len(keep)} title(s) played {wa['rewatch_plays']:g}+ times and not in Keep")
        for r in keep[:show]:
            print(f"  {r['plays']:3} plays  {r['instance']:14} {what(r)}: {r['gb']:.1f} GB, {seen(r)} "
                  f"[{r['profile'] or '?'}]" + ("" if r["stageable"] else " (this library has no Keep variant)"))
    if k4:
        print(f"\n## TRANSCODED 4K: {len(k4)} 4K title(s) Plex had to transcode, with no 1080p copy")
        for r in k4[:show]:
            print(f"  {r['transcodes']:3} transcodes  {r['instance']:14} {what(r)}: {r['gb']:.1f} GB; a 1080p copy "
                  f"in {' or '.join(r['suggest_in'])} could spare the transcode"
                  + ("" if r.get("picture") else " if it was the picture (it may be only the sound: look in Tautulli)"))
    by_rule = collections.OrderedDict()
    for r in ruled:
        by_rule.setdefault((r["rule_index"], r["rule"], r["variant"]), []).append(r)
    for (_i, name, variant), rs in by_rule.items():
        print(f"\n## RULE {name}: {len(rs)} title(s) to stage as {variant} (nothing is staged until you press Stage "
              f"on To fix, at most {VARIANT_RULE_STAGE_MAX} a press)")
        for r in rs[:show]:
            print(f"  {r['instance']:14} {what(r)}: {r['gb']:.1f} GB, {r['gbh']:.1f} GB/h, {r['plays']} plays, "
                  f"{seen(r)} [{r['profile'] or '?'}]" +
                  ("" if r["stageable"] else f" (this library has no {variant} variant)"))
    more = len(rows) - min(len(eff), show) - min(len(keep), show) - min(len(k4), show) - \
        sum(min(len(rs), show) for rs in by_rule.values())
    if more > 0:
        print(f"\n  ... {more} more in watch-audit.json")
    for k, (_f, lines) in WATCH_LISTS.items():
        for line in lines(out[k], show):
            print(line)
    print(f"\nWATCH AUDIT: {len(eff)} Efficient ({gb:.0f} GB reclaimable), {len(keep)} Keep, {len(k4)} transcoded 4K "
          "suggestion(s). Suggestions only: no file, profile or list was changed."
          + (f" {len(unread)} play source(s) could not be read." if unread else ""))
    return 1 if rows or unread else 0


