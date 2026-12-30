# the sidebar, as the arr apps lay theirs out: the pages looked at most, then a few sections, then Settings. Pages that
# overlap sit together as one hub: the sidebar names the hub and the hub's pages show tabs (HUB_TABS, plain links; every
# old URL still works). On a phone it folds behind a Menu toggle (a checkbox and CSS: no JavaScript)
# 1.0.5: in the order of setting up (the apps, then their keys, what the jobs do and when, where results go), then
# what is set once; Settings opens on the first (SETTINGS_FIRST)
SETTINGS_TABS = (("libraries", "Libraries"), ("integrations", "Integrations"), ("keys", "Keys"), ("rules", "Rules"),
                 ("schedule", "Schedule"), ("notifications", "Notifications"), ("login", "Login"),
                 ("general", "General"), ("import", "Import settings"))
SETTINGS_FIRST = SETTINGS_TABS[0][0]
# Settings tabs that moved: the old ?tab= -> (the tab it lives on now, the anchor of its section there)
SETTINGS_TAB_MOVED = {"backups": ("general", "config-backups")}
# Changes to apply sits with To fix and Queue: every staged change from any page waits there for plan and Apply
NAV_MAIN = (("/", "Status"), ("/fix", "To fix"), ("/queue", "Queue"), ("/changes", "Changes to apply"))
NAV_MORE = (("Library", (("/wanted", "Wanted"), ("/upgrades", "Upgrades"), ("/mismatches", "Mis-scored files"),
                         ("/storage", "Storage"), ("/trends", "Trends"))),
            # 1.1.2: the Ladder, one library's ranks, scores and profiles on one page (24_ladder_editor.py), the rank
            # editor. 1.1.5: it took in Ranks (/tiers), and Preferences became Styles (/preferences): PAGE_ALIASES
            ("Ranks and profiles", (("/ladder", "Ladder"), ("/styles/about", "Styles"), ("/profiles", "Profiles"))),
            ("Media server", (("/media", "Media servers"), ("/leaving-soon", "Leaving Soon"))),
            ("System", (("/setup", "Setup"), ("/apps", "Apps"), ("/indexers", "Indexers"),
                        ("/system/tasks", "Tasks and logs"), ("/activity", "Activity log"))))
# Settings is one link: the page shows its tabs
NAV_END = (("/settings", "Settings"),)
# the hubs: (sidebar path, its name, its tabs). A tab that isn't in the sidebar marks its hub's link there. A hub's own
# page's tab has the hub's name (1.1.2: one name in the sidebar, the tab, the heading and the browser tab)
HUB_TABS = (("/changes", "Changes to apply", (("/changes", "Changes to apply"), ("/undo", "All undos"),
                                                  ("/backups", "Undo an apply"))),
            ("/upgrades", "Upgrades", (("/upgrades", "Upgrades"), ("/search", "Upgrade search"))),
            ("/mismatches", "Mis-scored files", (("/mismatches", "Mis-scored files"), ("/naming", "Naming fix"),
                                                  ("/language", "Not in your language"))),
            ("/trends", "Trends", (("/trends", "Trends"), ("/report/weekly", "Weekly report"))),
            # 1.1.5: the Ladder's own tabs (LADDER_TABS, 24_ladder_editor.py) and the pages beside it, one row
            ("/ladder", "Ladder", (("/ladder", "Ladder"), ("/ladder?tab=groups", "Groups"),
                                   ("/ladder?tab=own", "Your ranks and formats"),
                                   ("/explain", "Explain a release"), ("/trash", "Other guides"))),
            # Titles by style keeps its address (/styles), so the bookmarks and links to a list still land on it
            ("/styles/about", "Styles", (("/styles/about", "Styles"), ("/styles", "Titles by style"))),
            ("/profiles", "Profiles", (("/profiles", "Profiles"), ("/profiles/lidarr", "Lidarr"))),
            ("/media", "Media servers", (("/media?server=plex", "Plex"), ("/media?server=jellyfin", "Jellyfin"),
                                         ("/media?server=emby", "Emby"))),
            ("/setup", "Setup", (("/setup", "Setup"), ("/wizard", "Setup wizard"),
                                 ("/setup/recommended", "Recommended setup"))),
            ("/system/tasks", "Tasks and logs", (("/system/tasks", "Tasks and logs"), ("/system/logs", "Logs"),
                                                 ("/system/about", "About and support"))),
            ("/queue", "Queue", (("/queue", "Queue"), ("/queue/strikes", "Strikes"))))
# 1.1.5: a hub's tab that is several pages: its address (its first page's) -> the pages, a second row under the tabs
SUB_TABS = {"/trash": ("Other guides", (("/trash", "TRaSH and Dictionarry"), ("/templates", "Templates")))}
SUB_OF = {u: top for top, (_, row) in SUB_TABS.items() for u, _ in row}
# 1.3.0 (I6-4): a hub's page with no tab of its own: (its address, its name, the tab it goes with, marked on it). What if is
# a button on the Ladder's Groups tab; its page keeps the answers and the links that fill it in
HUB_MORE = {"/ladder": (("/what-if", "What if", "/ladder?tab=groups"),)}
MORE_OF = {u: tab for row in HUB_MORE.values() for u, _, tab in row}


def hub_pages(hub=None):
    """[(address, name, the hub's or second row's name)]: every page the hubs' tabs hold, or one hub's; a tab that is
    several pages (SUB_TABS) as each of them, and the pages with no tab (HUB_MORE)"""
    return [x for h, name, tabs in HUB_TABS if hub in (None, h) for x in [y for u, t in tabs for y in (
        [(p, n, SUB_TABS[u][0]) for p, n in SUB_TABS[u][1]] if u in SUB_TABS else [(u, t, name)])]
        + [(u, t, name) for u, t, _ in HUB_MORE.get(h, ())]]


# each hub page's title (as page() gets it; "Log: x" goes by "Log") -> its path, for the tabs
HUB_TITLE_PATH = {"Changes": "/changes", "Undo an apply": "/backups", "Undo": "/undo", "Upgrades": "/upgrades", "Search": "/search",
                  "Why not": "/search", "Mismatches": "/mismatches", "Naming fix": "/naming",
                  "Not in your language": "/language", "Profiles": "/profiles",
                  "Templates": "/templates", "Lidarr": "/profiles/lidarr", "Ladder": "/ladder",
                  "Styles": "/styles/about", "Titles by style": "/styles",
                  "Other guides": "/trash", "What if": "/what-if",
                  "Explain a release": "/explain", "Explain": "/explain", "Trends": "/trends",
                  "Weekly report": "/report/weekly", "Setup": "/setup", "Setup wizard": "/wizard",
                  "Recommended setup": "/setup/recommended",
                  "Tasks": "/system/tasks", "Logs": "/system/logs", "Log": "/system/logs", "About": "/system/about",
                  "Plex": "/media?server=plex", "Jellyfin / Emby": "/media?server=jellyfin", "Queue": "/queue",
                  "Strikes": "/queue/strikes"}
# other names a page answers to (old addresses and the sidebar's words): each a plain redirect to the page's own
# address, the query kept (a checked query only)
PAGE_ALIASES = {"/fleet": "/apps", "/scorecard": "/indexers", "/activity-log": "/activity", "/history": "/activity",
                "/plex": "/media?server=plex",
                # 1.1.5: Ranks' own fields (q, sug, at=legacy) open the Ladder's tab that has them now (ladder_tab)
                "/tiers": "/ladder", "/preferences": "/styles/about"}
_ALIAS_QUERY_RX = re.compile(r"^[\w=&%.+-]{1,200}\Z")
# a 404's "Did you mean": addresses people guess, and the page they mean (fixed; the guess is never echoed as a link)
NOT_FOUND_GUESS = {"/system": ("/system/tasks", "Tasks"), "/tasks": ("/system/tasks", "Tasks"),
                   "/jobs": ("/system/tasks", "Tasks"), "/logs": ("/system/logs", "Logs"),
                   "/log": ("/system/logs", "Logs"), "/about": ("/system/about", "About"),
                   "/status": ("/", "Status"), "/home": ("/", "Status"), "/index.html": ("/", "Status"),
                   "/quarantine": ("/storage?view=quarantine", "Storage → Quarantine"),
                   "/config": ("/settings", "Settings"), "/keys": ("/settings?tab=keys", "Settings → Keys"),
                   "/libraries": ("/settings?tab=libraries", "Settings → Libraries"),
                   "/integrations": ("/settings?tab=integrations", "Settings → Integrations"),
                   "/schedule": ("/settings?tab=schedule", "Settings → Schedule"),
                   "/backups/config": ("/settings?tab=general#config-backups", "Settings → General → Config backups")}

# 1.1.3 (RANKS-7): the addresses only a form's POST answers (a confirm, a refusal, a result shown there): the browser's
# Back asks for them again with a GET, which gets the page the form is on, never "Not found". Fixed addresses
POST_ONLY_HOME = {"/changes/apply": "/changes#apply", "/backups/restore": "/backups", "/act": "/", "/act/search-now": "/",
                  "/undo/run": "/undo", "/undo/search-run": "/undo", "/queue/remove-flagged": "/queue", "/queue/look": "/queue",
                  "/relabel/run": "/fix", "/leaving-soon/delete": "/leaving-soon", "/naming/act": "/naming",
                  "/mismatches/rename-bulk": "/mismatches", "/apps/apply-all": "/apps", "/apps/undo-all": "/apps",
                  "/apps/recommendation": "/apps", "/problem/check-again": "/", "/status/hide-setup": "/",
                  "/search/first": "/search", SWEEP_TRY_POST: "/search", LS_PREVIEW_POST: "/leaving-soon", "/jobs/run": "/system/tasks", "/ui/width": "/", "/ui/theme": "/"}


def post_only_home(path):
    """the page a GET of a POST-only address goes to, or None for an address this service takes no POST at"""
    if path in POST_ONLY_HOME:
        return POST_ONLY_HOME[path]
    if path in CHANGE_POSTS:
        return "/changes"
    if path in SETTINGS_POSTS + OPS_POSTS + IMPORT_POSTS + (WEBHOOK_POST, BUNDLE_POST):
        return "/settings"
    return "/fix" if path in ("/fix/ignore", BULK_HIDE_POST, FIX_BULK_ACT_POST, RESLABEL_POST, REPLABEL_POST,
                              REMUX_POST, REALLOW_POST, LEGACYGROUP_POST) else None


def not_found_hint(path):
    """(href, label) of the page a mistyped address most likely meant: a fixed guess, or the same page without a
    trailing slash (only a page that exists: the href comes from NAV_PAGES, not from the request)"""
    p = str(path or "")
    if p.lower() in NOT_FOUND_GUESS:
        return NOT_FOUND_GUESS[p.lower()]
    bare = p.rstrip("/").lower()
    hit = next((u for u in NAV_PAGES if u == bare and u != "/"), None)
    if hit:
        return hit, dict(NAV).get(hit) or hit
    return NOT_FOUND_GUESS.get(bare)
NAV_GROUP_ICON = {"Library": "g-library", "Ranks and profiles": "g-profiles", "Media server": "media",
                  "System": "g-system", "Settings": "settings"}
NAV_OFF_FN = lambda: {}       # noqa: E731  the running Service's off_pages(): {path: why} shown dimmed in the sidebar
JOB_INFO_FN = lambda name: None   # noqa: E731  the running Service's job_brief(name): next run, Run now, for empty pages
# one line icon per sidebar link (24x24, stroked), served at /ui/<name>.svg and used as a CSS mask so it takes the
# link's color. Drawn for this app.
UI_ICONS = {
    "clock": "<circle cx='12' cy='12' r='9'/><path d='M12 7v5l3 2'/>",
    "key": "<circle cx='8' cy='15' r='4'/><path d='M10.8 12.2 20 3M16 7l3 3M14 9l2 2'/>",
    "bell": "<path d='M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9'/><path d='M10.3 21a1.94 1.94 0 0 0 3.4 0'/>",
    "status": "<path d='M4 16a8 8 0 1 1 16 0'/><path d='M12 16l4-5'/><path d='M7 16h.01M17 16h.01'/>",
    "fix": "<path d='M14.5 5.5a4 4 0 0 0-5 5L4 16l4 4 5.5-5.5a4 4 0 0 0 5-5l-2.5 2.5-3-1-1-3z'/>",
    "queue": "<path d='M12 4v11M7 10l5 5 5-5M5 20h14'/>",
    "changes": "<path d='M4 6h9M17 6h3M4 12h3M11 12h9M4 18h11M19 18h1'/><circle cx='15' cy='6' r='2'/>"
               "<circle cx='9' cy='12' r='2'/><circle cx='17' cy='18' r='2'/>",
    "fleet": "<rect x='4' y='4' width='16' height='6' rx='1.5'/><rect x='4' y='14' width='16' height='6' rx='1.5'/>"
             "<path d='M8 7h.01M8 17h.01'/>",
    "upgrades": "<circle cx='12' cy='12' r='8'/><path d='M12 16V8M8.5 11.5 12 8l3.5 3.5'/>",
    "scorecard": "<path d='M5 20V11M10 20V4M15 20v-7M20 20v-4'/>",
    "search": "<circle cx='11' cy='11' r='6'/><path d='m20 20-4.5-4.5'/>",
    "why-not": "<circle cx='12' cy='12' r='8'/><path d='M9.5 9.5a2.5 2.5 0 0 1 5 0c0 1.7-2.5 2-2.5 3.5M12 16.5h.01'/>",
    "trends": "<path d='M4 18l5-6 4 3 7-9'/><path d='M15 6h5v5'/>",
    "weekly": "<rect x='4' y='5' width='16' height='15' rx='2'/><path d='M4 10h16M9 3v4M15 3v4'/>",
    "plex": "<path d='M8 5v14l11-7z'/>",
    "leaving-soon": "<circle cx='12' cy='12' r='8'/><path d='M12 8v4l3 2'/>",
    "wanted": "<rect x='4' y='5' width='16' height='15' rx='2'/><path d='M4 10h16M9 3v4M15 3v4M12 13v5M9.5 15.5h5'/>",
    "media": "<rect x='3' y='5' width='18' height='12' rx='2'/><path d='M8 21h8M10.5 9v4l3.5-2z'/>",
    "g-library": "<path d='M4 19V5h4v14M10 19V5h4v14'/><path d='M16 6.2 19.4 5l3 13.4-3.4 1.2z'/>",
    "g-profiles": "<path d='M5 4v16M12 4v16M19 4v16'/><path d='M3 8h4M10 15h4M17 10h4'/>",
    # Preferences (1.1.1): a heart, the owner's taste
    "preferences": "<path d='M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z'/>",
    "g-system": "<rect x='4' y='5' width='16' height='11' rx='1.5'/><path d='M2 19h20'/>",
    "warning": "<path d='M12 3 2 20h20z'/><path d='M12 10v4M12 17h.01'/>",
    "trash": "<path d='M5 4h9a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3z'/><path d='M5 17a3 3 0 0 1 3-3h9'/>",
    "templates": "<rect x='4' y='4' width='16' height='16' rx='2'/><path d='M4 9h16M9 9v11'/>",
    "mismatches": "<path d='M5 9h14M5 15h14M16 5 8 19'/>",
    "what-if": "<circle cx='6' cy='6' r='2'/><circle cx='6' cy='18' r='2'/><circle cx='18' cy='8' r='2'/>"
               "<path d='M6 8v8M18 10c0 4-6 3-10 7'/>",
    "explain": "<circle cx='12' cy='12' r='8'/><path d='M12 11v5M12 8h.01'/>",
    "activity": "<path d='M9 6h11M9 12h11M9 18h11M4.5 6h.01M4.5 12h.01M4.5 18h.01'/>",
    "backups": "<rect x='3' y='4' width='18' height='5' rx='1'/><path d='M5 9v10h14V9M10 13h4'/>",
    "settings": "<path d='M18.9 9.9L21.3 10L21.3 14L18.9 14.1L18.4 15.4L20 17.2L17.2 20L15.4 18.4L14.1 18.9L14 21.3"
                "L10 21.3L9.9 18.9L8.6 18.4L6.8 20L4 17.2L5.6 15.4L5.1 14.1L2.7 14L2.7 10L5.1 9.9L5.6 8.6L4 6.8L6.8 4"
                "L8.6 5.6L9.9 5.1L10 2.7L14 2.7L14.1 5.1L15.4 5.6L17.2 4L20 6.8L18.4 8.6z'/><circle cx='12' cy='12' r='3'/>",
    "tasks": "<circle cx='12' cy='13' r='7'/><path d='M12 9v4l2.5 1.5M9 3h6'/>",
    "logs": "<path d='M6 3h9l4 4v14H6z'/><path d='M14 3v5h5M9 12h7M9 16h7'/>",
    "about": "<circle cx='12' cy='12' r='8'/><path d='M12 11v5M12 8h.01'/>",
    "help": "<path d='M5 5h6a2 2 0 0 1 2 2v13a2 2 0 0 0-2-2H5zM19 5h-6a2 2 0 0 0-2 2v13a2 2 0 0 1 2-2h6z'/>",
    # toolbar actions and compact row buttons
    "refresh": "<path d='M20 11a8 8 0 0 0-14.5-4.5L4 8'/><path d='M4 4v4h4'/><path d='M4 13a8 8 0 0 0 14.5 4.5L20 16'/>"
               "<path d='M20 20v-4h-4'/>",
    "verify": "<circle cx='12' cy='12' r='8'/><path d='M8.5 12.5l2.5 2.5 4.5-5'/>",
    "drift": "<path d='M4 7h12M4 17h12'/><path d='M13 4l3 3-3 3M13 14l3 3-3 3'/><path d='M20 5v14'/>",
    "stop": "<rect x='6' y='6' width='12' height='12' rx='1.5'/>",
    "plan": "<path d='M4 6h10M4 12h7M4 18h7'/><path d='M15 12v7l5-3.5z'/>",
    "discard": "<path d='M5 7h14M10 7V5h4v2M7 7l1 13h8l1-13'/>",
    "remove": "<path d='M6 6l12 12M18 6 6 18'/>",
    "block": "<circle cx='12' cy='12' r='8'/><path d='M6.5 6.5l11 11'/>",
    "open": "<path d='M14 4h6v6M20 4l-9 9'/><path d='M18 14v5H5V6h5'/>",
    "profiles": "<path d='M4 6h16M4 12h16M4 18h10'/><circle cx='18' cy='18' r='2'/>",
    "tiers": "<path d='M4 20h4v-5H4zM10 20h4V10h-4zM16 20h4V4h-4z'/>",
    "releases": "<path d='M4 6h11M4 12h11M4 18h7'/><circle cx='17' cy='16' r='3'/><path d='m19.2 18.2 1.8 1.8'/>",
    "storage": "<ellipse cx='12' cy='6' rx='7' ry='2.5'/><path d='M5 6v12c0 1.4 3.1 2.5 7 2.5s7-1.1 7-2.5V6'/>"
               "<path d='M5 12c0 1.4 3.1 2.5 7 2.5s7-1.1 7-2.5'/>",
    "monitored": "<path fill='#000' d='M7 4h10v16l-5-4-5 4z'/>",
    "unmonitored": "<path d='M7 4h10v16l-5-4-5 4z'/>",
    "unmonitor": "<path d='M7 4h10v16l-5-4-5 4z'/><path d='M4 4l16 16'/>",
    "lock": "<rect x='5' y='11' width='14' height='9' rx='2'/><path d='M8 11V8a4 4 0 0 1 8 0v3'/>",
    # the header's theme switch (decision 7): the theme the page shows now
    # 1.1.2 (decision 14): More on the phone's bottom bar and the tablet's icon rail: three lines, the whole menu
    "more": "<path d='M4 7h16M4 12h16M4 17h16'/>",
    "theme-dark": "<path d='M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z'/>",
    "theme-light": "<circle cx='12' cy='12' r='4'/><path d='M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2"
                   "M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4'/>",
    "theme-auto": "<circle cx='12' cy='12' r='8'/><path fill='#000' d='M12 4a8 8 0 0 1 0 16z'/>",
    # no theme of its own: this browser follows Settings → General's (a screen with a small gear: the theme Settings
    # sets for every browser). Never the sliders: those are Changes
    "theme-settings": "<rect x='3' y='4' width='18' height='12' rx='2'/><path d='M8 20h8M12 16v4'/>"
                      "<circle cx='12' cy='10' r='2'/><path d='M12 6.5v1M12 12.5v1M8.5 10h1M14.5 10h1'/>",
}
NAV_ICON = {"/": "status", "/fix": "fix", "/queue": "queue", "/changes": "changes", "/apps": "fleet",
            "/indexers": "scorecard", "/report/weekly": "weekly", "/system/tasks": "tasks", "/system/logs": "logs",
            "/system/about": "about", "/settings": "settings", "/setup": "verify", "/ladder": "tiers",
            "/styles/about": "preferences"}


def nav_icon(u):
    return NAV_ICON.get(u) or u.strip("/")


def ui_icon_svg(name):
    """-> the SVG bytes of one sidebar icon, or None"""
    body = UI_ICONS.get(name)
    if body is None:
        return None
    return ("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='#000' stroke-width='2' "
            f"stroke-linecap='round' stroke-linejoin='round'>{body}</svg>").encode()


NAV = NAV_MAIN + tuple(x for _, links in NAV_MORE for x in links) + NAV_END
# a hub's tab -> the sidebar link it lights up (only the tabs that aren't in the sidebar themselves)
NAV_HUB = {u: hub for hub, _, tabs in HUB_TABS for u, *_ in tabs + tuple(hub_pages(hub)) if u not in {x for x, _ in NAV}}
# every page the sidebar reaches, its hubs' tabs included: the fixed list a Run now / toolbar back may name
NAV_HUB["/dict"] = NAV_HUB["/trash"]      # Dictionarry's rows are on /trash since 1.3.0: its old address stays a page
NAV_PAGES = frozenset({u.split("?", 1)[0] for u, _ in NAV} | {u.split("?", 1)[0] for u in NAV_HUB})
def _theme_scope(rules, theme):
    """the light rules for one data-theme: :root becomes html[data-theme=X]; every other selector is wrapped in
    :where(), so it keeps the specificity it had and wins only by coming later, as before"""
    def one(m):
        sels = [x.strip() for x in m.group(1).split(",")]
        return ",".join(f"html[data-theme={theme}]" if x == ":root" else f":where(html[data-theme={theme}]) {x}"
                        for x in sels) + "{" + m.group(2) + "}"
    return re.sub(r"([^{}]+)\{([^{}]*)\}", one, rules)


# ---- the stylesheet: ui/css/*.css, joined in name order (01-base.css first) and served as /ui/site.<hash>.css.
# Two things in it are made here, not written in the files:
# - ICONCSS in 01-base.css becomes one icon rule per sidebar link and per sidebar group (from NAV and NAV_GROUP_ICON)
# - /*@light NAME*/ becomes the light rules in ui/css/light/NAME.css, once for data-theme=auto and once for light.
#   service.ui_theme: <html data-theme=dark|light|auto>. dark keeps the dark palette whatever the browser says,
#   light locks the light one, auto follows prefers-color-scheme (the page's behavior before the switch)
# A note in a file (/** ... */ and the line break after it) is for the reader and is not served; a plain /* */
# comment is. Each file's own last line break is dropped, so the files join with nothing between them.
CSS_DIR = os.path.join(HERE, "ui", "css")
_CSS_NOTE_RX = re.compile(r"/\*\*.*?\*/\n", re.S)
_CSS_LIGHT_RX = re.compile(r"/\*@light ([a-z0-9]+)\*/")


def _css_file(rel):
    """one file's served text: its notes dropped, then its last line break"""
    with open(os.path.join(CSS_DIR, rel), encoding="utf-8") as fh:
        text = _CSS_NOTE_RX.sub("", fh.read())
    return text[:-1] if text.endswith("\n") else text


def _css_light(name):
    rules = _css_file(f"light/{name}.css")
    return ("@media (prefers-color-scheme:light){" + _theme_scope(rules, "auto") + "}\n" +
            _theme_scope(rules, "light"))


def css_files():
    return sorted(n for n in os.listdir(CSS_DIR) if n.endswith(".css") and os.path.isfile(os.path.join(CSS_DIR, n)))


def load_css():
    """the whole stylesheet (without the font's @font-face, which is added below when the font is there)"""
    css = "".join(_css_file(n) for n in css_files())
    css = _CSS_LIGHT_RX.sub(lambda m: _css_light(m.group(1)), css)
    # Settings' sidebar link goes to its landing tab (/settings?tab=…): its icon matches the prefix, like the header
    # gear. A link a badge points into a part of its page (/changes#staged, /system/tasks?show=failed, 1.0.10) keeps
    # its icon
    return css.replace("ICONCSS", "".join(f"nav .links a[href{pre}='{v}']{{--ic:url(/ui/{nav_icon(u)}.svg)}}"
                                          for u, _ in NAV for pre, v in ((("^", u),) if u == "/settings" else
                                                                         (("", u), ("^", u + "#"), ("^", u + "?")))) +
                       "".join(f"nav summary.gp.gi-{i}{{--ic:url(/ui/{i}.svg)}}"
                               for i in sorted(set(NAV_GROUP_ICON.values()))))


CSS = load_css()
# the ladder ramp: a tier (its key in data/tiers.json "scores") -> the color token of its mark. x265 runs emerald to
# periwinkle by rank, x264 amber to sand, blocked or low quality red; anything else is the "unknown" slate
LADDER_TOKEN = {"prof": "t1", "sev": "t2", "sartre": "t3", "qxr": "t4", "edge": "t4", "taoe": "t5", "tigole": "t5",
                "mid": "t6", "midweb": "t6", "trusted265": "t6", "compact": "t6", "compact2": "t6", "megusta": "t6",
                "fallback": "t6", "legacy265": "t6", "x265br": "t6", "x265br_radarr": "t6",
                "t1": "x1", "t2": "x2", "t3": "x3", "x264br": "x3", "legacy264": "x3", "legacy264lo": "x3",
                "large264": "x3", "large264br": "x3",
                "lq": "tbad", "lq_soft": "tbad", "hdr_block": "tbad", "threed_block": "tbad", "ai_upscale": "tbad",
                "suspicious_block": "tbad"}


def ladder_token(key):
    """a tier key -> the CSS token of its ladder color (t1..t6, x1..x3, tbad), "tunk" when the key isn't a tier;
    a page writes it as a --tc custom property holding var(--that token), never a color"""
    return LADDER_TOKEN.get(str(key or "").lower(), "tunk")


# ------------------------------------------------------------- Ink & Arc, part 2: data and signatures
# S1 the Arc gauge: the logo's 270° dial. The arc is drawn with pathLength=100, so Python writes only the percentage
# (stroke-dasharray='P 100'); the colors are classes the CSS maps to tokens, never a color in the markup
_GAUGE_ARC = "M26.06 93.94A48 48 0 1 1 93.94 93.94"
_GAUGE_IDS = itertools.count(1)


def _pct(p):
    """a percentage clamped to 0..100 with one decimal, or None"""
    if isinstance(p, bool) or not isinstance(p, (int, float)) or p != p:
        return None
    return round(min(100.0, max(0.0, float(p))), 1)


def arc_gauge(pct, label, value=None, size=150, cls="", under=""):
    """the Arc gauge (inline SVG): a 270° track and the logo's amber -> sky -> emerald arc filled to pct.
    value: the big text (default 'NN%'); label: the small line under it; under: a second small line in the arc's
    open bottom, below its ends (a label too wide for the inside of the arc goes on two lines, never smaller).
    '' when pct isn't a number"""
    p = _pct(pct)
    if p is None:
        return ""
    gid = f"arcg{next(_GAUGE_IDS)}"
    big = value if value is not None else (f"{p:.0f}%" if p == int(p) or p >= 10 else f"{p:.1f}%")
    sz = int(size) if isinstance(size, int) and 40 <= size <= 400 else 150
    words = f"{big} {label}{(' ' + under) if under else ''}"
    # 1.0.6 (data viz 1): at 0 the round line cap would still draw a dot, so an empty gauge has no value arc; the
    # <title> gives a mouse the same words a screen reader gets
    return (f"<svg class='gauge{(' ' + cls) if cls else ''}' viewBox='0 0 120 120' width={sz} height={sz} role=img "
            f"aria-label='{_e(words)}'><title>{_e(words)}</title><defs><linearGradient id={gid} x1=0 y1=1 x2=1 y2=0>"
            "<stop offset=0 class=g0 /><stop offset=.5 class=g1 /><stop offset=1 class=g2 /></linearGradient></defs>"
            f"<path class=gt d='{_GAUGE_ARC}' pathLength=100 />"
            + (f"<path class=gv d='{_GAUGE_ARC}' pathLength=100 stroke='url(#{gid})' stroke-dasharray='{p:g} 100' />"
               if p > 0 else "") +
            f"<text x=60 y=63 class=gn>{_e(big)}</text><text x=60 y=80 class=gl>{_e(label)}</text>"
            + (f"<text x=60 y=112 class=gl>{_e(under)}</text>" if under else "") + "</svg>")


def mini_ring(pct, label=""):
    """S2, the mini ring: a CSS conic-gradient ring for small places (the Setup badge, the running pill)"""
    p = _pct(pct)
    if p is None:
        return ""
    t = f" title='{_e(label)}'" if label else ""
    return f"<span class=ring style='--p:{p:g}' role=img aria-label='{_e(label or f'{p:g}%')}'{t}></span>"


def tier_key_of(name):
    """a tier's display name ('x265 Prof', 'x264 Tier 1') or key -> its key in data/tiers.json, '' when unknown"""
    n = str(name or "").strip()
    if not n:
        return ""
    if n.lower() in LADDER_TOKEN:
        return n.lower()
    d = tiers_data()
    for blk in ("x265_tiers", "cartoon_tiers", "streaming_tiers"):
        for k, v in (d.get(blk) or {}).items() if isinstance(d.get(blk), dict) else ():
            if isinstance(v, dict) and str(v.get("cf") or "").lower() == n.lower():
                return k
    for k, v in (d.get("x264_tier_cf") or {}).items() if isinstance(d.get("x264_tier_cf"), dict) else ():
        if str(v).lower() == n.lower():
            return k
    low = n.lower()
    if low in ("lq", "low quality") or low.startswith("lq"):
        return "lq"
    return ""


_GROUP_TIER = {}
_GROUP_NAMES = {}


def group_display_name(g):
    """a release group as data/tiers.json spells it ("sev" -> "SEV"), the name as given when it isn't listed"""
    g = str(g or "").strip()
    if not g:
        return g
    if not _GROUP_NAMES:
        d = tiers_data()
        m = {}
        for blk in ("x265_tiers", "cartoon_tiers", "streaming_tiers"):
            for v in (d.get(blk) or {}).values() if isinstance(d.get(blk), dict) else ():
                for x in (v.get("names") or []) if isinstance(v, dict) else ():
                    m.setdefault(str(x).lower(), str(x))
        for names in (d.get("x264_groups") or {}).values() if isinstance(d.get("x264_groups"), dict) else ():
            for x in names if isinstance(names, list) else ():
                m.setdefault(str(x).lower(), str(x))
        for k in ("lq_groups", "lq_soft"):
            for x in d.get(k) or [] if isinstance(d.get(k), list) else ():
                m.setdefault(str(x).lower(), str(x))
        _GROUP_NAMES.update(m or {"": ""})
    return _GROUP_NAMES.get(g.lower(), g)


def group_tier_key(group):
    """a release group -> the tier key its name is listed under in data/tiers.json (x265 tiers by name, the x264
    lists by their 1/2/3 level, the low-quality list), '' when it isn't listed. Only for color: the arr's own
    scoring is what counts"""
    g = str(group or "").strip().lstrip("-").lower()
    if not g:
        return ""
    if not _GROUP_TIER:
        d = tiers_data()
        m = {}
        for x in (d.get("lq_groups") or []) if isinstance(d.get("lq_groups"), list) else ():
            m[str(x).lower()] = "lq"
        for k, names in (d.get("x264_groups") or {}).items() if isinstance(d.get("x264_groups"), dict) else ():
            lvl = "t1" if k.endswith("1") else "t2" if k.endswith("2") else "t3"
            for x in names if isinstance(names, list) else ():
                m.setdefault(str(x).lower(), lvl)
        for blk in ("cartoon_tiers", "x265_tiers"):          # x265 last: its rank wins
            for k, v in (d.get(blk) or {}).items() if isinstance(d.get(blk), dict) else ():
                for x in (v.get("names") or []) if isinstance(v, dict) else ():
                    m[str(x).lower()] = k
        _GROUP_TIER.update(m or {"": ""})
    return _GROUP_TIER.get(g, "")


def tier_chip(name, key=None):
    """a tier mark: a square in its ladder color, then the tier's name"""
    tok = ladder_token(key if key is not None else tier_key_of(name))
    return f"<span class='tier lt-{tok}'>{_e(name)}</span>"


def no_rank_link(h):
    """rank html with "(no rank)" (or "(no tier)") as a link to Help's entry on ranks: what it means"""
    return re.sub(r"\((?:no rank|no tier)\)", "<a href='/help#release-group-rank' title='No release-group rank "
                  "matched: what ranks are'>(no rank)</a>", h, count=1)


def tier_move(old, new):
    """'from → to' for an upgrade: two tier chips (one when they are the same)"""
    if old and new and old != new:
        # live re-check core-17: the arrow goes with the chip it points to, so a wrap starts the second line with
        # "→ new", never leaves "→" alone at the first line's end
        return (f"<span class=tmove>{tier_chip(old)}<span class=nw><span class=tarr aria-hidden=true>→</span>"
                f"{tier_chip(new)}</span></span>")
    return tier_chip(new or old) if (new or old) else ""


_REL_GROUP_RX = re.compile(r"^(.*?)(-[A-Za-z0-9][A-Za-z0-9._]{0,30}?)((?:\.[a-z0-9]{2,4})?)\Z")


# review 5 (B1): a dot inside a codec or channel token is no break chance: "H.264", "H.265", "DDP5.1", "AAC2.0"
# stay whole (Queue's narrow Download column broke "H. / 264")
_WB_KEEP_DOT_RX = re.compile(r"(?<=\d)\.(?=\d(?!\d))|(?<=\b[Hh])\.(?=26[45](?!\d))|(\.)")


def _wb(s):
    """escaped text with a line-break chance after each dot and underscore: a long release name wraps between its
    parts ("…DDP7.1.Atmos.") rather than mid-word (code.rel keeps overflow-wrap:anywhere only as the fallback). A dot
    inside a codec or channel token ("H.264", "DDP5.1") is not a break chance"""
    return _WB_KEEP_DOT_RX.sub(lambda m: ".<wbr>" if m.group(1) else ".", str(_e(s))).replace("_", "_<wbr>")


def wrap_name(name):
    """a release or file name in the page's own font that wraps only between its parts (after a dot
    or underscore), with its -GROUP suffix (and extension) kept whole: "…BluRay.x264-CtrlHD" never splits off its
    group"""
    s = str(name or "")
    m = _REL_GROUP_RX.match(s)
    if not m or not m.group(1):
        return _wb(s)
    return f"{_wb(m.group(1))}<span class=nwg>{_e(m.group(2))}{_e(m.group(3))}</span>"


def wrap_path(p):
    """a path (or a bare file name) escaped, breaking only after a "/" and between a name's parts (wrap_name): the
    one break helper for every path cell (review5-crowding)"""
    return "/<wbr>".join(wrap_name(x) for x in str(p if p is not None else "").split("/"))


# a name-like token in running text: 12+ characters with no space that hold a dot, an underscore or a slash
_NAMEY_RX = re.compile(r"\S{12,}")
_NAMEY_PART_RX = re.compile(r"[._/]")


def wb_text(s):
    """running text escaped, with each release or file name, path or config key in it ("File: The.Film.2009.1080p.
    BluRay.x264-NTb.mkv", "exclude_played_within_days") breaking only between its parts, as wrap_path does: a phone
    never splits "x26 / 4" (review5-crowding). Links (http…) are left as they are"""
    s = str(s if s is not None else "")
    out, last = [], 0
    for m in _NAMEY_RX.finditer(s):
        tok = m.group(0)
        # the sentence's own stop or comma after a name is not part of it: "… passes --confirm-deletes." is a flag
        # and a full stop, never a name with a "-deletes." group ("re-encoded)." gets no break after its stop)
        end = len(tok.rstrip(".,;:!?)]'\""))
        tail, tok = tok[end:], tok[:end]
        if len(tok) < 12 or not _NAMEY_PART_RX.search(tok) or "://" in tok:
            continue
        out.append(_e(s[last:m.start()]))
        # a JSON or list run ("a","b") also breaks after its commas and colons
        out.append(re.sub(r"([,:])(?=\S)", r"\1<wbr>", wrap_path(tok)) if re.search(r"[,:]\S", tok) else
                   wrap_path(tok))
        out.append(_e(tail))
        last = m.end()
    out.append(_e(s[last:]))
    return "".join(out)


def release_name(name, tier=None):
    """a release or file name in mono; its -GROUP suffix in the tier's ladder color (tier: a name or a key)"""
    s = str(name or "")
    if not s:
        return ""
    m = _REL_GROUP_RX.match(s)
    if not m or not m.group(1):
        return f"<code class=rel>{_wb(s)}</code>"
    tok = ladder_token(tier_key_of(tier) if tier else group_tier_key(m.group(2)))
    return (f"<code class=rel>{_wb(m.group(1))}<span class='grp lt-{tok}'>{_e(m.group(2))}</span>"
            f"{_e(m.group(3))}</code>")


def size_bar(delta_gb, scale_gb=10.0, tip=True):
    """a diverging size bar: smaller (a saving) grows left in emerald, bigger grows right in gray, from a center
    line; its width is |delta| against scale_gb, at most 100%. tip False: no hover of its own (the caller's wrapper
    has the one title)"""
    if isinstance(delta_gb, bool) or not isinstance(delta_gb, (int, float)) or not scale_gb:
        return ""
    w = round(min(100.0, abs(delta_gb) / float(scale_gb) * 100), 1)
    side = "dn" if delta_gb < 0 else "up" if delta_gb > 0 else "eq"
    # 1.0.6 (data viz 3): the scale on hover (the size beside it says the same for a screen reader)
    words = (f"{abs(delta_gb):.1f} GB {'smaller' if delta_gb < 0 else 'bigger' if delta_gb > 0 else 'the same size'}"
             f"; a full half is {float(scale_gb):g} GB or more")
    title = f" title='{_e(words)}'" if tip else ""
    return f"<span class='sbar {side}' aria-hidden=true{title}><span style='--w:{w:g}'></span></span>"


def value_bar(v, top):
    """a value bar for a table cell: v against the column's top value"""
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not isinstance(top, (int, float)) or top <= 0:
        return ""
    w = round(min(100.0, max(0.0, v / top * 100)), 1)
    return f"<span class=vbar aria-hidden=true><span style='--w:{w:g}'></span></span>"


# the favicon, touch icon and logo (1.1.2, R15-9): a day in the browser's cache, like the /ui/*.svg icons
ICON_CACHE = "public, max-age=86400"
# the bundled font (optional: added by a reviewed commit), cut in two by tools/split_font.py (1.3.0): the letters and signs
# nearly every page needs, and the rest, which a browser fetches only when a page shows one of those characters
FONT_FILE = os.path.join(HERE, "fonts", "font-latin.woff2")
FONT_REST_FILE = os.path.join(HERE, "fonts", "font-rest.woff2")
FONT_RANGES = {
    "font-rest": ("U+180-52F,U+E3F,U+1D00-1D65,U+1D9C-217F,U+2183-2186,U+2189,U+21A9-21AA,U+21B0-21B1,U+21B3-21B5,"
                  "U+21BA-21BB,U+21D0,U+21D2,U+21D4,U+21DE-21DF,U+21E4-21E5,U+21E7,U+21EA,U+2202,U+2205-2206,"
                  "U+220F,U+2211,U+221A,U+221E,U+222B,U+2236,U+2260,U+2295-2298,U+2303-2305,U+2318,U+2325-2327,"
                  "U+232B,U+2380,U+2387,U+238B,U+23CE-23CF,U+2423,U+2460-2468,U+24B6-24CF,U+24EA,U+25A0-25A2,"
                  "U+25AA,U+25B3,U+25B6-25B7,U+25BA-25BB,U+25BD,U+25C0-25C1,U+25C4-25C7,U+25CA,U+25E6,U+25EF,"
                  "U+2600,U+2605-2606,U+263C,U+2661,U+2665,U+266A-266B,U+2756,U+2764,U+2780-2788,U+27EF,"
                  "U+27F5-27FA,U+2913,U+2A38,U+2B06,U+2B12-2B13,U+2B1C,U+2B24,U+2C7C-2C7F,U+2DFF-2E18,U+A69F,"
                  "U+A7FF,U+A92E,U+E000-E163,U+E1C3-E2DC,U+EE01-EEE1,U+F6C3,U+FEFF,U+1F12F-1F16B,U+1F850-1F852"),
    # after the rest: where both name a character, the later rule is used
    "font-latin": ("U+0-17F,U+2000-200D,U+2010-2015,U+2018-201E,U+2020-2022,U+2026,U+202F-2030,U+2039-203A,U+2044,"
                   "U+20AC,U+2122,U+2190-2199,U+2212,U+2248,U+2264-2265,U+25B2,U+25BC,U+25CB,U+25CF,U+26A0,U+2713,"
                   "U+2717")}
FONT_PATHS = {"/ui/font-latin.woff2": "FONT_FILE", "/ui/font-rest.woff2": "FONT_REST_FILE"}
_FONT_CACHE = {}


def font_bytes(path="/ui/font-latin.woff2"):
    """a bundled font file's bytes (FONT_PATHS, CSP font-src 'self'), or None when the image has none: the page then
    uses the system-ui stack"""
    file = globals()[FONT_PATHS[path]]
    if path not in _FONT_CACHE:
        try:
            with open(file, "rb") as fh:
                _FONT_CACHE[path] = fh.read()
        except OSError:
            _FONT_CACHE[path] = None
    return _FONT_CACHE[path]


def font_css():
    """the @font-face rules, "" unless both files are there"""
    if not (os.path.isfile(FONT_FILE) and os.path.isfile(FONT_REST_FILE)):
        return ""
    return "".join(f"@font-face{{font-family:'Optimizearr Sans';src:url(/ui/{n}.woff2) format('woff2');font-weight:100 900;"
                   f"font-style:normal;font-display:swap;unicode-range:{r}}}\n" for n, r in FONT_RANGES.items())


CSS = font_css() + CSS
THEME_FN =lambda: "dark"         # noqa: E731  the running Service's ui_theme()
TOOLBAR_STATE_FN = lambda: {}     # noqa: E731  the running Service's toolbar_state(): Stop sweep / Discard shown or not
_NAV_RX = re.compile(r"<nav aria-label=Main>.*?</nav>", re.S)


_ICON_SVG_FALLBACK = (
    b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256">'
    b'<circle cx="128" cy="128" r="118" fill="#131a22" stroke="#2b3c4f" stroke-width="5"/>'
    b'<path d="M 66.7 181.4 A 80 80 0 1 1 189.3 181.4" fill="none" stroke="#263445" stroke-width="16" stroke-linecap="round"/>'
    b'<path d="M 66.7 181.4 A 80 80 0 1 1 197.3 90.0" fill="none" stroke="#2ec478" stroke-width="16" stroke-linecap="round"/>'
    b'<circle cx="197.3" cy="90.0" r="11.5" fill="#2ec478" stroke="#f8fafc" stroke-width="4"/>'
    b'<path d="M 109 100 L 158 130 L 109 160 Z" fill="#f8fafc" stroke="#f8fafc" stroke-width="7" stroke-linejoin="round"/></svg>'
)
_ICON_CACHE = {}


def _icon_bytes(name):
    """Cached raw bytes of unraid/icon.svg, unraid/icon.png, or unraid/logo.svg for favicon and brand routes."""
    if name not in ("icon.svg", "icon.png", "logo.svg"):
        return None
    if name not in _ICON_CACHE:
        try:
            with open(os.path.join(HERE, "unraid", name), "rb") as fh:
                _ICON_CACHE[name] = fh.read()
        except OSError:
            _ICON_CACHE[name] = _ICON_SVG_FALLBACK if name == "icon.svg" else None
    return _ICON_CACHE[name]


_BADGE_RANK = {"mut": 0, "info": 1, "warn": 2, "bad": 3}


# pages under a sidebar page that aren't hub tabs: the link they light
NAV_SUB = {"/fix/review": "/fix", "/why-not": "/upgrades"}


def nav_link_of(current):
    """the sidebar link that stands for current (a path, maybe with a query): itself, or its hub's link when it is a
    hub tab the sidebar doesn't list (/templates -> /profiles)"""
    if not current:
        return None
    path, _, query = str(current).partition("?")
    if path == "/settings":                     # Settings is one link, whichever tab shows
        return "/settings"
    if path == "/title":                        # a title page lights the page it was opened from (?from=)
        frm = (urllib.parse.parse_qs(query).get("from") or [""])[0]
        back = title_back(frm)
        if not back or back[0] == "/find":
            return None
        bp = back[0].split("?")[0].split("#")[0]
        return NAV_HUB.get(bp, bp)
    return NAV_SUB.get(path) or NAV_HUB.get(path, path)


def nav_section(current):
    """the sidebar section holding current (a path, maybe a sub-page such as /fix/review), or None"""
    if not current:
        return None
    path = nav_link_of(current)
    if not path:                                # a title page opened from nowhere known: Library, nothing marked
        return "Library" if str(current).split("?", 1)[0] == "/title" else None
    best = None
    for g, links in NAV_MORE:
        for u, _ in links:
            if path == u or path.startswith(u.split("?", 1)[0].rstrip("/") + "/"):
                if best is None or len(u) > best[1]:
                    best = (g, len(u))
    for u, _ in NAV_MAIN + NAV_END:
        if u != "/" and (path == u or path.startswith(u + "/")) and (best is None or len(u) > best[1]):
            best = (None, len(u))
    return best[0] if best else None


# what each sidebar badge counts (its hover text and the words a screen reader hears)
BADGE_WORDS = {"/changes": ("change staged, not applied yet", "changes staged, not applied yet"),
               "/apps": ("thing to look at on Apps", "things to look at on Apps"),
               "/indexers": ("indexer to look at", "indexers to look at"),
               "/system/tasks": ("job failing", "jobs failing"),
               "/queue": ("download to look at", "downloads to look at")}


def badge_words(u, raw, b):
    """a sidebar badge's words (its hover text and what a screen reader hears): its own words when nav_state gave
    them (they name what it counts), else BADGE_WORDS' plain count"""
    own = raw[2] if isinstance(raw, tuple) and len(raw) > 2 and isinstance(raw[2], str) else ""
    one, many = BADGE_WORDS.get(u, ("thing to look at", "things to look at"))
    return own or plural(b[0], one, many)


# the words of Changes' badge when it is a step to do, not a count of changes (Service.changes_badge)
CHANGES_STEP_WORDS = "1 step to do: "
NAMED_COUNT_MAX = 8          # names a count's words list before "and N more"


def named_count_words(n, one, many, names, cap=NAMED_COUNT_MAX):
    """a count and the items it counts, by name: "2 jobs failing: Audit, Verify" (past cap: "and N more")"""
    names = [str(x) for x in names or [] if str(x)]
    head = plural(n, one, many)
    if not names:
        return head
    more = f" and {len(names) - cap} more" if len(names) > cap else ""
    return f"{head}: {', '.join(names[:cap])}{more}"


def fix_split_html(split):
    """the sidebar's To fix badge as Status counts it (1.0.5): a red pill for broken now, then an amber one for the more
    problems (amber: wrong, not broken), side by side, the second written "+11 more" so "11 +11 more" reads as broken
    and more (G1 S13; "more" in words since the owner's 2026-12-19 answer); one sentence for a screen reader and the
    hover ("" for 0, 0)"""
    b, m = (_int(x) for x in split)
    words = split_words((b, m))
    if not words:
        return ""
    # V6/S19: with both pills, each says on hover which count it is (one alone has the badge's own title)
    both = bool(b and m)
    pills = ((f"<span class='n bad' title='{b} broken now'>{b}</span>" if both else f"<span class='n bad'>{b}</span>")
             if b else "") + ((f"<span class='n warn' title='{_e(plural(m, 'more problem'))}'>+{m} more</span>"
                               if both else f"<span class='n warn'>{m}</span>") if m else "")
    return (f" <span class=nsp title='{_e(words)}'><span class=nspi aria-hidden=true>{pills}</span>"
            f"<span class=sr>{_e(words)}</span></span>")


def nav_badge(u, badges):
    """a sidebar link's own count from nav_state's badges: (n, color), or None (To fix has its own, nav_badge_spec)"""
    b = (badges or {}).get(u)
    if u != "/fix" and b and _int(b[0]) > 0 and b[1] in _BADGE_RANK:
        return _int(b[0]), b[1]
    return None


def nav_badge_spec(u, fix_count, badges):
    """the badge one sidebar link shows, as data: nav_html draws it (nav_badge_html) and the page script redraws it
    from pulse (pulse_view), so both say the same. None, {"n", "c" (color), "w" (words)}, {"split": [broken now, more],
    "w"} for To fix (Status' split, 1.0.5), or {"ring": [done, of]} for Setup's progress"""
    badges = badges or {}
    spec = None
    if u == "/fix" and fix_count:
        spec = {"n": int(fix_count), "c": "bad", "w": plural(int(fix_count), "problem") + " to fix"}
    if u == "/fix" and isinstance(badges.get("fix_split"), tuple):
        # Status' own split replaces the one number (1.0.5)
        words = split_words(badges["fix_split"])
        spec = {"split": [_int(x) for x in badges["fix_split"]], "w": words} if words else None
    b = nav_badge(u, badges)
    if b:
        spec = {"n": b[0], "c": b[1], "w": badge_words(u, badges.get(u), b)}
        if u == "/changes" and str(spec["w"]).startswith(CHANGES_STEP_WORDS):
            # 1.1.2 live review (core-8, mobile-10): a step to do (the plan out of date, an update to apply) is no
            # count of changes: "!", its words on hover, so "1" never sits beside a page that says nothing staged
            spec["n"] = "!"
    # Setup shows its progress ("9/10") until every step is done (not added to System's badge: not a problem)
    sp = badges.get("setup") if u == "/setup" else None
    if sp and isinstance(sp, tuple) and len(sp) == 2 and 0 <= _int(sp[0]) < _int(sp[1]):
        spec = {"ring": [_int(sp[0]), _int(sp[1])]}
    return spec


# the page a closed sidebar section's badge names when its whole number comes from that one page
NAV_GROUP_PAGE_NAMES = {"/apps": "Apps", "/indexers": "Indexers", "/system/tasks": "Tasks", "/activity": "Activity",
                        "/changes": "Changes", "/media": "Media", "/leaving-soon": "Leaving Soon"}


def nav_group_spec(g, urls, badges):
    """a sidebar section's badge: the counts of its pages' worst-colored badges added up, in that color, with each
    page's words (the others' words after "Also:"). None: none. Owner, 2026-12-19: a red number counts red items only
    (System's red 11 with an amber Indexers 1 beside it under it, never a red 12); only amber ones: an amber badge
    with the amber count"""
    bs = [(u, b) for u, b in ((u, nav_badge(u, badges)) for u in urls) if b]
    if not bs:
        return None
    worst = max((b[1] for _, b in bs), key=lambda c: _BADGE_RANK.get(c, 0))
    top = [(u, b) for u, b in bs if b[1] == worst]
    rest = [(u, b) for u, b in bs if b[1] != worst]
    k = sum(b[0] for _, b in top)
    # live review 2026-12-21 (system-25): a closed section's number from one page says that page's name beside it
    # ("Apps 11"), so "System 11" isn't read as eleven system problems
    pg = NAV_GROUP_PAGE_NAMES.get(top[0][0], "") if len(top) == 1 and g != "the menu" else ""
    # 1.0.9 (16): which pages the sum adds up, each in its own badge's words
    return {"n": k, "c": worst, "pg": pg, "w": f"{k} in {g} to look at: " + ". ".join(
        badge_words(u, (badges or {}).get(u), b) for u, b in top) + (". Also: " + ". ".join(
            badge_words(u, (badges or {}).get(u), b) for u, b in rest) if rest else "")}


def nav_badge_html(spec):
    """a nav_badge_spec / nav_group_spec as the sidebar's markup ("" for None)"""
    if not spec:
        return ""
    if "split" in spec:
        return fix_split_html(tuple(spec["split"]))
    if "ring" in spec:
        d, t = (_int(x) for x in spec["ring"])
        pc = round(d / t * 100) if t else 0
        return (f" <span class='n mut' title='{d} of {t} setup steps done'>"
                f"<span class=ring style='--p:{pc}' aria-hidden=true></span>{d}/{t}</span>")
    # the number to see, and the sentence (its hover text) for a screen reader
    pg = f"<span class=gpn aria-hidden=true>{_e(spec['pg'])} </span>" if spec.get("pg") else ""
    return (f" <span class='n {spec['c']}' title='{_e(spec['w'])}'>{pg}<span aria-hidden=true>{_e(spec['n'])}</span>"
            f"<span class=sr>{_e(spec['w'])}</span></span>")


def nav_html(current=None, fix_count=None, badges=None):
    """the sidebar: current's link gets aria-current=page (a hub tab lights its hub's link); fix_count (an int) is
    shown on To fix; badges: {path: (n, color)} for Queue (info), Changes (warn) and Apps (bad or warn). Sections fold
    like the Arrs': only the one holding the current page starts open (with a colored bar down its side), a closed
    one shows its pages' badges added up (worst color). Each section is a <details> (no JS): the one holding the
    current page starts open and the owner can open more; each one's bar is its own step along one green-to-indigo
    gradient, so open sections stay apart. No current page (nav_html()): every section open."""
    try:
        off = NAV_OFF_FN() or {}
    except Exception:
        off = {}
    badges = badges or {}
    here = nav_link_of(current)

    def badge(u):
        return nav_badge(u, badges)

    def a(u, t):
        cur = " aria-current=page" if u == here else ""
        b = badge(u)
        n = nav_badge_html(nav_badge_spec(u, fix_count, badges))
        dim = ""
        if u in off and u != here:
            word = "off" if " is off" in str(off[u]) else "not set up"
            dim = f" class=off title='{_e(off[u])}'"
            # a small gray word a phone shows too (the full reason is the link's hover text)
            n += f" <span class=offw>{word}</span>"
        # a badge's own link (1.0.10, 16): the page filtered to what it counts, while it shows (never off or current)
        raw = badges.get(u)
        go = raw[3] if b and not dim and u != here and isinstance(raw, tuple) and len(raw) > 3 and \
            isinstance(raw[3], str) and raw[3].startswith(u) else u
        go = _e(go) if go != u else SETTINGS_LANDING_HREF if u == "/settings" else _e(lib_href(u, current))
        return f"<a href='{go}'{cur}{dim}>{_e(t)}{n}</a>"
    sec = nav_section(current)

    def group(i, g, links):
        icon = NAV_GROUP_ICON.get(g, "")
        # each page's own number (Apps' doesn't hold the flagged indexers: Indexers has its own, M28)
        n = nav_badge_html(nav_group_spec(g, [u for u, _ in links], badges))
        op = " open" if current is None or g == sec else ""
        cur = " cur" if g == sec else ""
        return (f"<details class='grp g{i}{cur}'{op}><summary class='gp gi-{icon}'>{_e(g)}{n}</summary>"
                "<div class=sub>" + "".join(a(u, t) for u, t in links) + "</div></details>")
    groups = "".join(group(i, g, links) for i, (g, links) in enumerate(NAV_MORE))

    def settings_group():
        # 1.0.7: Settings folds like System, one link per tab (the tab row stays on the page too); open on a
        # Settings page, with its tab marked
        path, _, query = str(current or "").partition("?")
        on = path == "/settings"
        tab = (urllib.parse.parse_qs(query).get("tab") or [""])[0] if on else ""
        tab = SETTINGS_TAB_MOVED.get(tab, (tab,))[0]
        if on and tab not in dict(SETTINGS_TABS):
            tab = SETTINGS_FIRST
        op = " open" if current is None or on else ""
        subs = "".join(f"<a href='/settings?tab={k}'{' aria-current=page' if on and k == tab else ''}>{_e(t)}</a>"
                       for k, t in SETTINGS_TABS)
        return (f"<details class='grp g{len(NAV_MORE)}{' cur' if on else ''}'{op}><summary class='gp gi-"
                f"{NAV_GROUP_ICON['Settings']}'>Settings</summary><div class=sub>{subs}</div></details>")
    return ("<nav aria-label=Main><a class=brand href='/' aria-label='Optimizearr: Status'><img class=brand src='/favicon.svg' alt='' width=28 "
            "height=28><span class=bname>Optimize<em>arr</em></span></a>" + menu_fix_count(fix_count, badges) +
            nav_bar_html(current, fix_count, badges) +
            "<input type=checkbox id=navt class=mtog aria-label='More: show the whole menu'>"
            # mback: the open menu's backdrop below 1024 px; a tap on the dimmed page closes it (the tick box's own
            # label, no script). Hidden while the menu is closed and on a wide screen
            "<label for=navt class=mbtn>Menu</label><label for=navt class=mback aria-hidden=true></label>"
            # 1.1.10: a phone's header scrolls away and its box is narrow: Find and Help are in the sheet the thumb opens
            "<div class=links><div class=mtools><a class=mfind href='/find'>Find a page or title</a></div>"
            + "".join(a(u, t) for u, t in NAV_MAIN) + groups + settings_group()
            + "<div class=mtools><a class=mhelp href='/help'>Help</a></div></div>" + nav_foot(badges.get("foot")) + "</nav>")


# 1.1.2 (owner, 2026-12-21, decision 14): below 1024 px the main pages sit in a bar of their own, each an icon and a
# short word with its sidebar badge: along the bottom on a phone (under 768 px), down the left as an icon rail on a
# tablet. More opens the whole menu (the same tick box as before: no script). (path, its short word, its full name)
NAV_BAR = (("/", "Status", "Status"), ("/fix", "To fix", "To fix"), ("/queue", "Queue", "Queue"),
           ("/changes", "Changes", "Changes to apply"))
NAV_BAR_MORE = "More"


def nav_bar_spec(u, fix_count=None, badges=None):
    """the badge one bar link shows, as data ({"n", "c", "w"} or None): To fix's one number (menu_fix_spec: broken
    now in red while there is one, else the more problems; the words name both), the others the sidebar's own"""
    if u == "/fix":
        return menu_fix_spec(fix_count, badges)
    sp = nav_badge_spec(u, fix_count, badges)
    return sp if sp and "n" in sp else None


def nav_more_spec(badges=None):
    """More's badge: the sidebar sections' pages added up as a closed section adds them (nav_group_spec), or None"""
    return nav_group_spec("the menu", [u for _, links in NAV_MORE for u, _ in links], badges or {})


def nav_bar_badge_html(spec):
    """a bar item's badge: the number to see, its words on hover (the item's aria-label says them: a narrow bar
    item holds no hidden sentence of its own). "" for None"""
    if not spec:
        return ""
    n = spec["n"] if isinstance(spec["n"], str) else f"{_int(spec['n']):,}"      # "!": a step, not a count
    return f" <span class='n {spec['c']}' title='{_e(spec['w'])}' aria-hidden=true>{_e(n)}</span>"


def nav_bar_html(current=None, fix_count=None, badges=None):
    """the phone's bottom bar and the tablet's icon rail (one list, CSS places it; hidden from 1024 px, where the
    sidebar shows): NAV_BAR's pages, the current one marked, then More, the label of the menu's tick box (navt). An
    item with a badge is named with its words ("Changes: 2 changes staged, not applied yet")"""
    here = nav_link_of(current)
    badges = badges or {}
    out = []
    for u, short, full in NAV_BAR:
        cur = " aria-current=page" if u == here else ""
        tip = f" title='{_e(full)}'" if full != short else ""
        sp = nav_bar_spec(u, fix_count, badges)
        name = f" aria-label='{_e(short)}: {_e(sp['w'])}'" if sp else ""
        out.append(f"<a class='pb pi-{nav_icon(u)}' href='{_e(lib_href(u, current))}'{cur}{tip}{name}><span class=pl>"
                   f"{_e(short)}</span>{nav_bar_badge_html(sp)}</a>")
    # a page that isn't one of the bar's four (the Ladder, Tasks, Upgrade search...) lights More: you are in its menu
    inside = " here" if here and here not in {u for u, _, _ in NAV_BAR} else ""
    out.append(f"<label for=navt class='pb pmore pi-more{inside}'><span class=pl>{NAV_BAR_MORE}</span>"
               f"{nav_bar_badge_html(nav_more_spec(badges))}</label>")
    return f"<div class=pbar role=group aria-label='Main pages'>{''.join(out)}</div>"


def menu_fix_count(fix_count=None, badges=None):
    """1.0.8 (B24): the To fix count beside the Menu button, where the sidebar is folded (below 1024 px): a link to
    To fix with the number, so a phone keeps the at-a-glance count the sidebar gives. Status' own split (broken now,
    more problems) when it has one, else the one number; nothing at 0"""
    sp = menu_fix_spec(fix_count, badges)
    if not sp:
        return ""
    return (f"<a class='mfix {sp['c']}' href='/fix' title='{_e(sp['w'])}'><span aria-hidden=true>{sp['n']:,}</span>"
            f"<span class=sr>{_e(sp['w'])}</span></a>")


def menu_fix_spec(fix_count=None, badges=None):
    """menu_fix_count's number, color and words as data (pulse_view sends it to the page script). None at 0"""
    split = (badges or {}).get("fix_split")
    if isinstance(split, tuple) and len(split) == 2:
        b, m = (_int(x) for x in split)
        # review 6 (F1-3): the red broken-now count while there is one (the sidebar's red pill and Status' "11 broken
        # now"), else the more problems; never the two added up, a number no page shows. The words name both
        n, color = (b, "bad") if b else (m, "warn")
        words = split_words((b, m))
    else:
        n = _int(fix_count) if fix_count is not None else 0
        color, words = "bad", plural(n, "problem") + " to fix"
    return {"n": n, "c": color, "w": words} if n > 0 else None


def nav_foot(foot):
    """1.0.8 (F24): the sidebar's foot, the three things worth seeing from every page, each a link with a dot and a
    word (never the color alone): the upgrade search's state, Report only (amber while it is on: nothing is sent)
    and the free space with Trends' forecast. foot: nav_state's {"sweep": word, "report_only": bool, "disk": {...}}"""
    rows = [f"<a href='{r['h']}'{' class=ron' if r.get('ron') else ''}><i class='dot {r['d']}' aria-hidden=true></i>"
            f"{_e(r['t'])}</a>" for r in nav_foot_rows(foot)]
    return f"<div class=nfoot aria-label='At a glance' role=group>{''.join(rows)}</div>" if rows else ""


def nav_foot_rows(foot):
    """nav_foot's rows as data, [{"h": its fixed link, "d": the dot's color, "t": its words, "ron": Report only on}]:
    nav_foot draws them, and the page script redraws them from pulse (pulse_view)"""
    if not isinstance(foot, dict):
        return []
    rows = []
    sw = foot.get("sweep")
    if isinstance(sw, str) and sw:
        dot = "ok" if sw == "running" else "bad" if sw == "error" else "warn" if sw in ("stopping", "held") else ""
        rows.append({"h": "/search#sweep", "d": dot, "t": f"Upgrade search: {sw}"})
    if "report_only" in foot:
        on = bool(foot["report_only"])
        rows.append({"h": "/settings?tab=general#report-only", "d": "warn" if on else "",
                     "t": f"Report only: {'on' if on else 'off'}", "ron": on})
    dl = foot.get("disk")
    if isinstance(dl, dict) and isinstance(dl.get("free"), (int, float)):
        days = dl.get("days")
        soon = days is not None and days < DISK_SOON_DAYS
        rows.append({"h": "/trends", "d": "warn" if soon or dl.get("low") else "",
                     "t": f"Disk: {size_text(dl['free'])} free" + (", nearly full" if disk_low_shown(dl) else f", {disk_time(days)} left" + (" (early estimate)" if (dl.get("nights") or FORECAST_NIGHTS) < FORECAST_NIGHTS
                                                                  else "") if soon else "")})
    return rows


MEDIA_SERVERS = ("plex",) + tuple(arrtool.MS_KINDS)


def media_server_of(server, cfg=None):
    """the Media servers tab a request means: ?server= when it names one, else the first server that is set up with a
    library picked on its card (Plex first), else the first one set up at all, else Plex. A Plex connected with no
    library picked has nothing to show, so a Jellyfin with libraries opens first (1.0.6 H8)"""
    if server in MEDIA_SERVERS:
        return server
    cfg = cfg if isinstance(cfg, dict) else {}
    up = [k for k in MEDIA_SERVERS if isinstance(cfg.get(k), dict) and cfg.get(k)]
    picked = [k for k in up if arrtool.plex_sections_conf(cfg.get(k))]
    return (picked or up or ["plex"])[0]


def hub_paths(title):
    """the paths in the tab row of title's hub, its second row's too (empty for a page in no hub)"""
    t = str(title or "")
    path = HUB_TITLE_PATH.get(t) or HUB_TITLE_PATH.get(t.split(":", 1)[0])
    for hub, _, _ in HUB_TABS:
        us = frozenset(u for u, *_ in hub_pages(hub))
        if path in us:
            return us
    return frozenset()


def hub_of(title, current=None):
    """-> (the hub's name, its tabs, the page showing, its name) for a page in a hub (HUB_TABS), or None. The page can
    be one of a tab's several (SUB_TABS)"""
    t = str(title or "")
    path = HUB_TITLE_PATH.get(t) or HUB_TITLE_PATH.get(t.split(":", 1)[0])
    if current and any(current == u for u, *_ in hub_pages()):
        path = current
    for hub, name, tabs in HUB_TABS:
        label = next((n for u, n, _ in hub_pages(hub) if u == path), None)
        if label:
            return name, tabs, path, label
    return None


def hub_tabs(title, current=None):
    """the tab strip of a hub page (HUB_TABS): plain links to the hub's pages, the one showing marked. "" for a page
    that isn't in a hub. current, when it is one of a hub's tabs (/media?server=emby), is the tab marked"""
    hub = hub_of(title, current)
    if not hub:
        return ""
    name, tabs, path, _ = hub

    def row(cls, label, links, on):
        return (f"<div class={cls} role=navigation aria-label='{_e(label)} pages'>" + "".join(
            f"<a href='{_e(lib_href(u, path))}'{' aria-current=page' if u == on else ''}>{_e(lbl)}</a>"
            for u, lbl in links) + "</div>")
    top = SUB_OF.get(path)
    return row("hub", name, tabs, top or MORE_OF.get(path) or path) + (row("'qf subtabs'", *SUB_TABS[top], path) if top else "")


# 1.1.2 (R07-08, R13-F4): the pages that show one library's ranks, preferences or ladder (each reads ?lib=). On one of
# them with a valid ?lib=, its tab row and the sidebar's links to the others carry the library, so Ranks, Organize,
# What if, Ladder and Preferences keep the one picked. Added when the links are drawn: HUB_TABS stays plain paths
LIB_KEEP_PATHS = frozenset({"/what-if", "/ladder", "/styles/about", "/styles"})


def request_lib(query):
    """the library a request's ?lib= names, when it is a valid library name (arrtool.INSTANCE_NAME_RX), else None"""
    v = (urllib.parse.parse_qs(str(query or "")).get("lib") or [""])[0]
    return v if v and arrtool.INSTANCE_NAME_RX.match(v) else None


def page_lib():
    """the library this request's ?lib= named (the handler sets PAGE_PREFS.lib for each GET), or None"""
    v = getattr(PAGE_PREFS, "lib", None)
    return v if isinstance(v, str) and v and arrtool.INSTANCE_NAME_RX.match(v) else None


def lib_href(u, here):
    """u, with ?lib= of this request when both u and the page showing (here, a path) read it"""
    lib = page_lib()
    p, _, q = u.partition("?")
    if lib and p in LIB_KEEP_PATHS and str(here or "").partition("?")[0] in LIB_KEEP_PATHS:
        return page_url(p, lib=lib, **dict(urllib.parse.parse_qsl(q)))
    return u


def running_html(running):
    """the header's pill naming the job (or the upgrade search) running now, and a thin moving bar under the header"""
    sp = running_spec(running)
    if not sp:
        return ""
    return (("<span class=runbar aria-hidden=true></span>" if sp["bar"] else "") +
            f"<a class='pill {sp['c']} runpill rp-{sp['k']}' href='{_e(sp['h'])}' title='{_e(sp['title'])}' "
            f"aria-label='{_e(sp['a'])}'>{_e(sp['t'])}</a>")


# owner, 2026-12-19: the header says when the upgrade search is held. A phone shows no sidebar foot, so without this
# its header lost the green dot and said nothing; it shows an amber dot and the word "held" (the foot's own word and
# color), and the widths without the foot show "Upgrade search: held". The page script redraws it from the foot rows
HELD_TITLE = "The upgrade search is held: Upgrade search says why"


def held_html(foot):
    """the header's amber "held" pill while the upgrade search is held (nav_foot_state's "held"), else """""
    if not (isinstance(foot, dict) and foot.get("sweep") == "held"):
        return ""
    return (f"<a class='pill p-warn heldpill' href='/search#sweep' title='{_e(HELD_TITLE)}' "
            "aria-label='Upgrade search: held'><span class=hpw>Upgrade search: </span>held</a>")


# the header pill's word while a run winds down after the upgrade search was turned off (_nav_state_build)
UPGRADE_SEARCH_STOPPING = "upgrade search stopping"


def running_spec(running):
    """running_html's pill as data ({"t" words, "h" link, "c" pill color, "title", "bar": the moving bar, "k": what
    runs, search or job, for the phone's dot (its color and shape), "a": its name for a screen reader, the pill's own
    words, so the phone's dot (which shows no word) is named as the wide header says it, review 4 C7}), or None: the
    page script redraws the pill from pulse (pulse_view)"""
    if not running:
        return None
    r = str(running)[:40]
    if r == UPGRADE_SEARCH_STOPPING:
        return {"t": "Upgrade search: stopping", "h": "/search#sweep", "c": "p-warn", "bar": False, "k": "search",
                "a": "Upgrade search: stopping",
                "title": "The upgrade search is turned off: its last run ends after the search it is on"}
    if r == "upgrade search":
        return {"t": "Searching for upgrades", "h": "/search#sweep", "c": "p-mut", "bar": False, "k": "search",
                "a": "Searching for upgrades",
                "title": "The upgrade search is running: it searches a few titles at a time, all day"}
    job = next((n for n in JOB_ORDER if job_label(n)[0] == r or n == r), None)
    # 1.1.2 (R20-18): the job in the owner's words (Tasks' own name, "Library audit"), never its raw name ("audit");
    # "j" names the job, so the page script adds its time so far and the jobs waiting from pulse's queue (live-nav)
    w = job_label(job)[0] if job else r
    return {"t": f"Running: {w}", "h": f"/system/tasks#job-{job}" if job else "/system/tasks", "c": "p-run",
            "bar": True, "k": "job", "a": f"Running: {w}", "title": f"Running now: {w}", "j": job or ""}


_REFRESH_RX = re.compile(r"<meta http-equiv=refresh content=\d+>")
# with the page script: the refresh inside <noscript> and the script's own note of it (page()), both taken out by
# ?norefresh=1
_LIVE_REFRESH_RX = re.compile(r"<noscript><meta http-equiv=refresh content=\d+></noscript><meta name=live-every "
                              r"content=\d+>")
_REFRESH_PATH_RX = re.compile(r"^/[A-Za-z0-9/_.-]{0,100}\Z")


# a cards table, alone or with more classes (<table class='cards hogs'>): every one gets the roles
_CARDS_RX = re.compile(r"<table class=(cards|'cards [a-z ]+')((?: data-oa=[a-z]+)?)>(.*?)</table>", re.S)


def table_roles(body):
    """a phone shows a table.cards as blocks (CSS), and a browser then drops the table's meaning for a screen reader:
    explicit roles keep it (table, row, columnheader with scope, cell; WCAG 1.3.1). The response's last step, so every
    renderer's own markup stays as it is"""
    def one(m):
        oa, inner = m.group(2), m.group(3)
        if "<table" in inner:
            return m.group(0)
        inner = re.sub(r"<tr(\s[^>]*)?>", lambda t: f"<tr role=row{t.group(1) or ''}>", inner)
        inner = re.sub(r"<th(?![\w-])(\s[^>]*)?>", lambda t: f"<th role=columnheader scope=col{t.group(1) or ''}>", inner)
        inner = re.sub(r"<td(?![\w-])(\s[^>]*)?>", lambda t: f"<td role=cell{t.group(1) or ''}>", inner)
        return f"<table class={m.group(1)}{oa} role=table>{inner}</table>"
    return _CARDS_RX.sub(one, body)


def refresh_control(body, path, query):
    """a page that reloads itself (meta refresh) gets a "Stop auto-refresh" link beside its heading; the same page with
    ?norefresh=1 (exactly that) is served without the reload, so a keyboard or screen-reader user keeps their place
    (WCAG 2.2.1). path must be a plain page path; the link keeps the query's other fields, re-encoded"""
    if "<meta http-equiv=refresh" not in body or not _REFRESH_PATH_RX.match(str(path or "")):
        return body
    qs = [(k, v) for k, v in urllib.parse.parse_qsl(str(query or ""), keep_blank_values=True)[:20]]
    if any(k == "norefresh" and v == "1" for k, v in qs):
        if _LIVE_REFRESH_RX.search(body):
            return _LIVE_REFRESH_RX.sub("", body, count=1)
        return _REFRESH_RX.sub("", body, count=1)
    href = path + "?" + urllib.parse.urlencode([(k, v) for k, v in qs if k != "norefresh"] + [("norefresh", "1")])
    return body.replace("</h1>", f"</h1><a class=norefresh href='{_e(href)}'>Stop auto-refresh</a>", 1)


def nav_fill(body, current, fix_count=None, badges=None, running=None):
    """the handler's last step on an HTML page: the nav again, knowing the path, the To fix count and the other
    badges; and the running pill in the header"""
    body = _NAV_RX.sub(lambda m: nav_html(current, fix_count, badges), body, count=1)
    wl = (badges or {}).get("wanted")
    if wl and isinstance(wl, str) and FIX_LIB_RX.match(wl):
        body = body.replace("<a href='/wanted'", f"<a href='{_e(wanted_href(wl))}'", 1)
    if running:
        body = body.replace("<div class=hl>", running_html(running) + "<div class=hl>", 1)
    held = held_html((badges or {}).get("foot"))
    if held:
        body = body.replace("<div class=hl>", held + "<div class=hl>", 1)
    return body


_TABLE_RX = re.compile(r"<table>(.*?)</table>", re.S)
_TR_RX = re.compile(r"<tr([^>]*)>(.*?)</tr>", re.S)
_COLGROUP_RX = re.compile(r"\s*<colgroup\b.*?</colgroup>", re.S)


# a phone card's cell stacks its label over its value when the value is long or holds a field: a text field, a list
# box, a list, a fold or a code block (a tick box or a button alone keeps the label beside it)
CARD_STACK_CHARS = 60
_CARD_STACK_RX = re.compile(r"<(?:input(?![^>]*\btype=['\"]?(?:checkbox|radio|hidden|submit)\b)|select|textarea|pre|ul|ol"
                            r"|details)\b")


def _card_stacks(cell):
    """True when a phone card shows this cell's label above its value (see CARD_STACK_CHARS)"""
    if _CARD_STACK_RX.search(cell):
        return True
    text = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style)\b.*?</\1>", "", cell, flags=re.S)))
    return len(" ".join(text.split())) > CARD_STACK_CHARS


def cardify(body):
    """tables whose first row is headers get class=cards and each cell its header as data-label, so a phone
    shows one card per row with the labels (CSS only, no JS). Tables without a header row are left alone."""
    def one(m):
        extra, oa, inner = m.group(1), m.group(2), m.group(3)
        rows = _TR_RX.findall(inner)
        # a header row is all <th>: a key/value table (About) has <th> and <td> in its first row, and must keep it
        if not rows or "<th" not in rows[0][1] or "<td" in rows[0][1] or "<table" in inner:
            return m.group(0)
        labels = [re.sub(r"<[^>]+>", "", re.sub(r"<span class=(?:srts|sr)>.*?</span>", "", x, flags=re.S)).strip()
                  for x in re.findall(r"<th[^>]*>(.*?)</th>", rows[0][1], re.S)]

        def row(mr):
            if "<th" in mr.group(2):
                return mr.group(0)
            i = [0]

            def cell(mc):
                attrs = mc.group(1) or ""
                sp = re.search(r"\bcolspan=['\"]?(\d+)", attrs)
                span = int(sp.group(1)) if sp else 1
                if span > 1 and "data-label=" in attrs:         # one that says its own label keeps it
                    i[0] += span
                    return f"<td{attrs}><div class=v>{mc.group(2)}</div></td>"
                if span > 1:                    # a cell across columns has no one label: full width, no label
                    i[0] += span
                    return f"<td data-span{attrs}><div class=v>{mc.group(2)}</div></td>"
                lab = labels[i[0]] if i[0] < len(labels) else ""
                if not re.match(r"[a-z]\d", lab):          # as the desktop header shows it (th::first-letter);
                    lab = lab[:1].upper() + lab[1:]          # x265 keeps its small x, as th .nc does
                i[0] += 1
                if lab.lower() in ("library", "instance") and "class=" not in attrs:
                    attrs += " class=lib"                       # radarr-4k never breaks at its hyphen
                # 1.0.6 (R6, design 9.5): a long value (a sentence, an error) or a field reads label over value on
                # a phone, so it gets the card's whole width instead of the column beside a 30% label
                stk = " data-stk" if (i[0] > 1 and "data-stk" not in attrs and extra != "tasks"
                                      and _card_stacks(mc.group(2))) else ""      # Tasks: one label/value layout
                return (f"<td data-label='{html.escape(html.unescape(lab), quote=True)}'{stk}{attrs}>"
                        f"<div class=v>{mc.group(2)}</div></td>")       # one grid item per cell on a phone
            return f"<tr{mr.group(1)}>" + re.sub(r"<td(\s[^>]*)?>(.*?)</td>", cell, mr.group(2), flags=re.S) + "</tr>"
        cls = f"'cards {extra}'" if extra else "cards"
        # a Sort: row only where there is something to sort (two rows or more)
        sp = sort_pills(rows[0][1]) if sum(1 for _, r in rows if "<th" not in r) >= 2 else ""
        return sp + f"<table class={cls}{oa}>" + _TR_RX.sub(row, inner) + "</table>"
    return _CARD_TABLE_RX.sub(one, body)


# the elements whose own text stays as it is: an option, a title and a chart's text hold no HTML element, code is copied
# as it is, and a button is one line already (its words are flex items: a part of its own would lose the space before it)
_LIBN_NOT = r"(?!</(?:option|title|textarea|script|style|code|pre|button|text|tspan|desc)>)"


def lib_names_html(body, names):
    """a library's name with a hyphen ("radarr-kids") in the page's text, in <bdi class=libn>: the browser may break a
    plain hyphen, so a line ended "radarr-" and the next began "kids". In the bdi (an inline block) the whole name goes
    to the next line first, and breaks only when it is wider than its place. Text only: never an attribute, an option,
    a title, code, or a name that is part of a path or a longer word. names: the config's libraries"""
    names = sorted({_e(n) for n in names if isinstance(n, str) and "-" in n}, key=len, reverse=True)
    if not names or not isinstance(body, str):
        return body
    one = re.compile(r"(?<![\w/.-])(?:" + "|".join(map(re.escape, names)) + r")(?![\w/-]|\.\w)")
    # a run of text between two tags, only where one of the names is in it (a plain look first: most runs have none)
    return re.sub(r">([^<>]*-[^<>]*)(?=<)" + _LIBN_NOT,
                  lambda m: ">" + one.sub(lambda n: f"<bdi class=libn>{n.group(0)}</bdi>", m.group(1)), body)


_STICK_SECTION_RX = re.compile(r"<section\b[^>]*>.*?</section>", re.S)
_STICK_TABLE_RX = re.compile(r"<table\b[^>]*>.*?</table>", re.S)
STICK_MARK = "class='bulk inline stick'"


def stick_scrollers(body):
    """(1.0.9 review, H3) a section with a sticky bulk bar scrolls nothing itself (CSS: its sticky bar would stick
    to it, not the window): each of its tables goes in a div.bx box that scrolls sideways on its own. A section with
    another section inside it is left alone"""
    if STICK_MARK not in body:
        return body

    def one(m):
        s = m.group(0)
        if STICK_MARK not in s or s.count("<section") > 1:
            return s
        return _STICK_TABLE_RX.sub(lambda t: "<div class=bx>" + t.group(0) + "</div>", s)
    return _STICK_SECTION_RX.sub(one, body)


# the tables cardify takes: plain ones, Storage's Space hogs, To fix's lists, Settings → Libraries, the per-library
# tables that share one column layout (Profiles, Leaving Soon, Templates), and Tasks' Running and queued (rq: its time
# and source cells no longer push a phone sideways) (their own class kept)
# (1.1.0) a data-oa mark the page script reads (data-oa=virt, trends, organize) rides along and is kept
# (1.1.3) Torrent jobs' switches (swlist), a media server's Snapshot (snapt) and Titles by style (styl)
# (1.1.1) Styles' lists (prefc); (1.3.0) Config backups (cfgbk: its Roll back… was cut off on a phone) and Setup's format map (wmap)
_CARD_TABLE_RX = re.compile(r"<table(?: class=(hogs|fixt|libs|keyst|eps|chg|tfiles|pft|lsin|tfmt|lslibs|simtab|usum|applytab|fmttab|setupt|tasks|jtab|strikes|rq|prefc|swlist|snapt|styl|cfgbk|wmap))?((?: data-oa=[a-z]+)?)>(.*?)</table>", re.S)


def clear_url(path, keep=None):
    """a filter's "clear" link: the page with no filter; on a page that remembers its library, an empty lib= clears
    that too"""
    u = page_url(path, **dict({k: "" for k in ("q", "lib")}, **(keep or {})))
    return u + ("&" if "?" in u else "?") + "lib=" if path in LIB_MEMORY else u


FILTER_WORDS = {"name_lacks_group": "Name lacks the release group", "no_release_name": "No stored release name",
                "scores_as_x264": "Name lacks x265/HEVC", "no_tier_match": "x265 file matches no rank",
                "needs_you": "Needs you", "unpacking": "Waiting to unpack", "will_resolve": "Will sort itself out",
                "delayed": "Waiting on a delay profile", "client_error": "Torrent in error"}


def filter_word(v):
    """a filter value as the tables say it: 'needs_you' -> 'Needs you', 'name_lacks_group' -> 'Name lacks ...'"""
    return FILTER_WORDS.get(v) or str(v).replace("_", " ").capitalize()


FILTER_PLACEHOLDER = "filter by title, release or group"


def q_input(q, placeholder=FILTER_PLACEHOLDER, fid="fq"):
    """a filter form's text box (name q): the same box on every page that filters"""
    return (f"<label class=sr for={_e(fid)}>Filter</label><input type=search id={_e(fid)} name=q maxlength=100 "
            f"value='{_e(q or '')}' placeholder='{_e(placeholder)}'>")


def filter_bar(path, q, libs, kinds=None, kind_label="kind", keep=None, placeholder=FILTER_PLACEHOLDER, sorts=None):
    """a GET form: text, library and (optionally) kind. Bookmarkable; nothing is written. keep: {name: value}
    carried as hidden fields (the Queue's protocol pill), and kept by the clear link too. A kind's value stays the
    report's id; the option shows it in words. sorts: [(value, words)] for an Order select (sort=), first = default.
    libs None: no library select (a page whose rows have no library)"""
    def opts(vals, cur, all_label, words=False):
        return f"<option value=''>{_e(all_label)}</option>" + "".join(
            f"<option value='{_e(v)}'{' selected' if v == cur else ''}>{_e(filter_word(v) if words else v)}</option>"
            for v in vals)
    order = ("<label class=sr for=fsort>Order</label><select id=fsort name=sort>" + "".join(
        f"<option value='{_e(v)}'{' selected' if v == (q.get('sort') or sorts[0][0]) else ''}>{_e(w)}</option>"
        for v, w in sorts) + "</select>") if sorts else ""
    return (f"<form class=filters method=get action='{_e(path)}'>{q_input(q.get('q'), placeholder)}"
            + (f"<label class=sr for=flib>Library</label>"
               f"<select id=flib name=lib>{opts(sorted(libs), q.get('lib'), 'All libraries')}</select>"
               if libs is not None else "") + (f"<label class=sr for=fkind>{_e(kind_label.title())}</label><select id=fkind name=kind>"
                           f"{opts(kinds, q.get('kind'), 'Every ' + kind_label, True)}</select>" if kinds else "")
            + order
            + "".join(f"<input type=hidden name='{_e(k)}' value='{_e(v)}'>" for k, v in (keep or {}).items() if v)
            + "<button>Filter</button>" + (f" <a href='{_e(clear_url(path, keep))}'>Clear</a>" if any(q.get(k) for k in ("q", "lib", "kind"))
                                          else "") + "</form>")


EXPORT_FORMATS = {"csv": "text/csv; charset=utf-8", "json": "application/json"}


def export_links(path, **params):
    """"Download CSV · JSON" for a table, with the page's filters and sort"""
    return ("<p class=mut>Download this list: "
            + " · ".join(f"<a href='{_e(page_url(path, **dict(params, fmt=f)))}' aria-label='Download this list as {f.upper()}'>{f.upper()}</a>" for f in EXPORT_FORMATS)
            + "</p>")


def _csv_cell(v):
    """one CSV value; text a spreadsheet would run as a formula (=, +, -, @, tab, CR) gets a leading quote"""
    if v is None:
        return ""
    if isinstance(v, (dict, list)):
        v = json.dumps(v, ensure_ascii=False)
    s = str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") and not re.match(r"^-?\d+(\.\d+)?\Z", s) else s


def export_body(rows, cols, fmt):
    """rows (dicts) -> (text, content type) as CSV (a header row of the column names) or JSON (a list of objects)"""
    recs = [{name: r.get(key) for name, key in cols} for r in rows]
    if fmt == "json":
        return json.dumps(recs, indent=1, ensure_ascii=False) + "\n", EXPORT_FORMATS["json"]
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow([name for name, _ in cols])
    for rec in recs:
        w.writerow([_csv_cell(rec[name]) for name, _ in cols])
    return buf.getvalue(), EXPORT_FORMATS["csv"]


# the filters a page carries on every link page_url builds for it while it renders (url_keep): its text filter,
# library and order. A link that names one of them itself (q="" for Show all) wins.
URL_KEEP_KEYS = ("lib", "q", "sort", "dir")
URL_KEEP = threading.local()


@contextlib.contextmanager
def url_keep(paths, **params):
    """while a page renders: every page_url for one of paths carries these filters (empty ones left out), first in the
    query, so a pager, a sort heading, an export link and a button's way back all keep them"""
    old = getattr(URL_KEEP, "v", None)
    URL_KEEP.v = (frozenset(paths), {k: v for k, v in params.items() if k in URL_KEEP_KEYS and v})
    try:
        yield
    finally:
        URL_KEEP.v = old


def page_url(path, **params):
    """path?k=v&... with the empty ones left out, in the order given (values percent-encoded); the filters url_keep
    holds for path come first unless params name them"""
    kv = getattr(URL_KEEP, "v", None)
    if kv and path in kv[0]:
        params = dict({k: v for k, v in kv[1].items() if k not in params}, **params)
    qs = "&".join(f"{k}={urllib.parse.quote(str(v), safe='', errors='replace')}" for k, v in params.items() if v not in (None, "", False))
    return path + ("?" + qs if qs else "")


def sort_th(label, key, sort, d, href, cls="", first="asc"):
    """a clickable column heading (?sort=key&dir=asc|desc). The current one shows its arrow (CSS ::after, so a phone
    card's label stays the word) and links to the other direction. href(key, dir) -> the URL. first: the direction of its
    first press, "desc" where the big or new end is the useful one (1.3.0, X3-3)"""
    # a codec name keeps its lower case ("x265", not "X265")
    label = str(label) if re.match(r"^(x26[45]|h26[45])\b", str(label)) else str(label)[:1].upper() + str(label)[1:]
    cur = key == sort
    nd = ("asc" if d == "desc" else "desc") if cur else first
    srt = f" {'desc' if d == 'desc' else 'asc'}" if cur else ""
    aria = f" aria-sort={'descending' if d == 'desc' else 'ascending'}" if cur else ""
    return (f"<th{' class=' + cls if cls else ''}{aria}><a class='srt{srt}' href='{_e(href(key, nd))}' "
            f"title='Sort by {_e(label)}'>{_e(label)}</a></th>")


def pager(href, p, pages):
    """the centered footer of a long list: « ‹ Page p of N › ». href(n) -> the URL of page n"""
    if pages <= 1:
        return ""

    def btn(n, sym, lbl, on):
        return (f"<a href='{_e(href(n))}' title='{lbl}' aria-label='{lbl}'>{sym}</a>" if on
                else f"<span class=off aria-hidden=true>{sym}</span>")
    # 1.0.8: the numbers around this page and the first and last, so a long list can be jumped through (a phone
    # keeps the arrows and "Page p of N")
    shown = sorted({1, pages} | {n for n in range(p - 2, p + 3) if 1 <= n <= pages})
    nums, last = [], 0
    for n in shown:
        if n - last > 1:
            nums.append("<span class='pn gap' aria-hidden=true>…</span>")
        nums.append(f"<span class='pn cur' aria-current=page>{n}</span>" if n == p else
                    f"<a class=pn href='{_e(href(n))}' title='Page {n}' aria-label='Page {n}'>{n}</a>")
        last = n
    return ("<div class=pager role=navigation aria-label=Pages>" + btn(1, "«", "First page", p > 1) +
            btn(p - 1, "‹", "Previous page", p > 1) + f"<span class=at>Page {p} of {pages}</span>" + "".join(nums) +
            btn(p + 1, "›", "Next page", p < pages) + btn(pages, "»", "Last page", p < pages) + "</div>")


def quick_filters(opts, cur):
    """one-click filter pills above a list: opts [(label, href, key)], cur the key showing now"""
    return "<div class=qf>" + "".join(f"<a href='{_e(h)}'{' aria-current=page' if k == cur else ''}>{_e(lbl)}</a>"
                                      for lbl, h, k in opts) + "</div>"


def mon_icon(monitored):
    """a bookmark before a title: filled when monitored, an outline when not; nothing when it isn't known"""
    if monitored is True:
        return "<i class=mon style='--ic:url(/ui/monitored.svg)' title='Monitored' aria-label='Monitored'></i>"
    if monitored is False:
        return ("<i class='mon off' style='--ic:url(/ui/unmonitored.svg)' title='Not monitored' "
                "aria-label='Not monitored'></i>")
    return ""


def icon_btn_html(label, icon, hint="", what=None):
    """the inside of a compact 28x28 icon button: the words stay as aria-label, title and hidden text. what: the row's
    title, so a screen reader's list of buttons tells the rows apart ("Open in Radarr ↗: Heat"); on a phone the words
    show beside the icon (CSS)"""
    t = f"{label}: {hint}" if hint else label
    name = f"{label}: {str(what)[:120]}" if what else label
    return (f"class=ib style='--ic:url(/ui/{_e(icon)}.svg)' aria-label='{_e(name)}' data-l='{_e(label)}' "
            f"title='{_e(t)}'><span class=sr>{_e(name)}</span>")


def disk_rows(guards, lib_free, pool="", sizes=None):
    """the Disk Space panel's rows from readings already taken: guard details that say "NN% full" (the cache pool,
    sweep.disk_guards; free space where the guard keeps it) and each library's root-folder free space (libraries
    reporting the same number share a disk: one row). sizes: {library: (its disk's total or None, is it nearly full)}, from
    trends(). -> [{location, free, total, pct}], numbers in bytes or None; a libraries' row has "low" too (nearly full)"""
    rows = []
    for g in guards or []:
        if not isinstance(g, dict):
            continue
        d = str(g.get("detail") or "")
        m = re.match(r"^(?:disk )?(.+?)(?: is)? (\d{1,3})% full", d)
        if not m or d.startswith("cannot"):
            continue
        pct = min(100, int(m.group(2)))
        free = g.get("free_bytes") if isinstance(g.get("free_bytes"), (int, float)) else None
        loc = m.group(1)
        if loc == "cache" or g.get("guard") == "cache" and not loc.startswith("/"):
            loc = f"cache pool {short_path(pool)}" if pool else "cache pool"
        elif g.get("guard") == "cache" and loc.startswith("/"):
            loc = f"cache pool {short_path(loc)}"
        total = free / (1 - pct / 100) if free is not None and pct < 100 else None
        rows.append({"location": loc, "free": free, "total": total, "pct": pct})
    # R19-01 / F4-11: one disk read by several audits a few minutes apart differs by megabytes: readings within
    # same_disk_groups' tolerance are one disk, one row (exact equality made one Unraid share six rows)
    for f, ns in same_disk_groups(lib_free):
        # a few libraries named in the cell; more are counted, their names in a fold (disk_location_html)
        # 1.3.0 (X7-4): the audit saves the disk's size every night
        of = [sizes[n] for n in ns if n in (sizes or {})]
        total = next((t for t, _low in of if isinstance(t, (int, float)) and not isinstance(t, bool) and t >= f > 0), None)
        rows.append({"location": (", ".join(ns) + " root folder" + ("s" if len(ns) > 1 else "")) if len(ns) <= 3
                     # R2-E (S07-08): the words Trends and Weekly use for one disk under many libraries
                     else f"one share for {len(ns)} libraries", "libs": ns if len(ns) > 3 else [], "free": f,
                     "total": total, "pct": round(100 * (total - f) / total) if total else None, "low": any(low for _t, low in of),
                     "names": list(ns)})
    return rows


def disk_rows_note(rows, libs=None, table=True):
    """under Disk space: why a row covers several libraries (they share a disk) and which libraries have no row (no
    free-space reading yet), so "root folders of 7 libraries" next to 12 libraries isn't a puzzle. table: the note is
    under the Disk space table (its rows); False: under the one-line form, which has no rows (1.0.6 H6)"""
    shown = [n for r in rows or () for n in (r.get("names") or ())]
    shared = any(len(r.get("names") or ()) > 1 for r in rows or ())
    out = []
    if shared:
        # R2-E (S07-08): the tolerance as same_disk_groups has it (10 GB, or 0.2% of a bigger disk)
        out.append("Libraries whose root folders report the same free space (within 10 GB, or 0.2% of a bigger "
                   "disk) are on one share, so they " + ("share a row." if table else "are counted once."))
    # only Radarr and Sonarr libraries: the audit (its history line) is what records a root folder's free space
    missing = [n for n, v in sorted((libs or {}).items()) if isinstance(v, dict) and v.get("app") in
               ("radarr", "sonarr") and n not in shown] if isinstance(libs, dict) else []
    # R19-09: a Read only library is never audited, so no reading ever comes: said so, never "the next audit"
    ro = [n for n in missing if (libs.get(n) or {}).get("mode") == "protect"]
    wait = [n for n in missing if n not in ro]
    if wait:
        out.append(f"No free-space reading yet for {', '.join(wait)}: the next audit records "
                   f"{'it' if len(wait) == 1 else 'them'}.")
    if ro:
        out.append(f"{', '.join(ro)} {'is' if len(ro) == 1 else 'are'} Read only: the audit skips "
                   f"{'it' if len(ro) == 1 else 'them'}, so {'its' if len(ro) == 1 else 'their'} free space isn't "
                   "read here.")
    return " ".join(out)


def disk_location_html(r):
    """a Disk space row's location: its words, and the libraries a shared disk serves folded under them"""
    ns = r.get("libs") if isinstance(r.get("libs"), list) else []
    if not ns:
        return _e(r.get("location"))
    return (f"<details class=hmore><summary>{_e(r.get('location'))}</summary><ul class=alist>"
            + "".join(f"<li>{_e(n)}</li>" for n in ns) + "</ul></details>")


def _gb(b):
    if not isinstance(b, (int, float)):
        return "-"
    return f"{b / 1e12:.1f}\u00a0TB" if b >= 1e12 else f"{b / 1e9:.0f}\u00a0GB"


def render_disk(rows, libs=None):
    """Disk Space: Location | Free | Total | a usage bar (the cache pool: green under 80%, amber to 90%, red above; a
    libraries' disk: amber when it is nearly full, as Trends and Status say it, whatever its percentage). When no row knows
    its total there is no bar to draw: one line with the free space per location. libs: the config's libraries (a
    library with no reading is named under the table)"""
    if not rows:
        return ""
    line = not any(isinstance(r.get("pct"), int) or r.get("total") is not None for r in rows)
    note = disk_rows_note(rows, libs, table=not line)
    if line:
        return ("<p class='mut diskline' id=disk><b>Disk space:</b> " + " · ".join(
            f"{_gb(r.get('free'))} free <span class=mut>({_e(r.get('location'))})</span>" for r in rows[:6])
            + (f". <span class=mut>{_e(note)}</span>" if note else "") + "</p>")
    out = ["<section id=disk><h2>Disk space</h2><table><tr><th>location</th><th class=num>free space</th>"
           "<th class=num>total space</th><th>usage</th></tr>"]
    for r in rows:
        pct = r.get("pct")
        if isinstance(pct, int):
            c = (("d-warn" if r["low"] else "d-ok") if "low" in r else
                 "d-bad" if pct > 90 else "d-warn" if pct >= 80 else "d-ok")
            bar = (f"<span class='dbar{' plain' if 'low' in r else ''}' role=img aria-label='{pct}% used'><span class={c} style='--w:{pct}'></span>"
                   f"</span>{pct}%" + (" <span class=warn>nearly full</span>" if r.get("low") else ""))
        else:
            bar = "<span class=mut>total unknown (Radarr/Sonarr reports free space only)</span>"
        approx = "≈ " if r.get("total") is not None and "low" not in r else ""
        out.append(f"<tr><td>{disk_location_html(r)}</td><td class=num>{_gb(r.get('free'))}</td>"
                   f"<td class=num>{approx}{_gb(r.get('total'))}</td><td>{bar}</td></tr>")
    ours, pool = any(isinstance(r.get("pct"), int) and "low" in r for r in rows), any("low" not in r for r in rows)
    out.append("</table><p class=mut>" + ("Green under 80% used, amber from 80%, red above 90%. " if pool else "")
               + (f"{'A disk with libraries' if pool else 'A disk'} is amber only when it is nearly full, as on Trends. " if ours else "")
               + ("A total marked ≈ is worked out from the free space and the percentage." if pool else "") + "</p>"
               # 1.1.2 layout check: the note on where the numbers come from is its own line
               + (f"<p class=mut>{_e(note)}</p>" if note else "") + "</section>")
    return "".join(out)


def _fold(t):
    """lower case without accents: "Amélie" -> "amelie" (Find compares these)"""
    return "".join(c for c in unicodedata.normalize("NFKD", str(t or "")) if not unicodedata.combining(c)).lower()


def find_flat(t):
    """a Find index title's text for the state database's search: title and year folded, punctuation and spaces
    gone, casefolded. Every word find_match accepts is a substring of it (whole word, part, run across words)"""
    return re.sub(r"[^\w]|_", "", _fold(f"{t.get('title') or ''} {t.get('year') or ''}")).casefold()


_FIND_TOKEN_RX = re.compile(r"[^\W_]+(?:['’.\-&][^\W_]+)*")


def find_words(q):
    """Find's query as words to match: accents and punctuation gone ("Butt-Head" -> "butthead"), at most 8"""
    return [w for w in (re.sub(r"[^\w]|_", "", _fold(x)) for x in str(q or "").split()) if w][:8]


def find_match(q, text):
    """does every word of q start a word of text? Accents and punctuation are ignored: "the" finds "The Thing" but
    not "Brotherhood", "butthead" finds "Butt-Head", "amelie" finds "Amélie". A query word with non-ASCII letters
    left after folding (CJK, "ß") matches anywhere in the text ("物語" finds "東京物語", "ß" finds "Strasse"). -> the part of text that matched the
    first word (for "matched “…” in its details"), or None"""
    words = find_words(q) if not isinstance(q, list) else q
    if not words:
        return None
    raw = str(text or "")
    # each word of the text twice: whole ("Butt-Head" -> "butthead") and in its parts ("butt", "head")
    toks = []
    for m in _FIND_TOKEN_RX.finditer(raw):
        whole = m.group(0)
        toks.append((re.sub(r"[^\w]|_", "", _fold(whole)), whole))
        for p_ in re.finditer(r"[^\W_]+", whole):
            toks.append((_fold(p_.group(0)), p_.group(0)))
    first = None
    for i, w in enumerate(words):
        hit = next((orig for t, orig in toks if t.startswith(w)), None)
        if hit is None and not w.isascii():
            # a script written without spaces ("物語" in "東京物語") has no word starts to match, and "ß" is "ss":
            # a query word with non-ASCII letters matches anywhere, as a plain folded substring
            flat = re.sub(r"[^\w]|_", "", _fold(raw)).casefold()
            if w.casefold() in flat:
                hit = w
        if hit is None:
            # a query word may run across words of the text ("spiderman" for "Spider Man"), from a word's start
            parts = [_fold(p_.group(0)) for p_ in re.finditer(r"[^\W_]+", raw)]
            if len(w) < 4 or not any("".join(parts[k:]).startswith(w) for k in range(len(parts))):
                return None
            hit = w
        if i == 0:
            first = hit
    return first


def _match(q, *texts):
    t = (q or "").strip().lower()
    return not t or any(t in str(x or "").lower() for x in texts)


FILTER_Q_RX = re.compile(r"[^\x00-\x1f\x7f]{1,100}\Z")
SORT_DIRS = ("asc", "desc")


def filter_q(v):
    """a page's text filter (q=): up to 100 printable characters, else none"""
    v = v.strip() if isinstance(v, str) else ""
    return v if FILTER_Q_RX.match(v) else ""


def filter_lib(v, names):
    """a page's library filter (lib=): one of names, else none"""
    return v if isinstance(v, str) and FIX_LIB_RX.match(v) and v in (names or ()) else ""


def row_filter(rows, q, fields):
    """the rows that hold q (case ignored, as _match) in one of fields: a row's keys, or functions of a row; every row
    when q is empty"""
    if not q:
        return list(rows)
    return [r for r in rows if _match(q, *[f(r) if callable(f) else (r.get(f) if isinstance(r, dict) else None)
                                           for f in fields])]


def sort_rows(rows, sort, d, keys):
    """rows in the order keys[sort] gives (sort from a fixed list: anything else leaves them as they are); "desc"
    reverses. Stable, so rows that tie keep their order"""
    if sort not in keys:
        return list(rows)
    return sorted(rows, key=keys[sort], reverse=d == "desc")


def nothing_matches(q, show_all, what=""):
    """an empty filtered list: says so, with a Show all link (show_all: the page without the filter)"""
    said = f" “{_e(q)}”" if q else " these filters"
    return (f"<p class='mut nomatch emptyl'>Nothing matches{said}{_e(what)}. <a href='{_e(show_all)}'>Show all</a></p>")


ROW_CAP = 200


QUEUE_SORTS = {"download": lambda r: str(r.get("title") or "").lower(),
               "library": lambda r: (str(r.get("instance") or ""), str(r.get("title") or "").lower())}


def filter_queue(rep, q):
    """-> (report with only the matching rows, filter bar)"""
    rows = [r for r in rep.get("rows") or [] if isinstance(r, dict)]
    delayed = [r for r in rep.get("delayed") or [] if isinstance(r, dict)] if isinstance(rep.get("delayed"), list) else []
    if not rows and not delayed and not (rep.get("normal") or rep.get("idle")) and not any(q.get(k) for k in ("q", "lib", "kind",
                                                                                                    "proto")):
        return rep, ""                   # nothing in the queue: one card, no filters (queue_empty_card)
    libs = {str(r.get("instance")) for r in rows + delayed if r.get("instance")}
    # the delay-profile group is a choice of its own ("Waiting on a delay profile"), after the report's categories
    kinds = sorted({str(r.get("category")) for r in rows if r.get("category")}) + (["delayed"] if delayed else [])
    keep = [r for r in rows if q.get("kind") != "delayed" and (not q.get("lib") or r.get("instance") == q["lib"]) and
            (not q.get("kind") or r.get("category") == q["kind"]) and
            (not q.get("proto") or r.get("protocol") == q["proto"]) and
            _match(q.get("q"), r.get("title"), r.get("release"), r.get("detail"), r.get("downloadId"), r.get("indexer"))]
    # the pills pick the protocol (the category is the filter's own drop-down); each keeps the text, library and
    # category already chosen
    proto = q.get("proto") if q.get("proto") in ("usenet", "torrent") else ""
    keep_q = {k: q.get(k) for k in ("q", "lib", "kind")}
    pills = quick_filters([("All", page_url("/queue", **keep_q), "")] +
                          [(lbl, page_url("/queue", **dict(keep_q, proto=k)), k)
                           for k, lbl in (("usenet", "Usenet"), ("torrent", "Torrent"))], proto)
    # the delay-profile group takes the same search, library and protocol (it has no category: a category
    # filter leaves it out)
    dl = [r for r in rep.get("delayed") or [] if isinstance(r, dict) and q.get("kind") in (None, "", "delayed") and
          (not q.get("lib") or r.get("instance") == q["lib"]) and
          (not q.get("proto") or r.get("protocol") == q["proto"]) and
          _match(q.get("q"), r.get("title"), r.get("release"), r.get("downloadId"))] \
        if isinstance(rep.get("delayed"), list) else rep.get("delayed")
    # APPS-1: the other lists take the same text, library and protocol. A list a filter can't narrow (a grab loop has no
    # protocol, qBittorrent's own torrents no library, none of them a category) is left out while that filter is on,
    # never shown whole as if it matched
    kind, lib, prot = q.get("kind"), q.get("lib"), q.get("proto")

    def some(key, ok, *fields):
        v = rep.get(key)
        if not isinstance(v, list):
            return v
        return [r for r in v if isinstance(r, dict) and _match(q.get("q"), *[
            " ".join(_strs(r.get(f))) if isinstance(r.get(f), list) else r.get(f) for f in fields])] if ok else []
    more = {
        **{k: [r for r in some(k, not kind, "title", "release") or [] if (not lib or r.get("instance") == lib)
               and (not prot or r.get("protocol") == prot)] for k in ("normal", "idle")},
        "grab_loops": [r for r in some("grab_loops", not kind and not prot, "title", "releases") or []
                       if not lib or r.get("instance") == lib],
        "arr_only": [r for r in some("arr_only", not kind and prot != "usenet", "name", "title", "downloadId") or []
                     if not lib or r.get("instance") == lib],
        "qb_only": some("qb_only", not kind and not lib and prot != "usenet", "name", "category") or [],
        "tracker_errors": some("tracker_errors", not kind and not lib and prot != "usenet", "name", "message") or []}
    # the run's own counts, of every row: a filter hides rows, it doesn't change what the run did (1.1.3, A7)
    return dict(rep, rows=keep, delayed=dl, run_counts=queue_run_counts(rows),
                flagged=sum(1 for r in rows if r.get("act") and not r.get("removed")), **more), queue_filter_fold(
        q, pills + filter_bar("/queue", q, libs, kinds, "category", {"proto": proto}))


def queue_filter_on(q):
    """is one of Queue's filters on (its text, library, category or protocol)?"""
    return any((q or {}).get(k) for k in ("q", "lib", "kind", "proto"))


def filter_queue_reports(blocked, regret, q):
    """Queue's weekly reports under the page's filters (APPS-1) -> (the good releases blocked as stalled or slow, the
    blocklist by reason, the removals report). A library narrows all three. The text narrows the good releases; the
    other two count by reason and by indexer, so a text, category or protocol filter leaves them out (None)"""
    if not queue_filter_on(q):
        return blocked, blocked, regret

    def lib_only(rep):
        inst = rep.get("instances") if isinstance(rep, dict) else None
        if not q.get("lib") or not isinstance(inst, dict):
            return rep
        out = dict(rep, instances={k: v for k, v in inst.items() if k == q["lib"]})
        if "removals" in rep:              # the report's own total is of every library
            v = out["instances"].get(q["lib"])
            out["removals"] = len(v["rows"]) if isinstance(v, dict) and isinstance(v.get("rows"), list) else 0
        return out
    good = lib_only(blocked)
    if q.get("kind") or q.get("proto") == "usenet":          # they are stalled torrents, in no category
        good = None
    elif q.get("q") and isinstance(good, dict) and isinstance(good.get("instances"), dict):
        good = dict(good, instances={k: dict(v, stalled_good_tier=[
            x for x in v.get("stalled_good_tier") or [] if isinstance(x, dict) and _match(
                q["q"], x.get("title"), x.get("release"))]) for k, v in good["instances"].items() if isinstance(v, dict)})
    if q.get("q") or q.get("kind") or q.get("proto"):
        return good, None, None
    return good, lib_only(blocked), lib_only(regret)


def queue_filter_fold(q, inner):
    """live review mobile-9: on a phone Queue's protocol pills and filter form sit behind one "Filter (All)" line (a tick
    box and its label, no script), so the first screen shows the answer and the first group, not five controls. Open
    while a filter is on; the line names what is on. Above 760 px the label is hidden and the filters always show"""
    on = [w for w in ({"usenet": "Usenet", "torrent": "Torrent"}.get(q.get("proto") or ""), q.get("lib"),
                      filter_word(q.get("kind")) if q.get("kind") else "", f"“{q.get('q')}”" if q.get("q") else "") if w]
    what = " · ".join(str(w)[:40] for w in on) or "All"
    return (f"<input type=checkbox id=qflt class=qflt aria-label='Show the filters'{' checked' if on else ''}>"
            f"<label for=qflt class=qfltl aria-hidden=true>Filter <span class=mut>({_e(what)})</span></label>"
            f"<div class=qfltw>{inner}</div>")


def filter_upgrades(rep, q):
    inst = rep.get("instances") if isinstance(rep.get("instances"), dict) else {}
    out = {}
    for n, r in inst.items():
        if q.get("lib") and n != q["lib"] or not isinstance(r, dict):
            continue
        fl = [it for it in r.get("flagged") or [] if isinstance(it, dict) and _match(
            q.get("q"), it.get("title"), *[c.get("release") for c in _lst(it.get("chain")) if isinstance(c, dict)])]
        out[n] = dict(r, flagged=fl)
    return dict(rep, instances=out), filter_bar("/upgrades", q, set(inst))


# Upgrades' per-title table: every import the report kept ("recent", newest 50 per library), filtered and sorted
UPGRADE_WITHIN = {"24h": 1, "7d": 7}
UPGRADE_SHOWS = {"down": "Replaced with worse", "grew": "File grew", "sound": "Lost lossless sound"}
UPGRADE_SORTS = {"date": lambda r: r["date"], "title": lambda r: r["title"].lower(),
                 "score": lambda r: r["score_delta"] or 0, "size": lambda r: r["size_delta_gb"] or 0}
UPGRADE_SORT_BLANK = {"score": "score_delta", "size": "size_delta_gb"}     # a row without it is last either way
UPGRADE_EXPORT_COLS = (("library", "instance"), ("title", "title"), ("imported_local", "date_local"),
                       ("change", "change_words"), ("release", "release"), ("codec", "codec"),
                       ("old_codec", "old_codec"), ("rank", "rank"), ("old_rank", "old_rank"), ("score", "score"),
                       ("score_change", "score_delta"), ("size_gb", "size_gb"), ("size_change_gb", "size_delta_gb"),
                       ("looping", "looping"))
# an import's change as the download says it (the report's own values are up / down / same / ? / new)
UPGRADE_CHANGE_WORDS = {"up": "upgrade", "down": "downgrade", "same": "same score", "?": "unknown",
                        "new": "first copy"}


def lost_lossless(r):
    """1.3.0 (M3-2): the file that was replaced had lossless sound and the new one hasn't, by the app's own formats (a
    recent_upgrades_feed row). A fact beside the row, never a To fix row: an x265 file often comes without it"""
    return "Audio lossless" in (r.get("lost") or ()) and "Audio lossless" not in (r.get("gained") or ())


def upgrade_export_rows(rows, rep):
    """the Imports table's rows for the download, in plain values: the change in words, the local time
    ("YYYY-MM-DD HH:MM"), ranks without "(no rank)" brackets, and looping yes / no (the title is under Replaced with
    worse, or back and forth)"""
    flagged = set()
    insts = rep.get("instances") if isinstance(rep, dict) and isinstance(rep.get("instances"), dict) else {}
    for n, r in insts.items():
        for it in (r.get("flagged") or []) if isinstance(r, dict) else []:
            if isinstance(it, dict):
                flagged.add((str(n), str(it.get("title") or "")))
                if it.get("item") is not None and r.get("app") == "radarr":     # a movie: its id is the title's
                    flagged.add((str(n), _int(it.get("item"))))
    out = []
    for r in rows:
        loop = ((r["instance"], str(r.get("title") or "")) in flagged
                or (r.get("item") is not None and (r["instance"], _int(r.get("item"))) in flagged))
        out.append(dict(r, date_local=when_plain(r.get("date")),
                        change_words=UPGRADE_CHANGE_WORDS.get(r.get("change"), r.get("change") or ""),
                        rank=rank_words(r.get("tier")) or None, old_rank=rank_words(r.get("old_tier")) or None,
                        looping="yes" if loop else "no"))
    return out


def upgrade_title_rows(rep, q, now=None):
    """-> (rows, within, show, sort, dir): one row per import in the report's "recent" lists, with the page's text,
    library, time and kind filters"""
    within = q.get("within") if q.get("within") in UPGRADE_WITHIN else ""
    show = q.get("show") if q.get("show") in UPGRADE_SHOWS else ""
    sort = q.get("sort") if q.get("sort") in UPGRADE_SORTS else "date"
    dd = "asc" if q.get("dir") == "asc" else "desc"
    rows = recent_upgrades_feed(rep, n=100000) if isinstance(rep, dict) else []
    if within:
        t = now if isinstance(now, datetime.datetime) else local_dt(now) or datetime.datetime.now()
        cut = t - datetime.timedelta(days=UPGRADE_WITHIN[within])
        rows = [r for r in rows if local_dt(r["date"]) and local_dt(r["date"]) >= cut]
    if show == "down":
        rows = [r for r in rows if r.get("change") == "down" or (r.get("score_delta") or 0) < 0]
    elif show == "grew":
        rows = [r for r in rows if (r.get("size_delta_gb") or 0) > 0]
    elif show == "sound":
        rows = [r for r in rows if lost_lossless(r)]
    rows = [r for r in rows if (not q.get("lib") or r["instance"] == q["lib"]) and
            _match(q.get("q"), r["title"], r["release"])]
    rows.sort(key=UPGRADE_SORTS[sort], reverse=dd == "desc")
    if sort in UPGRADE_SORT_BLANK:
        rows.sort(key=lambda r: r[UPGRADE_SORT_BLANK[sort]] is None)
    return rows, within, show, sort, dd


UPGRADE_TITLES_OPEN = 10       # Upgrades' Latest imports: the rows shown before Show N more (F4-01)
UPGRADE_TITLES_PAGE = 25       # ... and the rows the page holds before Show all
UPGRADE_TITLES_WHOLE = 50      # live review (library-12): a list this short is on the page whole, one Show N more


def upgrade_title_acts(r, libs, back="/upgrades#titles"):
    """a downgraded movie's Interactive Search in the Imports table (the existing safe command); an episode's buttons
    need the episode id, which only the Replaced with worse rows carry"""
    n = r.get("instance")
    if n not in (libs or {}) or (libs[n] or {}).get("app") != "radarr" or _int(r.get("item")) <= 0:
        return ""
    return act_form({"do": "releases", "instance": n, "item": str(_int(r["item"])),
                     "title": str(r.get("title") or "")[:200], "label": "Interactive Search"}, back, "small")


def render_upgrade_titles(rep, q, libs=None, now=None):
    """Upgrades: every import, one row per title, with 24 h / 7 d / downgrades / grew filters, sortable, CSV"""
    rows, within, show, sort, dd = upgrade_title_rows(rep, q, now)
    # R2-E (S07-05): Show all is kept by every filter, sort and row button on the page it opens
    every = q.get("all") == "1"
    keep = {"q": q.get("q") or None, "lib": q.get("lib") or None, "all": "1" if every else None}

    def link(label, **kw):
        p = dict(keep, within=within or None, show=show or None, sort=sort if sort != "date" else None,
                 dir=dd if dd != "desc" else None)
        p.update(kw)
        cur = all(p.get(k) == (dict(within=within or None, show=show or None)).get(k) for k in kw)
        return (f"<a{' aria-current=page' if cur else ''} "
                f"href='{_e(page_url('/upgrades', **p) + '#titles')}'>{_e(label)}</a>")
    # the same pill buttons Queue and Wanted use for their filters
    pills = ("<div class='qf sub' role=navigation aria-label='When'>" + "".join(
        [link("Any time", within=None), link("Last 24 h", within="24h"), link("Last 7 days", within="7d")]) +
        "</div><div class='qf sub' role=navigation aria-label='Kind'>" + "".join(
        [link("Every import", show=None), link("Replaced with worse", show="down"), link("File grew", show="grew"),
         link("Lost lossless sound", show="sound")]) + "</div>")

    def href(key, d):
        return page_url("/upgrades", **dict(keep, within=within or None, show=show or None, sort=key, dir=d)) + "#titles"
    head = {"down": "Replaced with worse", "grew": "Files that grew", "sound": "Replaced a file with lossless sound"}.get(show, "Imports")
    days = _int(rep.get("days")) if isinstance(rep, dict) else 0
    insts_ = rep.get("instances") if isinstance(rep, dict) and isinstance(rep.get("instances"), dict) else {}
    total = sum(_int(r.get("imports")) for r in insts_.values() if isinstance(r, dict))
    n_held = len(upgrade_title_rows(rep, {"lib": q.get("lib")}, now)[0])
    kept = ""
    # with a library picked, the report is that library's alone (filter_upgrades), so total is its imports
    if head == "Imports" and not (within or q.get("q")) and total > len(rows):
        # the two counts say what each counts in the heading itself, and where the rest are
        h2 = (f"<h2>Latest imports <span class=mut>({len(rows):,} of {total:,} in {days or 30} days)</span></h2>")
        kept = (f"<p class=mut>Optimizearr keeps each library's newest {arrtool.UPGRADE_RECENT_KEEP} imports. Every "
                "import is in Radarr or Sonarr, under Activity → History.</p>")
    else:
        h2 = f"<h2>{head} <span class=mut>({len(rows):,})</span></h2>"
        if total > n_held:
            # 1.3.0 (F5-3): a filter looks only through the imports kept, so its count is no total
            n_down = sum(_int((r.get("counts") or {}).get("down")) for r in insts_.values()
                         if isinstance(r, dict) and isinstance(r.get("counts"), dict))
            kept = (f"<p class=mut>Found in the newest {n_held:,} of {total:,} imports in {days or 30} days: "
                    f"Optimizearr keeps each library's newest {arrtool.UPGRADE_RECENT_KEEP}."
                    + (f" In all {total:,}, {n_down:,} scored lower."
                       + (f" The titles to look at are under <a href='#needs'>{_e(UPGRADE_LOOP_HEAD)} ↑</a>."
                          if any(upgrade_flagged(r) for r in insts_.values()) else "")
                       if show == "down" and n_down > len(rows) else "") + "</p>")
    out = [f"<section id=titles>{h2}{kept}{pills}"]
    if show == "sound" and rows:
        out.append("<p class=mut>The old file had lossless sound (TrueHD, DTS-HD MA, FLAC), the new one hasn't. A Radarr library "
                   "can keep such movies on a Lossless copy: see <a href='/styles/about'>Styles</a>.</p>")
    if not rows:
        out.append("<p class=mut>No import matches these filters.</p></section>")
        return "".join(out)
    trs = []
    # F4-01 / F3-13: the newest 10 rows open, the rest of the first UPGRADE_TITLES_PAGE behind Show N more, and
    # every row (to ROW_CAP) one Show all away; a row's buttons come back to the page as filtered (R14-F6)
    cap = ROW_CAP if every else len(rows) if len(rows) <= UPGRADE_TITLES_WHOLE else UPGRADE_TITLES_PAGE
    base = upgrades_back_base(q)
    for r in rows[:cap]:
        rid = row_id("ut", r.get("instance"), r.get("item"), r.get("date"))
        back = row_back(base, rid)
        scd, sd = r.get("score_delta"), r.get("size_delta_gb")
        down = r.get("change") == "down" or (scd is not None and scd < 0)
        why = (f" · <a href='{_e(explain_href(r['release'], r['instance']))}' class=uexp aria-label='Explain {_e(str(r['release'])[:200])}'>Explain</a>" if r.get("release") else "")
        # a downgrade gets a button that fixes it here, not only under Replaced with worse, or back and forth
        fix = ""
        if down:
            acts = upgrade_title_acts(r, libs, back)
            fix = (f"<div class=acts>{acts}</div>" if acts else "") + \
                f"<div class=mut><a href='#needs'>{_e(UPGRADE_LOOP_HEAD)} ↑</a></div>"
        # the same rank on both sides: the formats that came and went are the reason for the score change, as Status
        # says it (1.1.3, A4: "+x265 Bluray source", a bonus, never a rank)
        why_same = "" if not r.get("old_tier") or r["old_tier"] != r.get("tier") else ", ".join(
            [m + str(x) for m, k in (("+", "gained"), ("−", "lost")) if isinstance(r.get(k), list) for x in r[k]])
        # a file that grew is a fact, not something that needs you: its words in the bar's slate (1.0.6)
        sdc = "ok" if sd is not None and sd < 0 else "sgrow" if sd is not None and sd > 0 else "mut"
        trs.append(
            f"<tr id='{rid}'><td>{title_link(r['title'], r['instance'], r.get('item'), libs)}<div class=mut>{_e(r['instance'])}"
            f"{why}</div><div>{release_name(r['release'], r.get('tier'))}</div>{fix}</td>"
            f"<td{sort_at(r['date'])}>{_e(rel_time(r['date'], now if now is not None else datetime.datetime.now()) or when_plain(r['date']))}</td>"
            # R2-E (S07-09): "no rank", as Replaced with worse and To fix say it, never "(no rank)"
            # live review (library-1): the rank cell keeps its chips whole (urank, 71-live-library.css)
            f"<td class=urank>{tier_move(rank_words(r.get('old_tier')), rank_words(r.get('tier'))) or '-'}"
            + (f"<div class=mut>{_e(why_same)}</div>" if why_same else "")
            + ("<div class=mut>was lossless sound</div>" if lost_lossless(r) else "") + "</td>"
            "<td class=num>" + (f"<span class={'bad' if down else 'ok' if scd else 'mut'}>{_e(signed(scd))}</span>"
                                 if scd is not None else "<span class=mut>new</span>" if r.get("change") == "new"
                                 else "-") + "</td>"
            "<td class=num>" + (f"<span class={sdc}>{_e(gb_signed(sd))}</span>{size_bar(sd)}" if sd is not None
                                 else "-")
            + "</td></tr>")
    head_tr = ("<tr>" + sort_th("Title", "title", sort, dd, href) + sort_th("When", "date", sort, dd, href, first="desc") +
               "<th>rank</th>" + sort_th("Score change (points)", "score", sort, dd, href, "num") +
               sort_th("Size change", "size", sort, dd, href, "num") + "</tr>")
    # Show all opens every row it holds (no second Show N more)
    # data-part: rows are missing here, so a heading's sort is the server's (quick-table.mjs)
    out.append(f"<div class=utitles{' data-part' if len(rows) > cap else ''}>" + fold_rows(("upgrades", "titles"), head_tr, trs,
                                                 n=len(trs) if every else UPGRADE_TITLES_OPEN, slack=0,
                                                 what="imports") + "</div>")
    if not every and len(rows) > cap:
        all_href = page_url("/upgrades", **dict(keep, within=within or None, show=show or None,
                                                sort=sort if sort != "date" else None,
                                                dir=dd if dd != "desc" else None, all="1")) + "#titles"
        out.append(f"<p><a href='{_e(all_href)}'>Show all {min(len(rows), ROW_CAP):,} →</a></p>")
    if every and len(rows) > ROW_CAP:
        # A20: "Showing N of M", as every list that stops short says it, and where the rest are
        # G1 (nice to have 5): the table shows its first rows with "Show N more"; this line says what the list holds
        out.append(f"<p class=mut>This list holds {ROW_CAP:,} of the {len(rows):,} · all {len(rows):,} are in the "
                   "download below (the imports Optimizearr keeps, not every import in Radarr/Sonarr).</p>")
    out.append(export_links("/upgrades/export", q=q.get("q") or None, lib=q.get("lib") or None,
                            within=within or None, show=show or None, sort=sort, dir=dd) + "</section>")
    return "".join(out)


def filter_mismatches(mm, q, libs=None):
    """the report as the page's filters leave it, and the filter bar. libs: the configured libraries, so a library
    the report doesn't hold (read only) still shows as the one picked in the menu"""
    inst = mm.get("instances") if isinstance(mm.get("instances"), dict) else {}
    kinds = sorted({str(x.get("cause")) for r in inst.values() if isinstance(r, dict) for x in r.get("rows") or []
                    if isinstance(x, dict) and x.get("cause")})
    out = {}
    for n, r in inst.items():
        if q.get("lib") and n != q["lib"] or not isinstance(r, dict):
            continue
        rows = [x for x in r.get("rows") or [] if isinstance(x, dict) and (not q.get("kind") or x.get("cause") ==
                q["kind"]) and _match(q.get("q"), x.get("title"), x.get("name"), x.get("group"))]
        if not (q.get("kind") or q.get("q")):     # no row filter: keep the report's own counts (rows stop at 500)
            out[n] = dict(r, rows=rows)
            continue
        out[n] = dict(r, rows=rows, counts=dict(collections.Counter(x["cause"] for x in rows)))
    names = set(inst) | ({q["lib"]} if q.get("lib") and q["lib"] in (libs or {}) else set())
    return dict(mm, instances=out), filter_bar("/mismatches", q, names, kinds, "cause")


PAGE_AUTH_FN = lambda: None    # noqa: E731  the running Service's auth_kind: the footer says how the page is protected
PASSWORD_MIN = 10
PASSWORD_ROUNDS = 600000           # PBKDF2-SHA256 (OWASP 2023); older hashes keep their own count until the next login
SETUP_CODE_FILE = "setup-code.txt"
ANNOUNCE_SETUP_CODE = False         # set by main(): the code goes to the container log
SETUP_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
SETUP_CODE_RX = re.compile(r"[A-Z2-9]{4}(?:-[A-Z2-9]{4}){3}\Z")


# a button that is off because the page has no password: its title (kept for hover), and the one visible line page()
# puts above the page's first table when any such button is on it (a phone shows no title, and a disabled button
# shows none anywhere)
NOPASS_TIP = "Set a page password on Settings first: these buttons reach Radarr and Sonarr"
NOPASS_TIP_ONE = "Set a page password on Settings first: this button reaches Radarr and Sonarr"
NOPASS_TIP_UNDO = "Set a page password on Settings first: an undo changes another app"
NOPASS_TIP_CONFIG = "Set a page password on Settings first: this button saves a setting"
# Run now of a RUN_NOW_LOGIN job: the button's title, and the refusal
NOPASS_RUN = {"backup": "Set a page password on Settings first: a backup takes a place in the backups kept",
              "detect-deletions": "Set a page password on Settings first: this check sends Radarr and Sonarr a Refresh"}
NOPASS_LINE = "The grayed buttons on this page are off until the page has a password, because they change something."


def nopass_html(html):
    """page()'s one visible line when the page holds a button that is off for want of a page password, else """""
    try:
        if PAGE_AUTH_FN():
            return ""
    except Exception:
        return ""
    if "title='Set a page password on Settings first" not in html:
        return ""
    return (f"<p class='warn nopass'>{_e(NOPASS_LINE)} <a href='/settings?tab=login'>Set a page password →</a> "
            "<a class=mut href='/help#buttons'>About the buttons</a></p>")


WRITERS_ON_FN = lambda: ()    # noqa: E731  the running Service's writers_on(): the footer names the jobs that change things


def footer_changes_html():
    """1.2.7 (U6-1): what changes things here, true with and without a job that does so on its own"""
    try:
        on = [str(x) for x in WRITERS_ON_FN() or ()]
    except Exception:                       # noqa: BLE001  it is on every page, the error page too: the line without names
        on = []
    names = ", ".join(on[:4]) + (f" and {len(on) - 4} more" if len(on) > 4 else "")
    return ("Jobs that change things are off until you turn them on"
            + (f" (<a href='/system/tasks'>on now</a>: {_e(names)})" if on else "")
            + ". <a href='/help#buttons'>A button ending in … asks first</a>. "
            + ("By itself Optimizearr deletes only imported fake episodes, as you turned on" if "Removing imported fakes" in on else
               "Optimizearr never deletes from your library on its own") + ". An upgrade replaces the old file.")


def access_note():
    auth = PAGE_AUTH_FN()
    return (f"Login: a token ({TOKEN_ENV})." if auth == "token" else
            "You are logged in with the page password." if auth == "password" else
            "No login is set: keep this page on your home network, or set a password on Settings.")


# the box at the top of each page: what the page is, and what a person does on it. Short on purpose: the Help page has
# the words, the README the rest.
PAGE_INTRO = {
    "Review": ("To fix's rows one card at a time, the phone's way through the list.",
               "Act on the card (its buttons are the row's own), or press Next to leave it for later. Back to the "
               "list shows every row."),
    "Templates": ("TRaSH's and Dictionarry's ready-made quality profiles, as this tool's own profile settings. Use it "
                  "to start a profile from a known recipe.",
                  "Pick a template, choose the library and base profile, press Stage, then plan and Apply on "
                  "Changes. Your scores stay as they are."),
    # the Templates subtabs that show data bundled with this version (no Check again: nothing is fetched)
    "Template formats": ("TRaSH's HDR, audio, streaming and language custom formats, bundled with this version.",
                         "Stage one for a library, then plan and Apply on Changes."),
    "Template sizes": ("TRaSH's quality-size presets, bundled with this version.",
                       "Stage a preset for a library, then plan and Apply on Changes."),
    "Wanted": ("Every library's missing and cutoff-unmet titles and what comes out in the next two weeks, read from "
               "Radarr and Sonarr when you open it. Use it to see what's still missing.",
               "Open a library's tab for its whole list, page by page. Search now asks Radarr/Sonarr for that one title or "
               "episode. Interactive Search lists its releases. Nothing else here changes anything."),
    "Status": ("How everything is doing right now: problems, the upgrade search, Radarr and Sonarr and the jobs. Start here "
               "each day.",
               "Finish Setup first: while it has steps left, its next one is the top line (it ends with the upgrade "
               "search turning on). Then work down the one list under the headline: Broken now first (each row has "
               "its button), then Problems, then To decide when you have time, then Plan and apply. If you are "
               "only minding the server for someone, Setup and Plan and apply are theirs to do."),
    "To fix": ("Everything the jobs found that needs a person, sorted into problems, suggestions and storage ideas. "
               "Use it when the sidebar shows a number.",
               # review 8 (13): one fact a line ("\0" splits them, intro_html); the row buttons stay named (R8)
               "Work down Problems first.\0A row's first button fixes it here (Search now, Interactive Search, Search "
               "subtitles, Import…, Rename…, Replace file…, Unmonitor…, Stage this rank or Stage: block this group) or, "
               "for some areas, opens the place it's fixed.\0Hide 30 days or Hide for good puts away a row you've decided "
               "to leave (only here).\0Buttons ending in … ask first. Search now, Rescan files and Skip act at once."
               "\0Tick rows to use the section's bar: Hide, Stage, Search the ticked…, Unmonitor the ticked…, "
               "Skip the ticked for 30 days… and others.\0Each lists every command and asks first, a few at a time."),
    "Queue": ("Downloads in Radarr/Sonarr, sorted by what happens next. Use it when a download is stuck.",
              "Only rows marked 'Needs you' need a hand: press Import… (it shows what it would import and asks "
              "first). A row without that button is imported by hand in its own app, Lidarr's too: Activity → Queue → "
              "Manual Import. Remove… takes a stuck download out, after a confirm page."),
    "Upgrades": ("Every file Radarr/Sonarr replaced or added in the last 30 days, how much better it scored, and "
                 "titles that were replaced with worse or went back and forth. Use it to check last night's "
                 "upgrades. It only reads, apart from the buttons. Scores are the ones Radarr/Sonarr recorded when each "
                 "file was imported or replaced (size-based formats included). Where it recorded none, this tool's "
                 "formats score the names.",
                 "Look at Replaced with worse, or back and forth. Fix them on To fix has each title's buttons (pick "
                 "a release, keep the copy you have, or press Skip in upgrade search). A downgraded movie in "
                 "Imports has its own Interactive Search. Probably fine needs nothing: the drop is only on "
                 "paper, or you already have an equally good copy again. Hide it on To fix."),
    "Search": ("What the upgrade search looked for, and what it keeps not finding. It only reads, apart from the "
               "buttons.",
               "For a title searched again and again: keep the copy you have (where its library has a Keep "
               "profile) or skip it for 90 days, with the buttons on its row. Stop skipping wakes a skipped one. To "
               "unmonitor a title, open its page (its name is a link) and press Unmonitor… there."),
    "Why not": ("Why one title isn't being upgraded or searched for. It only reads.", "Type a title and read the reason."),
    "Mismatches": ("Files whose score in Radarr/Sonarr differs from what their name scores now. Use it after the naming "
                   "fix to find the files left over.",
                   "Rename… a title here (it shows Radarr/Sonarr's old → new names and asks first). It re-reads the "
                   "files."),
    "Indexers": ("How each indexer and release group has done: grabs, fakes, failures. Use it when the same group "
                 "keeps sending bad releases.",
                 "When the Apps check flags an indexer (failing, slow, nothing grabbed or backed off), its health "
                 "row gets Retest, Set priority to 50 (lowest)… (it is still searched, and only loses a tie) or Disable…, whichever fit (the last two ask first). A group that keeps sending fakes can be blocked on To fix (Stage: block this group)."),
    "Changes": ("The one place changes to Radarr/Sonarr's formats, scores and profiles are made, in three steps: "
                "stage, plan, apply.",
                "Stage a change below (or from What if, the Ladder, Other guides or To fix), run the plan, read it, then "
                "press Apply. "
                "Nothing reaches Radarr and Sonarr before Apply."),
    "Ladder": ("One library's ranks, scores and profiles on one page, with every staged change beside it: the rank "
               "editor.",
               "Move a row, tick several and move them together, type a score or add a rank of your own. Each press is "
               "staged. Nothing reaches Radarr and Sonarr before you plan "
               "and Apply on Changes."),
    "What if": ("A dry run: what would move if a release group had another rank. It only reads.",
                "Pick a group and a rank, press Show, and stage the move if you like what you see."),
    "Explain a release": ("How a release name scores, as Radarr/Sonarr parses it. Use it when Radarr/Sonarr grabbed something "
                          "you didn't expect. It only reads.",
                          "Paste a release name to see each format it matches and why."),
    "Other guides": ("Where TRaSH's and Dictionarry's release-group lists differ from this tool's ranks. It only reads, "
                     "apart from Stage.",
                     "Open What if to see what a move does to your files, then stage the ones you agree with. Acknowledge "
                     "the TRaSH ones you disagree with on purpose."),
    "Plex": ("Where Plex, Radarr and Sonarr disagree: missing items, old paths, lost watch state.",
             "A library scan in Plex clears most rows. Each row says which. Buttons that change Plex ask first."),
    "Leaving Soon": ("Titles your Leaving Soon rules put in the media server's Leaving Soon collection, which "
                     "everyone on that server can see. After the grace period, plan offers to unmonitor them. "
                     "Nothing is deleted unless you turn Delete on and then delete each title yourself, behind a "
                     "confirm page.",
                     "Read the list. Press Keep this copy on one you want to keep. It leaves the list. On a library "
                     "with no Keep profile the button says Hold out (this run only) and keeps it off the list only "
                     "for now. Unmonitoring happens only "
                     "through Changes: plan, check, Apply."),
    "Trends": ("How the library has changed over time: codecs, mis-scored files, cutoff and free space. It only reads.",
               "Nothing to do: it's for reading."),
    "Weekly report": ("The week in one page: grabs, upgrades, space, problems. It only reads.",
                      "Nothing to do: it's for reading."),
    "Apps": ("Every Radarr, Sonarr, Lidarr and Prowlarr this tool reads: health, version and risky settings. Use it "
             "when Status shows an app warning.",
             "Red rows are broken, amber ones are worth a look, gray ones are notes. A row with a fix button: press it. "
             "It shows the setting before → after and asks first. Undo is under Changed from this page. Any other "
             "row: fix it in the app through its Open link. Recommendations lists other tools that do some of this "
             "tool's jobs and can cause its warnings. Each card says how to turn that part off in that app. "
             "Optimizearr never changes it for you."),
    "Tasks": ("The scheduled jobs: when each last ran, how it went, when it runs next. Running and queued shows "
              "what is running or waiting now, whatever started it. Use it to check last night's runs.",
              "Press Run now to run one early (only jobs that just read have it). After an update, Status shows Run "
              "new and out of date checks: it queues the checks that are new or out of date and only read, one after "
              "another, and each shows under Running and queued. Change the times under Settings → Schedule."),
    "Logs": ("Each job's log, newest lines last. It only reads.", "Open a job's log when its result says failed."),
    "Activity log": ("Everything this tool did or noticed, newest first. Use it to see what changed and to undo it. "
                     "It only reads, apart from its Undo buttons (each asks first).", "Filter by kind to find one thing."),
    "Undo": ("Every change this tool can put back, newest first: Applies, job runs, the Apps fix buttons, torrent and "
             "quarantine changes and config saves. It only reads.",
             "Press a row's own button: it shows what goes back and asks first."),
    "Undo an apply": ("Backups of Radarr/Sonarr settings taken before each apply, and Radarr and Sonarr's own backups, checked. "
                      "Use a backup to undo an apply.", "Restore… shows its dry run and asks first."),
    "Settings": ("This tool's own settings: keys, login, schedule, notifications, libraries and the apps it "
                 "connects to. Nothing here changes Radarr/Sonarr.",
                 "Each form says what it changes: a config save shows a confirm page first, keeps the old file "
                 "(state/config-backups) and is used at once. A key is saved and tested at once (you log in once, "
                 "as in Radarr/Sonarr apps)."),
    "Naming fix": ("Sets Radarr and Sonarr's file naming so every new file name carries its codec and release group, then "
                   "renames the files already there, a pilot title first.",
                   "Preview the renames, set the naming, rename one pilot title and check it in your media server, then "
                   "rename the rest in batches."),
    "Lidarr": ("Each Lidarr's quality profiles, size limits and Wanted totals, as the Lidarr profiles report last read "
               "them. This page only reads.",
               "Read them. Change a profile in Lidarr itself. The Lidarr profiles report reads them again once it is "
               "on (Settings → Schedule). While it is on, a Check again button shows at the top right and reads "
               "them now."),
    "Profiles": ("Each library's quality, delay and release profiles as Radarr/Sonarr have them now, next to what "
                 "this tool's config asks for.",
                 "Read them. To have the tool manage one, stage it below. It goes live only through Changes (plan, "
                 "read, Apply). Read only libraries can't be staged here."),
    "Setup": ("The first-run steps, in order.", "Press each step's button. The next one opens when it's done."),
    "Setup wizard": ("Seven short steps from a fresh install to a first plan: your libraries, what you want, "
                     "profiles, apps and reports.",
                     "Answer each step and press Next. Settings are saved at the last step. An API key is saved as soon as you "
                     "test or enter it. Radarr and Sonarr change only when you press Apply on Changes after that."),
    "Jellyfin / Emby": ("Where Jellyfin or Emby, Radarr and Sonarr disagree, the date-added fix, and Leaving Soon's "
                        "collection there.",
                        "Most rows clear with a library scan on the server. Put the date back… fixes one item's date "
                        "added (asks first, with its dry run)."),
    "Storage": ("Where the disk goes: the space of each library, the biggest files, GB per hour, files not in x265 yet, what "
                "could free up space, titles kept in more than one library side by side, the quarantine, and how much of the library the integrity scan has "
                "checked. Use it when the disk is filling up.",
                "Read first. Stage a big title with Stage: Efficient (Changes → plan → Apply), delete one copy of a title kept "
                "twice (Delete this copy… asks first), and empty quarantine folders past their expiry (asks first, "
                "can't be undone)."),
    "Find": ("Every title in your Radarr and Sonarr libraries that matches what you typed, from the last library "
             "audit. It only reads.",
             "Open a title to see its files, history and buttons."),
    "Title": ("One movie or show: its files and how they score, its history in Radarr/Sonarr, and where the upgrade "
              "search stands with it.",
              "Search now and Rescan files act at once. A button ending in … shows what it will do and asks first."),
}


# the jargon each page uses, linked to its Help entry from the page's About box (where a newcomer looks first)
PAGE_GLOSS = {
    "Status": (("Radarr and Sonarr", "arr"), ("upgrade search", "upgrade-search"), ("safety checks", "safety-checks"),
               ("mover", "mover-and-parity"), ("config check", "config-check"), ("Findings", "findings"),
               ("held", "held")),
    "To fix": (("problems", "problems"), ("buttons", "buttons"), ("hide", "hide"),
               ("skip in upgrade search", "skip-in-upgrade-search"), ("replaced with worse, or back and forth", "replaced-with-worse"),
               ("mis-scored file", "mis-scored-file")),
    "Queue": (("strike", "strike"), ("cross-seed", "cross-seed"), ("private trackers", "private-trackers"),
              ("delay profile", "delay-profile"), ("blocklist", "blocklist"), ("Remove Failed", "remove-failed")),
    "Upgrades": (("upgrade search", "upgrade-search"), ("rank", "release-group-rank"), ("skip in upgrade search", "skip-in-upgrade-search")),
    "Mismatches": (("mis-scored file", "mis-scored-file"), ("custom format", "custom-format-and-score")),
    "Indexers": (("indexer", "indexer"), ("RSS", "rss"), ("low quality", "low-quality"),
                 ("rank", "release-group-rank")),
    "Changes": (("stage", "stage"), ("plan and Apply", "plan-and-apply"), ("overlay", "overlay"),
                ("Keep and Efficient", "keep-this-copy-and-efficient"), ("upgrade until score", "min-score")),
    "What if": (("rank", "release-group-rank"), ("ladder", "ladder"), ("Organize", "organize")),
    "Ladder": (("rank", "release-group-rank"), ("level", "level"), ("stop line", "stop-line"), ("zone", "zone"),
               ("your own rank", "your-own-rank"), ("stage", "stage")),
    "Other guides": (("rank", "release-group-rank"), ("low quality", "low-quality")),
    "Profiles": (("custom format and score", "custom-format-and-score"), ("cutoff", "cutoff"),
                 ("variants", "variants")),
    "Leaving Soon": (("grace period", "grace-period"), ("Keep this copy and Hold out", "keep-this-copy-and-hold-out")),
    "Storage": (("quarantine", "quarantine"), ("x265 and x264", "x265-and-x264"), ("ladder", "ladder"),
                ("upgrade until score", "min-score"), ("Keep and Efficient", "keep-this-copy-and-efficient")),
    "Setup": (("Radarr and Sonarr", "arr"), ("Read only and Managed", "read-only-and-managed"), ("config check", "config-check")),
    "Search": (("upgrade search states", "upgrade-search-states"), ("lanes", "lanes"), ("safety checks", "safety-checks"),
               ("cutoff", "cutoff"), ("indexer", "indexer"), ("skip in upgrade search", "skip-in-upgrade-search")),
    "Apps": (("Radarr and Sonarr", "arr"), ("apps", "apps"), ("indexer", "indexer"), ("Remove Failed", "remove-failed"),
             ("recommendation", "recommendation")),
    "Tasks": (("Findings", "findings"), ("held", "held"), ("report only", "report-only"),
              ("config check", "config-check"), ("upgrade search states", "upgrade-search-states")),
    "Logs": (("Findings", "findings"), ("held", "held"), ("report only", "report-only")),
    "Activity log": (("activity log and backups", "activity-log-and-backups"), ("last night", "last-night"),
                     ("buttons", "buttons")),
    "Undo an apply": (("activity log and backups", "activity-log-and-backups"), ("plan and Apply", "plan-and-apply")),
    "Naming fix": (("mis-scored file", "mis-scored-file"), ("custom format", "custom-format-and-score"),
                   ("release-group rank", "release-group-rank")),
    "Trends": (("x265 share", "x265-share"), ("mis-scored file", "mis-scored-file"), ("cutoff", "cutoff")),
    "Wanted": (("wanted", "wanted"), ("cutoff", "cutoff"), ("monitored", "monitored")),
    "Explain a release": (("custom format and score", "custom-format-and-score"), ("rank", "release-group-rank"),
                          ("min score", "min-score"), ("low quality", "low-quality")),
    "Plex": (("Radarr and Sonarr", "arr"), ("Leaving Soon", "leaving-soon"), ("grab and import", "grab-and-import")),
    "Jellyfin / Emby": (("Radarr and Sonarr", "arr"), ("Leaving Soon", "leaving-soon"), ("grab and import", "grab-and-import")),
    "Settings": (("connection", "connection"), ("Read only and Managed", "read-only-and-managed"),
                 ("safety checks", "safety-checks"), ("report only", "report-only"), ("decision", "decision")),
    "Find": (("monitored", "monitored"), ("Read only and Managed", "read-only-and-managed")),
    "Title": (("buttons", "buttons"), ("monitored", "monitored"), ("Interactive Search", "interactive-search"),
              ("grab and import", "grab-and-import"), ("skip in upgrade search", "skip-in-upgrade-search"),
              ("Read only", "read-only-and-managed")),
}


def intro_html(title):
    it = PAGE_INTRO.get(title) or PAGE_INTRO.get(str(title).split(":")[0])
    if not it:
        return ""
    words = PAGE_GLOSS.get(title) or PAGE_GLOSS.get(str(title).split(":")[0]) or ()
    gl = ("<p class=mut>Words on this page: " + " · ".join(gloss_link(w, g) for w, g in words) + "</p>"
          if words else "")
    # a small chip at the top right that opens below (it was a full-width bar on every page); the line it used to
    # show is the first thing inside
    return (f"<details class=intro><summary><b>About this page</b></summary><div class=aboutp><p class=lead>{_e(it[0])}"
            # review 8 (13): a "\0" in the words starts a line of its own (one fact a line)
            f"</p><p><b>What to do here:</b> {_intro_lines(it[1])}</p>{gl}</div></details>")


def _intro_lines(words):
    """an About box's "What to do here" words, escaped; parts split by "\0" each a line of their own"""
    parts = [x for x in str(words).split("\0") if x]
    return _e(parts[0]) if len(parts) <= 1 else "".join(f"<span class=ln>{_e(x)}</span>" for x in parts)


# the header bar's icon links (right-hand side, as the arr apps' header), and each page's toolbar buttons: an icon with
# a word under it, links to the pages people go to next from there. The toolbar's actions (PAGE_ACTIONS, below) only
# queue a read-only job or post to an endpoint the page already had.
FAKES_TOOL = "/fix?area=lqcand"      # Indexers' toolbar link to To fix's fake-senders (shown only while there are some)
# the header's gear and the sidebar's Settings open the same tab (3.27): Libraries (Keys is empty on an Unraid
# connection, where the keys are found on their own)
SETTINGS_LANDING = "libraries"
SETTINGS_LANDING_HREF = f"/settings?tab={SETTINGS_LANDING}"
# 1.1.2 (R11-01, R12-08, R18-09): the jump box's index, one fixed list made here and sent once a page in the header
# box's data-jump (escaped JSON; the page script reads it, power-jump.mjs). Every sidebar page, every hub tab, every
# Settings tab, the Settings places pages already link to, each job's Schedule row, and the release groups and ranks
# of the ladder (each opens the Ladder's Groups tab with it typed in). The words after a page are what an owner may type for it
JUMP_WORDS = {
    "/": "home overview dashboard is everything ok all well", "/fix": "problems broken issues errors warnings duplicates files hide hidden rows wrong language",
    "/queue": "downloads stuck stalled slow torrents manual interactive import failed remove blocklist",
    # 1.3.0 (U3-1): the words the pages' own headings and tabs use
    "/wanted": "missing episodes movies calendar upcoming below unmet monitored search now",
    "/changes": "apply plan staged review pending waiting", "/backups": "undo revert roll back restore apply",
    "/undo": "undo revert put back last every undo run torrent quarantine",
    "/upgrades": "imports grabbed worse downgraded better replaced how much space saved", "/search": "upgrade search now sweep missing skipped pace cap limit searches a day held hand-picked handpicked near misses titles not upgrading",
    "/language": "audio dub dubbed german french spanish missing my language",
    "/mismatches": "misscored wrong score", "/naming": "rename file names format",
    "/storage": "free up space saved hogs disk full 4k unplayed quarantine integrity copies duplicates twice recycle bin big biggest large largest files size x264 codec hardlinks "
                "untracked orphans not in any app", "/trends": "disk forecast graph chart stats statistics",
    "/report/weekly": "week summary",
    "/what-if": "simulate preview move a group", "/explain": "release name parse why grab score",
    "/trash": "trash guides compare", "/dict": "dictionarry compare", "/ladder": "ladder editor rank ladder tiers scores organize move ranks",
    "/ladder?tab=groups": "ranks tiers release groups move block ban avoid a group suggested ranks in use",
    "/ladder?tab=own": "own rank custom formats legacy labels prefer legacy files",
    "/styles/about": "preferences prefer taste keep efficient lossless style lists guards",
    "/styles": "titles by style keep efficient",
    "/profiles": "quality profiles cutoff score delay release", "/templates": "templates custom formats",
    "/profiles/lidarr": "music lidarr", "/media?server=plex": "plex", "/media?server=jellyfin": "jellyfin",
    "/media?server=emby": "emby", "/leaving-soon": "delete collection grace",
    "/setup": "steps checklist", "/wizard": "first run guided", "/setup/recommended": "recommended settings",
    "/apps": "radarr sonarr prowlarr health fleet", "/indexers": "indexers scorecard fakes failing",
    "/system/tasks": "jobs run now tasks failed reports backup time", "/system/logs": "logs log output errors",
    "/system/about": "about support bundle version updates changelog release notes new", "/queue/strikes": "strikes stalled",
    "/activity": "history activity log what changed yesterday today imported new files", "/help": "help keys docs",
    "/settings?tab=schedule": "time limit minutes between runs", "/settings?tab=keys": "api key token secret", "/settings?tab=import": "import from another tool decluttarr config file",
}
# Settings places pages already link to: (label, its fixed address, the words an owner may type)
JUMP_SETTINGS = (
    ("Upgrade search: searches a day", schedule_url("sweep") + "-pace",                 # its pace row's anchor
     "pace cap limit daily batch quiet hours"),
    ("Hold files with HDR or lossless sound", schedule_url("sweep").split("#")[0] + "#hold-files",
     "keep protect dolby vision dv atmos truehd dts-hd flac audio replace better quality cutoff unmet"),
    ("Report only", "/settings?tab=general#report-only",
     "dry run nothing sent stop pause everything all writers turn off disable kill switch emergency"),
    ("Safety checks", "/settings?tab=general#safety-checks", "guards disk space"),
    ("Mover check", "/settings?tab=general#guard-mover", "mover guard unraid"),
    ("Cache check", "/settings?tab=general#guard-cache", "cache pool guard"),
    ("Parity check", "/settings?tab=general#guard-parity", "parity guard"),
    ("Config backups", "/settings?tab=general#config-backups", "backup restore"),
    ("Connection", "/settings?tab=general#connection", "unraid static local"),
    ("Folders", "/settings?tab=general#folders", "path map"),
    ("Quarantine", "/settings?tab=rules&open=quarantine#int-quarantine", "expire days rules"),
    ("Page width", "/settings?tab=general#page-width", "full width wide"),
    ("Keep it fixed", "/settings?tab=rules&open=keep_fixed#int-keep_fixed", "fixed"),
    ("Notification targets", "/settings?tab=notifications#notify-targets",
     "add test a discord telegram ntfy gotify pushover slack apprise matrix email webhook notify alerts phone"),
    ("Webhooks", "/settings?tab=integrations#webhooks", "webhook"),
    ("Viewer login", "/settings?tab=login#viewer", "read only viewer token"),
    ("Password for me, home can look", "/settings?tab=login#home-look", "family look without a password no login at home"),
    ("Sessions", "/settings?tab=login#sessions", "log out"),
    ("Read only libraries", "/settings?tab=libraries#ro-exceptions", "protect what may still reach them"),
    ("Your language", "/settings?tab=libraries#library-language", "audio language per library german french spanish dub"),
    ("Add or remove a library", "/settings?tab=libraries#find", "new library instance find libraries on this server add one by hand"),
    # APPS-4: every other card and named fold. The Integrations and Rules cards join from their own lists (jump_cards);
    # tests/test_fix113b_apps.py reads every tab and fails when a card's name finds nothing here
    ("Theme", "/settings?tab=general#theme", "dark light auto colors mode"),
    ("Update check and host names", "/settings?tab=general#general-card",
     "general advanced new release other web addresses for this page reverse proxy"),
    ("Password", "/settings?tab=login#password", "change page password"),
    ("Forgot the password", "/settings?tab=login#lost-password", "lost reset forgot it"),
    ("When and how", "/settings?tab=notifications#when-how",
     "notifications quiet hours digest daily weekly status page address links"),
    ("What gets sent", "/settings?tab=notifications#what-sent", "alerts events"),
    ("Notification preview", "/settings?tab=notifications#notify-preview",
     "show what a target would get daily digest weekly report"),
    ("Delivery log", "/settings?tab=notifications#notify-log", "notifications sent failed"),
    ("Muted alerts", "/settings?tab=notifications#mutes", "unmute hide"),
    ("Time zone", "/settings?tab=schedule#tz", "tz timezone times are in utc clock set your"),
    ("Look for apps on this server", "/settings?tab=integrations#find-apps",
     "find detect suggest from radarr and sonarr"),
    ("Cloudflare cache", "/settings?tab=integrations#cloudflare", "byparr flaresolverr solver cookies"),
    ("Private trackers", "/settings?tab=rules&open=queue_clean#queue_clean-keep_in_client_indexers",
     "keep seeding ratio"),
    ("Leaving Soon libraries", "/settings?tab=rules&open=leaving_soon#ls-libraries", "collection server"),
    ("Torrent jobs", "/settings?tab=rules#int-torrent_jobs", "tag space pause category moves on or off"),
    ("Mover pause", "/settings?tab=rules&open=mover_pause#mover-pause", "unraid torrents stop"),
    ("Space pause", "/settings?tab=rules&open=space_pause#space-pause", "disk full low free space stop downloads torrents"),
    ("Category moves", "/settings?tab=rules&open=category_moves#category-moves", "torrent label seeding finished rules"),
    ("Ignored downloads", "/settings?tab=rules&open=ignored_downloads#ignored-downloads", "skip leave alone"),
    ("Saved keys nothing uses", "/settings?tab=keys#unused-keys", "unused old key delete"),
)
# 1.1.10 (DAILY-3): what an owner asks for that is a place on a page, not a page: (its name, its fixed address, its words)
JUMP_PLACES = (
    ("Last night", "/activity?kind=overnight", "overnight while i slept this morning what happened"),
    ("Why hasn't a title upgraded", "/search#why-not", "why not wasn't grabbed fetched upgraded no upgrade"),
    ("Storage ideas", "/fix?area=storage", "free space saved duplicates recycle bin stored twice clean up"),
)
# what an owner may type for an Integrations or Rules card besides its name and its group's name
JUMP_CARD_WORDS = {
    "qbit": "torrent", "transmission": "torrent", "deluge": "torrent", "rtorrent": "torrent rutorrent",
    "sab": "usenet sab", "nzbget": "usenet", "plex": "token recently added dates", "jellyfin": "api key",
    "emby": "api key", "tautulli": "watch history", "seerr": "requests", "bazarr": "subtitles",
    "prowlarr": "indexers", "queue_clean": "strikes stalled slow speed limit remove stuck", "leaving_soon": "grace delete collection",
    "quarantine": "files cap", "integrity_scan": "corrupt ffprobe wont play", "detect_deletions": "missing refresh",
    "fleet": "drop in files", "watch_audit": "unwatched never watched rewatched", "sub_audit": "languages",
}


# 1.2.10 (X4-1): the fields of the cards that have no list of their own, by their label as the page draws it: {the card's
# address in JUMP_SETTINGS, or a Schedule row's: labels}. The other cards' come from the lists they are drawn from (jump_fields). A test reads
# every tab, so a label that changes there fails until it changes here
JUMP_FIELDS = {
    schedule_url("sweep") + "-pace": ("titles a batch", "min between batches", "GB to keep free", "GB a week", "searched first",
                                      "wait while people are watching",
                                      "skip titles a search can't fix", "Wrong audio language", "4K HDR fix", "Broken files"),
    schedule_url("queue-clean"): ("let it remove what it flags",), schedule_url("posters"): ("new posters a night",),
    schedule_url("qbit-tag"): ("add the tags",), schedule_url("qbit-signals"): ("add the tags",),
    schedule_url("qbit-category"): ("change the categories",), schedule_url("indexer-retest"): ("test the indexers again",),
    "/settings?tab=notifications#when-how": ("Status page address, for links in notifications", "Daily digest at",
                                             "Quiet hours for notifications"),
    "/settings?tab=notifications#notify-targets": ("Chat id", "Include titles and details", "Leaving Soon only, for the household",
                                                   "For one requester only", "Discord: as an embed colored by severity", "Send"),
    "/settings?tab=general#general-card": ("Look for a new release once a day", "Other host names"),
    "/settings?tab=general#report-only": ("Remind me on",),
    "/settings?tab=general#connection": ("Method", "Your Unraid server's IP", "Appdata folder"),
    "/settings?tab=general#folders": ("Folder paths",),
    "/settings?tab=rules&open=mover_pause#mover-pause": (
        "Cache map: the torrent client's path = the same folder on the cache pool", "The mover's schedule"),
    "/settings?tab=rules&open=space_pause#space-pause": (
        "Stop downloads below this much free space (GB)", "Start them again above (GB)", "Download folder, as this container sees it"),
    "/settings?tab=rules&open=ignored_downloads#ignored-downloads": ("Downloads to leave alone, one a line",),
    "/settings?tab=integrations#cloudflare": ("The solver's address, as this container reaches it",),
}


def jump_card_url(g, b):
    """an Integrations or Rules card's address, with it open"""
    return f"/settings?tab={'rules' if g in RULES_GROUPS else 'integrations'}&open={b}#int-{b}"


def jump_fields():
    """1.2.10 (X4-1): the settings' own names, for the jump box and Find: [[a card's address, [[the field's id on the page,
    its label], ...]], ...]. An empty id: the card's own place (an app's card may hold several servers). Left out: the kinds
    every app card has, an address and a key's variable. Labels only, the same for every install"""
    out = []
    for g, blocks in INTEGRATION_GROUPS:
        for b in blocks:
            got = [[f"{b}-{k.replace('.', '-')}" if g in RULES_GROUPS else "", label]
                   for k, kind, label, _lim in INTEGRATION_EDITORS[b][1] if kind not in ("env", "url", "rpc_url")]
            if got:
                out.append([jump_card_url(g, b), got])
    for u, labels in JUMP_FIELDS.items():
        more = tuple(x[2] for x in MOVER_PAUSE_FIELDS) if u.endswith("#mover-pause") else ()
        out.append([u, [["", x] for x in labels + more]])
    return out


def jump_cards():
    """every Integrations and Rules card as a Settings place: (its name, its address with it open, the words for it).
    From the lists those tabs are drawn from, so a new card is found by its name without a line here"""
    return [(INTEGRATION_EDITORS[b][0], jump_card_url(g, b), f"{JUMP_CARD_WORDS.get(b, '')} {g.lower()}".strip())
            for g, blocks in INTEGRATION_GROUPS for b in blocks]


_JUMP_CACHE = {}


def jump_index():
    """the jump box's index as data: {"p": [[label, address, words]], "j": [[job, its name]] (each a Schedule row,
    schedule_url(job)), "g": the release groups, space-separated, "r": the ranks' names,
    "x": the hash of the settings' names (jump_fields_bytes), a file of their own}.
    Fixed: made from the lists above and data/tiers.json, the same for every page and request"""
    out = []
    seen = set()

    def add(label, href, words=""):
        if href not in seen:
            seen.add(href)
            out.append([label, href, " ".join(x for x in (JUMP_WORDS.get(href, ""), words) if x)])
    for u, t in NAV_MAIN:
        add(t, u)
    for g, links in NAV_MORE:
        for u, t in links:
            add(t, u, g.lower())
    for u, t, name in hub_pages():
        add(t if t == name else f"{name} › {t}", u)
    add("Help", "/help")
    for t, u, w in JUMP_PLACES:
        add(t, u, w)
    for k, t in SETTINGS_TABS:
        add(f"Settings › {t}", f"/settings?tab={k}", "settings")
    for t, u, w in JUMP_SETTINGS + tuple(jump_cards()):
        add(f"Settings › {t}", u, w)
    # 1.2.10: after the settings, so "stop" alone still opens Report only first
    add("Ladder › Upgrade until score", LADDER_PATH + "?th=1#lband", "when upgrades stop upgrading cutoff minimum step profiles threshold")
    add("Settings › Upgrade search on or off", schedule_url("sweep"), "pause stop stopped turn off searching")
    d = tiers_data()
    ranks = []
    for blk in ("x265_tiers", "streaming_tiers"):
        for v in (d.get(blk) or {}).values() if isinstance(d.get(blk), dict) else ():
            cf = str(v.get("cf") or "") if isinstance(v, dict) else ""
            if cf and cf not in ranks:
                ranks.append(cf)
    for v in (d.get("x264_tier_cf") or {}).values() if isinstance(d.get("x264_tier_cf"), dict) else ():
        if str(v) not in ranks:
            ranks.append(str(v))
    group_display_name("x")                  # fills _GROUP_NAMES
    groups = sorted({group_display_name(g) for g in _GROUP_NAMES if g and re.match(r"^[\w.&+-]{1,40}\Z", g)},
                    key=str.lower)
    return {"p": out, "j": [[n, job_label(n)[0]] for n in JOB_ORDER if schedule_job_known(n)], "g": " ".join(groups),
            "r": ranks, "x": jump_fields_bytes()[1]}


def jump_words(s):
    """a text's words as the page script splits them (power-calc.mjs words): no accents, lower case, letters and digits"""
    t = "".join(c for c in unicodedata.normalize("NFKD", str(s or "")) if not unicodedata.combining(c)).lower()
    return re.findall(r"[^\W_]+", t)


# 1.3.0 (U3-1): small words an owner types around the ones that count; dropped when no page has every word (the page
# script's SMALL_WORDS, power-jump.mjs: a test compares them)
JUMP_SMALL = frozenset("a an the my is are was were to of in for it this that what where how do does did i me s and on any not".split())


def jump_match(q, most=6):
    """APPS-4: the pages, Settings places and Schedule rows that match what was typed, best first -> [(name, href)].
    Find lists them as the jump box does (matchEntries): the name starts with it, then each typed word starts one of
    the name's words, then of the name's and its keywords'. A word under 3 letters must be a whole word. 1.2.10 (X4-1): last
    a card with a setting of that name, and it opens there. One row a card, and a card found by its own name stays as it is.
    1.3.0 (U3-1): when nothing has every word, the same without the small ones (JUMP_SMALL), then the places that have
    the most of the words left, and more than half of them ("the big short" isn't Storage's "big files")"""
    w = jump_words(q)
    if not w or len(str(q)) > 60:
        return []
    try:
        ix = jump_index()
    except Exception:                    # noqa: BLE001  no index: Find answers with titles only
        return []
    rows = [tuple(x) for x in ix["p"]] + [(f"Settings › Schedule › {t}", schedule_url(j), f"{j} job when runs")
                                          for j, t in ix["j"]]
    big = [x for x in w if x not in JUMP_SMALL]
    return (_jump_full(w, rows) or (_jump_full(big, rows) if big and big != w else []) or _jump_most(big, rows))[:most]


def _jump_hit(x, names):
    """a typed word starts one of these words (under 3 letters: is one of them)"""
    return any(n == x if len(x) < 3 else n.startswith(x) for n in names)


def _jump_full(w, rows):
    """jump_match: the rows with every word of w, best first"""
    joined, got, fields, seen, hit = " ".join(w), [], dict(jump_fields()), set(), _jump_hit
    for i, (label, href, more) in enumerate(rows):
        name, tail = jump_words(label), " ".join(jump_words(label.split("›")[-1]))
        starts = " ".join(name).startswith(joined) or tail.startswith(joined)
        rank = 0 if starts and all(hit(x, name) for x in w) else 1 if all(hit(x, name) for x in w) else \
            2 if all(hit(x, name + jump_words(more)) for x in w) else None
        for anchor, field in fields.get(href, ()) if rank in (None, 2) else ():
            if all(hit(x, jump_words(field) + ([] if rank else name)) for x in w):
                rank, label = rank or 3, f"{label} · {field}"
                href = href.split("#")[0] + "#" + anchor if anchor else href
                break
        if rank is not None:
            got.append((rank, i, label, href))
    return [(label, href) for _r, _i, label, href in sorted(got) if not (href in seen or seen.add(href))]


def _jump_most(w, rows):
    """jump_match: the rows whose name and keywords have the most words of w, when that is more than half of them"""
    n = [sum(_jump_hit(x, names) for x in w) for names in (jump_words(f"{label} {more}") for label, _h, more in rows)]
    top = max(n, default=0)
    return list(dict.fromkeys((r[0], r[1]) for r, k in zip(rows, n) if k == top)) if top * 2 > len(w) else []


JUMP_PATH = "/ui/api/jump"
JUMP_FIELDS_PATH = "/ui/api/jump-fields"


# the header box's words, the same with script on or off (live review 2026-12-21, system-20: Settings → Integrations
# loads no script, as every page with a password box, and its box read "Find a title" beside every other page's "Jump
# to a page or title"). Without script Find still jumps: a page's own name typed there offers that page first
# (find_page_match); the "/" key hint needs script, so only a page with script shows it
FIND_BOX_WORDS = "Jump to a page or title"
FIND_BOX_LABEL = "Jump to a page or a title, or find a release name"


def jump_data_attr():
    """the header box's data-jump: the index's hash, for GET /ui/api/jump?v= ("" with no index)"""
    h = jump_bytes()[1]
    return f" data-jump={h}" if h else ""


def jump_bytes():
    """(jump_index as JSON bytes, its 12-hex hash), made once. The header box names the hash (data-jump), and the page
    script reads GET /ui/api/jump?v=<hash> the first time the box is used: cached for a year (a new index is a new
    hash), so a page carries 12 characters of it, not the whole list. Fixed data, no setting, title or library"""
    if "data" not in _JUMP_CACHE:
        try:
            data = json.dumps(jump_index(), separators=(",", ":"), ensure_ascii=False).encode()
        except Exception:                    # noqa: BLE001  no index: the box finds sidebar pages and titles, as before
            data = b""
        _JUMP_CACHE.update(data=data, hash=hashlib.sha256(data).hexdigest()[:12] if data else "")
    return _JUMP_CACHE["data"], _JUMP_CACHE["hash"]


def jump_fields_bytes():
    """1.2.10 (X4-1): (jump_fields as JSON bytes, its 12-hex hash), made once: a second small file, read after the index,
    which names its hash ("x"). The index stays under its own limit"""
    if "fields" not in _JUMP_CACHE:
        try:
            data = json.dumps(jump_fields(), separators=(",", ":"), ensure_ascii=False).encode()
        except Exception:                    # noqa: BLE001  no names: the box finds pages and cards, as before
            data = b""
        _JUMP_CACHE.update(fields=data, fields_hash=hashlib.sha256(data).hexdigest()[:12] if data else "")
    return _JUMP_CACHE["fields"], _JUMP_CACHE["fields_hash"]


# 1.1.0 (decision 7): where the theme switch goes; _send fills it for the request (page_prefs_html: the theme this
# browser sees and the page to come back to)
THEME_SLOT = "<span class=thm-slot hidden></span>"
HEADER_LINKS = ("<div class=hl>" + THEME_SLOT + "<a href='/help' title='Help' aria-label='Help'></a>"
                f"<a href='{SETTINGS_LANDING_HREF}' title='Settings' aria-label='Settings'>"
                "</a></div>")
PAGE_TOOLS = {
    # (To fix is in the sidebar: no second link here, 5.20)
    "Status": (("/activity?kind=overnight", "Last night", "activity"),),
    "To fix": (("/queue", "Queue", "queue"), ("/activity", "Activity log", "activity")),
    "Queue": (("/fix", "To fix", "fix"), ("/settings?tab=rules&open=queue_clean#int-queue_clean", "Rules",
                                           "settings"), ("/system/logs?job=queue-clean", "Logs", "logs")),
    "Changes": (("/what-if", "What if", "what-if"), ("/activity", "Activity log", "activity")),
    "Undo an apply": (("/undo", "All undos", "activity"),),
    # core-19: the Undo an apply page (/backups) said as what it is, so it reads as another page
    "Undo": (("/backups", "Radarr/Sonarr backups", "changes"), ("/activity", "Activity log", "activity")),
    "What if": (("/changes", "Changes", "changes"),),
    "Other guides": (("/changes", "Changes", "changes"),),
    "Templates": (("/profiles", "Profiles", "profiles"), ("/changes", "Changes", "changes")),
    "Upgrades": (("/fix?area=loops", "To fix", "fix"), ("/trends", "Trends", "trends")),
    "Search": ((schedule_url("sweep"), "Schedule", "clock"), ("/system/logs?job=sweep", "Log", "logs")),
    "Why not": ((schedule_url("sweep"), "Schedule", "clock"),),
    "Apps": (("/settings?tab=libraries#find", "Add a library", "g-library"), ("/settings?tab=keys", "Keys", "key")),
    "Tasks": (("/settings?tab=schedule", "Schedule", "clock"),),
    "Logs": (("/system/tasks", "Tasks", "tasks"),),
    "Activity log": (("/changes", "Changes", "changes"),),
    "Plex": (("/leaving-soon", "Leaving Soon", "leaving-soon"),),
    "Leaving Soon": (("/media", "Media servers", "media"),
                     ("/settings?tab=rules&open=leaving_soon#int-leaving_soon", "Rules", "settings")),
    "Jellyfin / Emby": (("/leaving-soon", "Leaving Soon", "leaving-soon"),),
    "Indexers": (("/upgrades", "Upgrades", "upgrades"), ("/fix?area=lqcand", "Fakes on To fix", "fix")),
    "Mismatches": (("/explain", "Explain a release", "explain"), ("/naming", "Naming fix", "mismatches")),
    "Naming fix": (("/mismatches", "Mis-scored files", "mismatches"),),
    "Profiles": (("/changes", "Changes", "changes"), ("/ladder", "Ladder", "tiers")),
    "Lidarr": (("/apps", "Apps", "fleet"), ("/system/logs?job=lidarr-report", "Logs", "logs")),
    "Styles": (("/ladder", "Ladder", "tiers"), ("/changes", "Changes", "changes")),
    "Storage": (("/fix?tab=storage", "To fix", "fix"), ("/system/logs?job=storage-audit", "Logs", "logs")),
}
# each page's toolbar actions, left of its links: ("job", name, label, icon) queues that page's read-only job (only a
# job in RUN_NOW, through /jobs/run, once per TOOLBAR_REFRESH_EVERY); ("post", path, label, icon, when) posts to an
# existing endpoint, when None (always), "sweep" (only while the upgrade search runs) or "staged" (only when something
# is staged). Apply and deletes never sit here: they stay on their page, behind its confirm page.
# an intro key ending in NO_ACTIONS_SUFFIX ("Jellyfin / Emby: not connected") is looked up whole, so it has no actions
# (its About box comes from the part before the colon): a server not connected gets no Check again, which would run
# the other server's check. A lookup here must never strip the suffix.
NO_ACTIONS_SUFFIX = ": not connected"
PAGE_ACTIONS = {
    "Status": (("job", "verify", "Check config", "verify"), ("job", "drift", "Check for edits in Radarr or Sonarr", "drift")),
    # Changes: no Run plan up here: step 2 of the page has the one Run plan button
    "Apps": (("job", "fleet", "Check again", "refresh"),),
    "Plex": (("job", "plex-check", "Check again", "refresh"),),
    "Jellyfin / Emby": (("job", "media-check", "Check again", "refresh"),),
    "Upgrades": (("job", "upgrade-report", "Check again", "refresh"),),
    "Indexers": (("job", "scorecard", "Check again", "refresh"),),
    "Mismatches": (("job", "audit", "Check again", "refresh"),),
    "Search": (("job", "search-report", "Check again", "refresh"),),
    "Profiles": (("job", "fleet", "Check again", "refresh"),),
    "Lidarr": (("job", "lidarr-report", "Check again", "refresh"),),
    "Templates": (("job", "profile-templates", "Check again", "refresh"),),
    "Storage": (("job", "storage-audit", "Check again", "refresh"),),
}
PAGE_PATH = {"Status": "/", "Changes": "/changes", "Apps": "/apps", "Plex": "/media",
             "Jellyfin / Emby": "/media",
             "Upgrades": "/upgrades",
             "Indexers": "/indexers", "Mismatches": "/mismatches", "Search": "/search", "Profiles": "/profiles",
             "Templates": "/templates", "Storage": "/storage", "Lidarr": "/profiles/lidarr"}
TOOLBAR_JOBS = frozenset(a[1] for acts in PAGE_ACTIONS.values() for a in acts if a[0] == "job")
TOOLBAR_POSTS = frozenset(a[1] for acts in PAGE_ACTIONS.values() for a in acts if a[0] == "post")
# Discard is not here: it throws every staged change away, so it stays on Changes behind its confirm page
if not TOOLBAR_JOBS <= set(RUN_NOW) or not TOOLBAR_POSTS <= {"/api/stop-sweep", "/changes/plan"}:
    raise SystemExit("a toolbar button may only queue a RUN_NOW job or post to an existing endpoint that only reads")


# a toolbar label's words from here on show only above the phone line (M10)
TOOLBAR_PHONE_CUT = " in Radarr or Sonarr"


def toolbar_actions(title, back=None):
    """the toolbar's POST buttons for one page (PAGE_ACTIONS), icon over a word like its links"""
    acts = PAGE_ACTIONS.get(title)
    if not acts:
        return ""
    try:
        st = TOOLBAR_STATE_FN() or {}
    except Exception:
        st = {}
    out = []
    for a in acts:
        kind, target, label, ic = a[:4]
        when = a[4] if len(a) > 4 else None
        if when == "sweep" and not st.get("sweep_running") or when == "staged" and not st.get("staged"):
            continue
        if kind == "job":
            if target not in RUN_NOW or target in (st.get("jobs_off") or ()):
                continue
            if job_missing_app(target, st.get("configured")):
                continue                     # its app isn't connected: a Check again would check nothing
            action, fields = "/jobs/run", {"job": target, "back": back or PAGE_PATH.get(title, "/"), "via": "toolbar"}
            hint = (f"Run {job_label(target)[0]} now: it only reads (at most once per "
                    f"{TOOLBAR_REFRESH_EVERY // 60} minutes)")
        else:
            action, fields = target, {}
            hint = {"/api/stop-sweep": "Stop the upgrade search after its current batch",
                    "/changes/plan": "Run the plan (only reads Radarr and Sonarr)"}.get(target, label)
        hidden = "".join(f"<input type=hidden name='{_e(k)}' value='{_e(v)}'>" for k, v in fields.items())
        # the screen reader hears what it runs too (its visible words first, WCAG 2.5.3): "Check again: run the
        # Apps check now"
        aria = f"{label}: run the {job_label(target)[0]} now" if kind == "job" else label
        # a long label keeps its tail on a wide screen only (M10): "Check for edits" on a phone, the full words in
        # its hover text and its accessible name
        head_, sep_, tail_ = label.partition(TOOLBAR_PHONE_CUT)
        # one flex item (the button stacks its children): the words, their tail inside them
        words = f"<span>{_e(head_)}<span class=tbl>{_e(sep_ + tail_)}</span></span>" if sep_ else _e(label)
        out.append(f"<form class='inline tba' method=post action='{_e(action)}'>{hidden}<button "
                   f"style='--ic:url(/ui/{_e(ic)}.svg)' title='{_e(hint)}' aria-label='{_e(aria)}'>{words}"
                   "</button></form>")
    return "".join(out)


# a toolbar link whose word needs a plain phrase (on hover)
TOOLBAR_LINK_HINTS = {"Last night": "What ran and changed between 8 pm and 8 am"}


def toolbar_links(title, extra="", back=None, acts_title=None, drop=()):
    """the toolbar's right-hand side: the page's actions, then its links. extra: a page's own buttons (the /title
    page's safe commands), placed first. back: where a Refresh comes back to when it isn't the page's own path (a
    Media servers tab). drop: links of PAGE_TOOLS the page leaves out this time (one that would land on an empty
    list)"""
    # a link the page's own tab row already shows (Upgrades' Search and Why not) isn't repeated up here
    tabbed = hub_paths(title)
    tools = tuple(x for x in PAGE_TOOLS.get(title) or () if x[0].split("#", 1)[0] not in tabbed and x[0] not in drop)
    acts = extra + toolbar_actions(acts_title or title, back)
    if not tools and not acts:
        return ""
    links = "".join(f"<a href='{_e(u)}' style='--ic:url(/ui/{_e(ic)}.svg)'"
                    + (f" title='{_e(TOOLBAR_LINK_HINTS[t])}'" if t in TOOLBAR_LINK_HINTS else "") + f">{_e(t)}</a>"
                    for u, t, ic in tools or ())
    return "<div class=tb>" + acts + ("<i></i>" if acts and links else "") + links + "</div>"


THEME_COLOR = {"dark": "<meta name=theme-color content='#0a0e13'>",
               "light": "<meta name=theme-color content='#10171f'>",
               "auto": "<meta name=theme-color media='(prefers-color-scheme: dark)' content='#0a0e13'>"
                       "<meta name=theme-color media='(prefers-color-scheme: light)' content='#10171f'>"}


# a heading that starts with a codec name keeps its small x: th::first-letter would print "X265"; an inline-block
# span has no first letter for it to reach
_TH_CODEC_RX = re.compile(r"(<th\b[^>]*>(?:<a\b[^>]*>)?)(x26[45])(?![\w])")
# review5-crowding: a config key in <code> ("exclude_played_within_days", "jobs.search_unmet_cutoff.min_days…") breaks
# after its underscores and dots, never mid-word (Settings → Rules' Leaving Soon table broke "…within_day / s")
_CODE_KEY_RX = re.compile(r"<code>([A-Za-z][A-Za-z0-9-]*(?:[._][A-Za-z0-9-]+)+)</code>")


def code_key_wbr(body):
    """every <code>config.key_name</code> in body with a break chance after each underscore and dot (a key has an
    underscore: a file name such as overlay.json stays as it is)"""
    return _CODE_KEY_RX.sub(lambda m: "<code>" + re.sub(r"([._])", r"\1<wbr>", m.group(1)) + "</code>"
                            if len(m.group(1)) >= 12 and "_" in m.group(1) else m.group(0), body)


FOLD_SECTION_ROWS = 12     # a section whose tables hold more rows than this gets a heading that folds it
# a plain section that starts with its heading: no attributes, or only an id and one of the color classes
_SECTION_RX = re.compile(r"<section((?: id=[\w-]+| class=(?:warn|ok|bad))*)><h2>(.*?)</h2>(.*?)</section>", re.S)
_FORM_FIELD_RX = re.compile(r"<select|<textarea|<input(?![^>]*type=(?:hidden|checkbox|submit))", re.I)


def auto_fold(body):
    """every long list on a page folds the same way: a plain <table> whose first row is headers and that has more than
    FOLD_ROWS + 10 rows shows its first FOLD_ROWS (fold_rows), and a plain section holding more than FOLD_SECTION_ROWS
    table rows gets a heading that folds it (fold_section's look, open). Left alone: a page with a pager (its list is cut into
    pages already), a confirm page (the owner reads every row before pressing), a table that is a form to fill in
    (select, text), a table already folded or holding a table, and one marked <!--nofold--> by its renderer."""
    if "class=pager" in body or "class='dlg " in body:
        return body
    n = [0]

    def one(m):
        inner = m.group(1)
        if "<!--nofold-->" in inner or "<tbody" in inner or "<table" in inner or _FORM_FIELD_RX.search(inner):
            return m.group(0)
        rows = _TR_RX.findall(inner)
        if len(rows) <= FOLD_ROWS + 11 or "<th" not in rows[0][1] or "<td" in rows[0][1]:
            return m.group(0)
        trs = [mr.group(0) for mr in _TR_RX.finditer(inner)]
        n[0] += 1
        cols = _COLGROUP_RX.match(inner)
        return fold_rows(f"auto-{n[0]}-{len(trs)}", (cols.group(0) if cols else "") + trs[0], trs[1:], slack=10)
    body = _TABLE_RX.sub(one, body)

    def sec(m):
        attrs, title, inner = m.group(1), m.group(2), m.group(3)
        if "<section" in inner or (inner.count("<tr") <= FOLD_SECTION_ROWS and "class=moret" not in inner):
            return m.group(0)
        cls = re.search(r"\bclass=(\w+)", attrs)
        ida = re.search(r"\bid=([\w-]+)", attrs)
        return (f"<section class='fold{' ' + cls.group(1) if cls else ''}'{f' id={ida.group(1)}' if ida else ''}>"
                f"<details open><summary><h2>{title}</h2></summary>{inner}</details></section>")
    # a section with a long table: its heading folds it
    return _SECTION_RX.sub(sec, body)


# a page's heading and browser tab when they differ from the title it is filed under (the title keys PAGE_INTRO,
# PAGE_TOOLS and the hub tabs): each the same words as its sidebar link or tab
PAGE_H1 = {"Changes": "Changes to apply", "Undo": "All undos", "Mismatches": "Mis-scored files",
           "Search": "Upgrade search", "Tasks": "Tasks and logs", "Plex": "Media servers",
           "Jellyfin / Emby": "Media servers", "Why not": "Upgrade search"}


def page(title, body, refresh=False, h1=None, current=None, tools="", doc_title=None, find_q="", bare=False,
         intro=None, drop_tools=(), script=True):
    """every HTML page's frame. refresh: True (60 s) or seconds. h1: the heading when it isn't the title. doc_title:
    the browser tab's title when it isn't the title (Settings' tabs: "Schedule · Settings"). find_q: what the
    header's Find box keeps (the Find page's own search). intro: the About box and toolbar actions of a subtab whose
    own words differ from its page's (Templates → Custom formats). drop_tools: toolbar links (PAGE_TOOLS) left out
    this time because they would land on an empty list. script: False for a page that must load no script (a secret
    shown once); page_script leaves it off a confirm, the login and any page NO_SCRIPT_RX matches on its own"""
    # one rule for every tabbed page (1.1.2, R05-26): the heading names the tab you are on, its words the tab's own,
    # with the hub before it as a small crumb ("Ranks › Organize"); the browser tab says the same ("Organize ·
    # Ranks"). A hub's own page, whose tab has the hub's name, is headed by that name alone. Settings' tabs too
    hub = None if h1 else hub_of(title, current)
    crumb = ""
    if hub:
        tab_label = hub[3]
        if tab_label != hub[0]:
            crumb = hub[0]
        doc_title = doc_title or (f"{tab_label} · {hub[0]}" if crumb else tab_label)
        h1 = tab_label
    elif not h1 and title == "Settings" and str(doc_title or "").endswith(" · Settings"):
        crumb, h1 = "Settings", str(doc_title)[:-len(" · Settings")]
    doc_title = doc_title or PAGE_H1.get(title)
    h1 = h1 or PAGE_H1.get(title)
    h1_html = (f"<span class=hubc>{_e(crumb)}<span class=crsep aria-hidden=true> › </span>"
               f"<span class=sr>: </span></span>" if crumb else "") + _e(h1 or title)
    body = code_key_wbr(stick_scrollers(_TH_CODEC_RX.sub(r"\1<span class=nc>\2</span>", cardify(auto_fold(body)))))
    sidx = "" if bare else auto_section_index(title, body)
    if sidx:                            # 1.0.8 (B2): the pill row goes right above the page's first card
        at_ = body.find("<section")
        body = body[:at_] + sidx + body[at_:] if at_ >= 0 else sidx + body
    if not refresh and REFRESH_MARK in body:
        refresh = 15                    # an empty state or note whose job is running or queued (job_busy_line)
    if not refresh:
        # a toolbar Refresh lands back here while its job runs: reload until the new report is in
        for a in PAGE_ACTIONS.get(title) or ():
            try:
                j = JOB_INFO_FN(a[1]) if a[0] == "job" else None
            except Exception:
                j = None
            if j and (j.get("running") or j.get("queued")):
                refresh = 15
                break
    every = 60 if refresh is True else int(refresh or 0)
    tbar = "" if bare else toolbar_links(title, tools, current if current in MEDIA_TAB_BACKS else None, intro,
                                         drop_tools)
    try:
        theme = THEME_FN()
    except Exception:
        theme = "dark"
    theme = theme if theme in UI_THEMES else "dark"
    ps = page_script(title, body, bare, script)
    # 1.1.0 (PR 6): a page that loads the script reloads only with script off (<noscript>); with script on, the script
    # watches pulse and says "Updated" instead, and live-every tells it the page wanted reloading (its fallback when
    # pulse can't be read). A page without the script keeps its plain refresh, exactly as before
    meta = f"<meta http-equiv=refresh content={every}>" if every else ""
    if meta and ps:
        meta = f"<noscript>{meta}</noscript><meta name=live-every content={every}>"
    # a confirm (render_confirm) has a plain head: no hub tab strip, whichever page it was opened from
    return (f"<!doctype html><html lang=en data-theme={theme}><head><meta charset=utf-8><meta name=viewport content='width=device-width,"
            f"initial-scale=1'>{meta}"
            f"<link rel=icon type='image/svg+xml' href='/favicon.svg'>"
            f"<link rel=icon type='image/png' sizes=256x256 href='/icon.png'>"
            f"<link rel=apple-touch-icon href='/apple-touch-icon.png'>"
            f"{THEME_COLOR.get(theme, THEME_COLOR['dark'])}<title>{_e(doc_title or title)} · "
            f"Optimizearr</title><link rel=stylesheet href='{css_href()}'>{ps}</head>"
            f"{BARE_BODY.format(safe_mode_html() + body) if bare else ''}" + ("" if bare else
            f"<body><a class=skip href='#main'>Skip to the page</a>"
            f"{nav_html(current)}<header class=top>"
            f"<form class=find method=get action='/find' role=search{jump_data_attr()}><input type=search "
            f"name=q maxlength=300{f' value={chr(39)}{_e(find_q)}{chr(39)}' if find_q else ''} placeholder='{FIND_BOX_WORDS}' "
            f"aria-label='{FIND_BOX_LABEL}'></form>{HEADER_LINKS}</header>"
            f"<main id=main tabindex=-1{page_current_attr(current)}><div class=toolbar><h1>{h1_html}</h1>{intro_html(intro or title)}"
            f"{tbar}</div>"
            f"<div class=content>{safe_mode_html()}{flash_closable(page_flash_html(body))}"
            f"{'' if title == 'Confirm' else hub_tabs(title, current)}"
            f"{'' if bare else nopass_html(tbar + body)}{flash_closable(body)}</div></main>"
            f"<footer>{footer_changes_html()} "
            f"{_e(access_note())}<span class=ver>Optimizearr {_e(arrtool.VERSION)} · "
            f"<a href='/system/about'>About</a></span></footer></body></html>"))


# 1.0.7: the page's own display choices, read from a cookie (no JavaScript): Full width for wide tables. Set by the
# form on Settings → General (WIDTH_POST); the server reads the cookie on each page
WIDE_COOKIE = "oa_wide"
WIDTH_POST = "/ui/width"
_WIDE_RX = re.compile(r"(?:^|;)\s*" + WIDE_COOKIE + r"=1\s*(?:;|$)")
PAGE_PREFS = threading.local()


def cookie_wide(cookie):
    return bool(_WIDE_RX.search(str(cookie or "")))


# 1.1.0 (decision 7): the theme for this browser only, from the header's switch (THEME_POST). A cookie, like Full
# width: it never touches the config, and Settings → General's theme stays the one for every browser without it
THEME_COOKIE = "oa_theme"
THEME_POST = "/ui/theme"
_THEME_COOKIE_RX = re.compile(r"(?:^|;)\s*" + THEME_COOKIE + r"=(dark|light|auto)\s*(?:;|$)")
_HTML_THEME_RX = re.compile(r"<html lang=en data-theme=(dark|light|auto)>")
# what the switch may be set to: one of the three themes, or "settings" (the owner's answer of 2026-12-18): clear the
# cookie, so this browser follows Settings → General's theme again
THEME_SETTINGS = "settings"
THEME_CHOICES = UI_THEMES + (THEME_SETTINGS,)
# the switch goes round: dark → light → follow the browser → Settings' theme → dark
THEME_NEXT = {"dark": "light", "light": "auto", "auto": THEME_SETTINGS, THEME_SETTINGS: "dark"}
THEME_NOW_WORDS = {"dark": "dark", "light": "light", "auto": "follows your browser", THEME_SETTINGS: "Settings' theme"}
THEME_TO_WORDS = {"dark": "dark", "light": "light", "auto": "follow your browser", THEME_SETTINGS: "Settings' theme"}
# B8 (1.1.0 review): the short words beside the switch's icon on a wide screen (CSS hides them on a phone). Review 2
# (9): they name a theme ("Theme: Dark"), never a bare "Settings" two icons from the Settings gear
THEME_SHORT = {"dark": "Theme: Dark", "light": "Theme: Light", "auto": "Theme: Auto", THEME_SETTINGS: "Theme: from Settings"}
_THEME_BACK_DROP = frozenset({"msg", "error", "note"})     # a result shown once is not shown again after a switch
# a query value the switch never carries back: a step up (..), a slash or backslash (a path inside a value, which no
# page's own link puts there), a control character. A page that refused such a value shows it nowhere, so its
# way back is its path alone
_THEME_BACK_BAD_RX = re.compile(r"\.\.|[/\\\x00-\x1f\x7f]")


def cookie_theme(cookie):
    """the theme this browser chose in the header (dark, light or auto), or None: no cookie or another value"""
    m = _THEME_COOKIE_RX.search(str(cookie or ""))
    return m.group(1) if m else None


def theme_cookie(want, https=False):
    """the theme cookie's Set-Cookie value for one of THEME_CHOICES (THEME_POST): "settings" clears it"""
    secure = "; Secure" if https else ""
    # HttpOnly like the width cookie: the server reads it on each page; script never needs to
    if want == THEME_SETTINGS:
        return f"{THEME_COOKIE}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0{secure}"
    return f"{THEME_COOKIE}={want}; Path=/; HttpOnly; SameSite=Strict; Max-Age=31536000{secure}"


def theme_back(path, query="", ok=True):
    """the page the theme switch comes back to: this page's own path and query (a result's msg/error/note left out),
    "/" for anything login_next wouldn't take. ok: the page was a 200; any other answer (a refusal, not found) comes
    back to Status, never to the address that was refused. A query with a value no page link carries
    (_THEME_BACK_BAD_RX: "..", a slash, a control character) is dropped whole: the path alone"""
    if not ok:
        return "/"
    pairs = urllib.parse.parse_qsl(str(query or ""), keep_blank_values=True)
    if any(_THEME_BACK_BAD_RX.search(k) or _THEME_BACK_BAD_RX.search(v) for k, v in pairs):
        pairs = []
    q = urllib.parse.urlencode([(k, v) for k, v in pairs if k not in _THEME_BACK_DROP])
    return login_next(str(path or "/") + (f"?{q}" if q else "")) or "/"


def theme_next(now, settings_theme=None):
    """the state a press goes to from now: THEME_NEXT's order, skipping any step that would show the same theme as
    now (the owner's answer of 2026-12-18), so every press changes the page. settings_theme: what Settings' theme is
    (None: unknown, nothing skipped). "auto" is compared as itself: the server can't see the browser's own setting"""
    def shows(c):
        return settings_theme if c == THEME_SETTINGS else c
    now = now if now in THEME_NEXT else THEME_SETTINGS
    nxt = THEME_NEXT[now]
    for _ in range(len(THEME_NEXT) - 1):
        if settings_theme is None or shows(nxt) != shows(now):
            return nxt
        nxt = THEME_NEXT[nxt]
    return THEME_NEXT[now]


def theme_short(now, settings_theme=None):
    """the switch's short words for the state now (quick-theme.mjs themeShort): with no cookie, the theme Settings
    sets and where it comes from ("Theme: Dark (Settings)")"""
    if now == THEME_SETTINGS and settings_theme in UI_THEMES:
        return f"{THEME_SHORT[settings_theme]} (Settings)"
    return THEME_SHORT.get(now, THEME_SHORT[THEME_SETTINGS])


def theme_switch_html(now, back="/", settings_theme=None):
    """the header's theme switch: one form, one button, so it works with script off (a navigation that comes back to
    back). now: what this browser has chosen (dark, light, auto, or "settings": no cookie, Settings' theme). Its icon
    (CSS, from the button's data-now) shows that; pressing goes to the next one"""
    now = now if now in THEME_NEXT else THEME_SETTINGS
    nxt = theme_next(now, settings_theme)
    words = f"Theme: {THEME_NOW_WORDS[now]}. Switch to {THEME_TO_WORDS[nxt]} (this browser only)"
    return (f"<form class=thm method=post action='{THEME_POST}'><input type=hidden name=back "
            f"value='{_e(login_next(back) or '/')}'><button class=thm name=theme value={nxt} data-now={now} "
            + (f"data-settings={settings_theme} " if settings_theme in UI_THEMES else "")
            + f"title='{_e(words)}' aria-label='{_e(words)}'><span class=thw>{_e(theme_short(now, settings_theme))}</span></button></form>")


def theme_cookie_note(choice):
    """B10 (1.1.0 review): under Settings → General's Theme, when this browser has its own theme from the header's
    switch (its cookie), the lines that name it: that browser shows it whatever Theme says. "" without a cookie"""
    if choice not in UI_THEMES:
        return ""
    word = {"dark": "Dark", "light": "Light", "auto": "Auto (follow the browser)"}[choice]
    return (f"<span class='fhelp thmown'>This browser uses its own theme: <b>{word}</b>, from the switch in the "
            "header.<br>To use the theme set here, press that switch until it shows (Settings).</span>")


def page_prefs_html(body, cookie, report_only=False, back="/", until=""):
    """an HTML page's last touches from the request: Full width (the cookie), the theme this browser chose (its
    cookie over the config's), the header's theme switch (coming back to back), and Report only's banner at the top
    of the content while it is on (every page, a confirm too). until: the day its reminder is due (1.3.0)"""
    if cookie_wide(cookie):
        body = body.replace("<body>", "<body class=wide>", 1)
    m = _HTML_THEME_RX.search(body, 0, 200)
    theme = m.group(1) if m else "dark"
    want = cookie_theme(cookie)
    if m and want and want != theme:
        body = body.replace(m.group(0), f"<html lang=en data-theme={want}>", 1)
        body = body.replace(THEME_COLOR[theme], THEME_COLOR[want], 1)
    if THEME_SLOT in body:
        # the header's Full width first, then the theme switch: both on every page, script or not (A7)
        body = body.replace(THEME_SLOT, width_switch_html(cookie_wide(cookie), back)
                            + theme_switch_html(want or THEME_SETTINGS, back, theme if m else None), 1)
    if report_only and "id=report-only-on" not in body:
        body = body.replace("<div class=content>", "<div class=content>" + report_only_banner(until), 1)
    return body


def width_field(wide):
    """C20 (1.0.8): Settings → General's Page width, a field of the General card's form (its Save sets the cookie for
    this browser only; nothing goes into the config)"""
    return ("<label id=page-width>Page width <select name=width>"
            + "".join(f"<option value={k}{' selected' if (k == 'full') == bool(wide) else ''}>{w}</option>"
                      for k, w in (("normal", "Normal"), ("full", "Full width (wide tables)"))) + "</select>"
            + help_line("For this browser only (a cookie): Full width lets long tables use a big screen.")
            + "</label>")


def width_switch_html(wide, back="/"):
    """the header's Full width (1.1.0 review A7): one form, one button, on every page, so it is the same on a page
    that loads no script (About, a confirm's neighbors) and works with script off (a navigation that comes back to
    back). Pressed (aria-pressed=true) while this browser's page is wide; pressing asks for the other width. Page
    script sends the same form in place (quick-header.mjs). Hidden on a phone (CSS), where a page is one column"""
    want = "normal" if wide else "full"
    return (f"<form class=wdt method=post action='{WIDTH_POST}'><input type=hidden name=back "
            f"value='{_e(login_next(back) or '/')}'><button class=qk-width name=width value={want} "
            f"aria-pressed={'true' if wide else 'false'} title='Full width for wide tables (this browser only)'>"
            "Full width</button></form>")


def width_cookie(want, https=False):
    """the Full width cookie's Set-Cookie value for "normal" or "full" (WIDTH_POST and the General card's Save)"""
    secure = "; Secure" if https else ""
    # HttpOnly like the session cookie: the page script never reads it (it POSTs WIDTH_POST and widens or narrows
    # the page itself), so nothing on the page needs to (N3)
    return (f"{WIDE_COOKIE}=1; Path=/; HttpOnly; SameSite=Strict; Max-Age=31536000{secure}" if want == "full" else
            f"{WIDE_COOKIE}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0{secure}")


def width_form(wide):
    """Settings → General: Full width (a cookie for this browser only)"""
    return ("<section id=page-width-card><h2>Page width</h2><form method=post action='" + WIDTH_POST
            + "' id=page-width><input type=hidden name=back value='/settings?tab=general'><label>Page width "
            "<select name=width>"
            + "".join(f"<option value={k}{' selected' if (k == 'full') == bool(wide) else ''}>{w}</option>"
                      for k, w in (("normal", "Normal"), ("full", "Full width (wide tables)"))) + "</select>"
            + help_line("For this browser only (a cookie): Full width lets long tables use a big screen.")
            + "</label><div class=saverow><button>Set</button></div></form></section>")


# the Unraid template's folder for /config (unraid/optimizearr.xml) and the Compose example's (docs/install.md)
UNRAID_CONFIG_DIR = "/mnt/user/appdata/optimizearr"
COMPOSE_CONFIG_DIR = "./optimizearr-config"
VIEWER_LOST_WORDS = "Viewer password lost? The owner sets a new one on Settings → Login."


def host_config_path(p, base=UNRAID_CONFIG_DIR):
    """a container path under /config said as the same file on the host (base: the folder mounted at /config), or
    None when p isn't under /config"""
    p = str(p or "")
    if p == "/config":
        return base
    if p.startswith("/config/"):
        return base.rstrip("/") + p[len("/config"):]
    return None


def setup_code_where(path):
    """where the one-time setup code is, said one way on the login page, Settings → Login, the wizard's first step
    and About: [Html] lines, Unraid first, then Compose. path: the code's file as the container sees it"""
    path = str(path or "")
    un, co = host_config_path(path), host_config_path(path, COMPOSE_CONFIG_DIR)
    out = [Html("On Unraid: <b>Docker → Optimizearr → Logs</b>"
                + (f", or the file <code>{_e(un)}</code>." if un else ".")),
           Html("With Docker Compose: <code>docker logs optimizearr</code>"
                + (f", or the file <code>{_e(co)}</code>." if co else "."))]
    if not un:
        out.append(Html("The file: " + (f"<code>{_e(path)}</code>." if path else
                                        f"<code>{SETUP_CODE_FILE}</code> in the state folder.")))
    return out


def setup_code_help(path):
    """PIC-30: "Where to find it:" and its answers under it, one point of a help list"""
    return Html("Setting it takes a new one-time setup code. Where to find it:<ul>"
                + "".join(f"<li>{x}</li>" for x in setup_code_where(path)) + "</ul>")


def token_lost_html():
    """the lost-login words when the login is OPTIMIZEARR_TOKEN (no "page" entry in secrets.json to delete), on
    /login and About"""
    return Html(f"<p>It's the {_e(TOKEN_ENV)} variable set on the container. To stop asking, remove the "
                f"variable and restart the container.</p><p class=mut>{_e(VIEWER_LOST_WORDS)}</p>")


def lost_password_html(path, secrets=None, viewer_line=True):
    """the steps for a lost page password (the owner's): the secrets.json beside the config, which entry to take out
    and how to keep the file valid, and where the new setup code appears. path: the setup code's file as the
    container sees it; secrets: secrets.json's (beside the config). viewer_line: also say a viewer asks the owner"""
    path = str(path or "")
    sec_c = str(secrets or "") or "/config/secrets.json"
    sec_u = host_config_path(sec_c)
    # a path outside /config (not the image's layout) isn't shown: this is on the login page too
    where = (f"<code>{_e(sec_u)}</code> on Unraid (<code>{_e(host_config_path(sec_c, COMPOSE_CONFIG_DIR))}</code> "
             "with Docker Compose)" if sec_u else "the <code>secrets.json</code> beside the config file")
    steps = ["Stop the container (Unraid: Docker → Optimizearr → Stop).",
             f"Open {where} in a text editor.",
             "Delete only the <code>\"page\"</code> entry: from <code>\"page\":</code> to its closing "
             "<code>}</code>. Keep the commas valid: every entry but the last ends with a comma, so if "
             "<code>\"page\"</code> was the last one, also delete the comma before it. Your saved keys stay. A file "
             "that isn't valid JSON locks the page and stops every saved key from working.",
             "Save the file and start the container.",
             # where the code is: a list inside this step, not a second list after the steps that reads as more steps
             "The page is locked until you choose a login again: open it, and enter the new setup code with a new "
             "password. The code is in the log and in the setup-code.txt file:"
             + help_list(setup_code_where(path if host_config_path(path) else ""))]
    out = "<ol class=help>" + "".join(f"<li>{x}</li>" for x in steps) + "</ol>"
    if viewer_line:
        out += f"<p class=mut>{_e(VIEWER_LOST_WORDS)}</p>"
    return Html(out)


_PAGE_CURRENT_RX = re.compile(r"/[A-Za-z0-9/_-]{0,60}\Z")
_MAIN_CURRENT_RX = re.compile(r"<main id=main tabindex=-1 data-current='(/[A-Za-z0-9/_-]{0,60})'>")


def page_current_attr(current):
    """the sidebar item a page marks, kept on <main> so the handler's nav_fill can mark it on a page
    answered to a POST (a confirm page's path is /act, not the page it came from); a plain path only"""
    c = str(current or "")
    return f" data-current='{c}'" if c and _PAGE_CURRENT_RX.match(c) else ""


def page_current(body):
    """the path page() kept in data-current, or None"""
    m = _MAIN_CURRENT_RX.search(body or "")
    return m.group(1) if m else None


# a page with no sidebar, Find or header links (the login): only its own content
BARE_BODY = "<body class=bare><main id=main tabindex=-1><div class=content>{}</div></main></body></html>"


# login ?next=: a path of this page's own and nothing else (no scheme, no host, no //, no backslash)
LOGIN_NEXT_RX = re.compile(r"/(?![/\\])[A-Za-z0-9._~!$&'()*+,;=:@%/?-]{0,500}\Z")


def login_next(v):
    """the page to go back to after logging in, or None: a same-origin path only (never /login or /logout)"""
    if not isinstance(v, str) or not LOGIN_NEXT_RX.match(v) or "//" in v.split("?")[0] or "\\" in v:
        return None
    p = v.split("?")[0]
    if p in ("/login", "/logout") or v.lower().startswith("/%2f") or "%5c" in v.lower():
        return None
    return v


_CSS_CACHE = {}
CSS_PATH_RX = re.compile(r"/ui/site\.([0-9a-f]{12})\.css\Z")


_CSS_FONT_RX = re.compile(r"(?<![\w-])((?:font-size|font|--fs-[a-z0-9]+):)([^;{}]*)")


def css_font_rem(css):
    """every font size written in px, as rem (13px -> .8125rem): the same at the browser's normal text size, and
    larger with a larger one. Done as the stylesheet is served, so its files keep plain px"""
    return _CSS_FONT_RX.sub(lambda m: m.group(1) + re.sub(
        r"(?<![\w.])(\d*\.?\d+)px", lambda x: f"{float(x.group(1)) / 16:g}rem".lstrip("0") if float(x.group(1)) else "0", m.group(2)), css)


def css_plain(css):
    """the stylesheet without its comments: they are for whoever reads the files, and nothing shows before the
    stylesheet is in. No comment sign stands in a string or an address there (tests/test_css_files.py)"""
    return re.sub(r"[ \t]*/\*.*?\*/[ \t]*\n?", "", css, flags=re.S)


def css_bytes():
    """(the stylesheet as bytes, its 12-hex hash): every page links /ui/site.<hash>.css, cached for a year (a new
    version is a new name). Built once: CSS is final when the module has loaded."""
    k = len(CSS)
    if _CSS_CACHE.get("len") != k:
        data = css_plain(css_font_rem(CSS)).encode()
        _CSS_CACHE.update(len=k, data=data, hash=hashlib.sha256(data).hexdigest()[:12])
    return _CSS_CACHE["data"], _CSS_CACHE["hash"]


def css_href():
    return f"/ui/site.{css_bytes()[1]}.css"


# ---- the page script (1.1.0): ES modules under ui/js, served as /ui/js/<12-hex>/<name>, cached for a year. The hash
# is over every file, so a module's relative imports ("./lib/net.mjs") stay in the same folder and a new release is a
# new folder (no import map, which would be an inline script). Only the files named here are served: a request's path
# is looked up in this list, never opened. A new module is added here (tests/test_page_script.py checks the list
# matches ui/js); a vendored one also goes in ui/js/vendor/MANIFEST.json (tools/vendor_js.py)
JS_DIR = os.path.join(HERE, "ui", "js")
JS_FILES = ("app.mjs", "lib/mark-js.mjs", "lib/dom.mjs", "lib/net.mjs", "lib/ui.mjs",
            # PR 5, quick wins: each module wires itself up when app.mjs imports it
            "lib/quick-table.mjs", "lib/quick-forms.mjs", "lib/quick-bulk.mjs", "lib/quick-menus.mjs",
            "lib/quick-header.mjs", "lib/quick-copy.mjs",
            # decision 7: the header's theme switch, in place (it is a plain form without script)
            "lib/quick-theme.mjs",
            # 1.1.0 PR 7 (fewer page loads): in-place buttons, the confirm dialog, slow buttons, live checks
            "lib/dialog-rules.mjs", "lib/dialog-toast.mjs", "lib/dialog-inplace.mjs", "lib/dialog-confirm.mjs",
            "lib/dialog-slow.mjs", "lib/dialog-checks.mjs",
            # PR 6, live updates: pulse, the sidebar and Tasks kept current, the log stream
            "lib/live-pulse.mjs", "lib/live-nav.mjs", "lib/live-tasks.mjs", "lib/live-log.mjs",
            "lib/live-wanted.mjs",
            # PR 8, power features (each starts on its own page's marks; power-calc is their pure arithmetic)
            "lib/power-calc.mjs", "lib/power-jump.mjs", "lib/power-keys.mjs",
            "lib/power-trends.mjs", "lib/power-whatif.mjs", "lib/power-virt.mjs",
            # 1.1.2 preview: the Ladder's drag, keys and in-place staging
            "lib/ladder-edit.mjs",
            "vendor/preact.mjs", "vendor/hooks.mjs", "vendor/htm.mjs")
JS_ENTRY = "app.mjs"
# a name is lower-case words joined by "-" (lib/quick-table.mjs), in at most one folder: no dot, no "..", no "//"
JS_PATH_RX = re.compile(r"/ui/js/([0-9a-f]{12})/([a-z]+(?:-[a-z]+)*(?:/[a-z]+(?:-[a-z]+)*)?\.mjs)\Z")
JS_TYPE = "text/javascript; charset=utf-8"
_JS_CACHE = {}


# the forms js_joined reads: import "./x.mjs"; import { a, b as c } from "./x.mjs"; and export before a function, a class
# or one const, each at the start of a line
_JS_IMPORT_RX = re.compile(r'^import\s+(?:\{([^{}]*)\}\s*from\s*)?"(\.{1,2}/[^"\n]+)";[ \t]*\n', re.M)
_JS_EXPORT_RX = re.compile(r"^export\s+(?=(?:(?:async\s+)?function\b\*?|const|class)\s+([A-Za-z_$][\w$]*))", re.M)


def js_plain(src):
    """a module of ours without the comments that stand on lines of their own. A module where a `template` runs over
    several lines is left as it is: a line in one may look like a comment"""
    code = re.sub(r"^[ \t]*//[^\n]*\n|^[ \t]*/\*(?:(?!\*/).)*\*/[ \t]*\n", "", src, flags=re.M | re.S)
    return src if any(ln.count("`") % 2 for ln in code.splitlines()) else code


def js_joined(files, entry):
    """1.3.0: the entry and every module it imports as one file, so a first visit asks once, not in three steps for 28
    files. Each module stands in a block of its own, in the order a browser would run them, and hands its exports on by
    name. None when a module uses a form this doesn't read, or two import each other: the entry is then served as it is"""
    out, exports = ["const $m = {};\n"], {}

    def add(name, above=()):
        if name in exports:
            return
        if name in above or name not in files:
            raise ValueError(name)
        src, heads = js_plain(files[name].decode()), []
        for names, path in _JS_IMPORT_RX.findall(src):
            of = posixpath.normpath(posixpath.join(posixpath.dirname(name), path))
            add(of, (*above, name))
            pairs = [p.split() for p in names.split(",") if p.strip()]
            if any(len(p) not in (1, 3) or len(p) == 3 and p[1] != "as" or p[0] not in exports[of] for p in pairs):
                raise ValueError(name)
            if pairs:
                heads.append(f"const {{ {', '.join(p[0] + (': ' + p[2] if len(p) == 3 else '') for p in pairs)} }}"
                             f" = $m[{json.dumps(of)}];\n")
        src = _JS_IMPORT_RX.sub("", src)
        exports[name] = _JS_EXPORT_RX.findall(src)
        src = _JS_EXPORT_RX.sub("", src)
        if re.search(r"^\s*(?:import|export)\b|\bimport\s*[(.]", src, re.M):
            raise ValueError(name)
        out.append(f"// {name}\n{{\n{''.join(heads)}{src.strip()}\n$m[{json.dumps(name)}] = {{ {', '.join(exports[name])} }};\n}}\n")
    try:
        add(entry)
    except (ValueError, KeyError):
        return None
    return "".join(out).encode()


def js_bundle():
    """{"files": {name: bytes}, "hash": 12-hex, "sri": the entry's integrity value}, read once; files {} unless every
    module in JS_FILES was read (a copy without ui/js, or missing one module, whose import would fail and leave no
    module running): pages then load no script and keep the script-free CSP and their plain refresh"""
    if "files" not in _JS_CACHE:
        files = {}
        for name in JS_FILES:
            try:
                with open(os.path.join(JS_DIR, *name.split("/")), "rb") as fh:
                    files[name] = fh.read()
            except OSError:
                pass
        if JS_ENTRY not in files or len(files) != len(JS_FILES):
            files = {}
        joined = js_joined(files, JS_ENTRY) if files else None
        if joined:
            files[JS_ENTRY] = joined
        h = hashlib.sha256()
        for name in sorted(files):
            h.update(name.encode() + b"\0" + hashlib.sha256(files[name]).digest())
        sri = ("sha384-" + base64.b64encode(hashlib.sha384(files[JS_ENTRY]).digest()).decode()) if files else ""
        _JS_CACHE.update(files=files, hash=h.hexdigest()[:12], sri=sri)
    return _JS_CACHE


def script_html():
    """the page script's one tag for a page's head ("" when there is no script to load). A module script is
    deferred: it runs after the page is parsed, and a page works the same before it runs or without it"""
    b = js_bundle()
    if not b["files"]:
        return ""
    return f"<script type=module src='/ui/js/{b['hash']}/{JS_ENTRY}' integrity='{b['sri']}'></script>"


# a page that carries one of these loads no script, whatever page it is: a confirm's confirmed=1 or danger tick box
# (understood), the setup code's box, any password or key box. Where the owner decides, types a secret or reads one,
# no code runs that could tick, submit, reword or read it (1.1.0 plan; 02-security 2.6)
# 1.1.0 (the owner's decision 6): and the support bundle's form (About), which sends back a .zip of the config
NO_SCRIPT_RX = re.compile(r"""\bname=['"]?(?:confirmed|understood|code)\b|\btype=['"]?password\b"""
                          r"""|\baction=['"]?/settings/bundle['"\s>]""")
# the page's address prefix (service.url_base) for script: page() writes it empty, Handler._send fills it in
URL_BASE_META = "<meta name=url-base content=''>"
LIVE_STATE_RX = re.compile(r"^[0-9a-f]{16}\Z")      # Service.pulse_state, as Handler._send puts it in a page
LIVE_RELOAD_META = "<meta name=live-reload content=1>"   # a GET's page: the script may reload it (Handler._send)


def page_script(title, body, bare=False, script=True):
    """the head's script part for a page: the url-base meta and the module tag, or "" for a page that loads none
    (script=False: a secret shown once; bare: the login; a confirm page; NO_SCRIPT_RX)"""
    if not script or bare or title == "Confirm" or NO_SCRIPT_RX.search(body):
        return ""
    tag = script_html()
    return URL_BASE_META + tag if tag else ""


_CMD_FLAGS = ("--config", "--overlay", "--data", "--rank-moves", "--secrets")


def short_cmd(cmd):
    """a pasted command as a person reads it: `arrtool plan` for `docker exec … sh -c 'python3 /app/arrtool.py
    --config … plan'`. None when it can't be shortened."""
    try:
        parts = shlex.split(str(cmd))
    except ValueError:
        return None
    if parts[:2] == ["docker", "exec"] and len(parts) > 3 and parts[-2] == "-c":
        try:
            parts = shlex.split(parts[-1])
        except ValueError:
            return None
    steps, cur = [], []
    for t in parts + ["&&"]:
        if t == "&&":
            if cur:
                steps.append(cur)
            cur = []
        else:
            cur.append(t)
    out = []
    for st in steps:
        i = next((k for k, t in enumerate(st) if t.endswith("arrtool.py")), None)
        if i is None:
            if st[0] == "cp" and len(st) == 3:
                # a copy into place: keep the end of the source and the whole destination, else it reads as a no-op
                # (`cp tiers.json tiers.json`)
                src = st[1].rstrip("/").split("/")
                out.append(f"cp {'…/' + '/'.join(src[-2:]) if len(src) > 3 else st[1]} {st[2]}")
                continue
            out.append(" ".join([st[0]] + [os.path.basename(t.rstrip("/")) or t if "/" in t else t for t in st[1:]]))
            continue
        rest, k = [], i + 1
        while k < len(st):
            if st[k] in _CMD_FLAGS:
                k += 2
                continue
            if st[k] in ("--confirm-deletes", "--confirm-demotions"):
                k += 1                  # said in a red line above the command, and in the exact line one click away
                continue
            rest.append(os.path.basename(st[k]) if st[k].startswith("/") else st[k])
            k += 1
        out.append(" ".join(["arrtool"] + rest))
    short = " && ".join(out)
    return short if short and short != cmd else None


def cmd_html(cmd):
    """a command as HTML: each argument a span that never breaks inside, so a long line wraps only between arguments"""
    return " ".join(f"<span class=arg>{_e(t)}</span>" for t in str(cmd).split(" ") if t)


# in running text: a --flag, a file name ending .json/.xml/.log, a dotted config key with an underscore
# (queue_clean.keep_in_client_indexers) or a key=value: each a <code> that never breaks inside
_PROSE_TOKEN_RX = re.compile(r"(?<![\w/.-])(--[a-z][\w-]*(?:=[^\s,;)]+)?|[\w-]+\.(?:json|xml|log)\b|"
                             r"[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+|[a-z][\w-]*=[\w.-]+)")


def _prose_tok(m):
    t = m.group(1)
    # a dotted word is a config key only with an underscore in it (queue_clean.apply), never "e.g" or "i.e"
    if "." in t and not t.startswith("--") and "=" not in t and not t.endswith((".json", ".xml", ".log")) \
            and "_" not in t:
        return t
    return f"<code class=tok>{t}</code>"


# the Settings places a sentence may name, each with its fixed address (longest first, so "Settings → General →
# Connection" wins over "Settings → General"): settings_links_html links them
SETTINGS_LINK_PLACES = (
    ("Settings → Rules → Leaving Soon", "/settings?tab=rules&open=leaving_soon#int-leaving_soon"),
    ("Settings → Rules → Queue cleaning rules", "/settings?tab=rules&open=queue_clean#int-queue_clean"),
    ("Settings → Libraries → Read only libraries", "/settings?tab=libraries#ro-exceptions"),
    ("Settings → General → Connection", "/settings?tab=general#connection"),
    ("Settings → General → Folders", "/settings?tab=general#folders"),
    ("Settings → Integrations", "/settings?tab=integrations"),
    ("Settings → Libraries", "/settings?tab=libraries"),
    ("Settings → Schedule", "/settings?tab=schedule"),
    ("Settings → Notifications", "/settings?tab=notifications"),
    ("Settings → General", "/settings?tab=general"),
    ("Settings → Rules", "/settings?tab=rules"),
    ("Settings → Login", "/settings?tab=login"),
    ("Settings → Keys", "/settings?tab=keys"),
)
_SETTINGS_LINK_RX = re.compile("|".join(re.escape(html.escape(k)) for k, _ in
                                        sorted(SETTINGS_LINK_PLACES, key=lambda x: -len(x[0]))))
_SETTINGS_LINK_HREF = {html.escape(k): _e(u) for k, u in SETTINGS_LINK_PLACES}


def settings_links_html(text):
    """a sentence of ours, escaped, with each Settings place it names ("Settings → Integrations") a link to that
    place, once each (the first time). Fixed addresses only. Not for a sentence that names an arr's own Settings
    ("in the arr: Settings → General → API Key"): that place isn't on this page"""
    return Html(settings_links_sub(_e(text)))


def settings_links_sub(h):
    """settings_links_html on HTML already escaped (h): each Settings place in its text a link, once each; a place
    inside a link already there is left alone"""
    seen = set()

    def link(m):
        k = m.group(0)
        if k in seen:
            return k
        seen.add(k)
        return f"<a href='{_SETTINGS_LINK_HREF[k]}'>{k}</a>"
    parts = re.split(r"(<a\b[^>]*>.*?</a>|<[^>]*>)", str(h), flags=re.S)
    return "".join(p if p.startswith("<") else _SETTINGS_LINK_RX.sub(link, p) for p in parts)


def prose_html(text):
    """running text, escaped, with its commands' flags, file names and config keys in <code class=tok> (no break
    inside one)"""
    t = _e(text)
    return _PROSE_TOKEN_RX.sub(_prose_tok, t)


# a To fix area whose advice ends in a command: the command, once, in a fold under the advice
FIX_AREA_CMD = {
    "language": ("mkvpropedit FILE --edit track:a1 --set flag-default=0 --edit track:a2 --set flag-default=1",
                 "a1 and a2 are the first and second audio tracks: check which is which with mkvmerge -i FILE "
                 "first, and make the one in the original language the default (flag-default=1). A wrong label "
                 "(English audio tagged chi): mkvpropedit FILE --edit track:a1 --set language=eng, then Rescan files."),
}

LANG_TAG_FIX = ("Play it: the audio is most likely right and only its label is wrong. Fix the label without "
                "re-encoding (Advanced, below: mkvpropedit … --set language=eng), then Rescan files. Or Hide it.")
# no audio track in a language you want: the only fix is another copy (Search now). {what}: movie, show or title
LANG_AUDIO_FIX = ("Press Search on the row: it looks for a copy with {want} audio. This file has no track in {want}. If the "
                  "{what} was made in this language, Hide it for good.")
# the language you want is in the file, behind another track: nothing to download, so no Search now. {who}: the
# wanted languages found ("English"); with none, LANG_ORIG_NOT_FIRST_FIX
LANG_NOT_FIRST_FIX = ("{how} Players then start with {who}: it is in the file already, just not first, so there is nothing to "
                      "download. Or pick it in the player's audio menu, or Hide it. Advanced (below): make it the first "
                      "track with MKVToolNix, no re-encode.")
# 1.0.6: where the preferred audio language is set, per media server (the ones the config sets up are named; with
# none, all three). {who}: the wanted language
LANG_SERVER_HOW = {
    "plex": "In Plex, set each user's preferred audio language to {who} (Settings → Account → Languages → "
            "Automatically select audio and subtitle tracks, then Preferred audio language).",
    "jellyfin": "In Jellyfin, set each user's audio language preference to {who} (the user's Settings → Playback → "
                "Audio language preference). Leave Play default audio track regardless of language off.",
    "emby": "In Emby, set each user's preferred audio language to {who} (the user's Settings → Playback → Preferred "
            "audio language). Leave Play default audio track regardless of language off.",
}
LANG_SERVER_HOW_ANY = ("Set {who} as the preferred audio language in your media server, for each user. Plex: Settings "
                       "→ Account → Languages. Jellyfin or Emby: the user's Settings → Playback.")
# the row's own button (relabel-replace): a new copy instead, for files with a legacy label
# the same for a "No track in English" row of legacy-labeled files: Search now can't replace them (their label scores
# them high), so the low score comes first
REPLABEL_REASON_WORDS = arrtool.REPLABEL_REASON_WORDS   # first-track / no-language / small, in words
LANG_RELABEL_MISSING_FIX = ("Press Let the upgrade search replace…: it gives this file a low score, so the upgrade search "
                            "finds a copy with {want}. It downloads new files. The plan must be applied first. A plain "
                            "search can't replace it: the file has no track in {want}, but its legacy import label "
                            "scores it very high. If the {what} was made in this language, it is fine as it is: Hide it "
                            "for good.")
# the sentence those lines end on while a plan or staged change waits; nothing waits once it is applied (1.1.1:
# drop_applied_first takes it out then)
APPLIED_FIRST = " The plan must be applied first."


def drop_applied_first(text, waiting):
    """the advice without "The plan must be applied first." when no plan or staged change waits (waiting falsy)"""
    return str(text) if waiting else str(text).replace(APPLIED_FIRST, "")


# Files far smaller than usual, a LEGACY265 file (relabel-replace --reason small)
SIZE_RELABEL_FIX = (" Its legacy import label scores it so high that nothing replaces it: Let the upgrade search "
                    "replace it… gives it a low score instead, so the upgrade search finds a better copy at its "
                    "normal pace. Nothing is deleted now. The plan must be applied first.")


def replabel_shown(vals):
    """the confirm page's hidden LIB:FILE:LABEL:REASON fields (its dry run's rows) -> the set, each checked with
    relabel-replace's own REPLABEL_FILE_RX; ValueError when there is none, too many, or one that doesn't match"""
    vals = [str(v) for v in vals or []]
    if not vals or len(vals) > REPLABEL_MAX or not all(arrtool.REPLABEL_FILE_RX.match(v) for v in vals):
        raise ValueError("this press didn't come from the confirm page's list: nothing was changed. Press the "
                         "button again for a fresh list.")
    return set(vals)


def realow_group_ok(g):
    """a stored release group relabel-real takes (arrtool.realow_group_ok's rule, without the tier data: the legacy
    labels and the low score itself are LEGACY_GROUPS)"""
    g = str(g or "").strip()
    return bool(arrtool.REALLOW_GROUP_RX.match(g)) and g.upper() not in LEGACY_GROUPS and g.upper() not in TOOL_LABELS


def realow_shown(vals):
    """the confirm page's hidden LIB:FILE:REASON:GROUP fields (its dry run's rows) -> the set, each checked with
    relabel-real's own REALLOW_FILE_RX; ValueError when there is none, too many, or one that doesn't match"""
    vals = [str(v) for v in vals or []]
    if not vals or len(vals) > REALLOW_MAX or not all(arrtool.REALLOW_FILE_RX.match(v) for v in vals):
        raise ValueError("this press didn't come from the confirm page's list: nothing was changed. Press the "
                         "button again for a fresh list.")
    return set(vals)


# the To fix rows' button for a real release group (Dubbed, Foreign-language with no subtitle): never a row's first
# action (Interactive Search / Bazarr's Search subtitles stay first: "after")
REALLOW_BUTTON = {"dubbed": ("Let the upgrade search replace the dub…", "Let the upgrade search replace these {k} dubs…"),
                  "subs": ("Let the upgrade search try another copy…",
                           "Let the upgrade search try other copies of these {k}…")}


def realow_gate(row_id, k):
    """a Dubbed or Foreign-language To fix row's Let the upgrade search replace… (REALLOW_POST, the row's id; k: its
    files with a real release group)"""
    one, many = REALLOW_BUTTON["subs" if str(row_id).startswith("subs:") else "dubbed"]
    return {"action": REALLOW_POST, "fields": {"id": row_id}, "cls": "", "after": True,
            "label": one if k == 1 else many.format(k=k)}


# 1.1.2 (74, the owner's call 2026-12-20): Audio language's "just not first" rows of real-group files in a Managed
# library: relabel-real's not-first reason. The button says what it gets you: a whole new copy, for the track order
LANG_REALOW_BUTTON = ("Let the upgrade search find a copy with {who} first…",
                      "Let the upgrade search find copies with {who} first for these {k}…")
LANG_REALOW_FIX = (" To get a copy with {who} first instead, Let the upgrade search find a copy with {who} first… gives "
                   "this copy a low score, so the upgrade search downloads a whole new copy at its normal pace. Nothing "
                   "in the scoring looks at the order of audio tracks, so the new copy may have {who} second too. "
                   "Nothing is deleted now. Off until you turn it on (Settings → Rules → Subtitle check).")


def realow_lang_gate(row_id, k, who):
    """an Audio language "just not first" To fix row's Let the upgrade search find a copy with English first…
    (REALLOW_POST, the row's id; k: its files with a real release group; who: the language you want in the file)"""
    one, many = LANG_REALOW_BUTTON
    who = str(who or "") or "your language"
    return {"action": REALLOW_POST, "fields": {"id": row_id}, "cls": "",
            "label": one.format(who=who) if k == 1 else many.format(who=who, k=k)}


def realow_on_row(it, rr, sub_files, more_fix):
    """a Dubbed or Foreign-language To fix row: which check listed it (N3), the real-group low score's button after the
    row's first action when its files allow it (with a sentence in the advice), else why there is none (N16: a library
    the page doesn't change; SUB_FILES_OLD: a report from before 1.0.8)"""
    if not isinstance(it, dict):
        return
    it["why"] = [SUB_CHECK_LINE] + _strs(it.get("why"))
    if sub_files is None:
        it["why"].append(SUB_FILES_OLD)
        return
    if not rr:
        return
    if rr.get("ok"):
        it["gate"] = realow_gate(it["id"], len(rr["files"]))
        it["fix"] = str(it.get("fix") or "") + more_fix + realow_more_words(rr.get("more"))
    elif rr.get("files") and not rr.get("lib_ok"):
        it["fix"] = str(it.get("fix") or "") + realow_no_button(rr.get("why"))


def realow_more_words(more):
    """" The next subtitle check will show N more files in this series. It lists ..." when the check listed
    SUB_FILES_MAX of a title's files and counted the rest (the button acts on the listed ones only); "" otherwise.
    Two sentences that start with a capital, so a To fix row's steps show them one a line (a wall otherwise)"""
    k = _int(more)
    if k <= 0:
        return ""
    return (f" The next subtitle check will show {k:,} more {'file' if k == 1 else 'files'} in this series. It "
            f"lists {arrtool.SUB_FILES_MAX} at a time, and the button covers those.")


def realow_no_button(why):
    """N16: what a Dubbed or Foreign-language row of a library the page doesn't change says in place of the button"""
    return f" No Let the upgrade search replace… button here: {str(why or 'this library is not changed here')}."


# N3: which check a Dubbed / Foreign-language row comes from, in one line
SUB_CHECK_LINE = ("Found by the subtitle check (sub-audit), with your subtitle languages (Settings → Rules → Subtitle "
                  "check).")
DUB_RELABEL_FIX = (" Or Let the upgrade search replace the dub… gives this copy a low score, so the upgrade search "
                   "finds a new one at its normal pace. It downloads new files. Nothing is deleted now. Off until "
                   "you turn it on (Settings → Rules → Subtitle check).")
SUB_RELABEL_FIX = (" If Bazarr finds nothing, the upgrade search can replace this copy. Let the upgrade search try "
                   "another copy… gives it a low score to do that. Nothing in the scoring looks for subtitles, so "
                   "the new copy may have none either. Off until you turn it on (Settings → Rules → Subtitle check).")


def size_row_ident(r):
    """a Files far smaller than usual row's own part of its To fix id: the file's id in the arr (two files of one name, in two
    folders, are two rows), or its name / title from a report without one"""
    fid = r.get("file_id") if isinstance(r, dict) else None
    if isinstance(fid, int) and not isinstance(fid, bool) and fid > 0:
        return str(fid)
    return str((r or {}).get("file") or _title(r or {}))


def replace_gate(row_id, k):
    """the To fix row's Let the upgrade search replace… (REPLABEL_POST, the row's id; k: its files)"""
    return {"action": REPLABEL_POST, "fields": {"id": row_id}, "cls": "",
            "label": "Let the upgrade search replace it…" if k == 1 else f"Let the upgrade search replace these {k}…"}


# 1.1.3 (G-05): every file of the row carries the low label already (an earlier Let the upgrade search replace…)
LANG_MARKED_FIX = "{waits} Marked for replacement: {it} got a low score from an earlier press."
DUB_COUNTED_THERE = ", so it is counted once, there."
LANG_MARKED_WAITS = "Nothing to do here: the upgrade search looks for a new copy at its normal pace."
# 1.1.3 (PROB-9): marked, and a guard of the upgrade search still holds it: that counts, with what lifts it
LANG_MARKED_HELD = "The upgrade search won't replace it yet: {why} {how}"
LANG_MARKED_ALLOW = "Press Allow an upgrade…, or replace the file yourself."
LANG_MARKED_CHECK = "No press here lifts that: open the title and check it, or replace the file yourself."
LANG_MARKED_SKIPPED = ("Nothing to do here: the upgrade search skips it for now, and looks for a new copy after that. Stop "
                       "skipping on its title page lets it look sooner.")
# 1.1.3 (TRUTH-3): the plan that held it is from before the update, when the low score itself counted as a drop
LANG_MARKED_NEXT = ("Nothing to do here: the next upgrade-search plan decides. The last one is from before the update and "
                    "held it for its lower score, which a low score from this press no longer does.")
# 1.1.3 (PAGE-2): held as part of a compact collection by a plan from before the press, which took it out of that group
LANG_MARKED_NEXT_PRESS = ("Nothing to do here: the next upgrade-search plan decides. The last one is from before this press and "
                          "held it as part of a compact collection, which it no longer is.")
LANG_MARKED_OFF = ("Turn the upgrade search on (Settings → Schedule): it is off, so nothing replaces this until it runs.")
# V5: the two "just not first" blocks of Audio language say how they differ. 1.1.3 (FIX-9): each starts with what to do
LANG_FIRST_LEGACY_LEAD = ("Change one player setting, or press Let the upgrade search replace… for new copies: these files' "
                          "legacy label scores them so high that no search replaces them. ")
LANG_FIRST_PLAIN_NOTE = " These files score normally: Open the title has its files and searches."
LANG_RELABEL_FIX = (" To get a new copy instead, Let the upgrade search replace… gives these files a low score, so the "
                    "upgrade search replaces them at its normal pace. It downloads new files. The plan must be applied "
                    "first.")


def lang_server_how(cfg, who):
    """the media server step of the "just not first" advice, for the servers the config sets up"""
    cfg = cfg if isinstance(cfg, dict) else {}
    have = [k for k in MEDIA_SERVERS if isinstance(cfg.get(k), dict)]
    if not have:
        return LANG_SERVER_HOW_ANY.format(who=who)
    parts = [LANG_SERVER_HOW[k].format(who=who) for k in have]
    return " ".join([parts[0]] + ["And " + x[:1].lower() + x[1:] for x in parts[1:]])


# the same when the track behind is the title's original language and no wanted one is in the file: a copy with a
# wanted language would need a search, so that isn't ruled out
LANG_ORIG_NOT_FIRST_FIX = ("Pick the original language in your player's audio menu: it is in the file, just not first. Or make "
                           "it the first track with MKVToolNix (Advanced, below: no re-encode, nothing to download). "
                           "Or Hide it.")
# language_problem()'s three sentences (arrtool), read back into their parts for the plain words
_LANG_FIRST_RX = re.compile(r"^(first|default) audio track is (\S+) \(([^)]*)\); "
                            r"(players start with it|which one plays first was not checked)\Z")
LANG_FIRST_UNCHECKED = ", which one plays first not checked"      # 1.1.3 (R-02): no one read the tracks' default flag
_LANG_MISSING_RX = re.compile(r"^audio is (?!tagged )(\S+); wanted (.+)\Z")
_LANG_NAME_OF = {}


def lang_name(code):
    """a language code as its name ("ita" -> "Italian", "en" -> "English"); "und" and the like -> "unknown"; a code
    no table knows stays as it is"""
    if not _LANG_NAME_OF:
        for nm, cs in arrtool.ISO639_2.items():
            for c in cs:
                _LANG_NAME_OF.setdefault(c, nm)
        for nm, c in arrtool.ISO639_1.items():
            _LANG_NAME_OF.setdefault(c, nm)
    c = str(code or "").strip().lower()
    if c in arrtool.UNKNOWN_LANG:
        return "unknown"
    return _LANG_NAME_OF.get(c) or _LANG_NAME_OF.get(c.split("-")[0]) or LANG_COLLECTIVE.get(c) or str(code).strip()


# 1.1.1: ISO 639-2 collective codes a file's tag may carry (usually a wrong tag: "cpe" for "eng"), in words
LANG_COLLECTIVE = {
    "cpe": "an English-based creole (likely a wrong tag)",
    "cpf": "a French-based creole (likely a wrong tag)",
    "cpp": "a Portuguese-based creole (likely a wrong tag)",
    "crp": "a creole or pidgin (likely a wrong tag)",
}


def lang_words(codes, limit=3):
    """audio or subtitle languages in words, each once with its count: "Russian ×6, Ukrainian, English". codes: a
    list or "rus/rus/ukr" (also comma-separated); past limit names: "+N more" """
    if isinstance(codes, str):
        codes = re.split(r"[/,]\s*", codes)
    names = collections.Counter()
    order = []
    for c in codes or []:
        if str(c or "").strip():
            n = lang_name(c)
            if n not in names:
                order.append(n)
            names[n] += 1
    if not order:
        return "none"
    lim = max(1, _int(limit) or 3)
    shown = [f"{n} ×{names[n]}" if names[n] > 1 else n for n in order[:lim]]
    return ", ".join(shown) + (f", +{len(order) - lim} more" if len(order) > lim else "")


def lang_problem_words(text, wanted=("English",)):
    """one language_problem() sentence -> (kind, plain words, who): kind "first" (a wanted or the original language
    is in the file, behind another track), "missing" (no track in one), "tag" (a wrong label) or "" (another
    sentence, kept as it is); who: the wanted languages the file has ("English"), else "" """
    t = str(text or "")
    if "probably a wrong tag" in t:
        return "tag", t, ""
    m = _LANG_FIRST_RX.match(t)
    if m:
        allc = [x for x in re.split(r"/", m.group(3)) if x]
        have = [lang_name(x) for x in allc]
        who = ", ".join(dict.fromkeys(w for w in wanted if w in have))
        which = "first" if m.group(1) == "first" else "default"
        return "first", (f"the {which} audio track is {lang_name(m.group(2))} (tracks: {lang_words(allc)})"
                         + (LANG_FIRST_UNCHECKED if "not checked" in m.group(4) else "")), who
    m = _LANG_MISSING_RX.match(t)
    if m:
        return "missing", f"audio is {lang_words(m.group(1))}: no {m.group(2)} track", ""
    return "", t, ""


# language_problem()'s sentences inside a longer text ("… Use Replace file… (audio is fre; wanted Japanese or
# English)"): the codes as names, the "; " gone (review5-crowding)
_LANG_IN_TEXT_RX = re.compile(r"\baudio is (?!tagged )([a-z]{2,3}(?:-[A-Za-z]{2,4})?(?:/[a-z]{2,3}(?:-[A-Za-z]{2,4})?)*)"
                              r"; wanted ([^()]+?)(?=\)|\Z)")
_LANG_FIRST_IN_TEXT_RX = re.compile(r"\b(first|default) audio track is ([a-z]{2,3}) \(([a-z/-]*)\); (players start with "
                                    r"it|which one plays first was not checked)")


def lang_text_words(text):
    """text with any language_problem() sentence in it in plain words: "audio is French: no Japanese or English track",
    "the first audio track is Italian (tracks: Italian, English): players start with it" """
    t = _LANG_IN_TEXT_RX.sub(lambda m: f"audio is {lang_words(m.group(1))}: no {m.group(2)} track", str(text or ""))
    return _LANG_FIRST_IN_TEXT_RX.sub(
        lambda m: (f"the {m.group(1)} audio track is {lang_name(m.group(2))} (tracks: "
                   f"{lang_words([x for x in m.group(3).split('/') if x])}): {m.group(4)}"), t)


def language_fix_groups(ic, wanted, libs, broken=None):
    """the import check's Audio language rows, grouped as To fix shows them: [(library, app, key, kind, grp,
    has_missing)], kind "missing", "first" or "tag", grp [(row, words, file id, who)] (a series is one row, not one per
    episode). broken (a list): each row's other problems go there as (library, row, problems, file id). One function,
    so To fix's rows and the Let the upgrade search replace… gate group the same files under the same row ids"""
    out = []
    ic = ic if isinstance(ic, dict) else {}
    for n, v in sorted((ic.get("instances") or {}).items() if isinstance(ic.get("instances"), dict) else []):
        if not isinstance(v, dict):
            continue
        app = ((libs or {}).get(n) or {}).get("app") or v.get("app")
        langs = collections.OrderedDict()   # (title, kind) -> its files: a series is one row, not one per episode
        for r in v.get("rows") or [] if isinstance(v.get("rows"), list) else []:
            if not isinstance(r, dict):
                continue
            probs = _strs(r.get("problems"))
            lang = [x for x in probs if LANG_RX.search(x)]
            other = [x for x in probs if x not in lang]
            fid = r.get("file_id") or r.get("file")
            if other and broken is not None:
                broken.append((n, r, other, fid))
            if lang:
                words = [lang_problem_words(x, wanted) for x in lang]
                kinds = {k for k, _, _ in words}
                kind = "tag" if "tag" in kinds else "first" if kinds == {"first"} else "missing"
                key = r.get("item_id") or r.get("title")
                key = key if isinstance(key, (int, str)) else str(key)    # a dict or list can't key a group
                who = next((w for _, _, w in words if w), "")
                langs.setdefault((key, kind), []).append((r, [w for _, w, _ in words], fid, who))
        for (key, kind), grp in langs.items():
            out.append((n, app, key, kind, grp, (key, "missing") in langs))
    return out


# 1.0.8 (N8): the rule for a To fix row id. An id is "area:library:ident", and ident is built from report facts only:
# the library, the arr's ids (title, file, season, download id), the finding's kind, a key the report itself keeps.
# Never from words this page writes (they get reworded), from how many rows were grouped under it, from a row's
# position, or from whether another row exists beside it. Hidden rows, "new to fix" alerts and the counts all key on
# it. When an id has to change form, the row carries its earlier id(s) in "was" and fix_items moves a Hide from the
# old id to the new one once (and a row seen under its old id is not new): see fix_row_carry.
LANG_IDENT_KIND = {"tag": "tag", "first": "first", "missing": "audio"}


def language_row_ident(key, kind, grp, has_missing):
    """the To fix id part of one Audio language row (_language_fix_row's): the title and the kind ("t:KEY:first"),
    however many files the row holds (1.0.8, N8). has_missing is no longer read (language_row_was keeps the forms it
    made)"""
    return f"t:{key}:{LANG_IDENT_KIND.get(kind, 'audio')}"


def language_row_was(key, kind, grp, has_missing):
    """the id parts the same Audio language row had before 1.0.8 (its Hide and "seen" carry over): the file id for a
    row of one file; "t:KEY:audio" for a "just not first" row with no "missing" row beside it"""
    was = []
    if len(grp) == 1 and grp[0][2] not in (None, ""):
        was.append(str(grp[0][2]))
    elif kind == "first" and not has_missing:
        was.append(f"t:{key}:audio")
    return [w for w in was if w != language_row_ident(key, kind, grp, has_missing)]


def fix_area_cmd(area, fix=None):
    c = FIX_AREA_CMD.get(area)
    if not c:
        return ""
    if area == "language" and fix is not None and "Advanced" not in str(fix):
        return ""                        # "No track in English": no MKVToolNix step for that group
    words = ("Advanced: the right track is in the file but isn't the default (MKVToolNix switches it without "
             "re-encoding)" if area == "language" else "Show the command")
    return (f"<details class=hcmd><summary>{words}</summary><code class=cmd>{cmd_html(c[0])}</code>"
            f"<p class=mut>{prose_html(c[1])}</p></details>")


def cmd_block(cmd, note=""):
    """a command for the owner to paste. A long one shows what it does (`arrtool plan`) and keeps the exact line one
    click away"""
    short = short_cmd(cmd) if len(str(cmd)) > 90 else None
    tail = f" <span class=mut>· {_e(note)}</span>" if note else ""
    # a word with a hyphen (queue-clean, --apply) never breaks inside: the line breaks only at a space
    sh = " ".join(f"<span class=nw>{_e(w)}</span>" if "-" in w else _e(w) for w in str(short or "").split(" "))
    return (f"<details class=cmd><summary><code>{sh}</code> · show the command to paste{tail}</summary>"
            f"<code class=cmd>{_e(cmd)}</code></details>" if short else
            f"<div><code class=cmd>{_e(cmd)}</code>{tail}</div>" if tail else f"<code class=cmd>{_e(cmd)}</code>")


def tone_n(n, text, cls):
    """<b class=cls>n text</b> when n isn't 0, plain <b> when it is: a "0 down" is not alarming"""
    return f"<b class={cls}>{_int(n)} {text}</b>" if _int(n) else f"<b>{_int(n)} {text}</b>"


def plural(n, word, many=None):
    """'1 warning', '3 warnings'; many for the odd plural"""
    n = _int(n)
    return f"{n:,} {word if n == 1 else (many or word + 's')}"          # 1.0.5: 56,230 files, not 56230


# a word between the number and the plural may start with a digit ("158 2160p file(s)"), live review 2026-12-21
_PLURAL_RX = re.compile(r"\b(\d[\d,]*) ((?:[A-Za-z0-9][\w-]* ){0,3}[A-Za-z][\w-]*?)\((e?s)\)")
_SHOUT_RX = re.compile(r"^(?:OK |WARN(?:ING)? |FAIL(?:ED)? )?([A-Z][A-Z0-9 /_-]*[A-Z0-9])(?:\s*\([^)]*\))?(?::\s*|\s*$)")
_SHOUT_STATE = re.compile(r"\b(PASSED|FAILED|OK|WARN|WARNING|HELD|SKIPPED|ERROR|DONE)\b")


def sentence(text):
    """first letter in capitals, the rest as it is ('x265' and 'qBittorrent' stay)"""
    t = str(text or "")
    return t[0].upper() + t[1:] if re.match(r"[a-z]{2,}\b", t) or re.match(r"[a-z] ", t) else t


def more_rows(total, cap, hint=""):
    """the note under a table that shows only its first cap rows ("" when all of them fit)"""
    try:
        total = int(total)
    except (TypeError, ValueError):
        return ""
    if total <= cap:
        return ""
    return f"<p class=mut>Showing the first {cap} of {total}." + (f" {_e(hint)}" if hint else "") + "</p>"


FOLD_ROWS = 20          # a long table shows this many rows, the rest behind "Show N more"


def fold_section(sid, title_html, body_html, count=None, open_=True, cls=""):
    """a page section whose heading folds it (a <details> whose <summary> is the heading; no JS). title_html: already
    escaped. count: shown after the title, as the plain headings show theirs. open_: False for a long, secondary
    section, which then shows only its heading and count until opened"""
    c = f" <span class=mut>({_int(count):,})</span>" if count is not None else ""
    ida = f" id='{_e(sid)}'" if sid else ""
    klass = "fold" + (f" {_e(cls)}" if cls else "")
    return (f"<section class='{klass}'{ida}><details{' open' if open_ else ''}><summary><h2>{title_html}{c}</h2>"
            f"</summary>{body_html}</details></section>")


SIDX_MORE_MIN = 2          # live review core-7 / system-4: "+N more" folds at least this many chips (never just one)


def section_index(items, label="On this page", more=()):
    """1.0.8 (B2, item 7): one row of pills that jumps to a page's sections, sticky under the toolbar on a wide screen
    (CSS only). items: (href, text, count, current, hot): count an int (a quiet pill at 0), a string (said as it is,
    e.g. "2 notes") or None (no count); current marks the section shown; hot colors the count (something to act on).
    more: pills of the same shape behind one "+N more" (a <details>, no script), after items: live review core-7 and
    system-4, a row of a dozen chips was two or three lines of the same list the page's folds say again. Fewer than
    SIDX_MORE_MIN of them are shown with the rest. The row ends in "Top ↑" (the "top" fragment is the document's top in
    every browser)"""
    def pill(href, text, count, current, hot):
        zero = isinstance(count, int) and not count
        c = (f" <b class=c>{count:,}</b>" if isinstance(count, int) else
             f" <span class=c>{_e(count)}</span>" if count else "")
        cls = "sp" + (" cur" if current else "") + (" z" if zero else "") + (" hot" if hot and not zero else "")
        return f"<a class='{cls}' href='{_e(href)}'{' aria-current=true' if current else ''}>{_e(text)}{c}</a>"
    items, more = list(items), list(more)
    if len(more) < SIDX_MORE_MIN or not items:
        items, more = items + more, []
    pills = [pill(*x) for x in items]
    if not pills:
        return ""
    fold = (f"<details class=spm><summary class=spms><span class=spmo>+{len(more)} more</span><span class=spmf>Fewer"
            "</span><span class=sr> sections</span></summary>" + "".join(pill(*x) for x in more) + "</details>") \
        if more else ""
    # a <div role=navigation>, not a <nav>: the sidebar's <nav> rules would pin it to the left edge
    return (f"<div class=sidx role=navigation aria-label='{_e(label)}'>" + "".join(pills) + fold
            + "<a class='sp top' href='#top'>Top ↑</a></div>")


# pages whose sections get the pill row on their own (page() reads their <section id=…><h2>): long pages with three
# or more sections (Help two: its glossary is the long one)
INDEX_PAGES = {"Help": 2, "Apps": 3, "Settings": 4}
_SIDX_SEC_RX = re.compile(r"<section\b[^>]*?\bid=['\"]?([\w-]+)['\"]?[^>]*>(?:<details[^>]*><summary>)?\s*<h2[^>]*>(.*?)"
                          r"</h2>", re.S)
_SIDX_COUNT_RX = re.compile(r"\s*\(([\d,]+)\)\s*\Z")
_SIDX_MUT_RX = re.compile(r"<span\s+class=['\"]?mut['\"]?>(.*?)</span>", re.S)


def auto_section_index(title, body):
    """the pill row page() puts above a long page's sections (INDEX_PAGES): each <section id=…> with an <h2>, its
    count when the heading ends in one ("Suggested ranks (4)"); "" for a shorter page or one with its own row"""
    least = INDEX_PAGES.get(title)
    if not least or "class=sidx" in body:
        return ""
    items = []
    for sid, h in _SIDX_SEC_RX.findall(body):
        text, n = sidx_label(h)
        if text and all(sid != x[0][1:] for x in items):
            items.append((f"#{sid}", text, n, False, False))
    return section_index(items) if len(items) >= least else ""


def sidx_label(h, most=40):
    """a section heading's HTML -> (the chip's words, its count or None). The heading's muted part ("Legacy labels
    <span class=mut>· 5 labels · placed on the Ladder</span>") is left off the chip; a number it starts with becomes
    the chip's badge when the heading has no "(N)"; a heading still longer than most is cut at a word, with "…" (R2
    S10-04: a cut at 40 letters read "Legacy labels · 5 labels · placed on the")"""
    mut = " ".join(html.unescape(re.sub(r"<[^>]+>", "", x)) for x in _SIDX_MUT_RX.findall(h))
    text = html.unescape(re.sub(r"<[^>]+>", "", _SIDX_MUT_RX.sub("", h))).strip()
    m = _SIDX_COUNT_RX.search(text)
    n = _int(m.group(1).replace(",", "")) if m else None
    text = _SIDX_COUNT_RX.sub("", text).strip().rstrip("·:—- ").strip()
    if n is None and mut:
        m = re.match(r"[\s·:—(-]*(\d[\d,]*)\b", mut)
        n = _int(m.group(1).replace(",", "")) if m else None
    if len(text) > most:
        cut = text[:most].rsplit(" ", 1)[0].rstrip(" ·,:;—-")
        text = (cut or text[:most]) + "…"
    return text, n


def fold_rows(key, head, rows, n=FOLD_ROWS, slack=5, what=""):
    """a table: head (its header row, or "") and rows (each a rendered <tr>), the rows past the first n behind a
    "Show N more" tick box (CSS only: the page has no JS). A row past n that a back link's #fragment points at shows
    the whole table (CSS :target), so a button on a folded row still comes back to it. Up to n + slack rows are all
    shown: folding two rows away saves nothing. key: anything that tells this table from the page's others. A
    browser without :has shows every row. A row may be several <tr> (a show's heading and its episodes): it folds as
    one, and what names what the fold counts ("Show 12 more titles")."""
    rows = [r for r in rows if r]
    # a head may start with the table's column widths: they go before the first tbody, the only place they count
    m = _COLGROUP_RX.match(head)
    cols, top = (m.group(0), head[m.end():]) if m else ("", head)
    if len(rows) <= n + slack:
        return "<table>" + head + "".join(rows) + "</table>"
    fid = "mo-" + hashlib.sha1(str(key).encode("utf-8", "replace")).hexdigest()[:10]
    return (f"<div class=foldt><input type=checkbox id={fid} class=moret>"
            f"<table>{cols}<tbody>{top}{''.join(rows[:n])}</tbody><tbody class=more>{''.join(rows[n:])}</tbody></table>"
            f"<label for={fid} class=morel><span class=mo>Show {len(rows) - n:,} more{(' ' + _e(what)) if what else ''}</span>"
            "<span class=le>Show fewer</span></label></div>")


def want_value(key, v):
    """a wanted setting's value in words: yes/no, not True/False; a delay in minutes"""
    if isinstance(v, bool):
        return "yes" if v else "no"
    if str(key).endswith("_delay") and isinstance(v, int):
        return f"{v} min"
    if isinstance(v, (list, tuple)):
        return ", ".join(str(x) for x in v)
    return str(v)


def plural_fix(text):
    """report text as the page shows it: '3 file(s)' -> '3 files', '1 search(es)' -> '1 search'"""
    def one(m):
        n = _int(m.group(1).replace(",", ""))
        return f"{m.group(1)} {m.group(2)}{'' if n == 1 else m.group(3)}"
    return _PLURAL_RX.sub(one, str(text or ""))


def _timed_out_words(m):
    """"audit ran past its 30-minute limit and was stopped" with the job's name, not its id"""
    job, n = m.group(1), m.group(2)
    label = job_label(job)[0] if job in JOB_BLURB else job
    # the limit is the job's Time limit field on Settings → Schedule (service.jobs.<job>.timeout_min)
    if job == "sweep" or not schedule_job_known(job):
        return (f"{label} took longer than {n} minutes and was stopped. Its log shows how far it got. The time limit "
                "is set in the config file, not on a Settings page. A large library may need a longer one.")
    return f"{label} took longer than {n} minutes and was stopped. Its log shows how far it got.{TIMED_OUT_LIMIT_WORDS}"


# the timed-out words' last sentence: Tasks drops it where its own line under the error says it, with the link
TIMED_OUT_LIMIT_WORDS = (" A large library may need a longer time limit: set it in the job's Change fold on "
                         "Settings → Schedule.")


def _could_not_run_words(m):
    job = m.group(1)
    return f"{job_label(job)[0] if job in JOB_BLURB else job} couldn't start: {m.group(2)}"


def _queue_clean_page_words(m):
    """"QUEUE CLEAN (the page's 3): 2 removed, 1 skipped, 0 failed" for the page's own Remove"""
    picked, done, skipped, failed = (_int(m.group(i)) for i in (1, 2, 3, 4))
    out = f"Removed {done} of the {picked} you picked"
    if skipped:
        out += f", {skipped} skipped"
    if failed:
        out += f", {failed} failed"
    return out


# arrtool's own shouting lines, by what they say, in words (first match wins; before the generic prefix rule). The
# CLI keeps its words: this is the page's reading of them
SUMMARY_PREFIXES = (
    (re.compile(r"CRASHED\b.*", re.S), "It stopped on an error inside Optimizearr itself: a bug, not a setting. Its "
                                        "log has the error. The support bundle (Tasks and logs → About and support) is what to attach "
                                        "to an issue."),
    (re.compile(r"TIMED OUT:\s*([A-Za-z0-9_-]+) ran past its (\d+(?:\.\d+)?)-minute limit and was stopped\.?"),
     _timed_out_words),
    (re.compile(r"[Cc]ould not run ([A-Za-z0-9_-]+): (.*)", re.S), _could_not_run_words),
    (re.compile(r"STOP: safe mode: not run while the config is refused\b.*", re.S),
     "Not run: the settings file has an error, so every job waits. Fix it on Status."),
    (re.compile(r"SAFETY STOP(?: \([^)]*\))?:\s*"), "Stopped itself, nothing removed: "),
    (re.compile(r"QUEUE CLEAN \(the page's (\d+)\): (\d+) removed, (\d+) skipped, (\d+) failed"),
     _queue_clean_page_words),
    (re.compile(r"APPLY OK \(part 1 of 2\b.*", re.S), f"{PART1_DONE}. {PART1_NEXT}"),
    (re.compile(r"APPLY OK: invariants hold, and a re-plan only deletes (.+), which the app kept\..*", re.S),
     lambda m: f"Applied, but the app didn't delete {m.group(1)}. Until you take it off the library's delete_profiles in the "
               "config file, or change what uses it, the config check fails."),
    (re.compile(r"APPLY OK: invariants hold and a re-plan is empty\. Left out: (.+)\. Next: .*", re.S),
     lambda m: f"Applied: every change of the plan is in place. Left out: {m.group(1)}."),
    (re.compile(r"APPLY OK\b.*", re.S), "Applied: every change is in place and nothing is left to apply."),
    (re.compile(r"POST-APPLY CHECKS FAILED:?\s*"), "After Apply, a check failed: "),
    (re.compile(r"INVARIANTS FAIL on the planned state[^:]*:?\s*"),
     "This plan would break a rank rule, so nothing was changed: "),
    (re.compile(r"BLOCKED before any write:\s*"), "Nothing was changed: "),
    (re.compile(r"DOCTOR OK\b"), "Setup check passed"),
    (re.compile(r"DOCTOR FAILED:?\s*"), "Setup check failed: "),
    (re.compile(r"STOP:\s*"), "Refused: "),
)


_GROUPS_SUM_RX = re.compile(r"GROUPS REPORT: (\d+) new group\(s\): (.*)\Z", re.S)


# a passing config check whose settings changed since (Service.verify_stale): the upgrade search refuses until the
# next one passes, so "may run" would not hold
VERIFY_STALE_FN = lambda: False   # noqa: E731  the running Service's verify_stale()
VERIFY_CHANGED_WORDS = "Config check passed, but the settings changed since: check again before the upgrade search runs."


def summary_text(text, semis=True):
    """a job's one-line report for the page: arrtool's shouting prefix ('GROUPS REPORT: ', 'FLEET: ', 'OK LEAVING
    SOON: ') dropped, the ones that say what happened (SAFETY STOP, TIMED OUT, CRASHED, STOP, BLOCKED) in words, a
    status in it ('VERIFY PASSED') in sentence case, and proper plurals. Display only: the CLI and the saved summary
    keep arrtool's words. semis=False keeps arrtool's "; " (job_result_html splits a long list on it first)"""
    t = str(text or "").strip()
    # a release-group report from before tags were left out ("8 new group(s): PixelForge, x265, HEVC, ..."): the
    # names To fix lists, counted again, so Tasks and To fix agree until the next run
    mg = _GROUPS_SUM_RX.match(t)
    if mg:
        names = [x.strip() for x in mg.group(2).split(",") if x.strip()]
        keep = [x for x in names if not arrtool.not_a_group(x)]
        if len(keep) != len(names):
            t = (f"GROUPS REPORT: {len(keep)} new group(s): {', '.join(keep)}" if keep else
                 "GROUPS REPORT: no new groups")
    # the Apps check's count line reads as Status words it: "1 warning across 2 libraries. 3 libraries couldn't be read"
    if _FLEET_SUM_RX.match(t):
        w = fleet_alert_words(t).replace("Apps check: ", "", 1)
        if re.search(r"\d+ instance", t):
            # live review 2026-12-21 (system-2): arrtool counts every app it read (Lidarr and old copies too) and
            # every warning in them (Prowlarr's too): not "libraries", which Apps counts its own way
            w = re.sub(r"\b(across|on the) (\d+) librar(?:y|ies)\b",
                       lambda m: f"{m.group(1)} {plural(int(m.group(2)), 'app')} read", w, count=1)
        return w[:1].upper() + w[1:]
    # the service's own wrapper around the check's line ("verify failed (VERIFY FAILED - the sweep is locked. Why:
    # ...)", "verify failed after Apply (...)")
    head = "Config check failed"
    mw = re.match(r"(?i:verify failed)( after Apply)?\s*\((.*)\)\s*\Z", t, re.S)
    if mw:
        head = "Config check after Apply failed" if mw.group(1) else "Config check failed"
        t = mw.group(2).strip()
        if setup_waiting(t):
            return setup_waiting_said(t)
        if not t.startswith("VERIFY"):
            why = "it stopped on an error (exit %s)" % t[5:] if re.fullmatch(r"exit \d+", t) else summary_text(t)
            return plural_fix(f"{head}: the upgrade search waits. Why: {why}")
    if setup_waiting(t):
        return setup_waiting_said(t)
    # arrtool's two verify lines ("VERIFY PASSED - sweep unlocked ...", "VERIFY FAILED - the sweep is locked. Why: ...")
    # are the Config check's result here
    mv = re.match(r"VERIFY (PASSED|FAILED)\b(?:\s*-\s*)?", t)
    if mv and t[mv.end():].strip():
        if mv.group(1) == "PASSED":
            return VERIFY_CHANGED_WORDS if VERIFY_STALE_FN() else \
                " ".join(x for x in ("Config check passed: the upgrade search may run.", verify_lossless_said(t),
                                     verify_keep_said(t), verify_empty_said(t)) if x)
        why = re.sub(r"^the sweep is locked\.?\s*", "", t[mv.end():].strip())
        why = re.sub(r"^Why:\s*", "", why)
        return f"{head}: the upgrade search waits." + (f" Why: {plural_fix(why)}" if why else "")
    done = False
    for rx, words in SUMMARY_PREFIXES:
        m = rx.match(t)
        if m:
            t = ((words(m) if callable(words) else words) + t[m.end():]).rstrip()
            done = True
            break
    m = None if done else _SHOUT_RX.match(t)
    if m and len(re.sub(r"[^A-Z]", "", m.group(1))) >= 2 and not re.search(r"[a-z]", m.group(1)):
        rest = t[m.end():]
        if _SHOUT_STATE.search(m.group(1)):          # the prefix says how it went: keep it, in sentence case
            head = m.group(1).capitalize()
            t = head + (": " + rest if rest else "")
        elif rest:
            t = rest
    # a capital for a word, not for a name that is followed by a colon ("binhex-radarr: 48 differences") or is a
    # library's ("radarr-4k", "sonarr")
    if re.match(r"[a-z]{2,}\b", t) and not re.match(r"[A-Za-z0-9_.-]+:", t) \
            and not re.match(r"(?:radarr|sonarr|lidarr|readarr|whisparr)\b|[a-z]+[-_][\w-]+\b", t):
        t = t[0].upper() + t[1:]
    # "3 instance(s)", "3 instances", "1 instance": the plural from the number ("(s)" is plural_fix's, not ours)
    t = re.sub(r"\b(\d+) instance(?:\(s\)|s)?(?![\w(])",
               lambda m: f"{m.group(1)} librar{'y' if m.group(1) == '1' else 'ies'}", t)
    # the glossary's words, not arrtool's (config check, edits in the arrs, skipped)
    for rx, words in SUMMARY_WORDS:
        t = rx.sub(words, t)
    # review 5: arrtool's "a; b" facts read as sentences here ("90 entries on 3 libraries. 2 good-tier stalls"), never
    # inside brackets
    return plural_fix(_semi_sentences(t) if semis else t)


def _semi_sentences(t):
    """'; ' outside brackets -> '. ' with the next word's first letter a capital (display words only); split_top_semis
    is the split, sentence_case_part the capital"""
    parts = split_top_semis(t)
    return ". ".join(parts[:1] + [sentence_case_part(p) for p in parts[1:]]) if len(parts) > 1 else \
        (parts[0] if parts else "")


def _fleet_health_words(m):
    n = _int(m.group(1))
    return f"{n} app health {'error' if n == 1 else 'errors'} across {m.group(2)} librar"


def _drift_count_words(m):
    n = int(m.group(1))
    return ("1 format or score differs" if n == 1 else f"{n} formats or scores differ") + " from what Optimizearr set"


def _copies_words(m):
    n = int(m.group(1))
    return f"{plural(n, 'title')} also kept in 4K (expected)"


SUMMARY_WORDS = ((re.compile(r"^Verify passed\b"), "Config check passed"),
                 (re.compile(r"^Verify failed\b"), "Config check failed"),
                 (re.compile(r"\b[Nn]o drift: live matches desired state and all invariants hold"),
                  "No edits in Radarr and Sonarr: every format and score matches your settings"),
                 (re.compile(r"\bNo drift\b"), "No edits in Radarr and Sonarr"),
                 (re.compile(r"\bno drift\b"), "no edits in Radarr and Sonarr"),
                 (re.compile(r"(\d+) change(?:s|\(s\))? planned; invariants ok on the planned state\.?"),
                  r"\1 changes planned. The result was checked against the rank rules."),
                 # arrtool writes "48 difference(s) from desired state" (the "(s)" too)
                 (re.compile(r"\b(\d+) difference(?:s|\(s\))? from desired(?: state)?"), _drift_count_words),
                 # "usenet-audit needs a sab block: {"url": …}": what it waits for, with no config example
                 (re.compile(r"^[\w-]{1,40} needs an? (sab|nzbget|seerr|tautulli|bazarr|plex|jellyfin|emby|qbit) block\b.*",
                             re.S), lambda m: f"Waiting for {BLOCK_APP_WORDS[m.group(1)]}: set it up on Settings → "
                                              "Integrations. It runs once that is saved."),
                 # the Storage check's 4K copies are an inventory (the same title kept in 4K too), not a problem
                 (re.compile(r"\b(\d+) 4K cop(?:y|ies)\b"), _copies_words),
                 (re.compile(r"(\d+) downloads?(?:\(s\))? would be removed \(add --apply\)"),
                  r"\1 downloads would be removed once queue cleaning is turned on"),
                 (re.compile(r"would be undone \(add --apply\)"), "would be undone (a preview: nothing was changed)"),
                 (re.compile(r"^[Dd]ry run \(add --apply\).*", re.S), "Nothing was changed: this was the preview."),
                 (re.compile(r"[Ss]weep run finished \(state saved; run again to continue\)"),
                  "The upgrade search finished its round."),
                 (re.compile(r"^Missing in plex (\d+), stale (\d+)\b"), r"\1 missing in Plex, \2 stale"),
                 (re.compile(r"^Missing in plex (\d+)\b"), r"\1 missing in Plex"),
                 (re.compile(r"^Stale (\d+)\b"), r"\1 stale"),
                 # the media checks' lists stop at 500 (arrtool): 500 is "500 or more", said so (live review 2026-12-21)
                 (re.compile(r"\b500 (missing in (?:Plex|Jellyfin|Emby)|stale)\b"), r"500+ \1 (the list stops at 500)"),
                 (re.compile(r"^Clean\Z"), "Nothing wrong found"),
                 (re.compile(r"^Off \(qbit_writes\.space_pause\.enabled\); nothing held"),
                  "Off (turn it on in Settings → Rules). Nothing paused."),
                 (re.compile(r"^Needs storage\.path_map \([^)]*\); nothing scanned"),
                  "Nothing scanned: tell it where Radarr and Sonarr's folders are in this container (Settings → General "
                  "→ Folders)"),
                 (re.compile(r"(\d+) put back, (\d+) FAILED"), r"\1 dates put back, \2 failed"),
                 (re.compile(r"\b(\d+) FAILED\b"), r"\1 couldn't be changed"),
                 (re.compile(r"\b(\d+) danger\b"), r"\1 serious"),
                 (re.compile(r"(\d+) health errors?(?:\(s\))? on (\d+) librar"), _fleet_health_words),
                 (re.compile(r"(\d+) LQ candidate(?:\(s\)|s)?"), r"\1 groups that may be low quality"),
                 (re.compile(r"\b(\d+) snoozed\b"), r"\1 skipped in upgrade search"))


def find_name_key(title):
    """a title's name as Find matches it across reports: lower case, without a trailing (year)"""
    return re.sub(r"\s*\(\d{4}\)\s*\Z", "", str(title or "")).strip().lower()


def when_text(when, now=None, short=False, zone=False, future=False):
    """a time as people read it: '3 h ago', with the exact local time on hover (short: '41 d ago'; zone: the hover
    names the time zone too, "2026-12-14 00:51 UTC", where the date matters: backups, picking one to restore)"""
    d = local_dt(when)
    if not d:
        return _e(when or "")
    r = rel_time(d, now or datetime.datetime.now(), future)
    if short:
        r = re.sub(r"(\d+) days\b", r"\1 d", r)
    z = f" {zone_name()}" if zone and zone_name() else ""
    return f"<time title='{d:%Y-%m-%d %H:%M}{_e(z)}'>{_e(r or f'{d:%Y-%m-%d %H:%M}')}</time>"


# a TZ value that means "no zone": the container then runs on UTC (an empty TZ reads as UTC too)
UTC_TZ_RX = re.compile(r"^:?(?:Etc/)?(?:UTC|UCT|GMT|Universal|Zulu)(?:[+-]?0)?\Z|^:?\Z", re.I)


def zone_name():
    """this process's time zone as a short name ("EST", "CET", "UTC"); what every time on the pages is in"""
    try:
        return time.strftime("%Z") or ""
    except (ValueError, OSError):
        return ""


# where the C library looks for a TZ name's zone file (the image has tzdata in the first)
ZONEINFO_DIRS = ("/usr/share/zoneinfo", "/usr/lib/zoneinfo", "/usr/share/lib/zoneinfo", "/etc/zoneinfo")
# a TZ that reads as a zone name ("America/New_York", "Nope/Zone"): no digits, commas or angle brackets (those are
# POSIX rules such as "EST5EDT" or "GMT0BST,M3.5.0/1,M10.5.0", which never fall back to UTC by a typo)
TZ_NAME_RX = re.compile(r"^:?[A-Za-z_+-]{1,40}(?:/[A-Za-z_+-]{1,40}){0,3}\Z")


def tz_name_missing(tz):
    """True when TZ is a zone name with no zone file in any zoneinfo folder (a typo: the C library then falls back to
    UTC). False when it is found, isn't a plain name, or no zoneinfo folder exists here at all (nothing to tell by)"""
    tz = str(tz or "").strip()
    if not TZ_NAME_RX.match(tz) or ".." in tz:
        return False
    dirs = [d for d in ZONEINFO_DIRS if os.path.isdir(d)]
    if not dirs:
        return False
    name = tz.lstrip(":")
    return not any(os.path.isfile(os.path.join(d, name)) for d in dirs)


def zone_is_utc():
    """True when the times on the pages are UTC because no usable time zone is set: TZ is UTC (the image's default),
    empty, a name with no zone file (a typo: the C library falls back to UTC), or unset with the clock on UTC. A real
    zone whose offset is 0 today (London in winter) is not this"""
    tz = os.environ.get("TZ")
    if tz is not None:
        if UTC_TZ_RX.match(tz.strip()):
            return True
        try:
            return time.localtime().tm_gmtoff == 0 and tz_name_missing(tz)
        except (AttributeError, ValueError, OSError):
            return False
    try:
        return time.localtime().tm_gmtoff == 0 and zone_name() in ("UTC", "UCT", "")
    except (AttributeError, ValueError, OSError):
        return False


def zone_note(where=""):
    """the one note that the pages' times are UTC because no time zone is set, and how to set it; "" when a real zone
    is set. where: what it is about on this page ("Air times and days", "Quiet hours"), else "Times on these pages"
    """
    if not zone_is_utc():
        return ""
    # one fact a line, then the steps as a numbered list, as Status' card says them (folded: it sits under a page's
    # own content)
    return (f"<div class='mut zone'><p>{_e(where or 'Times on these pages')} are in UTC: the container's time zone is "
            f"UTC (none set, or TZ isn't a zone name).</p><p>Dates, \"today\" and schedule times can be hours off "
            f"yours.</p><details class=hmore><summary>Set your time zone</summary>{ZONE_STEPS_HTML}</details></div>")


# the steps to set the container's time zone (Status' card and every page's note)
ZONE_STEPS_HTML = ("<p>To fix it on Unraid:</p><ol>"
                   "<li>Settings → Date and Time: check Unraid's own time zone. Unraid passes it to the container.</li>"
                   "<li>Docker → Optimizearr → Edit: if it shows an empty TZ field (an older template), remove it or "
                   "fill in your zone, for example America/New_York.</li>"
                   "<li>Press Apply in Unraid: the container restarts on your time.</li></ol>"
                   "<p class=mut>On another host, set the container's TZ variable.</p>")


def zone_card(folded=False):
    """A11: the same fact as zone_note, as an amber card with its steps, where it is a setup problem to fix (Status,
    Settings → Notifications): every time on the site can be hours off. "" when a real zone is set. folded: the steps
    under a Set your time zone fold (Settings → Schedule: on a phone the open steps pushed the job list, and its sticky
    Save row, under the bottom bar)"""
    if not zone_is_utc():
        return ""
    steps = (f"<details class=hmore><summary>Set your time zone</summary>{ZONE_STEPS_HTML}</details>" if folded
             else ZONE_STEPS_HTML)
    return ("<section class=warn id=tz><h2>Times are in UTC</h2><p>The container has no time zone, so every date, "
            "\"today\" and schedule time on these pages can be hours off yours.</p>" + steps + "</section>")


# the arr health checks seen most, in words (the arr's own name stays on hover)
HEALTH_WORDS = {
    "IndexerNoDefinitionCheck": "an indexer's definition is missing (Prowlarr no longer has it: remove or replace it)",
    "IndexerStatusCheck": "an indexer is failing",
    "IndexerLongTermStatusCheck": "an indexer has failed for over 6 hours",
    "IndexerRssCheck": "no indexer has RSS on",
    "IndexerSearchCheck": "no indexer has search on",
    "DownloadClientCheck": "a download client can't be reached",
    "DownloadClientStatusCheck": "a download client is failing",
    "DownloadClientRootFolderCheck": "a download client saves into a library root folder",
    "RootFolderCheck": "a root folder is missing",
    "ImportMechanismCheck": "completed download handling is off",
    "RemotePathMappingCheck": "a download path isn't visible to Radarr/Sonarr (remote path mapping)",
    "UpdateCheck": "an update can't be installed",
    "ApplicationLongTermStatusCheck": "an app linked to Prowlarr has failed for over 6 hours",
    "ApplicationStatusCheck": "an app linked to Prowlarr is failing",
    "ProxyCheck": "the proxy can't be reached",
    "SystemTimeCheck": "the system clock is off",
    "MountCheck": "a mount is read-only",
    "AllowedHostsCheck": "Allowed Hosts not set (optional)",
}


def health_words(code):
    """an arr health check name in words: IndexerNoDefinitionCheck -> its line above, else split at the capitals"""
    c = str(code or "")
    if c in HEALTH_WORDS:
        return HEALTH_WORDS[c]
    if re.fullmatch(r"[A-Z][A-Za-z]+Check", c):
        w = re.sub(r"(?<!^)(?=[A-Z])", " ", c[:-5]).lower()
        return w[:1].upper() + w[1:]
    return c


def health_html(code, href=None):
    """an arr health check in words, its name as hover text; with href a real link there (no dotted underline that
    only looks like one)"""
    w = health_words(code)
    tip = f" title='{_e(code)}'" if w != str(code) else ""
    if href:
        return f"<a href='{_e(href)}'{tip}>{_e(w)}</a>"
    return f"<span{tip}>{_e(w)}</span>" if tip else _e(code)


_ERRNO_RX = re.compile(r"\[Errno (\d+)\] ([^:]+): '([^']+)'")


DNS_FAIL_WORDS = ("its host name doesn't resolve from this container: use the server's LAN address (an IP such as "
                  "192.168.1.10, with the app's port), or put it on the same Docker network as this container")
# what is left of urllib's wrapper just before the matched DNS words ("<urlopen error [Errno -2] ")
_DNS_WRAP_RX = re.compile(r"(?:<urlopen error\s*)?(?:\[Errno -?\d{1,5}\]\s*)?\Z")


def friendly_error(text):
    """an OS error in words: "[Errno 2] No such file or directory: '/host/cache'" -> can't see /host/cache …; a name
    that doesn't resolve -> what to use instead, after the name of what said it ("radarr: its host name …")"""
    t = str(text or "")
    d = _DNS_FAIL_RX.search(t)
    if d:
        return _DNS_WRAP_RX.sub("", t[:d.start()]) + DNS_FAIL_WORDS
    m = _ERRNO_RX.search(t)
    if not m:
        return t
    code, path = m.group(1), m.group(3)
    if code == "2":
        hint = (f"can't see {path}: it isn't mapped into the container. Add a path mapping for it on the "
                "container's settings (Unraid: Edit → Add another Path)" if path.startswith("/host") else
                f"{path} doesn't exist")
    elif code == "13":
        hint = f"no permission to read or write {path} (check the container's PUID/PGID)"
    else:
        hint = f"{m.group(2).lower()}: {path}"
    return t[:m.start()] + hint + t[m.end():]


# the running Service's key_env_for(kind, name): the variable that holds a library's or an app's key, for a "Check
# its key" link to its row on Settings → Keys (#key-<ENV>)
KEY_ENV_FN = lambda kind, name=None: None   # noqa: E731
STAGED_FN = lambda: False   # noqa: E731  the running Service: does Changes hold staged edits (a config save waits)?
# the running Service's decisions.allow_untested_arr_versions (words only: the version gate in arrtool decides)
ALLOWED_VERSIONS_FN = lambda: ()   # noqa: E731


def allowed_versions(cfg):
    """decisions.allow_untested_arr_versions of a config, as a tuple of "radarr 8" strings"""
    d = (cfg or {}).get("decisions") if isinstance(cfg, dict) else None
    v = d.get("allow_untested_arr_versions") if isinstance(d, dict) else None
    return tuple(str(x) for x in v) if isinstance(v, list) else ()


def version_note_html(app, ver, holyarrs=False):
    """an untested major version, HolyArrs or a read-only app said up front (Apps, Settings → Libraries), with the
    config key in small text: the version gate itself is arrtool's, unchanged. "" when there is nothing to say"""
    try:
        allowed = ALLOWED_VERSIONS_FN()
    except Exception:                                    # noqa: BLE001  only words
        allowed = ()
    w, key = arrtool.version_words(app, ver, {"instanceName": "HolyArrs"} if holyarrs else None, allowed)
    if not w:
        return ""
    # the config key on hover, not in the sentence: where it is set, in words
    return ("<div class='warn vnote'" + (f" title='Config file: {_e(key)}'" if key else "") + f">{_e(w)}"
            + (" <small class=mut>(set in the config file)</small>" if key else "") + "</div>")
_ENV_ANCHOR_RX = re.compile(r"^[A-Z][A-Z0-9_]{1,63}\Z")
_LIB_ANCHOR_RX = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,100}\Z")
# a key or token that isn't saved: "environment variable(s) not set", "no key for", and arrtool's "environment variable
# PLEX_TOKEN (the Plex token) is not set" / "(the Seerr API key) is not set"
_ERR_UNSET_RX = re.compile(r"environment variables? not set|\bno key for\b|environment variables? [A-Z][A-Z0-9_]{0,63}"
                           r"(?: \([^)]{0,80}\))? is not set|\(the [^()]{0,40}(?:key|token|password)\) is not set", re.I)
# arrtool's missing_keys_words ("no key for sonarr (SONARR_API_KEY), tv (TV_API_KEY): save it …"): the libraries in it
_NO_KEY_LIBS_RX = re.compile(r"(?:\bno key for |, )([A-Za-z0-9][A-Za-z0-9._-]{0,63}) \([A-Z][A-Z0-9_]{1,63}\)(?=[,:])")
_ERR_EXPORT_RX = re.compile(r"\.?\s*Export (?:it|them) before running, or save the key on the page's Settings\.?", re.I)
# a refused key: an HTTP 401/403 status (never a bare number: "GET /api/v3/movie/403: HTTP 404" is a title's id), or
# the words for it. "api key" alone is not one: arrtool's "got a web page … check the API key" is a proxy or login page
_ERR_KEY_RX = re.compile(r"\bHTTP (?:Error )?40[13]\b|unauthori[sz]ed|forbidden|wrong (?:api ?)?key|invalid (?:api ?)?key|"
                         r"refused (?:the|this|its) key|api ?key (?:incorrect|required|invalid)", re.I)
_ERR_DOWN_RX = re.compile(r"connection refused|refused to connect|timed out|timeout|urlerror|name or service not known|"
                          r"nodename nor servname|no route to host|network is unreachable|unreachable|could not connect|"
                          r"connection reset|connection aborted|remote end closed|errno 111|errno 113|getaddrinfo|"
                          r"not reachable|not answering|no answer|didn't answer", re.I)
# the apps an error may name, and their card on Settings → Integrations (for "Check its address")
ERROR_APP_CARD = {"qbit": "qbit", "transmission": "transmission", "deluge": "deluge", "rtorrent": "rtorrent",
                  "sab": "sab", "nzbget": "nzbget", "plex": "plex", "jellyfin": "jellyfin",
                  "emby": "emby", "tautulli": "tautulli", "seerr": "seerr", "bazarr": "bazarr"}


# the apps that log in with a user name and password, not a key
ERROR_LOGIN_APPS = ("qbit", "transmission", "deluge", "rtorrent", "nzbget")

# error_words' classes, tested in this order (the first that matches wins). A web page or a redirect is tested before a
# refused key and a refused connection: arrtool's words for both say "refused" or "API key" and mean neither
_ERR_WEBPAGE_RX = re.compile(r"got a web page|a login page or a reverse proxy|redirected (?:to|from)|<html|"
                             r"returned html", re.I)
_ERR_LOGIN_RX = re.compile(r"\blogin (?:was )?refused|\blogin failed|wrong (?:user|password)|bad credentials|"
                           r"user ?name or password", re.I)
_ERR_TIMEOUT_RX = re.compile(r"timed out|\btimeout\b|took too long", re.I)
_ERR_TLS_RX = re.compile(r"certificate[_ ]verify[_ ]failed|certificate has expired|self[- ]signed certificate|"
                         r"\[ssl[:\]]|\bssl: |wrong version number|tlsv1 alert|hostname mismatch", re.I)
_ERR_DOWN_ONLY_RX = re.compile(r"connection refused|refused to connect|errno 111|errno 113|no route to host|"
                               r"network is unreachable|unreachable|could not connect|connection reset|"
                               r"connection aborted|remote end closed|urlerror|configured but not reachable|"
                               r"not reachable at|^\S{1,60}: not reachable\b|not answering|no answer|"
                               r"didn't answer", re.I | re.M)
_ERR_HTTP_RX = re.compile(r"\bHTTP (?:Error )?([1-5]\d\d)\b")
# words before an answer's code that are the tool's own about the connection, never the app's
_ERR_BEFORE_CODE = (_ERR_LOGIN_RX, _ERR_TIMEOUT_RX, _ERR_TLS_RX, _ERR_DOWN_ONLY_RX)
# 1.3.0 (U8-7): what an app's own 5xx says about its side: a damaged or locked database, a full disk
_ERR_APP_SIDE = (("appdb", re.compile(r"\bmalformed\b|not a database|database corruption|database is corrupt", re.I)),
                 ("appdisk", re.compile(r"no space left|disk is full|not enough (?:disk )?space", re.I)),
                 ("applocked", re.compile(r"database (?:table )?is locked", re.I)))
_ERR_NOTJSON_RX = re.compile(r"expecting value|not (?:a )?json|isn't json|jsondecodeerror|incompleteread|"
                             r"not an xml-rpc answer|"
                             r"unterminated string|extra data: line|badstatusline|cut short", re.I)
_ERR_DISK_RX = re.compile(r"\[Errno (?:28|30|122)\]|no space left|read-only file system|disk quota", re.I)
_ERR_PERM_RX = re.compile(r"\[Errno 13\]|permission denied|PermissionError|no permission to read", re.I)
_ERR_MISSING_RX = re.compile(r"\[Errno 2\]|no such file or directory|FileNotFoundError|can't see /host", re.I)
_ERR_PATH_RX = re.compile(r"'(/[^']{1,300})'|(?<![\w/])(/(?:config|host|data|mnt|state)[^\s:;,'\")]{0,300})")
# text that is raw tool or Python output, not a sentence this code or arrtool wrote for a person
_ERR_RAWISH_RX = re.compile(r"\[Errno|\bHTTP\b|<urlopen|Traceback|\b[A-Z]\w*(?:Error|Exception)\b|\bSTOP:|"
                            r"\bBLOCKED:|CRASHED|[{}]|/api/|exited with code|\berrno\b", re.I)
# a word before ": " that names no app (the start of an error line, not who said it)
_ERR_NOT_WHO = {"error", "abort", "stop", "blocked", "http", "https", "config", "service", "state", "journal",
                "warning", "fail", "failed", "crashed", "note", "refused"}
_ERR_WHO_RX = re.compile(r"^([A-Za-z][\w.-]{0,40}): ")
# who sent a request the error is about, further in: "Apply failed: radarr: PUT /customformat/12: HTTP 500"
_ERR_WHO_REQ_RX = re.compile(r"(?:^|: )([A-Za-z][\w.-]{0,40}): (?:GET|PUT|POST|DELETE|HEAD) /")
# a job that ran past its own time limit: not an app that was slow (its words say it)
_ERR_JOB_LIMIT_RX = re.compile(r"ran past its [\w -]{0,30}limit", re.I)
ERR_SHORT = 100              # an exact error up to this long is one small gray line; a longer one folds
ERR_DETAIL_MAX = 2000        # the exact error is kept whole up to this (a long arr answer, a traceback's tail)
SUPPORT_HREF = "/system/about#support"

# a tail that starts with "Or", said on its own line where the row's title already holds the head (To fix's library
# rows: "sonarr-4k refused its key", then this): review 7 (6), never a line that opens with "Or"
ERROR_TAIL_ALONE = {"key": "A proxy in front of it may want its own login.",
                    "login": "It may ask for a login, and none is set."}
# each class: (what happened, said after the name of what said it; the rest of the sentence). {kind: (head, tail)}
ERROR_WORDS = {
    "webpage": ("answered with a web page, not its API",
                ": a login page or a reverse proxy is in front of it. Point the address at the app itself "
                "(http://host:port, plus its URL Base if it has one)."),
    "redirect": ("sent the request on to another address",
                 ", so this isn't the app's own address. Use the final address: the app itself (http://host:port, "
                 "plus its URL Base if it has one)."),
    # review 6 (F2 12): the "or" its own sentence, the same on every row (To fix's library rows drop the brackets)
    "login": ("refused the login", ". Or it asks for one and none is set."),
    "key": ("refused its key", ". Or a proxy in front of it wants its own login."),
    "timeout": ("took too long to answer", ": is it running, and not busy with something heavy?"),
    "dns": ("can't be found by its host name from this container",
            ": use the server's LAN address (an IP such as 192.168.1.10, with the app's port), or put it on the same "
            "Docker network as this container."),
    "tls": ("has an https certificate this container doesn't trust",
            " (self-signed, or the wrong name). Use the plain http:// LAN address instead."),
    "down": ("isn't answering", ": is it running?"),
    "notfound": ("doesn't know that address",
                 ". Usually the URL Base is missing or wrong. If the address is right, the title or download was "
                 "removed in the app since this page was read."),
    "starting": ("is starting up, or a proxy in front of it can't reach it", ". Wait a minute and check again."),
    "apperror": ("answered with an error of its own",
                 ". It is running, so the address and key are right: look at its own log (System → Logs in the "
                 "app), then check again."),
    "appdb": ("says its own database is damaged",
              ". Restore its newest backup in the app (System → Backup), then check again. If its page doesn't open, its "
              "backups are in its appdata folder (Backups)."),
    "applocked": ("says its own database is locked",
                  ". It is usually busy: wait a minute and check again. If it goes on, restart the app. Its appdata "
                  "belongs on a disk in the server, not on a network share."),
    "appdisk": ("says its own disk is full", ". Free space on the disk that holds its appdata, then check again."),
    "refusedreq": ("refused the request", ". Its own words are in the exact error."),
    "notjson": ("sent an answer that isn't what it normally sends",
                ": a login page or a proxy answered, or the answer was cut short. Check again. If it repeats, point "
                "the address at the app itself."),
    "host": ("refused this address as a host name",
             ": add the host in its address to the app's allowed hosts (its Settings → General). An IP address needs "
             "adding too."),
    "proxy": ("refuses calls through a proxy it doesn't trust",
              ": add the proxy's address to xff_trusted_hosts in SABnzbd (Config → Specials), with verify_xff_header on."),
}
# the classes that are about one app or library: "radarr isn't answering"; the rest don't name one
ERROR_APP_KINDS = frozenset(ERROR_WORDS)


class ErrorWords(collections.namedtuple("ErrorWords", "kind head tail fix detail")):
    """an error in words (error_words): kind (key, login, unset, down, timeout, dns, tls, webpage, redirect, notfound,
    starting, apperror, appdb, applocked, appdisk, refusedreq, notjson, host, disk, permission, missing, setup, gone, bug, unknown, said, exit);
    head + tail, the plain sentence (text, not escaped; head is what happened, said in bold where a row leads with
    it); fix, html: what to do, with links built from checked names only; detail, the exact error (text), "" when the
    plain sentence is the error itself"""

    @property
    def said(self):
        """the plain sentence as text (a push, a To fix row, a flash)"""
        return f"{self.head}{self.tail}"

    @property
    def fix_text(self):
        """the fix as text, its links' words kept"""
        return html.unescape(re.sub(r"<[^>]{0,400}>", "", self.fix or "")).strip()


def _clean_error(text):
    """the error with the tool's own wrapping off: no "audit exited with code 2:" or "ABORT:" lead, urllib's
    "<urlopen error [Errno 111] Connection refused>" as "connection refused", "HTTP Error 502: Bad Gateway" as
    "HTTP 502 bad gateway". The exact error error_words keeps (friendly_error's words are the plain line's)"""
    t = _LEAD_RX.sub("", _EXITED_RX.sub("", str(text or "").strip()))
    t = _URLOPEN_RX.sub(lambda m: (lambda r: r[:1].lower() + r[1:])(m.group(1).strip()), t)
    t = _HTTP_ERR_RX.sub(lambda m: f"HTTP {m.group(1)} {m.group(2).strip().lower()}", t)
    return summary_text(t) if re.match(r"[A-Z][A-Z ]{2,40}:", t) else t


def _app_word(app):
    """an app's name for a sentence ("qBittorrent"), from its Integrations card; None for an unknown key"""
    if app == "prowlarr":
        return "Prowlarr"
    ed = INTEGRATION_EDITORS.get(app) if isinstance(app, str) else None
    return ed[0].split(" (")[0] if ed else None


def _error_links(app, lib):
    """(where its address is set, where its key is saved): built from checked names only, never from an error"""
    lib = lib if isinstance(lib, str) and _LIB_ANCHOR_RX.match(lib) else None
    card = ERROR_APP_CARD.get(app or "") if isinstance(app, str) else None
    try:
        env = KEY_ENV_FN("arr", lib) if lib else KEY_ENV_FN(app, None) if app else None
    except Exception:
        env = None
    env = env if isinstance(env, str) and _ENV_ANCHOR_RX.match(env) else None
    keys = f"/settings?tab=keys#key-{env}" if env else "/settings?tab=keys"
    if card:
        where = f"/settings?tab=integrations&open={card}#int-{card}"
    elif lib:
        where = f"/settings?tab=libraries#lib-{lib}"
    else:
        where = "/settings?tab=libraries"
    return where, keys


def _error_kind(text, app=None, clean=None):
    """the class of an error (cleaned and raw text joined), first match in error_words' order; clean: the cleaned
    text alone, which decides whether an error no class knows is raw output or already a sentence"""
    t = text
    clean = text if clean is None else clean
    if "appdata folder is gone" in t:
        return "gone"
    if _ERR_UNSET_RX.search(t):
        return "unset"
    if _ERR_CONN_SETUP_RX.search(t):
        return "setup"
    if _ERR_WEBPAGE_RX.search(t):
        return "redirect" if re.search(r"\bredirected (?:to|from)\b", t, re.I) and \
            not re.search(r"got a web page", t, re.I) else "webpage"
    # a refused host name or proxy comes as a 403 too: before the key, which isn't at fault
    if "xff_trusted_hosts" in t:
        return "proxy"
    if "allowed host" in t.lower():
        return "host"
    # 1.3.0 (U8-6): the app answered with an HTTP error: its code is the class. What it says after the code is about
    # something else it talked to (its download client, an indexer), so no word there makes the app itself "down"
    code = _ERR_HTTP_RX.search(t)
    c = int(code.group(1)) if code else 0
    if c >= 400 and not any(rx.search(t[:code.start()]) for rx in _ERR_BEFORE_CODE) and not _ERR_JOB_LIMIT_RX.search(t):
        if c in (401, 403):
            return "login" if app in ERROR_LOGIN_APPS or _ERR_LOGIN_RX.search(t) else "key"
        if c == 400 and app and app != "prowlarr" and _ERR_KEY_RX.search(t):
            return "login" if app in ERROR_LOGIN_APPS else "key"      # Tautulli and SABnzbd say a wrong key like this
        if c in (502, 503, 504):
            return "starting"
        if c >= 500:
            return next((k for k, rx in _ERR_APP_SIDE if rx.search(t)), "apperror")
        return "notfound" if c == 404 else "timeout" if c == 408 else "refusedreq"
    if _ERR_LOGIN_RX.search(t) or (app in ERROR_LOGIN_APPS and _ERR_KEY_RX.search(t)):
        return "login"
    if _ERR_KEY_RX.search(t):
        return "key"
    if _ERR_JOB_LIMIT_RX.search(t):
        return "said"
    gw = _ERR_HTTP_RX.search(t)
    if gw and gw.group(1) in ("502", "503", "504"):
        return "starting"           # a gateway's answer (504 too): the same cause conn_words gives, before "timeout"
    if _ERR_TIMEOUT_RX.search(t):
        return "timeout"
    if _DNS_FAIL_RX.search(t) or "host name doesn't resolve" in t:
        return "dns"
    if _ERR_TLS_RX.search(t):
        return "tls"
    if _ERR_DOWN_ONLY_RX.search(t):
        return "down"
    code = _ERR_HTTP_RX.search(t)
    if code:
        c = int(code.group(1))
        if c == 404:
            return "notfound"
        if c in (502, 503, 504):
            return "starting"
        if c >= 500:
            return "apperror"
        if 400 <= c < 500:
            return "refusedreq"
    if re.search(r"bad gateway|service unavailable|gateway time-?out", t, re.I):
        return "starting"
    if _ERR_DISK_RX.search(t):
        return "disk"
    if _ERR_PERM_RX.search(t):
        return "permission"
    if _ERR_MISSING_RX.search(t):
        return "missing"
    if _ERR_NOTJSON_RX.search(t):
        return "notjson"
    if looks_like_bug(t):
        return "bug"
    return "unknown" if _ERR_RAWISH_RX.search(clean) else "said"


# arrtool's own refusal lines in a job's error: "STOP: …" (main's, connect's "not found / not reachable: …") and
# "BLOCKED: …" (a write gate). Safe mode's line keeps summary_text's words
_ERR_STOP_RX = re.compile(r"^\s*(?:STOP:(?!\s*safe mode:)|BLOCKED: )")


def _stop_error_words(line, app=None, lib=None):
    """a STOP / BLOCKED line as ErrorWords, read the way a page button reads it: never "STOP" or "Refused" taken for
    an app's name. A refusal stop_line_words knows is said in its words; connect's "not found / not reachable:
    radarr (connection refused)" names each library and its cause, the line (without "STOP: ") as the exact error;
    any other line is classed without its prefix. None: not one of these (error_words goes on as before)"""
    t = re.sub(r"^\s*(?:STOP:\s*)+", "", str(line or "")).strip()
    if not t:
        return None
    st = stop_line_words(t)
    if st:
        return ErrorWords("said", st, "", "", t[:ERR_DETAIL_MAX] if t.strip(" .") != st.strip(" .") else "")
    nf = _NOT_FOUND_RX.match(t)
    if nf:
        words = []
        for part in _NOT_FOUND_SPLIT_RX.split(nf.group(1)):
            c = _NOT_FOUND_PART_RX.match(part.strip())
            if not c:
                return None
            ew = error_words(c.group(2) or "not reachable", None, c.group(1))
            if ew.kind not in ERROR_WORDS and ew.kind != "gone":
                # a sentence of arrtool's own ("answers as qBittorrent, not Radarr/Sonarr: check its address")
                ew = ErrorWords(ew.kind, f"{c.group(1)}: {said_mid(ew.said)}", "", ew.fix, "")
            words.append(ew)
        first = words[0]
        if len(words) == 1:
            return first._replace(detail=t[:ERR_DETAIL_MAX])
        same = len({w.kind for w in words}) == 1
        rest = " ".join(w.said for w in words[1:])
        return ErrorWords(first.kind if same else "said", first.head, f"{first.tail} {rest}",
                          "<a href='/apps'>Open Apps</a>: each library's row says the same." if same else "",
                          t[:ERR_DETAIL_MAX])
    rest = re.sub(r"^BLOCKED:\s*", "", t)
    nr = (re.match(r"^([A-Za-z][\w.-]{0,40}) (?:not read|could not be read): ", rest)
          # the qBittorrent jobs' own stop: "the torrent clients not readable (qBittorrent app/version: timed out)"
          or re.match(r"^(?:the )?(?:torrent|download) clients not readable \(([A-Za-z][\w.-]{0,40}) ", rest)
          or re.match(r"^([A-Za-z][\w.-]{0,40}) not readable \(", rest))
    if nr and not (app or lib):         # "qBittorrent not read: …": that app's words and card
        app = next((k for k in ERROR_APP_CARD if (_app_word(k) or "").lower() == nr.group(1).lower()), None)
    return error_words(rest, app, lib)


def error_words(text, app=None, lib=None):
    """an error as the owner reads it -> ErrorWords: plain words first (what happened, what to do, with links), the
    exact error kept whole as detail. app: an ERROR_APP_CARD key or "prowlarr"; lib: a library name. A class it
    doesn't know says so and shows the exact text: never a made-up cause"""
    raw = str(text or "").strip()
    said, exact = split_said(raw)
    if exact:                      # already in words (stop_words, said_with): the exact error picks the class and fix
        ew = error_words(exact, app, lib)
        return ErrorWords(ew.kind if ew.kind not in ("unknown",) else "said", said, "",
                          ew.fix if ew.kind in ERROR_WORDS and ew.kind != "notjson" else "", exact[:ERR_DETAIL_MAX])
    body = _LEAD_RX.sub("", _EXITED_RX.sub("", raw))
    if _ERR_STOP_RX.match(body):
        ew = _stop_error_words(body, app, lib)
        if ew:
            return ew
    clean = _clean_error(raw)
    lib_ = lib if isinstance(lib, str) and _LIB_ANCHOR_RX.match(lib) else None
    app_ = app if isinstance(app, str) and (app in ERROR_APP_CARD or app == "prowlarr") else None
    unset = _ERR_UNSET_RX.search(clean)
    if unset:
        # a key that isn't saved is not a refused key, and the command line's "Export it…" means nothing on a page
        clean = _ERR_EXPORT_RX.sub("", clean).rstrip(" .") + "."
    kind = _error_kind(f"{clean}\n{raw}", app_, clean)
    # the exact error: the cleaned text (a crash keeps arrtool's own line and the traceback's last lines)
    detail = (raw if kind == "bug" else clean)[:ERR_DETAIL_MAX]
    where, keys = _error_links(app_, lib_)
    who = lib_ or _app_word(app_)
    if not who:
        m = _ERR_WHO_RX.match(clean)
        who = m.group(1) if m and m.group(1).lower() not in _ERR_NOT_WHO else None
        r = None if who else _ERR_WHO_REQ_RX.search(clean)
        who = who or (r.group(1) if r and r.group(1).lower() not in _ERR_NOT_WHO else None)
    addr = f"<a href='{_e(where)}'>Check its address</a>"
    support = (f"<a href='{SUPPORT_HREF}'>download the support bundle</a> (Tasks and logs → About and support) and "
               "open an issue")
    fix = ""
    if kind in ERROR_WORDS:
        head, tail = ERROR_WORDS[kind]
        head = f"{who or 'It'} {head}"
        fix = {"key": f"<a href='{_e(keys)}'>Check the key on Settings → Keys</a>. Paste it again there: it is "
                      "tested at once.",
               "login": f"<a href='{_e(where)}'>Check the user and password variables on its card</a>, then "
                        "<a href='/settings?tab=keys'>save both on Settings → Keys</a>.",
               "down": f"{addr}.",                    # nothing answered: a key can't be the cause
               "timeout": f"{addr} · <a href='{_e(keys)}'>its key</a>.",
               "starting": "", "apperror": "", "appdb": "", "applocked": "", "appdisk": "",
               "refusedreq": "", "host": "", "proxy": ""}.get(kind, f"{addr}.")
        if kind == "notjson" and not (lib_ or app_):
            fix = ""
    elif kind == "gone":
        head, tail = "Its appdata folder is gone (deleted or archived).", ""
        fix = ("<a href='/settings?tab=libraries" + (f"&amp;remove={_e(lib_)}#rmlib-{_e(lib_)}" if lib_ else "#find")
               + "'>Remove it on Settings → Libraries</a>.")
        detail = "" if clean.strip(" .") == "Its appdata folder is gone (deleted or archived)" else detail
    elif kind == "unset" and "old address" in clean:
        head, tail, detail = clean, "", ""             # arrtool's own words already say it
        fix = f"<a href='{_e(keys)}'>Save it again on Settings → Keys</a>."
    elif kind == "unset":
        # 1.1.3 (E-01): which library, and the way out for one the owner doesn't have (the example names both apps)
        libs_ = _NO_KEY_LIBS_RX.findall(clean)
        names_ = " and ".join([", ".join(libs_[:-1]), libs_[-1]] if len(libs_) > 1 else libs_)
        head, tail = f"No key is saved for {names_ or 'it'}.", ""
        fix = f"<a href='{_e(keys)}'>Save it on Settings → Keys</a>" + (
            f", or if you don't use {names_ if len(libs_) == 1 else 'one of them'}, <a href='/settings?tab=libraries"
            f"#rmlib-{_e(libs_[0])}'>remove it on Settings → Libraries</a>." if libs_ else ".")
    elif kind == "setup":
        head, tail = "It needs the server's connection settings", ", and one is missing or wrong."
        fix = f"<a href='{CONN_FIX_HREF}'>Set the server address on Settings → General → Connection</a>."
    elif kind in ("disk", "permission", "missing"):
        p = _ERR_PATH_RX.search(raw) or _ERR_PATH_RX.search(clean)
        path = (p.group(1) or p.group(2)) if p else None
        path = path[:-1] if path and path.endswith(".") and not path.endswith("..") else path   # a sentence's stop
        if kind == "disk":
            head, tail = f"The disk that holds {path or '/config'} is full or read-only", "."
            fix = "Free some space on that disk (or fix its permissions), then try again."
        elif kind == "permission":
            head, tail = f"Optimizearr can't read or write {path or 'a file it needs'}", "."
            fix = ("Check that it is mapped read-write and owned by the container's user (PUID/PGID).")
        elif path and path.startswith("/host"):
            head, tail = f"Optimizearr can't see {path}", ": it isn't mapped into the container."
            fix = "Add a path mapping for it on the container's settings (Unraid: Edit → Add another Path)."
        else:
            head, tail = f"{path or 'A file or folder it needs'} doesn't exist", "."
    elif kind == "bug":
        head, tail = "It stopped on an error inside Optimizearr itself", ": a bug, not a setting."
        fix = (f"Its log has the error. The <a href='{SUPPORT_HREF}'>support bundle</a> (Tasks and logs → About and support) is what to "
               "attach to an issue.")
    elif kind == "unknown":
        head, tail = "Something went wrong", ". The exact error is below."
        fix = f"If it repeats, {support}."
    else:                                               # already a sentence for a person: it is the plain line
        head, tail, detail = friendly_error(clean), "", ""
    if detail and detail.strip(" .") == f"{head}{tail}".strip(" ."):
        detail = ""
    return ErrorWords(kind, head, tail, fix, detail)


def error_detail_html(detail):
    """the exact error under a plain line: one small gray line when short, a fold named "The exact error" when long"""
    d = str(detail or "").strip()
    if not d:
        return ""
    # A12: "· exit code 2" stays whole and on the line of the word before it (never "2" alone on a line)
    # review5-crowding: a name or JSON run in it breaks between its parts (wb_text), never "Syst / em.Data"
    h = re.sub(r" · (exit code -?\d+)\Z", r"<span class=nw>&nbsp;· \1</span>", wb_text(d))
    if len(d) <= ERR_SHORT:
        return f"<small class=errd>The exact error: <code>{h}</code></small>"
    return f"<details class=errd><summary>The exact error</summary><code>{h}</code></details>"


def error_html(ew, strong=False, after_head=""):
    """an ErrorWords as html: the plain sentence and its fix first, the exact error after it (error_detail_html).
    strong: the head in bold (a row that leads with it); after_head: text added inside the bold ("· 3 jobs failed")"""
    head = _e(ew.head) + (_e(after_head) if after_head else "")
    head = f"<b>{head}</b>" if strong else head
    fix = f" {ew.fix}" if ew.fix else ""
    return f"<span class=errp>{head}{_e(ew.tail)}{fix}</span>{error_detail_html(ew.detail)}"


def error_fix_html(err, app=None, lib=None):
    """an app's or a library's error as html (error_html of error_words): the plain words and one line on what to do,
    with links to the exact place (a refused key → its row on Keys; no answer → its address, the library's row on
    Settings → Libraries or the app's card on Integrations), then the exact error. app: an ERROR_APP_CARD key or
    "prowlarr"; lib: a library name. Every address is built from those names, never taken from the error"""
    return error_html(error_words(err, app, lib))


def lib_error_html(name, err):
    """a library that didn't answer a read: its error in words ("kids took too long to answer: …"); an error with no
    class of its own keeps "{name} didn't answer:" before it, so the library is always named"""
    ew = error_words(err, lib=name)
    return error_html(ew) if ew.kind in ERROR_WORDS else f"{_e(name)} didn't answer: {error_html(ew)}"


# a refused config save or a config the jobs refuse, in the page's words (config_refusal_words)
CFG_SAVE_LEAD = "This wasn't saved: with it, the settings would stop loading. Nothing was changed."
CFG_FILE_LEAD = "The settings file doesn't pass its check, so every job waits."
CFG_LOAD_LEAD = "Optimizearr can't load its settings or tier data."
CFG_LEADS = {"save": CFG_SAVE_LEAD, "file": CFG_FILE_LEAD, "load": CFG_LOAD_LEAD}
CFG_TYPE_WORDS = {"tiered": "Managed", "ladder": "Managed", "addon": "Language guards only", "protect": "Read only"}
_CFG_JOB_FIELDS = {"at": "the time must be HH:MM, for example 03:30",
                   "weekday": "the day must be mon to sun, and it needs a time",
                   "every_hours": "the hours between runs must be above 0",
                   "timeout_min": "the time limit must be a number of minutes above 0"}
_CFG_LS_RO_RX = re.compile(r"^leaving_soon\.libraries names '([^']+)', a protected library")
# final review 1.0.9 L4: a library with ranks of your own (custom_tiers) made Read only or Language guards only
_CFG_CTIER_RX = re.compile(r"^instance (\S+) has ranks of your own \(custom_tiers\)")
_CFG_RULES = (
    (_CFG_CTIER_RX,
     lambda m: f"library {m.group(1)} has ranks of your own, and only a Managed library can have them. Set it back "
               "to Managed, remove its ranks on the Ladder (Your own ranks: Remove… on each) and apply that on "
               "Changes, then change its type."),
    # 3.8: a library Leaving Soon lists made Read only while it is on: where to take it out, said once
    (_CFG_LS_RO_RX,
     lambda m: f"{m.group(1)} is Read only and is in Leaving Soon's libraries (Settings → Rules): a library can't be "
               "both. Take it out there first."),
    # 1.1.3 (U2-01): an entry left from the example file, or a library renamed by hand: where to take it out
    (re.compile(r"^leaving_soon\.libraries names '([^']+)', not in the config's instances"),
     lambda m: f"Leaving Soon has rules for {m.group(1)}, and there is no library called {m.group(1)}. Take it out "
               "under Settings → Rules → Leaving Soon → Libraries, then turn Leaving Soon on."),
    (re.compile(r"^instance (\S+) mode must be tiered, ladder, addon or protect"),
     lambda m: f"library {m.group(1)}: its type must be Managed, Language guards only or Read only."),
    (re.compile(r"^instance (\S+) has unknown keys (\[.*\])"),
     lambda m: f"library {m.group(1)} has settings Optimizearr doesn't know: {m.group(2)}."),
    (re.compile(r"^instance (\S+) app must be radarr or sonarr"),
     lambda m: f"library {m.group(1)}: its app must be Radarr or Sonarr."),
    (re.compile(r"^unknown fleet key\(s\) (\[.*\])"),
     lambda m: f"the Apps check has settings Optimizearr doesn't know: {m.group(1)}."),
    (re.compile(r"^unknown (\w+) key\(s\) (\[.*\])"),
     lambda m: f"{m.group(1)} has settings Optimizearr doesn't know: {m.group(2)}."),
    (re.compile(r"^service: unknown key\(s\) (\[.*\])"),
     lambda m: f"the service block has settings Optimizearr doesn't know: {m.group(1)}."),
    (re.compile(r"^ladder (\S+) names unknown tier '(.*)'"),
     lambda m: f"the ladder {m.group(1)} names a tier Optimizearr doesn't know: '{m.group(2)}'."),
    (re.compile(r"^instance (\S+) names unknown ladder tier '(.*)'"),
     lambda m: f"library {m.group(1)} names a tier Optimizearr doesn't know: '{m.group(2)}'."),
    (re.compile(r"^service\.jobs\.([a-z0-9-]+)\.(at|weekday|every_hours|timeout_min)\b"),
     lambda m: f"Settings \u2192 Schedule, {job_label(m.group(1))[0]}: {_CFG_JOB_FIELDS[m.group(2)]}."),
    (re.compile(r"^service\.jobs: unknown job '([^']*)'"),
     lambda m: f"the settings name a job Optimizearr doesn't have: '{m.group(1)}'."),
)


def ctier_type_refusal(msg):
    """final review 1.0.9 L4: a Settings change of a library with ranks of its own (custom_tiers) to Read only or
    Language guards only, refused by the model check (fail closed): the one rule, plainly, and where to go first; the
    tool's line kept under it. None for any other message"""
    raw = re.sub(r"^(STOP:\s*)", "", " ".join(str(msg or "").split())).strip()
    m = _CFG_CTIER_RX.match(re.sub(r"^config:\s*", "", raw))
    if not m:
        return None
    return said_with(f"Not saved: {m.group(1)} has ranks of your own, and only a Managed library can have them. To "
                     "make it Read only or Language guards only, first remove its ranks on the Ladder (Your own ranks: "
                     "Remove… on each) and apply that on Changes to apply, then change its type here. Your other changes "
                     "weren't saved either: make them again.", raw)


def config_refusal_words(msg, mode="save"):
    """a config the model check refused (or the service block refused), in the page's words. mode "save": a Settings
    save that was refused, "file": the config on disk that every job refuses, "load": a page that can't load it. The
    plain lines come first (what happened, then which library or setting, with the page's own type names); the
    tool's exact line is kept after them: nothing is dropped, nothing is invented for a line it doesn't know"""
    raw = re.sub(r"^(STOP:\s*)", "", " ".join(str(msg or "").split())).strip() or "the config check failed"
    line = re.sub(r"^config:\s*", "", raw)
    line = line.replace("that would make the config fail to load: ", "")
    line = re.sub(r"^config:\s*", "", line)
    specific = None
    for rx, say in _CFG_RULES:
        m = rx.match(line)
        if m:
            specific = say(m)
            break
    if specific is None:
        # no rule of its own: the line with the tool's words for a library and a type swapped for the page's
        specific = re.sub(r"\binstance (?=[A-Za-z0-9_.-])", "library ", line)
        specific = re.sub(r"\((mode )(tiered|ladder|addon|protect)\)",
                          lambda m: f"({CFG_TYPE_WORDS[m.group(2)]} library)", specific)
        specific = specific[:1].upper() + specific[1:]
        if not specific.endswith((".", "!", "?")):
            specific += "."
    specific = specific[:1].upper() + specific[1:]
    m_ls = _CFG_LS_RO_RX.match(line)
    if mode == "save" and m_ls:
        # 3.8: a refused Read only says its one rule once, plainly (the library's name as it is spelled); the
        # tool's line goes under it as the exact error
        return said_with(f"Not saved: {m_ls.group(1)} is Read only and is in Leaving Soon's libraries (Settings → "
                         "Rules): a library can't be both. Take it out there first. Your other changes weren't saved "
                         "either: make them again.", raw)
    if mode == "save" and _CFG_CTIER_RX.match(line):
        return ctier_type_refusal(raw)
    exact = "" if specific.rstrip(".") == raw.rstrip(".") else f" The exact line: {raw}"
    return f"{CFG_LEADS.get(mode, CFG_SAVE_LEAD)} {specific}{exact}"


def refusal_text(e):
    """a refusal's text for a page: the message as it is, but an OS error (the config folder can't be written, the
    disk is full) in words, with the exact error kept"""
    if not isinstance(e, OSError):
        return str(e)
    ew = error_words(str(e))
    if ew.kind in ("unknown", "bug"):
        return f"Not saved: {str(e)}"
    t = f"Not saved: {ew.said} {ew.fix_text}".strip()
    return f"{t} The exact error: {ew.detail}" if ew.detail else t


def clash_words(path):
    """a config key path a staged change sets, in words ("radarr's score overrides"); the key stays in brackets"""
    parts = str(path).split(".")
    if len(parts) >= 3 and parts[0] == "instances":
        what = f"{parts[1]}'s {' '.join(parts[2:]).replace('_', ' ')}"
    elif len(parts) >= 3 and parts[:2] == ["service", "jobs"]:
        what = f"the {job_label(parts[2])[0]} schedule"
    else:
        what = "the setting " + " ".join(parts).replace("_", " ")
    return f"{what}; {path}" if path != "the same settings" else path


STALE_FORM = "This page is out of date: reload it and press the button again."


def exit_words(rc):
    """a run's exit code in words, for a run that ended without a line saying why"""
    try:
        rc = int(rc)
    except (TypeError, ValueError):
        return "it stopped without saying why"
    if rc == 2:
        return "it refused or couldn't read something"
    if rc == 3:
        return "it stopped on an error inside Optimizearr itself"
    if rc == 124:
        return "it ran past its time limit"
    if rc < 0 or rc in (130, 137, 143):
        return "it was stopped"
    return "it stopped on an error"


def timeout_words(lib, wrote=False):
    """an app that took too long: for a read, nothing is shown and nothing changed; for a write, it was sent and may
    still finish (so look before pressing it again)"""
    who = str(lib or "The app")
    if wrote:
        return (f"{who} took too long to answer. The request was sent and may still finish: check the Activity log "
                "before pressing it again.")
    return f"{who} took too long to answer, so nothing is shown. Nothing was changed. Try again in a minute."


# a job that stops because a client's folder map isn't set ("torrent-audit needs qbit.path_map: ...")
_NEEDS_PATH_MAP_RX = re.compile(r".{0,40}?\bneeds (qbit|transmission|deluge|rtorrent|sab|nzbget|plex|jellyfin|emby|"
                                r"storage)\.path_map\b", re.I)
# a media server's job that found no library picked on its card: "plex.sections lists no library: …" (arrtool's
# plex_conf_or_none / ms_conf_or_none). It saved nothing: a step to do on the card, never a green OK
_NEEDS_SECTIONS_RX = re.compile(r"^(plex|jellyfin|emby)\.sections lists no library\b", re.I)
PATH_MAP_CLIENTS = {"qbit": "qBittorrent", "transmission": "Transmission", "deluge": "Deluge", "rtorrent": "rTorrent",
                    "sab": "SABnzbd", "nzbget": "NZBGet", "plex": "Plex", "jellyfin": "Jellyfin", "emby": "Emby"}


def last_run_words(job, info):
    """a job's failed last run as ErrorWords: its stored error in words, or, with no error line, its exit code in
    words ("it stopped without saying why"), the code itself as the exact error"""
    info = info if isinstance(info, dict) else {}
    summ = str(info.get("summary") or "").strip()
    if summ and _QSTOP_RX.match(summ):
        # queue cleaning's SAFETY STOP line: what it wanted and that nothing was removed, the line as the exact error
        return queue_stop_ew(queue_stop_words(summ), summ)
    ns = _NEEDS_SECTIONS_RX.match(summ)
    if ns:
        # no library picked on the media server's card: the job saved nothing, and the ticks on the card fix it
        k = ns.group(1).lower()
        who = PATH_MAP_CLIENTS.get(k, k)
        return ErrorWords("said", f"No {who} library is picked, so it had nothing to read and saved nothing", ".",
                          f"Tick your libraries under Libraries the date fix may change on <a href='/settings?tab="
                          f"integrations&open={k}#int-{k}-libs'>Settings → Integrations → {who}</a>.", summ)
    pm = _NEEDS_PATH_MAP_RX.match(summ)
    if pm:
        # a setting to fill in, not a bug: which client's folders, and the card where they are set
        if pm.group(1) == "storage":
            return ErrorWords("said", "It needs to know where Radarr and Sonarr's folders are inside this container", ".",
                              f"Fill in <a href='{FOLDERS_HREF}'>Settings → General → Folders</a> (Radarr and Sonarr's path "
                              "= this machine's path), and mount those folders read-only in the container.", summ)
        who = PATH_MAP_CLIENTS.get(pm.group(1), pm.group(1))
        return ErrorWords("said", f"It needs to know where {who}'s downloads are inside this container", ".",
                          f"Fill in Folders on <a href='/settings?tab=integrations&open={pm.group(1)}#int-"
                          f"{pm.group(1)}'>Settings → Integrations → {who}</a> ({who}'s path = this machine's path), "
                          "and mount that folder read-only in the container.", summ)
    if summ:
        return error_words(summ, job_error_app(job, summ))
    rc = info.get("rc")
    return ErrorWords("exit", exit_words(rc), " (its log has the last lines).", "",
                      f"exit code {rc}" if rc is not None else "")


def said_mid(text):
    """an error sentence put after "…failed: ": its first word in lower case when it is an ordinary word (a library's
    or an app's name keeps its case)"""
    t = str(text or "")
    return t[0].lower() + t[1:] if re.match(r"(?:It|Something|The|No|A|An)\b", t) else t


# a local connection with no server address, or an appdata folder that isn't there: fixed on General → Connection
_ERR_CONN_SETUP_RX = re.compile(r"connection\.host|connection\.appdata|appdata folder .{0,200}(missing|not found|isn't "
                                r"there)|discovery_url", re.I)
CONN_FIX_HREF = "/settings?tab=general#connection"


# To fix → Mis-scored files: each cause in a few words (the long text is the row's "What it means") and its fix
# (the same names as Mis-scored files' cause menu and folds: one name per cause everywhere)
# the gray line under a cause's heading on Mis-scored files where arrtool's long words start with the heading's own
# (review 7, 8: "No stored release name" twice): the rest of the reason, as its own sentence
MISMATCH_CAUSE_UNDER = {"no_release_name": "Typical of season-pack imports: it scores from the file name only."}
MISMATCH_CAUSE_SHORT = {"scores_as_x264": "name lacks x265/HEVC", "no_release_name": "no stored release name",
                        "name_lacks_group": "name lacks the release group", "no_tier_match": "x265 file matches no rank"}
# To fix → Encodes Radarr/Sonarr holds as Remux (mismatches.json "remux", from the audit; repair-quality on the command
# line)
# To fix → broken imports: the advice for each kind of problem (the first one a file has decides its group)
IMPORT_PROBLEM_FIX = (
    (re.compile(r"^the file is (empty|only [\d.]+ MB for)"), "Press Replace file…: it deletes this file and searches for a "
                                                              "new copy (asks first). What is there can't be played."),
    (re.compile(r"^no runtime"), "Play it: Radarr/Sonarr couldn't read how long it runs. If it doesn't play, "
                                 "Replace file… deletes it and searches for a new copy (asks first)."),
    (re.compile(r"^no audio track"), "Play it: Radarr/Sonarr found no audio track. If it is silent, Replace "
                                     "file… deletes it and searches for a new copy (asks first)."),
    (re.compile(r"^runs \d+ min, expected"), "Play it to the end: it is shorter than its series and its season. If it "
                                            "stops early, Replace file… deletes it and searches for a new copy (asks "
                                            "first). If it really is that short, press Looks fine."),
    (re.compile(r"Mbit/s overall"), "Play a minute of it: it is small for its resolution, which may be fine (a "
                                    "compact x265 encode is). If it is blocky or blurry, Replace file… deletes it and searches "
                                    "for a new copy (asks first). If it is good, press Looks fine."),
    (re.compile(r"^label(?:l)?ed \d+p but"), "Press Replace file… for a real copy (asks first), or Looks fine to keep "
                                        "it. The video is smaller than its label: Radarr/Sonarr counts it as a higher "
                                        "resolution than it is."),
)
IMPORT_FIX_DEFAULT = "Play it. If it is broken, Replace file… deletes it and searches for a new copy (asks first)."
IMPORT_NOT_JUDGED = ("Empty or far too small",)     # nothing to judge there: it can't be played
IMPORT_MAY_BE_FINE = ("Low bitrate", "Shorter than expected")        # the measure alone, never "it is broken"


# each IMPORT_PROBLEM_FIX entry's short name and how bad it is (0 worst): the import check's groups, worst first
IMPORT_PROBLEM_KINDS = ((-1, "Empty or far too small"), (0, "Unreadable"), (1, "No sound"), (4, "Shorter than expected"), (3, "Low bitrate"),
                        (2, "Smaller video than its label"))
IMPORT_KIND_OTHER = (2, "Looks broken another way")
IMPORT_KIND_RANK = {k: r for r, k in IMPORT_PROBLEM_KINDS + (IMPORT_KIND_OTHER,)}
# a kind's fixed code in a group row's id (fix_group_rows): never its words, which may be reworded (N8)
IMPORT_KIND_CODE = {"Empty or far too small": "empty", "Unreadable": "unreadable", "No sound": "nosound", "Shorter than expected": "short",
                    "Low bitrate": "lowrate", "Smaller video than its label": "smallvideo",
                    "Looks broken another way": "other"}


_SHORT_RX = re.compile(r"^runs (\d+) min, expected about (\d+)")
# 1.0.7: the To fix rows filed as fine on their own, each with its reason (shown in the section's Filed as fine fold)
FILED_SHORT_SEASON = ("All {n} episodes of this season run {run}: Sonarr's runtime for this series is probably "
                      "wrong, not the files.")
# the same reason for a row of several seasons of one series (Filed as fine's grouped row): said once, for the series
FILED_SHORT_SERIES = ("All {n} episodes of these {s} seasons run {run}: Sonarr's runtime for this series is probably "
                      "wrong, not the files.")
_FILED_SHORT_RX = re.compile(r"^All (\d+) episodes of this season run (?:about (\d+) min|(\d+) to (\d+) min):")
FILED_OLD_SD = "An SD file from before {year}. SD is common for a title that old."
FILED_ORIG_AUDIO = "The audio is in the title's original language ({orig}), as Radarr/Sonarr says it should be."
FILED_FIRST_TIP = ("{who} is in the file, just not first: one media server setting covers it (the row \"{who} is in "
                   "the file, just not first\" in this section says which).")
FILED_LOOP_REST = ("Rested until {until}: it looped, so the upgrade search skips it for 90 days. Pick a release "
                   "yourself if you care (Interactive Search on its title page).")
# 1.1.1: a health message several apps share (one group row): what to do, for all of them
HEALTH_GROUP_FIX = ("Open each app ↗ (its row below): System → Status shows this message. One cause usually explains "
                    "them all, such as a download client that is down or paused. Fix it, then check again on Apps.")
# 1.1.1 (live check 2026-12-20): some Radarr builds send a health check's untranslated message key instead of its
# words; the words Sonarr sends for the same check, so both apps' rows read the same and group as one
HEALTH_RAW_MESSAGES = {
    "DownloadClientStatusCheckAllClientMessage": "All download clients are unavailable due to failures",
    "IndexerStatusCheckAllClientMessage": "All indexers are unavailable due to failures",
}


def health_message(msg):
    """a health check's message as words: an untranslated key (HEALTH_RAW_MESSAGES) becomes the sentence it stands
    for; anything else stays as it is"""
    m = str(msg or "").strip()
    return HEALTH_RAW_MESSAGES.get(m, m)


# 1.1.1: Replaced with worse's row for a file that only lost to a legacy import label (loop_kind "legacy")
FILED_LOOP_LEGACY = ("Probably fine: the file it replaced had no release group, so its score came only from the label "
                     "Optimizearr gave it. No real downgrade.")


def orig_audio_fine(grp):
    """the original language of every file of an Audio language row (import-check's "orig") when the audio the row
    is about is in it, as the arr says it should be: every known track of a "no track in" file, or the track a
    player starts with; else "" (an older report without "orig" is never filed)"""
    origs = {str(x.get("orig") or "") for x, _, _, _ in grp}
    orig = next(iter(origs)) if len(origs) == 1 else ""
    if orig not in arrtool.ISO639_2:
        return ""
    ok = arrtool._lang_set([orig])
    for x, _, _, _ in grp:
        for p_ in [t for t in _strs(x.get("problems")) if LANG_RX.search(t)]:
            m, f = _LANG_MISSING_RX.match(p_), _LANG_FIRST_RX.match(p_)
            if m:
                known = [c for c in m.group(1).split("/") if c and c not in arrtool.UNKNOWN_LANG]
                if not known or not all(arrtool._lang_hit([c], ok) for c in known):
                    return ""
            elif not (f and arrtool._lang_hit([f.group(2)], ok)):
                return ""
    return orig


def import_filed_rows(ic):
    """the import check's "runs N min" rows a second measurement filed as fine (1.0.8: integrity-scan's ffprobe or
    the media server reads the file full length, so the arr's stored runtime is what's wrong), as add()'s arguments:
    each shown under Filed as fine with its note, never counted, never hidden without a word"""
    out = []
    ic = ic if isinstance(ic, dict) else {}
    for n, v in sorted((ic.get("instances") or {}).items() if isinstance(ic.get("instances"), dict) else []):
        for r in (v.get("filed") or []) if isinstance(v, dict) and isinstance(v.get("filed"), list) else []:
            if not isinstance(r, dict) or not str(r.get("note") or "").strip():
                continue
            fid = r.get("file_id") or r.get("file")
            out.append(dict(area="import", lib=n, ident=f"{fid}:runtime", what=_title(r),
                            detail=str(r.get("problem") or "")[:300], filed=str(r["note"])[:400],
                            fix="Rescan files on its title page updates the runtime Radarr/Sonarr stored.",
                            why=[f"File: {r.get('file')}"] if r.get("file") else None,
                            link=title_href(n, r["item_id"]) if _int(r.get("item_id")) > 0 else None,
                            igroup="Shorter than expected"))
    return out


def looked_words(x, app, season=False, held=""):
    """1.3.0 (opt-BEST): what the upgrade search found since the last better copy, in one or two sentences (x:
    arrtool.searches_since_better), "" when that isn't known. It says what Radarr or Sonarr took: a search never tells what
    there is. season: its searches are for the whole season. held: why the search leaves the file alone, in plain words"""
    if not isinstance(x, dict) or not isinstance(x.get("n"), int):
        return ""
    if x.get("unread"):
        return "What the searches for a better copy found can't be read: the file with their results doesn't open."
    who, of = APP_NAMES.get(app, "Radarr/Sonarr"), " for this season" if season else ""

    def day(at):
        d = local_dt(at)
        return f"{d:%B} {d.day}, {d.year}" if d else "a day that isn't known"
    n, out = x["n"], []
    if x.get("lost"):
        out.append(f"A search on {day(x['lost'])} grabbed a copy, but the download never came in.")
    if n:
        # the newest one's day: how old the answer is
        out.append(f"{who} took no better copy in " + (f"{n:,} searches{of} since {day(x.get('since'))}, the last on {day(x.get('last'))}."
                                                       if n > 1 else f"the one search{of} on {day(x.get('since'))}."))
        if str(x.get("open") or "") > str(x.get("last") or ""):
            out.append(f"How the search on {day(x['open'])} ended isn't known.")
    if not out and held:
        out.append(f"The upgrade search leaves this file alone: {held.rstrip('.')}.")
    if not out and x.get("open"):
        out.append(f"The upgrade search looked for a better copy on {day(x['open'])}. How that ended isn't known.")
    # not "never searched": the results are kept RESULTS_KEEP_DAYS, and one from before they were is in none of them
    return " ".join(out) or ("No search for a better copy is noted" + (" since this one came in." if x.get("new") else "."))


def old_sd_filed(app, r, problems):
    """why a row of the import check is filed as fine for its age (arrtool.old_sd_file), with what the upgrade search found;
    None for a row that isn't. A copy that was grabbed and never came in is no reason to file it: there was one the app
    wanted. A report from before 1.3.0 says nothing of the searches"""
    x = r.get("looked") if isinstance(r.get("looked"), dict) else {}
    if not arrtool.old_sd_file(problems, r.get("year")) or x.get("lost"):
        return None
    said = looked_words(x, app, app == "sonarr", why_words(x["held"])[0] if x.get("held") else "")
    return FILED_OLD_SD.format(year=arrtool.OLD_SD_YEAR) + (" " + said if said else "")


IMPORT_FOLD_MIN = 3          # a season with this many "shorter than expected" episodes is one row


def import_fold_slack(mins):
    """how far an episode's runtime may be from the season's middle one and still fold with it: 3 min, or 10%"""
    return max(3, round(mins * 0.1))


def fold_short_seasons(broken):
    """the import check's rows -> (rows left as they are, [(library, series key, season, rows)]): a season with
    IMPORT_FOLD_MIN or more episodes flagged only as shorter than the series says, all running about the same
    (import_fold_slack of the middle one), is one row ("all 9 run about 25 min"), not one Replace file… per episode;
    an episode far from the rest stays a row of its own. Rows from an older version flagged whole seasons
    this way (1.2)"""
    groups = collections.OrderedDict()
    for x in broken:
        n, r, other, _ = x
        if len(other) == 1 and _SHORT_RX.match(str(other[0])) and isinstance(r.get("season"), int) \
                and not isinstance(r.get("season"), bool):
            key = r.get("item_id") if isinstance(r.get("item_id"), int) and not isinstance(r.get("item_id"), bool) \
                else str(r.get("title") or "?")[:200]
            groups.setdefault((n, key, r["season"]), []).append(x)
    fold = {}
    for k, v in groups.items():
        # only episodes that run about the same: a season of 25-minute episodes is the series' runtime being off;
        # one that runs 5 min among them is cut short and keeps its own row (and its Replace file…)
        mins = sorted(int(_SHORT_RX.match(str(x[2][0])).group(1)) for x in v)
        mid = mins[len(mins) // 2]
        same = [x for x in v if abs(int(_SHORT_RX.match(str(x[2][0])).group(1)) - mid) <= import_fold_slack(mid)]
        if len(same) >= IMPORT_FOLD_MIN:
            fold[k] = same
    inside = {id(x) for v in fold.values() for x in v}
    return [x for x in broken if id(x) not in inside], [(k[0], k[1], k[2], v) for k, v in fold.items()]


def import_problem_kind(probs):
    """(rank, short name) of a broken-import row's kind, by its first problem: the order the groups are listed in"""
    first = str((probs or [""])[0])
    return next((IMPORT_PROBLEM_KINDS[k] for k, (rx, _) in enumerate(IMPORT_PROBLEM_FIX) if rx.search(first)),
                IMPORT_KIND_OTHER)


def season_list_words(seasons, limit=8):
    """a series' seasons as a row names them: "Specials, S1, S2" (season 0 is Specials), "+N more" past limit"""
    ss = [x for x in seasons or [] if isinstance(x, int) and not isinstance(x, bool) and x >= 0]
    words = ["Specials" if x == 0 else f"S{x}" for x in ss[:limit]]
    return ", ".join(words) + (f", +{len(ss) - limit} more" if len(ss) > limit else "")


def import_problem_fix(probs):
    """a broken-import row's advice, by its first problem"""
    first = str((probs or [""])[0])
    return next((fix for rx, fix in IMPORT_PROBLEM_FIX if rx.search(first)), IMPORT_FIX_DEFAULT)


REMUX_MEANS = ("Radarr/Sonarr reads the title tag inside the MKV when it imports, and an encode made from a Remux often "
               "keeps the source's title. The file then counts as a Remux: it scores as one, and the upgrade search "
               "treats it as one, although the grab and the file name say BluRay or WEB. The Remux tag is "
               "Radarr/Sonarr's label for the file, not what the file is. A file renamed since may carry the word in its name "
               "too.")
REMUX_FIX = ("Press Fix the label… to set each file's quality to what it is and rename it. It lists the files and asks "
             "first. Or leave them: they are labeled Remux by mistake, but they play fine and only score as a Remux.")
REMUX_FIX_NO = ("Safe to leave as they are: these files are labeled Remux by mistake, but they play fine and only score "
                "as a Remux. No Fix the label… here: ")
# the Command line fold under an area's advice: what the command does, its flags and config keys (never in the advice)
FIX_CMD_FOLD = {
    "mislabeled-remux": "It lists each file first and changes nothing. With --apply it sets each file's quality alone "
                        "(BluRay or WEB at its resolution) and renames those files. repair-quality --undo JOURNAL puts "
                        "them back. On a Read only library (or a rename-only one without Quality label fix ticked on "
                        "Settings → Libraries → Read only libraries) it only reports.",
}
# remux_mislabel()'s reason that carries the release name (arrtool): the name is said on its own line
_REMUX_REL_RX = re.compile(r"^the release name doesn't say Remux: (.*)\Z", re.S)


def fix_cmd_html(area, cmd, note="run on the server"):
    """a row's or an area's command: as it is, or for an area in FIX_CMD_FOLD folded under "Command line" with what
    it does"""
    if not cmd:
        return ""
    c = cmd_block(cmd, note)
    if area in FIX_CMD_FOLD:
        return (f"<details class=hcmd><summary>Command line</summary>{c}<p class=mut>{prose_html(FIX_CMD_FOLD[area])}"
                "</p></details>")
    return c
MISMATCH_CAUSE_FIX = {
    # §9.3: said once per row, so short; Rename… shows the new names before anything changes (the … says so)
    "scores_as_x264": "Rename these files so their name carries x265: Rename… on the row, or the Naming fix for the "
                      "rest.",
    "name_lacks_group": "Rename these files so their name carries the release group: Rename… on the row, or the "
                        "Naming fix for the rest.",
    "no_release_name": "Press Rename… on the row: it puts the group and codec in the file name, which is what "
                       "Sonarr scores these by.",
    "no_tier_match": "Place the group in a rank (Ladder → Groups, then Changes). If you applied changes since the audit, run it "
                     "again first (Check again on Mis-scored files). Renaming won't help: these names already carry the "
                     "codec and the group.",
}
# the same causes when the row has no Rename… (the names already carry the group and codec, or the library can't be
# renamed from the page): what helps instead, in G1's words on Mis-scored files (round 26, D3)
MISMATCH_NO_RENAME_FIX = {
    "scores_as_x264": "Rename these files so their name carries x265: the Naming fix does it for the libraries it "
                      "covers (it shows the new names and asks first). Or leave them: they still play fine.",
    "name_lacks_group": "Rename these files so their name carries the release group: the Naming fix does it for the "
                        "libraries it covers (it shows the new names and asks first). Or leave them: they still play "
                        "fine.",
    # review 6 (F2 3): the row's "What it means" already says there is no stored release name: not said twice
    "no_release_name": "Open the title (each one named on the row) and use Replace file… there, or leave them: they "
                       "still play fine. Renaming won't help.",
}
FIX_TITLES_SHOWN = 3          # a mis-scored row names up to this many titles; past it, the first two and "+N more"


def mismatch_row_titles(n, cause, rows):
    """a To fix mis-scored row's titles, by name: [[library, arr id or 0, words], …] once per title (a series: per
    season), at most FIX_TITLES_SHOWN, then ["", 0, "+N more"] when there are more"""
    seen = []
    for x in rows if isinstance(rows, list) else []:
        if not isinstance(x, dict) or x.get("cause") != cause:
            continue
        season = x.get("season") if isinstance(x.get("season"), int) and not isinstance(x.get("season"), bool) else None
        t = [n, _int(x.get("item")) if _int(x.get("item")) > 0 else 0,
             title_words(x.get("title"), x.get("year"), season)]
        if t not in seen:
            seen.append(t)
    if len(seen) > FIX_TITLES_SHOWN:
        return seen[:2] + [["", 0, f"+{len(seen) - 2} more"]]
    return seen


def fix_titles_html(i, libs=None, frm=None):
    """a row's titles (mismatch_row_titles) as links to their title pages, joined by commas; "" when it has none"""
    ts = i.get("titles") if isinstance(i.get("titles"), list) else []
    parts = []
    for t in ts:
        if not (isinstance(t, (list, tuple)) and len(t) == 3):
            continue
        lib_, item_, words = t
        parts.append(title_link(words, lib_, item_, libs, frm=frm) if lib_ and _int(item_) > 0 else _e(words))
    return ", ".join(parts)


def fix_advice_html(text):
    """a To fix row's or area's advice as running text (prose_html), with "the Naming fix" a link to it (round 26,
    D4) and each Settings place it names a link there, as on Status (M11: "Settings → Keys", "Settings → Rules →
    Queue cleaning rules"; the fixed addresses of settings_links_html, once each)"""
    return Html(settings_links_sub(prose_html(text).replace("the Naming fix", "the <a href='/naming'>Naming fix</a>",
                                                                1)))


# 1.0.5 (D105): where the read-only libraries' exceptions are set, as advice names it (a link there)
RO_EXCEPTIONS_PLACE = "Settings → Libraries → Read only libraries"


# x265 file matches no rank, when some of its names lack the codec (arrtool's cause only says the group is in the
# name): renaming fixes those, not the rest
MISMATCH_NO_RANK_MIXED_FIX = (
    "Press Rename… on their row in Mis-scored files for the names that lack the codec. The rest already carry the codec and "
    "the group, so renaming won't help them. If you applied changes since the audit, run it again first (Check again on "
    "Mis-scored files). A file still listed after that needs its group placed in a rank (Ladder → Groups, then Changes).")


def no_rank_split(rows):
    """(names that carry the codec and the group, rows) among a cause's rows: how many renaming can't help"""
    rows = [x for x in rows or [] if isinstance(x, dict)]
    return sum(1 for x in rows if name_has_group_codec(x)), len(rows)


# an open problem's key -> the To fix area whose rows it sums up (when that area has rows, the problem row goes)
PROBLEM_AREA = {"drift found": "drift", "fleet problems": "health", "upgrade loops": "loops",
                "new release groups": "newgroups"}
_ONE_FILE_WORDS = (("Rename these files so their name carries", "Rename this file so its name carries"),
                   ("these names already carry", "this name already carries"), ("Sonarr scores these by",
                                                                                 "Sonarr scores it by"),
                   ("Or leave them: they still play fine", "Or leave it: it still plays fine"),
                   ("or leave them: they still play fine", "or leave it: it still plays fine"),
                   ("renaming won't help them", "renaming won't help it"), ("the Naming fix for the rest", "the Naming "
                                                                            "fix"))


def one_file_fix(text):
    """a mis-scored row's advice for a single file: "Rename this file so its name carries x265" (G1, nice to have 12)"""
    t = str(text or "")
    for a, b in _ONE_FILE_WORDS:
        t = t.replace(a, b)
    return t


MISMATCH_FIX_DEFAULT = ("Open Mis-scored files: each row has Rename…, and the Naming fix renames the rest in the "
                        "libraries it covers.")


