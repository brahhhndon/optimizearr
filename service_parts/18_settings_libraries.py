# ---- Settings → Libraries rows (1.0.4, P29) ------------------------------------------------------------------------
# 5.16: the language guards box's own line
LG_HINT = ("Scores down a foreign dub, dual audio or a release not in the original language. Untick for anime or "
           "non-English originals.")
# 5.14: what one Save… does, said once on the tab
LIBRARIES_SAVE_WORDS = ("Save… changes nothing in Radarr or Sonarr. Read only is saved at once: the upgrade search and "
                        "the other writers stop using the library at their next run, and its formats stay as they "
                        "are. Every other type (Managed, Managed (4K), Managed (anime), Language guards only) is "
                        "staged on Changes and takes effect when you plan and Apply there. Profiles, language guards "
                        "and per-title copies are saved at once and used at the next plan. After Save, the message at "
                        "the top says what changed for each library.")
# live review (system-17): the one line over the libraries table (LIBRARIES_SAVE_WORDS and the rest fold under it)
LIBRARIES_SAVE_LEAD = ("How saving works: Read only saves at once. Every other type is staged on Changes and takes "
                       "effect when you Apply there.")
COPY_WORDS = {"Keep": "copy made for Keep", "Efficient": "copy made for Efficient",
              "Lossless": "copy made for Lossless"}


# 1.1.3 (F-01, U4-01): what a tick means for one profile, said where it is picked (Settings → Libraries, the wizard's
# step 4, the save's confirm)
PROFILE_4K_LEFT = ("4K, not ticked: left alone. Managed's ranks are for 1080p and would refuse every HDR and Dolby "
                   "Vision release in it.")
PROFILE_4K_PICKED = ("This is a 4K profile: Managed refuses every HDR and Dolby Vision release in it. Untick it, and "
                     "keep 4K in a library of its own (Managed (4K)).")


def still_scored_words(mode, lang_any=False):
    """what an unticked profile that already carries format scores gets anyway, by the library's mode (plan_instance's
    scored_profiles)"""
    return ("Not ticked, still scored: it already carries format scores. Apply sets its scores, "
            + ("minimum, cutoff and language." if lang_any else "minimum and cutoff.") if mode == "tiered" else
            "Not ticked, still scored: it already carries format scores.")


def profile_pick_note(mode, row, picked, lang_any=False):
    """the note under one profile of a library's picker -> (tone, sentence) or None. row: {name, scored, uhd}, picked:
    the names ticked now"""
    if mode not in ("tiered", "addon"):
        return None
    by_name = arrtool.scored_by_name(row.get("name"), picked)
    if row.get("uhd") and mode == "tiered":
        return ("warn", PROFILE_4K_PICKED) if by_name else ("mut", PROFILE_4K_LEFT) if row.get("scored") else None
    return ("mut", still_scored_words(mode, lang_any)) if row.get("scored") and not by_name else None


def profile_pick_said(before, after, live):
    """1.1.3 (F-01): after a change of a library's profiles to score, the truth the names alone don't say -> [sentence]:
    which unticked profiles stay scored, a 4K one now left alone, a 4K one now picked. before, after: whole configs;
    live: live_quality_profiles"""
    out = []
    old = (before or {}).get("instances") if isinstance((before or {}).get("instances"), dict) else {}
    new = (after or {}).get("instances") if isinstance((after or {}).get("instances"), dict) else {}
    for n, x in new.items():
        y = old.get(n)
        if not isinstance(x, dict) or not isinstance(y, dict) or x.get("mode") not in ("tiered", "addon"):
            continue
        sp, sp0 = (([p for p in z.get("score_profiles") or [] if isinstance(p, str)]
                    if isinstance(z.get("score_profiles"), list) else []) for z in (x, y))
        if sp == sp0:
            continue
        rows = [p for p in (live or {}).get(n) or [] if isinstance(p, dict)]
        tiered = x["mode"] == "tiered"
        uhd = [p for p in rows if p.get("uhd") and tiered]
        still = [p["name"] for p in rows if p.get("scored") and p not in uhd
                 and not arrtool.scored_by_name(p["name"], sp)]
        if still:
            one = len(still) == 1
            lang = tiered and x.get("app") == "radarr" and isinstance(x.get("features"), dict) and \
                bool(x["features"].get("profile_language_any"))
            out.append(f"{n}: {', '.join(still)} {'is' if one else 'are'} still scored without a tick, because "
                       f"{'it already carries' if one else 'they already carry'} format scores"
                       + (f" (scores, minimum, cutoff{' and language' if lang else ''})" if tiered else ""))
        for p in uhd:
            now, was = arrtool.scored_by_name(p["name"], sp), arrtool.scored_by_name(p["name"], sp0)
            if now and not was:
                out.append(f"{n}: {p['name']} is a 4K profile, and Managed refuses every HDR and Dolby Vision release "
                           "in it")
            elif was and not now:
                out.append(f"{n}: {p['name']} is a 4K profile and is left alone from now on. The scores it has stay: "
                           "nothing is put back")
    return out


def libraries_profiles_cell(n, m, live):
    """Settings → Libraries' "Quality profiles to score" cell for library n (m: settings_view's modes entry, live: the
    last Apps check's profiles). Field names and values are the ones the save reads (spshown~, spk~<n>~<i> in the
    order the check listed them, sp_); only the order on screen and the words change: a per-title copy sits under the
    profile it is a copy of (5.15), counts say "formats scored" (6.21), a Read only row says the pick waits for
    Managed (5.12), and a library the check hasn't read says so (6.F9)"""
    cur_sp = [str(x) for x in m.get("score_profiles") or []]
    staged = m.get("staged")
    eff = staged[0] if staged else m.get("mode")
    ro = eff == "protect"
    if live:
        names = {p["name"] for p in live}
        used = set(m.get("variants") or [])

        def box(i, p, copy_of=None):
            nm = p["name"]
            lbl = (f"<label class=nw><input type=checkbox aria-label='{_e(nm)}: {_e(n)}' name='spk~{_e(n)}~{i}' value='{_e(nm)}'"
                   f"{' checked' if nm in cur_sp else ''}> {_e(nm)}"
                   + (f" <span class=mut>({_e(plural(_int(p['scored']), 'format'))} scored)</span>"
                      if p.get("scored") else "") + "</label>")
            note = profile_pick_note(eff, p, cur_sp, bool(m.get("lang_any")))
            nh = "" if not note else (f"<span class='fhelp {'warnline' if note[0] == 'warn' else 'mut'}'>{_e(note[1])}"
                                      "</span>")
            if not copy_of:
                return f"<div class=vprof>{lbl}{nh}</div>" if nh else lbl + " "
            v = arrtool.variant_of(nm)
            warn = ""
            # a copy this library uses, with no scores of its own yet and not ticked: the next plan leaves it
            # unscored, so its titles rank nothing (ticking it fixes that). A copy of a ticked profile needs no tick:
            # the plan scores it with its base (1.1.0, arrtool.scored_by_name). Only a base scored without being
            # ticked (it already carries scores) leaves its copy out
            if v in used and nm not in cur_sp and not p.get("scored") and not p.get("uhd") and not ro and copy_of not in cur_sp and \
                    any(q.get("scored") for q in live if q["name"] == copy_of):
                warn = (f"<span class='fhelp warnline'>{_e(nm)} is in use (per-title copies: {_e(v)}) but has no "
                        "format scores yet and isn't ticked: tick it so the next plan scores it.</span>")
            return (f"<div class=vcopy title='{_e(f'a copy of {copy_of}, scored with it')}'>{lbl} "
                    f"<span class=mut>{_e(COPY_WORDS.get(v, 'copy'))}</span>{warn}{nh}</div>")
        idx = {p["name"]: i for i, p in enumerate(live)}
        bases = [p for p in live if not (arrtool.variant_of(p["name"]) and arrtool.base_of(p["name"]) in idx)]
        parts = []
        for p in bases:
            parts.append(box(idx[p["name"]], p))
            parts += [box(idx[c["name"]], c, p["name"]) for c in live
                      if arrtool.variant_of(c["name"]) and arrtool.base_of(c["name"]) == p["name"]]
        other = ", ".join(x for x in cur_sp if x not in names)
        # M33 (1.0.6): the field's name over it, as every other field; a Read only row keeps what is saved in a
        # hidden field (the form sends the same value) and shows no box it can't use
        oth = (f"<input type=hidden name='sp_{_e(n)}' value='{_e(other)}'>" if ro else
               # C24 (1.0.8): a real label over the field and a hint under it that stays while typing (a
               # placeholder goes away)
               f"<label class=othsp><span class=othl>Other profiles to score</span><input "
               f"name='sp_{_e(n)}' size=16 value='{_e(other)}' "
               f"aria-label='{_e(n)}: other quality profiles to score'><span class='mut fhelp othh'>Names not "
               "ticked above, comma separated</span></label>")
        if not ro and not other:
            # live review (system-17): an empty box on every row was a third of its height: one short link opens it
            # (the field still goes with the form, empty)
            oth = (f"<details class='hmore flat othadd'><summary aria-label='+ add a profile name: {_e(n)}'>+ add a "
                   f"profile name</summary>{oth}</details>")
        cell = f"<input type=hidden name='spshown~{_e(n)}' value=1>{''.join(parts)}{oth}"
    elif ro:
        cell = (f"<input type=hidden name='sp_{_e(n)}' value='{_e(', '.join(cur_sp))}'>"
                "<span class='mut fhelp'>Not read yet: see <a href='/apps'>Apps</a>.</span>")
    else:
        cell = (f"<input name='sp_{_e(n)}' size=34 value='{_e(', '.join(cur_sp))}' "
                f"placeholder='profile names, comma separated' aria-label='{_e(n)} quality profiles to score'>"
                # 6.F9: why there are no tick boxes, and where to look
                "<span class='mut fhelp'>Not read yet: see <a href='/apps'>Apps</a>. Tick boxes appear once the "
                "Apps check has read this library.</span>")
    if m.get("mode") == "tiered" and not cur_sp and not any(p.get("scored") for p in live) and not ro:
        cell += "<div><span class='pill p-find'>no profile: nothing scored</span></div>"
    if ro:
        # 5.12: a Read only library scores nothing; the pick is kept for when it is made Managed. C24 (1.0.8): the
        # pick as plain words, not grayed tick boxes that look broken; the same values go with the form as hidden
        # fields (a field that didn't would empty the saved names), and why it waits is said once over the table
        cell = ro_profiles_cell(n, cur_sp, live)
    return cell


def ro_profiles_cell(n, cur_sp, live):
    """C24 (1.0.8): a Read only row's profiles: hidden fields that send what is saved (the same names and values the
    tick boxes would) and one plain line of the picked names"""
    if live:
        names = {p["name"] for p in live}
        keep = "".join(f"<input type=hidden name='spk~{_e(n)}~{i}' value='{_e(p['name'])}'>"
                       for i, p in enumerate(live) if p["name"] in cur_sp)
        other = ", ".join(x for x in cur_sp if x not in names)
        fields = (f"<input type=hidden name='spshown~{_e(n)}' value=1>{keep}"
                  f"<input type=hidden name='sp_{_e(n)}' value='{_e(other)}'>")
        found = f" <span class=mut>· {plural(len(live), 'profile')} found</span>"
    else:
        fields = f"<input type=hidden name='sp_{_e(n)}' value='{_e(', '.join(cur_sp))}'>"
        found = " <span class=mut>· Not read yet: see <a href='/apps'>Apps</a>.</span>"
    picked = _e(", ".join(cur_sp)) if cur_sp else "<span class=mut>none picked</span>"
    return f"{fields}<div class=roprof>{picked}{found}</div>"


def libraries_saved_words(before, after):
    """5.14: after Settings → Libraries' Save, what changed for each library, in words ("radarr: language guards
    off"), in the order of the config; [] when nothing a row sets changed. Only the config files are compared"""
    def insts(c):
        i = (c or {}).get("instances") if isinstance((c or {}).get("instances"), dict) else {}
        return {n: x for n, x in i.items() if isinstance(x, dict)}

    def feats(x):
        return x.get("features") if isinstance(x.get("features"), dict) else {}
    b, a = insts(before), insts(after)
    out = []
    for n, x in a.items():
        y = b.get(n)
        if y is None:
            continue
        said = []
        if x.get("mode") != y.get("mode") or x.get("pack") != y.get("pack"):
            said.append(f"now {mode_words(x.get('mode'), x.get('ladder'), x.get('pack'))}")
        sp, sp0 = x.get("score_profiles") or [], y.get("score_profiles") or []
        if sp != sp0:
            said.append("profiles to score: " + (", ".join(str(p) for p in sp) if sp else "none"))
        lg, lg0 = feats(x).get("language_guards") is not False, feats(y).get("language_guards") is not False
        if lg != lg0:
            said.append("language guards " + ("on" if lg else "off"))
        v, v0 = _wiz_variants(feats(x)), _wiz_variants(feats(y))
        if v != v0:
            said.append("per-title copies: " + (", ".join(v) if v else "none"))
        for k in ("url", "discovery_url"):
            if (x.get(k) or "") != (y.get(k) or ""):
                said.append(f"address: {x.get(k)}" if x.get(k) else "address: the one found")
        if said:
            out.append(f"{n}: {', '.join(said)}")
    return out


def libraries_address_cell(n, u, static, found):
    """Settings → Libraries' Address cell (5.13): with a static connection the address field itself; with discovery
    the address the last Apps check read the library's API at (the fleet report's "ui"), as text, and the override field folded under "Use a different address"
    (open while one is set). The field's name and value are the ones the save reads"""
    field = (f"<input name='url_{_e(n)}' size=30 value='{_e(u)}' "
             f"aria-label='{_e(n)} {'address' if static else 'address override (blank: the one found)'}'>")
    if static:
        return field + ("" if u else "<span class='mut fhelp'>e.g. http://192.168.1.10:7878</span>")
    found = str(found or "")
    if found.startswith(("http://", "https://")):
        # the fleet report's "ui" is the base the check's client read the API from (/api/vN taken off), so this is
        # where the library answered then; until the next check it can lag an override just cleared
        # A12-lib: "(at the last Apps check)" kept whole, never "(at" left at a line's end
        # M33 (1.0.6): "at the last Apps check" is said once, over the table; here only on hover
        said = f"Found: <code title='the address it answered at, at the last Apps check'>{_e(found)}</code>"
    else:
        said = "Not read yet: see <a href='/apps'>Apps</a>"
    if u:
        said = f"Uses: <code>{_e(u)}</code> <span class=mut>(your address)</span>"
    elif found.startswith(("http://", "https://")):
        # live re-check system-17: an address found by itself is one closed line (the address on hover and inside),
        # not two lines on every library's row
        return (f"<details class=hfold><summary title='Found: {_e(found)}'>Found · use a different address</summary>"
                f"<div class=fhelp>{said}</div>{field}<span class='mut fhelp'>Blank uses the one found.</span>"
                "</details>")
    return (f"<div class=fhelp>{said}</div><details class=hfold{' open' if u else ''}><summary>Use a different "
            f"address</summary>{field}<span class='mut fhelp'>Blank uses the one found.</span></details>")


def lg_settable(i):
    """may the language guards tick box be set for this library (a config block, or settings_view's modes entry)?
    Managed and Language guards only (no pack): the packs choose their own guards"""
    i = i if isinstance(i, dict) else {}
    return i.get("mode") == "tiered" or i.get("mode") == "addon" and not i.get("pack")


def addon_off_words(blocks):
    """what Language guards only adds with the guards off, in words"""
    return ("With the guards off it adds only the Polish voice-over and language-code-tag blocks (2 formats)." if blocks
            else "With the guards off it adds nothing: Read only does the same.")


def anime_features(n, feats):
    """the one anime rule (the first start, the wizard, Settings → Libraries): a library whose name says anime gets
    the language guards and codec rules off, since dual audio and x264 10-bit are what anime releases are. Changes
    feats (a features dict) in place and returns it"""
    if _wiz_anime(n) and isinstance(feats, dict):
        feats["language_guards"] = False
        feats["codec_rules"] = False
    return feats


def managed_defaults(c, n):
    """what set_library_mode adds to library n of config c when it turns Managed with no features block: the
    example's settings for its app, without variants for a 4K library, and with the language guards and codec rules
    off for an anime one (they would refuse dual audio and x264 10-bit, the usual anime releases)"""
    i = c["instances"][n]
    app = i.get("app")
    primary = not any(isinstance(o, dict) and o.get("app") == app and o.get("primary")
                      for o in c["instances"].values())
    out = example_instance_defaults(app, primary=primary, uhd=library_is_4k(n, i))
    anime_features(n, out.get("features"))
    return out


def managed_feats(cfg, n):
    """the features library n has once it is Managed: its own block, else what set_library_mode would add"""
    i = ((cfg or {}).get("instances") or {}).get(n)
    if not isinstance(i, dict):
        return {}
    if "features" in i:
        f = i["features"] if isinstance(i["features"], dict) else {}
        if _wiz_anime(n) and i.get("mode") != "tiered":        # as set_library_mode leaves them
            f = dict(f, language_guards=False, codec_rules=False)
        return f
    try:
        return managed_defaults(cfg, n).get("features") or {}
    except (KeyError, TypeError, AttributeError):
        return {}


def read_only_now_words(n, cfg):
    """the confirm line for a managed library made Read only on Settings → Libraries (saved at once)"""
    app = APP_NAMES.get((((cfg or {}).get("instances") or {}).get(n) or {}).get("app"), "Radarr/Sonarr")
    return (f"{n} becomes Read only now: the upgrade search and other writers stop using it at their next run. Its "
            f"formats stay in {app} as they are.")


def switch_price_words(edits, svc):
    """1.3.0 (S14-4): Settings → Libraries' Save… confirm: what each library this makes Managed could download and free
    (price_words), from the last audit's files. Ranks are worked out by the plan, so this goes by codecs and says so"""
    cfg = svc.cfg or {}
    new = [e["instance"] for e in edits if e.get("mode") == "tiered" and
           ((cfg.get("instances") or {}).get(e["instance"]) or {}).get("mode") != "tiered"]
    if not new:
        return []
    try:
        snap = arrtool.read_snapshot(svc.state_dir, "snapshot-files.json.gz")
    except arrtool.SNAPSHOT_READ_ERRORS:
        snap = None
    out = []
    for n in new:
        got = arrtool.switch_price(snap, n)
        said = price_words(got, None, cfg.get("sweep")) if got else []
        out.append(f"{n}: " + (f"by the last audit, counting only its x264 files: {' '.join(said)} The plan's Estimate counts by "
                               "rank." if said else "no x264 file in the last audit that x265 could replace." if got else
                               "how many files can be replaced, and how much that downloads, isn't known: the last audit has no list "
                               "of its files. The plan's Estimate says it once the library is Managed and audited."))
    return out


def variants_left_words(f, cfg):
    """Settings → Libraries' Save… confirm: for each Managed library with per-title copies (Keep, Efficient, Lossless)
    that this form gives a type that builds none, what happens to them, in words. The config keeps features.variants
    as it was (set_library_mode leaves them), so they come back if the library turns Managed again"""
    out = []
    ladders = set((cfg or {}).get("ladders") or {})
    for n, i in sorted(((cfg or {}).get("instances") or {}).items()):
        m = (f or {}).get(f"mode_{n}")
        if m is None or not isinstance(i, dict) or i.get("mode") != "tiered":
            continue
        want = parse_kind_value(m, ladders)
        have = [v for v in _wiz_variants(i.get("features")) if v]
        if not want or want[0] == "tiered" or not have:
            continue
        app = APP_NAMES.get(i.get("app"), "Radarr/Sonarr")
        out.append(f"{n}: its per-title copies ({', '.join(have)}) aren't built once it isn't Managed. The "
                   f"setting stays saved, and the copies' quality profiles (and any title on one) stay in {app} as they "
                   "are. The copies are used again if it turns Managed.")
    return out


def small_files_edits(f, cfg):
    """Settings → Libraries' Files selects -> the changes they make: {"kind": "files", ...} for each library whose pick
    differs from the live config, value None (take a staged one out) where it matches it. Always staged, never saved at
    once: the plan shows each file it would replace"""
    out = []
    for n, i in sorted((cfg.get("instances") or {}).items()):
        v = f.get(f"files_{n}")
        if not isinstance(i, dict) or v is None:
            continue
        if v not in SMALL_FILES_NAMES:
            raise ValueError(f"{n}: pick {' or '.join(SMALL_FILES_NAMES.values())}")
        same = (v == "smallest") == small_files_on(i)
        why = "" if same or v == "best" else small_files_refusal(n, i)
        if why:
            raise ValueError(f"{n}: {why}")
        if not same and str(f.get(f"mode_{n}") or "tiered").split(":")[0] != "tiered":
            raise ValueError(f"{n}: what its files are ranked for is a Managed library's choice. Change its type or its "
                             "files, not both. Nothing was saved.")
        out.append({"kind": "files", "instance": n, "value": None if same else v})
    return out


def library_mode_edits(f, cfg):
    """Settings → Libraries' Mode selects -> the changes they make: {"kind": "mode", ...} for each library whose pick
    differs from the live config, and mode None (take a staged one out) where it matches the live config. The caller
    stages a pick of Managed (planned and applied with the rest) and saves mode "protect" (managed → Read
    only) at once, as a normal Settings save"""
    out = []
    ladders = set(cfg.get("ladders") or {})
    for n, i in sorted((cfg.get("instances") or {}).items()):
        m = f.get(f"mode_{n}")
        if not isinstance(i, dict) or m is None:
            continue
        if lib_kind(i) is None:
            raise ValueError(f"{n}: its type is changed in the file only")
        want = parse_kind_value(m, ladders)
        if want is None:
            raise ValueError(f"{n}: Read only, Language guards only, Managed with one of the ladders, Managed (4K) "
                             "or Managed (anime)")
        same = want[0] == i.get("mode") and want[2] == i.get("pack") and \
            (want[0] != "tiered" or want[1] == i.get("ladder"))
        if not same:
            why = kind_refusal(n, i, want[0], want[2], cfg)
            if why:
                raise ValueError(why)
        e = {"kind": "mode", "instance": n, "mode": None if same else want[0], "ladder": want[1]}
        if want[2] and not same:
            e["pack"] = want[2]
        out.append(e)
    return out


# the generic Settings save's confirm, by form section: (heading, button). {what} is config_mutation's own words,
# {title} the Integrations card's name, {name} the library's
SAVE_CONFIRM_WORDS = {
    "schedule": ("Save the schedule?", "Save the schedule"),
    "notify": ("Save the notification settings?", "Save the notification settings"),
    "notify_add": ("Add this notification target?", "Add the target"),
    "notify_remove": ("Remove this notification target?", "Remove the target"),
    "integration": ("Save the {title} settings?", "Save the {title} settings"),
    "integration_many": ("Save the {title} settings?", "Save the {title} settings"),
    "integration_remove": ("Remove {title} from Optimizearr?", "Remove {title}"),
    "integration_add": ("Add another {title}?", "Add another {title}"),
    "integration_server": ("Save the {title} server {server}?", "Save the {title} server"),
    "integration_server_remove": ("Remove the {title} server {server} from Optimizearr?", "Remove this server"),
    "instance_add": ("Add the library {name}?", "Add the library"),
    "instance_add_many": ("Add these libraries?", "Add the libraries"),
    "instance_remove": ("Remove the library {name} from Optimizearr?", "Remove the library"),
    "general": ("Save {what}?", "Save {what}"),
    "job_on": ("Turn on the {job} job?", "Turn it on and run it"),
    "connection": ("Save the connection?", "Save the connection"),
    "storage_folders": ("Save the folders?", "Save the folders"),
    "mover_pause": ("Save mover pause's settings?", "Save mover pause's settings"),
    "space_pause": ("Save space pause's settings?", "Save space pause's settings"),
    "category_moves": ("Save the category rules?", "Save the category rules"),
    "cloudflare": ("Change the Cloudflare cache?", "Save the Cloudflare cache"),
    "start_jobs": ("Start the jobs?", "Start the jobs"),
    "sweep_on": ("Turn the upgrade search on?", "Turn it on"),
    "host_guards": ("Save the safety checks?", "Save the safety checks"),
    "ls_libraries": ("Save the Leaving Soon libraries?", "Save the Leaving Soon libraries"),
}
# What happens, for the sections whose own words (config_mutation's) are a name, not a sentence; the rest say
# config_mutation's sentence
SAVE_CONFIRM_DOES = {
    "schedule": "This saves the schedule in Optimizearr's own settings: when each job runs, and which ones are on.",
    "notify": "This saves the status page address, the digest time and the quiet hours in Optimizearr's own settings.",
    "integration": "This saves the {title} card of Settings → {card_tab} in Optimizearr's own settings.",
    "integration_many": "This saves the {title} card of Settings → Integrations in Optimizearr's own settings.",
    "general": "This saves {what} in Optimizearr's own settings.",
    # 6.12 / 7.F9: one plain sentence each (the URL is a secret on Keys, never in the settings)
    "notify_add": "Optimizearr will send to {what}. Its URL is a secret, so it is never saved in the settings file. Paste "
                  "it below, and it is kept in Optimizearr's saved keys.",
    "notify_remove": "Optimizearr stops sending to {what}. What was saved for it on Settings → Keys (its URL or "
                     "token) stays there: if you add the same kind of target again (with the same name, if you gave it one of your own), the saved value is used. Remove it there if you don't "
                     "want it kept. The service itself "
                     "(its channel or topic) is not touched.",
    "host_guards": "This saves which safety checks the upgrade search waits for, in Optimizearr's own settings.",
}


def save_confirm_words(f, what):
    """(heading, button) of the generic Settings save's confirm for this form and config_mutation's words: named after
    what it saves, never the bare "Save these settings?" / "Save" when the section is known"""
    head, button = SAVE_CONFIRM_WORDS.get((f or {}).get("section"), ("Save these settings?", "Save the settings"))
    vals = save_confirm_vals(f, what)
    return head.format(**vals), button.format(**vals)


def save_confirm_vals(f, what):
    """the names SAVE_CONFIRM_WORDS and SAVE_CONFIRM_DOES fill in, from the form's checked fields"""
    f = f if isinstance(f, dict) else {}
    block = f.get("block")
    return {"title": (INTEGRATION_EDITORS.get(block) or ("the integration",))[0] if block else "the integration",
            # 3.F9: a Rules card is saved from Settings → Rules, not Integrations
            "card_tab": "Rules" if block in RULE_CARDS else "Integrations",
            "name": str(f.get("new_name") or f.get("instance") or "this library"),
            "server": str(f.get("server") or "")[:40] if SERVER_FIELD_RX.match(str(f.get("server") or "")) else "",
            "job": job_label(f.get("job"))[0] if f.get("job") else "this",
            "what": str(what or "the settings").split(";")[0]}


def remove_library_keeps(name, cfg):
    """Remove… (a library): what stays in the arr, for a library a plan has written to (not Read only), or "" """
    i = ((cfg or {}).get("instances") or {}).get(name) if isinstance((cfg or {}).get("instances"), dict) else None
    if not isinstance(i, dict) or i.get("mode") in (None, "protect"):
        return ""
    app = APP_NAMES.get(i.get("app"), "Radarr/Sonarr")
    return (f"{_e(name)}'s formats and scores stay in {_e(app)} and keep working: Optimizearr only stops looking "
            "after them. To roll them back first, press Restore… for this library on <a href='/backups'>Undo an "
            "apply</a> (its confirm shows what it changes), then remove the library.")


def page_host_lost_html(host, cfg, mutate):
    """1.3.0 (F17-4): the confirm's red line when this save makes the page refuse the address it was opened at (host: the
    request's Host header), with the way back in; "" when it doesn't"""
    def names(c):
        sv, con = c.get("service"), c.get("connection")
        con = str((con if isinstance(con, dict) else {}).get("host") or "").lower()
        hosts = (sv if isinstance(sv, dict) else {}).get("allowed_hosts")
        hosts = [str(h).strip().lower().rstrip(".") for h in hosts if h] if isinstance(hosts, list) else []
        return {"localhost", *hosts, *([con] if con else [])}, con
    new = copy.deepcopy(cfg or {})
    try:
        mutate(new)
    except (KeyError, TypeError, ValueError, AttributeError, IndexError):
        return ""                                    # the save itself says what is wrong
    if not host_allowed(host, names(cfg or {})[0]) or host_allowed(host, names(new)[0]):
        return ""
    con = names(new)[1]
    try:
        at = f" ({ipaddress.ip_address(con)})"
    except ValueError:
        at = ""
    return (f"<section class=bad id=host-lost><p><b>You have this page open at {_e(urllib.parse.urlsplit('//' + host).hostname)}. After "
            f"this save it no longer opens there.</b> Open it at your server's IP address{_e(at)} with the page's port instead. "
            "To keep this address, press Cancel and leave its name in Other host names.</p></section>")


def bulk_remove_starts(cfg, mutate):
    """1.3.0 (F17-5): the confirm's line when this save writes the first queue cleaning rule, which also offers the Queue
    page's bulk Remove (Service.queue_bulk_off); [] when it doesn't"""
    new = copy.deepcopy(cfg or {})
    try:
        mutate(new)
    except (KeyError, TypeError, ValueError, AttributeError, IndexError):
        return []
    return ["The Queue page then also offers its bulk button, Remove the flagged downloads…: it comes with the first rule "
            "you save. It removes nothing by itself and asks first, each time."] \
        if new.get("queue_clean") and not (cfg or {}).get("queue_clean") else []


def save_confirm_page(f, what, diff, ch, keys_going, mode_edits, cfg=None):
    """(body, keyword slots) of the generic Settings save's confirm: what it saves, what stays (the arrs and the files:
    a save writes only Optimizearr's own settings), the undo (Config backups' Roll back…), the config keys in the
    Details fold. cfg: the live config (what a removed library leaves in its arr)"""
    sec = (f or {}).get("section")
    does = (_e(SAVE_CONFIRM_DOES[sec].format(**save_confirm_vals(f, what))) if sec in SAVE_CONFIRM_DOES
            else f"{_e(sentence(what))}.")
    if sec == "instance_remove":
        does += " No job reads it again."
    staged = any(e.get("mode") is not None for e in mode_edits or [])
    ranked = any(e.get("kind") == "files" and e.get("value") for e in mode_edits or [])
    keeps = (f"Radarr, Sonarr and your files. {'A change of type' if staged else 'What its files are ranked for'} is staged "
             "on Changes instead: nothing is changed to them until you plan and Apply." if staged or ranked else
             "Radarr, Sonarr, your other apps and your files: this save changes nothing in them.")
    if sec == "instance_remove" and remove_library_keeps(f.get("instance"), cfg):
        keeps += " " + remove_library_keeps(f.get("instance"), cfg)
    undo = ("<a href='/settings?tab=general#config-backups'>Settings → General → Config backups</a> → Roll back… "
            "puts the settings back as they were before this save.")
    if sec == "notify_add":
        undo = ("press Remove… on its row under <a href='/settings?tab=notifications#notify-targets'>Settings → "
                f"Notifications</a>. {CONFIG_BACKUPS_LINK} → Roll back… works too.")
    if sec == "notify_remove":
        undo = ("add it again under <a href='/settings?tab=notifications#notify-targets'>Settings → Notifications → "
                "Add a notification target</a> (the same kind of target uses what it saved on Keys again), or use "
                f"{CONFIG_BACKUPS_LINK} → Roll back….")
    if sec == "schedule":                # the same undo as the danger confirm a Schedule save can get
        undo = SCHEDULE_UNDO[0].upper() + SCHEDULE_UNDO[1:]
    if keys_going:
        undo += (" The removed saved " + ("key isn't" if len(keys_going) == 1 else "keys aren't") + " in that "
                 "backup: save " + ("it" if len(keys_going) == 1 else "them") + " again on Settings → Keys.")
    detail = ("<p class=mut>The config keys this save changes (the old file is kept in "
              "<code>state/config-backups</code>):</p><ul>" + "".join(f"<li><code>{_e(x)}</code></li>" for x in ch)
              + "</ul>") if ch else None
    return (f"<h2>{_e(save_confirm_words(f, what)[0])}</h2>{diff}",
            {"does": does, "keeps": keeps, "undo": undo, "detail": detail})


def target_sends_words(t):
    """7.F4: what a notification target gets, in words ("Everything", "High alerts only", a Leaving Soon one)"""
    if isinstance(t.get("requester"), str):
        return "only the Leaving Soon notice for " + t["requester"]         # no_names knows these words
    if target_only(t) is not None:
        return "only Leaving Soon, for the household"
    return "High alerts only" if t.get("min_level") == "high" else "Everything"


def target_words(t):
    """"Discord notification target that sends everything": a target named by its type and what it gets"""
    kind = str(t.get("type") or "ntfy").lower()
    sends = target_sends_words(t)
    sends = {"Everything": "everything", "High alerts only": "high alerts only"}.get(sends, sends)
    return f"{NOTIFY_TYPE_WORDS.get(kind, kind)} notification target that sends {sends}"


def notify_added_words(f, rows=None):
    """3.15: the flash after Add target…: the next step (paste its URL on Keys), and the link to that variable's row
    (the fix key "key:<VARIABLE>"); a target with no URL to paste (Pushover, Telegram) says to paste its token
    and user key or bot token instead. rows (R3): the Keys rows after the save; a variable already saved (a removed
    target's, used again) or set in the container needs no paste. -> (message, fix key)"""
    kind = str(f.get("type") or "")
    name = NOTIFY_TYPE_WORDS.get(kind, kind)
    have = {r.get("env") for r in rows or () if isinstance(r, dict) and r.get("state") in ("saved", "env")}
    f = {k: ("" if k.endswith("_env") and str(v or "").strip() in have else v) for k, v in f.items()}
    env = str(f.get("url_env") or "").strip()
    if env and _FLASH_KEY_RX.match("key:" + env):
        what = {"discord": "webhook URL", "slack": "webhook URL", "webhook": "webhook URL", "gotify": "server address",
                "ntfy": "topic URL", "apprise": "Apprise address"}.get(kind, "URL")
        return f"Added. Next: paste your {name} {what} on Keys →", "key:" + env
    tok = str(f.get("token_env") or f.get("urls_env") or "").strip()
    if tok and _FLASH_KEY_RX.match("key:" + tok):
        more = " (another value follows on its row)" if kind in ("pushover", "telegram") else ""
        return f"Added. Next: paste your {name} token on Keys{more} →", "key:" + tok
    return f"Added the {name} target. Press Send test on its row to try it.", "notify_test"


def notify_add_words(kind, t, household, details):
    """Add target…'s confirm line: what the target will get, said truthfully. Leaving Soon only and For one requester
    both send the titles (details on) whatever the details box says; with both set the requester one applies"""
    w = f"a {NOTIFY_TYPE_WORDS.get(kind, kind)} notification target"
    if t.get("requester"):
        w += (f" that gets only {t['requester']}'s Leaving Soon notice, with the titles they requested (titles and "
              "details are sent" + (" although the details box is unticked" if not details else "") + ")")
        if household:
            w += (". Leaving Soon only for the household was ticked too: the requester choice applies, so this "
                  "target doesn't get the household notice")
    elif household:
        w += (" that gets only Leaving Soon's household notice, with the titles entering the collection (titles and "
              "details are sent" + (" although the details box is unticked" if not details else "") + ")")
    elif details:
        w += " that gets titles and details"
    return w


# 1.1.2 (the owner's decision of 2026-12-21, item 11): the Schedule form saves only what was changed on it. Each job's
# fields (on, when, the apply tick, the time limit, posters a night) are compared with the config the form was drawn
# from, and a job's key is written only when its field differs; every other key stays exactly as the file has it.
# The form carries sched_seen, the fingerprint of the keys it shows (schedule_seen): a config changed since (another
# tab, a Turn on… elsewhere, a hand edit) is refused in words, at the confirm and again under the save's lock
SCHEDULE_SEEN_RX = re.compile(r"^[0-9a-f]{16}\Z")
SCHEDULE_SWEEP_KEYS = ("quiet_hours", "batch", "pause", "max_searches_per_day", "skip_file_only", "library_priority",
                       "lanes", "own_score_under", "root_free_margin_gb", *arrtool.SWEEP_HOLDS.values())
SCHEDULE_STALE = ("The schedule changed since this page was opened (another tab, a button elsewhere, or the config "
                  "file). Nothing was saved: open Settings → Schedule again and make your change there.")


def schedule_seen(cfg):
    """the fingerprint of the config keys the Schedule form shows (service.jobs and its sweep keys), as the file has
    them"""
    cfg = cfg if isinstance(cfg, dict) else {}
    sv = cfg.get("service") if isinstance(cfg.get("service"), dict) else {}
    sw = cfg.get("sweep") if isinstance(cfg.get("sweep"), dict) else {}
    raw = json.dumps({"jobs": sv.get("jobs"), "sweep": {k: sw.get(k) for k in SCHEDULE_SWEEP_KEYS}},
                     sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _sched_on(n, spec):
    """whether job n is on, as the form shows it (the upgrade search only when set true; any other job unless set
    false)"""
    spec = spec if isinstance(spec, dict) else {}
    return spec.get("enabled") is True if n == "sweep" else spec.get("enabled") is not False


def config_mutation(f, cfg):
    """a Settings form -> (mutate(cfg), what), checked here; service_config and the model check the result"""
    sec = f.get("section")
    if sec == "ls_delete":
        return ls_delete_mutation(f, cfg)
    if sec == "ls_libraries":
        return ls_libraries_mutation(f, cfg)
    if sec == "quarantine_on":
        return quarantine_on_mutation(f, cfg)
    if sec == "report_only":
        return report_only_mutation(f, cfg)
    if sec == "ignored_downloads":
        return ignored_downloads_mutation(f, cfg)
    if sec == "host_guards":
        return host_guards_mutation(f, cfg)
    if sec == "writer_switch":
        return writer_switch_mutation(f, cfg)
    if sec == "ro_exceptions":
        return ro_exceptions_mutation(f, cfg)
    if sec == "library_language":
        return library_language_mutation(f, cfg)
    if sec == "schedule":
        if "sched_seen" in f and str(f.get("sched_seen")) != schedule_seen(cfg):
            raise ValueError(SCHEDULE_STALE)
        cur = service_config(cfg)["jobs"]
        # each job's fields as the form sent them: only the ones that differ from cur (the config the form was drawn
        # from) are written below
        form = {}
        for n in ["sweep"] + list(JOB_ORDER):
            if n not in cur:
                continue
            e = cur.get(n) or {}
            got = {"enabled": f.get(f"en_{n}") == "on"}
            if n != "sweep" and f"kind_{n}" in f:
                got["timing"] = schedule_timing(n, f, e)
            if n == "leaving-soon" and got["enabled"] and e.get("enabled") is not True and ls_needs_server(cfg):
                raise ScheduleFieldError(ls_needs_server(cfg), n)
            if n == "queue-clean":
                got["apply"] = f.get("qc_apply") == "on"
            if n in APPLY_TICK and f.get(f"apshown_{n}") == "1":
                got["apply"] = f.get(f"ap_{n}") == "on"
            if n != "sweep":
                lim_do, lim_v = job_limit_form(n, f, e)
                if lim_do in ("set", "drop"):
                    got["timeout_min"] = lim_v
            if n == "posters" and f.get("po_shown") == "1":
                raw = f.get("po_per_night", "").strip()
                if raw and not (re.match(r"^\d{1,5}\Z", raw) and 1 <= int(raw) <= arrtool.POSTER_RUN_CAP):
                    raise ScheduleFieldError(f"New posters a night: a whole number from 1 to "
                                             f"{arrtool.POSTER_RUN_CAP}, or leave it blank.", n)
                got["per_night"] = int(raw) if raw else None
            form[n] = got
        pace = sweep_pace_form(f, cfg)
        lanes = sweep_lanes_form(f, cfg)

        def job_changes(n, got, e):
            """-> {key: value or None (take the key out)} for the fields of job n that differ from e (its merged
            config); {} when the form left it as it was"""
            d = DEFAULTS["jobs"].get(n) or {}
            out = {}
            if got["enabled"] != _sched_on(n, e):
                out["enabled"] = None if got["enabled"] == _sched_on(n, d) else got["enabled"]
            if "timing" in got:
                now_t = {k: e[k] for k in TIMING_KEYS if k in e}
                if got["timing"] != now_t:
                    for k in TIMING_KEYS:
                        out[k] = None
                    if got["timing"] != {k: d[k] for k in TIMING_KEYS if k in d}:
                        out.update(got["timing"])
            if "apply" in got and got["apply"] != bool(e.get("apply")):
                out["apply"] = None if got["apply"] == bool(d.get("apply")) else got["apply"]
            if "timeout_min" in got:
                out["timeout_min"] = got["timeout_min"]
            if "per_night" in got and got["per_night"] != e.get("per_night"):
                out["per_night"] = got["per_night"]
            return out

        def mutate(c):
            if "sched_seen" in f and str(f.get("sched_seen")) != schedule_seen(c):
                raise ValueError(SCHEDULE_STALE)
            merged = service_config(c)["jobs"]
            if pace or lanes:
                sw = c.get("sweep") if isinstance(c.get("sweep"), dict) else {}
                for k, x in pace.items():
                    if x is None:
                        sw.pop(k, None)
                    else:
                        sw[k] = x
                if lanes:
                    # only the fix lanes the form changed: the other lanes (and any _comment) stay as written
                    lv = sw.get("lanes") if isinstance(sw.get("lanes"), dict) else {}
                    for k, x in lanes.items():
                        if x is None:
                            lv.pop(k, None)
                        else:
                            lv[k] = x
                    if lv:
                        sw["lanes"] = lv
                    else:
                        sw.pop("lanes", None)
                if sw or "sweep" in c:
                    c["sweep"] = sw
            changes = {n: ch for n, got in form.items() for ch in [job_changes(n, got, merged.get(n) or {})] if ch}
            if not changes:
                return
            sv = c.setdefault("service", {})
            jobs = sv.setdefault("jobs", {})
            for n, ch in changes.items():
                keep = dict(jobs.get(n)) if isinstance(jobs.get(n), dict) else {}
                for k, x in ch.items():
                    if x is None:
                        keep.pop(k, None)
                    else:
                        keep[k] = x
                if keep:
                    jobs[n] = keep
                else:
                    jobs.pop(n, None)
            if not jobs:
                sv.pop("jobs")
        return mutate, "schedule"
    if sec == "notify":
        base, dig, qh = f.get("base_url", "").strip(), typed_hhmm(f.get("digest_at", "")), f.get("quiet_hours", "").strip()
        typed_url_check("status page address", base, (cfg.get("notify") or {}).get("base_url"))
        if base and not _url_ok(base):
            raise ValueError("status page address: an http(s) address such as http://192.168.1.10:8484")
        if dig and not _HHMM.match(dig):
            raise ValueError("digest: a time like 0800 or 08:00 (24-hour clock)")
        if qh and not re.match(r"^([01]?\d|2[0-3]):[0-5]\d-([01]?\d|2[0-3]):[0-5]\d\Z", qh):
            raise ValueError("quiet hours: two times, as 22:00-07:00")
        if quiet_never(qh) and qh != str((cfg.get("notify") or {}).get("quiet_hours") or ""):
            raise ValueError(f"quiet hours: {QUIET_NEVER_WORDS}")

        dig_off = f.get("digest_shown") == "1" and f.get("digest_on") != "on"
        if f.get("digest_shown") == "1" and not dig_off and not dig:
            raise ValueError("digest: type a time like 08:00, or untick Send a daily digest")
        # 1.3.0 (F17-8): the weekly report's day and time, checked by the sender's own rule (weekly_when_words)
        week = ""
        if "weekly_day" in f or "weekly_time" in f:
            day, at = str(f.get("weekly_day") or "").lower(), typed_hhmm(f.get("weekly_time", ""))
            if day or at:
                if day not in WEEKDAY_WORDS or not _HHMM.match(at):
                    raise ValueError("weekly report: pick a day and type a time like 0900 or 09:00 (24-hour clock)")
                week = f"{day.title()} {at}"

        def mutate(c):
            # only what the owner changed: a field equal to what the file already says (or to its default, when
            # the file has none) is left out, so an untouched save writes nothing and says "Nothing to save"
            cur = c.get("notify") if isinstance(c.get("notify"), dict) else {}
            want = {}
            if base != str(cur.get("base_url") or ""):
                want["base_url"] = base
            if qh != str(cur.get("quiet_hours") or ""):
                want["quiet_hours"] = qh
            if dig_off:
                if cur.get("digest_at") != DIGEST_OFF:
                    want["digest_at"] = DIGEST_OFF
            elif dig and dig != str(cur.get("digest_at") or "08:00"):
                want["digest_at"] = dig
            if week and weekly_when_words(week) != weekly_when_words(cur.get("weekly_at")):
                want["weekly_at"] = week
            if want:
                if not isinstance(c.get("notify"), dict):       # a hand-edited "notify": null starts fresh
                    c["notify"] = {}
                c["notify"].update(want)
        return mutate, "notifications"
    if sec == "notify_add":
        kind, env, lvl = f.get("type"), f.get("url_env", "").strip(), f.get("min_level", "low")
        if kind not in NOTIFY_TYPES:
            raise ValueError(f"type: one of {', '.join(NOTIFY_TYPES)}")
        if kind in TARGET_NO_URL:
            if env:
                raise ValueError(f"variable for the URL: a {kind} target has none (its address is {kind}'s own)")
        elif not env:
            # R3: the name is made for the owner (DISCORD_URL, or DISCORD_2_URL when that one is used)
            env = free_key_env(cfg, f"{kind.upper()}_URL")[0]
        elif not arrtool._ENV_NAME.match(env) or arrtool._ENV_DENY.match(env):
            raise ValueError(f"URL variable: capital letters, digits and _ (such as {kind.upper()}_URL)")
        if lvl not in ("low", "high"):
            raise ValueError("send: everything or high alerts only")
        t = {"type": kind, "min_level": lvl}
        if env:
            t["url_env"] = env
        used = {env} if env else set()
        for k in ("token_env", "urls_env", "user_env"):
            x = f.get(k, "").strip()
            if not x:
                continue
            if k not in TARGET_TYPE_VARS.get(kind, ()):
                takes = sorted(NOTIFY_TYPE_WORDS.get(ty, ty) for ty, ks in TARGET_TYPE_VARS.items() if k in ks)
                raise ValueError(f"{TARGET_VAR_WORDS[k]}: for a {' or '.join(takes)} target only")
            if not arrtool._ENV_NAME.match(x) or arrtool._ENV_DENY.match(x) or x in used:
                raise ValueError(f"{TARGET_VAR_WORDS[k]}: capital letters, digits and _, and not a variable the "
                                 "target already uses")
            used.add(x)
            t[k] = x
        # one variable, one consumer: a token or URL saved for a variable another target, an app or a library
        # already reads would be sent here too (and theirs here)
        for k, sfx in (("url_env", "URL"), ("token_env", "TOKEN"), ("urls_env", "URLS"), ("user_env", "USER")):
            if t.get(k):
                why = key_env_taken(cfg, t[k], f"the {NOTIFY_TYPE_WORDS.get(kind, kind)} target",
                                    dflt=f"{kind.upper()}_{sfx}", blank=False)
                if why:
                    raise ValueError(why)
        for k in TARGET_NEEDS.get(kind, ()):
            if k not in t:
                # R3: a secret the type can't do without gets its name made too (GOTIFY_TOKEN, PUSHOVER_USER)
                x = free_key_env(cfg, f"{kind.upper()}_{ {'token_env': 'TOKEN', 'user_env': 'USER'}.get(k, 'KEY')}",
                                 taken=used)[0]
                used.add(x)
                t[k] = x
            if k not in t:
                raise ValueError(f"{TARGET_VAR_WORDS[k]}: a {NOTIFY_TYPE_WORDS.get(kind, kind)} target needs it "
                                 f"(such as {kind.upper()}_{TARGET_VAR_WORDS[k].split()[0].upper()})")
        cid = f.get("chat_id", "").strip()
        if kind == "telegram":
            if not TELEGRAM_CHAT_RX.match(cid):
                raise ValueError("chat id: a number (a group's starts with -) or @channelname")
            t["chat_id"] = cid
        elif cid:
            raise ValueError("chat id: for a telegram target only")
        if f.get("details") == "on":
            t["details"] = True
        if f.get("household") == "on":
            t["only"], t["details"] = ["leaving soon"], True
        req = f.get("requester", "").strip()
        if req:
            if len(req) > 100 or has_line_break_or_control(req):
                raise ValueError("requester: a Seerr user name, at most 100 characters")
            t["requester"], t["details"] = req, True
            t.pop("only", None)
        if kind == "discord" and f.get("embeds") == "on":
            t["embeds"] = True

        def mutate(c):
            if not isinstance(c.get("notify"), dict):           # a hand-edited "notify": null starts fresh
                c["notify"] = {}
            n = c["notify"]
            ts = n.get("targets") if isinstance(n.get("targets"), list) else []
            n["targets"] = ts + [t]
        return mutate, notify_add_words(kind, t, f.get("household") == "on", f.get("details") == "on")
    if sec == "notify_remove":
        i = _int(f.get("index", -1))
        ts = (cfg.get("notify") or {}).get("targets") or []
        if not 0 <= i < len(ts):
            raise ValueError("no such notification target")

        gone = ts[i] if isinstance(ts[i], dict) else {}

        def mutate(c):
            del c["notify"]["targets"][i]
        return mutate, "the " + target_words(gone)
    if sec == "integration":
        return integration_mutation(f, cfg)
    if sec == "integration_many":
        return integration_many_mutation(f, cfg)
    if sec == "integration_remove":
        return integration_remove_mutation(f, cfg)
    if sec == "integration_add":
        return integration_add_mutation(f, cfg)
    if sec == "integration_server":
        return integration_server_mutation(f, cfg)
    if sec == "integration_server_remove":
        return integration_server_remove_mutation(f, cfg)
    if sec == "instance_add":
        return instance_add_mutation(f, cfg)
    if sec == "instance_add_many":
        return instance_add_many_mutation(f, cfg)
    if sec == "instance_remove":
        return instance_remove_mutation(f, cfg)
    if sec == "general":
        # a field naming a library the config doesn't have (taken out by hand since the page was drawn) is refused,
        # never dropped without a word
        insts_ = cfg.get("instances") if isinstance(cfg.get("instances"), dict) else {}
        for k in f:
            k = str(k)
            n = next((k[len(p):] for p in ("url_", "mode_", "files_", "sp_") if k.startswith(p)), None)
            if n is None and k.split("~", 1)[0] in ("vkshown", "lgshown", "llshown", "spshown") and "~" in k:
                n = k.split("~", 1)[1]
            if n is not None and not isinstance(insts_.get(n), dict):
                raise ValueError(f"{n} is not in the config any more (changed since this page was drawn): reload "
                                 "the page; nothing was changed")
        # the Libraries tab posts this section without the host names: they are left as they are
        hosts = None if "allowed_hosts" not in f else \
            [h.strip().lower().rstrip(".") for h in re.split(r"[\s,]+", f.get("allowed_hosts", "")) if h.strip()]
        for h in hosts or ():
            if not _HOST_RX.match(h):
                raise ValueError(f"host name: {h[:60]!r} isn't one (letters, digits, dots and dashes)")
        static = ((cfg.get("connection") or {}).get("method") or "static") == "static"
        key = "url" if static else "discovery_url"
        urls = {}
        for n, i in (cfg.get("instances") or {}).items():
            if isinstance(i, dict) and f"url_{n}" in f:
                u = f[f"url_{n}"].strip().rstrip("/")
                typed_url_check(f"{n}'s address", u, i.get(key))
                if u and not _url_ok(u):
                    raise ValueError(f"{n}: an http(s) address such as http://192.168.1.10:7878")
                if static and not u:
                    raise ValueError(f"{n}: needs an address")
                urls[n] = u

        modes = {}
        ladders = set(cfg.get("ladders") or {})
        for n, i in (cfg.get("instances") or {}).items():
            m = f.get(f"mode_{n}")
            if not isinstance(i, dict) or m is None:
                continue
            if lib_kind(i) is None:
                raise ValueError(f"{n}: its type is changed in the file only")
            k = parse_kind_value(m, ladders)
            if k is None:
                raise ValueError(f"{n}: Read only, Language guards only, Managed with one of the ladders, Managed (4K) "
                                 "or Managed (anime)")
            # the same refusals as the wizard and the staged pick: no 1080p ladder on 4K, the 4K pack only on 4K, a
            # ladder for the guards (Language guards only and the packs build them from one)
            if (k[0], k[2]) != (i.get("mode"), i.get("pack")) or k[0] == "tiered" and k[1] != i.get("ladder"):
                why = kind_refusal(n, i, k[0], k[2], cfg)
                if why:
                    raise ValueError(why)
            modes[n] = k
        # a first start's library only (the wizard's Save): any other pick is staged before it gets here
        smalls = {}
        for n, i in (cfg.get("instances") or {}).items():
            v = f.get(f"files_{n}")
            if not isinstance(i, dict) or v is None:
                continue
            work = {"instances": {n: copy.deepcopy(i)}, "ladders": cfg.get("ladders")}
            if n in modes:
                set_library_mode(work, n, *modes[n])
            if v not in SMALL_FILES_NAMES:
                raise ValueError(f"{n}: pick {' or '.join(SMALL_FILES_NAMES.values())}")
            if (v == "smallest") != small_files_on(i):
                set_small_files(work, n, v)              # refused here, in words, before anything is saved
                smalls[n] = v
        sps, lgs, lls, vks = {}, {}, {}, {}
        for n, i in (cfg.get("instances") or {}).items():
            if not isinstance(i, dict):
                continue
            if f.get(f"vkshown~{n}") == "1":
                # Settings → Libraries' Keep / Efficient tick boxes, for a Managed non-4K library: judged by the type
                # this save gives it. A type change that leaves no copies here keeps features.variants as it was
                saving = dict(i, mode=modes[n][0], ladder=modes[n][1], pack=modes[n][2]) if n in modes else i
                vwhy = variants_settable(n, saving)
                if vwhy and not (n in modes and not variants_settable(n, i)):
                    raise ValueError(f"{n}: {vwhy}")
            if f.get(f"vkshown~{n}") == "1" and not vwhy:
                got = [str(f.get(f"vk~{n}~{k}") or "") for k in range(len(VARIANT_BOXES))]
                if any(x and x not in VARIANT_BOXES for x in got):
                    raise ValueError(f"{n}: per-title copies are Keep and Efficient")
                vks[n] = [v for v in VARIANT_BOXES if v in got]
            if f.get(f"llshown~{n}") == "1":
                # the wizard's Lossless tick box, for a managed non-4K library
                if i.get("mode") != "tiered":
                    raise ValueError(f"{n}: the Lossless copy is set for a managed library only")
                if i.get("features") is not None and not isinstance(i.get("features"), dict):
                    raise ValueError(f"{n}: its features block is changed in the file only")
                if f.get(f"ll~{n}") == "on" and library_is_4k(n, i):
                    raise ValueError(f"{n}: a 4K library gets no Lossless copy")
                lls[n] = f.get(f"ll~{n}") == "on"
            if f.get(f"lgshown~{n}") == "1":
                if not lg_settable(i):
                    raise ValueError(f"{n}: language guards are set for a Managed or Language guards only library "
                                     "only")
                if i.get("features") is not None and not isinstance(i.get("features"), dict):
                    raise ValueError(f"{n}: its features block is changed in the file only")
                lgs[n] = f.get(f"lg~{n}") == "on"
            picked = f.get(f"spshown~{n}") == "1"
            if f"sp_{n}" not in f and not picked:
                continue
            boxes = [str(f[k]).strip() for k in sorted(f) if k.startswith(f"spk~{n}~")
                     and re.fullmatch(r"\d{1,2}", k[len(f"spk~{n}~"):])] if picked else []
            names = list(dict.fromkeys(boxes + [x.strip() for x in f.get(f"sp_{n}", "").split(",") if x.strip()]))
            for x in names:
                if len(x) > 100 or any(ord(ch) < 32 or ord(ch) == 127 for ch in x):
                    raise ValueError(f"{n}: quality profile names, separated by commas")
            if len(names) > 20:
                raise ValueError(f"{n}: at most 20 quality profiles")
            sps[n] = names
        host = f.get("conn_host")
        if host is not None:
            host = host.strip()
            if host and not _HOST_RX.match(host.lower()):
                raise ValueError("server address: a host name or IP address")
        seeded_done = f.get("seeded_done") == "on"      # sent by the wizard's Save (the page has Start the jobs)
        theme = f.get("ui_theme")
        if theme is not None and theme not in UI_THEMES:
            raise ValueError("theme: dark, light or auto")
        # the update check's tick box: only a form that showed it (General) changes it; Libraries leaves it alone
        upd = (f.get("update_check") == "on") if f.get("update_check_shown") == "1" else None

        def mutate(c):
            sv = c.setdefault("service", {})
            if hosts:
                sv["allowed_hosts"] = hosts
            elif hosts is not None:
                sv.pop("allowed_hosts", None)
            if theme == "dark":
                sv.pop("ui_theme", None)            # the default: not written
            elif theme:
                sv["ui_theme"] = theme
            if upd:
                sv["update_check"] = True
            elif upd is False:
                sv.pop("update_check", None)        # the default (off): not written
            if not sv:
                c.pop("service")
            for n, u in urls.items():
                if u:
                    c["instances"][n][key] = u
                else:
                    c["instances"][n].pop(key, None)
            for n, (mode, lad, pack) in modes.items():
                set_library_mode(c, n, mode, lad, pack)
            for n, v in smalls.items():
                set_small_files(c, n, v)
            for n, names in sps.items():
                if names or "score_profiles" in c["instances"][n]:
                    c["instances"][n]["score_profiles"] = names
            for n, on in lls.items():
                feats = c["instances"][n].setdefault("features", collections.OrderedDict())
                vs = [v for v in _wiz_variants(feats) if v != "Lossless"] + (["Lossless"] if on else [])
                if vs:
                    feats["variants"] = vs
                else:
                    feats.pop("variants", None)
            for n, want in vks.items():
                feats = c["instances"][n].get("features")
                have = _wiz_variants(feats)
                if {v for v in have if v in VARIANT_BOXES} == set(want):
                    continue                             # as it is: the order in the file stays too
                vs = [v for v in have if v not in VARIANT_BOXES] + want
                feats = c["instances"][n].setdefault("features", collections.OrderedDict())
                if vs:
                    feats["variants"] = vs
                else:
                    feats.pop("variants", None)
            for n, on in lgs.items():
                feats = c["instances"][n].get("features")
                if on:                                   # the default: not written (an explicit true stays as it is)
                    if isinstance(feats, dict) and feats.get("language_guards") is False:
                        feats.pop("language_guards", None)
                else:
                    c["instances"][n]["features"] = dict(feats if isinstance(feats, dict) else {},
                                                         language_guards=False)
            if host is not None and isinstance(c.get("connection"), dict):
                c["connection"]["host"] = host
            if seeded_done:
                c.pop("_seeded_by", None)
        # name what this form holds (General's theme alone is not "the libraries")
        cur_sv = (cfg or {}).get("service") if isinstance((cfg or {}).get("service"), dict) else {}
        cur_theme = cur_sv.get("ui_theme") if cur_sv.get("ui_theme") in UI_THEMES else "dark"
        cur_hosts = [str(h) for h in cur_sv.get("allowed_hosts") or []] if isinstance(cur_sv.get("allowed_hosts"),
                                                                                       list) else []
        theme_words = {"dark": "dark (default)", "light": "light", "auto": "auto (follows the browser)"}
        parts = (["the libraries"] if urls or modes or smalls or sps or lgs or lls or vks else []) + \
            ([f"the theme ({theme_words[cur_theme]} → {theme_words[theme]})"]
             if theme is not None and theme != cur_theme else []) + \
            (["the host names"] if hosts is not None and hosts != cur_hosts else []) + \
            (["the update check"] if upd is not None and
             upd != bool(((cfg or {}).get("service") or {}).get("update_check")) else []) + (["the server address"] if host is not None else [])
        return mutate, (", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else
                        parts[0] if parts else "the libraries and general settings")
    if sec == "job_on":
        n = f.get("job")
        if not turn_on_ok(n):
            raise ValueError("only a job that only reads can be turned on from its page")

        def mutate(c):
            jobs = c.setdefault("service", {}).setdefault("jobs", {})
            spec = dict(jobs.get(n) if isinstance(jobs.get(n), dict) else {})
            if (DEFAULTS["jobs"].get(n) or {}).get("enabled") is False:
                spec["enabled"] = True
            else:
                spec.pop("enabled", None)
            if spec:
                jobs[n] = spec
            else:
                jobs.pop(n, None)
        return mutate, f"turn on the {job_label(n)[0]} job ({n}) and run it once now"
    if sec == "storage_folders":
        return storage_folders_mutation(f, cfg)
    if sec == "mover_pause":
        return mover_pause_mutation(f, cfg)
    if sec == "space_pause":
        return space_pause_mutation(f, cfg)
    if sec == "category_moves":
        return category_moves_mutation(f, cfg)
    if sec == "cloudflare":
        return cloudflare_mutation(f, cfg)
    if sec == "connection":
        method = f.get("conn_method") or ""
        host = (f.get("conn_host") or "").strip().lower()
        appdata = (f.get("conn_appdata") or "").strip()
        if method not in dict(CONN_METHODS):
            raise ValueError("connection: static or local")
        if host and not _HOST_RX.match(host):
            raise ValueError("server address: a host name or IP address")
        if appdata and (not _APPDATA_RX.match(appdata) or "/../" in appdata + "/" or "//" in appdata):
            raise ValueError("appdata folder: a full path, e.g. /appdata")
        if method == "local" and not appdata:
            raise ValueError("appdata folder: a local connection needs it. On Unraid, mount the appdata share in "
                             f"this container (at {APPDATA_MOUNT}) and type that folder")
        if method == "local" and not host:
            raise ValueError("server address: a local connection needs it (the address Radarr and Sonarr's ports answer on, "
                             "e.g. 192.168.1.10); without it every job stops")
        if method == "local" and not appdata_has_configs(appdata):
            raise ValueError(f"appdata folder: {appdata} " + (
                "has no app folder with a config.xml in it" if os.path.isdir(appdata) else
                "isn't there in this container") + " (the Unraid template mounts the appdata share at "
                f"{APPDATA_MOUNT})")

        def mutate(c):
            con = c.get("connection") if isinstance(c.get("connection"), dict) else {}
            new = collections.OrderedDict(con)       # the guard paths and anything else the block holds stay
            new["method"] = method
            if method == "local":
                new["appdata"] = appdata
                new["host"] = host
            c["connection"] = new
        return mutate, f"the connection: {method}" + (f", appdata {appdata}, server {host or '(none)'}"
                                                      if method == "local" else "")
    if sec == "start_jobs":
        # the first-start config is the owner's now: the line that keeps the jobs quiet goes (no writer is turned on:
        # each writer keeps its own switch, off)
        def mutate(c):
            if not c.get("_seeded_by"):
                raise ValueError("this config is already set up: nothing to start")
            c.pop("_seeded_by", None)
        return mutate, ("start the jobs: the config is set up (the reports run on their schedules; anything that "
                        "changes an app stays off until you turn it on)")
    if sec == "sweep_on":
        def mutate(c):
            jobs = c.setdefault("service", {}).setdefault("jobs", {})
            jobs["sweep"] = dict(jobs.get("sweep") if isinstance(jobs.get("sweep"), dict) else {}, enabled=True)
        return mutate, "upgrade search turned on"
    raise ValueError(STALE_FORM)


IMPORT_HINTS = {"recyclarr": "recyclarr.yml or a file from configs/", "configarr": "config.yml",
                "huntarr": "radarr.json / sonarr.json (6.x), huntarr.db (9.x), or Huntarr2's huntarr2.db", "newtarr": "radarr.json or sonarr.json",
                "neutarr": "radarr.json or sonarr.json", "rangarr": "config.yaml", "upgradinatorr": "upgradinatorr.conf",
                "decluttarr": "config.yaml", "cleanuparr": "cleanuparr.db (its config folder)",
                "qbit_manage": "config.yml", "maintainerr": "a rule group's Export (YAML)",
                "janitorr": "application.yml"}


def _import_json(v):
    return json.dumps(v, indent=1, ensure_ascii=False)


def import_part_title(name):
    """a part's name in words: its block's plain name, or "Library <name>" """
    return IMPORT_BLOCK_WORDS.get(name) or ("Library " + name[len("instances."):] if name.startswith("instances.")
                                           else name)


def import_writers_on(cfg):
    """the imported blocks whose own writer is on already (1.2.10): what is imported acts when it runs"""
    return [k for k, on in (("queue_clean", queue_removals_on(cfg)), ("sweep", not sweep_on_turning_on(cfg or {}))) if on]


def import_part_note(name, on=()):
    said = (IMPORT_ON_NOTES if name in on else IMPORT_BLOCK_NOTES).get(name)
    return f"<p class=mut>{_e(said)}</p>" if said else ""


def import_to_words(to):
    """7.F13: where a mapped setting went: its plain name, or "left at its default" for the "(the default)" rows"""
    to = str(to or "")
    return IMPORT_TO_WORDS.get(to) or (config_key_name(to) if to else "")


def import_intro_lead():
    """6.6: the tools the page reads, built from the list the menu uses (so the two never differ)"""
    names = [arrtool.IMPORT_LABEL[k] for k in arrtool.IMPORT_SOURCES]
    return "Moving from " + ", ".join(names[:-1]) + " or " + names[-1] + "?"


# 6.6: a part's one line, said under it (a part that turns nothing on is still only settings)
IMPORT_BLOCK_NOTES = {"sweep": "These are the upgrade search's settings only: the search itself stays off until you "
                               "turn it on yourself on Settings → Schedule."}
IMPORT_ON_NOTES = {"sweep": "The upgrade search is on, so these settings act at its next run after Apply.",
                   "queue_clean": "Queue cleaning's removals are on, so these rules act whenever it runs after Apply."}


def staged_import_effects(svc, edits=None, new=None, names=False):
    """import_effects of each staged import -> {the edit's key: {path: words}}, each against the config with the
    staged changes before it; new: an import not staged yet, against the config with every other one. None instead
    of the words: the config couldn't be worked out, so nothing is known. names: see import_effects"""
    edits = [e for e in (svc.pending_edits() if edits is None else edits) if isinstance(e, dict)]
    if new:
        edits = [e for e in edits if e.get("key") != new["key"]] + [new]
    out = {}
    for i, e in enumerate(edits):
        if e.get("kind") == "import" and (not new or e is new):
            try:
                out[e.get("key")] = import_effects(svc.materialize(edits[:i])[1], e, names)
            except (ValueError, TypeError, KeyError, AttributeError, OSError):
                out[e.get("key")] = None
    return out


def import_proposal_effects(svc, rec):
    """what the last import read would do to the settings (import_effects), with every part of it; {}: nothing to
    say, None: it couldn't be worked out"""
    prop = ((rec or {}).get("result") or {}).get("proposal") if isinstance((rec or {}).get("result"), dict) else None
    if not isinstance(prop, dict):
        return {}
    new = {"kind": "import", "key": f"import:{rec.get('source')}",
           "blocks": prop.get("blocks") or {}, "instances": prop.get("instances") or {}}
    return staged_import_effects(svc, new=new, names=True)[new["key"]]        # Settings is for the owner only


def import_effect_lines(svc, edits, names=False):
    """{a staged import's key: its lines on Changes and on Apply's confirm}: what it adds to and what it replaces.
    names: only for the owner's own login"""
    def lines(eff):
        if eff is None:
            return "<span class='mut blk'>What it replaces in your settings couldn't be worked out.</span>"
        return "".join(f"<span class='mut blk'>{_e(config_key_name(p))}: {_e(w)}</span>" for p, w in eff.items())
    return {k: lines(eff) for k, eff in staged_import_effects(svc, edits, names=names).items()}


def render_import_tab(v, auth):
    """Settings → Import: pick the tool, upload its file (arrtool reads it in memory; nothing is kept but the
    proposal), read the proposal and the rows that explain it, then Stage these (staged changes, then Changes)"""
    rec, libs = v.get("import"), v.get("import_libs") or {}
    out = ["<section><h2>Import from another tool</h2>" + help_list(
        ["Pick the tool and its settings file. Optimizearr reads it and shows the settings that match: nothing is "
         "changed until you stage them and Apply on Changes.",
         "Keys, passwords, user names and addresses in the file are dropped while it is read: only their names are "
         "listed. The file itself is never saved.",
         "Settings that switch a writer on (a delete, the upgrade search, queue removals) are never imported: you "
         "turn those on yourself, each behind its own confirm page."],
        lead=import_intro_lead())]
    if not auth:
        out.append("<p class=warn>Set a password on <a href='/settings?tab=login'>Login</a> first.</p></section>")
        return "".join(out)
    # 6.5: the menu starts blank (the last tool read is not the next file's tool)
    opts = "<option value='' selected>Pick the tool the file comes from…</option>" + "".join(
        f"<option value='{_e(k)}'>{_e(arrtool.IMPORT_LABEL[k])} ({_e(IMPORT_HINTS[k])})</option>"
        for k in arrtool.IMPORT_SOURCES)

    def libsel(app):
        names = libs.get(app) or []
        o = "<option value=''>Choose it for me (your only or main library)</option>" + "".join(
            f"<option value='{_e(n)}'>{_e(n)}</option>" for n in names)
        return (f"<label>{_e(APP_NAMES[app])} library <select name={app}_library>{o}</select></label>")
    out.append(f"<form method=post action='{IMPORT_POST}' enctype='multipart/form-data' class=stack>"
               f"<label>Tool <select name=source required>{opts}</select></label>"
               "<label>File <input type=file name=file required></label>"
               "<details class=implibs><summary>Which libraries (optional)</summary><p class=mut>Left as it is, the "
               "import picks your only (or main) library of each app.</p>"
               + libsel("radarr") + libsel("sonarr") +
               "<label>Plex/Jellyfin movies library <input name=movies_section maxlength=100>"
               "<span class=fhelp>Only for a Maintainerr or Janitorr file: the media server's "
               "own name for your movies library (e.g. Movies), unless the config already has it.</span></label>"
               "<label>Plex/Jellyfin TV library <input name=tv_section maxlength=100>"
               "<span class=fhelp>Only for a Maintainerr or Janitorr file: the media "
               "server's name for your TV library (e.g. TV Shows).</span></label></details>"
               # it only reads the file (a proposal to stage comes next): secondary, not the filled green (§9.2)
               f"<p><button type=submit>Read the file</button> <span class=mut>up to "
               f"{arrtool.IMPORT_MAX_BYTES // (1024 * 1024)} MB ({arrtool.IMPORT_MAX_DB_BYTES // (1024 * 1024)} MB for a "
               "database)</span></p></form></section>")
    if not rec:
        return "".join(out)
    head_out = out
    out = []                                            # the last result: folded when an error shows (6.5)
    # import-proposal.json from a hand edit or another version: each part of another shape is left out
    def _l(x, kind=None):
        return [v for v in x if kind is None or isinstance(v, kind)] if isinstance(x, list) else []

    def _d(x):
        return x if isinstance(x, dict) else {}
    r = _d(rec.get("result"))
    prop = _d(r.get("proposal"))
    blocks, insts = _d(prop.get("blocks")), _d(prop.get("instances"))
    r = dict(r, blockers=_l(r.get("blockers"), str), warnings=_l(r.get("warnings"), str),
             mapped=_l(r.get("mapped"), dict), unmapped=_l(r.get("unmapped"), dict), dropped=_l(r.get("dropped")))
    src = str(rec.get("source") or "")
    label = arrtool.IMPORT_LABEL.get(src, src)
    staged = bool(v.get("import_staged"))
    eff = v.get("import_effects", {})
    if eff is None and (blocks or insts):
        out.append("<p class=warn>What this replaces in your settings couldn't be worked out. Look at Changes before you "
                   "Apply it.</p>")
    out.append(f"<section id=proposal><h2>What {_e(label)}'s file maps to</h2>"
               f"<p class=mut>Read {when_text(rec.get('at'))}. "
               + ("Staged: it waits on Changes, where you plan and Apply it (or take it out). Nothing has changed in "
                  "your apps yet.</p><p class=btnrow><a class=btn href='/changes'>Staged on Changes →</a></p>"
                  if staged else "Nothing has changed yet.</p>"))
    for b in r.get("blockers") or []:
        out.append(f"<p class=warn>Before you stage: set {_e(b)} (the fields above), then read the file again.</p>")
    for w in r.get("warnings") or []:
        out.append(f"<div class='banner warn' role=note>{_e(w)}</div>")
    if (blocks or insts) and staged:
        # 1.F26: the parts as a list, no tick boxes and no second Stage these: it is on Changes already
        out.append("<ul>" + "".join(
            f"<li><span title='{_e(name)}'>{_e(import_part_title(name))}</span>"
            f"{import_part_words(name, r.get('mapped') or [], effects=eff)}{import_part_note(name, v.get('import_on') or ())}</li>"
            for name in list(blocks) + [f"instances.{k}" for k in insts]) + "</ul>"
            "<p class=mut>To import it again with other parts, take it out on Changes first, then Read the file "
            "again.</p>")
    elif blocks or insts:
        parts = [(f"block:{k}", k, val) for k, val in blocks.items()] +                 [(f"lib:{k}", f"instances.{k}", val) for k, val in insts.items()]
        rows = "".join(
            f"<tr><td><label><input type=checkbox name=part value='{_e(pid)}' checked> "
            f"<span title='{_e(name)}'>{_e(import_part_title(name))}</span></label></td>"
            f"<td>{import_part_words(name, r.get('mapped') or [], effects=eff)}{import_part_note(name, v.get('import_on') or ())}"
            f"<details class=hmore><summary>As config (JSON)</summary><pre>{_e(_import_json(val))}</pre></details>"
            "</td></tr>"
            for pid, name, val in parts)
        out.append(f"<form method=post action='{IMPORT_STAGE_POST}'><input type=hidden name=id "
                   f"value='{_e(rec['id'])}'><table><tr><th>Stage</th><th>Settings</th></tr>{rows}</table>"
                   "<p><button class=pri>Stage these</button> <span class=mut>Changes then lists them as staged "
                   "changes, and plan → Apply makes them real (or Discard staged changes… drops them)</span></p>"
                   "</form>")
    else:
        out.append("<p>Nothing in the file maps onto a setting this version has.</p>")
    mp = r.get("mapped") or []
    if mp:
        out.append(f"<details><summary>How each setting was mapped ({len(mp)})</summary><table><tr><th>From</th>"
                   "<th>To</th><th>Value</th><th>Note</th></tr>" + "".join(
                       f"<tr><td>{wb_text(x.get('from'))}</td><td>{_e(import_to_words(x.get('to')))}</td><td>"
                       f"{_e(import_value_words(x.get('value')))}</td><td>{_e(x.get('note'))}"
                       "</td></tr>" for x in mp) + "</table></details>")
    um = r.get("unmapped") or []
    if um:
        out.append(f"<h3>Couldn't map ({len(um)})</h3><table><tr><th>Setting</th><th>Value</th><th>Why</th></tr>"
                   + "".join(f"<tr><td>{wb_text(x.get('from'))}</td><td>"
                             f"{_e(import_value_words(x.get('value')))}"
                             f"</td><td>{_e(x.get('why'))}</td></tr>" for x in um) + "</table>")
    dr = r.get("dropped") or []
    if dr:
        out.append(f"<details><summary>Dropped while reading ({len(dr)}): keys, passwords, user names and addresses"
                   "</summary><ul>" + "".join(f"<li><code>{_e(x)}</code></li>" for x in dr) + "</ul></details>")
    out.append("</section>")
    if v.get("import_error"):
        # 6.5: a new file was refused: the old result is folded under the error, not left as if it were this file's
        return "".join(head_out) + ("<details class=oldimport><summary>The last file that was read "
                                    f"({_e(label)}), still here</summary>" + "".join(out) + "</details>")
    return "".join(head_out) + "".join(out)


def settings_tab_row(tab):
    """Settings' tab row: the same links as the sidebar's Settings group, the open one marked"""
    return ("<div class=hub role=navigation aria-label='Settings pages'>" + "".join(
        f"<a href='/settings?tab={k}'{' aria-current=page' if k == tab else ''}>{_e(lbl)}</a>"
        for k, lbl in SETTINGS_TABS) + "</div>")


def local_arr_rows(view):
    """5.4: on a local (or ssh) connection the libraries' keys are read from each app's own settings: one grayed row
    per library says so, so the owner isn't left looking for a Radarr or Sonarr row. [(library, app)]"""
    if not isinstance(view, dict) or view.get("static", True):
        return []
    modes = view.get("modes") if isinstance(view.get("modes"), dict) else {}
    return [(str(n), str((m or {}).get("app") or "")) for n, m in sorted(modes.items())]


def key_placeholder(r):
    """the empty field's hint: what to paste in it"""
    lb = " ".join(str(x) for x in r.get("labels") or [])
    if key_is_notify(r):
        return "paste the URL" if lb.endswith(("URL", "URLs")) else \
            "paste the user key" if lb.endswith("user key") else "paste the token"
    if lb.endswith("user name"):
        return "type the user name"
    if lb.endswith("password"):
        return "type the password"
    return "paste the token" if lb.endswith("token") else "paste the key"


def key_container_words(r):
    """4.10: a key set in the container has no field here; where to change it instead"""
    return (f"Set in the container ({UNRAID_EDIT_WORDS}{r.get('env')}). Change or clear it there: a key saved here "
            "would not be used while it is set.")


def key_row_acts(r, split=False):
    """a Settings → Keys row's buttons: the field and Save and test (Save for a notification secret, which nothing
    here tests), Test once something is saved or set, Remove… for a saved one. A key set in the container gets only
    Test (4.10); where to change it is text beside them (render_key_table), drawn with no page login too. The
    Integrations cards draw their own (inline_key_forms)"""
    svc = key_service_name(r)
    env = str(r.get("env") or "")
    out = ""
    if r.get("state") != "env":
        save = "Save" if key_is_notify(r) else "Save and test"
        out += (f"<form class='inline keyform' method=post action='/settings/key'><input type=hidden name=env "
                f"value='{_e(env)}'><input type=password name=value autocomplete=off required maxlength=512 "
                f"aria-label='New value for the {_e(svc)}' placeholder='{_e(key_placeholder(r))}'>"
                f"<button aria-label='{_e(save)}: the {_e(svc)}'>{_e(save)}</button></form>")
    if split:
        # C15 (1.0.8): Settings → Keys keeps only the field and Save and test here; Test goes beside the key's state
        # (it tests the saved key) and Remove… into the row's More fold (key_row_test, key_row_remove)
        return out
    out += key_row_test(r)
    out += key_row_remove(r)
    return out


def key_row_test(r):
    """a Keys row's Test (or Send test… for a notification secret), once something is saved or set"""
    if r.get("state") not in ("env", "saved"):
        return ""
    if key_is_notify(r):
        return "<a class='btn small' href='/settings?tab=notifications#notify-targets'>Send test…</a>"
    return post_form("/settings/test", {"env": str(r.get("env") or "")}, "Test", "small",
                     aria=f"Test the {key_service_name(r)}")


def key_row_remove(r):
    """a Keys row's Remove… for a saved key (its confirm page asks first)"""
    if r.get("state") not in ("saved", "moved"):
        return ""
    return post_form("/settings/remove", {"env": str(r.get("env") or "")}, "Remove…", "small del",
                     aria=f"Remove the saved {key_service_name(r)}…")


def key_groups(rows):
    """the rows in config order, with a heading before a download client's rows when it has more than one
    (qBittorrent's API key, user name and password belong together: 6.16). [(heading or None, row)]"""
    n = collections.Counter(r.get("kind") for r in rows)
    out, seen = [], set()
    for r in rows:
        k = r.get("kind")
        head = None
        if k in LOGIN_OPTIONAL_KINDS and n[k] > 1 and k not in seen:
            seen.add(k)
            app = arrtool.DL_CLIENT_LABELS.get(k, str(k))
            head = (f"{app}: an API key, or its user name and password" if k == "qbit" else
                    f"{app}: its user name and password")
        out.append((head, r))
    return out


def render_key_table(rows, auth, view):
    """Settings → Keys' table: per key its service (where to find it, the variable under More), the address it is
    saved for, its state and last test, and its buttons. On a local connection a grayed row per library says its key
    is read from the app itself"""
    out = ["<table class=keyst><tr><th>Service</th><th>Address</th><th>Key</th><th class=act><span class=sr>Actions"
           "</span></th></tr>"]
    for head, r in key_groups(rows):
        if head:
            out.append(f"<tr class=kgrp><th colspan=4>{_e(head)}</th></tr>")
        cls, what = key_pill(r)
        t = r.get("test") if r["state"] in ("saved", "env") else None
        if isinstance(t, dict) and t.get("ok") is False and t.get("words"):
            # the test's plain words first, the exact error after them (small, gray)
            what += f"<div class=errbox>{conn_test_html(t.get('words'), *key_row_scope(r))}</div>"
        where = key_where_words(r)
        rm = key_row_remove(r) if auth else ""
        more = (f"<details class=kmore><summary>More</summary><p>Variable: <code>{_e(r['env'])}</code></p>"
                "<p class=mut>The name it is saved under, and the container variable that would replace it.</p>"
                + (f"<div class=krm>{rm} <span class=mut>forgets the saved key (asks first)</span></div>" if rm else "")
                + "</details>")
        if auth:
            tb = key_row_test(r)
            if tb:
                what += f" <span class=ktest>{tb}</span>"
        svc_cell = ("<br>".join(_e(x) for x in r["labels"])
                    + (f"<span class='mut kwhere'>{_e(where)}</span>" if where else "") + more)
        addr = '<br>'.join(_e(u) for u in r['urls'] if u and not u.startswith('notify:')) or (
            '<span class=mut>its notification target</span>' if r.get('kind') == 'notify' else
            '<span class=mut>from Radarr and Sonarr</span>')
        acts = (f"<span class='mut kenv'>{_e(key_container_words(r))}</span>" if r.get("state") == "env" else "") \
            + (key_row_acts(r, split=True) if auth else "")
        out.append(f"<tr id='key-{_e(r['env'])}'><td>{svc_cell}</td><td class=kaddr>{addr}</td>"
                   f"<td class='{cls} kst'>{what}</td><td class=act><div class=acts>{acts}</div></td></tr>")
    ssh = isinstance(view, dict) and view.get("method") == "ssh"
    loc = local_arr_rows(view)
    if loc:
        # C9 (1.0.8): the libraries' keys read from the apps themselves need nothing: one summary row and a fold
        # with each, so the rows that need a key typed stand out
        items = []
        for n, app in loc:
            said = f"Read from {app.capitalize()}'s own settings: nothing to paste ✓" if app else \
                "Read from the app's own settings: nothing to paste ✓"
            items.append(f"<li id='key-local-{_e(n)}'>{_e(arrtool.arr_key_label(n, app))} <span class=mut>· "
                         f"{'read over ssh' if ssh else 'found on this server'} · {_e(said)}</span></li>")
        apps = sorted({APP_NAMES.get(a, a.capitalize()) for _n, a in loc if a}) or ["Radarr and Sonarr"]
        out.append(f"<tr class=klocal id=key-local><td colspan=4><details class=klocs><summary>"
                   f"{_e(plural(len(loc), ' and '.join(apps) + ' key'))}: read from each app's own settings "
                   f"{'over ssh' if ssh else 'on this server'}, nothing to paste ✓</summary><ul class=klist>"
                   + "".join(items) + "</ul></details></td></tr>")
    out.append("</table>")
    return "".join(out)


# a saved variable's name, read for the app it most likely belongs to (6.8: a leftover key named by its app)
KEY_NAME_APPS = (("RADARR", "Radarr"), ("SONARR", "Sonarr"), ("PROWLARR", "Prowlarr"), ("LIDARR", "Lidarr"),
                 ("READARR", "Readarr"), ("WHISPARR", "Whisparr"), ("PLEX", "Plex"), ("TAUTULLI", "Tautulli"),
                 ("JELLYSEERR", "Seerr"), ("OVERSEERR", "Seerr"), ("SEERR", "Seerr"), ("BAZARR", "Bazarr"),
                 ("SABNZBD", "SABnzbd"), ("SAB", "SABnzbd"), ("NZBGET", "NZBGet"), ("QBITTORRENT", "qBittorrent"),
                 ("QBIT", "qBittorrent"), ("QB", "qBittorrent"), ("TRANSMISSION", "Transmission"),
                 ("DELUGE", "Deluge"), ("RTORRENT", "rTorrent"), ("JELLYFIN", "Jellyfin"), ("EMBY", "Emby"),
                 ("UNPACKERR", "Unpackerr"), ("CROSS_SEED", "cross-seed"), ("CROSSSEED", "cross-seed"),
                 ("NTFY", "a notification target"), ("GOTIFY", "a notification target"),
                 ("PUSHOVER", "a notification target"), ("TELEGRAM", "a notification target"),
                 ("DISCORD", "a notification target"), ("APPRISE", "a notification target"),
                 ("NOTIFY", "a notification target"))


def key_app_guess(env):
    """the app a leftover variable's name points to ("RADARR_4K_API_KEY" -> "Radarr"), else None. A guess from the
    name only: the page says so"""
    parts = re.split(r"[_\d]+", str(env or "").upper())
    joined = str(env or "").upper()
    for tok, app in KEY_NAME_APPS:
        if tok in parts or ("_" in tok and tok in joined):
            return app
    return None


def render_unused_keys(rows):
    """Settings → Keys: the saved keys no setting names, each with Remove… (the same confirm as a row above), so no
    key stays in secrets.json where the page can't see or remove it. Names and dates only, never a value"""
    if not rows:
        return ""
    out = ["<section id=unused-keys><h2>Saved keys nothing uses</h2>" + help_list(
        ["No setting uses these saved keys: their library or app was taken out, or the setup wizard saved them and "
         "its Save hasn't run yet. Nothing reads them.",
         Html("Remove… takes one out of <span title='secrets.json, next to the config file'>Optimizearr's saved keys</span>. A key saved in the setup wizard is "
              "used once the wizard's Save puts its app in the config. Its Save removes the ones it doesn't use.")]),
           "<table class=keyst><tr><th>Probably for</th><th>Saved</th><th title='The name the key is saved under: "
           "the container variable that would set it'>Saved as</th><th class=act><span class=sr>"
           "Actions</span></th></tr>"]
    for r in rows:
        env = str(r.get("env") or "")
        when = when_text(r["saved"], short=True) if r.get("saved") else ""
        note = "saved in the setup wizard, not saved into the config yet" if r.get("wizard") else ""
        app = key_app_guess(env)
        out.append(f"<tr id='unused-{_e(env)}'><td>" + (f"{_e(app)} <span class=mut>(going by its name)</span>"
                                                          if app else "<span class=mut>an app it doesn't name</span>")
                   + "</td><td>"
                   + (" · ".join(x for x in (when, _e(note)) if x) or "-") + f"</td><td class=kaddr><code>{_e(env)}</code>"
                   "</td><td class=act><div class=acts>"
                   + post_form("/settings/remove", {"env": env}, "Remove…", "small del", aria=f"Remove the saved {env}…")
                   + "</div></td></tr>")
    out.append("</table></section>")
    return "".join(out)


def render_settings(rows, auth, msg="", err="", hooks=None, tab=None, view=None, viewer=None, setup_path=None):
    """Settings, in tabs as in the arr apps. Keys: one row per key the config uses (typed, saved and tested here but
    never shown again) and the webhooks. Login: the page password, Log out and the read-only viewer. Schedule,
    Notifications and General: forms that write Optimizearr's own config, a confirm page each time. The support bundle
    is on System → About."""
    tab = tab if tab in dict(SETTINGS_TABS) else "login" if auth is None else SETTINGS_FIRST
    # the sections are the sidebar's Settings group (one link each) and the same list as a tab row on the page, as
    # every other hub has
    doc = f"{dict(SETTINGS_TABS)[tab]} · Settings"
    # each tab says in one line what it controls and whether saving reaches another app (no page-wide About box)
    out = [settings_tab_row(tab), settings_tab_lead(tab)]
    # each with the one link its code named (3.3 Reload this tab, 3.F7 Config backups): fixed addresses only
    if err:
        out.append(f"<section class=bad id=msg role=alert tabindex=-1>{flash_err_html(err)}{flash_fix_html(err)}"
                   "</section>")
    if msg:
        # 1.1.2 (R18-07): the message is the anchor a save comes back to and is read out (id=msg, role=status), as
        # every other page's button result is (flash_html); with an error above it, the error keeps the anchor
        out.append(f"<section class=ok{'' if err else ' id=msg'} role=status tabindex=-1><p>{_e(msg)}</p>"
                   f"{flash_fix_html(msg)}</section>")
    if err:
        # 1.1.2 (R12-03): a save that failed never shows "Saved at …" beside its card
        view = dict(view or {}, card_saved={})
    if tab in ("keys", "libraries") and (view or {}).get("seeded"):
        out.append(WIZARD_OFFER)                         # the wizard is offered on Setup; here only while seeded
    if tab == "import":
        out.append(render_import_tab(view or {}, auth))
        return page("Settings", "".join(out), doc_title=doc, intro=SETTINGS_TAB_INTRO)
    if tab not in ("keys", "login"):
        out.append(render_config_tab(tab, view or {}, auth))
        if tab == "integrations" and hooks is not None and auth:
            out.append(render_webhooks(hooks, auth, list((view or {}).get("blocks"))
                                       if isinstance((view or {}).get("blocks"), dict) else None))
        return page("Settings", "".join(out), doc_title=doc, intro=SETTINGS_TAB_INTRO)
    if tab == "keys":
        if auth is None:
            out.append("<section class=warn><p>Keys are saved only on a page that has a login: set a password on "
                       "<a href='/settings?tab=login'>Login</a> first.</p></section>")
            return page("Settings", "".join(out), doc_title=doc, intro=SETTINGS_TAB_INTRO)
        out.append("<section class=solo><h2>Keys</h2>" + help_list(
            # K27: what Save and test does is said once, in the tab's lead
            [Html("A key typed here is saved in <span title='secrets.json, next to the config file'>Optimizearr's saved keys</span>, a file next to the config, and "
                  "never shown again."),
             "A key set on the container itself (a container variable) wins over a saved key.",
             "A saved key is used only with the address it was saved for: change a service's address and save its key again."],
            [Html("<span title='secrets.json, next to the config file'>The saved keys' file</span> is readable only by "
                  "the container's user.")],
            lead=("Every app in the config that needs a key has a row." + (
                " With the local connection (Unraid) the Radarr and Sonarr keys are read from each app's own "
                "settings, so they need nothing here." if not (view or {}).get("static") else ""))))
        if not rows and not local_arr_rows(view or {}):
            out.append("<p>Nothing needs a key yet. A Radarr or Sonarr library with a static connection gets a row "
                       "here once it is in the config (<a href='/settings?tab=libraries'>Settings → Libraries</a>), "
                       "as does a Plex, Tautulli, Seerr, Bazarr, SABnzbd or qBittorrent service (set up on "
                       "<a href='/settings?tab=integrations'>Settings → Integrations</a> or the "
                       "<a href='/wizard'>setup wizard</a>). With a local or ssh connection Radarr/Sonarr keys are read "
                       "from the apps themselves.</p>")
        else:
            out.append(render_key_table(rows, auth, view or {}))
        out.append("</section>")
        out.append(render_unused_keys((view or {}).get("unused_keys")))
        out.append("<p class=mut><span class=ln>The page password, Log out and the viewer login are on <a href='/settings?tab=login'>"
                   "Login</a>.</span><span class=ln>Webhooks are on <a href='/settings?tab=integrations#webhooks'>Integrations</a>.</span><span class=ln>The "
                   "support bundle is on <a href='/system/about#support'>Tasks and logs → About and support</a>.</span></p>")
        return page("Settings", "".join(out), doc_title=doc, intro=SETTINGS_TAB_INTRO)
    pw = lambda n, ac: f"<input type=password name={n} autocomplete={ac} required minlength={PASSWORD_MIN}>"  # noqa: E731
    if auth is None:
        out.append("<section class=warn><h2>Set a password first</h2>" + help_list(
            [Html("Now: <b>No login on this network</b>. Anyone on your network can read every page and stage changes. "
                  "It is meant for a direct connection from your network: through a proxy, a tunnel or from a "
                  "public or Tailscale address, this page asks for a password where it can see that."),
             NOT_SEEN_WORDS,
             f"Pick a password (at least {PASSWORD_MIN} characters): every " + (
                 "button will then need it. " + TOKEN_POST_WORDS if (view or {}).get("token_post") else
                 "page and action will then need it, the way Radarr and Sonarr ask for theirs.") +
             " That turns off “No login on this network”.",
             setup_code_help(setup_path)],
            lead="Every page needs a login before keys can be saved (Keys tab).") +
                   "<form method=post action='/settings/password'><label>Setup code <input name=code "
                   "autocomplete=off required maxlength=40 spellcheck=false></label> "
                   f"<label>Password {pw('new', 'new-password')}</label> <label>Again {pw('again', 'new-password')}"
                   "</label> <button>Set password</button></form></section>")
    sessions = ("<section id=sessions><h2>Sessions</h2><p class=help>Logs every browser out, this one too: each has "
                "to log in again. Use it after logging in on a computer that isn't yours.</p>"
                + post_form("/logout", {}, "Log out everywhere…") + "</section>")
    if auth == "password":
        out.append("<section id=password><h2>Password</h2><form method=post action='/settings/password'>"
                   f"<label>Current <input type=password name=current autocomplete=current-password required></label> "
                   f"<label>New {pw('new', 'new-password')}</label> <label>Again {pw('again', 'new-password')}"
                   + help_line("A new password logs every other browser out.") + "</label>"
                   # L10e (1.0.6): the form ends in a Save row, as every other Settings card (its rule above it)
                   "<div class=saverow><button>Change password</button></div></form><details class=hfold id=lost-password><summary>Forgot it?</summary>"
                   + lost_password_html((view or {}).get("setup_code_path"), (view or {}).get("secrets_path"),
                                        viewer_line=False)
                   + "</details></section>" + sessions)
    elif auth == "token":
        out.append(f"<section class=mut><p>The page's login is {TOKEN_ENV}, set on the container.</p></section>"
                   + sessions)
    if auth and (view or {}).get("home"):
        out.append(render_home(view["home"], view.get("token_post")))
    if viewer is not None:
        out.append(render_viewer(viewer, auth))
    return page("Settings", "".join(out), doc_title=doc, intro=SETTINGS_TAB_INTRO)


def _v(x):
    """one stored value in words for a diff cell: "not set" for nothing, on/off, "(empty)" for an empty text"""
    if x is None:
        return "not set"
    if isinstance(x, bool):
        return "on" if x else "off"
    if isinstance(x, str):
        return x[:120] if x else "(empty)"
    return json.dumps(x)[:120]


# an arr setting's key in words, and a quality profile's settings a backup compare shows, in the arr's own words
camel_words, COMPARE_FIELD_WORDS = arrtool.camel_words, arrtool.COMPARE_FIELD_WORDS
BACKUP_KIND_WORDS = {"pre-apply": "Before the Apply", "pre-restore": "Before a Restore", "backup": "Backup taken"}
COMPARE_SHOW = 40                   # rows of one compare table before the rest fold under "Show N more"


def backup_iso(x):
    ts = str((x or {}).get("ts") or "")
    return f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}T{ts[9:11]}:{ts[11:13]}:{ts[13:15]}" if len(ts) == 15 else None


def backup_title(x):
    """a backup's heading: "Before the Apply 50 min ago: 5 changes in 2 libraries" (HTML; the exact time on hover)"""
    kind = BACKUP_KIND_WORDS.get((x or {}).get("label"), "Backup")
    sm = (x or {}).get("summary") if isinstance((x or {}).get("summary"), dict) else None
    if sm and not _int(sm.get("changes")):
        tail = ": no changes"
    elif sm:
        tail = f": {plural(sm.get('changes'), 'change')} in {plural(sm.get('libraries'), 'library', 'libraries')}"
    else:
        tail = ""
    return f"{_e(kind)} {when_text(backup_iso(x), zone=True)}{tail}"


def _compare_rows(rows, cap=COMPARE_SHOW, key="cmp"):
    """table rows [(label html, from html, to html)] -> one table, the rows past the first cap behind the page's own
    "Show N more" (fold_rows): nothing is cut silently"""
    head = "<tr><th>setting</th><th>from</th><th>to</th></tr>"
    return fold_rows(("compare", key, len(rows)), head,
                     [f"<tr><td>{r[0]}</td><td>{r[1]}</td><td>{r[2]}</td></tr>" for r in rows], n=cap)


def _names_line(names, cap=COMPARE_SHOW):
    names = [str(x) for x in names or []]
    shown = _e(", ".join(names[:cap]))
    if len(names) > cap:
        shown += (f" <details class=more><summary>and {len(names) - cap} more</summary>"
                  f"{_e(', '.join(names[cap:]))}</details>")
    return shown


def backup_compare_html(cmp, bs, protected=()):
    """Undo an apply → Compare: what changed between two backups of one library, as tables in plain words; Restore…
    under it only when something differs"""
    d = cmp["diff"]
    by = {x["name"]: x for x in bs or []}
    xa, xb = by.get(cmp["a"]), by.get(cmp["b"])
    inst = cmp["instance"]
    out = [f"<section id=compare><h2>Compare {_e(inst)}: two backups</h2>"
           f"<p>From <b>{backup_title(xa) if xa else _e(cmp['a'])}</b> <span class=mut>({_e(cmp['a'])})</span> to "
           f"<b>{backup_title(xb) if xb else _e(cmp['b'])}</b> <span class=mut>({_e(cmp['b'])})</span>.</p>"
           "<p class=help>Between these two backups, not against the library now. To see what Restore… would "
           "change now, open Restore…: its page shows a dry run first.</p>"
           f"<p class=mut>{_e(APP_NAMES.get(cmp.get('app'), cmp.get('app')))} {_e(cmp.get('version_a'))}"
           + (f" → {_e(cmp.get('version_b'))}" if cmp.get("version_b") != cmp.get("version_a") else "")
           + f" · {plural(d['changes'], 'change')}</p>"]
    f = d["formats"]
    if any(f.get(k) for k in ("added", "removed", "changed", "renamed")):
        rows = [(lab, _names_line(f[k])) for k, lab in (("added", "added"), ("removed", "removed"),
                                                        ("changed", "changed (conditions)")) if f.get(k)]
        if f.get("renamed"):
            rows.append(("renamed (capital letters only)",
                         _names_line([f"{o} → {n}" for o, n in f["renamed"]])))
        out.append("<h3>Custom formats</h3><table><tr><th>change</th><th>formats</th></tr>" + "".join(
            f"<tr><td class=nw>{_e(lab)}</td><td>{v}</td></tr>" for lab, v in rows) + "</table>")
    pr = d["profiles"]
    if pr["added"] or pr["removed"] or pr["changed"]:
        out.append("<h3>Quality profiles</h3>")
        if pr["added"]:
            out.append(f"<p>Added: {_names_line(pr['added'])}</p>")
        if pr["removed"]:
            out.append(f"<p>Removed: {_names_line(pr['removed'])}</p>")
        for p_ in pr["changed"]:
            rows = [(f"<span title='{_e(x['key'])}'>{_e(COMPARE_FIELD_WORDS.get(x['key'], camel_words(x['key'])))}"
                     "</span>", _e(_v(x["old"])), _e(_v(x["new"])))
                    for x in p_["fields"]]
            if p_.get("qualities_changed"):
                rows.append(("Allowed qualities", "", "changed"))
            for x in p_["scores"]:
                lab = f"Score: {_e(x['format'])}" + (f" <span class=mut>(was {_e(x['renamed_from'])})</span>"
                                                     if x.get("renamed_from") else "")
                rows.append((lab, _e("not scored" if x["old"] is None else x["old"]),
                             _e("not scored" if x["new"] is None else x["new"])))
            left = _int(p_.get("scores_total")) - len(p_["scores"])
            out.append(f"<h4>{_e(p_['name'])}</h4>" + _compare_rows(rows, key=p_["name"])
                       + (f"<p class=mut>and {left} more score changes not listed.</p>" if left > 0 else ""))
    if d["sizes"]:
        def sz(v):
            return " · ".join(f"{w} {_v((v or {}).get(k))}" for k, w in (("minSize", "min"),
                                                                         ("preferredSize", "preferred"),
                                                                         ("maxSize", "max")))
        out.append("<h3>Size limits</h3><p class=mut>Megabytes per minute, as Radarr/Sonarr shows them.</p>"
                   + _compare_rows([(_e(x["quality"]), _e(sz(x["old"])), _e(sz(x["new"]))) for x in d["sizes"]],
                                   key="sizes"))
    for k, lab, words in (("naming", "Naming", NAMING_KEY_WORDS), ("mediamanagement", "Media management", {})):
        if d[k]:
            out.append(f"<h3>{lab}</h3>" + _compare_rows([
                (f"<span title='{_e(x['key'])}'>{_e(words.get(x['key']) or camel_words(x['key']))}</span>",
                 f"<code>{_e(_v(x['old']))}</code>", f"<code>{_e(_v(x['new']))}</code>") for x in d[k]], key=k))
    for k, lab in (("delay", "Delay profiles"), ("release", "Release profiles")):
        rows = [row for r_ in d.get(k) or [] for row in (
            [(_e(r_["name"]), "", _e(r_["how"]))] if r_["how"] != "changed" else
            [(f"{_e(r_['name'])}: {_e(camel_words(x['key']))}", _e(_v(x["old"])), _e(_v(x["new"]))) for x in r_["fields"]])]
        if rows:
            out.append(f"<h3>{lab}</h3>" + _compare_rows(rows, key=k))
    t = d["titles"]
    if any(t.values()):
        out.append(f"<h3>Titles</h3><p>{plural(t['moved'], 'title')} moved to another profile, {t['added']} added, "
                   f"{t['removed']} gone.</p>")
    if not d["changes"] and not any(t.values()):
        out.append("<p>These two backups hold the same settings for this library, so there is nothing to restore "
                   "between them.</p></section>")
        return "".join(out)
    out.append(f"<h3>Restore</h3><p>Restore… puts {_e(inst)} back as it was in "
               f"<b>{backup_title(xa) if xa else _e(cmp['a'])}</b>. Its page shows the dry run (what would change now) "
               "and asks. Nothing changes before you confirm.</p>"
               f"<p>{restore_button(cmp['a'], inst, protected)}</p>"
               "<details class=cmd><summary>Command line</summary><p class=mut>In a terminal (add "
               "<code>--apply --understood</code> after reading the dry run):</p>" + cmd_block(cmp["restore"])
               + "</details></section>")
    return "".join(out)


def backup_now_html(job):
    """Backups' "Take a backup now": the backup job's Run now when it is on, else its Turn on and run now (both read
    the arrs only; the job writes a folder in the state dir)"""
    if not isinstance(job, dict):
        return ""
    if job.get("running") or job.get("queued"):
        # 1.1.1 (item 43): the mark makes page() reload it while the job runs (script off); with script the page
        # reloads itself once the job is done
        return ("<p><span class='pill p-run'>running</span> a backup is being taken: this page fills in when it "
                f"finishes.{REFRESH_MARK}</p>")
    if job.get("enabled"):
        cell = run_now_cell("backup", job, "/backups", "Take a backup now")
        return f"<p>{cell} <span class=mut>reads each library and saves a <b>backup</b> snapshot here</span></p>" \
            if cell else ""
    on = turn_on_form("backup", "/backups")
    if on and "<form" not in on:                          # staged: the button grayed and why, said once here
        return ("<p class=mut id=backup-now-off>The weekly <b>Format and profile backup</b> job is off, so there is no "
                f"<b>Take a backup now</b> yet. Turn it on under <a class=nw href='{schedule_href('backup')}'>Settings → "
                "Schedule</a>. Apply takes a backup of its own first either way.</p>" + on)
    return (f"<p>{on} <span class=mut>turns the weekly format and profile backup on (a confirm page first) and takes one now. "
            "It only reads Radarr and Sonarr.</span></p>" if on else "")


def restore_button(name, inst, protected=(), label=None, back=""):
    """Restore…: one backup, one library. Its confirm page shows the dry run first. label: the button's words where
    it is an Apply's undo ("Undo this Apply…", decision 13 of 2026-12-21): the same form, the same confirm. back: the Undo list, where Cancel and
    a refusal go when it was pressed there (UNDO_BACKS only)"""
    if inst in protected:
        return "<span class=mut>Read only</span>"              # a status word: capital R (E36)
    return (f"<form class=inline method=post action='{RESTORE_POST}'><input type=hidden name=backup value='{_e(name)}'>"
            + (f"<input type=hidden name=back value='{_e(back)}'>" if back in UNDO_BACKS else "") +
            f"<input type=hidden name=instance value='{_e(inst)}'><button class=sm "
            f"aria-label='Restore {_e(inst)} from {_e(name)}'>{_e(label or 'Restore…')}</button></form>")


PAGE_NEXT_WORDS = (("next: rename-apply --set-format", "Done. Next: step 2, Set the naming format."),
                   ("next: rename-apply --pilot", "Done. Next: step 3, Rename one title and check it."),
                   ("next: rename-apply --affected", "Done. Next: step 4, Rename the rest."))


def page_next_words(summary):
    """a naming step's command-line "next: rename-apply …" hint, said as the Naming fix step it means"""
    s = str(summary or "")
    return next((w for k, w in PAGE_NEXT_WORDS if s.lower().startswith(k)), s)


def page_write_html(run, kinds=None):
    """the last restore / naming step run from the page, and whether one waits"""
    run = run or {}
    if kinds and run.get("kind") not in kinds and run.get("queued_kind") not in kinds:
        return ""
    out = []
    if run.get("running") or run.get("queued"):
        out.append(f"<p class=warn>{_e(PAGE_WRITE_WHAT.get(run.get('queued_kind') or run.get('kind'), 'A change from a page button'))} "
                   f"{'is running' if run.get('running') else 'is queued'}. This page checks again every 15 seconds."
                   "</p>")
    # while a step waits or runs, the box is about that step alone: the last one's output would read as its own
    if run.get("at") and (not kinds or run.get("kind") in kinds) and not (run.get("running") or run.get("queued")):
        ok = run.get("rc") == 0
        out.append(f"<p class={'ok' if ok else 'bad'}><b>{_e(PAGE_WRITE_WHAT.get(run.get('kind'), run.get('kind')))}"
                   f"</b> {_when(run.get('at'))}: "
                   f"{_e(page_next_words(run.get('summary')) or ('done' if ok else 'failed'))}</p>")
        if run.get("lines"):
            out.append("<details><summary>This step's output, as the command printed it</summary><pre>" + _e("\n".join(run["lines"])) + "</pre></details>")
        u = run.get("undo") or {}
        if u.get("backup") and u.get("instance"):
            out.append(f"<p><b>Undo:</b> restore the backup it took first, {_e(u['backup'])}: "
                       f"{restore_button(u['backup'], u['instance'])}</p>")
        out.append(older_backup_html(run.get("older")))
    return f"<section id=restore><h2>Last run from this page</h2>{''.join(out)}</section>" if out else ""


# 1.1.2 (decision 13): every undo is one list, Undo (/undo)
ALL_UNDOS = "<p class='mut allundo'><a href='/undo'>Every undo in one list → All undos</a></p>"


BACKUPS_OPEN = 5                    # backups listed open on Undo an apply; older ones fold under "N older backups"
CONFIG_BACKUPS_LINK = "<a href='/settings?tab=general#config-backups'>Settings → General → Config backups</a>"
# turn_on_form's staged note, as Undo an apply strips it from the arr backup check once its own note says why


def render_backups(bs, cmp=None, err="", a="", b="", instance="", job=None, run=None, protected=(), note="",
                   arr_backups="", compare_note="", show=""):
    """/backups, Changes → Undo an apply: the snapshots taken before each apply, one group per backup ("Before the
    Apply 50 min ago: 5 changes in 2 libraries") and one line per library with Compare (with the next newer backup)
    and Restore…. Restore… is a page button for one backup and one library: its dry run on a danger confirm page,
    then a queued restore that takes a backup first (docs/write-gates.md). arr_backups: the arrs' own backups,
    checked (render_backup_check). compare_note: why there is nothing to compare for the pick (said, not an error),
    in the section a Compare link lands on (#compare). show: a backup's name (the Applied card's Undo link): its
    group is drawn open even when it sits among the older ones"""
    bn = backup_now_html(job)
    if "id=backup-now-off" in bn:                       # the staged reason once, at the top
        arr_backups = TURN_ON_OFF_RX.sub("", arr_backups)
    # I24: with no backups yet, the empty line is this card's own first line (not a second card also titled Backups)
    none_yet = ("" if bs else "<p class=mut id=backup-list>No backups yet: the first apply takes one"
                + (", or take one now with the button below." if "<form" in bn else ".") + "</p>")
    out = ["<section id=snapshots><h2>Backups before Apply</h2>" + none_yet + help_list(
        [Html("<b>Compare</b> shows what changed between a backup and the next one."),
         Html("<b>Restore…</b> puts one library back as it was in that backup. Its page shows a dry run first and "
              "asks. Read only libraries are never restored."),
         Html("Optimizearr's own settings have their own backups: " + CONFIG_BACKUPS_LINK + ".")],
        lead=Html("A backup of each library's formats, profiles, size limits, naming and settings is saved before "
                  "every Apply (and every Restore), so you can go back.")) +
           bn + zone_note("Backup times") + "</section>", flash_html(note), page_write_html(run, ("restore",))]
    if err:
        out.append(f"<section class=bad id=msg role=alert tabindex=-1>{flash_err_html(err)}</section>")
    if compare_note:
        # where the Compare link's #compare lands; never a second id=msg beside an error
        out.append(f"<section class=warn id=compare role=status tabindex=-1><p>{_e(compare_note)}</p></section>")
    if cmp:
        out.append(backup_compare_html(cmp, bs, protected))
    if not bs:
        # the empty list is the Backups card's own line (the toolbar's All undos is the way to the Activity log)
        out.append(arr_backups)
        return page("Undo an apply", "".join(out), refresh=15 if (run or {}).get("running") or (run or {}).get("queued") else False)
    by = {x["name"]: x for x in bs}
    # a library a compare can show: one at least two backups hold; after a compare, only the ones both hold
    count = collections.Counter(i for x in bs for i in x["instances"])
    insts = sorted(i for i, k in count.items() if k >= 2)
    lacks = ""
    if cmp and cmp.get("a") in by and cmp.get("b") in by:
        ia, ib = set(by[cmp["a"]]["instances"]), set(by[cmp["b"]]["instances"])
        insts = sorted(ia & ib)
        miss = [f"{', '.join(sorted(ia - ib))} (not in {cmp['b']})" if ia - ib else "",
                f"{', '.join(sorted(ib - ia))} (not in {cmp['a']})" if ib - ia else ""]
        miss = [m for m in miss if m]
        if miss:
            lacks = ("<p class=mut>Left out of the library list, as only one of the two backups holds them:</p>"
                     "<ul class=alist>" + "".join(f"<li>{_e(m)}</li>" for m in miss) + "</ul>")
    if cmp:
        a_sel, b_sel = cmp["a"], cmp["b"]
    else:
        a_sel = a if a in by else (bs[1]["name"] if len(bs) > 1 else bs[0]["name"])
        b_sel = b if b in by or b in ("next", "latest") else "next"
    inst_sel = instance if instance in insts else (insts[0] if insts else "")

    def opt(x, cur):
        # to the second, with the list's own count: two backups taken in one minute never read the same
        kind = {"pre-apply": "before an Apply", "pre-restore": "before a Restore"}.get(x.get("label"), "backup")
        sm = x.get("summary") if isinstance(x.get("summary"), dict) else None
        n = (" · no changes" if sm and not _int(sm.get("changes")) else
             f" · {plural(_int(sm.get('changes')), 'change')}" if sm else "")
        return (f"<option value='{_e(x['name'])}'{' selected' if x['name'] == cur else ''}>{_e(x['at'][:19])} · "
                f"{_e(kind)}{_e(n)}</option>")
    if insts:
        out.append("<section><h2>Compare</h2><form method=get action='/backups'><label>Backup <select name=a>"
                   + "".join(opt(x, a_sel) for x in bs) + "</select></label><label>with <select name=b>"
                   f"<option value=next{' selected' if b_sel == 'next' else ''}>the next newer backup</option>"
                   f"<option value=latest{' selected' if b_sel == 'latest' else ''}>the newest backup</option>"
                   + "".join(opt(x, b_sel) for x in bs) + "</select></label><label>Library <select name=instance>"
                   + "".join(f"<option{' selected' if i == inst_sel else ''}>{_e(i)}</option>" for i in insts)
                   + "</select></label><button>Compare</button></form>" + lacks + "</section>")
    newest = {}
    for x in bs:                                        # newest first: the first backup seen holding a library
        for i in x["instances"]:
            newest.setdefault(i, x["name"])
    groups = []
    for x in bs:
        rows, latest = [], 0
        for i in x["instances"]:
            if newest.get(i) == x["name"]:
                latest += 1
                cmpc = "<span class=mut>newest copy</span>"
            else:
                cmpc = (f"<a href='/backups?a={urllib.parse.quote(x['name'])}&amp;b=next&amp;instance="
                        f"{urllib.parse.quote(i)}#compare' aria-label='Compare {_e(i)} in {_e(x['name'])} with the "
                        "next newer backup'>Compare with the next backup</a>")
            # R13-F8: the libraries the Apply changed (backup_changed_first, from its journal) are marked, and first
            mark = (" <span class='pill p-find'>changed by this Apply</span>"
                    if i in (x.get("changed") or ()) else "")
            rows.append(f"<tr><td class=nw>{_e(i)}{mark}</td><td>{cmpc}</td>"
                        f"<td>{restore_button(x['name'], i, protected)}</td></tr>")
        body = ("<table><tr><th>library</th><th>compare</th><th><span class=sr>Restore</span></th></tr>"
                + "".join(rows) + "</table>") if rows else "<p class=mut>No library files in this backup.</p>"
        # the backup a first look wants most has no Compare: say Restore…'s first page is a look only
        # 1.0.10 (36): when and which backup on one line, why there is no Compare on the next, never run together
        why = ("" if not latest else
               "<p class=mut>No Compare for a library's newest copy: nothing newer was saved. To see what the Apply "
               "after it changed, press Restore…: its first page only shows a dry run and changes nothing.</p>"
               if x["label"] == "pre-apply" else
               "<p class=mut>No Compare for a library's newest copy: nothing newer was saved. To see what would change "
               "now, press Restore…: its first page only shows a dry run and changes nothing.</p>")
        groups.append(f"<div class=bkgrp id='b-{_e(x['name'])}'><h3>{backup_title(x)}</h3>"
                      f"<p class=mut>{_e(str(x['at'])[:16])} {_e(zone_name())} · <code>{_e(x['name'])}</code></p>{why}"
                      f"{body}</div>")
    older = groups[BACKUPS_OPEN:]
    # the Applied card's Undo link (?show=<name>#b-<name>): a fragment inside a closed fold lands on nothing
    want = any(x["name"] == show for x in bs[BACKUPS_OPEN:])
    out.append("<section id=backup-list><h2>Backups</h2>" + "".join(groups[:BACKUPS_OPEN])
               + (f"<details class=more{' open' if want else ''}><summary>{plural(len(older), 'older backup')}"
                  f"</summary>{''.join(older)}</details>" if older else "") + "</section>")
    out.append(arr_backups)
    return page("Undo an apply", "".join(out), refresh=15 if (run or {}).get("running") or (run or {}).get("queued") else False)


def naming_diff_html(diff):
    """{key: (now, new)} -> a list; folder formats apart: they apply to new titles only"""
    files = [(k, v) for k, v in diff.items() if k not in arrtool.NAMING_FOLDER_FIELDS]
    folders = [(k, v) for k, v in diff.items() if k in arrtool.NAMING_FOLDER_FIELDS]
    def row(k, v):
        a, b = (v or [None, None])[:2] if isinstance(v, (list, tuple)) and len(v) >= 2 else (None, None)
        # the whole format, wrapped by the table, never cut (the codec and {-Release Group} sit at the end)
        a, b = ("-" if x is None else x if isinstance(x, str) else json.dumps(x) for x in (a, b))
        # what the new format adds at the end, tinted
        if isinstance(a, str) and isinstance(b, str) and a and b.startswith(a) and len(b) > len(a):
            after = f"<code>{_e(a)}<ins>{_e(b[len(a):])}</ins></code>"
        else:
            after = f"<code>{_e(b)}</code>"
        return (f"<tr><th scope=row>{_e(NAMING_KEY_WORDS.get(k, k))}</th><td class=mut>Now</td><td><code>{_e(a)}</code>"
                f"</td></tr><tr><th></th><td class=mut>After</td><td>{after}</td></tr>")
    tbl = lambda rows: "<table class=ndiff>" + "".join(row(k, v) for k, v in rows) + "</table>"  # noqa: E731
    out = tbl(files) if files else ""
    if folders:
        out += ("<p><b>Folder format</b> (new titles only: renaming files never moves an existing title's folder, and "
                "this tool doesn't move folders. Radarr/Sonarr's own Movie/Series Editor does):</p>" + tbl(folders))
    return out


NAMING_KEY_WORDS = {"standardMovieFormat": "Movie file name", "movieFolderFormat": "Movie folder",
                    "standardEpisodeFormat": "Episode file name", "dailyEpisodeFormat": "Daily episode file name",
                    "animeEpisodeFormat": "Anime episode file name", "seriesFolderFormat": "Series folder",
                    "seasonFolderFormat": "Season folder", "specialsFolderFormat": "Specials folder",
                    "renameMovies": "Rename movies", "renameEpisodes": "Rename episodes",
                    "replaceIllegalCharacters": "Replace illegal characters", "multiEpisodeStyle": "Multi-episode style",
                    "colonReplacementFormat": "Colon replacement"}


def render_naming(st, err="", note=""):
    """/naming: the naming fix in the browser. rename-plan (reads) -> set the format (a confirm) -> one pilot title
    (a confirm) -> the owner checks it in the media server and ticks it -> capped batches (a danger confirm), only in a
    library whose pilot was checked under the current format. Each step is arrtool rename-plan / rename-apply.
    The four steps are a stepper: done (✓), the one to do now, and the later ones dimmed."""
    run = st.get("run") or {}
    busy = run.get("running") or run.get("queued")
    if busy:
        note = ""                      # the line under the steps says it is queued or running, and refreshes
    rp = st.get("plan") or {}
    order_n = st.get("order_n") if isinstance(st.get("order_n"), dict) else {}
    n_order = sum(order_n.values()) or len(st.get("order") or [])       # all of them: the menu holds the first 300 a library
    named = rp.get("named") if isinstance(rp.get("named"), dict) else {}
    n_named = sum(_int(x) for x in named.values())
    # the plain answer: how many it helps, what it does, and that watch history stays (the pilot checks it)
    lead = (f"<b>{plural(n_order, 'title')} {'has' if n_order == 1 else 'have'} files that score wrong</b> because "
            "their names leave out the codec or the release group." if n_order else
            "<b>Files whose names lack the codec or the release group score wrong.</b>")
    # a plain preview that went fine is step 1's own line; the box stays for a queued or failed run and an Undo
    pw = page_write_html(run, tuple(PAGE_WRITE_WHAT)[1:])
    if run.get("kind") == "rename-plan" and run.get("rc") == 0 and not busy:
        pw = ""
    out = [flash_html(note, err), f"<p class=pans>{lead} This renames them so Radarr/Sonarr score them right. Your "
           "media server usually keeps watch history: check it on the pilot (step 3). Every step after the first asks "
           "first, and nothing is renamed in bulk before you tick that you checked the pilot.</p>", pw]
    if not st.get("auth_on"):
        out.append("<section class=warn><p>These steps need a login: set a page password on <a href='/settings?tab=login'>"
                   "Settings → Login</a> first.</p>"
                   "</section>")
    if st.get("sweep_busy"):
        out.append("<section class=warn><p>The upgrade search is running: steps 2–4 wait until it stops. "
                   "<a href='/search#sweep'>Stop it on Upgrade search →</a></p></section>")
    # a step queued or running grays every step's button until it is done (pressing again would queue it twice)
    off = " disabled" if st.get("sweep_busy") or busy else ""
    wait = " disabled" if busy else ""            # the preview (it only reads) and the pilot tick wait for it alone
    form = lambda do, label, extra="", cls="", dis="": (  # noqa: E731
        f"<form class=inline method=post action='{NAMING_POST}'><input type=hidden name=do value='{do}'>{extra}"
        f"<button{' class=' + cls if cls else ''}{dis}>{_e(label)}</button></form>")
    pend = st.get("pending_format") or {}
    order, pilots, ok = st.get("order") or [], st.get("pilots") or {}, set(st.get("pilot_ok") or [])
    # the format counts as set per library from arrtool's record (rename-format.json, the plan's hash), so later
    # steps never undo it; a preview from before that record (no hash in it) falls back to the last page run
    fset = set(st.get("format_set") or [])
    legacy = (not isinstance(rp.get("hash"), dict) and run.get("kind") == "rename-format" and run.get("rc") == 0
              and bool(rp) and str(run.get("at") or "") >= str(rp.get("made") or ""))
    fmt_set = bool(rp) and bool(pend) and (legacy or all(n in fset for n in pend))
    fmt_ready = {n for n in pend if legacy or n in fset}      # libraries whose pilot may run now
    # a preview that looked at no library (all Read only, or none answered) has checked nothing: not "done"
    none_read = bool(rp) and isinstance(rp.get("libraries"), list) and not rp["libraries"]
    unread = rp.get("unread") if isinstance(rp.get("unread"), dict) else {}
    done = [bool(rp), bool(rp) and not none_read and (not pend or fmt_set), bool(ok), False]
    now_i = next((i for i, d in enumerate(done) if not d), 3)

    def step(i, title, body):
        cls = "st-done" if done[i] else "st-now" if i == now_i else "st-later"
        mark = "✓" if done[i] else str(i + 1)
        line = (f"<div class='stepline{' done' if done[i - 1] else ''}' aria-hidden=true></div>" if i else "")
        return (f"{line}<section class='step {cls}'><h2><span class=stn aria-hidden=true>{mark}</span>{_e(title)}"
                f"{' <span class=sr>(done)</span>' if done[i] else ''}</h2>{body}</section>")
    # 1. plan
    if busy and (run.get("queued_kind") or run.get("kind")) == "rename-plan":
        b1 = "<p class=warn>Preview running… (about a minute).<br>This page checks again by itself.</p>"
    else:
        b1 = "<p>" + (f"Made {when_text(rp.get('made'))}: {plural(n_order, 'title')} to rename." if rp else
                      "No preview yet: press Preview the renames.") + "</p>" + (
                          f"<p class=mut>{plural(n_named, 'mis-scored file')} left out: the name already has the codec and "
                          "the group, so a rename won't change the score. <a href='/mismatches'>Mis-scored files</a> says "
                          "why each one scores wrong.</p>" if n_named else "") + naming_scope_html(rp) + "".join(
            f"<div class='warn errbox'>{_e(n)} was not read: {error_fix_html(w, None, n)}</div>"
            for n, w in sorted(unread.items())[:10] if isinstance(w, str))
    b1 += naming_join_html(st.get("join"), wait if st.get("auth_on") else " disabled")
    out.append(step(0, "Preview the renames", b1 + f"<div class=pline>{form('plan', 'Preview again' if rp else 'Preview the renames', cls='' if rp else 'pri', dis=wait)} "
                    "<span class=mut>only reads</span></div>"))
    # 2. the format
    if not rp:
        b2 = "<p class=mut>After the preview.</p>"
    elif fmt_set:
        at_ = max((str((st.get("format_at") or {}).get(n) or "") for n in pend), default="") or run.get("at")
        b2 = (f"<p class=ok>Set {when_text(at_)} ✓ <span class=mut>(preview again to re-check)</span></p>"
              + naming_undo_html(st.get("format_old"), pend))
    elif pend:
        # a real-looking name first, the format's tokens folded
        b2 = "".join(f"<h3>{_e(n)}</h3>" + naming_example_html(d) for n, d in sorted(pend.items())) + \
            "<details class=hfold><summary>The naming formats, token by token</summary>" + "".join(
                f"<h3>{_e(n)}</h3>" + naming_diff_html(d) for n, d in sorted(pend.items())) + "</details>" + \
            (naming_undo_html(st.get("format_old"), fmt_ready) if fmt_ready else "") + \
            f"<div class=pline>{form('set-format', 'Set the format…', cls='pri', dis=off)}</div>"
    elif none_read:
        b2 = ("<p class=mut>No library was looked at: renames work on a Managed library (or one with \"rename\": "
              "true), and none " + ("answered" if unread else "is one yet") + ". Make one Managed on "
              "<a href='/settings?tab=libraries'>Settings → Libraries</a>, then Preview again.</p>")
    else:
        b2 = ("<p class=ok>Every library already has the naming format (as of the preview).</p>"
              + naming_undo_html(st.get("format_old"), (rp.get("naming") or {})))
    out.append(step(1, "Set the naming format", b2))
    # 3. the pilot: the titles of the libraries whose format is set (or needed nothing), so a second library's pilot
    # can run once the first is done
    b3 = []
    pick_ok = [(i, t) for i, t in enumerate(order) if t.get("instance") not in pend or t.get("instance") in fmt_ready]
    if pend and not fmt_ready:
        # the pilot renames with the format the arr has now: until step 2 sets the new one it would use the old names
        b3.append("<p class=mut>After step 2: the pilot uses the new format.</p>")
    elif pick_ok:
        # 1.3.0 (F7-8): the smallest title first, as one title is what the owner checks by hand: in a library with no
        # checked pilot yet, monitored, with the fewest files (a preview from before 1.3.0 has no counts: the first one)
        best = min(pick_ok, key=lambda x: (x[1].get("instance") in ok, not x[1].get("monitored"),
                                           _int(x[1].get("files")) or 10 ** 6, x[0]))
        opts = "".join(f"<option value={i}>{'(suggested) ' if (i, t) == best else ''}{_e(t.get('title'))} "
                       f"({_e(t.get('instance'))}" + (f", {plural(_int(t['files']), 'file')}" if _int(t.get("files")) else "")
                       + ")</option>" for i, t in [best] + [x for x in pick_ok if x != best])
        pick = f"<select name=i aria-label='Title to rename first'>{opts}</select> "
        b3.append(f"<div class=pline>{form('pilot', 'Rename this one…', pick, dis=off)}</div>")
        cut = [(n, k) for n, k in sorted(order_n.items()) if k > NAMING_ORDER_MAX]
        if cut:
            b3.append("<p class=mut>The menu holds " + ", ".join(
                f"the first {NAMING_ORDER_MAX} of {k:,} titles in {_e(n)}" for n, k in cut) + ". The batches rename "
                "the rest too.</p>")
    else:
        b3.append("<p class=mut>After step 2 for " + _e(", ".join(sorted(set(pend) - fmt_ready)))
                  + ": the pilot uses the new format.</p>"
                  if order else "<p class=mut>The preview found no title that a rename would help.</p>" if rp and not
                  none_read else "<p class=mut>After the preview: it lists the titles to rename.</p>")
    for n, p_ in sorted(pilots.items()):
        if not isinstance(p_, dict):
            continue
        line = f"<b>{_e(n)}</b>: pilot <b>{_e(p_.get('title'))}</b>, {when_text(p_.get('at'))}"
        if n in ok:
            b3.append(f"<p class=ok>{line}: checked ✓</p>")
        else:
            tick = ("<label class=tick><input type=checkbox name=understood value=1 required> I checked it in my media "
                    "server: it plays, and its watch state and subtitles are there</label> "
                    f"<input type=hidden name=instance value='{_e(n)}'>")
            b3.append(f"<p>{line}. {pilot_find_html(p_.get('title'), st.get('ms_search'))}</p>"
                      f"<div class=pline>{form('pilot-checked', 'I checked the pilot', tick, dis=wait)}</div>")
    out.append(step(2, "Rename one title and check it", "".join(b3)))
    # 4. batches
    if ok:
        sel = "<select name=limit aria-label='Titles in this batch'>" + "".join(f"<option>{b}</option>" for b in NAMING_BATCHES) + "</select> titles "
        # after a batch the preview ran again by itself (run_page_write): what it found is what is left
        after = run.get("kind") == "rename-plan" and run.get("rc") == 0 and not busy and (run.get("meta") or {}).get("after")
        n_left = sum(_int(order_n.get(n)) for n in ok) if order_n else n_order
        b4 = (f"<div class=pline>In {_e(', '.join(sorted(ok)))}: {form('batch', 'Rename the next batch…', sel, 'danger', off)}</div>"
              + (f"<p class=ok>The last batch is done. {plural(n_left, 'title')} left"
                 + (f" in {_e(', '.join(sorted(ok)))}" if n_left != n_order else "") + ".</p>" if after else
                 f"<p class=mut>{plural(n_order, 'title')} in the last preview.</p>" if order else "")
              + "<p class=mut>Each batch renames the next titles that still have files to rename. Press it again "
              "for the next. <a href='/mismatches'>Mis-scored files</a> shows what is left after the next audit.</p>")
    else:
        b4 = "<p class=mut>After you checked a pilot: nothing is renamed in bulk before that.</p>"
    out.append(step(3, "Rename the rest, in batches", b4))
    return page("Naming fix", "".join(out), refresh=15 if busy else False)


# sample values for a naming format's tokens: the example names on the Naming fix (what a file would be called)
NAMING_SAMPLE = (("{Movie CleanTitle}", "Heat"), ("{Movie Title}", "Heat"), ("{(Release Year)}", "(1995)"),
                 ("{Release Year}", "1995"), ("{Series TitleYear}", "Breaking Bad (2008)"),
                 ("{Series Title}", "Breaking Bad"), ("{Series CleanTitle}", "Breaking Bad"),
                 ("{season:00}", "01"), ("{episode:00}", "01"), ("{Episode CleanTitle}", "Pilot"),
                 ("{Episode Title}", "Pilot"), ("{[Quality Full]}", "[Bluray-1080p]"), ("{Quality Full}", "Bluray-1080p"),
                 ("{[Quality Title]}", "[Bluray-1080p]"), ("{Quality Title}", "Bluray-1080p"),
                 ("{[Mediainfo AudioCodec}{ Mediainfo AudioChannels]}", "[DTS 5.1]"),
                 ("{[MediaInfo AudioCodec}{ MediaInfo AudioChannels]}", "[DTS 5.1]"),
                 ("{[Mediainfo VideoCodec]}", "[x265]"), ("{[MediaInfo VideoCodec]}", "[x265]"),
                 ("{MediaInfo VideoCodec}", "x265"), ("{Mediainfo VideoCodec}", "x265"),
                 ("{-Release Group}", "-Prof"), ("{Release Group}", "Prof"))


def naming_example(fmt):
    """a naming format with sample values: "{Movie CleanTitle} {(Release Year)} {Quality Full}" -> "Heat (1995)
    Bluray-1080p.mkv". Tokens without a sample (editions, custom formats, HDR) drop out, as they would for a plain
    1080p file"""
    s = str(fmt or "")
    if not s:
        return ""
    for k, v in NAMING_SAMPLE:
        s = re.sub(re.escape(k), v.replace("\\", "\\\\"), s, flags=re.I)
    for _ in range(3):
        s = re.sub(r"\{[^{}]*\}", "", s)
    s = re.sub(r"\s+", " ", s).strip(" -")
    return s + ".mkv" if s else ""


def naming_example_html(diff):
    """Naming fix step 2: each file-name format as an example name, now → after (the tokens are in a fold below)"""
    rows = []
    for k, v in diff.items():
        if k in arrtool.NAMING_FOLDER_FIELDS or not (isinstance(v, (list, tuple)) and len(v) >= 2):
            continue
        a, b = naming_example(v[0]), naming_example(v[1])
        if not b:
            continue
        rows.append(f"<tr><th scope=row>{_e(NAMING_KEY_WORDS.get(k, k))}</th><td><span class=mut>Now</span> "
                    f"<code>{_e(a or '-')}</code><br><span class=mut>After</span> <code>{_e(b)}</code></td></tr>")
    if not rows:
        return naming_diff_html(diff)
    return ("<table class=nex>" + "".join(rows) + "</table><p class=mut>For example: a 1080p x265 file from the group "
            "Prof. The codec and the group in the name are what Radarr/Sonarr score.</p>")


NAMING_SKIP_WORDS = {"read_only": "Read only (file names left as they are)",
                     "not_primary": "not marked as your main Movies or TV library"}


def naming_scope_html(rp):
    """Naming fix step 1: the libraries the preview covers and the ones it leaves out, each with why (rename-plan's
    own rule: a library that isn't read only and is marked as a main library, or has "rename": true)"""
    rp = rp if isinstance(rp, dict) else {}
    cov = [str(n) for n in rp.get("libraries") or [] if isinstance(n, str)] if isinstance(rp.get("libraries"), list) \
        else []
    sk = {str(n): str(w) for n, w in (rp.get("skipped") or {}).items()} if isinstance(rp.get("skipped"), dict) else {}
    if not cov and not sk:
        return ""
    out = []
    if cov:
        # 1.0.10 (36): more than three names are chips, not a sentence
        out.append(f"<p>Covers {plural(len(cov), 'library', 'libraries')}: {_e(', '.join(cov))}.</p>" if len(cov) <= 3
                   else f"<p>Covers {plural(len(cov), 'library', 'libraries')}:</p>{sc_chips(cov, cap=40)}")
    if sk:
        # one line per reason, its libraries after it
        by = collections.OrderedDict()
        for n, w in sorted(sk.items())[:40]:
            by.setdefault(w, []).append(n)
        out.append("".join(f"<p class=mut>Left out, {_e(NAMING_SKIP_WORDS.get(w, w))}:</p>{sc_chips(ns, cap=40)}"
                           for w, ns in by.items()))
        if "not_primary" in sk.values():
            out.append("<p class=mut>Tick a library below to add it.</p>")
            out.append("<details class=cmdfold><summary>Config file</summary><p>A library is covered when its block in "
                       "config/instances.json has <code>\"primary\": true</code> (your main Movies and TV pair) or "
                       "<code>\"rename\": true</code>.</p></details>")
    return "".join(out)


def naming_join_html(join, dis=""):
    """1.3.0 (F7-8): step 1's tick per library that isn't in by itself (Service.naming_join). '' with none"""
    if not join:
        return ""
    return ("<details class=hfold" + (" open" if any(join.values()) else "") + "><summary>Add another library</summary>"
            f"<form method=post action='{NAMING_POST}'><input type=hidden name=do value=join>" + "".join(
                f"<label class=tick><input type=checkbox name='lib_{_e(n)}' value=1{' checked' if on else ''}> {_e(n)}</label> "
                for n, on in sorted(join.items())) + f"<button class=small{dis}>Save</button></form>"
            "<p class=mut>A ticked library is in the next preview. None of its files is renamed before its own format is set "
            "and its own pilot is checked. For a Read only library: "
            "<a href='/settings?tab=libraries'>Settings → Libraries</a>, Renames.</p></details>")


def naming_undo_html(old, libs, inline=False):
    """the undo for Set the format: each library's naming settings as they were before it (arrtool journals them
    first and keeps them in rename-format.json), to set back in the arr by hand: the file-name formats, the folder
    format a preset changed, and the Rename Episodes/Movies switch set-format turns on. inline: one run of text for a
    confirm page's Undo line"""
    old = old if isinstance(old, dict) else {}
    rows = []
    for n in sorted(libs or ()):
        vals = old.get(n) or {}
        # file names first, then folders, then the switches
        keys = sorted(vals, key=lambda k: (isinstance(vals[k], bool), k in arrtool.NAMING_FOLDER_FIELDS, k))
        for k in keys:
            v = vals[k]
            label = _e(NAMING_KEY_WORDS.get(k, k))
            if isinstance(v, bool):
                rows.append(f"{_e(n)}, {label}: was {'on' if v else 'off'}")
            elif isinstance(v, str) and v:
                rows.append(f"{_e(n)}, {label}: <code>{_e(v)}</code>")
    if not rows:
        return ""
    if inline:
        return " Set it back to: " + "; ".join(rows[:16]) + "."
    rows = [f"<li>{r}</li>" for r in rows]
    return ("<div class=nundo><p><b>Undo:</b> set it back to the old format in Radarr/Sonarr (Settings → Media Management "
            "→ Episode or Movie Naming, and the folder format and Rename switch there):</p><ul>" + "".join(rows[:16])
            + "</ul></div>")


def pilot_find_html(title, bases):
    """the pilot's "open it in your media server": a search link in each one set up under Settings → Integrations, or
    plain words when none is. The link uses the address Optimizearr reaches the server on, which may not open from
    the owner's browser (a container name), so the title is always in the text to search by hand"""
    t = str(title or "")[:200]
    links = [(name, f"<a href='{_e(href)}' target=_blank rel=noopener>search for it in {_e(name)} ↗</a>")
             for name, href in ms_search_links(t, bases)]
    if not links:
        return f"Search for <b>{_e(t)}</b> in Plex, Jellyfin or Emby and open it there first."
    names = " or ".join(_e(n) for n, _ in links)
    return ("Open it in your media server first: " + " · ".join(a for _, a in links)
            + f" (if the link doesn't open, open {names} yourself and search for <b>{_e(t)}</b>).")


NAMING_FILES_SHOWN = 50          # the pilot's confirm lists this many of the title's files, and says so when there are more


def naming_confirm_text(kind, st, meta):
    if kind == "rename-format":
        pend = st["pending_format"]
        # the format as it was, from the preview: what Undo sets back (arrtool journals it again before it sends)
        old = {n: {k: (v[0] if isinstance(v[0], bool) else str(v[0])[:500]) for k, v in d.items()
                   if isinstance(v, (list, tuple)) and len(v) >= 2 and v[0] is not None}
               for n, d in pend.items() if isinstance(d, dict)}
        undo = naming_undo_html(old, pend, inline=True)
        return ("<h2>Set the naming format?</h2><p>Radarr/Sonarr's naming settings change to these. For example:</p>"
                + "".join(f"<h3>{_e(n)}</h3>" + naming_example_html(d) for n, d in sorted(pend.items()))
                + "<details class=hfold><summary>The naming formats, token by token</summary>" + "".join(
                    f"<h3>{_e(n)}</h3>" + naming_diff_html(d) for n, d in sorted(pend.items())) + "</details>"
                + confirm_lines(
                    does="Radarr and Sonarr use the new file naming format. New downloads get the new names.",
                    keeps="Files already on disk are not renamed yet, and nothing is downloaded or deleted.",
                    undo="set the old format back in Radarr/Sonarr: it is recorded in the Activity log before the change, "
                         "and the Naming fix shows it under step 2." + (undo or "")))
    if kind == "rename-pilot":
        t = st["order"][meta["i"]]
        files = meta.get("files")
        table = ""
        if files:
            table = ("<table class=tfiles><tr><th>now</th><th>after</th></tr>" + "".join(
                f"<tr><td class=rnow><code>{wrap_name(x.get('old'))}</code></td><td><code>{wrap_name(x.get('new'))}"
                "</code></td></tr>" for x in files[:NAMING_FILES_SHOWN]) + "</table>")
            if len(files) > NAMING_FILES_SHOWN:
                table += f"<p class=mut>{NAMING_FILES_SHOWN} of {len(files):,} files listed; all of them are renamed.</p>"
        elif files == []:
            table = "<p class=mut>Radarr/Sonarr's rename preview lists no file for it: its names already match.</p>"
        return (f"<h2>Rename {_e(t.get('title'))}?</h2><p>In <b>{_e(t.get('instance'))}</b>: its files get the new "
                f"names (Radarr/Sonarr's own Rename).</p>{table}" + confirm_lines(
                    does="Only this one title is renamed. Then open it in your media server and check it plays, with "
                         "its watch state and subtitles.",
                    keeps="Every other title, and the files' contents and folders.",
                    undo="none by button: set the old format back (the Naming fix shows it under step 2) and "
                         "rename it again."))
    libs = ", ".join(st["pilot_ok"])
    first = [t for t in st.get("order") or [] if t.get("instance") in st["pilot_ok"]][:meta["limit"]]
    nxt = ("<p>The first titles in the rename plan (Radarr/Sonarr re-reads the list when you press):</p><ul>" + "".join(
        f"<li>{_e(t.get('title'))} <small>({_e(t.get('instance'))})</small></li>" for t in first) + "</ul>"
           if first else "")
    return (f"<h2>Rename up to {meta['limit']} titles?</h2><p>In <b>{_e(libs)}</b>: the next {meta['limit']} titles "
            "from the rename plan that still have files to rename. Only libraries whose pilot you checked under this "
            "format. <a href='/naming'>Naming</a> lists the plan.</p><p><b>What can go wrong:</b> a media server may "
            "treat a renamed file as new, and lose its watched mark or date added.</p>" + confirm_lines(
                does=f"Radarr/Sonarr renames the files of those {meta['limit']} titles on disk to the new naming format "
                     "(the same change you checked on the pilot title).",
                keeps="The files' contents and folders, and every title after these (press again for the next "
                      "batch).",
                undo="none by button: set the old format back (the Naming fix shows it under step 2) and rename "
                     "back in Radarr/Sonarr.", detail=nxt))


# E36: "All entries" is every entry; "Written by jobs" only what the jobs wrote (two names that can't be read as one).
# Review 4 (A3): each tab counts lines of the list (a run's writes are one line, "96 changes in radarr"), so no tab
# is named "changes": a count of lines can't read as a count of changes
HISTORY_KINDS = (("", "All entries"), ("overnight", "Last night"), ("apply", "Applies"), ("command", "Buttons pressed"),
                 ("write", "Done by jobs"), ("webhook", "Webhooks"), ("backup", "Backups"), ("config", "Config saves"),
                 ("undo", "Undo"))
# kinds whose entries never name a library: no Library filter there (it would only ever find nothing)
HISTORY_NO_LIB_KINDS = frozenset({"config", "undo"})
# each filter's own empty page: what would show there, and how it gets there
HISTORY_EMPTY = {
    "": ("Nothing yet", "Applies, page buttons, changes, webhook calls, backups and config saves show here as they "
                        "happen."),
    "overnight": ("Nothing last night", "Nothing ran or changed between the times above: no job run, no upgrade "
                                        "search, no import."),
    "apply": ("No applies yet", Html("Each Apply from <a href='/changes'>Changes</a> shows here with its libraries and "
                                   "its backup, and Restore… puts it back.")),
    "command": ("No buttons pressed yet", "Search now, Grab, Monitor and the other page buttons show here once "
                                          "pressed."),
    "write": ("No changes yet", "Changes the jobs make (labels, Leaving Soon, date fixes) show here. An Apply's "
                               "changes are under Applies."),
    "webhook": ("No webhook calls yet", Html("Radarr, Sonarr and the others can call this page when they grab or "
                                             "import, so the right job runs at once.<br><span class=nw>How to set them up:</span> "
                                             "<a class=nw href='/settings?tab=integrations#webhooks'>Settings → Integrations → "
                                             "Webhooks</a>.")),
    "backup": ("No backups yet", Html("A backup is taken before every Apply and Restore: "
                                      "<a class=nw href='/backups'>Changes → Undo an apply</a>.")),
    "config": ("No config saves yet", Html("Each save from Settings keeps the old config: "
                                           "<a href='/settings?tab=general#config-backups'>Config backups</a>.")),
}
# round 4 (D5): the Type column in plain words ("write" and "command" are the code's words)
HISTORY_TYPE_WORDS = {"write": "change", "command": "button"}
HISTORY_PAGE = 100
# the tabs that list the runs (journals) and their undo, and that list's name (J8)
HISTORY_RUN_KINDS = frozenset({"", "write", "undo"})
HISTORY_RUNS_TITLE = "Runs you can undo"          # the Undo tab: only runs with a button or a command
HISTORY_RUNS_ALL = "Runs and how to undo them"     # All entries and Written by jobs: every run, its undo in words too
HISTORY_CMD_FOLD = "Command for the server (advanced)"     # a run's undo command, folded (J19)
HISTORY_RUNS_SHOWN = 5          # C2 (1.0.8): the runs listed at the top before "Older runs (n)"
HISTORY_RUN_GROUP_MIN = 2       # C1 (1.0.8): this many writes of one run in a row fold under one line


def run_row_id(journal):
    """the runs table's row id for one journal (a fixed shape, never the file name itself)"""
    return "run-" + hashlib.sha1(str(journal or "").encode("utf-8", "replace")).hexdigest()[:10]


def history_units(rows):
    """the Activity rows as the table shows them: each entry alone, except a run's writes next to each other (one
    journal, not the page buttons' day file), which are one ("run", [entries]) unit from HISTORY_RUN_GROUP_MIN on"""
    units, cur = [], []

    def flush():
        if len(cur) >= HISTORY_RUN_GROUP_MIN:
            units.append(("run", list(cur)))
        else:
            units.extend(("one", e) for e in cur)
        cur.clear()
    for e in rows:
        j = str(e.get("journal") or "")
        if e.get("kind") == "write" and j and not j.startswith("actions-"):
            if cur and cur[0].get("journal") != j:
                flush()
            cur.append(e)
            continue
        flush()
        units.append(("one", e))
    flush()
    return units


def history_row_html(e, now, libs):
    """one Activity entry as a table row: when, type, what (its title linked, the library, what changed), result"""
    change = str(e.get("change") or "")
    # an import's release name breaks after its dots on a phone (rel_wbr escapes it), never inside a word
    sub = (f"<div class='mut hchg'>{rel_wbr(change) if e.get('kind') == 'import' else _e(change)}</div>" if change else
           f"<div class='mut hchg'>{_e(e['doing'])}</div>" if e.get("kind") == "write" and e.get("title")
           and e.get("doing") else "")
    return (f"<tr{_call_title(e)}><td>{when_text(e['at'], now)}</td><td>{_e(HISTORY_TYPE_WORDS.get(e['kind'], e['kind']))}</td><td>"
            f"{history_what(e, libs)}{sub}{_call_line(e)}</td><td class='{'bad' if e.get('bad') else 'mut'}'>"
            f"{OK_PILL if e['result'] == 'ok' else history_result_html(e)}</td></tr>")


def history_run_result(es):
    """a folded run's result in a few words: "all OK", else how many failed, had no answer or only an attempt"""
    c = collections.Counter("ok" if e.get("result") == "ok" else "attempt" if e.get("result") == "attempt only"
                            else str(e.get("result") or "").split(" ")[0] for e in es)
    if set(c) == {"ok"}:
        return OK_PILL + " <span class=mut>all of them</span>"
    parts = [(c.get("error", 0), "failed", "p-bad"), (c.get("unknown", 0), "without an answer", "p-bad"),
             (c.get("attempt", 0), "attempt only", "p-warn")]
    out = [f"<span class='pill {cls}'>{n} {w}</span>" for n, w, cls in parts if n]
    if c.get("ok"):
        out.append(f"<span class=mut>{c['ok']} OK</span>")
    return " ".join(out) or _e(", ".join(sorted(c)))


def history_unit_html(u, now, libs, runs=()):
    """one line of the Activity table: an entry, or one run's writes as a line with their count and a fold. runs: the
    journals the runs table lists (a run's line links to its row there)"""
    kind, x = u
    if kind == "one":
        return history_row_html(x, now, libs)
    es = x
    j = str(es[0].get("journal") or "")
    lib_n = sorted({str(e.get("lib") or "") for e in es if e.get("lib")})
    where = (" in " + ", ".join(lib_n[:3]) + (f" and {len(lib_n) - 3} more" if len(lib_n) > 3 else "")) if lib_n else ""
    bad = any(e.get("bad") or e.get("alarm") for e in es)      # malware taken out is never behind a closed fold
    inner = "".join(
        f"<li>{history_what(e, libs)}"
        + (f" <span class='mut hchg'>· {_e(e['change'])}</span>" if e.get("change") else
           f" <span class='mut hchg'>· {_e(e['doing'])}</span>" if e.get("title") and e.get("doing") else "")
        + " · " + (OK_PILL if e["result"] == "ok" else f"<span class={'bad' if e.get('bad') else 'mut'}>"
                   f"{history_result_html(e)}</span>") + "</li>" for e in es)
    # review 2 (19): the run's result sits in the Result column, as a single entry's does, never inside What
    # live re-check system-14: the run is named by its start and listed by its last change, so its words say both
    # ("Upgrade search, Dec 21 11:53 to 14:00"), never "2 h ago" beside 11:53 alone
    return (f"<tr class=hrun><td>{when_text(es[0]['at'], now)}</td><td>change</td><td>"
            f"<details class=hrun{' open' if bad else ''}><summary><b>{_e(run_span_words(j, es))}</b> · "
            f"{plural(len(es), 'change')}{_e(where)}</summary><ul class='alist hrows'>{inner}</ul></details>"
            + (f"<div class=mut><a href='#{run_row_id(j)}'>Its undo ↑</a></div>" if j in runs else "")
            + f"</td><td class=hres>{history_run_result(es)}</td></tr>")


def run_span_words(journal, es):
    """a run's words with its span: journal_words ("Upgrade search, Dec 21 11:53") and, when its last change came
    later, " to 14:00" (" to Dec 22 01:10" on another day)"""
    words = journal_words(journal)
    start = local_dt(_stamp_iso(str(journal or "")))
    ts = [t for t in (local_dt(e.get("at")) for e in es or () if isinstance(e, dict)) if t]
    if not start or not ts or words == str(journal or ""):
        return words
    end = max(ts)
    if end.replace(tzinfo=None) - start.replace(tzinfo=None) < datetime.timedelta(minutes=1):
        return words
    return words + (f" to {end:%H:%M}" if end.date() == start.date() else f" to {end:%b} {end.day} {end:%H:%M}")


def _stamp_iso(name):
    m = re.search(r"(\d{8})-(\d{6})", name)
    if not m:
        return ""
    d, t = m.groups()
    return f"{d[:4]}-{d[4:6]}-{d[6:]}T{t[:2]}:{t[2:4]}:{t[4:]}"


WRITE_NOUNS = {"collections": "the Leaving Soon collection", "customformat": "custom format", "qualityprofile": "quality profile",
               "qualitydefinition": "quality sizes", "delayprofile": "delay profile", "releaseprofile": "release profile",
               "command": "command", "release": "release (a grab)", "queue": "queue entry", "blocklist": "blocklist entry",
               "movie": "movie", "series": "series", "episode": "episode", "moviefile": "movie file",
               "episodefile": "episode file", "naming": "naming settings", "mediamanagement": "media management settings",
               "indexer": "indexer", "downloadclient": "download client", "notification": "connection",
               "importlist": "import list", "exclusions": "import exclusion", "importlistexclusion": "import exclusion",
               "tag": "tag", "rename": "rename", "editor": "titles (mass edit)", "torrents": "torrent",
               "request": "request", "library": "library", "collection": "collection"}
WRITE_VERBS = {"POST": "added", "PUT": "changed", "DELETE": "removed", "PATCH": "changed"}


def write_words(method, path):
    """a journal row's API call in words: "PUT /api/v3/qualityprofile/4" -> "changed quality profile 4"; anything
    not known stays as it was"""
    parts = [x for x in str(path or "").split("?")[0].split("/") if x and not re.match(r"^(api|v\d)\Z", x)]
    if not parts:
        return f"{method} {path}".strip()
    ident = parts[-1] if re.match(r"^\d{1,9}\Z", parts[-1]) else ""
    names = [x for x in parts if not re.match(r"^\d{1,9}\Z", x)]
    noun = WRITE_NOUNS.get(names[-1].lower()) or WRITE_NOUNS.get(names[0].lower())
    if not noun:
        return f"{method} {path}".strip()
    if noun == "command" and method == "POST":
        return "ran a command"
    if names[-1].lower() in ("test", "testall"):
        return f"tested {noun}" + ("s" if names[-1].lower() == "testall" else "")
    return f"{WRITE_VERBS.get(method, method.lower())} {noun}" + (f" {ident}" if ident else "")


def _drop_lib_prefix(lib, what):
    """a page button's words without its library said twice ("radarr: radarr: Dune is now monitored")"""
    w = str(what or "")
    while lib and w.lower().startswith(f"{str(lib).lower()}: "):
        w = w[len(lib) + 2:]
    return w


# a backup's kind as the Activity row says it (BACKUP_DIR_RX's labels)
BACKUP_ROW_WORDS = {"pre-apply": "Backup taken before the Apply", "pre-restore": "Backup taken before a Restore",
                    "backup": "Backup taken"}


def history_events(rows, backups, hook_events, config_saves, libs=None, config_notes=None):
    """one list, newest first: {at, kind, what, result, bad, lib, item}. lib and item name the title an entry is
    about, where it is known (a page button's journal row; a webhook from an app only one library uses); libs: the
    libraries an Apply or a backup holds (the Library filter finds those too). backups: folder names, or
    Service.backups() rows with "detail" (backup_run_detail): a pre-apply backup's row then has its Apply beside it.
    config_notes: {backup name: "Before a save: Schedule, 2 changes"} (Service.config_backup_notes)"""
    ev = []
    apps = collections.defaultdict(list)
    for n, v in (libs or {}).items():
        if isinstance(v, dict):
            apps[v.get("app")].append(n)
    # C1 (1.0.8): a write's "attempt" row and its outcome (ok / error / unknown) are one entry: read oldest first,
    # each outcome closes the oldest open attempt of the same call in the same journal; an attempt nothing closed
    # stays one entry, "attempt only" in amber (the run stopped, or is still going)
    pending = collections.defaultdict(list)
    # oldest first, each journal in its own line order (an attempt and its outcome often share one time)
    for r in sorted(rows, key=lambda r: (str(r.get("at") or ""), str(r.get("journal") or ""), _int(r.get("seq")))):
        # a page button: say what it was, not the API call (a Put the date back writes a plex-addedat journal, so its
        # undo works, with the button's words in "what")
        if str(r.get("journal") or "").startswith("actions-") or \
                (r.get("what") and str(r.get("journal") or "").startswith("plex-addedat-")):
            if r["phase"] == "attempt":
                continue
            ev.append({"at": r["at"], "kind": "command",
                       "what": f"{r['instance']}: {_drop_lib_prefix(r['instance'], r.get('what') or r['path'])}",
                       "result": (r["phase"] or "ok") + (f" {r['error']}" if r["error"] else ""),
                       "bad": r["phase"] in ("error", "unknown"), "lib": r["instance"], "item": r.get("item"),
                       "journal": r.get("journal"), "jcall": f"{r.get('method', '')} {r.get('path', '')}"})
            continue
        key = (r.get("journal"), r["instance"], r["method"], r["path"])
        if r["phase"] != "attempt" and pending.get(key):
            e = pending[key].pop(0)
            e.update(result=(r["phase"] or "ok") + (f" {r['error']}" if r["error"] else ""),
                     bad=r["phase"] in ("error", "unknown"), pill=None)
            for k in ("title", "change"):
                e[k] = e.get(k) or r.get(k) or ""
            if not e.get("item") and r.get("item"):
                e["item"] = r["item"]
            continue
        title = str(r.get("title") or "")
        e = {"at": r["at"], "kind": "write",
             "what": f"{r['instance']}: {title or write_words(r['method'], r['path'])}",
             "result": (r["phase"] or "ok") + (f" {r['error']}" if r["error"] else ""),
             "bad": r["phase"] in ("error", "unknown"), "lib": r["instance"], "item": r.get("item"),
             "call": f"{r['method']} {r['path']}", "journal": r.get("journal"),
             "jcall": f"{r['method']} {r['path']}", "title": title, "change": str(r.get("change") or ""),
             "doing": write_words(r["method"], r["path"]), "alarm": bool(r.get("alarm"))}
        if r["phase"] == "attempt":
            e.update(result="attempt only", pill="p-warn")
            pending[key].append(e)
        ev.append(e)
    ev.reverse()                          # newest first again (the sort below keeps that order within one time)
    for e in ev:
        # a title found after its row was made (the outcome row named it): the row's words follow
        if e.get("kind") == "write" and e.get("title") and not str(e["what"]).endswith(": " + e["title"]):
            e["what"] = f"{e['lib']}: {e['title']}"
    for e in hook_events or []:
        if isinstance(e, dict):
            ids = ", ".join(f"{k} {v}" for k, v in (e.get("ids") or {}).items() if isinstance(v, int)) \
                if isinstance(e.get("ids"), dict) else ""
            ids_ = e.get("ids") if isinstance(e.get("ids"), dict) else {}
            item = next((v for k, v in ids_.items() if k in ("movie", "series") and isinstance(v, int)
                         and not isinstance(v, bool) and v > 0), None)
            app = "radarr" if "movie" in ids_ else "sonarr" if "series" in ids_ else None
            one = apps.get(app) or []
            ev.append({"at": str(e.get("at") or ""), "kind": "webhook",
                       "what": f"{WEBHOOK_LABELS.get(e.get('source'), e.get('source'))}: "
                               f"{WEBHOOK_EVENT_ACTIONS.get(e.get('event'), e.get('event'))}" + (f" ({ids})" if ids else ""),
                       "result": "queued " + (", ".join(e.get("queued") or []) or "nothing"), "bad": False,
                       "lib": one[0] if len(one) == 1 and item else None, "item": item if len(one) == 1 else None,
                       "import": e.get("event") == "Download"})
    for b in backups:
        x = b if isinstance(b, dict) else {"name": str(b)}
        name = str(x.get("name") or "")
        m = BACKUP_DIR_RX.match(name)
        label = m.group("label") if m else ""
        held = [str(i) for i in x.get("instances") or []]
        show = f"/backups?show={urllib.parse.quote(name)}#b-{urllib.parse.quote(name)}" if m else "/backups#snapshots"
        det = x.get("detail") if isinstance(x.get("detail"), dict) else None
        if label in ("pre-apply", "pre-restore") and det:
            # the Apply itself, one row, read from the journal its backup folder keeps (Apply writes it there)
            ch, names = _int(det.get("changes")), [str(n) for n in det.get("libraries") or []]
            fail, unk = _int(det.get("failed")), _int(det.get("unknown"))
            # failed and unknown are HTTP writes (the journal's), not the changes counted above
            res = ("ok" if not fail and not unk else
                   ", ".join(w for w in (plural(fail, "write") + " failed" if fail else "",
                                         plural(unk, "write") + " without an answer" if unk else "") if w))
            where = ", ".join(names[:6]) + (f" and {len(names) - 6} more" if len(names) > 6 else "")
            ev.append({"at": _stamp_iso(name), "kind": "apply", "bad": bool(fail or unk), "href": show, "name": name,
                       "what": f"{'Apply' if label == 'pre-apply' else 'Restore'}: {plural(ch, 'change')}"
                               + (f" in {where}" if where else ""),
                       "result": res, "libs": names or held, "restorable": label == "pre-apply" and bool(held)})
        # a snapshot's row leads to where it is restored; its folder name only on hover (listed after its Apply:
        # the two share a time, and the Apply is the row people look for)
        ev.append({"at": _stamp_iso(name), "kind": "backup", "what": BACKUP_ROW_WORDS.get(label, "Backup taken"),
                   "result": ("saved: " + ", ".join(held[:6]) + (f" and {len(held) - 6} more" if len(held) > 6 else ""))
                   if held else "Radarr/Sonarr settings saved", "bad": False, "href": show, "name": name, "libs": held})
    notes = config_notes if isinstance(config_notes, dict) else {}
    for c in config_saves:
        note = str(notes.get(c) or "")
        said = re.sub(r"^Before (?:a save|a roll back|an Apply)(?::\s*|\Z)", "", note)
        head = ("Settings rolled back" if note.startswith("Before a roll back") else
                "Settings changed by an Apply" if note.startswith("Before an Apply") else "Settings saved")
        ev.append({"at": _stamp_iso(c), "kind": "config", "name": c,
                   "what": head + (f" ({said})" if said else ""),
                   "result": "old copy kept", "bad": False, "href": "/settings?tab=general#config-backups"})
    ev.sort(key=lambda x: x["at"], reverse=True)
    return ev


# a webhook event as the Activity log's sentence says it ("Radarr: imported a file"); the Webhooks table's noun
# is WEBHOOK_EVENT_NOUNS. Both name every event either knows (a test checks)
WEBHOOK_EVENT_ACTIONS = {"Download": "imported a file", "Grab": "grabbed a release", "Test": "test call",
                         "Rename": "renamed files", "MovieDelete": "deleted a movie", "SeriesDelete": "deleted a series",
                         "MovieFileDelete": "deleted a file", "EpisodeFileDelete": "deleted a file",
                         "Health": "health warning", "HealthIssue": "health warning",
                         "HealthRestored": "health restored", "MovieAdded": "added a movie",
                         "SeriesAdd": "added a series", "ManualInteractionRequired": "needs a manual import",
                         "ApplicationUpdate": "updated itself"}


def overnight_window(now):
    """the last night before now: 20:00 yesterday to 08:00 today (or to now, before 08:00). Before 08:00 the
    night is still today's, not the one before it"""
    t = now if isinstance(now, datetime.datetime) else local_dt(now) or datetime.datetime.now()
    day = t.date()
    start = datetime.datetime.combine(day - datetime.timedelta(days=1), datetime.time(OVERNIGHT_FROM))
    end = min(t, datetime.datetime.combine(day, datetime.time(OVERNIGHT_TO)))
    return start, end


def night_job_rows(n, j, rec, libs=()):
    """1.1.3 (STATUS-2): one job's Last night rows from its night record (night_add): each failed run, then one row for
    the runs that worked, one for those that found something and one for those that need a setting, with how many and
    the last one's time"""
    label, last = job_label(n)[0], str((j or {}).get("last") or "")
    base = {"kind": "job", "pill_whole": True, "log": n}
    out = [dict(base, at=str(r.get("at")), what=f"{label} ran", bad=True, pill="", run_at=r.get("at"),
                change=run_why_words(n, r, libs), result=f"{RUN_DOT_WORDS['failed']} (exit {r.get('rc')})")
           for r in rec["failed"] if local_dt(r.get("at"))]
    more = _int((rec["n"].get("failed") or [0])[0]) - len(rec["failed"])
    if more > 0 and out:
        out[0]["what"] += f", and {plural(more, 'earlier run')} failed too"
    kinds = [k for k in ("ok", "findings", "setup") if _int((rec["n"].get(k) or [0])[0])]
    for k in kinds:
        cnt, at = _int(rec["n"][k][0]), str(rec["n"][k][1])
        t = local_dt(at)
        if t is None:
            continue
        # its last run says what it found in its own words, as long as it is that run's summary
        said = summary_text((j or {}).get("summary") or "")[:160] if k == "findings" and at == last else ""
        alone = len(kinds) == 1 and not rec["failed"]
        words = {"ok": "all worked" if alone else "worked", "findings": "found something", "setup": "need a setting"}[k]
        out.append(dict(base, at=at, run_at=at, bad=False, change=said,
                        pill={"ok": "p-ok", "findings": "p-run", "setup": "p-warn"}[k],
                        **({"what": f"{label} ran", "result": RUN_DOT_WORDS[k]} if cnt == 1 else
                           {"what": f"{label}: {cnt} runs" + (f", {words}" if alone and k == "ok" else f" {words}"),
                            "result": f"last {t:%H:%M}", "folded": cnt})))
    return out


def job_run_row(n, j, r, libs=()):
    """one of a job's kept runs (the ones Tasks' dots show) as an Activity log row"""
    kind = r.get("kind") if r.get("kind") in RUN_DOT_WORDS else "ok"
    # live re-check system-14/15: a run's result is the pill every row has; its last run says what it
    # found in its own words under the name, not "found something"
    said = (summary_text((j or {}).get("summary") or "")
            if kind == "findings" and str(r.get("at")) == str((j or {}).get("last") or "") else "")
    return {"at": str(r["at"]), "kind": "job", "what": f"{job_label(n)[0]} ran", "bad": kind == "failed",
            "result": RUN_DOT_WORDS[kind] + (f" (exit {r.get('rc')})" if kind == "failed" else ""),
            "pill": {"ok": "p-ok", "findings": "p-run", "setup": "p-warn"}.get(kind, ""),
            "pill_whole": True,
            "change": run_why_words(n, r, libs) if kind == "failed" else said[:160], "log": n, "run_at": r["at"]}


def failed_runs_beside(jobs, night, libs=()):
    """1.3.0 (F16-5): the failed runs outside last night's hours that Tasks still shows as dots, for All entries: a job that
    fails by day showed on no list. Last night's own are in its rows"""
    start, end = night[1], night[2]
    return [job_run_row(n, j, r, libs) for n, j in (jobs or {}).items() for r in (j or {}).get("runs") or []
            if isinstance(r, dict) and r.get("kind") == "failed" and (t := local_dt(r.get("at"))) is not None
            and not start <= t <= end]


def overnight_events(ev, jobs, upgrades, now, searches=None, libs=()):
    """Overnight: the Activity log's entries in the last night, merged with each job's runs (Tasks' history), the
    imports the upgrade report saw and the upgrade search's night (searches: recent_searches, newest first: one
    summary row, then a row per grab), newest first. libs: the config's library names (run_why_words)"""
    start, end = overnight_window(now)

    def inside(at):
        t = local_dt(at)
        return t is not None and start <= t <= end
    out = [e for e in ev if inside(e["at"])]
    # what the upgrade search did last night (it is a service loop, not a job run)
    night = [r for r in searches or [] if isinstance(r, dict) and inside(r.get("at"))]
    if night:
        grabs = [r for r in night if r.get("result") == "grabbed"]
        known = known_grabs(r.get("result") for r in night)      # None: the log can't know of a grab (A11)
        out.append({"at": str(night[0]["at"]), "kind": "upgrade search", "href": "/search#searches",
                    "what": f"Upgrade search: {plural(len(night), 'title')} searched"
                            + (f", {known} grabbed" if known is not None else ""),
                    "result": "searched", "pill": "p-mut", "searched": len(night), "grabs": known})
        for r in grabs:
            out.append({"at": str(r["at"]), "kind": "upgrade search",
                        "what": f"{r.get('instance')}: {r.get('title')}" + season_suffix(r.get("season")),
                        "result": "grabbed" + (f" {r['release']}" if r.get("release") else ""), "pill": "p-run",
                        "lib": r.get("instance"), "item": r.get("item"), "title": str(r.get("title") or "")})
    night_key = start.date().isoformat()
    for n, j in (jobs or {}).items():
        nights = (j or {}).get("night")
        rec = nights.get(night_key) if isinstance(nights, dict) else None
        if night_ok(rec):
            out += night_job_rows(n, j, rec, libs)
            continue
        # no record of that night (its runs are from before 1.1.3 kept one): the runs Tasks' dots hold
        for r in (j or {}).get("runs") or []:
            if isinstance(r, dict) and inside(r.get("at")):
                out.append(job_run_row(n, j, r, libs))
    for u in upgrades or []:
        if inside(u.get("date")):
            word = {"up": "upgraded", "down": "downgraded"}.get(u.get("change"), "imported")
            # the word as a pill as the search's rows have it (upgraded green, downgraded amber, imported gray)
            # live re-check system-15: the release goes under the title (muted), the Result is the word's pill alone
            out.append({"at": str(u["date"]), "kind": "import", "what": f"{u.get('instance')}: {u.get('title')}",
                        "result": word, "change": str(u.get("release") or "")[:200],
                        "pill": {"upgraded": "p-ok", "downgraded": "p-warn"}.get(word, "p-mut"),
                        "bad": u.get("change") == "down", "lib": u.get("instance"), "item": u.get("item"),
                        "title": str(u.get("title") or "")})
    out.sort(key=lambda x: str(local_dt(x["at"]) or ""), reverse=True)
    return out, start, end


def night_reads(state_dir, rep, searches, rows, files, start, end):
    """what the Last night numbers must say about the lists they are counted from -> {"files_at": when the upgrade report
    was read, only when that is before the night's end (None: there is no report), "cut": the lists ("files",
    "searches", "writes") that stop at their limit inside the night, so it may hold more than they show, "unread" (1.2.9):
    the libraries that report couldn't read, whose files are the ones it knew before}"""
    def inside(ats):
        ts = [t for t in map(local_dt, ats) if t is not None]
        return bool(ts) and min(ts) >= start
    cut, out = set(), {}
    at = local_dt((rep or {}).get("at")) if isinstance(rep, dict) else None
    if at is None or at < end:
        out["files_at"] = at
        out["files_old"] = at is not None and at < start         # F1-2 (1.3.0): it saw nothing of this night
    insts = rep.get("instances") if isinstance(rep, dict) else None
    unread = sorted(n for n, v in (insts.items() if isinstance(insts, dict) else ()) if isinstance(v, dict) and v.get("not_read"))
    if unread:
        out["unread"] = unread
    for v in insts.values() if isinstance(insts, dict) else ():
        v = v if isinstance(v, dict) else {}
        more = v.get("recent_more")
        got = [x for rs in (v.get("recent"), more) if isinstance(rs, list) for x in rs if isinstance(x, dict)]
        most = arrtool.UPGRADE_RECENT_KEEP + (arrtool.UPGRADE_NIGHT_KEEP if isinstance(more, list) else 0)
        if len(got) >= most and inside(x.get("date") for x in got):
            cut.add("files")
    try:
        size = os.path.getsize(os.path.join(state_dir, "sweep-history.jsonl"))
    except OSError:
        size = 0
    if (len(searches) >= NIGHT_SEARCHES or size > NIGHT_SEARCH_TAIL) and inside(x.get("at") for x in searches):
        cut.add("searches")
    if (len(rows) >= NIGHT_JOURNAL_ROWS or len(files) >= NIGHT_JOURNALS) and inside(x.get("at") for x in rows):
        cut.add("writes")
    if any(f.get("more") and (local_dt(f.get("from")) or start) >= start for f in files):       # 1.3.0: one journal too long to read
        cut.add("writes")
    return dict(out, cut=cut)


# what the Activity page reads for Last night: searches (and the bytes of their file), journal rows, and journal_rows'
# own limit of files
NIGHT_SEARCHES, NIGHT_SEARCH_TAIL, NIGHT_JOURNAL_ROWS, NIGHT_JOURNALS = 5000, 524288, 1000, 40


# Last night's numbers: each key is an only= value of /activity?kind=overnight and the test of its rows. The page
# counts and filters with this one table, so a number is always the lines its link shows
def _night_file(word):
    return lambda e: e.get("kind") == "import" and e.get("result") == word


def _night_job(test):
    return lambda e: e.get("kind") == "job" and bool(test(e))


NIGHT_ONLY = {
    "files": lambda e: e.get("kind") == "import", "upgraded": _night_file("upgraded"),
    "imported": _night_file("imported"), "downgraded": _night_file("downgraded"),
    "grabbed": lambda e: e.get("kind") == "upgrade search" and str(e.get("result") or "").startswith("grabbed"),
    "failed": _night_job(lambda e: e.get("bad")),
    "setup": _night_job(lambda e: not e.get("bad") and e.get("pill") == "p-warn"),
    "findings": _night_job(lambda e: not e.get("bad") and e.get("pill") == "p-run"),
    "worked": _night_job(lambda e: not e.get("bad") and e.get("pill") == "p-ok"),
    "changes": lambda e: e.get("kind") == "write",
    "applies": lambda e: e.get("kind") == "apply" and not str(e.get("what") or "").startswith("Restore"),
    "restores": lambda e: e.get("kind") == "apply" and str(e.get("what") or "").startswith("Restore"),
    "buttons": lambda e: e.get("kind") == "command"}


def night_only(rows, only):
    """Last night's rows behind one of its numbers; every row for "" """
    return [e for e in rows if NIGHT_ONLY[only](e)] if only in NIGHT_ONLY else rows


# 1.2.9 (F1-4): the upgrade search's state now (the sidebar foot's word), said after a night without a search: "looked
# for nothing" alone read as "nothing left to look for". Now, not then: why it was held in the night isn't kept. Never
# "waiting": quiet hours, a limit and the minutes between two runs all are, and none of them is news
NIGHT_SEARCH_NOW = {"held": "It is held now", "off": "It is off now", "paused": "It is paused now",
                    "stopped": "It is stopped now", "error": "It stands on an error now"}


def night_summary_html(rows, href, only="", reads=None, filtered=False):
    """Last night in four lines above its list (night_lines)"""
    return "<p>" + "".join(f"<span class=ln>{x}.</span>" for x in night_lines(rows, href, only, reads, filtered)) + "</p>"


def night_status_html(rows, reads, end, now):
    """1.2.9 (X1-2): last night in one sentence for Status' green card: Last night's own words, numbers and links. ""
    when it knows of nothing at all (no upgrade report, no search and no job run)"""
    if not rows and reads.get("files_at", "") is None:
        return ""
    files, search, _jobs, _own = night_lines(rows, lambda k: page_url("/activity", kind="overnight", only=k), "", reads)
    failed = sorted({str(e.get("log") or "") for e in night_only(rows, "failed")})
    said = ("<a class=nw href='" + _e(page_url("/activity", kind="overnight", only="failed"))
            + f"'>{plural(len(failed), 'job')} failed</a>") if failed else \
        "No job failed" if any(e.get("kind") == "job" for e in rows) else "No job ran"
    # a search that is off, night after night, is no news: its own tile says it. One that ran all the same is counted
    off = reads.get("search") == "off" and not night_only(rows, "grabbed") and not any(e.get("searched") for e in rows)
    return (f"<a class=nw href='{_e(page_url('/activity', kind='overnight'))}'>Last night</a>"
            f"{' so far' if end >= now else ''}: {files[:1].lower() + files[1:]}. {'' if off else search + '. '}{said}.")


def last_night_status(svc):
    """night_status_html from the service, made again only when a file or a job it reads has changed"""
    def build():
        with svc.lock:
            jobs = {n: dict(j) for n, j in svc.jobs.items()}
        now, ups = svc.clock(), svc.report("upgrades")
        seen = recent_searches(svc.state_dir, NIGHT_SEARCHES, NIGHT_SEARCH_TAIL, since=overnight_window(now)[0])
        rows, start, end = overnight_events([], jobs, recent_upgrades_feed(ups, None, more=True), now, seen)
        reads = night_reads(svc.state_dir, ups, seen, [], [], start, end)
        return night_status_html(rows, dict(reads, search=svc.nav_foot_state().get("sweep")), end, now)
    return svc.page_memo("last_night", build)


def night_lines(rows, href, only="", reads=None, filtered=False):
    """Last night's four lines (files, search, jobs, buttons), each as HTML without its period, counted from the list's
    own rows (after the Library and text filters). href(key) -> the link that shows a number's lines; reads: night_reads,
    with "search", the upgrade search's state now; filtered: a filter is on, so a line with nothing says that nothing
    matches, never that nothing happened"""
    reads = reads or {}
    cut = reads.get("cut") or ()
    lines = {k: len(history_units(night_only(rows, k))) for k in NIGHT_ONLY}

    def a(k, words):
        return f"<a class=nw href='{_e(href(k))}'{' aria-current=true' if k == only else ''}>{_e(words)}</a>"

    def least(k, n, first=True):
        return ("At least " if first else "at least ") if k in cut and n else ""

    def none(what, night):
        return f"No {what} matches the filter" if filtered else night
    n = lines["files"]
    parts = [a(k, f"{lines[k]:,} {k}") for k in ("upgraded", "imported", "downgraded") if lines[k]]
    files = (least("files", n) + a("files", plural(n, "file")) + " came in: " + ", ".join(parts)) if n else \
        none("file", "No file came in")
    if "files_at" in reads and reads.get("files_old") and not n:
        at = reads["files_at"]
        files = f"Files not known yet <span class=mut>(the last upgrade report is from {at:%b} {at.day} {at:%H:%M})</span>"
    elif "files_at" in reads:
        at = reads["files_at"]
        files = (files + f" <span class=mut>(files as of {at:%a %H:%M}, the last upgrade report)</span>") if at else \
            files if n else "Files: no upgrade report yet"
    if reads.get("unread"):
        files += f" <span class=mut>(the last upgrade report couldn't read {_e(', '.join(reads['unread']))})</span>"
    # the searches are one row of the list, which holds their count: only the grabs are rows of their own
    looked = next((_int(e.get("searched")) for e in rows if e.get("searched")), 0)
    known = any(e.get("searched") and e.get("grabs") is not None for e in rows)       # None: the log can't know (A11)
    g = lines["grabbed"]
    grabbed = a("grabbed", f"{g:,}") if g else ""
    if looked:
        search = (f"The search looked for {least('searches', looked, False)}{plural(looked, 'title')}"
                  + (f" and grabbed {least('searches', g, False)}{grabbed}" if g else
                     " and grabbed none" if known and not filtered else ""))
    else:
        search = f"The search grabbed {least('searches', g, False)}{grabbed}" if g else \
            none("search", "The search looked for no title")
        held = NIGHT_SEARCH_NOW.get(str(reads.get("search") or "")) if not g and not filtered else None
        if held:
            search += f". {held} (<a class=nw href='/search#sweep'>Upgrade search →</a>)"
    jobs, named = [], ""
    for k, one, many in (("failed", "failed", "failed"), ("setup", "needs a setting", "need a setting"),
                         ("findings", "found something", "found something")):
        # jobs, not runs: one with several lines (each failed run has its own) says how many its link shows
        logs = sorted({str(e.get("log") or "") for e in night_only(rows, k)})
        c = len(logs)
        if c:
            jobs.append(a(k, f"{c:,} {one if c == 1 else many}"
                          + (f" ({plural(lines[k], 'line')})" if lines[k] != c else "")))
            # 1.2.7 (F16-3): the failed ones by name, so a night with one bad job says which here
            names = [job_label(x)[0] for x in logs[:3] if x in JOB_ORDER] if k == "failed" else []
            if names:
                named = f". Failed: {', '.join(names)}" + (f" and {c - len(names)} more" if c > len(names) else "")
    c = len({str(e.get("log") or "") for e in night_only(rows, "worked")})
    if not jobs and c:
        jobs.append(a("worked", f"{c:,} worked" + (f" ({plural(lines['worked'], 'line')})" if lines["worked"] != c else ""))
                    + ", none failed" * (not filtered))
    said = "Jobs: " + ", ".join(jobs) + _e(named) if jobs else none("job run", "No job ran")
    if lines["changes"]:
        said += ". Done by jobs: " + least("writes", 1, False) + a("changes", plural(lines["changes"], "line"))
    own = [least("writes" if k == "buttons" else "", lines[k], False) + a(k, plural(lines[k], one, many))
           for k, one, many in (("applies", "Apply", "Applies"), ("restores", "Restore", "Restores"),
                                ("buttons", "button pressed", "buttons pressed")) if lines[k]]
    pressed = "Buttons and Applies: " + ", ".join(own) if own else \
        none("button or Apply", "No button pressed and no Apply")
    return files, search, said, pressed


def _call_title(e):
    """kept for callers: the row's HTTP call is in its Details fold now (_call_line), not a hover title"""
    return ""


# an Overnight row's result word as a pill (J13): grabbed blue, searched gray; the release after it as text
HISTORY_PILLS = {"p-run", "p-mut", "p-ok", "p-warn"}


def history_result_html(e):
    """an Activity row's result: its first word as a pill where the row asks for one (e["pill"]), else plain text"""
    r = str(e.get("result") or "")
    if e.get("pill") in HISTORY_PILLS and r and e.get("pill_whole"):
        return f"<span class='pill {e['pill']}'>{_e(r)}</span>"            # "found something": one pill, never split
    if e.get("pill") in HISTORY_PILLS and r:
        word, _, rest = r.partition(" ")
        # a release name breaks after its dots on a phone, never inside a word ("BluR" / "ay")
        return f"<span class='pill {e['pill']}'>{_e(word)}</span>" + (
            " " + str(_e(rest)).replace(".", ".<wbr>") if rest else "")
    return _e(r)


def _call_line(e):
    """an Activity row's HTTP call (PUT /library/collections/…) in a closed Details fold under its words: there for a
    bug report, out of the way on every screen"""
    c = e.get("call")
    words = call_words(e)
    return ("<details class='mut call'><summary>Details</summary>"
            + (f"<p class=cwords>{_e(words)}</p>" if words else "") + f"<code>{_e(c)}</code></details>"
            if c and c not in e.get("what", "") else "")


def call_words(e):
    """a write's call in a plain sentence for its Details fold (J19): "Changed the Leaving Soon collection in Plex";
    '' when the call has no words of its own (write_words gives the raw call back)"""
    meth, _, path = str(e.get("call") or "").partition(" ")
    w = write_words(meth, path) if path else ""
    if not w or w.startswith(meth + " "):
        return ""
    # the most specific known part of the path names it: /library/collections/1/items is the collection
    names = [x.lower() for x in path.split("?")[0].split("/") if x and not re.match(r"^(api|v\d|\d{1,9})\Z", x)]
    noun = next((WRITE_NOUNS[x] for x in reversed(names) if x in WRITE_NOUNS), "")
    if noun and noun not in w and meth in WRITE_VERBS and noun != "command":
        w = f"{WRITE_VERBS[meth]} {noun}"
    lib = str(e.get("lib") or "")
    where = INTEGRATION_EDITORS[lib][0] if lib in INTEGRATION_EDITORS else lib
    return w[:1].upper() + w[1:] + (f" in {where}" if where else "")


def history_what(e, libs):
    """an Activity log entry's words, its title a link to its page where the entry names one"""
    what = str(e.get("what") or "")
    if e.get("log"):
        # 1.1.9 (S5-4): log_shown, the runs that log page has now: an older run is only in the file itself, and said so
        a_ = shown_run_anchor(e.get("run_at"), e.get("log_shown"))
        href_ = _e(page_url("/system/logs", job=e["log"]))
        return (f"{_e(what)} · " + (f"<a href='{href_}#{a_}'>log</a>" if a_ else
                f"<a href='{href_}'>log</a> <span class=mut>(this run is further back: it is in the file "
                f"state/logs/{_e(e['log'])}.log)</span>"))
    if e.get("href") == "/search#searches":                          # a fixed page of this tool, never from a request
        return f"<a href='{e['href']}'>{_e(what)}</a>"
    href = str(e.get("href") or "")
    if e.get("kind") in ("backup", "apply") and (href == "/backups#snapshots" or href.startswith("/backups?show=")):
        # the Apply's (or backup's) own group on Undo an apply: its Compare and Restore… are there
        tip = f" title='{_e(e['name'])}'" if e.get("name") else ""
        link = ("Its backup and Restore…" if e.get("kind") == "apply" else "Restore… on Undo an apply")
        return f"<span{tip}>{_e(what)}</span> · <a href='{_e(href)}'>{link}</a>"
    if e.get("kind") == "config" and href == "/settings?tab=general#config-backups":
        tip = f" title='{_e(e['name'])}'" if e.get("name") else ""
        return f"<span{tip}>{_e(what)}</span> · <a href='{href}'>Config backups</a>"
    item, lib = e.get("item"), e.get("lib")
    if not (isinstance(item, int) and not isinstance(item, bool) and item > 0 and lib in (libs or {})):
        return _e(what)
    head, sep, rest = what.partition(": ")
    label = e.get("title") or (rest if sep else what)
    if e["kind"] == "webhook":
        return _e(what) + " · " + title_link("title page", lib, item, libs)
    if sep and head == lib:
        return _e(head + ":") + "&nbsp;" + title_link(label, lib, item, libs)   # "library: title" never splits
    return title_link(what, lib, item, libs)


def proto_pill(p):
    """Usenet / Torrent as a colored label (anything else as plain text)"""
    p = str(p or "")
    if p.lower() in ("usenet", "torrent"):
        return f"<span class='pill p-{p.lower()}'>{p.capitalize()}</span>"
    return f"<span class=mut>{_e(p)}</span>" if p else ""


def quality_pill(q):
    """a release's quality as a label colored by source, as the arr apps: Blu-ray green, WEB blue, HDTV amber,
    Remux purple"""
    q = str(q or "")
    if not q:
        return ""
    low = q.lower()
    cls = ("q-remux" if "remux" in low else "q-bluray" if "bluray" in low or "blu-ray" in low else
           "q-web" if "web" in low else "q-hdtv" if "hdtv" in low else "p-mut")
    return f"<span class='pill {cls}'>{_e(q)}</span>"


def score_pill(n):
    """a custom-format score as an outline label: plain above 0, red-edged below (a negative score is the one worth a
    look), gray at 0. Review 8 (5): no plus sign: a plus means a change on the other pages ("3,360 (+1,400)"); a
    score keeps its minus"""
    if not isinstance(n, (int, float)) or isinstance(n, bool):
        return ""
    n = int(n)
    return f"<span class='pill lab {'sneg' if n < 0 else 'spos'}'>{n:,d}</span>" if n else \
        "<span class='pill p-mut'>0</span>"


def format_pill(name):
    """a custom format's name as a label. r7-checks-fix: a name that ends in its group list ("x265 Tier 5 (TAoE, NAN0,
    SQS, Vialle)") keeps only the name before it in the pill; the list follows as plain text, which wraps on a phone
    where a pill can't (the same split as Queue's state pill)"""
    head, br, paren = str(name).partition(" (")
    return f"<span class='pill lab'>{_e(head)}</span>" + (f" <span class=mut>({_e(paren)}</span>" if br and head else "")


# Interactive Search's view links (GET /act/wait?t=…&sort=seeders&hide=noseeds): each a fixed allow-list, nothing
# else from the query is used
RELEASE_SORTS = ("seeders",)
RELEASE_HIDES = ("noseeds",)
RELEASE_FEW_SEEDS = 2          # 1 or 2 seeders: a milder "few seeds" note


def release_view(q):
    """the Interactive Search view a query asks for: {"sort": "seeders" or "", "hide": "noseeds" or ""}; anything
    off the allow-lists is ignored"""
    q = q or {}

    def one(k, allowed):
        v = q.get(k)
        v = v[0] if isinstance(v, list) and v else v
        return v if isinstance(v, str) and v in allowed else ""
    return {"sort": one("sort", RELEASE_SORTS), "hide": one("hide", RELEASE_HIDES)}


def _peer_n(v):
    """a seeders or leechers count as arrtool reads it: an int (0 is a real zero), else None (unknown)"""
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None


def release_seeds(r):
    """how likely a release is to download, from its peer counts: "usenet" (no peers to count), "unknown" (a torrent
    whose indexer did not report seeders), "none" (a torrent with 0 seeders), "few" (1 or 2) or "ok". Only "none"
    and "few" are ever marked"""
    if str(r.get("protocol") or "").lower() != "torrent":
        return "usenet"
    n = _peer_n(r.get("seeders"))
    if n is None:
        return "unknown"
    return "none" if n == 0 else "few" if n <= RELEASE_FEW_SEEDS else "ok"


def release_no_seeds_words(r):
    """the sentence a release with no seeders carries (its badge's title, its row's note), by what is known of its
    leechers"""
    lee = _peer_n(r.get("leechers"))
    if lee is None:
        return "No seeders reported (leechers unknown): it will likely stall in your download client."
    if lee == 0:
        return "No seeders and no leechers reported: it will likely never download."
    return (f"No seeders reported, {plural(lee, 'leecher')}: it will likely stall in your download client until a "
            "seeder comes back.")


def release_peers_cell(r):
    """a release's peers cell: "seeders / leechers" with the words in its title; "?" for a torrent whose indexer did
    not report seeders, a dash for Usenet; a "no seeds" badge (with its sentence) or a "few seeds" note"""
    kind = release_seeds(r)
    if kind == "usenet":
        return "<span class=mut title='Usenet: no seeders or leechers to count'>–</span>"
    if kind == "unknown":
        return "<span class=mut title='The indexer did not report seeders'>?</span>"
    n, lee = r["seeders"], _peer_n(r.get("leechers"))
    words = plural(n, "seeder") + (f", {plural(lee, 'leecher')}" if lee is not None else ". Leechers not reported")
    cell = f"<span title='{_e(words)}'>{n}" + (f" / {lee}" if lee is not None else "") + "</span>"
    if kind == "none":
        cell += f" <span class='pill p-warn nseed' title='{_e(release_no_seeds_words(r))}'>no seeds</span>"
    elif kind == "few":
        cell += (f"<div class=mut title='Only {_e(plural(n, 'seeder'))}: it may download slowly or stall'>few seeds"
                 "</div>")
    return cell


def release_view_links(rows, view, href):
    """Interactive Search's order and filter links: plain GET links (href(sort, hide) -> the URL), never a reorder or
    a hidden row unless the owner picks one"""
    dead = sum(1 for r in rows if release_seeds(r) == "none")
    order = quick_filters([("Best first", href("", view["hide"]), ""),
                           ("Most seeders first", href("seeders", view["hide"]), "seeders")], view["sort"])
    show = quick_filters([(f"All {len(rows)}", href(view["sort"], ""), ""),
                          (f"Hide no seeds ({dead})", href(view["sort"], "noseeds"), "noseeds")], view["hide"])
    return (f"<div class=rlv><span class=mut>Order</span>{order}<span class=mut>Show</span>{show}</div>"
            if rows else "")


def release_sort(rows, view):
    """the rows the view shows, in its order: the arr's own (best first) unless "Most seeders first" is picked
    (known counts first, most first; Usenet and unreported keep the arr's order after them); "Hide no seeds" drops
    only torrents with 0 seeders"""
    if view.get("hide") == "noseeds":
        rows = [r for r in rows if release_seeds(r) != "none"]
    if view.get("sort") == "seeders":
        rows = sorted(rows, key=lambda r: (release_seeds(r) in ("usenet", "unknown"),
                                           -(_peer_n(r.get("seeders")) or 0)))
    return rows


def render_releases(res, f, back, tok=None, view=None):
    """an Interactive Search's results (POST /act do=releases): the arr's own list, best first, a Grab on each. The
    columns are the arr apps' own: Source, Age, Title, Indexer, Size, Peers, Language, Quality, CF score, actions;
    rejections fold behind a red "!", and Explain opens the release name on the Explain page. A torrent with no
    seeders is marked (a "no seeds" badge, a dimmed row, a note) and its Grab anyway… goes through a confirm page.
    tok: the result's /act/wait token, for the order and filter links (none without it); view: release_view's"""
    rows = [r for r in res.get("releases") or [] if isinstance(r, dict)]
    view = view if isinstance(view, dict) else release_view({})
    title = f.get("title") or f"#{f.get('item')}"
    lib = f.get("instance", "")
    ep = str(res.get("episode") or "") if f.get("do") == "episode-releases" else ""
    head = (f"<p><b>{_e(ep or title)}</b>{' season ' + _e(f['season']) if f.get('season') and not ep else ''} · "
            f"{_e(lib)} · "
            f"{plural(_int(res.get('total')), 'release')} from your indexers"
            f"{', the best ' + str(len(rows)) + ' shown' if _int(res.get('total')) > len(rows) else ''}.</p>"
            + help_list(["For a dub, pick one whose languages show the original language.",
                         Html("If Radarr/Sonarr later says <i>not an upgrade</i>, finish it in Radarr/Sonarr's Activity → Queue "
                              "(Manual Import).")],
                        lead="Grab sends the release to your download client, as Interactive Search in Radarr/Sonarr does.")
            + f"<p><a class=btn href='{_e(back)}'>← Back</a></p>")
    cur = res.get("current") if isinstance(res.get("current"), dict) else None
    mine = _score_int(cur.get("score")) if cur else None
    if cur:
        # what a result has to beat: the file on disk, as the rows show a release
        what = " ".join(x for x in (str(cur.get("group") or ""), str(cur.get("codec") or "")) if x) or \
            str(cur.get("quality") or "") or "the file you have"
        head += (f"<p class=pans>Your file now: <b>{_e(what)}</b>, score "
                 f"<b>{_e(f'{mine:,}' if mine is not None else 'unknown')}</b>"
                 + (". Rows scoring lower than it are tinted." if mine is not None and rows else ".") + "</p>")
    if not rows:
        # Why no upgrade? for exactly this title: its own page's panel (the library and id are known), else Why not
        # by name; no link when the form named neither
        item = str(f.get("item") or "")
        why = (title_href(lib, item) + "&why=1#whynot" if lib and re.match(r"^[1-9]\d{0,8}\Z", item) else
               page_url("/why-not", title=str(f["title"])[:200], season=f.get("season") or None)
               if str(f.get("title") or "").strip() else "")
        return page("Interactive Search", f"<section>{head}</section><section class=empty><h2>Nothing found</h2>"
                                          "<p>No indexer returned a release for this title.</p><p>Next: check that "
                                          "your indexers answer on <a href='/indexers'>Indexers</a>"
                                          + (f", or see <a href='{_e(why)}'>Why no upgrade?</a> for what the upgrade "
                                             "search found and when it tries again" if why else "") + ".</p></section>")
    links = (release_view_links(rows, view, lambda so, hi: page_url(ACT_WAIT_PATH, t=tok, sort=so, hide=hi))
             if tok and ACT_WAIT_RX.match(str(tok)) else "")
    shown = release_sort(rows, view)
    hidden = len(rows) - len(shown)
    out = [f"<section>{head}</section><section>{links}"
           + (f"<p class=mut>{plural(hidden, 'torrent')} with no seeders hidden.</p>" if hidden and shown else "")
           + ("<p>Every release here is a torrent with no seeders. Show all to see them.</p>" if not shown else "")
           + "<table><tr><th>source</th><th class=num>age</th><th>title</th>"
           "<th>indexer</th><th class=num>size</th><th class=num title='seeders / leechers'>peers</th>"
           "<th>language</th><th>quality</th>"
           "<th class=num title='The score your profile gives this release'>score</th>"
           "<th class=act><span class=sr>Actions</span></th></tr>"]
    for r in shown:
        size = f"{r['size'] / 1e9:.1f}\u00a0GB" if isinstance(r.get("size"), (int, float)) else ""
        age = f"{r['age']}\u00a0d" if isinstance(r.get("age"), int) else ""
        fm = ", ".join(_strs(r.get("formats")))
        why = _strs(r.get("rejections"))
        dead = release_seeds(r) == "none"
        peers = release_peers_cell(r)
        rel = str(r.get("title") or "")
        # no seeders: still grabbable (the count can be stale), but a plain Grab anyway… with a confirm that says so
        grab = act_form({"do": "grab", "instance": lib, "item": f.get("item"), "season": f.get("season"),
                         "title": title, "guid": r.get("guid"), "indexer": str(r.get("indexerId")),
                         "release": rel[:300], "seeds": "0" if dead else "",
                         "label": "Grab anyway…" if dead else "Grab anyway" if r.get("rejected") else "Grab"}, back,
                        "" if r.get("rejected") or dead else "pri") \
            if r.get("guid") and isinstance(r.get("indexerId"), int) else ""
        explain = (f"<a href='{_e(page_url('/explain', title=rel[:300], instance=lib))}' "
                   f"{icon_btn_html('Explain', 'explain', 'how this release name scores')}</a>") if rel else ""
        rej = (f"<details class=pop><summary title='Rejected' aria-label='Rejected: {plural(len(why), 'reason')}'>!</summary>"
               "<div><b>Rejected</b><ul>" + "".join(f"<li>{_e(x)}</li>" for x in why) + "</ul></div></details>"
               if why else "")
        low = mine is not None and _score_int(r.get("score")) is not None and r["score"] < mine
        cls = " ".join(c for c, on in (("rlow", low), ("rdead", dead)) if on)
        tr = "<tr>" if not cls else f"<tr class={cls}>" if " " not in cls else f"<tr class='{cls}'>"
        note = f"<div class=nseedw>{_e(release_no_seeds_words(r))}</div>" if dead else ""
        out.append(f"{tr}"
                   f"<td>{proto_pill(r.get('protocol'))}</td><td class=num>{age}</td>"
                   f"<td><span class=t>{_e(rel)}</span> {rej}{'<div class=mut>' + _e(fm) + '</div>' if fm else ''}"
                   f"{note}</td>"
                   f"<td>{_e(r.get('indexer'))}</td><td class=num>{size}</td><td class=num>{peers}</td>"
                   f"<td>{_e(', '.join(_strs(r.get('languages'))))}</td><td>{quality_pill(r.get('quality'))}</td>"
                   f"<td class=num>{score_pill(r.get('score'))}"
                   + ("<div class=mut>below yours</div>" if low else "") +
                   f"</td><td class=act>{grab}{explain}</td></tr>")
    out.append("</table></section>")
    return page("Interactive Search", "".join(out))


# what undo means for a page button's write, by the call it made: (method or "", resource rule, words). The rule is a
# regex on the call's resource path (after /api/vN/, no query string: "moviefile/editor", "queue/grab/7"); the first
# rule that matches wins, so a longer resource (moviefile) comes before a shorter one (movie). A journal lists each
# sentence once
_UNDO_MONITOR = "A monitor change: set it back with Monitor… or Unmonitor… on the title's page."
_UNDO_TITLE = "A title's settings were changed in Radarr/Sonarr: set them back on the title's page, or in Radarr/Sonarr."
ACTION_UNDO_WORDS = (
    ("POST", r"indexer/test(?:all)?\Z", "A test of the indexers needs no undo: it changed no file and no setting."),
    ("", r"indexer(?:/|\Z)", "An indexer was changed (turned off or on): change it back in Prowlarr, or on Indexers."),
    ("POST", r"command(?:/|\Z)", "Searches and refreshes need no undo: they only asked Radarr/Sonarr to look."),
    ("POST", r"release(?:/|\Z)", "A grab: if you didn't want it, remove it from Radarr/Sonarr's queue."),
    ("POST", r"queue/grab(?:/|\Z)", "A held download was let through to the client: if you didn't want it, remove it "
                                    "from Radarr/Sonarr's queue."),
    ("DELETE", r"queue(?:/|\Z)", "A download removed from the queue stays removed: search for it again if you want "
                                 "it."),
    ("POST", r"history/failed(?:/|\Z)", "Marked as failed: the release is on Radarr/Sonarr's blocklist. Remove it there "
                                        "(Activity → Blocklist) to let it be grabbed again."),
    ("DELETE", r"blocklist(?:/|\Z)", "A release taken off Radarr/Sonarr's blocklist: Radarr/Sonarr may grab it again. Mark it "
                                     "failed again if you don't want it."),
    ("", r"(?:importlistexclusion|exclusions?)(?:/|\Z)", "An import exclusion: remove it in Radarr/Sonarr (Settings → Import "
                                                        "Lists → Exclusions)."),
    ("DELETE", r"(?:movie|episode)file(?:/|\Z)", "A deleted file can't be put back: search for the title again."),
    ("", r"(?:movie|episode)file(?:/|\Z)", "A file's details (its quality or language) were changed: set them back "
                                           "in Radarr/Sonarr (the title's Files)."),
    ("DELETE", r"(?:movie|series)(?:/|\Z)", "A title removed from Radarr/Sonarr: add it again (and search, if its files were "
                                            "deleted with it: those can't be put back)."),
    ("PUT", r"(?:movie|series|episode)(?:/|\Z)", None),         # a monitor change or another setting: the row says
    ("", r"torrents(?:/|\Z)", "A torrent change: change it back in the torrent client."),
    ("", r"downloadclient(?:/|\Z)", "A download client setting: change it back in Radarr/Sonarr (Settings → Download "
                                    "Clients)."),
)
UNDO_JOURNAL_WORDS = {
    "queue": "None: a download removed from the queue stays removed. Search for the title again if you want it.",
    "queue-clean": "None: a download removed from the queue stays removed. Search for the title again if you want it.",
    "import-as": "None by button: the file is in the library now. If it was the wrong one, delete it in Radarr/Sonarr and "
                 "search again. A file it replaced is in the app's Recycle Bin, if it has one.",
    "cross-seed": "Nothing to undo: it only asked cross-seed to look for matches.",
    # live review core-19: an upgrade search run's journal holds searches and grabs only
    "sweep": "None for the searches: a search can't be taken back. While a download it started is still in the queue, "
             "Undo → Undo this search run… takes it out (Remove… on Queue does one at a time).",
    "search-undo": "None: a download removed from the queue stays removed. Search for the title again if you want it.",
}
API_PREFIX_RX = re.compile(r"^/?(?:api/(?:v\d{1,2}/)?)?")


def undo_resource(path):
    """a write's resource path, for ACTION_UNDO_WORDS: "/api/v3/moviefile/editor?x=1" -> "moviefile/editor" """
    p = str(path or "").split("?", 1)[0].split("#", 1)[0].strip().lower()
    return API_PREFIX_RX.sub("", p, count=1).strip("/")


def action_undo_words(meth, path, what=""):
    """one write's undo in words, by its method and resource; what: the row's own words (a PUT to a title is a
    monitor change only when they say so). "" when no rule knows the call"""
    res = undo_resource(path)
    for mm, rule, words in ACTION_UNDO_WORDS:
        if (not mm or mm == meth) and re.match(rule, res):
            if words is None:
                return _UNDO_MONITOR if re.search(r"monitor", str(what or ""), re.I) else _UNDO_TITLE
            return words
    return ""


def journal_undo_words(name, rows=None):
    """a journal with no Undo button or command: what undo means for what it did, in words ("turn it back on in
    Prowlarr"), never "no undo" alone. rows: its Activity entries (jcall: "METHOD path", what: the row's words)"""
    m = re.match(r"^([a-z0-9-]+?)-\d{8}(?:-\d{6})?\.jsonl\Z", str(name or ""))
    kind = m.group(1) if m else ""
    if kind in UNDO_JOURNAL_WORDS:
        return UNDO_JOURNAL_WORDS[kind]
    if kind.endswith("-undo"):
        return "This was an undo itself: to go back, run the original again."
    said = []
    for e in rows or []:
        meth, _, path = str(e.get("jcall") or "").partition(" ")
        if meth == "GET" or not path:
            continue
        w = action_undo_words(meth, path, e.get("what")) or "Change it back by hand in the app it changed."
        if w not in said:
            said.append(w)
    if said:
        return " ".join(said[:4]) + (" (and more: see the rows above)" if len(said) > 4 else "")
    return "No undo button: change it back by hand in the app it changed (the rows above say what was done)."


# the Activity log's text filter looks in these fields of an entry
HISTORY_Q_FIELDS = ("what", "kind", "result", "lib", "title")


def render_history(events, kind="", pg=1, files=None, cmd=None, now=None, sort=None, d=None, libs=None,
                   overnight=None, q="", lib="", decisions=None, only="", reads=None):
    """/activity: everything this tool did, newest first, one table with quick type filters, sortable columns
    (?sort=when|type&dir=) and pages (as the arr apps' History). The journals and their undo commands fold below.
    overnight: (entries, start, end) from overnight_events, for the Overnight filter. q: only entries holding this
    text (HISTORY_Q_FIELDS); lib: only one library's entries. Every link page_url builds here keeps both.
    decisions: the decisions ledger's newest lines (decisions_recent), shown under the full list. only: one of
    NIGHT_ONLY, the Last night lines behind one of its numbers; reads: night_reads, what those numbers rest on"""
    q, lib = filter_q(q), filter_lib(lib, libs or {})
    with url_keep(("/activity",), q=q, lib=lib):
        return _render_history(events, kind, pg, files, cmd, now, sort, d, libs, overnight, q, lib, decisions, only, reads)


def _render_history(events, kind, pg, files, cmd, now, sort, d, libs, overnight, q, lib, decisions=None, only="",
                    reads=None):
    every = events                        # before any filter: a journal's undo words read all its rows
    kind = kind if kind in dict(HISTORY_KINDS) else ""
    sort = sort if sort in ("when", "type") else None
    d = d if d in ("asc", "desc") else ("desc" if sort in (None, "when") else "asc")
    night, n_start, n_end = overnight or ([], None, None)
    only = only if kind == "overnight" and isinstance(only, str) and only in NIGHT_ONLY else ""
    if kind in HISTORY_NO_LIB_KINDS:
        lib = ""                          # no Library filter on a list whose entries name none

    def of_lib(e):
        return not lib or e.get("lib") == lib or lib in (e.get("libs") or ())
    if q or lib:
        events = [e for e in row_filter(events, q, HISTORY_Q_FIELDS) if of_lib(e)]
        night = [e for e in row_filter(night, q, HISTORY_Q_FIELDS) if of_lib(e)]
        # the journals (and the Undo pill's count) by their name, in file and in words: a search finds them too
        files = row_filter(files or (), q, ("journal", lambda f: journal_words(str(f.get("journal") or ""))))
    def can_undo(f):
        # a run with its button, or its command when it has no button; not one that has nothing left to put back
        # (a Leaving Soon run that wrote only the collection says so in words instead of a button)
        btn = undo_button(f["journal"], path=f.get("path"))
        return btn.startswith("<form") or (not btn and bool(journal_undo(f["journal"], f["path"])))
    undoable = [f for f in files or () if can_undo(f)]
    # every Apply whose backup Restore… can put back (Changes → Undo an apply), newest first
    restorable = [e for e in events if e.get("kind") == "apply" and e.get("restorable")]
    if kind == "undo":                   # every run that can be undone, each with its button or command
        files = undoable
    rows = night_only(night, only) if kind == "overnight" else [] if kind == "undo" else \
        [e for e in events if not kind or e["kind"] == kind]
    if sort == "type":
        rows = sorted(rows, key=lambda e: e["kind"], reverse=d == "desc")      # stable: newest first within a type
    elif d == "asc":
        rows = list(reversed(rows))
    # C1 (1.0.8): one run's writes are one line with their count, folded; pages count those lines
    units = history_units(rows)
    pages = max(1, -(-len(units) // HISTORY_PAGE))
    pg = min(max(1, pg), pages)
    shown = units[(pg - 1) * HISTORY_PAGE:pg * HISTORY_PAGE]

    def n_of(k):
        # the lines the table lists (a run's writes are one line), so a tab's number is the rows under it
        if k == "undo":
            return len(undoable) + len(restorable)
        return len(history_units(events if not k else night if k == "overnight" else
                                 [e for e in events if e["kind"] == k]))
    # E36: a kind with nothing in it isn't a tab of its own (All entries and the open one always are): the empty
    # ones are one quiet line of links under the tabs
    empty = [(k, lbl) for k, lbl in HISTORY_KINDS if k and k != kind and not n_of(k)]
    out = ["<div class='qf kinds' aria-label='Activity kinds'>" + "".join(
        f"<a href='{_e(page_url('/activity', kind=k))}'{' aria-current=page' if k == kind else ''}>{_e(lbl)}"
        f"<span class=sr> </span><span class=c>{n_of(k)}</span></a>"
        for k, lbl in HISTORY_KINDS if (k, lbl) not in empty) + "</div>"
           + ("<p class='mut kzero'>Empty so far: " + ", ".join(
               f"<a href='{_e(page_url('/activity', kind=k))}'>{_e(lbl)}</a>" for k, lbl in empty) + ".</p>"
              if empty else "")
           # review 4 (A3): each number counts lines, and Last night holds more kinds of line than All entries
           + ("<p class='mut kunit'>Each number counts lines in the list. Last night also lists job runs, searches "
              "and imports.</p>" if kind != "overnight" and n_of("overnight") > n_of("") else "")]
    if n_of(kind) or q or lib or (kind == "undo" and files):
        # A13: no filter on a tab with nothing to filter
        out.append(filter_bar("/activity", {"q": q, "lib": lib}, None if kind in HISTORY_NO_LIB_KINDS else
                              [n for n in (libs or {}) if FIX_LIB_RX.match(str(n))],
                              keep=dict({"kind": kind, "only": only}, **({"sort": sort, "dir": d} if sort else {})),
                              placeholder="filter by what, type or result"))
    if kind == "overnight" and n_start:
        z = zone_name()
        # 1.0.10 (36): the window, what it holds and how it differs from All entries: a line each
        # 1.2.0: folded under the night in four lines, each number a link to its lines
        lead_in = (night_summary_html(
            night, lambda k: page_url("/activity", kind=kind, only=k, **({"sort": sort, "dir": d} if sort else {})),
            only, reads, bool(q or lib))
                   + (f"<p>Only the lines behind one number. <a href='{_e(page_url('/activity', kind=kind))}'>Show all of "
                      "last night</a></p>" if only and rows else "")
                   + f"<details class=hmore><summary>From {n_start:%a %H:%M} to {n_end:%a %H:%M}"
                   f"{(' ' + _e(z)) if z else ''}: what this list holds</summary><p class=mut><span class=ln>This tool's own entries, plus each job's runs, "
                   "what the upgrade search searched and grabbed, and the imports the upgrade report saw.</span>"
                   "<span class=ln>A job's runs that worked are one row each night. All entries holds these rows "
                   "too, and the runs that failed at other hours.</span></p></details>")
        # 1.3.0 (X1-5): the answer first, then the tabs and the filter
        out.insert(0, "<section id=night><h2>Last night</h2>" + lead_in + "</section>")
        out.append(zone_note("These hours"))
    if kind == "write":
        out.append("<p class=mut>Changes the jobs made by themselves, such as labels, Leaving Soon and date fixes.</p>")
    if lib and kind not in HISTORY_NO_LIB_KINDS:
        out.append(f"<p class=mut>Only entries about {_e(lib)}: Applies and backups that hold it, its page buttons "
                   "and changes. Job runs and config saves aren't about one library, so they're left out.</p>")
    keep = dict({"sort": sort, "dir": d} if sort else {}, only=only)

    def href(k, nd):
        return page_url("/activity", kind=kind, only=only, sort=k, dir=nd)
    runs_at = len(out)                    # C2 (1.0.8): the runs and their undo go here, at the top
    runs_listed = {f["journal"] for f in files or ()} if kind in HISTORY_RUN_KINDS else set()
    if kind == "undo":
        out.append("<p class=allundo><a href='/undo'>Every undo in one list → All undos</a> <span class=mut>(Applies, runs, "
                   "the Apps fix buttons, torrent and quarantine changes and config saves, newest first)</span></p>")
        out.append("<p class=mut>Every run this tool can put back: a button where the page has one, else the "
                   "command (a dry run first). An apply is rolled back with Restore… on <a class=nw href='/backups'>Changes → "
                   "Undo an apply</a>.</p>")
        if restorable:
            out.append("<section><h2>Applies</h2><table><tr><th>when</th><th>what</th><th>undo</th></tr>" + "".join(
                f"<tr><td>{when_text(e['at'], now, zone=True)}</td><td>{_e(e['what'])}</td><td><a class=btn "
                f"href='{_e(e['href'])}'>Restore… on Undo an apply</a></td></tr>" for e in restorable) + "</table>"
                "</section>")
        if not undoable and not restorable:
            out.append("<section class=empty><h2>Nothing to undo</h2><p>No Apply with a backup and no run that can "
                       "be put back.</p></section>")
    elif not shown and (q or lib or only):
        none = nothing_matches(q, page_url("/activity", kind=kind, q="", lib=""), f" in {lib}" if lib and q else "")
        out.append(none)
    elif not shown:
        h2, words = HISTORY_EMPTY.get(kind, HISTORY_EMPTY[""])
        out.append(f"<section class=empty><h2>{_e(h2)}</h2><p>{words if isinstance(words, Html) else _e(words)}</p>"
                   "</section>")
    else:
        out.append("<section class=hist><table><tr>" + sort_th("when", "when", sort or "when", d, href)
                   + sort_th("type", "type", sort, d, href) + "<th>what</th><th>result</th></tr>"
                   + "".join(history_unit_html(u, now, libs, runs_listed) for u in shown) + "</table>")
        out.append(pager(lambda n: page_url("/activity", kind=kind, page=n, **keep), pg, pages))
        out.append("</section>")
    # J8: the runs and their undo only where they belong (All entries, Written by jobs, Undo); on Undo a table of its
    # own, elsewhere a fold at the top of the page (C2, 1.0.8: above the rows, the newest few, the rest folded)
    if files and kind in HISTORY_RUN_KINDS:
        by_journal = collections.defaultdict(list)          # each journal's rows (what its buttons did), for its undo words
        for e in every:
            if e.get("journal"):
                by_journal[e["journal"]].append(e)
        # open whenever a journal here has its own Undo… button: the buttons are the point of the fold
        any_btn = any(undo_button(f["journal"], path=f["path"]).startswith("<form") for f in files)
        th = "<table class=jtab><tr><th>Run</th><th>Changes</th><th>Undo</th></tr>"
        runs = [f"<section><h2>{_e(HISTORY_RUNS_TITLE)}</h2>{th}" if kind == "undo" else
                # review3 C19: the fold is its card's heading (section.fold), as on every other page, not above it
                f"<section class='fold jruns' id=runs><details{' open' if any_btn else ''}><summary><h2>"
                f"{_e(HISTORY_RUNS_ALL)} <span class=mut>({len(files)})</span></h2></summary>{th}"]
        for i, f in enumerate(files):
            if i == HISTORY_RUNS_SHOWN and kind != "undo":
                runs.append(f"</table><details class=hmore><summary>Older runs ({len(files) - i})</summary>{th}")
            warn = f" <span class=bad>{'at least ' * bool(f.get('more'))}{f['unknown']} without a result</span>" if f["unknown"] > 0 else ""
            undo = journal_undo(f["journal"], f["path"])
            btn = undo_button(f["journal"], back="/activity", path=f["path"])
            show = undo_cmd(cmd(undo), "a dry run. Add --apply to do it", HISTORY_CMD_FOLD) if undo else ""
            if btn:
                cell = btn + (show if btn.startswith("<form") else "")
            elif undo:
                # live re-check system-14: plain words, as a row with no undo says "No undo: …"
                cell = ("<span class=mut>No undo from the page: copy the command below, a dry run first (or roll an "
                        "apply back with Restore… on <a class=nw href='/backups'>Changes → Undo an apply</a>).</span>"
                        + show)
            else:
                cell = f"<span class=mut>{_e(journal_undo_words(f['journal'], by_journal.get(f['journal'])))}</span>"
            runs.append(f"<tr id={run_row_id(f['journal'])}><td>{journal_html(f['journal'])}{warn}</td>"
                        f"<td>{'at least ' * bool(f.get('more'))}{f.get('writes', f['rows'])}</td><td>{cell}</td></tr>")
        runs.append("</table>" + ("</details>" if len(files) > HISTORY_RUNS_SHOWN and kind != "undo" else "")
                    + ("</section>" if kind == "undo" else "</details></section>"))
        if kind == "undo":
            out.append("".join(runs))
        else:
            out.insert(runs_at, "".join(runs))
    if decisions and not kind and not q and not lib:
        out.append(render_decisions_log(decisions, now))
    return page("Activity log", "".join(out))


FIND_NONE_WORDS = {"Queue": "it's not in the queue", UPGRADE_FIND_LABEL: "not replaced with worse or going back and forth", "Upgrades": "not replaced with worse",
                   "Mis-scored files": "not mis-scored", "Mismatches": "not mis-scored", "To fix": "nothing on To fix"}


def find_none_words(q, none, some, read=True, known=True):
    """Find's line for the pages with nothing about the title, as a sentence: "Nothing about Dune needs you: it's not
    in the queue, not looping and not mis-scored." (some: other pages did find it). read False: no library audit has
    read the libraries yet, so "nothing needs you" can't be said (R20-17): it says so, with the audit's Run now. known False: no title matched, so
    it says the last audit doesn't hold it (a title with no file yet, or a name typed another way)"""
    if not read and not some:
        return (f"Optimizearr hasn't read your libraries yet, so it can't tell whether <b>{_e(q)}</b> needs you. "
                f"<a href='{_e(page_url('/system/tasks'))}#job-audit'>Run the library audit →</a>")
    ws = [FIND_NONE_WORDS.get(x, f"not on {x}") for x in none]
    if not some and ws and not ws[0].startswith("it's"):
        ws[0] = "it's " + ws[0]
    said = ws[0] if len(ws) == 1 else ", ".join(ws[:-1]) + " and " + ws[-1]
    if some:
        return _e(said[:1].upper() + said[1:] + ".")
    if not known:
        return (f"<b>{_e(q)}</b> isn't in the last library audit, which lists the titles that have a file. "
                f"{_e(said[:1].upper() + said[1:])}.")
    return f"Nothing about <b>{_e(q)}</b> needs you: {_e(said)}."


def render_find_pages(rows):
    """Find: the pages and settings that match, above the titles (APPS-4). rows: [(name, href)]"""
    if not rows:
        return ""
    return ("<section class=findpages><h2>Pages and settings</h2><ul class=alist>" + "".join(
        f"<li><a href='{_e(u)}'>{_e(t)} →</a></li>" for t, u in rows) + "</ul></section>")


def render_find(q, fix_items, counts, libs=None, titles=None, others=None, audit_at=None, pages_=(), unread=False):
    """/find: one title across the reports. counts: {page: (label, href, n)} from the pages' own filters; titles:
    (hits, total) from every library the audit read; others: titles the audit doesn't hold that the queue, upgrades,
    To fix, Storage or Wanted name (Service.find_other_titles); pages_: the pages and settings that match (jump_match)"""
    q = (q or "").strip()[:FIND_Q_MAX]
    out = [render_find_pages(pages_)]
    if not q:
        # 1.1.10: a box of its own, full width: the phone's More sheet opens this page, and the header's box is narrow
        return page("Find", "<section class=empty><h2>Find a page or title</h2><form class=findbig method=get action='/find' "
                            "role=search><input type=search name=q maxlength=300 required autofocus aria-label='A page, a "
                            "setting, a movie or a series'> <button class=pri>Find</button></form>"
                            "<p>Type a page, a setting, a movie or a series. "
                            "It looks through every library (the last audit's file list), To fix, the queue, "
                            "upgrades, Wanted and mismatches, and offers Why not. Paste a release name to have it "
                            "explained, or a title's address from Radarr or Sonarr.</p></section>")
    if titles is not None:
        out.append(render_find_titles(q, *titles, audit_at=audit_at, others=bool(others), unread=unread))
    if others:
        out.append(render_find_others(others, libs))
    # every query word somewhere in the row: its title, details or library ("dune pixel" finds Dune grabbed from
    # PixelForge)
    hits = [i for i in fix_items if not i["ignored"] and find_match(q, " ".join(
        str(x or "") for x in (i["what"], i["detail"], i["library"]))) is not None]
    # Why not by the name typed only when no title matched: a matched title has its own Why not link
    if not (titles and titles[0]):
        shown = q if q != q.lower() else " ".join(w[:1].upper() + w[1:] for w in q.split(" "))
        # 1.1.10: words that name a page ("stop everything") aren't called a title first
        head = "Looking for a title?" if pages_ and not others else "Why not"
        out.append(f"<section><h2>{head}</h2><p><a href='/why-not?title={urllib.parse.quote(q)}'>Why hasn't "
                   f"<b>{_e(shown)}</b> been upgraded or fetched? →</a></p></section>")
    # only the pages that have it; the ones with nothing (To fix too, when it has nothing) are one line
    found = [(lbl, href, n) for lbl, href, n in counts if n]
    none = [lbl for lbl, _, n in counts if not n] + ([] if hits else ["To fix"])
    if found:
        out.append("<section><h2>On other pages</h2>" + labeled_rows(
            [[("Page", _e(lbl), ""), ("Matches", plural(n, 'match', 'matches'), ""),
              ("Open", f"<a href='{_e(href)}'>Open →</a>", "act")] for lbl, href, n in found]) + "</section>")
    if none:
        # read: an audit has written its file list (find_titles answers ([], 0) without one, so titles can't tell)
        read = bool(audit_at or (titles and titles[0])) and not unread
        out.append(f"<p class=mut>{find_none_words(q, none, bool(found or hits), read=read, known=bool(others or (titles and titles[0])))}</p>")

    def why(i):
        # the hit came from the row's detail (a file name, a release group), not its title: say so
        if find_match(q, i["what"]) is not None:
            return ""
        hit = find_match(q, i["detail"])
        return f" · <span class=mut>matched “{_e(hit[:60])}” in its details</span>" if hit else ""
    if hits:
        out.append(f"<section><h2>To fix <span class=mut>({len(hits)})</span></h2>" + (
        "<table>" + "".join(f"<tr><td>{title_link(i['what'], *(fix_ref(i) or (None, None)), libs)}<div class=mut>{_e(FIX_AREAS.get(i['area'], i['area']))}"
                            f"{' · ' + _e(i['library']) if i['library'] else ''}{why(i)}</div></td><td class=act>"
                            f"<a href='{_e(fix_row_href(i))}'>Open on To fix →</a></td></tr>" for i in hits[:50]) +
        "</table>" if hits else "<p class='mut emptyl'>Nothing.</p>") + "</section>")
    return page(f"Find: {q}", "".join(out), h1="Find", find_q=q)


def _h(x):
    return "-" if x is None else f"{x:.1f}" if isinstance(x, float) else _e(x)


SCORECARD_SORTS = {"indexer": lambda r: str(r.get("indexer") or "").lower(), "grabs": lambda r: _int(r.get("grabs")),
                   "ok": lambda r: r.get("success") if isinstance(r.get("success"), (int, float)) else -1,
                   "x265": lambda r: _int(r.get("x265")),
                   "priority": lambda r: r.get("priority") if isinstance(r.get("priority"), (int, float)) else 1e9}
# the Release groups table's columns (their own keys, so one sort= orders one table)
GROUP_SORTS = {"group": lambda r: str(r.get("group") or "").lower(), "ggrabs": lambda r: _int(r.get("grabs")),
               "gok": lambda r: r.get("success") if isinstance(r.get("success"), (int, float)) else -1,
               "gx265": lambda r: _int(r.get("x265"))}


# the columns that can be empty (no finished grab yet, no priority read): those rows sort last both ways
SCORECARD_EMPTY = {"ok": "success", "gok": "success", "priority": "priority"}


def scorecard_sort(rows, sort, d, keys):
    """sort_rows for the scorecard's two tables, with the rows whose column is empty ("-") last in either direction"""
    f = SCORECARD_EMPTY.get(sort) if sort in keys else None
    if not f:
        return sort_rows(rows, sort, d, keys)

    def has(r):
        v = r.get(f)
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    return sort_rows([r for r in rows if has(r)], sort, d, keys) + [r for r in rows if not has(r)]


# a release group name shorter than this that starts a longer group's name is a piece of it cut off by a release
# title the scorecard couldn't parse (C, Cas, CasS of one group): left out of the table, and the page says so
GROUP_FRAGMENT_MAX = 8
_GROUP_ALIAS_RX = []


def group_alias_of(name):
    """a release group name -> the group data/tiers.json's group_aliases file it under ("CasSt" -> "CasStudio"),
    or "" when no alias pattern matches the whole name (the group's own name is not an alias of itself)"""
    if not _GROUP_ALIAS_RX:
        al = tiers_data().get("group_aliases")
        for k, rx in sorted(al.items()) if isinstance(al, dict) else ():
            try:
                _GROUP_ALIAS_RX.append((str(k), re.compile(f"(?:{rx})", re.I)))
            except (re.error, TypeError):
                continue
        _GROUP_ALIAS_RX.append(("", None))       # read once, even when there are none
    n = str(name or "").strip()
    for k, rx in _GROUP_ALIAS_RX:
        if rx is not None and n.lower() != k.lower() and rx.fullmatch(n):
            return k
    return ""


def group_is_known(name):
    """True when data/tiers.json lists the group, by name or through one of its aliases: never left out"""
    n = str(name or "").strip()
    group_display_name(n)                                  # fills _GROUP_NAMES
    return bool(n) and (n.lower() in _GROUP_NAMES or bool(group_alias_of(n)))


def _merge_group_rows(rows, name):
    """several scorecard group rows of one group (its name and its aliases) -> one row named name: the counts added,
    imported OK from the added counts, the x265 share weighted by grabs; typical hours are the row with the most
    grabs' (a median can't be added up); "also": the other spellings folded in"""
    def n(r, k):
        v = r.get(k)
        return v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0
    big = max(rows, key=lambda r: n(r, "grabs"))
    out = dict(big, group=name)
    for k in ("grabs", "imported", "failed", "removed", "pending", "resolved"):
        out[k] = sum(n(r, k) for r in rows)
    rb = collections.Counter()
    for r in rows:
        for k, v in (r.get("removed_by") if isinstance(r.get("removed_by"), dict) else {}).items():
            rb[str(k)] += n({"v": v}, "v")
    out["removed_by"] = dict(rb)
    if any("resolved" in r for r in rows):
        out["success"] = round(100 * out["imported"] / out["resolved"]) if out["resolved"] else None
    out["x265"] = round(sum(n(r, "x265") * n(r, "grabs") for r in rows) / out["grabs"]) if out["grabs"] else 0
    out["also"] = sorted({str(r.get("group")) for r in rows if str(r.get("group")) != name}, key=str.lower)
    return out


def scorecard_groups_split(grp):
    """the scorecard's release groups -> (the ones to show, [(name left out, its grabs)]). A spelling data/tiers.json
    files under a group's alias (CasSt) is folded into that group's row. Left out: a codec, audio or source tag
    (arrtool.not_a_group: x265, DDP5), a one-letter name, and a cut-off piece of a longer name in the same list: a
    name under GROUP_FRAGMENT_MAX letters that starts the longer one and has fewer grabs than it, or is one of 2+ such
    pieces of it. A name the tiers know (by name or alias) is never left out"""
    def grabs(r):
        v = r.get("grabs")
        return v if isinstance(v, int) and not isinstance(v, bool) else 0
    # fold aliases into their group, in the first place either spelling appears
    by, order = {}, []
    for r in grp:
        n = str(r.get("group") or "").strip()
        k = group_alias_of(n) or n
        if k.lower() not in by:
            by[k.lower()] = (k, [])
            order.append(k.lower())
        by[k.lower()][1].append(r)
    rows = []
    for key in order:
        k, rs = by[key]
        rows.append(rs[0] if len(rs) == 1 and str(rs[0].get("group") or "").strip() == k else _merge_group_rows(rs, k))
    names = [str(r.get("group") or "").strip() for r in rows]
    low = [x.lower() for x in names]
    keep, skipped = [], []
    for r, n, nl in zip(rows, names, low):
        known = group_is_known(n)
        longer = [(o, rows[i]) for i, o in enumerate(low) if o != nl and o.startswith(nl)] if nl else []
        cut = not known and len(n) < GROUP_FRAGMENT_MAX and any(
            grabs(r) < grabs(lr) or sum(1 for x in low if x != o and o.startswith(x) and x) >= 2 for o, lr in longer)
        if not n or arrtool.not_a_group(n) or (len(n) == 1 and not known) or cut:
            skipped.append((n, grabs(r)))
        else:
            keep.append(r)
    return keep, skipped


def indexer_flags_html(flags):
    """an indexer's flags in one style wherever they show: failing and backed off red, the rest (slow, nothing
    grabbed) amber. The flag keys (FAILING, SLOW, ZERO-YIELD, DISABLED) stay Prowlarr's; the page shows words"""
    return " ".join(f"<b class={'bad' if f in ('FAILING', 'DISABLED') else 'warn'}>{_e(IX_FLAG_WORDS.get(f, f))}</b>"
                    for f in flags)


IX_FEW_WORDS = "too new to judge"        # a flag that waits for more queries (arrtool INDEXER_MIN_QUERIES)
IX_FLAG_WORDS = {"SLOW": "slow", "ZERO-YIELD": "nothing grabbed", "FAILING": "failing", "DISABLED": "backed off by Prowlarr"}


def _sync_row_names(r):
    """a Prowlarr sync row's library and every indexer name it lists, for the page's search"""
    out = [r.get("arr")]
    for k in ("missing", "extra", "local"):
        out += [x for x in (r.get(k) if isinstance(r.get(k), list) else [])]
    out += [p.get("name") for p in (r.get("priority") if isinstance(r.get("priority"), list) else [])
            if isinstance(p, dict)]
    return out


def indexers_fleet_filtered(fleet, q):
    """the Apps check's report with only Prowlarr's health rows whose name holds q and the sync rows that name it
    (library or indexer) -> (report, {"health": rows before, "sync": rows before}); q empty: as it is"""
    pr = (fleet or {}).get("prowlarr") if isinstance(fleet, dict) else None
    if not q or not isinstance(pr, dict):
        return fleet, {}
    pr = dict(pr)
    had = {}
    ih = pr.get("indexer_health")
    if isinstance(ih, dict) and isinstance(ih.get("rows"), list):
        rows = [r for r in ih["rows"] if isinstance(r, dict)]
        had["health"] = len(rows)
        pr["indexer_health"] = dict(ih, rows=[r for r in rows if _match(q, r.get("name"))])
    if isinstance(pr.get("sync"), list):
        rows = [r for r in pr["sync"] if isinstance(r, dict)]
        had["sync"] = len(rows)
        pr["sync"] = [r for r in rows if _match(q, *_sync_row_names(r))]
    return dict(fleet, prowlarr=pr), had


def indexer_health_html(fleet, q=""):
    """Indexers → Prowlarr's indexer health (from the Apps check): the one copy of that table, then Prowlarr's sync
    against each arr. q: only the indexers (and sync rows) whose name holds it; a section left empty says so"""
    return "".join(indexer_health_parts(fleet, q))


def proxy_point_html(fleet, back):
    """Point Prowlarr's proxy here… (Indexers and Apps' Cloudflare card): one line per Prowlarr FlareSolverr proxy
    the Apps check found sending elsewhere, with the proxy-host button (fleet_acts: the id from the report, never
    from a request). The report lists one only while this container's Cloudflare cache is on and answered. "" else"""
    pr = (fleet or {}).get("prowlarr") if isinstance(fleet, dict) else None
    rows = [f for f in (pr or {}).get("findings") or [] if isinstance(f, dict) and
            str(f.get("key") or f.get("check") or "") == "prowlarr-proxy"] if isinstance(pr, dict) and \
        isinstance(pr.get("findings"), list) else []
    out = []
    for f in rows[:10]:
        acts = fleet_acts("prowlarr", "prowlarr", f)
        if acts:
            out.append(f"<li>{_e(sentence(str(f.get('msg') or '')))} " + act_form(acts[0], back, "small") + "</li>")
    if not out:
        return ""
    return ("<div class=proxypt><p>Prowlarr's Cloudflare solver proxy doesn't use this container's cookie cache. "
            "Point Prowlarr's proxy here… tests the new address with Prowlarr's own Test first, then asks.</p>"
            "<ul class=alist>" + "".join(out) + "</ul></div>")


def indexer_health_parts(fleet, q="", suggested=None):
    """indexer_health_html as (the health section or "", the sync section or ""): the scorecard's All indexers fold
    goes inside the first. suggested: {indexer name: suggested priority} for the indexers Set the suggested
    priorities… sets (scorecard_suggested_numbers): their health rows name that number instead of offering 50"""
    fleet, had = indexers_fleet_filtered(fleet, q)
    body = render_fleet_indexers(fleet, had.get("health"), suggested) if isinstance(fleet, dict) else ""
    if q and had.get("health") and not fleet["prowlarr"]["indexer_health"]["rows"]:
        body += nothing_matches(q, page_url("/indexers", q="") + "#health", " among Prowlarr's indexers")
    if isinstance(fleet, dict) and not q:
        body += proxy_point_html(fleet, "/indexers#health")
    sync = render_prowlarr_sync(fleet)
    if q and had.get("sync") and not fleet["prowlarr"]["sync"]:
        sync = ("<section id=sync><h2>Prowlarr sync</h2>"
                + nothing_matches(q, page_url("/indexers", q="") + "#sync", " in the sync table") + "</section>")
    # C16: each indexer table is named for what it counts, with how many indexers it lists (two "Indexers" tables
    # with different numbers read as one table disagreeing with itself)
    ih_ = ((fleet or {}).get("prowlarr") or {}).get("indexer_health") if isinstance(fleet, dict) and isinstance(
        (fleet or {}).get("prowlarr"), dict) else None
    n_ih = len([r for r in ih_.get("rows") if isinstance(r, dict)]) if isinstance(ih_, dict) and isinstance(
        ih_.get("rows"), list) else 0
    sub = (f" <span class=mut>({plural(n_ih, 'indexer')}, Prowlarr's own counts)</span>" if n_ih else "")
    return (f"<section id=health><h2>Prowlarr indexer health{sub}</h2>{body}</section>" if body else ""), sync


PROWLARR_SYNC_WORDS = {"ok": ("ok", "in step with Prowlarr"), "drift": ("warn", "differs from what Prowlarr syncs"),
                       "no app": ("mut", "Prowlarr has no app for this library: add it in Prowlarr → Settings → Apps, "
                                         "or ignore this if its indexers are set by hand"),
                       "ambiguous": ("mut", "two Prowlarr apps have this library's address: remove one in Prowlarr "
                                            "(Settings → Apps). It is not compared until then"),
                       "not read": ("bad", Html("its indexers were not read: see its row on "
                                                "<a href='/apps#unreachable'>Apps</a>")),
                       # the Apps check couldn't read the library at all: its old sync note isn't shown as news
                       "unread": ("mut", "couldn't be read on the last Apps check: not compared")}


# the same words for several libraries at once, in the plural, the names after them
PROWLARR_SYNC_MANY = {
    "no app": lambda n: (f"Prowlarr has no app for these {n} libraries (add them in Prowlarr → Settings → Apps, or "
                         "ignore this if their indexers are set by hand)"),
    "ambiguous": lambda n: (f"Two Prowlarr apps have the address of each of these {n} libraries (not compared until "
                            "you remove one in Prowlarr, Settings → Apps)"),
    "unread": lambda n: f"These {n} libraries couldn't be read on the last Apps check (not compared)"}


def render_prowlarr_sync(fleet):
    """Indexers → Prowlarr sync: for each arr, the indexers Prowlarr should sync that it lacks, the ones it has that
    Prowlarr no longer syncs, its own (non-Prowlarr) indexers and priorities that differ. From the Apps check's
    report. A library that differs gets Sync now… (the prowlarr-sync gate, the same form and confirm page as on Apps);
    Open in Prowlarr ↗ goes to its Settings → Apps."""
    pr = (fleet or {}).get("prowlarr") if isinstance(fleet, dict) else None
    rows = [r for r in (pr or {}).get("sync") or [] if isinstance(r, dict)] if isinstance(pr, dict) and \
        isinstance(pr.get("sync"), list) else []
    if not rows:
        return ""
    # a library the Apps check couldn't read: a gray "not compared", never its stale note as if it were current
    down = {str(n) for n in (fleet or {}).get("unreachable") or [] if isinstance(n, str)} \
        if isinstance((fleet or {}).get("unreachable"), list) else set()
    rows = [{"arr": r.get("arr"), "state": "unread"} if str(r.get("arr")) in down else r for r in rows]
    ui = str((pr or {}).get("ui") or "")
    opn = _open_a(ui.rstrip("/") + "/settings/applications", "prowlarr") if ui else ""
    drift = [r for r in rows if r.get("state") == "drift"]

    since_ = (pr or {}).get("missing_since") if isinstance((pr or {}).get("missing_since"), dict) else {}

    def names(v, since=None):
        """one name a line (a run of names joined by commas wrapped raggedly in a narrow cell); since: {name: when it
        was first missing}"""
        since = since if isinstance(since, dict) else {}
        return "<br>".join(_e(x) + (f" <span class=mut>(since {_e(day_text(local_dt(since[x])))})</span>"
                                    if local_dt(since.get(x)) else "")
                           for x in [str(x) for x in (v if isinstance(v, list) else [])][:12]) or "-"
    out = ["<section id=sync><h2>Prowlarr sync</h2><p class=mut><span class=ln>Each app's indexers against what Prowlarr syncs to it, "
           "as of the last Apps check.</span> " + ("<span class=ln>Sync now… asks Prowlarr to push its indexers to every app, after you confirm.</span> "
                                                   "<span class=ln>The next Apps check shows the result.</span>" if drift else
                                                   "<span class=ln>Nothing differs.</span>") + (f" {opn}" if opn else "") + "</p>"]
    if drift:
        # one button for the table: Prowlarr's sync covers every app at once (the prowlarr-sync gate, no target)
        out.append("<div class=acts>" + act_form({"do": "prowlarr-sync", "label": "Sync now…"}, "/indexers",
                                                 "small") + "</div>")
    # the libraries in step are one folded line of names (a row of dashes each buries the one that differs on a
    # phone); the table keeps only the rows with something to say
    in_step = [r for r in rows if r.get("state") == "ok" and not r.get("missing") and not r.get("extra")
               and not r.get("local") and not r.get("priority") and not r.get("note")]
    # a library Prowlarr has no app for (or two) has nothing in the list columns: one line per state, its names
    # together, not a card of dashes each
    def bare(r):
        return r.get("state") in ("no app", "ambiguous", "unread") and not any(
            r.get(k) for k in ("missing", "extra", "local", "priority", "note"))
    notes = [r for r in rows if bare(r)]
    rest = [r for r in rows if not any(r is x for x in in_step) and not bare(r)]
    # what differs first (the table, then the libraries Prowlarr can't compare, in amber), the ones in step last
    if rest:
        out.append("<table><tr><th>library</th><th>state</th><th>missing</th><th>no longer synced</th><th>only in "
                   "the library</th><th>priority differs</th></tr>")
        for r in rest:
            cls, words = PROWLARR_SYNC_WORDS.get(str(r.get("state")), ("mut", str(r.get("state") or "?")))
            prio = "<br>".join(f"{_e(p.get('name'))}: Prowlarr {_e(p.get('prowlarr'))}, app {_e(p.get('arr'))}"
                               for p in (r.get("priority") if isinstance(r.get("priority"), list) else [])[:8]
                               if isinstance(p, dict)) or "-"
            note = f" <span class=mut>({_e(r.get('note'))})</span>" if r.get("note") else ""
            out.append(f"<tr><td>{_e(r.get('arr'))}</td><td class={cls}>{_help_h(words)}{note}</td>"
                       f"<td{' class=warn' if r.get('missing') else ''}>{names(r.get('missing'), since_.get(str(r.get('arr'))))}</td>"
                       f"<td{' class=warn' if r.get('extra') else ''}>{names(r.get('extra'))}</td>"
                       f"<td class=mut>{names(r.get('local'))}</td><td class=mut>{prio}</td></tr>")
        out.append("</table>")
        # 1.1.3 (APPS-3): missing for a day or more: one more sync won't add it, so the steps that find out why
        stays = [f for f in pr.get("findings") or [] if isinstance(f, dict) and isinstance(f.get("ref"), dict)
                 and f["ref"].get("stays") and f.get("fix")] if isinstance(pr.get("findings"), list) else []
        if stays:
            out.append("<ul class='help syncnote'>" + "".join(
                f"<li>{_e(f.get('msg'))}. {_e(f['fix'])}.</li>" for f in stays[:5]) + "</ul>")
    if notes:
        by = collections.OrderedDict()
        for r in notes:
            by.setdefault(str(r.get("state")), []).append(str(r.get("arr") or "?"))
        tail = f" {opn}" if opn else ""
        out.append("<ul class='help syncnote'>" + "".join(
            f"<li{' class=mut' if st == 'unread' else ''}>{PROWLARR_SYNC_MANY[st](len(ns))}: "
            f"<b class={'mut' if st == 'unread' else 'warn'}>{_e(', '.join(ns))}</b>.{'' if st == 'unread' else tail}</li>"
            if len(ns) > 1 and st in PROWLARR_SYNC_MANY else
            f"<li{' class=mut' if st == 'unread' else ''}><b class={'mut' if st == 'unread' else 'warn'}>"
            f"{_e(', '.join(ns))}</b>: {_help_h(PROWLARR_SYNC_WORDS[st][1])}.{'' if st == 'unread' else tail}</li>"
            for st, ns in by.items()) + "</ul>")
    if in_step:
        n_ok = len(in_step)
        out.append(f"<details class=syncok><summary>{'All ' if not rest and not notes and n_ok > 1 else ''}"
                   f"{plural(n_ok, 'library', 'libraries')} in step with Prowlarr</summary><ul>"
                   + "".join(f"<li>{_e(r.get('arr'))}</li>" for r in in_step) + "</ul></details>")
    return "".join(out) + "</section>"


# the scorecard's indexer table (the arrs' grab history), named apart from Prowlarr indexer health (C16)
IX_RESULTS_HEAD = "Grab results by indexer"


def stalls_limits(src):
    """what the stalled torrents' numbers leave out, in sentences ([]: nothing). src: the scorecard's stalls_from"""
    src = src if isinstance(src, dict) else {}
    at, out = local_dt(src.get("at")), []
    if at is None:
        out.append("Queue cleaning hasn't run yet, so stalled torrents aren't counted.")
    else:
        why = {"unread": "The torrent client couldn't be read", "firewalled": "The torrent client had no open port (firewalled)",
               "disconnected": "The torrent client was disconnected"}.get(str(src.get("client")))
        if why:
            out.append(f"{why} at queue cleaning's last run ({at:%a %d %b %H:%M}), so it couldn't judge what is stalled then.")
        if src.get("removes") is not True:
            out.append("Queue cleaning only reports, so a stalled torrent is counted only while its last report "
                       f"({at:%a %d %b %H:%M}) lists it.")
    un = [str(n) for n in src.get("unread") or [] if isinstance(n, str)] if isinstance(src.get("unread"), list) else []
    if un:
        out.append(f"{', '.join(un)} couldn't be read, so {'its' if len(un) == 1 else 'their'} numbers may be missing here.")
    return out


def indexer_stalls_html(ix, src=None):
    """1.2.9 (132): the torrent indexers' stalled downloads: how many, and the Minimum Seeders of each library"""
    rows = []
    for r in ix:
        s = r.get("stalls") if isinstance(r.get("stalls"), dict) else None
        if s:
            rows.append((r, s, _int(s.get("removed")) + _int(s.get("now"))))
    if not rows:
        return ""
    limits = stalls_limits(src)
    head = "<section id=ix-stalls><h2>Stalled torrents</h2>" + "".join(f"<p class=mut>{_e(x)}</p>" for x in limits)
    if not any(n for _, _, n in rows):
        return head + ("<p class=mut>None counted.</p></section>" if limits else
                       "<p class=mut>None in this time: queue cleaning found no stalled torrent from these indexers.</p></section>")
    out = []
    for r, s, n in sorted(rows, key=lambda x: (-x[2], str(x[0].get("indexer")))):
        sd = s.get("seeders") if isinstance(s.get("seeders"), dict) else {}
        vals = {_int(v) for v in sd.values()}
        said = str(vals.pop()) if len(vals) == 1 else ", ".join(f"{_e(k)} {_int(v)}" for k, v in sorted(sd.items())) or "not set"
        g = _int(s.get("grabs"))
        out.append(f"<tr><td>{_e(r.get('indexer'))}</td><td class=num>{g}</td><td class=num>{n}"
                   f"{f' ({round(100 * n / g)}%)' if g else ''}</td><td class=num>{'-' if s.get('now') is None else _int(s['now'])}</td><td>{said}</td></tr>")
    return (head + help_list(
        ["Radarr and Sonarr grab nothing with fewer seeders than Minimum Seeders. A higher number means fewer torrents that "
         "stall, and fewer releases to choose from.",
         "You set it in Radarr or Sonarr: Settings → Indexers → edit. With Full Sync in Prowlarr, Prowlarr sets it: "
         "Settings → Apps → Sync Profiles.",
         "Nothing is changed from here."],
        lead="Grabs that queue cleaning removed as stalled, and those its last report lists as stalled with all their strikes.")
        + "<table><tr><th>indexer</th><th class=num>grabs</th><th class=num>stalled</th><th class=num>of these, still in the "
          "queue</th><th>Minimum Seeders</th></tr>" + "".join(out) + "</table></section>")


def render_scorecard(rep, sort=None, d="asc", fleet=None, q="", extra=""):
    """indexers and release groups by what became of their grabs. Read-only; priorities are printed as Prowlarr
    steps, LQ candidates can be staged like any other change. sort/d: the Indexers table's column (?sort=&dir=), or
    the Release groups table's (GROUP_SORTS). fleet: the Apps check's report, for Prowlarr's indexer health (on this
    page only). q: only the indexers and groups whose name holds this text. extra: sections after the scorecard's
    (RSS load per library), already html"""
    q = filter_q(q)
    with url_keep(("/indexers",), q=q):
        return _render_scorecard(rep, sort, d, fleet, q, extra)


def _dicts(x):
    """the dicts of a list; nothing for a damaged report's other values"""
    return [v for v in x if isinstance(v, dict)] if isinstance(x, list) else []


POST_AGE_WORDS = {0: "Under 1 year", 365: "1 to 5 years", 1825: "5 to 10 years", 3650: "Over 10 years"}


def post_age_html(t):
    """1.3.0 (M3-3): Usenet grabs and failures by the age of the post (arrtool.post_age_table), from POST_AGE_MIN finished
    ones. The advice only when an older post fails more often by more than chance, and it is the owner's to set"""
    rows = [r for r in _dicts((t or {}).get("rows")) if r.get("from") in POST_AGE_WORDS] if isinstance(t, dict) else []
    if not rows or _int(t.get("finished")) < arrtool.POST_AGE_MIN:
        return ""
    worse = t.get("worse_from")
    advice = (f"<p><b>Posts older than {plural(worse // 365, 'year')} fail more often</b>, by more than chance. Your Usenet "
              "provider may no longer have them. To skip posts older than it keeps, set <b>Retention</b> (Usenet, in days) in "
              "Radarr and Sonarr: Settings → Indexers.</p>") if worse in POST_AGE_WORDS and worse else ""
    return ("<section id=ix-age><h2>Usenet: failures by age of the post</h2><p class=mut>Finished grabs of the same report. "
            "The age is the post's when it was grabbed. Nothing is changed from here.</p>" + advice +
            "<table><tr><th>age of the post</th><th class=num>grabs</th><th class=num>failed</th></tr>" + "".join(
                f"<tr><td>{POST_AGE_WORDS[r['from']]}</td><td class=num>{g:,}</td><td class=num>{f:,}"
                f"{f' ({round(100 * f / g)}%)' if g else ''}</td></tr>"
                for r in rows for g, f in ((_int(r.get("grabs")), _int(r.get("failed"))),)) + "</table></section>")


def _render_scorecard(rep, sort, d, fleet, q, extra=""):
    health, sync = indexer_health_parts(fleet, q, scorecard_suggested_numbers(rep))
    if not isinstance(rep, dict) or not isinstance(rep.get("indexers"), list):
        # no scorecard yet: the health and sync sections still filter, so their box (and its clear link) shows too
        bar0 = filter_bar("/indexers", {"q": q}, None, placeholder="filter by indexer or library") \
            if q or health or sync else ""
        return page("Indexers", drop_tools=(FAKES_TOOL,), body=bar0 + health + sync + empty_state("No indexer scorecard yet", "Which indexers and release groups "
                                                     "send files that import, and which send fakes and failures.",
                                                     "scorecard", "/indexers") + extra)
    # the grabs line is the Indexers card's own intro, not a paragraph between two cards
    # the arrs' own grab history, as the scorecard counted it (Prowlarr's grab counts, in the health table, differ:
    # Prowlarr also counts grabs the arrs never recorded, and its own window)
    grabs_p = (f"<p class=mut>From the last Indexers report, counted {_when(rep.get('at'))}: "
               f"{plural(rep.get('grabs'), 'grab')} Radarr and Sonarr recorded in the last "
               f"{_e(whole_days(rep.get('days')))} days. A grab counts as imported OK once it was imported. "
               "Failed and removed ones count against it. A removal that isn't the indexer's fault doesn't: an unmonitored "
               "title, your own rules, a deleted title, or files the download client lost. Ones still downloading don't count yet. Prowlarr's own grab "
               "count, in its indexer health table, also holds grabs Radarr and Sonarr didn't record, so the two differ.</p>")
    out = []
    ix = [r for r in rep["indexers"] if isinstance(r, dict)]
    gsort = sort if sort in GROUP_SORTS else None
    sort = sort if sort in SCORECARD_SORTS else None
    d = "desc" if d == "desc" else "asc"
    ix = scorecard_sort(ix, sort, d, SCORECARD_SORTS)
    ix_shown = row_filter(ix, q, ("indexer",))

    def href(k, nd):
        return page_url("/indexers", sort=k, dir=nd)
    bar = filter_bar("/indexers", {"q": q}, None, keep={"sort": sort or gsort, "dir": d if sort or gsort else ""},
                     placeholder="filter by indexer, group or library")
    # a search that matches nothing says so, with no header-only table under it
    none_shown = bool(q) and not ix_shown
    # C23 (1.0.8): "removed" only when an indexer has removals; else said once above the table
    rem_col = any(isinstance(r.get("removed_by"), dict) and r["removed_by"] for r in ix)
    # the search box sits above every section it filters (health, sync, the scorecard, all indexers, groups)
    out.append(f"<section id=results><h2>{IX_RESULTS_HEAD} <span class=mut>({plural(len(ix), 'indexer')}, from "
               "Radarr and Sonarr's grab history)</span></h2>" + grabs_p
               + (nothing_matches(q, page_url("/indexers", q=""), " in the scorecard table") if none_shown else "")
               + (f"<p class=mut>{len(ix_shown)} of {plural(len(ix), 'indexer')} shown.</p>"
                  if q and not none_shown and len(ix_shown) < len(ix) else "")
               + ("<p class=mut>No grab was removed by queue cleaning or by hand, so there is no removed column."
                  "</p>" if not rem_col and not none_shown and len(ix) > 1 else "")
               + ("" if none_shown else "<div class=ixsort><table><tr>" + sort_th("indexer", "indexer", sort, d, href) +
                  sort_th("grabs Radarr and Sonarr recorded", "grabs", sort, d, href, "num", "desc") +
                  sort_th("imported OK", "ok", sort, d, href, "num") +
                  "<th class=num>hours to import (typical / slowest 10%)</th>" +
                  sort_th("x265", "x265", sort, d, href, "num", "desc") + ("<th>removed</th>" if rem_col or len(ix) < 2 else "")
                  + sort_th("priority (lower wins a tie)", "priority", sort, d, href) + "</tr>"))
    # Prowlarr's own ids, by indexer name, from the same report (never from a request): "Set priority to 50 (lowest)…" is the
    # Apps page's indexer-priority gate (it sets the lowest priority, 50, behind its confirm page)
    ih_ = rep.get("indexer_health") if isinstance(rep.get("indexer_health"), dict) else {}
    pids = {str(x.get("name")): x.get("id") for x in ih_.get("rows") or [] if isinstance(x, dict)
            and isinstance(x.get("id"), int) and not isinstance(x.get("id"), bool) and 0 < x["id"] < 2 ** 31} \
        if isinstance(ih_.get("rows"), list) else {}
    stamp = arrtool.scorecard_stamp(rep.get("at"))
    # the button's count is arrtool's own rule (one Prowlarr id per name, 1..50, at most FIX_TARGETS_MAX)
    n_set = len(scorecard_batch_list(rep))
    batch = bool(stamp and n_set)
    # live review 2026-12-21 (system-12): a suggestion the button leaves out is gray and says so in its cell, so the
    # arrows shown match the button's count
    try:
        left_by = {str(n): str(w) for n, w in scorecard_left_out(rep)}
    except Exception:                            # noqa: BLE001  only words
        left_by = {}
    for r in ix_shown:
        rem = ", ".join(f"{_e(k)} {_int(v)}" for k, v in sorted((r.get("removed_by") if isinstance(r.get("removed_by"), dict) else {}).items())) or "-"
        pr = r.get("priority")
        sug = r.get("suggest")
        # the suggestion in the page's neutral accent: a move up (a smaller number) and a move down look alike on
        # purpose, neither is a problem; the header says lower wins a tie
        lw = left_by.get(str(r.get("indexer")))
        arrow = (f" <span class='mut sugoff' title='{_e(lw)}'>→ {_e(sug)} <span class=nw>(left out)</span></span>"
                 if lw else f" <b class=sugp>→ {_e(sug)}</b>")
        prs = f"{_e(pr if pr is not None else '?')}" + (arrow if sug is not None and
                                                         sug != pr and not r.get("set_now") else "") + \
            (" <span class='ok small'>set just now</span>" if r.get("set_now") else "")
        pid = pids.get(str(r.get("indexer")))
        # with Set the suggested priorities… below, the row has no button of its own: one number per indexer
        # (Set priority to 50 (lowest)… on its health row still sets 50)
        if not batch and not r.get("set_now") and pid and not arrtool.priority_no_guide(r) and isinstance(sug, int) and isinstance(pr, int) and \
                sug > pr and pr != arrtool.INDEXER_LOW_PRIORITY:
            # the gate's one fixed value: the button says it, whatever the suggestion is
            prs += " " + act_form({"do": "indexer-priority", "target": str(pid),
                                   "label": f"Set priority to {arrtool.INDEXER_LOW_PRIORITY} (lowest)…"},
                                  "/indexers", "small")
        ok = r.get("success")
        # S10: under 70% is amber (needs a look, as the lead says of it), under 40% red
        cls = ("ok" if ok >= 70 else "bad" if ok < 40 else "warn") if isinstance(ok, int) and not isinstance(ok, bool) \
            else ""
        out.append(f"<tr><td>{_e(r.get('indexer'))}</td><td class=num>{_int(r.get('grabs'))}</td>"
                   f"<td class='num {cls}'>{_e(ok if ok is not None else '-')}{'%' if ok is not None else ''}</td>"
                   f"<td class=num>{_h(r.get('median_h'))} / {_h(r.get('p90_h'))}</td><td class=num>{_int(r.get('x265'))}%</td>"
                   + (f"<td class=mut>{rem}</td>" if rem_col or len(ix) < 2 else "")
                   # the priority now: the cell's text goes on ("25 → 10"), and the page script would read it as no number
                   + f"<td data-sort='{_e(pr) if isinstance(pr, (int, float)) else '-'}'>{prs}</td></tr>")
    if not none_shown:
        out.append("</table></div>")
    # the page shows a priority button when a row of this table has one, or the health rows below do
    fh_ = ((fleet or {}).get("prowlarr") or {}).get("indexer_health") if isinstance(fleet, dict) and isinstance(
        (fleet or {}).get("prowlarr"), dict) else None
    btn = bool(pids) or (isinstance(fh_, dict) and isinstance(fh_.get("rows"), list) and any(
        a.get("do") == "indexer-priority" for r_ in fh_["rows"] for a in indexer_health_acts(r_)))
    if batch:
        # one button for every suggested number (after the →): the request carries only the report's time (arrtool's own gate)
        # a filter hides rows, never suggestions: the button still sets every one, and says so
        hid = q and len(ix_shown) < len(ix)
        # review5-crowding: the table can show more suggestions (→) than the button sets: said beside it, with why
        left = scorecard_left_out(rep)
        left_note = ("<div class='mut ixleft' data-count-left=" + str(len(left)) + ">"
                     + "<br>".join(f"{_e(n)} is left out: {_e(w)}." for n, w in left[:5])
                     + (f"<br>{len(left) - 5} more are left out." if len(left) > 5 else "") + "</div>") if left else ""
        out.append("<div class=acts id=suggested>" + act_form({"do": "indexer-suggested", "target": stamp,
                                                  "label": f"Set the suggested priorities ({n_set})…"},
                                                 "/indexers", "small pri")
                   + f" <a class=kfl href='{_e(keep_fixed_href('indexer_priorities'))}'>Keep it fixed</a>"
                   + (f" <span class=mut>sets all {plural(n_set, 'suggestion')}, also the ones the filter hides"
                      "</span>" if hid else "") + left_note + "</div>")
    # 1.1.3 (APPS-4): counts too far apart to rank by
    odd = [r for r in ix if arrtool.priority_no_guide(r) == "counts"]
    if odd:
        out.append("<div class='mut ixodd'>" + "<br>".join(
            f"{_e(r.get('indexer'))}: Prowlarr counts {_int(r['prowlarr'].get('grabs')):,} grabs, Radarr and Sonarr "
            f"recorded {_int(r.get('grabs')):,}. No priority is suggested while they are this far apart."
            for r in odd[:5]) + "</div>")
    if any(r.get("suggest") is not None and r.get("suggest") != r.get("priority") for r in ix):
        out.append(help_list(
            ["A priority only decides between releases that score the same.",
             f"Only indexers with at least {arrtool.PRIORITY_MIN_GRABS} finished grabs get a suggestion. Where a "
             "difference could be chance, they share a number.",
             ("Set the suggested priorities… sets the suggested numbers (after the →) in Prowlarr at once. It leaves out "
              "an indexer that is off in Prowlarr or whose definition is gone." if batch else None),
             ("It shows each change and asks first. Apps → Changed from this page undoes them." if batch
              else "Its button sets 50, the lowest, in Prowlarr (it asks first). Any other number you set yourself: "
              "Prowlarr → Indexers → edit → Priority (lower wins a tie)." if btn else
              "Nothing changes until you set them yourself: Prowlarr → Indexers → edit → Priority (lower wins a "
              "tie).")],
            lead="The suggested priorities run from 10, for the indexer whose grabs most often import, to 40, for "
                 "the one whose grabs most often fail."))
    out.append("</section>")
    out.append(indexer_stalls_html(ix_shown, rep.get("stalls_from")))
    out.append("" if q else post_age_html(rep.get("post_age")))
    ih = rep.get("indexer_health")
    # the Apps check really has health rows (not just an error box or a "Nothing matches" line): only then are the
    # flags and backoffs left to its table; otherwise the scorecard's copy keeps them, so they show somewhere
    fih = ((fleet or {}).get("prowlarr") or {}).get("indexer_health") if isinstance(fleet, dict) and isinstance(
        (fleet or {}).get("prowlarr"), dict) else None
    has_h = isinstance(fih, dict) and isinstance(fih.get("rows"), list) and any(isinstance(x, dict) for x in fih["rows"])
    if isinstance(ih, dict):
        # one Prowlarr indexer health card: with the Apps check's table on top, these counts are its
        # "All indexers" fold; alone, its own card
        out_main, out = out, []
        out.append(f"<details class=hfold{' open' if q else ''}><summary>All indexers: speed, queries and Cloudflare"
                   "</summary>" if health
                   else "<section><h2>Prowlarr indexer health</h2>")
        if str(ih.get("error") or "").startswith("no Prowlarr found"):
            out.append(PROWLARR_NOT_SET_UP)                 # an optional app: the words Apps has for it
        elif ih.get("error"):
            out.append(f"<div class='warn errbox'>{error_fix_html(ih['error'], 'prowlarr')}</div>")
        rows_all = [r for r in ih.get("rows") if isinstance(r, dict)] if isinstance(ih.get("rows"), list) else []
        rows = row_filter(rows_all, q, ("name",))
        if q and rows_all and not rows:
            out.append(nothing_matches(q, page_url("/indexers", q=""), " among all indexers"))
        if rows:
            fsh = ih.get("fail_share")
            # the scorecard's copy of Prowlarr's counts is older than the Apps check's: with that table above, its
            # flags and backoff are left there (one source for them); alone, its backoff time is marked as of then
            legend = [] if has_h else [
                Html(f"<b>slow</b>: average answer over {answer_time(ih.get('slow_ms')) if isinstance(ih.get('slow_ms'), (int, float)) else _e(ih.get('slow_ms'))}."),
                Html("<b>nothing grabbed</b>: queried but nothing grabbed."),
                Html(f"<b>failing</b>: {_e(round(100 * fsh) if isinstance(fsh, (int, float)) else '?')}% or more "
                     "of its queries failed."),
                Html("<b>backed off by Prowlarr</b>: Prowlarr has switched it off for a while.")]
            lead_ = (f"From the last Indexers report, counted {_when(rep.get('at'))}: Prowlarr's own counts for the last "
                     f"{_e(whole_days(ih.get('days')))} days, as they were then. Nothing is changed in Prowlarr."
                     + (" Flags and backoffs are in the table above, from the newer Apps check." if has_h else ""))
            # C23 (1.0.8): the Cloudflare column only when an indexer goes through the cache
            cf_col = len(rows) < 2 or any(True for r in rows for _c in _dicts(r.get("cloudflare")))
            out.append((help_list(legend, lead=Html(lead_)) if legend else f"<p class=mut>{lead_}</p>")
                       + ("" if cf_col else "<p class=mut>No indexer goes through the Cloudflare cache, so there is "
                          "no Cloudflare column.</p>")
                       + "<table><tr><th>indexer</th><th class=num>average answer time</th><th class=num>queries "
                       "(not RSS)</th><th class=num>RSS</th><th class=num>grabs Prowlarr counted</th>"
                       "<th class=num>failed queries</th>" + ("" if has_h else "<th>flags</th>")
                       + ("<th>Cloudflare cache</th>" if cf_col else "") + "</tr>")
            for r in rows:
                flags = [str(f) for f in r["flags"]] if isinstance(r.get("flags"), list) else []
                fl = indexer_flags_html(flags) or ("<span class=mut>off</span>" if r.get("enable") is False else
                                                   f"<span class=mut>{IX_FEW_WORDS}</span>" if r.get("few") is True else "-")
                if r.get("disabled_till"):
                    fl += f" <span class=mut>till {_when(r['disabled_till'], True)}, as of the scorecard</span>"
                cf = "; ".join(f"{_e(c.get('state'))} {_e(c.get('host'))} {_e(c.get('left'))}".strip()
                               for c in _dicts(r.get("cloudflare"))) or "-"
                avg = r.get("avg_ms")
                tot = _int(r.get("queries")) + _int(r.get("rss_queries"))
                fails = r.get("failed_queries")
                if fails is None and isinstance(r.get("fail_share"), (int, float)):
                    fails = round(r["fail_share"] * tot)       # an older report kept only the share
                out.append(f"<tr><td>{_e(r.get('name'))}</td>"
                           f"<td class=num>{answer_time(avg)}</td>"
                           f"<td class=num>{_int(r.get('queries')):,}</td><td class=num>{_int(r.get('rss_queries')):,}</td>"
                           f"<td class=num>{_int(r.get('grabs')):,}</td>"
                           f"<td class=num>{ix_fail_cell(fails, tot) if fails is not None else '-'}</td>"
                           + ("" if has_h else f"<td>{fl}</td>") + (f"<td class=mut>{cf}</td>" if cf_col else "")
                           + "</tr>")
            out.append("</table>")
        un = [c for c in _dicts(ih.get("cloudflare_unmatched"))]
        if un:
            out.append("<p class=mut>Cloudflare cache hosts no indexer points at: " + ", ".join(
                f"{_e(c.get('host'))} ({_e(c.get('state'))} {_e(c.get('left'))})" for c in un) + "</p>")
        # Prowlarr's backoff list not read: Prowlarr's advice; the Cloudflare cache's: no app card of its own
        for k, app in (("status_error", "prowlarr"), ("cloudflare_error", None)):
            if ih.get(k):
                out.append(f"<div class='mut errbox'>{error_fix_html(ih[k], app)}</div>")
        out.append("</details>" if health else "</section>")
        if health:
            health = health[:-len("</section>")] + "".join(out) + "</section>"
            out = out_main
        else:
            out = out_main + out
    cands = [c for c in _dicts(rep.get("lq_candidates"))]
    if cands:
        one = len(cands) == 1
        out.append(f"<section id=fakes><p><b>{plural(len(cands), 'group')} {'keeps' if one else 'keep'} sending "
                   f"fakes</b> <span class=mut>({_e(', '.join(str(c.get('group')) for c in cands[:3]))}"
                   f"{f' and {len(cands) - 3} more' if len(cands) > 3 else ''})</span>. <a href='/fix?area=lqcand'>Stage "
                   f"{'it' if one else 'them'} on To fix →</a>"
                   "</p></section>")
    grp, cut = scorecard_groups_split([r for r in _dicts(rep.get("groups"))])
    if grp:
        grp_shown = row_filter(scorecard_sort(grp, gsort, d, GROUP_SORTS), q, ("group",))
        grem = len(grp) < 2 or any(isinstance(r.get("removed_by"), dict) and r["removed_by"] for r in grp)

        def ghref(k, nd):
            return page_url("/indexers", sort=k, dir=nd) + "#groups"
        out.append(f"<section id=groups><details{' open' if gsort or q else ''}><summary>Release groups "
                   f"({'most grabbed first' if not gsort else 'sorted'})</summary>"
                   + (nothing_matches(q, page_url("/indexers", q="") + "#groups", " among the groups")
                      if q and not grp_shown else "")
                   + ("" if grem or (q and not grp_shown) else "<p class=mut>No grab from these groups was removed, "
                      "so there is no removed column.</p>")
                   + ("" if q and not grp_shown else "<div class=ixsort><table><tr>" + sort_th("group", "group", gsort, d, ghref)
                      + sort_th("grabs Radarr and Sonarr recorded", "ggrabs", gsort, d, ghref, "num", "desc")
                      + sort_th("imported OK", "gok", gsort, d, ghref, "num")
                      + "<th class=num>typical hours to import</th>" + sort_th("x265", "gx265", gsort, d, ghref, "num", "desc")
                      + ("<th>removed</th>" if grem else "") + "</tr>"))
        for r in grp_shown[:200]:
            ok = r.get("success")
            # the same colors as the indexer table above: green from 70%, red under 40%
            cls = " ok" if isinstance(ok, int) and ok >= 70 else " bad" if isinstance(ok, int) and ok < 40 else ""
            rem = ", ".join(f"{_e(k)} {_int(v)}" for k, v in sorted((r.get("removed_by") if isinstance(r.get("removed_by"), dict) else {}).items())) or "-"
            also = r.get("also") if isinstance(r.get("also"), list) else []
            also = (f" <span class=mut>(also {_e(', '.join(str(x) for x in also))})</span>" if also else "")
            out.append(f"<tr><td>{_e(r.get('group'))}{also}</td><td class=num>{_int(r.get('grabs'))}</td>"
                       f"<td class='num{cls}'>{_e(ok if ok is not None else '-')}{'%' if ok is not None else ''}</td>"
                       f"<td class=num>{_h(r.get('median_h'))}</td><td class=num>{_int(r.get('x265'))}%</td>"
                       + (f"<td class=mut>{rem}</td>" if grem else "") + "</tr>")
        out.append(("" if q and not grp_shown else "</table></div>")
                   + (f"<details class=mut><summary>{plural(len(cut), 'name')} from release titles that couldn't be "
                      "read as a group (a codec or audio tag, or a cut-off piece of a longer name) "
                      f"{'is' if len(cut) == 1 else 'are'} left out: {plural(sum(g for _, g in cut), 'grab')} "
                      f"{'is' if sum(g for _, g in cut) == 1 else 'are'} not in the table. Show "
                      f"{'it' if len(cut) == 1 else 'them'}</summary><p>"
                      + _e(", ".join(f"{n or '(no name)'} ({g})" for n, g in cut[:200]))
                      + (f" and {len(cut) - 200} more" if len(cut) > 200 else "") + "</p></details>" if cut else "")
                   # the note is about these groups' imported OK share: it sits with their table
                   + "<p class=mut>Failures another tool marked (Cleanuparr shows as \"Manually marked as failed\") "
                     "carry no reason, so they lower a group's imported OK share but never make it a fake-sender: "
                     "only Queue cleaning's own fake, malware and failed-import removals do.</p>"
                   + "</details></section>")
    # Fakes on To fix only while that list has rows (the scorecard's fake-senders are its only source)
    return page("Indexers", indexers_lead(rep, fleet) + bar + health + sync + "".join(out) + extra,
                drop_tools=() if cands else (FAKES_TOOL,))


MATRIX_COLS = (("profile", "profile"), ("cutoff", "cutoff"), ("upgrades", "upgrades"), ("min_score", "Minimum score"),
               ("until_score", "upgrade until score"), ("min_upgrade", "Minimum upgrade step"), ("naming_codec", "name has codec"),
               ("naming_group", "name has group"), ("downloadPropersAndRepacks", "Propers and repacks (re-releases that fix a flaw)"),
               ("recycleBin set", "Recycle Bin"), ("recycleBinCleanupDays", "Recycle Bin: days kept"),
               ("rssSyncInterval", "RSS check, minutes"), ("minimumFreeSpaceWhenImporting", "Minimum free space (MB)"),
               ("copyUsingHardlinks", "Hardlinks instead of copy"), ("roots", "root folders"), ("tags", "tags"))
MATRIX_PAGES = {"radarr": {"profile": "settings/profiles", "naming_codec": "settings/mediamanagement",
                           "rssSyncInterval": "settings/indexers", "recycleBin set": "settings/mediamanagement"},
                "sonarr": {"profile": "settings/profiles", "naming_codec": "settings/mediamanagement",
                           "rssSyncInterval": "settings/indexers", "recycleBin set": "settings/mediamanagement"}}


def matrix_role(name, app, inst=None):
    """instances are compared with others of the same role: the app, and 4K or not (by the one 4K rule on the
    library's config, as fleet's drift: its "uhd", uhd pack and profiles, not the name alone)"""
    return f"{app} 4K" if arrtool.is_4k_conf(name, inst if isinstance(inst, dict) else {}) else str(app)


def matrix_majority(rows):
    """{(role, column): value most instances of that role share}, only where 2+ have it and there is no tie"""
    by = collections.defaultdict(list)
    for n, r in rows.items():
        for k, _ in MATRIX_COLS:
            if k in r["m"]:
                by[(r["role"], k)].append(json.dumps(r["m"][k], sort_keys=True))
    out = {}
    for key, vals in by.items():
        top = collections.Counter(vals).most_common(2)
        if len(vals) >= 2 and top[0][1] >= 2 and (len(top) == 1 or top[0][1] > top[1][1]):
            out[key] = json.loads(top[0][0])
    return out


# settings a library of a kind should share: when its kind splits evenly (no majority), every side is flagged
MATRIX_TIE_COLS = ("upgrades", "naming_codec", "naming_group", "downloadPropersAndRepacks", "recycleBin set",
                   "rssSyncInterval", "copyUsingHardlinks")


def matrix_ties(rows):
    """{(role, column)} of MATRIX_TIE_COLS where 2+ libraries of a role disagree and no value has a majority"""
    by = collections.defaultdict(list)
    for r in rows.values():
        for k in MATRIX_TIE_COLS:
            if k in r["m"]:
                by[(r["role"], k)].append(json.dumps(r["m"][k], sort_keys=True))
    out = set()
    for key, vals in by.items():
        top = collections.Counter(vals).most_common(2)
        if len(top) == 2 and top[0][1] == top[1][1]:
            out.add(key)
    return out


# a MATRIX_TIE_COLS column -> the Apps checks that flag its value: on an even split (no majority), only the side
# whose library has one of these findings is amber
MATRIX_CHECK = {"downloadPropersAndRepacks": ("propers",), "copyUsingHardlinks": ("hardlinks",),
                "recycleBin set": ("recycle-bin", "recycle-shared")}


MATRIX_NUM = ("min_score", "until_score", "min_upgrade", "recycleBinCleanupDays", "rssSyncInterval",
              "minimumFreeSpaceWhenImporting")


# the arrs' own setting values, as their settings pages show them
ARR_VALUE_WORDS = {"preferAndUpgrade": "Prefer and Upgrade", "doNotUpgrade": "Do not Upgrade Automatically",
                   "doNotPrefer": "Do not Prefer"}


def _cell(v):
    if v is True:
        return "yes"
    if v is False:
        return "no"
    if isinstance(v, int):
        return f"{v:,}"
    if isinstance(v, str):
        return ARR_VALUE_WORDS.get(v, v)
    return "-" if v is None else str(v)


def render_matrix(rep, libs=None, cfg=None):
    insts = {n: v for n, v in (rep.get("instances") or {}).items() if isinstance(v, dict) and
             isinstance(v.get("matrix"), dict) and v.get("app") in ("radarr", "sonarr")}
    if not insts:
        return ""
    conf = ((cfg or {}).get("instances") if isinstance(cfg, dict) else None) or {}
    rows = {n: {"role": matrix_role(n, v["app"], conf.get(n)), "m": v["matrix"],
                "ui": v["ui"] if isinstance(v.get("ui"), str) else "", "app": v["app"]}
            for n, v in insts.items()}
    maj, ties = matrix_majority(rows), matrix_ties(rows)
    cols = [(k, lab) for k, lab in MATRIX_COLS if any(k in r["m"] for r in rows.values())]
    by_role = collections.Counter(r["role"] for r in rows.values())
    if max(by_role.values()) < 2:
        # one library of each kind: nothing to compare with, so no amber and no "0 cells differ"; its values in a fold
        kinds = [f"one {APP_NAMES.get(k.split()[0], k.split()[0])}{' 4K' if k.endswith(' 4K') else ''}"
                 for k in sorted(by_role)]
        what = kinds[0] if len(kinds) == 1 else ", ".join(kinds[:-1]) + " and " + kinds[-1]
        lone = ("<div class=ox><table class=matrix><tr><th>library</th>" + "".join(
            f"<th{' class=num' if k in MATRIX_NUM else ''}>{_e(lab)}</th>" for k, lab in cols) + "</tr>" + "".join(
            f"<tr><td class=lib>{_e(n)}</td>" + "".join(
                f"<td{' class=num' if k in MATRIX_NUM else ''}>{_e(_cell(rows[n]['m'].get(k)))}</td>" for k, _ in cols)
            + "</tr>" for n in sorted(rows)) + "</table></div>")
        return (f"<section id=matrix><h2>Settings matrix</h2><p class=mut>Nothing to compare: only {_e(what)} "
                "answered. The matrix compares libraries of the same kind (Radarr, Radarr 4K, Sonarr, Sonarr 4K)."
                f"</p><details class=hmore><summary>Their settings ({len(cols)})</summary>{lone}</details></section>"
                + render_coverage(rep, libs))
    out = ["<section id=matrix><h2>Settings matrix</h2>" + help_list(
        [Html("<span class=warn>Amber</span> is a value most of its kind don't have. It can be on purpose."),
         "\u2248 marks a setting its kind splits on evenly: no side is the odd one out, so only a side a check on "
         "this page flags is amber (hover names the libraries).",
         "The profile is the one most of the library's monitored titles use."],
        lead="One row per library, compared with the others of its kind (Radarr, Radarr 4K, Sonarr, Sonarr 4K).")]
    # a cell a check on this page flags (the library has that finding): amber even on an even split
    checks = {n: {str(f.get("check")) for f in v.get("findings") or [] if isinstance(f, dict)}
              for n, v in insts.items() if isinstance(v.get("findings"), list)}
    tie_libs = collections.defaultdict(list)
    for n_, r_ in sorted(rows.items()):
        for k_ in MATRIX_TIE_COLS:
            if k_ in r_["m"] and (r_["role"], k_) in ties:
                tie_libs[(r_["role"], k_)].append(n_)
    flagged = set()                      # the columns where some library stands out: the table shown first
    odd = split = 0
    trs = []
    # a phone gets one card per library with only the cells that stand out (a 17-column table doesn't fit)
    cards = []
    for n in sorted(rows, key=lambda x: (rows[x]["role"], x)):
        r = rows[n]
        tds = []
        diffs = []
        for k, lab in cols:
            v = r["m"].get(k)
            ref = maj.get((r["role"], k), v)
            bad = k in r["m"] and json.dumps(v, sort_keys=True) != json.dumps(ref, sort_keys=True)
            odd += bad
            tie = not bad and k in r["m"] and (r["role"], k) in ties
            split += tie
            flag = tie and bool(checks.get(n, set()) & set(MATRIX_CHECK.get(k, ())))
            txt = _e(_cell(v)) + (f" <span class=mut>({_e(r['m'].get('profile_share'))}%)</span>"
                                   if k == "profile" and r["m"].get("profile_share") not in (None, 100) else "")
            link = (MATRIX_PAGES.get(r["app"]) or {}).get(k)
            if (bad or tie) and link and r["ui"].startswith(("http://", "https://")):
                txt = ext_link(f"{r['ui'].rstrip('/')}/{link}", Html(txt))
            tl = tie_libs.get((r["role"], k)) or []
            hint = (f"most {r['role']} libraries: {_cell(ref)}" if bad else
                    (", ".join(tl[:-1]) + " and " + tl[-1] if len(tl) > 1 else f"{r['role']} libraries")
                    + " differ on this, and no value has a majority"
                    + (" (a check on this page flags this one)" if flag else "") if tie else "")
            mark = ("<span aria-hidden=true>\u2260 </span><span class=sr>differs: </span>" if bad else
                    "<span aria-hidden=true>\u2248 </span><span class=sr>split: </span>" if tie else "")
            tds.append(f"<td class='{'warn' if bad or flag else ''}{' num' if k in MATRIX_NUM else ''}' "
                       f"title='{_e(hint)}'>{mark}{txt}</td>")
            if bad or tie:
                diffs.append(f"<li><b>{_e(lab)}</b>: <span class={'warn' if bad or flag else 'mut'}>{mark}{txt}</span>"
                             f"<div class=mut>{_e(hint)}</div></li>")
            if bad or tie:
                flagged.add(k)
        trs.append((n, r, tds))
        cards.append(f"<div class=mxcard><b>{_e(n)}</b> <span class=mut>{_e(r['role'])}</span>"
                     + (f"<ul>{''.join(diffs)}</ul>" if diffs else
                        f"<p class=mut>The only {_e(APP_NAMES.get(r['role'].split()[0], r['role'].split()[0]) + r['role'][len(r['role'].split()[0]):])} library: nothing to compare it with.</p>"
                        if by_role[r["role"]] < 2 else
                        f"<p class=ok>Every setting matches the other {_e(r['role'])} libraries.</p>")
                     + ("<p class=mut>All other settings match.</p>" if diffs else "") + "</div>")
    def table(keep):
        return ("<div class=ox><table class=matrix><tr><th>library</th>" + "".join(
            f"<th{' class=num' if k in MATRIX_NUM else ''}>{_e(lab)}</th>" for k, lab in cols if k in keep) + "</tr>"
            + "".join(f"<tr><td class=lib>{_e(n)}<div class=mut>{_e(r['role'])}</div></td>" + "".join(
                td for (k, _), td in zip(cols, tds) if k in keep) + "</tr>" for n, r, tds in trs) + "</table></div>")
    every = {k for k, _ in cols}
    if flagged and len(flagged) < len(every):
        # the settings that differ first; the full grid (every setting, the matching ones too) one click away
        out.append(f"<p class='mut mxwide'>Only the {plural(len(flagged), 'setting')} where a library stands out.<br>The other "
                   f"{len(every) - len(flagged)} match within each kind.</p>" + table(flagged) +
                   f"<details class=hmore><summary>Every setting ({len(every)})</summary>{table(every)}</details>")
    else:
        out.append(table(every))
    out.append(f"<div class=mxphone>{''.join(cards)}</div><p class=mut>{plural(odd, 'cell')} {'differs' if odd == 1 else 'differ'} from their kind's majority"
               + (f".<br>{split} where libraries of a kind split evenly" if split else "") + ".</p></section>")
    return "".join(out) + render_coverage(rep, libs)


def render_coverage(rep, libs=None):
    """Apps → 4K and 1080p coverage: per 4K/1080p pair, the titles only one side has"""
    out = []
    cov = [c for c in _lst(rep.get("coverage")) if isinstance(c, dict)]
    # a pair with a library this check couldn't read has no counts of its own now: a gray line, not old numbers
    down = {str(n) for n in rep.get("unreachable") or [] if isinstance(n, str)}
    gone = [c for c in cov if str(c.get("uhd")) in down or str(c.get("hd")) in down]
    cov = [c for c in cov if not any(c is g for g in gone)]
    gone_p = "".join(
        f"<p class=mut>{_e(c.get('uhd'))} ↔ {_e(c.get('hd'))}: not compared, "
        f"{_e(c.get('uhd') if str(c.get('uhd')) in down else c.get('hd'))} couldn't be read.</p>" for c in gone)
    if gone and not cov:
        out.append(f"<section id=coverage><h2>4K and 1080p coverage</h2>{gone_p}</section>")
    if cov:
        out.append("<section id=coverage><h2>4K and 1080p coverage</h2><table><tr><th>pair</th><th>4K file, no 1080p</th>"
                   "<th>1080p file, no 4K</th></tr>")
        for c in cov:
            ex4 = coverage_titles_html(c, "4k", c.get("uhd"), 12, libs)
            exh = coverage_titles_html(c, "hd", c.get("hd"), 8, libs)
            out.append(f"<tr><td class=nw>{_e(c.get('uhd'))} ↔ {_e(c.get('hd'))}</td>"
                       f"<td><b>{_int(c.get('only_4k')):,}</b><div class=mut>{ex4}</div>"
                       f"{coverage_lookup_html(c, '4k', c.get('hd'), 12)}</td>"
                       f"<td><b>{_int(c.get('only_hd')):,}</b><div class=mut>{exh}</div>"
                       f"{coverage_lookup_html(c, 'hd', c.get('uhd'), 8)}</td></tr>")
            out.append(coverage_elsewhere_html(c, libs))
        out.append("</table>" + help_list(
            ["Matched by TMDb (movies) or TVDb (series) id. A title not found that way is looked up again by IMDb id, "
             "folder name, then title and year." if any("only_4k_lookup" in c for c in cov) else
             "Matched by TMDb (movies) or TVDb (series) id.",
             Html("A 4K library is paired with its 1080p one by name (radarr-4k ↔ radarr). Other names can be "
                  "paired in the <span title='Config file: fleet.pairs'>config file</span>."),
             "A 4K title with no 1080p copy plays only on 4K-capable clients, or by transcoding."]) + gone_p
                   + "</section>")
    return "".join(out)


def coverage_titles_html(c, side, lib, shown, libs=None):
    """Apps → 4K and 1080p coverage: one side's example titles, each a link to its title page where the report has
    the arr's id (only_4k_ids / only_hd_ids, in the titles' order) and the library is in the config, then "and N more"
    when the count is bigger than the names shown"""
    titles = _strs(c.get(f"only_{side}_titles"))
    ids = c.get(f"only_{side}_ids") if isinstance(c.get(f"only_{side}_ids"), list) else []
    parts = [title_link(t, lib, ids[i] if i < len(ids) else None, libs) for i, t in enumerate(titles[:shown])]
    rest = _int(c.get(f"only_{side}")) - len(parts)
    # 1.0.10 (36): one title a line, never a run-on list
    return ln_html(parts + ([f"<span class=mut>and {rest:,} more</span>"] if parts and rest > 0 else []))


def coverage_lookup_html(c, side, other, shown):
    """Apps → 4K and 1080p coverage: how the other library was searched for each example title (only_<side>_lookup,
    in the titles' order), folded, so a wrong "no 1080p" can be traced. A report from before 1.0.9 has none: nothing"""
    looks = c.get(f"only_{side}_lookup")
    titles = _strs(c.get(f"only_{side}_titles"))[:shown]
    if not isinstance(looks, list) or not titles:
        return ""
    idw = _e(c.get("matched_by") or ("TMDb" if c.get("app") != "sonarr" else "TVDb"))
    pairs = [(t, looks[i]) for i, t in enumerate(titles) if i < len(looks) and isinstance(looks[i], str) and looks[i]]
    # a title no way found is named once in a list under one line that says so; one with a hit shows each way on a line
    none = [t for t, lk in pairs if lookup_all_none(lk)]
    some = [(t, lk) for t, lk in pairs if not lookup_all_none(lk)]
    body = (f"<p class=mut>Not found by {idw} id, IMDb id, folder name, or title and year:</p>"
            f"<ul class=help>{''.join(f'<li>{_e(t)}</li>' for t in none)}</ul>" if none else "")
    if some:
        body += "<ul class=help>" + "".join(f"<li><span class=ln>{_e(t)}</span>{lookup_lines_html(lk)}</li>"
                                            for t, lk in some) + "</ul>"
    return (f"<details class=hmore><summary>How these were looked up</summary><p class=mut>Looked up in {_e(other)} "
            f"by {idw} id, then IMDb id, folder name, title and year.</p>" + body + "</details>")


def lookup_all_none(lk):
    """a coverage lookup line ("TMDb 70000: none; IMDb: none; folder: none; title and year: none") where no way found
    anything"""
    parts = [x for x in str(lk or "").split("; ") if x]
    return bool(parts) and all(x.rstrip().endswith(": none") for x in parts)


def lookup_lines_html(lk):
    """a coverage lookup line, one way (id, IMDb, folder, title and year) a line"""
    return "".join(f"<span class='mut ln'>{_e(x)}</span>" for x in str(lk or "").split("; ") if x)


def coverage_elsewhere_html(c, libs=None):
    """Apps → 4K and 1080p coverage: titles whose other copy is there under another entry (coverage()'s elsewhere):
    not counted as missing, listed with both entries and how they were matched. One of the two is probably the wrong
    movie or series in its arr"""
    rows = [e for e in _lst(c.get("elsewhere_titles")) if isinstance(e, dict)]
    if not rows:
        return ""
    n = max(_int(c.get("elsewhere")), len(rows))
    idw = _e(c.get("matched_by") or "TMDb")
    app = "Sonarr" if c.get("app") == "sonarr" else "Radarr"
    # 1.0.10 (36): each entry, then each way it was looked up, on its own line (span.ln), never one block
    items = "".join(
        f"<li><span class=ln>{title_link(e.get('uhd_title'), c.get('uhd'), e.get('uhd_id'), libs)} "
        f"<span class=mut>in {_e(c.get('uhd'))}, {idw} {_e(e.get('uhd_key'))}</span></span>"
        f"<span class=ln>{title_link(e.get('hd_title'), c.get('hd'), e.get('hd_id'), libs)} "
        f"<span class=mut>in {_e(c.get('hd'))}, {idw} {_e(e.get('hd_key'))}</span></span>"
        f"<span class='mut ln'>Found by:</span>{lookup_lines_html(e.get('how'))}</li>" for e in rows)
    if n > len(rows):                       # the report lists the first few: the rest are counted, not shown
        items += f"<li class=mut>and {n - len(rows):,} more</li>"
    return (f"<tr><td></td><td colspan=2><b>{_e(plural(n, 'title'))}</b> with the other copy under another entry"
            f"<p class=mut><span class=ln>Not counted above.</span><span class=ln>The two entries have different "
            f"{idw} ids.</span><span class=ln>One of them is probably matched to the wrong title: open both in {app} "
            "and fix the wrong one.</span></p>"
            f"<ul class=help>{items}</ul></td></tr>")


def config_library(n, i):
    """is this `instances` entry a library? arrtool loads every object there as one (and refuses a config whose entry
    is not an object, so a string "_comment" there is shown as nothing and never saved), so the page does too: a name
    starting "_" is a comment only when it isn't an object naming an app or address (a first start before 1.0.1 seeded
    archived appdata copies as "_archive-…" libraries; hiding them left them flagged on Apps and Setup with no
    Remove…)"""
    return isinstance(i, dict) and (not str(n).startswith("_") or bool(i.get("app") or i.get("url")))


def readonly_libraries(libs):
    """the Radarr and Sonarr libraries in the config set to Read only (protect mode), old copies left out: Changes
    and Apps say how many there are and why the plan never lists them. libs: Service.libs(). Not
    read_only_libs(cfg)[0] on purpose: that one is every Read only entry the audit skips (any app, old copies too);
    this one counts only what a plan could have listed, so a Lidarr (read-only by app, not by type) or an archived
    copy never shows in the count"""
    return sorted(str(n) for n, c in (libs or {}).items() if isinstance(c, dict) and c.get("mode") == "protect"
                  and c.get("app") in ("radarr", "sonarr") and not is_archived(n, libs))


def sc_line(text):
    """one fact for its own line of a summary card: a capital first letter and a full stop, the words as they are"""
    t = sentence(str(text or "").strip())
    return t if not t or t[-1] in ".!?:…" else t + "."


def sc_chips(names, cap=12):
    """names as a list of chips (the summary card pattern), never a sentence; past cap, "and N more" as a quiet chip"""
    names = [str(x) for x in names or []]
    more = f"<li><span class=chip>and {len(names) - cap} more</span></li>" if len(names) > cap else ""
    return ("<ul class=sc-chips>" + "".join(f"<li><span class=chip>{_e(x)}</span></li>" for x in names[:cap]) + more
            + "</ul>")


def readonly_note_html(names, where="changes"):
    """one line naming the Read only libraries (readonly_libraries) and why a page leaves them out or counts them
    apart, in the page's own name for the type (Settings → Libraries says "Read only"). where: "changes" (the plan
    leaves them out) or "apps" (counted among the apps checked; the fix buttons there still work on them, so the
    line never says they are not written)"""
    names = [str(x) for x in names or []]
    if not names:
        return ""
    n = len(names)
    one = n == 1
    their = "its" if one else "their"
    fix = (" To have Optimizearr manage one, change its type from Read only on "
           "<a href='/settings?tab=libraries'>Settings → Libraries</a>.")
    if where == "apps":
        # the summary card pattern: what it is, the names as chips, then one short line for each fact
        return (f"<div class=sc-block id=readonly-count><p>{plural(n, 'Radarr/Sonarr library', 'Radarr/Sonarr libraries')} "
                f"among them {'is' if one else 'are'} Read only:</p>{sc_chips(names)}"
                f"<p class=mut>Optimizearr never changes {their} formats, profiles or scores, so "
                f"<a href='/changes'>Changes</a> leaves {'it' if one else 'them'} out.</p>"
                f"<p class=mut>The fix buttons on this page still work on {'it' if one else 'them'} (each asks first).</p>"
                f"<p class=mut>{fix.strip()}</p></div>")
    # 1.0.10 (36): the names as chips, each fact a line of its own (Apps' pattern), never one sentence
    return (f"<div class=sc-block id=readonly><p>{plural(n, 'library', 'libraries')} {'is' if one else 'are'} set to "
            f"Read only and left out:</p>{sc_chips(names)}"
            f"<p class=mut>Optimizearr never changes {their} formats, profiles or scores.</p>"
            f"<p class=mut>{fix.strip()}</p></div>")


def is_archived(n, libs):
    """an old copy kept for reference: "archived": true in its config, or (the older way) a name starting _archive"""
    return bool(((libs or {}).get(n) or {}).get("archived")) or str(n).startswith("_archive")


def archived_down(rep):
    """the old copies (is_archived) the last app check could not reach, from fleet_archived_apart's rep["archived"]:
    the one list Apps offers Stop checking… from and the press is checked against"""
    arch = (rep or {}).get("archived") if isinstance((rep or {}).get("archived"), dict) else {}
    return [str(k) for k, v in arch.items() if isinstance(v, dict) and v.get("down")]


def stop_checking_ok(n, libs, unreachable):
    """Stop checking is offered for a library in the config that the last check could not reach and that is marked
    as an old copy (is_archived)"""
    return n in (libs or {}) and n in (unreachable or []) and is_archived(n, libs)


_FOLD_SEC_RX = re.compile(r"<section([^>]*)><h2>(.*?)</h2>(.*?)</section>", re.S)


def as_folds(html, open_=False):
    """sections a renderer built as plain <section><h2>…</h2>…</section> (not nested), each made a fold_section with
    the same id and class. open_: True, False, or a function of the section's id -> whether it starts open"""
    def one(m):
        attrs, title, body = m.group(1), m.group(2), m.group(3)
        ida = re.search(r"\bid=['\"]?([\w-]+)", attrs)
        cls = re.search(r"\bclass=['\"]?(\w+)", attrs)
        sid = ida.group(1) if ida else ""
        op = open_(sid) if callable(open_) else open_
        return fold_section(sid, title, body, open_=bool(op), cls=cls.group(1) if cls else "")
    return _FOLD_SEC_RX.sub(one, html or "")


FLEET_DISK_LINK = "<p class=sc-foot>Disk space is on <a href='/storage#disk'>Storage</a>.</p>"

# an archived copy that answers: one phrase, whether it was read with the others or apart (7.20)
ARCHIVED_OK_WORDS = "answers · nothing to do"
ARCHIVED_HOW = ("<p class=mut>A library is an archived copy when its name starts with _archive (an old appdata copy "
                "added on a first start before 1.0.1) or it is marked archived in the config file. It is read but "
                "never counted as a problem. To drop one, use its Remove… on <a href='/settings?tab=libraries'>"
                "Settings → Libraries</a>.</p>")


def fleet_lib_href(n):
    """Apps → a library's "details ↓": ?open= unfolds its fold (render_fleet's open_lib) and #i- scrolls to it. The
    fragment is percent-encoded too (a browser decodes it before matching the id), so a name with a space or # still
    lands on its fold"""
    n = str(n)
    return "/apps?" + urllib.parse.urlencode({"open": n}) + "#i-" + urllib.parse.quote(n, safe="")


# where the arrs keep their log files (Radarr, Sonarr and the other arrs alike)
ARR_LOGS_PATH = "/system/logs/files"


def unread_logs_link(n, err, cfg, ui=""):
    """Apps → Couldn't read: a library that answered with an error of its own gets "Open <name>'s logs ↗" (its address
    from the config, else the address the app check tried it at (the fleet report's unreachable_ui, for an Unraid
    connection whose config has no url); never from the error or a request); "" otherwise"""
    if error_words(err, lib=str(n)).kind not in ("apperror", "appdb", "applocked", "appdisk"):
        return ""
    inst = ((cfg or {}).get("instances") or {}).get(n) if isinstance((cfg or {}).get("instances"), dict) else None
    url = str((inst or {}).get("url") or "").strip() if isinstance(inst, dict) else ""
    url = arrtool.link_base(re.sub(r"/api(?:/v\d+)?/?\Z", "", url or str(ui or "").strip()))
    if not url.startswith(("http://", "https://")):
        return ""
    return " <span class=fixline>" + ext_link(url + ARR_LOGS_PATH, f"Open {n}'s logs") + "</span>"


def scorecard_acted_over(rep, acted):
    """the scorecard with the priorities set since it ran (Set the suggested priorities…, Set priority to 50 (lowest)…, an
    Undo: acted is Service.ix_acted, by Prowlarr id): each row shows its new priority, "set just now" and no arrow,
    until the next scorecard reads Prowlarr again. Ids map to names through the scorecard's own indexer_health rows"""
    made = local_dt(rep.get("at"))
    ih_ = rep.get("indexer_health") if isinstance(rep.get("indexer_health"), dict) else {}
    pids = {str(x.get("name")): x.get("id") for x in ih_.get("rows") or [] if isinstance(x, dict)
            and isinstance(x.get("id"), int) and not isinstance(x.get("id"), bool)} \
        if isinstance(ih_.get("rows"), list) else {}
    ix = []
    for r in rep.get("indexers") or []:
        a = (acted or {}).get(pids.get(str(r.get("indexer")))) if isinstance(r, dict) else None
        if not (isinstance(a, tuple) and len(a) == 3 and a[1] == "indexer-priority" and str(a[2]).isdigit()) \
                or int(a[2]) == r.get("priority"):
            # back to the number the scorecard read (an Undo): the row is as it was, arrow and all
            ix.append(r)
            continue
        try:
            fresh = not (made and made.replace(tzinfo=None) >= a[0].replace(tzinfo=None))
        except (AttributeError, TypeError):
            fresh = True
        ix.append(dict(r, priority=int(a[2]), set_now=True) if fresh else r)
    return dict(rep, indexers=ix)


def ix_acted_over(rep, acted):
    """the Apps check's report with the indexer buttons pressed since it ran laid over it (Disable… and Lower its
    priority… read their change back from Prowlarr): the Indexers and Apps pages say what is true now, not what the
    last check saw. A press older than the report is already in it"""
    pr = rep.get("prowlarr") if isinstance(rep, dict) and isinstance(rep.get("prowlarr"), dict) else None
    ih = pr.get("indexer_health") if pr and isinstance(pr.get("indexer_health"), dict) else None
    if not ih or not isinstance(ih.get("rows"), list):
        return rep
    made = local_dt(rep.get("at"))
    rows = []
    for r in ih["rows"]:
        a = acted.get(r.get("id")) if isinstance(r, dict) and isinstance(r.get("id"), int) else None
        try:
            fresh = a and not (made and made.replace(tzinfo=None) >= a[0].replace(tzinfo=None))
        except (AttributeError, TypeError):
            fresh = bool(a)
        if not fresh:
            rows.append(r)
            continue
        _, do, v = a
        r = dict(r)
        if do == "indexer-disable":
            r["enable"] = v == "on"
            if v == "off":
                r["flags"], r["disabled_till"] = [], None
            r["acted"] = "turned off just now" if v == "off" else "turned back on just now"
        else:
            r["priority"], r["acted"] = int(v), f"priority set to {v} just now"
        rows.append(r)
    out = dict(rep)
    # the findings' refs too, so a press since the check (Disable…) makes a failing indexer a note with no Retest…
    now_on = {r.get("id"): r.get("enable") for r in rows if isinstance(r, dict) and r.get("acted")}
    fs = []
    for f in pr.get("findings") or [] if isinstance(pr.get("findings"), list) else []:
        ref = f.get("ref") if isinstance(f, dict) and isinstance(f.get("ref"), dict) else None
        if ref and ref.get("indexer") in now_on and isinstance(now_on[ref["indexer"]], bool):
            f = dict(f, ref=dict(ref, enable=now_on[ref["indexer"]]))
        fs.append(f)
    out["prowlarr"] = dict(pr, indexer_health=dict(ih, rows=rows), findings=fs)
    return out


def _indexer_needs_look(r):
    return bool(r.get("enable") and (r.get("disabled_till") or r.get("flags")))


_TAGS_MSG_RX = re.compile(r"(?P<ix>.+?) is tagged (?P<tags>.+?) for some apps, but also syncs to every untagged app: "
                          r"(?P<apps>.+)\Z", re.S)


def _tags_group_rows(fs):
    """Prowlarr's indexer-tags findings (arrtool keeps one per indexer) with the same tags and the same untagged apps
    folded into one row (whatever tags each indexer has): one cause, its steps in order, the indexers in a fold. Every other finding as it was"""
    groups, out = {}, []
    for f in fs:
        m = _TAGS_MSG_RX.match(str(f.get("msg") or "")) if f.get("check") == "prowlarr-tags" else None
        if not m:
            out.append(f)
            continue
        apps = _strs(f.get("names")) if isinstance(f.get("names"), list) and f.get("names") else \
            [a.strip() for a in m.group("apps").split(",") if a.strip()]
        k = tuple(apps)                       # the same apps without a tag: one cause, whatever each indexer's tags
        if k not in groups:
            groups[k] = (f, [], [])
            out.append(k)
        groups[k][1].append(m.group("ix"))
        groups[k][2].extend(t for t in m.group("tags").split(", ") if t not in groups[k][2])
    rows = []
    for x in out:
        if not isinstance(x, tuple):
            rows.append(x)
            continue
        f, ixs, tags = groups[x]
        apps, tags = x, ", ".join(tags)
        if len(apps) == 1:
            # 1.1.3 (APPS-6): one app without a tag is one small job, not a tag for every app
            app = str(apps[0])
            f = dict(f, fix="Give it a tag: Prowlarr → Settings → Apps", steps=[
                f"In Prowlarr, add a new tag (such as {re.sub(r'[^a-z0-9]+', '-', app.lower()).strip('-') or 'other'}) "
                f"to each indexer {app} should keep.",
                f"In Settings → Apps, give {app} that same tag. It then gets those indexers only.",
                "Press Check again (top right of this page)."])
        if len(ixs) == 1:
            rows.append(f)
            continue
        # 1.0.10 (36): the untagged apps are the finding's names, so the page lists them one a line
        rows.append(dict(f, msg=f"Prowlarr sends {len(ixs)} indexers tagged {tags} to every app that has no tag too, "
                                f"because an app with no tag gets every indexer. The {plural(len(apps), 'app')} "
                                f"with no tag: {', '.join(apps[:12])}" + (f" and {len(apps) - 12} more" if len(apps) > 12
                                                                          else "") + ".",
                         names=list(apps[:12]),
                         fix=f["fix"] if len(apps) == 1 else "Tag the apps: Prowlarr → Settings → Apps",
                         steps=f["steps"] if len(apps) == 1 else [
                                f"Decide which apps should get the indexers tagged {tags}.",
                                "In Prowlarr → Settings → Apps, give each of those apps the tag "
                                + (f"{tags}." if ", " not in tags else "it needs."),
                                "Give every other app its own tag, and that tag to the indexers it should keep.",
                                "Press Check again (top right of this page)."],
                         fold=(f"The {len(ixs)} indexers", ixs)))
    return rows


def prowlarr_display_rows(pr):
    """Prowlarr's rows on Apps, the one list its section shows and its counts come from: its own health (an optional
    note like Allowed Hosts left out: allowed_hosts_note says it once), then the findings. A missing definition is
    one row per indexer with one severity: an error while the indexer is on, a note (it can be deleted) while it is
    off; Prowlarr's own message naming them is left out when those rows cover it, and is a note when every indexer it
    names is off. An indexer failing while turned off (a report from before the check skipped it, or turned off from
    this page since) is a note with no Retest…. The same indexer-tags cause is one row (_tags_group_rows)"""
    pr = pr if isinstance(pr, dict) else {}
    on = prowlarr_indexers_on(pr)
    fs = [f for f in pr.get("findings") or [] if isinstance(f, dict)] if isinstance(pr.get("findings"), list) else []
    covered = set()
    rows_f = []
    for f in fs:
        f = dict(f)
        ref = f.get("ref") if isinstance(f.get("ref"), dict) else {}
        if f.get("check") == "prowlarr-definition":
            m = re.match(r"(.+?) has no definition\b", str(f.get("msg") or ""))
            nm = m.group(1) if m else ""
            covered.add(nm)
            live = on.get(nm, ref.get("enable"))
            if not isinstance(live, bool):           # an older or partial report: the message says, or keep the finding
                msg = str(f.get("msg") or "")
                live = True if "and is enabled" in msg else False if "(disabled)" in msg else None
            if live is not None:
                f["sev"] = "error" if live else "info"
            if live is False:
                f["msg"] = f"{nm}: turned off, and Prowlarr no longer has its definition. Nothing searches it. It can be deleted." \
                    if nm else f.get("msg")
        elif f.get("check") == "prowlarr-failing":
            m = re.match(r"(.+?) has been failing\b", str(f.get("msg") or ""))
            if (m and on.get(m.group(1)) is False) or ref.get("enable") is False:
                f["sev"] = "info"
                f["msg"] = str(f.get("msg") or "") + ". It is turned off now: nothing to do."
                f["fix"], f["ref"] = "", None            # no indexer id: no Retest…
                f["means"] = "Turned off, so nothing searches it and it can't slow searches down."
        rows_f.append(f)
    he = []
    for h in pr.get("health") or [] if isinstance(pr.get("health"), list) else []:
        if not isinstance(h, dict) or h.get("type") not in ("error", "warning") or health_is_note(h):
            continue
        if h.get("source") == "IndexerNoDefinitionCheck":
            names = arrtool.prowlarr_nodef([h])
            if names and names <= covered:
                continue                                        # its indexers have a row each below
            if nodef_all_off(h, on):
                h = dict(h, type="info")
        elif update_waits(h):
            h = dict(h, type="info")
        he.append(h)
    rows = _health_rows(he, pr.get("ui"), "prowlarr") + _tags_group_rows(rows_f)
    rows.sort(key=lambda f: SEV_ORDER.get(f.get("sev"), 9) if isinstance(f.get("sev"), str) else 9)
    return rows


def sev_counts(rows):
    """(problems, warnings, notes) of findings rows, the one way Apps counts a section"""
    sev = [str(f.get("sev")) for f in rows if isinstance(f, dict)]
    bad = sum(1 for x in sev if x in ("danger", "error"))
    warn = sum(1 for x in sev if x in ("warn", "warning"))
    return bad, warn, len(sev) - bad - warn


def sev_count_words(bad, warn, notes=0):
    return ", ".join([plural(bad, "problem")] * bool(bad) + [plural(warn, "warning")] * bool(warn)
                     + [plural(notes, "note")] * bool(notes))


def allowed_hosts_note(rep, libs=None):
    """the apps whose own health says Allowed Hosts isn't set (NOTE_HEALTH), as one line for all of them: optional
    hardening, said once, never a warning. "" when none"""
    names, uis = [], {}
    for n, v in sorted((rep.get("instances") or {}).items()):
        if isinstance(v, dict) and not is_archived(n, libs) and isinstance(v.get("health"), list) and \
                any(health_is_note(h) for h in v["health"]):
            names.append(str(n))
            uis[str(n)] = str(v.get("ui") or "")
    pr = prowlarr_set_up(rep)
    if pr and any(health_is_note(h) for h in pr.get("health") or [] if isinstance(pr.get("health"), list)):
        names.append("Prowlarr")                  # never its container's name (7.F14)
        uis["Prowlarr"] = str(pr.get("ui") or "")
    if not names:
        return ""
    # an address not on the list is refused, ours included: the ones this page calls them by (an IP address too)
    hosts = sorted({h for h in (arrtool.address_host(uis[n]) for n in names) if h})
    keep = (f"<p>If you set it, put {' and '.join(_e(h) for h in hosts)} on the list too: Optimizearr calls "
            f"{'it' if len(names) == 1 else 'them'} by {'that name' if len(hosts) == 1 else 'those names'}, and is "
            "refused if it is missing.</p>" if hosts else
            "<p>If you set it, put the host in each app's address on Settings → Libraries on the list too, or "
            "Optimizearr is refused.</p>")
    total = len([n for n in (rep.get("instances") or {}) if not is_archived(n, libs)]) + bool(pr and not pr.get("error"))
    unread = bool([n for n in rep.get("unreachable") or [] if not is_archived(n, libs)])
    checked = " checked" if unread else ""             # an app that couldn't be read isn't counted either way
    who = (f"all {len(names)} apps{checked}" if len(names) == total and len(names) > 1 else
           f"{plural(len(names), 'app')} of {'the ' if unread else ''}{total}{checked}" if total > len(names) else
           "1 app")
    # optional, so quiet and apart from the real findings (the summary card's quiet block)
    return (f"<div class=sc-quiet id=allowed-hosts><p>Optional, on {who}: Allowed Hosts isn't set, so "
            f"{'it answers' if len(names) == 1 else 'each answers'} to any host name.</p>"
            "<p>Setting Allowed Hosts (each app's Settings → General) limits that. Not a problem, and not counted "
            "here.</p>" + keep + (f"<details class=hmore><summary>Open each app's Settings → General ↗ ({len(names)})"
                           "</summary><p class=mut>"
                           # each app's own Settings → General, as every app's Open link (Lidarr's too: 3.F38)
                           + ", ".join(ext_link(uis[n].rstrip("/") + "/settings/general", n) if uis.get(n) else _e(n)
                                       for n in names) + "</p></details>") + "</div>")


def fleet_client_rows(rep):
    """1.1.3 (APPS-1): the Apps check's download clients, each with every finding about it: its own row's, and
    qBittorrent's settings check ("qbit" in the report), which no page showed. A finding of several qBittorrents
    starts with its server's name; one without a row gets a row of its own"""
    rep = rep if isinstance(rep, dict) else {}
    rows = [dict(r, findings=[f for f in r["findings"] if isinstance(f, dict)]
                 if isinstance(r.get("findings"), list) else [])
            for r in rep.get("download_clients") or [] if isinstance(r, dict)] \
        if isinstance(rep.get("download_clients"), list) else []
    qb = rep.get("qbit") if isinstance(rep.get("qbit"), dict) else {}
    fs = [f for f in qb.get("findings") or [] if isinstance(f, dict)] if isinstance(qb.get("findings"), list) else []
    if not fs:
        return rows
    mine = [r for r in rows if r.get("kind") == "qbit"]
    if not mine:
        mine = [{"kind": "qbit", "client": "qBittorrent", "ok": True, "version": qb.get("version"),
                 "connection": qb.get("connection_status"), "findings": [], "counts": False}]
        rows += mine
    for f in fs:
        r = next((r for r in mine if len(mine) > 1 and str(f.get("msg") or "").startswith(f"{r.get('client')}: ")),
                 mine[0])
        r["findings"].append(f)
    return rows


def client_sevs(rep):
    """[(client, problems, warnings)] of the download clients that answered and have some: what Apps, Status and the
    menu count (one thing each)"""
    return [(str(r.get("client") or "A download client"), b, w) for r in fleet_client_rows(rep) if r.get("ok")
            for b, w, _n in (sev_counts(r["findings"]),) if b or w]


UPLOAD_CAP_ID = "client:upload-cap:"             # + the cap: "It's on purpose", kept with the hidden To fix rows


def upload_cap(rep):
    """the upload cap the last Apps check found in qBittorrent (KiB/s), or None. A report from before 1.1.3 has the
    number in its words only"""
    for r in fleet_client_rows(rep):
        for f in r["findings"]:
            if f.get("check") == "qbit-upload":
                ref = f.get("ref") if isinstance(f.get("ref"), dict) else {}
                m = re.search(r"capped at (\d{1,6}) KiB/s", str(f.get("msg") or ""))
                return max(1, ref["kib"] if _is_int(ref.get("kib")) else int(m.group(1))) if m or \
                    _is_int(ref.get("kib")) else None
    return None


def _fleet_problems(rep, libs):
    """[(anchor, text)] for the Apps summary strip: each library, Prowlarr, indexer, client and other app that needs a
    look, with the section anchor that shows it"""
    out = []
    if rep.get("unreachable"):
        out.append(("unreachable", "couldn't be read: " + ", ".join(str(n) for n in rep["unreachable"])))
    for r in fleet_summary(rep)["rows"]:
        if is_archived(r["instance"], libs) and not r["health_errors"] and not r["danger"]:
            continue
        # the one count per library: the app's own health (notes left out) and Optimizearr's checks together, the
        # numbers its row and its fold say too
        words = sev_count_words(len(r["health_errors"]) + r["danger"], r["health_warnings"] + r["warn"])
        if words:
            out.append((f"i-{r['instance']}", f"{r['instance']}: {words}"))
    pr = prowlarr_set_up(rep)
    if pr and pr.get("error"):
        out.append(("prowlarr", "Prowlarr: not read"))
    elif pr:
        b_, w_, _n = sev_counts(prowlarr_display_rows(pr))
        if b_ or w_:
            out.append(("prowlarr", "Prowlarr: " + sev_count_words(b_, w_)))
    # flagged indexers are not a row here (M28): Indexers has its own sidebar badge, and the summary line names them
    # once, in amber, with a link there (apps_look's third value)
    for c in rep.get("download_clients") or [] if isinstance(rep.get("download_clients"), list) else []:
        if isinstance(c, dict) and not c.get("ok"):
            out.append(("clients", f"{c.get('client')}: not read"))
    out += [("clients", f"{c}: {sev_count_words(b, w)}") for c, b, w in client_sevs(rep)]
    br = rep.get("cloudflare") if isinstance(rep.get("cloudflare"), dict) else None
    if br and (br.get("error") or br.get("backoff")):
        out.append(("other-apps", "Cloudflare cache: " + ("not read" if br.get("error") else "backing off")))
    return out


def apps_tally(rep, libs):
    """live review 2026-12-21 (system-2): what Apps' "N things to look at" holds, in warnings: -> {"libs": libraries
    with something, "lib_bad", "lib_warn", "pr_bad", "pr_warn", "other": other apps}. The same per-library and Prowlarr
    numbers _fleet_problems puts in the summary and the table rows (each app counts once in N; these count inside)"""
    t = {"libs": 0, "lib_bad": 0, "lib_warn": 0, "pr_bad": 0, "pr_warn": 0, "other": 0}
    if not rep:
        return t
    for a, _t in _fleet_problems(rep, libs):
        if not str(a).startswith(("i-", "prowlarr")):
            t["other"] += 1
    for r in fleet_summary(rep)["rows"]:
        if is_archived(r["instance"], libs) and not r["health_errors"] and not r["danger"]:
            continue
        b_, w_ = len(r["health_errors"]) + r["danger"], r["health_warnings"] + r["warn"]
        if b_ or w_:
            t["libs"] += 1
            t["lib_bad"] += b_
            t["lib_warn"] += w_
    pr = prowlarr_set_up(rep)
    if pr and not pr.get("error"):
        t["pr_bad"], t["pr_warn"], _n = sev_counts(prowlarr_display_rows(pr))
    return t


def apps_tally_words(t):
    """apps_tally in a few words: "12 warnings in 8 libraries, 2 warnings in Prowlarr" ("" when it holds none)"""
    parts = []
    if t.get("libs"):
        parts.append(f"{sev_count_words(t['lib_bad'], t['lib_warn'])} in "
                     f"{plural(t['libs'], 'library', 'libraries')}")
    if t.get("pr_bad") or t.get("pr_warn"):
        parts.append(f"{sev_count_words(t['pr_bad'], t['pr_warn'])} in Prowlarr")
    if t.get("other"):
        parts.append(plural(t["other"], "other app"))
    return ", ".join(parts)


def fleet_tasks_note(rep, libs):
    """Tasks' Apps check row: its result in Apps' own count (live review 2026-12-21, system-2: "19 warnings across 13
    libraries" beside an Apps badge of 11 read as lost findings; the re-check: "19 warnings across 13 apps read" beside
    Apps' "20 warnings … 3 warnings" still did). render_jobs shows this line in place of the check's own count line,
    which goes in its hover title"""
    if not rep:
        return ""
    probs = _fleet_problems(rep, libs)
    if not probs:
        return ""
    tw = apps_tally_words(apps_tally(rep, libs))
    return ("<div class=mut title='{raw}Apps counts each app once, and inside them the warnings of its Radarr/Sonarr "
            "libraries and Prowlarr.'>On Apps: "
            f"<a href='/apps#look'>{plural(look_count(probs, rep.get('unreachable')), 'thing')} to look at</a>"
            + (f" ({_e(tw)})" if tw else "") + "</div>")


PROWLARR_NOT_SET_UP = ("<p class=mut>Prowlarr: not set up (optional). Add its address on <a href='/settings?"
                       "tab=integrations&amp;open=prowlarr#int-prowlarr'>Settings → Integrations</a> and its key "
                       "on <a href='/settings?tab=keys'>Settings → Keys</a>. Its indexers' health then shows "
                       "here.</p>")


def prowlarr_set_up(rep):
    """the fleet report's Prowlarr block, or {} when Prowlarr isn't set up at all (an optional app that isn't
    there is not a thing to look at, nor an error)"""
    pr = (rep or {}).get("prowlarr") if isinstance((rep or {}).get("prowlarr"), dict) else {}
    return {} if str(pr.get("error") or "").startswith("no Prowlarr found") else pr


def indexers_to_look(rep):
    """how many of Prowlarr's indexers need a look: the number Indexers shows (its sidebar badge, Status' Apps tile)"""
    pr = (rep or {}).get("prowlarr") if isinstance((rep or {}).get("prowlarr"), dict) else {}
    ih = pr.get("indexer_health") if isinstance(pr.get("indexer_health"), dict) else {}
    return sum(1 for r in ih.get("rows") or [] if isinstance(r, dict) and _indexer_needs_look(r)) \
        if isinstance(ih.get("rows"), list) else 0


def indexers_to_look_names(rep):
    """the names of the indexers indexers_to_look counts, in Indexers' order"""
    pr = (rep or {}).get("prowlarr") if isinstance((rep or {}).get("prowlarr"), dict) else {}
    ih = pr.get("indexer_health") if isinstance(pr.get("indexer_health"), dict) else {}
    rows = ih.get("rows") if isinstance(ih.get("rows"), list) else []
    return [str(r.get("name") or "?") for r in rows if isinstance(r, dict) and _indexer_needs_look(r)]


FLEET_SUMMARY_SHOWN = 8       # the Apps summary's rows before "N more"
FLEET_SUMMARY_ALL = 12        # up to this many rows, every one shows (a fold of one or two rows hides more than it saves)


def fleet_summary_table(probs, rep):
    """the Apps summary's things to look at as a short table, one row per app (each library not reachable its own
    row, first), its name linking to its section; past FLEET_SUMMARY_SHOWN rows the rest fold under "N more" """
    rows = []
    errs = rep.get("connect_errors") if isinstance(rep.get("connect_errors"), dict) else {}
    for a, t in probs:
        # a library's own fold opens on the way there (?open=, as its "details ↓")
        href = a if a.startswith("/") else fleet_lib_href(a[2:]) if a.startswith("i-") else "#" + a
        if a == "unreachable":
            for n in rep.get("unreachable") or []:
                rows.append((0, str(n), unread_kind(errs.get(n)), href, "bad"))
            continue
        name, sep, what = t.partition(": ")
        if not sep:                                   # "2 indexers to look at"
            name, what = ("Indexers", t) if "indexer" in t else (t, "")
        cls = "bad" if re.search(r"problem|not read", what) else "warn"
        rows.append((1 if cls == "bad" else 2, name, what, href, cls))
    if not rows:
        return ""
    rows.sort(key=lambda r: r[0])
    tr = lambda r: (f"<tr><td><a href='{_e(r[3])}'>{_e(r[1])}</a></td>"  # noqa: E731
                    f"<td class={r[4]}>{_e(r[2])}</td></tr>")
    head, rest = (rows, []) if len(rows) <= FLEET_SUMMARY_ALL else (rows[:FLEET_SUMMARY_SHOWN], rows[FLEET_SUMMARY_SHOWN:])
    # the fold says the worst of what it holds, in that color (rows are sorted, so a problem there is rare)
    worst = "bad" if any(r[4] == "bad" for r in rest) else "warn"
    return ("<table class=fsum><tr><th>app</th><th>to look at</th></tr>" + "".join(tr(r) for r in head)
            + "</table>" + (f"<details class=hmore><summary>{len(rest)} more <span class={worst}>("
                            + ("with a problem" if worst == "bad" else "warnings") + ")</span></summary>"
                            "<table class=fsum>" + "".join(tr(r) for r in rest) + "</table></details>" if rest else ""))


def unread_kind(err):
    """why a library couldn't be read, in a few words: "appdata folder gone", "answered with an error" (it answered:
    HTTP 4xx/5xx, so it runs and the address is right) or "not answering" """
    err = str(err or "")
    if "appdata folder is gone" in err:
        return "appdata folder gone"
    if re.match(r"(GET |POST )?\S*\s*HTTP \d{3}", err) or re.search(r"\bHTTP [45]\d\d\b", err):
        return "answered with an error"
    return "not answering"


def look_count(probs, unreachable=None):
    """how many things Apps lists to look at: one per app (each library not reachable counts on its own, as it has its
    own row in the Apps summary), so its heading, its sidebar badge and Status' Apps tile say the same number"""
    n = sum(1 for a, _ in probs if str(a) != "unreachable")
    return n + (len(unreachable or []) or 1 if any(str(a) == "unreachable" for a, _ in probs) else 0)


def look_names(probs, unreachable=None):
    """the names of the things look_count counts, in its order: each app by name (a library not reachable each on its
    own), as the Apps summary's table names them"""
    out = []
    for a, t in probs or []:
        if str(a) == "unreachable":
            out += [str(n) for n in unreachable or []] or ["a library not reachable"]
            continue
        name, sep, _what = str(t).partition(": ")
        if str(a).startswith("i-"):
            name = str(a)[2:]
        elif not sep:
            name = "Indexers" if "indexer" in str(t) else str(t)
        out.append(name)
    return out


def apps_look(rep, libs):
    """-> (things to look at on Apps, is any of them an error, indexers to look at): one count for the Apps page's
    header, its sidebar badge and Status' Apps tile"""
    if not rep:
        return [], False, 0
    probs = _fleet_problems(rep, libs)
    fl = fleet_summary(rep)
    pr = prowlarr_set_up(rep)
    bad = bool(rep.get("unreachable") or fl.get("clients_down") or pr.get("error") or
               any(b for _c, b, _w in client_sevs(rep)) or
               (fl.get("prowlarr") or {}).get("health_errors") or (fl.get("cloudflare") or {}).get("error") or
               any((r["health_errors"] or r["danger"]) for r in fl["rows"]))
    return probs, bad, indexers_to_look(rep)


# C3/C21 (1.0.8): the Apps page's sort and filters, each an allow-listed value (anything else is the default)
APPS_SORTS = ("library", "version", "state")
APPS_SEVS = {"problems": "Problems", "warnings": "Warnings", "ok": "OK"}
APPS_KINDS = {"radarr": "Radarr", "sonarr": "Sonarr"}
APPS_PSEV = {"warn": "Warnings", "info": "Notes"}
APPS_PSEV_ALL = "all"        # 1.1.2 (F5-5): Prowlarr opens on its warnings; "all" is the Every finding pill


def apps_view(q):
    """the request's sort and filters for Apps -> {sort, dir, sev, app, psev}, each one of its allowed values or the
    default ("" / None): never a value from the request as it was"""
    q = q if isinstance(q, dict) else {}
    sort = q.get("sort") if q.get("sort") in APPS_SORTS else None
    return {"sort": sort, "dir": "desc" if sort and q.get("dir") == "desc" else "asc",
            "sev": q.get("sev") if q.get("sev") in APPS_SEVS else "",
            "app": q.get("app") if q.get("app") in APPS_KINDS else "",
            "psev": q.get("psev") if q.get("psev") in APPS_PSEV or q.get("psev") == APPS_PSEV_ALL else ""}


def apps_href(view, **kw):
    """/apps with the view's sort and filters, kw changing some (None: dropped)"""
    p = {"sort": view.get("sort"), "dir": view.get("dir") if view.get("sort") else None, "sev": view.get("sev"),
         "app": view.get("app"), "psev": view.get("psev")}
    p.update(kw)
    if not p.get("sort"):
        p["dir"] = None
    return page_url("/apps", **p)


def _apps_row_sev(r):
    bad = len(r["health_errors"]) + r["danger"]
    warn = r["health_warnings"] + r["warn"]
    return "problems" if bad else "warnings" if warn else "ok"


def apps_lib_rows(rows, view):
    """the Radarr and Sonarr rows the view shows, in its order (state: problems, then warnings, then OK)"""
    out = [r for r in rows if (not view["sev"] or _apps_row_sev(r) == view["sev"])
           and (not view["app"] or r.get("app") == view["app"])]
    if view["sort"] == "library":
        out.sort(key=lambda r: str(r["instance"]).lower())
    elif view["sort"] == "version":
        out.sort(key=lambda r: (str(r.get("app") or ""), [int(x) if x.isdigit() else 0
                                                          for x in str(r.get("version") or "").split(".")]))
    elif view["sort"] == "state":
        rank = {"problems": 0, "warnings": 1, "ok": 2}
        out.sort(key=lambda r: (rank[_apps_row_sev(r)], str(r["instance"]).lower()))
    if view["sort"] and view["dir"] == "desc":
        out.reverse()
    return out


def _apps_pills(view, label, cur, opts, key, anchor, every="All", every_value=""):
    """one row of filter pills: every ("All states"), then each allowed value. every_value: the value the every pill
    sends ("" drops the key)"""
    return (f"<div class='qf sub' role=navigation aria-label='{_e(label)}'>"
            + "".join(f"<a href='{_e(apps_href(view, **{key: v or None}) + anchor)}'"
                      f"{' aria-current=page' if v == cur else ''}>{_e(w)}</a>"
                      for v, w in [(every_value, every)] + list(opts.items()))
            + "</div>")


def apps_lib_filters(view, rows, unread=()):
    """the libraries table's filter pills (state, app) and a line when a filter hides rows"""
    kinds = {k: w for k, w in APPS_KINDS.items() if any(r.get("app") == k for r in rows)}
    out = "<div class=appsf>" + _apps_pills(view, "State", view["sev"], APPS_SEVS, "sev", "#arrs", "All states") \
        + (_apps_pills(view, "App", view["app"], kinds, "app", "#arrs", "All apps") if len(kinds) > 1 else "") + "</div>"
    if view["sev"] or view["app"]:
        n = len(apps_lib_rows(rows, view)) + (len(unread) if view["sev"] in ("", "problems") and not view["app"]
                                              else 0)
        out += (f"<p class=mut>{n} of {plural(len(rows) + len(unread), 'library', 'libraries')} shown. "
                f"<a href='{_e(apps_href(view, sev=None, app=None))}#arrs'>Show all</a></p>")
    return out


def apps_prowlarr_rows(prows, view):
    """Prowlarr's findings as Apps lists them: problems, then warnings, then notes (C21), only the view's severity"""
    order = {"danger": 0, "error": 0, "warn": 1, "warning": 1, "info": 2}
    out = [f for f in prows if view["psev"] in ("", APPS_PSEV_ALL) or (
        (order.get(str(f.get("sev")), 2) < 2) == (view["psev"] == "warn"))]
    return sorted(out, key=lambda f: order.get(str(f.get("sev")), 2))


def apps_prowlarr_filters(view, prows):
    """Prowlarr's severity pills, only when it has both warnings and notes"""
    order = {"danger": 0, "error": 0, "warn": 1, "warning": 1, "info": 2}
    kinds = {order.get(str(f.get("sev")), 2) < 2 for f in prows}
    if len(kinds) < 2 and view["psev"] in ("", APPS_PSEV_ALL):
        return ""
    return _apps_pills(view, "Severity", view["psev"] or APPS_PSEV_ALL, APPS_PSEV, "psev", "#prowlarr", "Every finding",
                       APPS_PSEV_ALL)


def apps_versions(rows):
    """{app: Counter(version)} over the libraries table's rows (Radarr and Sonarr)"""
    out = {}
    for r in rows or []:
        if isinstance(r, dict) and r.get("app"):
            out.setdefault(str(r["app"]), collections.Counter())[str(r.get("version") or "?")] += 1
    return out


def apps_versions_line(vers):
    """the libraries' versions in one line above the table ("Radarr 6.0.4.10291 on all 6 · Sonarr 4.0.17.2952 on all
    6"); an app whose libraries run different versions says so, and the table's version column shows the odd ones"""
    parts = []
    for app, c in sorted(vers.items()):
        name = APP_NAMES.get(app, app.capitalize())
        n = sum(c.values())
        if len(c) == 1:
            v = next(iter(c))
            parts.append(f"{name} {v} on " + ("its one library" if n == 1 else f"all {n}"))
        else:
            v, k = c.most_common(1)[0]
            parts.append(f"{name} {v} on {k} of {n} (the others in the version column)")
    return f"<p class='mut avers'>{_e(' · '.join(parts))}</p>" if parts else ""


def apps_look_words(frows, href, covered=None):
    """a library's findings in a few words for the libraries table: its worst check by name, "+N more", linked to
    its fold (the fold has what it means and the fix); '' when it has none. covered: {check: Same fix group anchor}
    for this library (1.1.2, F5-5): those checks are one short link to their group, not their words again"""
    covered = covered or {}
    allf = sorted((f for f in frows if isinstance(f, dict) and str(f.get("sev")) != "info"),
                  key=lambda f: SEV_ORDER.get(str(f.get("sev")), 9))
    if not allf:
        notes = sum(1 for f in frows if isinstance(f, dict))
        return (f"<a href='{_e(href)}'>{plural(notes, 'note')} ↓</a>" if notes and href else
                "<span class=mut>-</span>")
    # live re-check system-6: one shape on every row, the worst finding's short title first, "+N more", then a "same
    # fix ↑" link per Same fix group (named by its check when there are two, never two links reading the same), then
    # "details ↓"
    grp = {}
    for f in allf:
        k = str(f.get("key") or f.get("check") or "")
        if k in covered:
            grp.setdefault(covered[k], check_words(f.get("check")) or k)
    grp = list(grp.items())[:2]
    first = check_words(allf[0].get("check")) or str(allf[0].get("msg") or "")[:80]
    more = f" <span class=mut>+{len(allf) - 1} more</span>" if len(allf) > 1 else ""
    same = "".join(f" <a class=nw href='#{_e(a)}'>"
                   + (f"same fix: {_e(w[:1].lower() + w[1:])} ↑" if len(grp) > 1 else "same fix ↑") + "</a>"
                   for a, w in grp)
    return (f"{_e(first)}{more}{same}"
            + (f"<span class=dsep> · </span><a class=nw href='{_e(href)}'>details ↓</a>" if href else ""))


def apps_summary_html(probs, rep):
    """the Apps summary: the libraries with something to look at as one line linked to their table (C3: the table
    below says what each one is), the other apps (Prowlarr, clients, those not read) as the short table"""
    libs_ = [(a, t) for a, t in probs if str(a).startswith("i-")]
    rest = [(a, t) for a, t in probs if not str(a).startswith("i-")]
    # the libraries are under Radarr and Sonarr: named as that section, so the short table here (the other apps)
    # isn't read as theirs
    # 1.0.9 (16): the libraries it counts, by name (chips), before the link to their table
    # 1.1.2 (F5-5): the table below names and tags each one: no bare list of names here
    line = (f"<p>{plural(len(libs_), 'Radarr/Sonarr library', 'Radarr/Sonarr libraries')} with something to look at: "
            f"<a href='#arrs'>Radarr and Sonarr ↓</a></p>" if libs_ else "")
    tab = fleet_summary_table(rest, rep)
    body = line + (f"<p class=sclab>Other apps:</p>{tab}" if tab and line else tab)
    return f"<div class=sc-block id=look>{body}</div>" if body else ""


def render_fleet(rep, disk=None, libs=None, recent=None, note="", err="", detect=None, extra=(), cfg=None,
                 open_lib=None, bulk="", view=None, recs=None, noted=()):
    """/fleet: the fleet job's last report, top-down by what it is about: a summary strip (each thing to look at links
    to its section), Radarr and Sonarr (health, each library's findings), the settings matrix and coverage, the
    read-only arrs, settings that differ between siblings, Indexers, Download clients, other apps, the job results
    and what was changed from this page. Every section folds the same way (fold_section): one with something to look
    at starts open, a healthy secondary one closed. Disk space is on Status; this page links there when there is
    any. libs: the config's libraries (Service.libs); recent: Service.fix_recent(); extra: the other jobs' Apps
    sections (arr backups, settings changes, Lidarr profiles), each folded: open when it shows a problem. open_lib:
    the ?open= of a "details ↓" link: that library's fold starts open (only compared with the report's names).
    bulk: Same fix in several libraries (apps_bulk_box), under the summary. view: the libraries table's and
    Prowlarr's sort and filters from the request (apps_view: allow-listed values only). recs: Service.app_recs()
    (Apps → Recommendations, after Other apps; a line under the summary points to it). noted: the ids answered with
    Hide (Service.ignored), for the upload cap's "It's on purpose"."""
    view = apps_view(view)
    # live review system-4: the settings snapshot's changes (arr-settings) join Changed from this page in one Change
    # history fold, at the page's end
    extra = [x for x in extra or () if x]
    sets_ = next((x for x in extra if x.startswith(APPS_SETTINGS_HEAD)), "")
    more = "".join(as_folds(x, lambda _sid, x=x: "class=bad" in x) for x in extra if x is not sets_)
    recs_html = render_app_recs(recs)
    if not rep:
        return page("Apps", flash_html(note, err) + empty_state(
            "No app check yet", "Health, versions and risky settings for every Radarr, Sonarr, Lidarr and Prowlarr "
            "this tool reads.", "fleet", "/apps") + recs_html + more + as_folds(render_detect_deletions(detect), True)
            + as_folds(sets_, lambda _sid: "class=bad" in sets_) + (FLEET_DISK_LINK if disk else ""))
    probs = _fleet_problems(rep, libs)
    seen = {a for a, _ in probs}
    rows_all = fleet_summary(rep)["rows"]
    _ix = apps_look(rep, libs)[2]
    # A12: the dot and its count stay together on one line. M28: only the failing count ("couldn't be read") is red;
    # the count of things to look at is plain, and flagged indexers are their own amber link to Indexers
    # 1.0.10 (16): the count links to the list it counts, just under it
    tw = apps_tally_words(apps_tally(rep, libs))
    summ = (f" <span class=nw>· <a href='#look'>{plural(look_count(probs, rep.get('unreachable')), 'thing')} to look "
            "at ↓</a></span>" + (f" <span class=mut>(one per app. Inside them: {_e(tw)})</span>" if tw else "")
            if probs else "" if _ix else " <span class=nw>· <span class=ok>nothing to look at</span></span>")
    summ += (f"<span class=dsep> · </span><a class='warn nw' href='/indexers#health'>{plural(_ix, 'indexer')} to look at</a>"
             if _ix else "")
    unread = [str(n) for n in rep.get("unreachable") or []]
    pr_ = prowlarr_set_up(rep)
    # every app this check reads: the libraries, Lidarr and the like, and Prowlarr (old copies never)
    n_ok = sum(1 for r in rows_all if not is_archived(r["instance"], libs)) + bool(pr_ and not pr_.get("error"))
    n_bad = len(unread) + bool(pr_ and pr_.get("error"))      # Prowlarr's own error is in its section
    head_n = (f"<b>{plural(n_ok + n_bad, 'app')}</b>: {n_ok} checked {when_text(rep.get('at'))}, "
              f"<span class=bad>{n_bad} couldn't be read</span>" if n_bad else
              f"<b>{plural(n_ok, 'app')}</b> checked {when_text(rep.get('at'))}")
    out = [flash_html(note, err), stale_report_html("fleet", rep.get("at")),
           # review 3 (B5): what to look at first, then the recommendations line, then the Read only note (not a
           # problem), then where disk space is
           # review 6 (F1-7): the things and flagged indexers it lists, for tools/numbers_table.py
           # 1.1.2 (R04-10): the apps' own count, as Status' Apps tile and the sidebar badge say it (indexers apart)
           f"<section class='fleetsum sc' id=summary><p{data_counts(look=(look_count(probs, rep.get('unreachable')) if probs else 0))}>"
           f"{head_n}{summ}</p>"
           f"{apps_summary_html(probs, rep)}{rec_summary_html(recs)}"
           f"{FLEET_DISK_LINK if disk else ''}</section>"]
    # 1.1.2 (F5-5): notes, not problems: at the bottom of the page (the table tags each Read only library)
    bottom_notes = allowed_hosts_note(rep, libs)
    if bulk:
        out.append(bulk)
    errs_ = rep.get("connect_errors") if isinstance(rep.get("connect_errors"), dict) else {}
    uis_ = rep.get("unreachable_ui") if isinstance(rep.get("unreachable_ui"), dict) else {}
    if unread:
        # one library a line: its name and why, split by what happened (an old copy is never here: it is in the
        # archived fold, with Stop checking…)
        parts = []
        for kind, title in (("not answering", "Not answering"), ("answered with an error", "Answered with an error"),
                            ("appdata folder gone", "Appdata folder gone")):
            ns = [n for n in unread[:20] if unread_kind(errs_.get(n)) == kind]
            if ns:
                parts.append(f"<h4>{title} ({len(ns)})</h4><ul class=alist>" + "".join(
                    f"<li>{unreachable_links([n], errs_)}{unread_logs_link(n, errs_.get(n), cfg, uis_.get(n))}</li>"
                    for n in ns) + "</ul>")
        out.append(f"<section class=bad id=unreachable><h3>Couldn't read</h3>{''.join(parts)}"
                   f"<div class=pline>{recheck_form('/apps')}</div></section>")
    # Radarr and Sonarr: the health table, then each library that has something to show, as its own block. Lidarr,
    # Readarr and Whisparr have their own section below (never in this table or its count)
    other_app = lambda r: r.get("app") not in ("radarr", "sonarr")                               # noqa: E731
    rows = [r for r in rows_all if not other_app(r)]
    # C3 (1.0.8): one table says each library's warnings in words (its first check, then how many more), linked to
    # its fold; the app's own health only when one isn't clear; sort and filter links (C21) above it
    own_col = any((r["health_errors"] or r["health_warnings"]) and not is_archived(r["instance"], libs) for r in rows)
    # live review 2026-12-21 (system-5): the version once a line above the table when every library of an app runs
    # the same one; a version column only when they differ (and then a row shows only one that differs)
    live_rows = [r for r in rows if not is_archived(r["instance"], libs)]
    vers = apps_versions(live_rows)
    ver_col = any(len(c) > 1 for c in vers.values())
    cols = (("library", "library"),) + ((("version", "version"),) if ver_col else ()) + (("state", "state"),)
    n_cols = len(cols) + 1 + (1 if own_col else 0)
    arr = [apps_lib_filters(view, rows, unread), apps_versions_line(vers), "<div class=applibs><table><tr>"
           + "".join(sort_th(lbl, k, view["sort"], view["dir"], lambda k_, d_: apps_href(view, sort=k_, dir=d_)
                             + "#arrs") for lbl, k in cols)
           + "<th>to look at</th>" + ("<th>app's own health</th>" if own_col else "") + "</tr>"]
    # old copies kept for reference (is_archived) are never a problem: one fold under the table (fleet_archived_apart);
    # rows still holds one only when the report was read without the config
    arch = [r for r in rows_all if is_archived(r["instance"], libs) and not r["health_errors"] and not r["danger"]]
    old_ = rep.get("archived") if isinstance(rep.get("archived"), dict) else {}

    def lib_rows(n, r_):
        """a library's rows in its fold: its own health (notes like Allowed Hosts said once above) and the checks"""
        hs = [h for h in r_.get("health") or [] if h.get("source") != "UpdateCheck" and not health_is_note(h)]
        return _health_rows(hs, r_.get("ui"), r_.get("app")) + list(r_.get("findings") or [])

    def has_block(n):
        return bool(lib_rows(n, (rep.get("instances") or {}).get(n) or {}))

    ro_libs = set(readonly_libraries(libs))
    # the checks a Same fix group covers, per library (only when the box shows that group: 2 or more libraries)
    covered = {}
    if bulk:
        try:
            for g in apps_bulk_groups(rep, libs):
                if len(g["libs"]) >= 2 and f"bulk-{g['kind'].replace(':', '-')}" in bulk:
                    for x in g["libs"]:
                        for ck in x.get("checks") or []:
                            covered.setdefault(x["lib"], {})[ck] = f"bulk-{g['kind'].replace(':', '-')}"
        except Exception:                        # noqa: BLE001  the table keeps its words then
            covered = {}

    def lib_fold(n, r):
        frows = lib_rows(n, r)                                    # one table: the columns line up
        if not frows:
            return ""
        tag = " <span class=mut>Only reads: never changed</span>" if r.get("read_only") else \
            " <span class=mut>Read only</span>" if r.get("protected") else ""
        frows.sort(key=lambda f: SEV_ORDER.get(f.get("sev"), 9) if isinstance(f.get("sev"), str) else 9)
        bad_n, warn_n, notes = sev_counts(frows)
        # each app folds on its own (a long page otherwise); one with a problem starts open
        summ = (f"<b>{_e(n)}</b>{tag} <span class={'bad' if bad_n else 'warn' if warn_n else 'mut'}>· "
                f"{_e(sev_count_words(bad_n, warn_n, notes))}</span>")
        return (f"<details class=fleetlib id='i-{_e(n)}'{' open' if bad_n or n == open_lib else ''}><summary>{summ}"
                "</summary>"
                + _findings_table(fleet_rows("arr", n, frows, r.get("ui"), r.get("app"), libs,
                                             bool(r.get("read_only")), recent), back=f"/apps#i-{n}"
                                  if re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", str(n)) else "/apps") + "</details>")
    def state_tr(r):
        """one library's row: one state (its problems and warnings, the numbers its fold and the summary say), what
        they are in words (the first check, then how many more), linked to its fold"""
        he = r["health_errors"]
        bad_n, warn_n = len(he) + r["danger"], r["health_warnings"] + r["warn"]
        cls = "bad" if bad_n else "warn" if warn_n else "ok"
        name = _e(r["instance"])
        holy = any(isinstance(f, dict) and f.get("check") == "holyarrs"
                   for f in ((rep.get("instances") or {}).get(r["instance"]) or {}).get("findings") or [])
        own = ("<br>".join(health_html(h) for h in he) + (", " if he and r["health_warnings"] else "")
               + (plural(r["health_warnings"], "warning") if r["health_warnings"] else "")) if he or \
            r["health_warnings"] else "<span class=mut>clear</span>"
        ro = " <span class='mut nw'>Read only</span>" if r["instance"] in ro_libs else ""
        look = apps_look_words(lib_rows(r["instance"], (rep.get("instances") or {}).get(r["instance"]) or {}),
                               fleet_lib_href(r["instance"]) if has_block(r["instance"]) else "",
                               covered.get(r["instance"]))
        vnote = version_note_html(r['app'], r['version'], holy)
        common = (vers.get(r.get("app")) or collections.Counter()).most_common(1)
        odd = bool(common) and str(r.get("version") or "") != common[0][0]
        ver = (f"<td><span class=mut>{_e(r['app'])} {_e(r['version'])}</span>{vnote}</td>" if ver_col and odd else
               f"<td><span class=mut>-</span>{vnote}</td>" if ver_col else "")
        # one look for the state: a pill in the state's color (OK, warnings, problems)
        return (f"<tr><td><span class='adot {cls}' aria-hidden=true></span>{name}{ro}"
                f"{'' if ver_col else vnote}</td>{ver}"
                f"<td>{state_pill(cls, sev_count_words(bad_n, warn_n)) if bad_n or warn_n else OK_PILL}</td>"
                f"<td>{look}</td>"
                + (f"<td{' class=bad' if he else ''}>{own}</td>" if own_col else "") + "</tr>")
    for r in apps_lib_rows(rows, view):
        if r in arch:
            continue
        arr.append(state_tr(r))
    # every configured library has a row: one that couldn't be read is red here too, its why in the box above
    for n in unread if view["sev"] in ("", "problems") and not view["app"] else ():
        arr.append(f"<tr><td><span class='adot bad' aria-hidden=true></span>{_e(n)}</td>"
                   + ("<td class=mut>-</td>" if ver_col else "") +
                   # the cause is in the Couldn't read box (why ↑): the pill stays short, the link with its dot
                   f"<td>{state_pill('bad', 'couldn' + chr(39) + 't be read')}</td><td><a href='#unreachable'>why ↑"
                   "</a></td>" + ("<td class=mut>-</td>" if own_col else "") + "</tr>")
    items = [f"<li>{_e(r['instance'])} <span class=mut>· {ARCHIVED_OK_WORDS}</span></li>" for r in arch]
    down_ = archived_down(rep)
    for n, a in old_.items():
        a = a if isinstance(a, dict) else {}
        btn = ""
        if stop_checking_ok(n, libs, down_):
            # Stop checking… is offered only when its press passes: a library another block still names (config_refs,
            # the rule stop_checking_check holds) gets the place that names it instead of the button
            where = config_refs_where(cfg, n, removing=True)
            btn = (" " + post_form(CONFIG_POST, {"section": "stop_checking", "instance": n}, "Stop checking…", "small")
                   if not where else
                   " <span class=mut>· still named in " + ", ".join(
                       f"<a href='{_e(h_)}'>{_e(w_)}</a>" if h_ else _e(w_) for w_, h_ in where[:6])
                   + ": take it out there first, then Stop checking… is offered here</span>")
        why_ = re.sub(r"^not read: ", "", str(a.get("why") or ""))
        items.append(f"<li>{_e(n)} <span class=mut>· " + (f"couldn't be read ({_e(unread_kind(why_))}): {_e(why_[:160])}"
                                                           if a.get("down") else ARCHIVED_OK_WORDS)
                     + f"</span>{btn}</li>")
    if items:
        n_old = len(items)
        arr.append(f"<tr><td colspan={n_cols} class=mut><details class=hmore><summary>{plural(n_old, 'archived library copy', 'archived library copies')}"
                   " (old copies kept for reference: never a problem)</summary><ul class=alist>" + "".join(items)
                   + "</ul>" + ARCHIVED_HOW
                   + ("<p class=mut>Stop checking… takes one out of this tool's config (a backup is kept). "
                      "Radarr/Sonarr itself is not touched.</p>" if "Stop checking" in "".join(items) else "")
                   + "</details></td></tr>")
    arr.append("</table></div>")
    others = {}
    lib_folds = []
    for n, r in sorted((rep.get("instances") or {}).items()):
        if is_archived(n, libs) or not isinstance(r, dict):
            continue
        if other_app(r):
            others[n] = r
            continue
        lib_folds.append((n, lib_fold(n, r)))
    lib_folds = [(n, x) for n, x in lib_folds if x]
    if lib_folds:
        # live review 2026-12-21 (system-4): the table above already lists every library with its counts: their
        # findings are one fold under it, not a second list of the same names. It opens on the way to one of them
        # (?open=, each row's link) or when one has a problem (that library's own fold opens too)
        open_all = any(n == open_lib or "open>" in x.split("<summary>", 1)[0] for n, x in lib_folds)
        arr.append(f"<details class='hmore libfolds'{' open' if open_all else ''}><summary>Each library's findings "
                   f"and fixes ({len(lib_folds)}): what each one means, and its fix button</summary>"
                   + "".join(x for _n, x in lib_folds) + "</details>")
    # live review 2026-12-21 (system-2): the heading (and its chip) says what its number counts: libraries
    out.append(fold_section("arrs", "Radarr and Sonarr libraries", "".join(arr), count=len(rows) - len(
        [r for r in arch if not other_app(r)]) + len(unread), open_=True))
    out.append(as_folds(render_matrix(rep, libs, cfg), False))
    if others:
        # Lidarr, Readarr and Whisparr: only here (their state, as the Radarr and Sonarr table says it, and their
        # settings), never in the Radarr and Sonarr table or its count
        body = ["<p class=mut>It only reads their health, version, naming and media-management settings. This tool never "
                "changes them.</p><table><tr><th>app</th><th>version</th><th>state</th><th>naming</th>"
                "<th>media management</th></tr>"]
        by_n = {r["instance"]: r for r in rows_all}
        for n, v in others.items():
            cells = []
            st_ = v.get("settings") if isinstance(v.get("settings"), dict) else {}
            for k in ("naming", "mediamanagement"):
                d = st_.get(k) if isinstance(st_.get(k), dict) else {}
                cells.append("<br>".join(other_setting_html(a, b) for a, b in list(d.items())[:12])
                             or "<span class=mut>not read</span>")
            r = by_n.get(n) or {"health_errors": [], "danger": 0, "health_warnings": 0, "warn": 0}
            b_, w_ = len(r["health_errors"]) + r["danger"], r["health_warnings"] + r["warn"]
            det = f"<span class=dsep> · </span><a class=nw href='{_e(fleet_lib_href(n))}'>details ↓</a>" if has_block(n) else ""
            # no version note: the read-only line above already says Optimizearr never writes to them
            body.append(f"<tr><td>{_e(n)}</td><td><span class=mut>{_e(APP_NAMES.get(str(v.get('app')), v.get('app')))} "
                        f"{_e(v.get('version'))}</span></td>"
                        f"<td>{state_pill('bad' if b_ else 'warn', sev_count_words(b_, w_)) if b_ or w_ else OK_PILL}"
                        f"{det}</td>"
                        f"<td>{cells[0]}</td><td>{cells[1]}</td></tr>")
        body.append("</table>" + "".join(lib_fold(n, v) for n, v in others.items()))
        out.append(fold_section("readonly-apps", "Lidarr, Readarr and Whisparr", "".join(body), count=len(others),
                                open_=any(f"i-{n}" in seen or n == open_lib for n in others)))
    drift = siblings_live(rep.get("drift"), libs)
    if drift:
        out.append(fold_section("siblings", "Settings that differ between siblings", render_siblings(drift),
                                count=len(drift), open_=False))
    # Prowlarr: its own health here; its indexers are on the Indexers page (one line)
    pr = rep.get("prowlarr") if isinstance(rep.get("prowlarr"), dict) else None
    ix = fleet_indexers_line(rep)
    if pr or ix:
        body = []
        if pr:
            # the section is "Prowlarr" whatever its container is called: the container's name is never a label
            if pr.get("error") and str(pr["error"]).startswith("no Prowlarr found"):
                # an optional app that isn't set up is not an error
                body.append(PROWLARR_NOT_SET_UP)
            elif pr.get("error"):
                body.append(f"<div class='bad errbox'>Prowlarr could not be read: {error_fix_html(pr['error'], 'prowlarr')}</div>")
            prows = prowlarr_display_rows(pr)
            if prows:
                # C21 (1.0.8): warnings before notes, and a filter by severity (allow-listed: apps_view). 1.1.2 (F5-5):
                # it opens on its warnings when it has any (Every finding shows the notes too)
                if not view["psev"] and any(str(f.get("sev")) in ("danger", "error", "warn", "warning")
                                            for f in prows if isinstance(f, dict)):
                    view = dict(view, psev="warn", psev_default=True)
                shown_p = apps_prowlarr_rows(prows, view)
                body.append(apps_prowlarr_filters(view, prows))
                left_ = len(prows) - len(shown_p)
                if view.get("psev_default") and left_:
                    # 1.1.3 (APPS-7): the filter it opens on says what it leaves out
                    body.append(f"<p class=mut>{plural(left_, 'note')} hidden: <a href='"
                                f"{_e(apps_href(view, psev=APPS_PSEV_ALL))}#prowlarr'>show {'it' if left_ == 1 else 'them'}"
                                "</a></p>")
                body.append(_findings_table(fleet_rows("prowlarr", "prowlarr", shown_p, pr.get("ui"), "prowlarr",
                                                       libs), back="/apps#prowlarr") if shown_p else
                            f"<p class=mut>No {_e(APPS_PSEV[view['psev']].lower())} from Prowlarr. "
                            f"<a href='{_e(apps_href(view, psev=APPS_PSEV_ALL))}#prowlarr'>Show all</a></p>")
            elif not pr.get("error"):
                body.append("<p class=ok>No health warnings or findings: Prowlarr's own checks are clear.</p>")
        body.append(ix)
        out.append(fold_section("prowlarr", "Prowlarr", "".join(body), open_="prowlarr" in seen or (
            bool(view["psev"]) and not view.get("psev_default"))))

    dc = render_fleet_clients(rep, cfg, noted)
    if dc:
        cap_ = upload_cap(rep)
        out.append(fold_section("clients", "Download clients", dc, open_="clients" in seen or bool(
            cap_ and f"{UPLOAD_CAP_ID}{cap_}" not in (noted or ()))))
    br = rep.get("cloudflare")
    if br:
        body = [f"<h3>Cloudflare cache <span class=mut>{_e(br.get('version'))}</span></h3>"]
        if br.get("error"):
            body.append(f"<p class=bad>{_e(friendly_error(br['error']))}<span class=fixline>Is the cache container "
                        "running?</span><span class=fixline>The Apps check reads it again: "
                        "<a href='/system/tasks#job-fleet'>Tasks → Apps check</a>.</span></p>")
        else:
            c = br.get("counters") if isinstance(br.get("counters"), dict) else {}
            hr = br.get("hit_rate")
            hr_w = 'n/a' if not isinstance(hr, (int, float)) else f'{hr * 100:.1f}%'
            # 1.0.9: one fact a line (the hit rate, the counts, the sites)
            body.append(f"<div class=sc><ul class='sc-facts cfstats'><li>Cookie hit rate <b>{hr_w}</b></li>"
                        f"<li>{plural(c.get('requests', 0), 'request')}, {plural(c.get('solves', 0), 'solve')}, "
                        f"{_int(c.get('solve_failures', 0))} failed</li><li>{plural(br.get('hosts'), 'site')}</li>"
                        "</ul></div>")
            bo = br.get("backoff") or []
            body.append(f"<p class='{'warn' if bo else 'ok'}'>" + ("Backing off:" if bo else "No site backing off")
                        + "</p>" + ("<ul class=alist>" + "".join(
                            f"<li>{_e(b.get('host'))} <span class=mut>({_e(b.get('minutes_left'))} min)</span></li>"
                            for b in bo[:20]) + "</ul>" if bo else ""))
        if br.get("findings"):
            body.append(_findings_table(br["findings"]))
        pt = proxy_point_html(rep, "/apps#other-apps")
        body.append(pt)
        body.append(("" if pt else "<p class=mut>It only reads here.</p>") + "<details><summary>Config file details</summary><p class=mut>Its "
                    "settings are the cloudflare block in instances.json (docs/cloudflare.md).</p></details>")
        out.append(fold_section("other-apps", "Other apps", "".join(body), open_="other-apps" in seen))
    out.append(recs_html)
    out.append(more)
    dd_err = any(isinstance(r, dict) and r.get("error")
                 for r in (((detect or {}).get("instances") or {}).values()
                           if isinstance((detect or {}).get("instances"), dict) else []))
    out.append(as_folds(render_detect_deletions(detect), dd_err))
    out.append(apps_change_history(render_fix_recent(recent), sets_,
                                   bool([r for r in recent or [] if isinstance(r, dict)]) or "class=bad" in sets_))
    # notes last (1.1.2, F5-5): Allowed Hosts (optional hardening) and the Read only libraries
    ro_note = readonly_note_html([n for n in readonly_libraries(libs) if n in (rep.get('instances') or {})], 'apps')
    if bottom_notes or ro_note:
        out.append(fold_section("apps-notes", "Notes", bottom_notes + ro_note, open_=False))
    body = "".join(out)
    sidx = apps_section_index(body, seen, apps_tally(rep, libs))
    at_ = body.find("<section")
    return page("Apps", body[:at_] + sidx + body[at_:] if at_ >= 0 else sidx + body)


APPS_SETTINGS_HEAD = "<section id=arr-settings><h2>Settings changed</h2>"      # render_settings_changes' opening
APPS_CHANGED_HEAD = "<section id=changed><h2>Changed from this page</h2>"       # render_fix_recent's opening


def apps_change_history(recent_html, settings_html, opened=False):
    """live review system-4: Apps' one Change history fold (id=changed, where every Undo link points): what this
    page's fix buttons changed, each with its Undo (render_fix_recent), then what changed in the apps themselves, as
    the nightly settings snapshot saw it (render_settings_changes; its own anchor kept). They were two folds with
    names that read the same ("Settings changed", "Changed from this page")"""
    def inner(h, head):
        return h[len(head):-len("</section>")] if h.startswith(head) and h.endswith("</section>") else ""
    body = ("<h3>Changed from this page <span class=mut>· by its fix buttons, each with its Undo</span></h3>"
            + inner(recent_html or "", APPS_CHANGED_HEAD))
    sets_ = inner(settings_html or "", APPS_SETTINGS_HEAD)
    if sets_:
        body += ("<h3 id=arr-settings>Changed in the apps <span class=mut>· by you or another tool, in their own "
                 "settings</span></h3>" + sets_)
    return fold_section("changed", "Change history", body, open_=bool(opened))


def apps_section_index(body, seen, tally):
    """live review system-4 and system-2: Apps' jump row. The sections with something to look at (a problem the
    summary links to, a count above 0, Same fix in several libraries) are chips; the reference ones (Settings matrix,
    coverage, Change history, Notes…) are behind "+N more". Radarr and Sonarr's chip says its unit ("Radarr and Sonarr
    12 libraries", the heading's number), Prowlarr's its warnings, as the summary counts them"""
    look, rest = [], []
    for sid, h in _SIDX_SEC_RX.findall(body):
        text, n = sidx_label(h)
        if not text or any(sid == x[0][1:] for x in look + rest):
            continue
        hot = sid == "bulk" or sid in seen or (isinstance(n, int) and n > 0) or (
            sid == "arrs" and _int(tally.get("libs")) > 0)
        if sid == "arrs" and isinstance(n, int):
            text, n = "Radarr and Sonarr", plural(n, "library", "libraries")
        elif sid == "prowlarr" and _int(tally.get("pr_bad")) + _int(tally.get("pr_warn")):
            n = sev_count_words(_int(tally.get("pr_bad")), _int(tally.get("pr_warn")))
            hot = True
        (look if hot else rest).append((f"#{sid}", text, n, False, False))
    if len(look) + len(rest) < INDEX_PAGES.get("Apps", 3):
        return ""
    return section_index(look, more=rest)


# the arrs' settings the siblings table names (the settings matrix's names where it has one); the key stays on hover
SETTING_WORDS = dict(MATRIX_COLS, **{
    "standardMovieFormat": "Movie file name format", "movieFolderFormat": "Movie folder format",
    "standardEpisodeFormat": "Episode file name format", "dailyEpisodeFormat": "Daily episode format",
    "animeEpisodeFormat": "Anime episode format", "seriesFolderFormat": "Series folder format",
    "seasonFolderFormat": "Season folder format", "specialsFolderFormat": "Specials folder format",
    "multiEpisodeStyle": "Multi-episode style", "renameMovies": "Rename movies", "renameEpisodes": "Rename episodes",
    "replaceIllegalCharacters": "Replace illegal characters", "colonReplacementFormat": "Colon replacement",
    "recycleBin": "Recycle Bin", "recycleBinCleanupDays": "Recycle Bin: days kept",
    "autoUnmonitorPreviouslyDownloadedMovies": "Unmonitor deleted movies",
    "autoUnmonitorPreviouslyDownloadedEpisodes": "Unmonitor deleted episodes",
    "deleteEmptyFolders": "Delete empty folders", "importExtraFiles": "Import extra files",
    "extraFileExtensions": "Extra file extensions", "setPermissionsLinux": "Set permissions",
    "skipFreeSpaceCheckWhenImporting": "Skip free space check", "fileDate": "Change file date",
    "episodeTitleRequired": "Episode title required", "rescanAfterRefresh": "Rescan after refresh",
    "createEmptyMovieFolders": "Create empty movie folders", "createEmptySeriesFolders": "Create empty series folders",
    "enableMediaInfo": "Analyse video files", "minimumAge": "Minimum age (Usenet)", "retention": "Retention (Usenet)",
    "maximumSize": "Maximum size", "autoRedownloadFailed": "Redownload failed",
    "enableCompletedDownloadHandling": "Completed download handling"})


# Lidarr's and Readarr's own setting names (the Radarr and Sonarr ones are in SETTING_WORDS)
OTHER_SETTING_WORDS = {
    "standardTrackFormat": "Track format", "multiDiscTrackFormat": "Multi-disc track format",
    "artistFolderFormat": "Artist folder format", "albumFolderFormat": "Album folder format",
    "renameTracks": "Rename tracks", "standardBookFormat": "Book format", "authorFolderFormat": "Author folder format",
    "renameBooks": "Rename books", "copyUsingHardlinks": "Use hardlinks",
    "minimumFreeSpaceWhenImporting": "Minimum free space (MB)",
    "autoUnmonitorPreviouslyDownloadedTracks": "Unmonitor deleted tracks",
    "autoUnmonitorPreviouslyDownloadedBooks": "Unmonitor deleted books"}


def other_setting_html(k, v):
    """one Lidarr/Readarr/Whisparr setting as Apps shows it: its label (the API name on hover), yes/no for a switch,
    "not set" for an empty value, a naming format as code"""
    k = str(k)
    lab = OTHER_SETTING_WORDS.get(k) or SETTING_WORDS.get(k) or sentence_case(
        re.sub(r"(?<=[a-z])(?=[A-Z])", " ", k).lower())
    if isinstance(v, bool) or str(v) in ("True", "False"):
        val = "yes" if v is True or str(v) == "True" else "no"
    elif v is None or str(v).strip() == "":
        val = "<span class=mut>not set</span>"
    elif k.endswith(("Format", "Folder")) or "{" in str(v):
        val = f"<code>{_e(str(v)[:80])}</code>"
    else:
        val = _e(str(v)[:80])
    return f"<span title='{_e(k)}'>{_e(lab)}</span>: {val}"


def siblings_live(drift, libs):
    """the siblings table's rows with the old copies (is_archived) taken out of each: a row whose differing values
    were all on old copies is gone"""
    out = []
    for d in drift or [] if isinstance(drift, list) else []:
        if not isinstance(d, dict):
            continue
        od = d.get("outliers") if isinstance(d.get("outliers"), dict) else {}
        keep = {k: v for k, v in od.items() if not is_archived(k, libs)}
        if keep:
            out.append(dict(d, outliers=keep))
    return out


def _value_words(v):
    """one setting's value as the arrs show it (no JSON quotes, no Python words)"""
    if v is None:
        return "(not set)"
    if isinstance(v, (list, dict)):
        return json.dumps(v, ensure_ascii=False)
    return _cell(v)


def _diff_part(v, vals, room=110):
    """a long text value shown by the part that differs from the others in its row (the common start and end cut to
    "…"); the whole value goes on hover. -> (shown, whole)"""
    whole = _value_words(v)
    strs = [x for x in vals if isinstance(x, str)]
    if not isinstance(v, str) or len(v) <= 60 or len(strs) < 2:
        return (whole if len(whole) <= room + 10 else whole[:room].rstrip() + "…"), whole
    p = len(os.path.commonprefix(strs))
    q = len(os.path.commonprefix([x[::-1] for x in strs]))
    q = min(q, min(len(x) for x in strs) - p)
    a, b = max(0, p - 16), min(len(v), len(v) - q + 16)
    shown = ("…" if a else "") + v[a:b] + ("…" if b < len(v) else "")
    return (shown if len(shown) <= room + 10 else shown[:room].rstrip() + "…"), whole


def _role_words(role):
    """a kind ("radarr", "radarr 4K") as the pages name it ("Radarr", "Radarr 4K")"""
    app, _, rest = str(role or "").partition(" ")
    return APP_NAMES.get(app, app) + (" " + rest if rest else "")


def render_siblings(drift):
    """Apps → Settings that differ between siblings: each setting by the matrix's name, grouped by kind (the app, 4K
    or not, as the settings matrix compares), the value most of the kind have or "No majority: split evenly" (then
    every library's value is listed and none is called the odd one out), long values by the part that differs"""
    old = any(isinstance(d, dict) and "role" not in d for d in drift)
    body = ["<p class=mut>Libraries are compared within their kind, as in the settings matrix: Radarr, Radarr 4K, "
            "Sonarr, Sonarr 4K. Either side can be on purpose."
            + (" These rows are from before the update, when every library of an app was compared together: "
               "Check again to compare within each kind." if old else "")
            + "</p><table><tr><th>kind</th><th>setting</th><th>most have</th><th>differs on</th></tr>"]
    for d in sorted(drift, key=lambda d: (str(d.get("role") or d.get("app")), str(d.get("key")))):
        od = d.get("outliers") if isinstance(d.get("outliers"), dict) else {}
        # a report from before "split" was written: no majority read as a tie (a null majority shows "(not set)")
        split = bool(d.get("split")) if "split" in d else d.get("majority") is None
        vals = list(od.values()) + ([] if split else [d.get("majority")])
        k = str(d.get("key") or "")
        words = SETTING_WORDS.get(k)
        name = f"<span title='{_e(k)}'>{_e(words)}</span>" if words else _e(k)
        if split:
            sizes = set(collections.Counter(json.dumps(v, sort_keys=True) for v in od.values()).values())
            most = "<span class=mut>No majority" + (": split evenly" if len(sizes) == 1 else "") + "</span>"
        else:
            shown, whole = _diff_part(d.get("majority"), vals)
            most = f"<code title='{_e(whole)}'>{_e(shown)}</code>"
        cells = []
        for lib, v in od.items():
            shown, whole = _diff_part(v, vals)
            cells.append(f"{_e(lib)}: <code title='{_e(whole)}'>{_e(shown)}</code>")
        body.append(f"<tr><td>{_e(_role_words(d.get('role') or d.get('app')))}</td><td>{name}</td><td>{most}</td><td>"
                    # 1.0.10 (36): one library a line (span.ln), never one block
                    + ("<span class='mut ln'>Each library's value:</span>" if split else "")
                    + ln_html(cells) + "</td></tr>")
    body.append("</table>")
    return "".join(body)


def fleet_indexers_line(rep):
    """Apps → Prowlarr: one line on its indexers (how many, how many need a look) and the way to the Indexers page,
    which has them all"""
    pr = rep.get("prowlarr") if isinstance(rep.get("prowlarr"), dict) else {}
    ih = pr.get("indexer_health") if isinstance(pr.get("indexer_health"), dict) else {}
    ixs = [r for r in ih.get("rows") or [] if isinstance(r, dict)] if isinstance(ih.get("rows"), list) else []
    if ih.get("error"):
        return f"<div class='bad errbox'>Indexer health could not be read: {error_fix_html(ih['error'], 'prowlarr')}</div>"
    if not ixs:
        return ""
    bad = sum(1 for r in ixs if _indexer_needs_look(r))
    return (f"<p>Prowlarr's indexers: {plural(len(ixs), 'indexer')}, {sum(1 for r in ixs if r.get('enable'))} enabled"
            + (f", <span class=warn>{bad} {'needs' if bad == 1 else 'need'} a look</span>" if bad else "")
            + ". <a href='/indexers#health'>Indexer health →</a></p>")


def ix_fail_cell(fails, total):
    """failed queries as a count with its share of all queries: "2,650 (27%)"; "0" when nothing was counted"""
    fails = _int(fails)
    total = _int(total)
    if not total and not fails:
        return "0"
    if not total:
        return f"{fails:,}"
    pct = min(100, round(100 * fails / total))
    return f"{fails:,} ({'under 1' if fails and not pct else pct}%)"


def answer_time(ms):
    """M24 (1.0.6): an indexer's average answer time in words: "850 ms" under a second, "5.2 s" from one second
    (the exact milliseconds on hover); "-" when there is none"""
    if not isinstance(ms, (int, float)) or isinstance(ms, bool):
        return "-"
    if ms < 1000:
        return f"{int(round(ms))} ms"
    return f"<span title='{int(round(ms)):,} ms'>{ms / 1000:.1f} s</span>"


def whole_days(d):
    """a report's day count as a whole number ("30", never "30.0"); the value as it is when it isn't a number"""
    return str(int(round(d))) if isinstance(d, (int, float)) and not isinstance(d, bool) else str(d or "?")


# C23 (1.0.8): what a left-out column said, once, above its table (any other column: "<heading>: <value> for each")
IX_SAME_WORDS = {"enable": lambda v: "all enabled" if v == "yes" else "all turned off",
                 # 1.3.0 (X3-6): how long Prowlarr has one switched off is a flag on its row, no column of its own
                 "flags": lambda v: "no flags, and no indexer is backed off by Prowlarr (Prowlarr switches an indexer off for a while after failures)" if v == "-" else f"flags: {v}",
                 "fails": lambda v: "no failed queries" if v.startswith("0") else f"failed queries: {v} each",
                 "avg": lambda v: "no answer times" if v == "-" else f"average answer time: {v} each",
                 "grabs": lambda v: "no grabs" if v == "0" else f"{v} grabs each",
                 "removed": lambda v: "none removed" if v == "-" else f"removed: {v}",
                 "cf": lambda v: "no Cloudflare cache" if v == "-" else f"Cloudflare cache: {v}"}


def same_columns(keys, rows, keep=(), words=None, labels=None):
    """C23 (1.0.8): the columns of a table worth showing. rows: one {key: cell html} per row. A column whose every
    cell is the same (all "-", all "yes") is left out, unless it is in keep, and an all-empty one says nothing at all.
    -> (the keys to show, in order; the words for each left out, as words[key](its text) or "heading: text")"""
    if len(rows) < 2:
        return list(keys), []
    show, said = [], []
    for k in keys:
        vals = {rows[0].get(k)} | {r.get(k) for r in rows[1:]}
        if k in keep or len(vals) > 1:
            show.append(k)
            continue
        text = html.unescape(_TAG_RX.sub("", str(next(iter(vals)) or ""))).strip()
        if not text:
            continue                     # an empty column (no buttons on any row) just goes
        fn = (words or {}).get(k)
        said.append(fn(text) if fn else f"{(labels or {}).get(k, k)}: {text} for each")
    return show, said


def render_fleet_indexers(rep, total=None, suggested=None):
    """Indexers → Prowlarr's indexer health: Prowlarr's indexers, the ones that need a look first (enabled and disabled till a time, or
    flagged), the rest (working normally, or turned off) behind "Show N more". Read-only. total: how many rows there
    were before a filter (the counts line then says "1 of 13 shown"). suggested: {name: number} the scorecard's
    Set the suggested priorities… sets; such a row names its number and has no Set priority to 50 (lowest)…, so
    the page recommends one number per indexer (neither gate's value changes)"""
    suggested = suggested if isinstance(suggested, dict) else {}
    pr = rep.get("prowlarr") if isinstance(rep.get("prowlarr"), dict) else {}
    ih = pr.get("indexer_health") if isinstance(pr.get("indexer_health"), dict) else {}
    ixs = [r for r in ih.get("rows") or [] if isinstance(r, dict)] if isinstance(ih.get("rows"), list) else []
    out = []
    if ih.get("error"):
        out.append(f"<div class='bad errbox'>Indexer health could not be read: {error_fix_html(ih['error'], 'prowlarr')}</div>")
    if not ixs:
        return "".join(out)
    bad = [r for r in ixs if _indexer_needs_look(r)]
    ok = sorted((r for r in ixs if not _indexer_needs_look(r)),
                key=lambda r: (not r.get("enable"), str(r.get("name") or "").lower()))
    shown = (f"{len(ixs)} of {plural(total, 'indexer')} shown" if isinstance(total, int) and total > len(ixs)
             else plural(len(ixs), 'indexer'))
    src = f", {_when(rep.get('at'))}" if rep.get("at") else ""
    out.append(f"<p class=mut>From the Apps check{src}: Prowlarr's own counts for the last {_e(whole_days(ih.get('days')))} "
               f"days. {shown}, {sum(1 for r in ixs if r.get('enable'))} enabled"
               + (f", <span class=warn>{len(bad)} {'needs' if len(bad) == 1 else 'need'} a look</span>" if bad else "")
               + ".</p>")
    # C23 (1.0.8): each row as its cells by column, so a column that says the same for every indexer is left out
    # and said once above the table
    cols = (("name", "<th>indexer</th>"), ("enable", "<th>enabled</th>"),
            ("fails", "<th class=num>failed queries</th>"), ("queries", "<th class=num>queries (including RSS)</th>"),
            ("grabs", "<th class=num>grabs Prowlarr counted</th>"), ("avg", "<th class=num>average answer time</th>"),
            ("flags", "<th>flags</th>"), ("act", "<th class=act><span class=sr>actions</span></th>"))
    labels = []

    def cells(r):
        fl = [str(x) for x in r.get("flags") or [] if isinstance(x, str)] if isinstance(r.get("flags"), list) else []
        fails = _int(r.get("failed_queries"))
        # the mark only with the failing flag, on a row that is counted and has buttons (a slow indexer with a few
        # failed queries isn't "failing")
        warn = fails and "FAILING" in fl and _indexer_needs_look(r)
        since = (f"<div class=mut>failing since {_when(r['failing_since'])}</div>"
                 if r.get("failing_since") else "")
        # a backoff on an indexer that is turned off is history, not a problem: gray
        till = _when(r.get("disabled_till"), True) if r.get("disabled_till") else ""
        till = f"<div class={'bad' if r.get('enable') else 'mut'}>off until {till}</div>" if till else ""
        acts = indexer_health_acts(r) if _indexer_needs_look(r) else []
        sug_n = suggested.get(str(r.get("name")))
        had_pri = any(a.get("do") == "indexer-priority" for a in acts)
        if sug_n is not None and had_pri:
            # A1 (round 5): the batch below covers this indexer, so its number is the one recommended here
            acts = [a for a in acts if a.get("do") != "indexer-priority"]
        labels.extend(a["label"] for a in acts if a.get("label") not in labels)
        rid = f"r-ix-{_int(r.get('id'))}"
        # the first (recommended) button is the row's primary; Disable… and Set priority to 50 (lowest)… stay plain, as on Apps
        btns = (f"<div class=acts>{''.join(act_form(a, '/indexers#' + rid, 'small pri rowpri' if i_ == 0 and a.get('do') not in ('indexer-disable', 'indexer-priority') else 'small') for i_, a in enumerate(acts))}</div>"
                if acts else "")
        if sug_n is not None and had_pri:
            btns += (f"<div class='mut ixsug'>Suggested priority: {_int(sug_n)}. "
                     "<a href='#suggested'>Set the suggested priorities… below ↓</a></div>")
        if r.get("acted"):
            btns += (f"<div class=ok>{_e(r['acted'])} (read back from Prowlarr). The next Apps check shows the rest."
                     "</div>")
        # M24 (1.0.6): the row's buttons in their own last cell, not under the indexer's name
        return rid, {
            "name": f"<td>{_e(r.get('name'))}</td>",
            "enable": f"<td>{'<span class=ok>yes</span>' if r.get('enable') else '<span class=mut>no</span>'}</td>",
            "fails": f"<td class='num{' warn' if warn else ''}'>"
                     f"{'<span aria-hidden=true>⚠ </span><span class=sr>failing: </span>' if warn else ''}"
                     f"{ix_fail_cell(fails, _int(r.get('queries')) + _int(r.get('rss_queries')))}</td>",
            "queries": f"<td class=num>{_int(r.get('queries')) + _int(r.get('rss_queries')):,}</td>",
            "grabs": f"<td class=num>{_int(r.get('grabs')):,}"
                     + (f" <span class=mut>({_int(r['failed_grabs']):,} failed)</span>" if _int(r.get("failed_grabs")) else "")
                     + "</td>",
            "avg": f"<td class=num>{answer_time(r.get('avg_ms'))}</td>",
            "flags": f"<td>{indexer_flags_html(fl) + till + since or f'<span class=mut>{IX_FEW_WORDS if r.get("few") is True else "-"}</span>'}</td>",
            "act": f"<td class='act ixact'>{btns}</td>"}
    every = [cells(r) for r in ixs]
    keys, same = same_columns([k for k, _ in cols], [c for _, c in every], keep=("name", "queries"),
                              words=IX_SAME_WORDS, labels={k: _TAG_RX.sub("", th) for k, th in cols})
    head = "<tr>" + "".join(th for k, th in cols if k in keys) + "</tr>"
    by_id = {id(r): c for r, c in zip(ixs, every)}

    def row(r):
        rid, c = by_id[id(r)]
        return f"<tr id={rid}>" + "".join(c[k] for k in keys) + "</tr>"
    if same:
        # review 5 (C5, C7): one fact a line, never a "; " join
        out.append("<p class=mut>The same for every indexer, so not a column:</p><ul class=alist>"
                   + "".join(f"<li>{_e(x)}</li>" for x in same) + "</ul>")
    rows_bad = [row(r) for r in bad[:ROW_CAP]]
    ok_cut = ok[:max(0, ROW_CAP - len(rows_bad))]
    # C23: the ones turned off in Prowlarr after a divider line of their own, not between the enabled ones
    rows_ok = []
    n_off = sum(1 for r in ok_cut if not r.get("enable"))
    for r in ok_cut:
        if not r.get("enable") and n_off and "enable" in keys and not any("ixoff" in x for x in rows_ok):
            rows_ok.append(f"<tr class=ixoff><td colspan={len(keys)}><b>Turned off in Prowlarr ({n_off})</b></td></tr>")
        rows_ok.append(row(r))
    if rows_bad and rows_ok:
        key = "|".join(str(r.get("name")) for r in ixs).encode("utf-8", "replace")
        fid = "mo-ix-" + hashlib.sha1(key).hexdigest()[:8]
        out.append(f"<div class=foldt><input type=checkbox id={fid} class=moret><table><tbody>{head}{''.join(rows_bad)}"
                   f"</tbody><tbody class=more>{''.join(rows_ok)}</tbody></table><label for={fid} class=morel>"
                   f"<span class=mo>Show {len(ok_cut):,} more (working normally or turned off)</span>"
                   "<span class=le>Show only the ones to look at</span></label></div>")
    else:
        out.append(fold_rows("ix-" + str(len(ixs)), head, rows_bad + rows_ok))
    ui = str(pr.get("ui") or "")
    opn = _open_a(ui.rstrip("/") + "/indexers", "prowlarr") if ui else ""
    # the buttons are named only when a row shows them (each the Apps page's own, behind its confirm page)
    # 1.3.0 (X11-5): one without "…" (Retest) is sent at once, so it is not said to ask
    now_, labels_ = [x for x in labels if not x.endswith("…")], labels
    labels = [x for x in labels if x.endswith("…")]
    btn_words = (", ".join(labels[:-1]) + " and " + labels[-1]) if len(labels) > 1 else (labels[0] if labels else "")
    one_press = f"{_e(' and '.join(now_))} on a row tests the indexer at once and changes nothing. " if now_ else ""
    out.append("<p class=mut>" + one_press + (f"{_e(btn_words)} on a row {'shows' if len(labels) == 1 else 'show'} what "
                                  f"{'it changes' if len(labels) == 1 else 'they change'} and "
                                  f"{'asks' if len(labels) == 1 else 'ask'} first (the same buttons as on Apps). "
                                  "Anything else: " if labels else "Anything else: " if labels_ else "To change an indexer: ")
               + "Prowlarr → Indexers" + (f": {opn}" if opn else ".") + "</p>"
               + ("<p class=mut>Flags: <b>slow</b> (the average answer is over the limit: a priority makes no search faster, "
                  "only turning it off does), <b>nothing grabbed</b> "
                  "(queried, but no grabs), <b>failing</b> (many of its queries failed), <b>backed off by Prowlarr</b> "
                  "(Prowlarr has switched it off for a while).</p>" if "flags" in keys else ""))
    return "".join(out)


# a flagged Prowlarr indexer row on Indexers gets the Apps page's buttons for the same flag (fleet_acts,
# the same gates and confirm pages): the flag names the finding key indexer_health_findings gives it on Apps
IX_FLAG_KEYS = (("FAILING", "indexer-failing"), ("SLOW", "indexer-slow"), ("ZERO-YIELD", "indexer-zero-yield"))


def indexer_health_acts(r):
    """the fix buttons for one indexer health row (Prowlarr's id from the fleet report, never from a request)"""
    if not isinstance(r, dict) or not isinstance(r.get("id"), int) or isinstance(r.get("id"), bool):
        return []
    fl = set(x for x in r.get("flags") or [] if isinstance(x, str)) if isinstance(r.get("flags"), list) else set()
    ref = {"indexer": r["id"], "enable": bool(r.get("enable")), "priority": r.get("priority")}
    keys = [k for f, k in IX_FLAG_KEYS if f in fl] + (["prowlarr-failing"] if r.get("disabled_till") else [])
    out, seen = [], set()
    for k in keys:
        for a in fleet_acts("prowlarr", "prowlarr", {"key": k, "ref": ref}):
            if a.get("target") != "all" and a["do"] not in seen:
                seen.add(a["do"])
                out.append(a)
    order = {"prowlarr-retest": 0, "indexer-disable": 1, "indexer-priority": 2}
    return sorted(out, key=lambda a: order.get(a["do"], 9))


def client_card(name):
    """a download client's name as the fleet report gives it -> its Settings → Integrations card, or None"""
    n = str(name or "").lower().replace(" ", "")
    return "qbit" if "qbit" in n or "qbittorrent" in n else "sab" if "sab" in n else \
        "nzbget" if "nzbget" in n else "transmission" if "transmission" in n else "deluge" if "deluge" in n else \
        "rtorrent" if "rtorrent" in n else None


# a download client's status words that say what it is doing, not whether it is connected (SABnzbd's and NZBGet's
# queue status)
CLIENT_ACTIVITY = ("downloading", "idle", "paused", "queued", "fetching", "grabbing", "checking", "verifying",
                   "repairing", "extracting", "moving", "running", "propagating")


def client_buttons_line(card, cfg):
    """Apps → Download clients, under the table: one line a client, "Open qBittorrent ↗" where its address is in the
    config, and whether this tool's buttons for it are on or off, linked to its card (where they are turned on or
    off). Words only: no switch here"""
    if card not in arrtool.DL_CLIENT_LABELS:
        return ""
    name = arrtool.DL_CLIENT_LABELS[card]
    block = (cfg or {}).get(card) if isinstance((cfg or {}).get(card), dict) else {}
    url = str(block.get("url") or "").strip()
    opn = ext_link(url, f"Open {name}") if url.startswith(("http://", "https://")) else ""
    href = f"/settings?tab=integrations&open={card}#int-{card}"
    if card in arrtool.TORRENT_CLIENT_KINDS:
        on = card in arrtool.qbit_writes_conf(cfg or {})["kinds"]
        state = (f"its buttons are <b>on</b> (Remove…, Recheck… and the others on To fix, Storage and Queue, each "
                 f"asking first): <a href='{_e(href)}'>{_e(name)}'s card</a> turns them off" if on else
                 f"its buttons are <b>off</b>: this tool only reads it. <a href='{_e(href)}'>{_e(name)}'s card</a> "
                 "turns them on")
    else:
        state = (f"this tool only reads it (<a href='{_e(href)}'>{_e(name)}'s card</a>)")
    return f"<li>{_e(name)}: {state}." + (f" {opn}" if opn else "") + "</li>"


def client_finding_html(fd, cap, noted):
    """one finding of a download client: its severity, what it says, what to do; the upload cap's own answer"""
    means = CHECK_MEANS.get(str(fd.get("check") or ""), "")
    fix = sentence(str(fd.get("fix") or ""))
    h = f"{sev_pill_html(fd.get('sev'))} {_e(sentence(str(fd.get('msg') or '')))}."
    if means:
        h += f"<div class=mut>{_e(means)}</div>"
    if fix:
        h += f"<div class=mut>{'' if fd.get('sev') == 'info' else 'Fix: '}{_e(fix)}.</div>"
    if fd.get("check") == "qbit-upload" and cap:
        ident = f"{UPLOAD_CAP_ID}{cap}"
        h += ("<div class=pline><span class=mut>You said it is on purpose, so Queue doesn't mention it.</span> "
              + post_form("/fix/ignore", {"id": ident, "days": "0", "back": "/apps#clients"}, "Mention it again",
                          "small") if ident in (noted or ()) else "<div class=pline>"
              + post_form("/fix/ignore", {"id": ident, "days": "forever", "back": "/apps#clients"}, "It's on purpose",
                          "small") + " <span class=mut>Queue then stops mentioning it.</span>") + "</div>"
    return h


def render_fleet_clients(rep, cfg=None, noted=()):
    """Apps → Download clients: each client's connection, what it is doing, queue, downloading, stalled (a problem:
    amber, linked to Queue), unpacking (normal work) and free space, and its findings; then each client's line
    (client_buttons_line: its Open link, its buttons on or off). cfg: the config (its address and switches)."""
    dcs = fleet_client_rows(rep)
    if not dcs:
        return ""
    cap = upload_cap(rep)
    out = ["<table><tr><th>download client</th><th>connection</th><th>activity</th><th class=num>queue</th>"
           "<th class=num>downloading</th><th class=num>stalled</th><th class=num>unpacking</th>"
           "<th class=num>free space</th></tr>"]
    for r in dcs:
        if not r.get("ok"):
            card = client_card(r.get("client"))
            out.append(f"<tr><td>{_e(r.get('client'))}</td><td class=bad colspan=7>not read: "
                       f"{error_fix_html(r.get('why') or '?', card)}"
                       + ("" if card else "<span class=fixline> It comes from Radarr/Sonarr: check it in Radarr/Sonarr's Settings "
                                          "→ Download Clients.</span>") + "</td></tr>")
            continue
        conn = str(r.get("connection") or "")
        # a Usenet client's status word is what it is doing (it answered, so it is connected); a torrent client's is
        # its connection
        doing = conn if conn in CLIENT_ACTIVITY else ""
        conn_w = "connected" if doing or conn == "ok" else conn
        if not doing and conn_w == "connected":
            # a torrent client says only that it is connected: what it is doing, from its own counts
            doing = ("downloading" if _int(r.get("downloading")) > 0 else
                     "unpacking" if _int(r.get("post_processing")) > 0 else
                     "idle" if "queue" in r and _int(r.get("queue")) == 0 else "")
        cls = "ok" if conn_w == "connected" else "warn"
        free = r.get("free_gb")
        stalled = _int(r.get("stalled"))
        st_cell = (f"<td class='num warn'><a href='/queue'>{stalled}</a></td>" if stalled else
                   f"<td class=num>{stalled if 'stalled' in r else '-'}</td>")
        ver = re.sub(r"^[vV](?=\d)", "", str(r.get("version") or ""))       # "v5.1.2" -> "5.1.2", as the others
        out.append(f"<tr><td>{_e(r.get('client'))} <span class=mut>{_e(ver)}</span></td>"
                   f"<td class={cls}>{_e(conn_w or '?')}</td><td{' class=mut' if doing in ('', 'idle') else ''}>"
                   f"{_e(doing or '-')}</td><td class=num>{_int(r.get('queue')) if r.get('counts', True) else '-'}</td>"
                   f"<td class=num>{_int(r.get('downloading')) if r.get('counts', True) else '-'}</td>{st_cell}"
                   f"<td class=num>{_int(r.get('post_processing')) if 'post_processing' in r else '-'}</td>"
                   f"<td class=num>{_e(f'{free:,.1f} GB') if isinstance(free, (int, float)) else '-'}</td></tr>")
        for fd in sorted(r["findings"], key=lambda f: SEV_ORDER.get(str(f.get("sev")), 9))[:20]:
            out.append(f"<tr class=dcf><td></td><td colspan=7>{client_finding_html(fd, cap, noted)}</td></tr>")
    lines = []
    for r in dcs:
        card = str(r.get("kind") or "") if str(r.get("kind") or "") in arrtool.DL_CLIENT_LABELS else \
            client_card(r.get("client"))
        ln = client_buttons_line(card, cfg)
        if ln and ln not in lines:
            lines.append(ln)
    out.append("</table>" + (f"<ul class='alist mut'>{''.join(lines)}</ul>" if lines else
                             "<p class=mut>Fix a client in its own UI.</p>"))
    return "".join(out)


def cutoff_unused_note(f, matrix):
    """1.1.3 (APPS-7): a report from before the check counted a profile's titles: a cutoff-score warning on a profile
    that no monitored title uses (the matrix: all of them are on another one) is a note, as the check now says it"""
    ref = f.get("ref") if isinstance(f.get("ref"), dict) else {}
    m = re.match(r"profile '(.+)': cutoff score \d+ is above ", str(f.get("msg") or "")) \
        if f.get("check") == "cutoff-score" and "titles" not in ref and f.get("sev") == "warn" else None
    # the share is rounded: 100% of more than 100 titles could leave one out
    if not m or not isinstance(matrix, dict) or matrix.get("profile_share") != 100 or not matrix.get("profile") or \
            matrix["profile"] == m.group(1) or not 0 < _int(matrix.get("titles")) <= 100:
        return f
    return dict(f, sev="info", ref=dict(ref, titles=0), msg=f["msg"].replace(", so it never stops upgrading", "") +
                ". No monitored title uses this profile, so it does nothing now")


def plain_protocol(r):
    """a queue row with its protocol as "torrent" or "usenet": some Lidarr versions name it by its class
    ("TorrentDownloadProtocol"). arrtool treats such a download as not known to be a torrent (it only ever leaves the
    queue), so the row says that its torrent stays in the client"""
    word = arrtool.plain_protocol_word(r.get("protocol"))
    if word == str(r.get("protocol") or "").lower():
        return r
    r = dict(r, protocol=word)
    if word == "torrent" and r.get("category") and not r.get("keep_in_client") and not r.get("listed_only"):
        r["keep_in_client"] = "Lidarr's downloads only leave its queue"
    return r


def clean_report(kind, rep):
    """a report file from this or another arrtool version, or hand-edited: keep only the shapes the pages read"""
    if not isinstance(rep, dict):
        return None
    rep = dict(rep)
    if kind in ("queue", "torrents", "blocklist", "regret", "usenet"):    # from before 1.2.6: an address, key and all
        rep = {k: v if k == "settings" else arrtool.no_addresses(v) for k, v in rep.items()}
    if kind == "fleet":
        inst = rep.get("instances") if isinstance(rep.get("instances"), dict) else {}
        rep["instances"] = {}
        for k, v in inst.items():
            if not isinstance(v, dict):
                continue
            v = dict(v)
            for key in ("health", "findings"):
                v[key] = [x for x in v.get(key) or [] if isinstance(x, dict)] if isinstance(v.get(key), list) else []
            v["health"] = [arrtool.health_row(h) for h in v["health"]]
            if isinstance(v.get("ui"), str):            # a report from before 1.2.4 can hold an address with a key in it
                v["ui"] = arrtool.link_base(v["ui"])
            rep["instances"][str(k)] = v
        rep["drift"] = [d for d in rep.get("drift") or [] if isinstance(d, dict)] \
            if isinstance(rep.get("drift"), list) else []
        pr = rep.get("prowlarr") if isinstance(rep.get("prowlarr"), dict) else None
        if pr is not None:
            pr = dict(pr)
            for key in ("health", "findings"):
                pr[key] = [x for x in pr.get(key) or [] if isinstance(x, dict)] if isinstance(pr.get(key), list) else []
            pr["health"] = [arrtool.health_row(h) for h in pr["health"]]
            if isinstance(pr.get("ui"), str):
                pr["ui"] = arrtool.link_base(pr["ui"])
        rep["prowlarr"] = pr
        if isinstance(rep.get("unreachable_ui"), dict):
            rep["unreachable_ui"] = {str(n): arrtool.link_base(u) for n, u in rep["unreachable_ui"].items()}
        br = rep.get("cloudflare") if isinstance(rep.get("cloudflare"), dict) else None
        if br is not None:
            br = dict(br)
            for key in ("findings", "backoff", "bypassed", "failing"):
                br[key] = [x for x in br.get(key) or [] if isinstance(x, dict)] if isinstance(br.get(key), list) else []
        rep["cloudflare"] = br
        rep["unreachable"] = _strs(rep.get("unreachable"))
        rep["new"] = _strs(rep.get("new"))
        for v in rep["instances"].values():
            v["findings"] = [cutoff_unused_note(f, v.get("matrix")) for f in v["findings"]]
        return rep
    if kind == "search":
        for k in ("snoozed", "give_up", "near_miss_reasons"):
            rep[k] = [r for r in rep.get(k) or [] if isinstance(r, (dict, list))] if isinstance(rep.get(k), list) else []
        rep["lanes"] = {str(k): v for k, v in (rep.get("lanes") or {}).items() if isinstance(v, dict)} \
            if isinstance(rep.get("lanes"), dict) else {}
        fx = rep.get("fix_lanes") if isinstance(rep.get("fix_lanes"), dict) else {}
        rep["own_score"] = {str(n): v for n, v in rep["own_score"].items() if isinstance(v, dict)} \
            if isinstance(rep.get("own_score"), dict) else {}
        rep["fix_lanes"] = {"error": str(fx["error"])[:200]} if fx.get("error") else {
            L: dict(v, rows=[x for x in v.get("rows") or [] if isinstance(x, dict)]
                    if isinstance(v.get("rows"), list) else [],
                    cant=[x for x in v.get("cant") or [] if isinstance(x, dict)]
                    if isinstance(v.get("cant"), list) else [])
            for L, v in fx.items() if L in SWEEP_FIX_LANES and isinstance(v, dict)}
        b = rep.get("budget") if isinstance(rep.get("budget"), dict) else None
        if b is not None:
            b = dict(b)
            b["indexers"] = [x for x in b.get("indexers") or [] if isinstance(x, dict)] \
                if isinstance(b.get("indexers"), list) else []
        rep["budget"] = b
        return rep
    if kind == "templates":
        return clean_templates(rep)
    if kind in ("queue", "trash"):
        rep["rows"] = [r for r in rep.get("rows") or [] if isinstance(r, dict)] \
            if isinstance(rep.get("rows"), list) else []
        for k in ("grab_loops", "qb_only", "arr_only", "tracker_errors", "delayed", "normal", "early_imports"):
            rep[k] = [r for r in rep.get(k) or [] if isinstance(r, dict)] if isinstance(rep.get(k), list) else []
        for x in rep["grab_loops"]:
            # why each grab left the queue ([text, count] pairs), the arr's own messages, one hint
            x["why"] = [[str(w[0])[:200], _int(w[1])] for w in x.get("why") or []
                        if isinstance(w, (list, tuple)) and len(w) == 2][:5] if isinstance(x.get("why"), list) else []
            x["said"] = _strs(x.get("said"))[:3] if isinstance(x.get("said"), list) else []
            x["last"] = {str(k)[:200]: v for k, v in x["last"].items() if local_dt(v)} \
                if isinstance(x.get("last"), dict) else {}
            x["hint"] = str(x.get("hint") or "")[:400]
            x["app_name"] = str(x.get("app_name") or "")[:20]
        rep["qbit"] = rep.get("qbit") if isinstance(rep.get("qbit"), dict) else {}
        for k in ("rows", "delayed", "normal"):
            # the rows are grouped by library and reason: a damaged one of these is none, and the page still opens
            rep[k] = [plain_protocol(dict(r, **{x: _key(r[x]) for x in ("instance", "category") if x in r})) for r in rep[k]]
    else:
        inst = rep.get("instances") if isinstance(rep.get("instances"), dict) else {}
        rep["instances"] = {str(k): v for k, v in inst.items() if isinstance(v, dict)}
        for v in rep["instances"].values():
            for k in ("rows", "flagged", "moves"):
                if not isinstance(v.get(k), list):
                    v[k] = []
            v["rows"] = [r for r in v["rows"] if isinstance(r, dict)]
            v["flagged"] = [r for r in v["flagged"] if isinstance(r, dict)]
            if "stalled_good_tier" in v:
                v["stalled_good_tier"] = [r for r in v["stalled_good_tier"] if isinstance(r, dict)] \
                    if isinstance(v["stalled_good_tier"], list) else []
            v["moves"] = [m for m in v["moves"] if isinstance(m, (list, tuple)) and len(m) == 2]
        if kind == "upgrades":
            for r in (r for v in rep["instances"].values() for r in v["flagged"] if "chain" in r):
                r["chain"] = [c for c in _lst(r["chain"]) if isinstance(c, dict)]      # PAGE-8
            rep = real_ranks_only(rep)
    return rep


def _int(x):
    try:
        return int(x)
    except (TypeError, ValueError, OverflowError):       # json reads 1e999 as infinity
        return 0


def _num(x):
    """a report's number (a size, a count) or 0: never a crash on a hand-edited or older report"""
    if isinstance(x, bool):
        return 0
    try:
        v = float(x)
    except (TypeError, ValueError, OverflowError):
        return 0
    return v if v == v and v not in (float("inf"), float("-inf")) else 0


def _num_txt(x):
    """a number from a report as short text (92.5, 80), '?' for anything else"""
    return f"{x:g}" if isinstance(x, (int, float)) and not isinstance(x, bool) else "?"


def _lst(x):
    """a report's list, or an empty one for any other value (a damaged or hand-edited file never takes a page down)"""
    return x if isinstance(x, list) else []


def _key(x):
    """a report's value to look up in a dict or a set: itself, or None for one that can't be a key (a list, an object)"""
    return x if isinstance(x, (str, int, float, tuple)) else None


def _strs(x):
    return [str(v) for v in x] if isinstance(x, list) else [str(x)] if x else []


