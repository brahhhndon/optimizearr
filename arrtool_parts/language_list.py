# ================================================================= "Not in your language" (1.2.0): read-only
# One language per library, named by the owner (import_check.library_language). import-check reads every file's audio
# anyway: this part counts which files have that language, which lack it and which can't be told, and lists the titles
# that lack it. It is a list only: never a problem on To fix, an alert or a search target.
LANGUAGE_LIST_REPORT = "language-list.json"
LANGUAGE_LIST_ROWS = 5000            # rows a library's list keeps (its counts are always whole)


def library_languages(c):
    """{library: language} from the config's import_check.library_language: the libraries it has, with a language the
    checks know"""
    ic = c.get("import_check") if isinstance(c, dict) else None
    got = ic.get("library_language") if isinstance(ic, dict) else None
    insts = c.get("instances") if isinstance(c, dict) and isinstance(c.get("instances"), dict) else {}
    return {n: v for n, v in got.items() if n in insts and v in ISO639_2} if isinstance(got, dict) else {}


def language_list_errors(c):
    """config problems in import_check.library_language ([] when fine). A library the config no longer has is no
    problem: its line is left alone"""
    ic = c.get("import_check") if isinstance(c.get("import_check"), dict) else {}
    got = ic.get("library_language")
    if got is None:
        return []
    if not isinstance(got, dict):
        return ['import_check.library_language maps a library to one language, e.g. {"radarr": "German"}']
    return [f"import_check.library_language.{k}: {str(v)[:40]!r} isn't a language this check knows. One of: "
            + ", ".join(sorted(ISO639_2)) for k, v in got.items()
            if not str(k).startswith("_") and not (isinstance(v, str) and v in ISO639_2)]


def own_language(f, ok):
    """"has", "lacks" or "unknown": does this file have audio in the language whose codes are ok (_lang_set). Unknown: no
    media info, no audio language, or a track that names none (that one could be it). f: audio_facts' copy, so a track
    known to be a commentary is left out"""
    au = audio_info(f.get("mediaInfo"))
    if _lang_hit(au["languages"], ok):
        return "has"
    tracks = au["tracks"] if isinstance(au["tracks"], int) else 0
    if not au["languages"] or any(x in UNKNOWN_LANG for x in au["languages"]) or tracks > len(au["languages"]):
        return "unknown"
    return "lacks"


class LanguageCount:
    """one library's counts and rows, filled file by file while import-check reads them"""

    def __init__(self, app, language, ok):
        self.app, self.language, self.ok = app, language, ok
        self.n = {"has": 0, "lacks": 0, "unknown": 0}
        self.rows = {}

    def add(self, it, f, judged):
        """it: the title, f: its file as the arr gave it, judged: audio_facts' copy (f itself without media info)"""
        got = own_language(judged, self.ok)
        self.n[got] += 1
        season = f.get("seasonNumber") if self.app == "sonarr" else None
        r = self.rows.setdefault((it.get("id"), season), {
            "title": it.get("title"), "year": it.get("year"), "season": season, "item_id": it.get("id"), "files": 0,
            "lacks": 0, "unknown": 0, "added": "", "audio": []})
        r["files"] += 1
        if got == "has":
            return
        r[got] += 1
        if got == "lacks":
            r["added"] = max(r["added"], str(f.get("dateAdded") or ""))
            said = "/".join(dict.fromkeys(audio_info(judged.get("mediaInfo"))["languages"]))[:60]
            if said and said not in r["audio"] and len(r["audio"]) < 4:
                r["audio"].append(said)

    def entry(self):
        """the library's part of the report: only titles (or seasons) with a file that lacks the language, newest first"""
        rows = sorted((r for r in self.rows.values() if r["lacks"]), key=lambda r: str(r["title"] or "").lower())
        rows.sort(key=lambda r: r["added"], reverse=True)
        return dict(self.n, app=self.app, language=self.language, files=sum(self.n.values()), titles=len(rows),
                    rows=rows[:LANGUAGE_LIST_ROWS])


def write_language_list(model, counts, days):
    """import-check's counts -> state/language-list.json, and its lines in the log. counts: {library: LanguageCount}. A
    run over the newest files only (--days) says nothing about a library as a whole: it writes nothing. A library this
    run didn't read (--only, or no answer) keeps its last numbers, with the time they were read"""
    want = library_languages(model.c)
    if not want:
        return
    if days:
        print("\nNot in your language: not counted, this run looks at the newest files only")
        return
    insts = {n: c.entry() for n, c in counts.items()}
    old, down = last_report(model, LANGUAGE_LIST_REPORT), libs_not_read(model)
    was = old.get("instances") if isinstance(old.get("instances"), dict) else {}
    old = dict(old, instances={n: v for n, v in was.items() if isinstance(v, dict) and v.get("language") == want.get(n)})
    kept = keep_last(model, old, insts, [n for n in want if n not in insts], scoped=[n for n in want if n not in down])
    write_json_atomic(state_path(model, LANGUAGE_LIST_REPORT),
                      {"at": now().isoformat(timespec="seconds"), "instances": insts})
    print("\nNot in your language (a list only, nothing searches for it):")
    for n in want:
        e = insts.get(n)
        print(f"  {n}: not counted yet" if e is None else
              f"  {n}: {e['has']} of {e['files']} file(s) have {e['language']}, {e['lacks']} lack it, {e['unknown']} unknown"
              + (" (kept from the last run that read it)" if n in kept else ""))
