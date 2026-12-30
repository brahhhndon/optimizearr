"""Profile templates: arrtool profile-templates turns TRaSH's quality-profile JSON and Dictionarry's database into this
tool's own quality_profiles entries (read-only, public GETs only), and the Templates page stages one for one
library's base profile into the pending instances.json (looked up again by id, never from the form; refused on
protect, unusable templates and the wrong app; checked by the model). Offline: fake fetches.
Run: python3 -m unittest discover -s tests -v"""
import json, os, re, sqlite3, sys, unittest, unittest.mock, urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402
import test_ui as U  # noqa: E402
import test_title_page as P3  # noqa: E402

TRASH_RADARR = {
    "trash_id": "x", "name": "HD Bluray + WEB", "trash_description": "Covers:<br>- <b>WEBDL</b> 1080p",
    "trash_url": "https://trash-guides.info/Radarr/x/#hd", "upgradeAllowed": True, "cutoff": "Bluray-1080p",
    "minFormatScore": 0, "cutoffFormatScore": 10000, "minUpgradeFormatScore": 1, "language": "Original",
    "items": [{"name": "Bluray-1080p", "allowed": True},
              {"name": "WEB 1080p", "allowed": True, "items": ["WEBRip-1080p", "WEBDL-1080p"]},
              {"name": "WEB 2160p", "allowed": False, "items": ["WEBRip-2160p", "WEBDL-2160p"]},
              {"name": "Unknown", "allowed": False}],
    "formatItems": {"HD Bluray Tier 01": "a", "BR-DISK": "b"}}
TRASH_FRENCH = dict(TRASH_RADARR, name="French", language="French")
TRASH_BADCUT = dict(TRASH_RADARR, name="Bad cutoff", cutoff="Remux-2160p")
TRASH_SONARR = {"name": "WEB-1080p", "upgradeAllowed": True, "cutoff": "WEB 1080p", "language": "Original",
                "trash_url": "https://evil.example/", "minFormatScore": 0, "cutoffFormatScore": 10000,
                "items": [{"name": "WEB 1080p", "allowed": True, "items": ["WEBRip-1080p", "WEBDL-1080p"]}]}


def trash_fetch(calls):
    files = {"radarr": {"hd-bluray-web.json": TRASH_RADARR, "french.json": TRASH_FRENCH,
                        "bad-cutoff.json": TRASH_BADCUT},
             "sonarr": {"web-1080p.json": TRASH_SONARR}}

    def fetch(url, limit=None):
        calls.append(url)
        for app, fs in files.items():
            if url == T.TRASH_QP_LIST.format(app=app):
                return json.dumps([{"name": n, "type": "file", "download_url": "https://evil.example/x"}
                                   for n in fs] + [{"name": "../x.json", "type": "file"},
                                                   {"name": "sub", "type": "dir"}]).encode()
            for n, doc in fs.items():
                if url == T.TRASH_QP_RAW.format(app=app, name=n):
                    return json.dumps(doc).encode()
        raise urllib.error.HTTPError(url, 404, "nope", {}, None)
    return fetch


def dict_db():
    db = sqlite3.connect(":memory:")
    db.executescript("""
        create table quality_profiles (name, description, upgrades_allowed, minimum_custom_format_score,
            upgrade_until_score, upgrade_score_increment);
        create table quality_api_mappings (quality_name, arr_type, api_name);
        create table quality_profile_qualities (quality_profile_name, quality_name, quality_group_name, position,
            enabled, upgrade_until);
        create table quality_group_members (quality_profile_name, quality_group_name, quality_name, position);
        create table quality_profile_languages (quality_profile_name, language_name, type);
        create table quality_profile_custom_formats (quality_profile_name, custom_format_name, arr_type, score);
        insert into quality_profiles values ('1080p Remux', '**Lossless** [wiki](https://x)', 1, 200000, 1000000, 1);
        insert into quality_api_mappings values ('Remux-1080p', 'sonarr', 'Bluray-1080p Remux');
        insert into quality_profile_qualities values ('1080p Remux', null, '1080p Remux', 0, 1, 1);
        insert into quality_profile_qualities values ('1080p Remux', 'Remux-2160p', null, 1, 0, 0);
        insert into quality_group_members values ('1080p Remux', '1080p Remux', 'Bluray-1080p', 1);
        insert into quality_group_members values ('1080p Remux', '1080p Remux', 'Remux-1080p', 0);
        insert into quality_profile_languages values ('1080p Remux', 'Any', 'simple');
        insert into quality_profile_custom_formats values ('1080p Remux', 'A', 'all', 10);
    """)
    return db


class Convert(unittest.TestCase):
    def test_trash(self):
        calls = []
        tpls, notes = T.trash_templates(trash_fetch(calls))
        by = {t["id"]: t for t in tpls}
        self.assertEqual(set(by), {"trash:radarr:hd-bluray-web", "trash:radarr:french", "trash:radarr:bad-cutoff",
                                   "trash:sonarr:web-1080p"})
        self.assertFalse(any("evil" in c or ".." in c for c in calls), calls)     # listed URLs are never followed
        hd = by["trash:radarr:hd-bluray-web"]
        self.assertEqual(hd["value"], {"qualities": ["Bluray-1080p", {"name": "WEB 1080p",
                                                                      "qualities": ["WEBRip-1080p", "WEBDL-1080p"]}],
                                       "cutoff": "Bluray-1080p", "upgrade_allowed": True, "language": "Original"})
        self.assertEqual(hd["about"], "Covers:\n- WEBDL 1080p")
        self.assertEqual(hd["scores"]["formats"], 2)
        self.assertEqual(hd["unusable"], [])
        fr = by["trash:radarr:french"]
        self.assertEqual(fr["unusable"], [])                            # its language is left out, not a block
        self.assertNotIn("language", fr["value"])
        self.assertIn("French", fr["left_out"][0])
        self.assertIn("upgrade-until", by["trash:radarr:bad-cutoff"]["unusable"][0])
        so = by["trash:sonarr:web-1080p"]
        self.assertNotIn("language", so["value"])                       # Sonarr 4+ profiles have none
        self.assertEqual(so["url"], "https://trash-guides.info/")      # a foreign link is not kept
        for t in tpls:
            if not t["unusable"]:
                self.assertEqual(T.profile_conf_errors("x", {"app": t["app"], "mode": "tiered",
                                                             "quality_profiles": {"P": t["value"]}}), [], t["id"])

    def test_the_test_profile_is_skipped_and_a_description_is_whole(self):
        """1.3.0 (F11-5): TRaSH's base-profile.json is a profile they test with"""
        read = []

        def fetch(url, limit=None):
            read.append(url)
            if "api.github.com" in url:
                return json.dumps([{"name": n, "type": "file"} for n in ("base-profile.json", "web.json")]).encode()
            return json.dumps(TRASH_RADARR).encode()
        tpls, _ = T.trash_templates(fetch)
        self.assertEqual([t["id"] for t in tpls], ["trash:radarr:web", "trash:sonarr:web"])
        self.assertFalse([u for u in read if u.endswith("base-profile.json")])
        h = S.render_templates({"at": "2026-12-08T05:40:00", "templates": tpls, "notes": []}, {})
        self.assertIn("<div class=mut>Covers: - WEBDL 1080p</div>", h)
        long = [dict(tpls[0], about="word " * 100)]
        self.assertRegex(S.render_templates({"at": "x", "templates": long, "notes": []}, {}), r"word…</div>")

    def test_dictionarry(self):
        tpls, notes = T.dict_templates(dict_db())
        self.assertEqual(notes, [])
        by = {t["id"]: t for t in tpls}
        r, s = by["dict:radarr:1080p-remux"], by["dict:sonarr:1080p-remux"]
        self.assertEqual(r["value"], {"qualities": [{"name": "1080p Remux", "qualities": ["Remux-1080p",
                                                                                        "Bluray-1080p"]}],
                                      "cutoff": "1080p Remux", "upgrade_allowed": True, "language": "Any"})
        self.assertEqual(s["value"]["qualities"][0]["qualities"], ["Bluray-1080p Remux", "Bluray-1080p"])
        self.assertNotIn("language", s["value"])
        self.assertEqual(r["about"], "Lossless wiki")
        self.assertEqual(r["scores"], {"min": 200000, "until": 1000000, "min_upgrade": 1, "formats": 1})

    def test_unsafe_names_are_unusable(self):
        val, why = T.template_value([("<script>", None)], "<script>", True, None, "radarr")
        self.assertTrue(why)
        val, why = T.template_value([("A", None), ("A", None)], "A", True, None, "radarr")
        self.assertIn("'A' appears twice", why)


class Command(P3.Base):
    def test_run_marks_changes_and_reads_nothing_from_an_arr(self):
        model = self.svc.load_model()
        model.state_dir = self.sd
        calls = []
        f = trash_fetch(calls)
        with unittest.mock.patch.object(T, "fetch_url", f), \
                unittest.mock.patch.object(T, "dict_database", lambda fetch=None: (dict_db(), [], 0)):
            self.assertEqual(_testenv.quiet(T.cmd_profile_templates, model, None), 0)
            path = T.state_path(model, T.TEMPLATES_REPORT)
            with open(path) as fh:
                rep = json.load(fh)
            self.assertEqual(len(rep["templates"]), 6)
            self.assertFalse(any(t["changed"] or t["new"] for t in rep["templates"]))
            TRASH_SONARR["upgradeAllowed"] = False
            try:
                _testenv.quiet(T.cmd_profile_templates, model, None)
            finally:
                TRASH_SONARR["upgradeAllowed"] = True
            with open(path) as fh:
                rep = json.load(fh)
        ch = [t["id"] for t in rep["templates"] if t["changed"]]
        self.assertEqual(ch, ["trash:sonarr:web-1080p"])
        self.assertTrue(all("github" in c for c in calls), calls)


def write_report(sd):
    tpls, _ = T.trash_templates(trash_fetch([]))
    dt, _ = T.dict_templates(dict_db())
    U.wj(os.path.join(sd, T.TEMPLATES_REPORT), {"at": "2026-12-08T05:40:00", "templates": tpls + dt, "notes": []})


class Stage(P3.Base):
    def setUp(self):
        super().setUp()
        write_report(self.sd)
        U.wj(os.path.join(self.sd, "fleet.json"), P3.FLEET)

    def pending(self):
        with open(os.path.join(self.svc.pending_dir, "instances.json")) as fh:
            return json.load(fh)["instances"]

    def test_stage_by_id(self):
        name = self.svc.stage_template({"template": "trash:radarr:hd-bluray-web", "target": "radarr|1080p",
                                        "value": "ignored"})
        self.assertIn("HD Bluray + WEB", name)
        qp = self.pending()["radarr"]["quality_profiles"]["1080p"]
        self.assertEqual(qp["cutoff"], "Bluray-1080p")
        self.assertNotIn("language", qp)            # the test config's radarr has features.profile_language_any
        self.assertIn("language left out", name)
        self.assertTrue(qp["_template"].startswith("TRaSH: HD Bluray + WEB (trash:radarr:hd-bluray-web"))
        with open(self.svc.config_path) as fh:
            self.assertNotIn("quality_profiles", json.load(fh)["instances"]["radarr"])   # live config untouched
        # the instance + profile fields work when the Apps check hasn't read the profiles
        self.svc.stage_template({"template": "dict:sonarr:1080p-remux", "instance": "sonarr", "profile": "1080p"})
        self.assertEqual(self.pending()["sonarr"]["quality_profiles"]["1080p"]["cutoff"], "1080p Remux")

    def test_refusals(self):
        bad = [{"template": "trash:radarr:bad-cutoff", "target": "radarr|1080p"},          # unusable
               {"template": "trash:radarr:nope", "target": "radarr|1080p"},                # not in the report
               {"template": "../x", "target": "radarr|1080p"},
               {"template": "trash:sonarr:web-1080p", "target": "radarr|1080p"},           # wrong app
               {"template": "trash:radarr:hd-bluray-web", "target": "radarr-4k|2160p"},    # protected
               {"template": "trash:radarr:hd-bluray-web", "target": "radarr|1080p · Keep"},  # a variant
               {"template": "trash:radarr:hd-bluray-web", "target": "nope|1080p"}]
        for f in bad:
            with self.assertRaises(ValueError, msg=f):
                self.svc.stage_template(f)
        self.assertEqual(self.svc.pending_files(), {})

    def test_a_4k_only_template_is_not_for_a_managed_1080p_library(self):
        """1.2.10 (F11-1): it stops every 1080p release there. A 4K library and a Language guards only one take it, and
        so does any library a template that allows 1080p too"""
        def tpl(n, qs):
            return {"id": f"trash:radarr:{n}", "source": "TRaSH", "app": "radarr", "name": n, "about": "", "url": "",
                    "value": {"qualities": qs, "cutoff": "Bluray-2160p", "upgrade_allowed": True}, "scores": {},
                    "unusable": [], "left_out": [], "changed": False, "new": False}
        only = ["Bluray-2160p", {"name": "WEB 2160p", "qualities": ["WEBRip-2160p", "WEBDL-2160p"]}]
        U.wj(os.path.join(self.sd, T.TEMPLATES_REPORT), {"at": "2026-12-08T05:40:00", "notes": [], "templates": [
            tpl("only4k", only), tpl("both", only + ["Bluray-1080p"])]})
        ic = self.svc.cfg["instances"]["radarr"]

        def stage(n):
            return self.svc.stage_template({"template": f"trash:radarr:{n}", "target": "radarr|1080p"})

        def row(n):
            h = S.render_templates(self.svc.report("templates"), self.svc.profiles_page(), insts=self.svc.cfg["instances"])
            return next(r for r in h.split("<tr>") if f"<span class=t>{n}</span>" in r)
        with self.assertRaisesRegex(ValueError, "2160p and no 1080p.*Nothing was staged for radarr"):
            stage("only4k")
        self.assertEqual(self.svc.pending_files(), {})
        self.assertRegex(row("only4k"), "Not for the 1080p profiles of radarr[^:<]*: it allows 2160p and no 1080p")
        self.assertNotRegex(row("only4k"), r"value='radarr['|]")           # another library may still take it
        self.assertIn("value='radarr|1080p'", row("both"))
        self.assertIn("both", stage("both"))
        # a 4K profile by its name in that library (Radarr's own Ultra-HD) takes it; its 1080p one still doesn't
        fleet = json.loads(json.dumps(P3.FLEET))
        qp = fleet["instances"]["radarr"]["profiles"]["quality"]
        qp.append(dict(qp[0], id=9, name="Ultra-HD"))
        U.wj(os.path.join(self.sd, "fleet.json"), fleet)
        self.assertIn("value='radarr|Ultra-HD'", row("only4k"))
        self.assertNotIn("value='radarr|1080p'", row("only4k"))
        self.assertIn("only4k", self.svc.stage_template({"template": "trash:radarr:only4k", "target": "radarr|Ultra-HD"}))
        with self.assertRaisesRegex(ValueError, "Nothing was staged for radarr · 1080p"):
            stage("only4k")
        for change in ({"uhd": True}, {"mode": "addon"}):
            with self.subTest(change=change), unittest.mock.patch.dict(ic, change):
                self.assertEqual(S.template_fit(tpl("only4k", only), "radarr", ic), "")
                self.assertIn("value='radarr|1080p'", row("only4k"))
        with unittest.mock.patch.dict(ic, {"uhd": True}):
            self.assertIn("only4k", stage("only4k"))

    def test_page(self):
        html = S.render_templates(self.svc.report("templates"), self.svc.profiles_page())
        self.assertIn("action='/changes/template'", html)
        self.assertIn("value='radarr|1080p'", html)
        self.assertNotIn("radarr-4k|", html)                               # protected: never a target
        self.assertIn("can&#x27;t be staged", html.replace("'", "&#x27;"))
        self.assertIn("Scores stay", html)
        self.assertNotIn("evil.example", html)
        only = S.render_templates(self.svc.report("templates"), self.svc.profiles_page(),
                                  {"source": "Dictionarry", "app": "sonarr"})
        self.assertIn("1080p Remux", only)
        self.assertNotIn("HD Bluray + WEB", only)
        self.assertIn("name=back value='/templates?source=Dictionarry&amp;app=sonarr'", only)
        empty = S.render_templates(None, {})
        self.assertIn("No profile templates yet", empty)

    def test_a_library_first_then_only_what_it_takes(self):
        """1.3.0 (F11-7)"""
        def tpl(n, app="radarr", bad=()):
            return {"id": f"trash:{app}:x{abs(hash(n))}", "source": "TRaSH", "app": app, "name": n, "about": "", "url": "",
                    "value": {"qualities": ["Bluray-2160p"] if n == "Only 4K" else ["Bluray-1080p"], "cutoff": "Bluray-1080p",
                              "upgrade_allowed": True}, "scores": {}, "unusable": list(bad), "left_out": []}
        rep = {"at": "2026-12-08T05:40:00", "notes": [], "templates": [
            tpl("Plain"), tpl("Only 4K"), tpl("Broken", bad=["x"]), tpl("[German] HD"), tpl("Series", "sonarr")]}

        def show(q=None, profiles=None):
            return S.render_templates(rep, profiles or self.svc.profiles_page(), q, insts=self.svc.cfg["instances"])

        def names(h):
            return re.findall(r"<span class=t>([^<]+)</span>", h)
        h = show({"lib": "radarr"})
        self.assertEqual(names(h), ["Plain", "[German] HD"])
        self.assertIn("2 templates left out", h)
        self.assertEqual(set(re.findall(r"<option value='([a-z0-9-]+)\|", h)), {"radarr"})
        self.assertIn("name=back value='/templates?lib=radarr'", h)
        self.assertIn("<a href='/templates?source=TRaSH&amp;lib=radarr'", h.replace("TRaSH&lib", "TRaSH&amp;lib"))
        self.assertNotIn("aria-label='App'", h)
        main, fold = h.split("<details class=hfold><summary>For French or German releases (1)</summary>")
        self.assertIn(">Plain<", main)
        self.assertIn("[German] HD", fold)
        every = show()                                           # none picked: every one, folded, and the picker
        self.assertEqual(len(names(every)), 5)
        self.assertIn("Pick a library to see only what fits it", every)
        self.assertIn("href='/templates?lib=radarr'", every)
        self.assertNotIn("<section class=fold><details open>", every)
        self.assertNotIn("lib=radarr-4k'", every)                # protected: nothing may be staged there
        self.assertEqual(len(names(show({"lib": "radarr-4k"}))), 5)
        pp = self.svc.profiles_page()
        lone = dict(pp, libraries=[x for x in pp["libraries"] if x["instance"] == "radarr"])
        self.assertEqual(names(show(profiles=lone)), ["Plain", "[German] HD"])       # the only library: picked by itself
        for back, ok in (("/templates?lib=radarr", True), ("/templates?source=TRaSH&lib=tv-4k", True),
                         ("/templates?lib=a&msg=x", False), ("/templates?lib=//evil", False), ("/templates?lib=x\n", False)):
            self.assertEqual(bool(S.TEMPLATE_BACK_RX.match(back)), ok, back)

    def test_wiring(self):
        self.assertIn("profile-templates", S.RUN_NOW)
        self.assertFalse(S.DEFAULTS["jobs"]["profile-templates"]["enabled"])
        self.assertIn(("/templates", "Templates"), S.SUB_TABS["/trash"][1])
        self.assertIn("/templates", S.NAV_PAGES)
        self.assertIn("/changes/template", S.CHANGE_POSTS)


class Http(P3.Http):
    def test_post(self):
        self.start()
        write_report(self.svc.state_dir)
        ck = self.set_password()
        code, _, h = self.req("POST", "/changes/template", self.html(ck),
                              {"template": "trash:radarr:hd-bluray-web", "instance": "radarr", "profile": "1080p",
                               "back": "/templates?app=radarr"})
        self.assertEqual(code, 303)
        self.assertTrue(h["Location"].startswith("/templates?app=radarr&msg="), h["Location"])
        self.assertIn("instances.json", self.svc.pending_files())
        code, _, h = self.req("POST", "/changes/template", self.html(ck),
                              {"template": "trash:radarr:hd-bluray-web", "instance": "radarr", "profile": "1080p",
                               "back": "https://evil/"})
        self.assertTrue(h["Location"].startswith("/templates?msg="), h["Location"])
        code, _, h = self.req("POST", "/changes/template", self.html(ck),
                              {"template": "trash:radarr:bad-cutoff", "instance": "radarr", "profile": "1080p"})
        self.assertTrue(h["Location"].startswith("/templates?error="), h["Location"])
        self.assertEqual(self.req("POST", "/changes/template", {"Accept": "text/html"},
                                  {"template": "trash:radarr:hd-bluray-web"})[0], 403)        # cross-origin
        self.assertEqual(self.req("GET", "/templates", ck)[0], 200)
        self.assertEqual(self.req("GET", "/api/templates", ck)[0], 200)


if __name__ == "__main__":
    unittest.main()
