#!/usr/bin/env python3
"""
service.py - runs the hands-off parts of arrtool.py on a schedule and serves the status page
(it reads by default; anything it changes needs a login and a confirm).

    python3 service.py --config /config/instances.json

Jobs (verify, drift, audit, groups-report, repair-imports, queue-clean, upgrade-report, import-check, trash-watch,
dict-watch, search-report, requests-audit, usenet-audit, and weekly hdr-audit, group-audit, sub-audit,
storage-audit and watch-audit) run
as `arrtool.py <cmd>` subprocesses, one at a time.
The upgrade search, when enabled, is one long `arrtool.py sweep --apply`, restarted after it ends cleanly and left stopped
(with an alert) when it ends on an error. Nightly verify first asks the upgrade search to stop (sweep.stop), waits for it,
and only restarts it if verify passed.

Nothing scheduled applies format or profile changes, renames or restores; the page's Apply button applies a plan it
has just shown, behind the login and a confirm page (docs/write-gates.md, "Formats and profiles"). The scheduled writers are the upgrade search,
repair-imports and queue-clean, each only after the owner turns it on in the config (queue-clean's `apply`, which the
service holds back while the config can't be read or the last verify failed). The page is for the LAN; set
OPTIMIZEARR_TOKEN to protect it when it is reachable from elsewhere. plex-addedat also writes, to Plex only (its
date-added fixes) and leaving-soon (its "Leaving Soon" collection), once turned on; they and repair-imports are held
while the config can't be read. The page's other writes are "Stop sweep after this batch", staging edits in /config/pending/ and queueing a plan (it only reads).

Standard library only, like arrtool.py.
"""
import argparse, ast, collections, contextlib, copy, csv, datetime, errno, gc, hashlib, html, http.server, ipaddress, json, os, pickle, re, shlex, shutil, signal, subprocess, sys
import base64, concurrent.futures, gzip, hmac, inspect, io, itertools, posixpath, secrets, socket, stat, tempfile, threading, time, traceback, types, unicodedata, urllib.parse, urllib.request

if __name__ == "__main__" and sys.version_info < (3, 14):    # arrtool.MIN_PYTHON; an import gets arrtool's own refusal
    print("STOP: Optimizearr can't start: it needs Python 3.14 or newer, and this is Python %d.%d.%d"
          % tuple(sys.version_info[:3]), file=sys.stderr)
    sys.exit(3)

if __name__ == "__main__" and hasattr(signal, "pthread_sigmask"):    # a stop while this loads waits for main()'s handlers
    signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGTERM, signal.SIGINT})

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import arrtool  # noqa: E402
import statedb  # noqa: E402  the state database (1.1.0): Find's title index; every call falls back to the files
import importlib.machinery  # noqa: E402  _load_part: each part's compiled .pyc, as an import uses its own


# 1.1.0: the code lives in service_parts/, one file per area of the page, run in the order of the _load_part lines below
# into this module's own namespace. It stays one module: service.X, mock.patch("service.X") and a pickle reach every
# part as before, a traceback names the part's file and line, and each part loads from its .pyc the way an imported
# module does (the image compiles them at build time). tests/_testenv.service_source() joins them back into one text.
def _load_part(name):
    path = os.path.join(HERE, "service_parts", name + ".py")
    exec(importlib.machinery.SourceFileLoader("service_parts." + name, path).get_code("service_parts." + name),
         globals())


_load_part("01_helpers")
_load_part("01_push_retry")
_load_part("02_service")
_load_part("03_page_shell")
_load_part("04_ranks_organize")
_load_part("05_nav_style_script")
_load_part("06_status_fix")
_load_part("07_help_tasks")
_load_part("08_setup_wizard")
_load_part("08_wizard_library")
_load_part("09_changes")
_load_part("09_space")
_load_part("09_storage_copies")
_load_part("10_queue_storage")
_load_part("11_apps")
_load_part("12_title_ranks_profiles")
_load_part("13_history_activity")
_load_part("13_language_list")
_load_part("14_settings")
_load_part("15_settings_connection")
_load_part("16_apps_recommendations")
_load_part("17_media_servers")
_load_part("18_settings_libraries")
_load_part("19_ui_extras")
_load_part("20_handler")
_load_part("21_server")
_load_part("22_report_words")
_load_part("23_main")
_load_part("24_ladder_editor")


if __name__ == "__main__":
    sys.exit(main())
