#!/usr/bin/env python3
"""Write config/schema/instances.schema.json and config/schema/overlay.schema.json (JSON Schema draft 2020-12) from
what arrtool's and service.py's own validation accept: the known top-level, instance, feature, decision, sweep and
service keys, the app and mode values, and the "schema": 1 both files declare. Keys starting with "_" are comments
and always allowed. The schemas describe the shape only: arrtool's checks (ladders that exist, tiers it knows, the
service block's values) still run when the config loads.

    python3 tools/gen_schemas.py            # rewrite the two files
    python3 tools/gen_schemas.py --check    # exit 1 when they are out of date (tests/test_viewer_rollback.py runs this)

Editors that read "$schema" can point at these files by hand; the shipped examples don't carry a "$schema" key,
because arrtool refuses unknown top-level keys."""
import json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402

OUT = os.path.join(ROOT, "config", "schema")
DRAFT = "https://json-schema.org/draft/2020-12/schema"
COMMENT = {"^_": {}}
STR, BOOL, OBJ = {"type": "string"}, {"type": "boolean"}, {"type": "object"}
STRS = {"type": "array", "items": {"type": "string"}}
ENV = {"type": "string", "pattern": "^" + T._ENV_NAME.pattern.lstrip("^").replace("\\Z", "$")}
POSNUM = {"type": "number", "exclusiveMinimum": 0}

# the types arrtool checks for these keys; every other known key is described as "any value"
INSTANCE_TYPES = {"app": {"enum": ["radarr", "sonarr"]}, "mode": {"enum": ["tiered", "ladder", "protect", "addon"]},
                  "ladder": STR, "tiers": STRS, "url": STR, "discovery_url": STR, "api_key_env": STR,
                  "primary": BOOL, "rename": BOOL, "quality_profiles": OBJ, "quality_sizes": OBJ, "naming": None,
                  "delay_profiles": {"type": "array"}, "release_profiles": {"type": "array"},
                  "score_profiles": STRS, "keep_formats": STRS, "zero_formats": STRS, "uhd": BOOL, "archived": BOOL,
                  "lo_label_cap": {"type": "integer", "minimum": 1, "maximum": T.LO_LABEL_CAP_MAX},
                  "custom_formats": {"type": "array", "maxItems": 50, "items": {
                      "type": "object", "required": ["name", "score", "specifications"],
                      "properties": {"name": STR, "score": {"type": "integer", "minimum": -10000, "maximum": 10000},
                                     "includeCustomFormatWhenRenaming": BOOL,
                                     "specifications": {"type": "array", "minItems": 1, "maxItems": 20}}}},
                  "custom_tiers": {"type": "array", "maxItems": T.CUSTOM_TIERS_MAX, "items": {
                      "type": "object", "required": ["name", "groups", "score"],
                      "properties": {"name": STR, "groups": {"type": "array", "minItems": 1,
                                                             "maxItems": T.CUSTOM_TIER_GROUPS_MAX, "items": STR},
                                     "score": {"type": "integer", "minimum": T.CUSTOM_TIER_SCORE_RANGE[0],
                                               "maximum": T.CUSTOM_TIER_SCORE_RANGE[1]},
                                     "codec": {"enum": list(T.CUSTOM_TIER_CODECS)}}}},
                  "verify_cases": {"type": "array", "items": {
                      "type": "object", "required": ["title"], "additionalProperties": False,
                      "properties": {"title": STR, "must": STRS, "not": STRS, "_why": {}}}}}
TOP_TYPES = {"schema": {"const": 1}, "state_dir": STR, "instances": None, "service": None, "decisions": None,
             "sweep": None, "connection": None, "ladders": {"type": "object", "additionalProperties": STRS},
             # several servers of one app (arrtool.LIST_OK_SECTIONS): one object, or a list of them
             **{b: {"type": ["object", "array"]} for b in sorted(T.LIST_OK_SECTIONS)}}


def closed(keys, types=None):
    """an object that takes only these keys (and "_" comments)"""
    types = types or {}
    return {"type": "object", "properties": {k: types.get(k, {}) for k in sorted(keys)}, "patternProperties": COMMENT,
            "additionalProperties": False}


# decisions.naming and an instance's own "naming": file formats, folder formats, the media-server preset
NAMING = closed(T.NAMING_KEYS, dict({k: STR for k in T.NAMING_KEYS}, preset={"enum": list(T.NAMING_PRESETS)}))
INSTANCE_TYPES["naming"] = NAMING


def instances_schema():
    inst = closed(T.KNOWN_INSTANCE_KEYS, dict(INSTANCE_TYPES, features=closed(T.KNOWN_FEATURES, {"file_marker": BOOL})))
    inst["required"] = ["app", "mode"]
    inst["allOf"] = [{"if": {"properties": {"mode": {"const": "tiered"}}, "required": ["mode"]},
                      "then": {"required": ["ladder"]}},
                     {"if": {"properties": {"mode": {"const": "ladder"}}, "required": ["mode"]},
                      "then": {"required": ["tiers"]}}]
    props = {}
    for k in sorted(T.KNOWN_CONFIG_KEYS):
        props[k] = TOP_TYPES.get(k) or OBJ
    props["instances"] = {"type": "object", "additionalProperties": {"$ref": "#/$defs/instance"},
                          "propertyNames": {"pattern": "^" + T.INSTANCE_NAME_RX.pattern.replace("\\Z", "$"),
                                            "not": {"pattern": "\\.\\."}}}
    props["decisions"] = closed(T.KNOWN_DECISIONS, {"naming": NAMING})
    # sweep.lanes: searches a day per lane (sweep_extras_check also checks 0 to SWEEP_LANE_MAX): 0 is off, null no cap
    # (own_score always has a number)
    lane = {"type": ["integer", "null"]}
    props["sweep"] = closed(T.KNOWN_SWEEP_KEYS, {"lanes": closed(T.LANE_ORDER, {k: {"type": "integer"} if k == T.OWN_SCORE else lane for k in T.LANE_ORDER}),
                                                 "lane_exclude_tags": closed(T.LANE_ORDER, {k: STRS for k in
                                                                                            T.LANE_ORDER}),
                                                 "skip_file_only": BOOL, "wait_while_watching": BOOL,
                                                 # 1.2.0: library -> a score: files under it are searched (own_score)
                                                 "own_score_under": {
                                                     "type": "object", "patternProperties": {"^_": {}},
                                                     "additionalProperties": {"type": "integer",
                                                                              "minimum": -T.OWN_SCORE_LIMIT,
                                                                              "maximum": T.OWN_SCORE_LIMIT}},
                                                 # 1.2.9: library -> hold its files with HDR / lossless sound back from every upgrade search
                                                 **{k: {"type": "object", "patternProperties": {"^_": {}},
                                                        "additionalProperties": BOOL} for k in T.SWEEP_HOLDS.values()},
                                                 # 1.1.1: the upgrade search's guards, on unless false
                                                 **{k: BOOL for k in T.SWEEP_GUARD_KEYS.values()},
                                                 # 1.1.2: library -> 0..9, higher searched first in each turn
                                                 "library_priority": {
                                                     "type": "object", "patternProperties": {"^_": {}},
                                                     "additionalProperties": {"type": "integer", "minimum": 0,
                                                                              "maximum": T.SWEEP_PRIORITY_MAX}}})
    props["service"] = closed(S.SERVICE_KEYS, {"port": {"type": "integer"}, "token_for": {"enum": ["post", "all"]},
                                               "ui_theme": {"enum": sorted(S.UI_THEMES)}, "bind": STR,
                                               "allowed_hosts": STRS, "jobs": OBJ, "update_check": {"type": "boolean"},
                                               "secure_cookies": {"type": "boolean"},
                                               "fetch_metadata_gate": {"enum": list(S.FETCH_GATE_MODES)},
                                               "confirm_dialog": {"type": "boolean"},
                                               "lookup_worker": {"type": "boolean"},
                                               "url_base": {"type": "string",
                                                            "pattern": "^" + S.URL_BASE_RX.pattern.replace("\\Z", "$")}})
    # the confirm dialog only with fetch_metadata_gate enforce (service_config refuses it otherwise)
    props["service"]["allOf"] = [{"if": {"properties": {"confirm_dialog": {"const": True}},
                                         "required": ["confirm_dialog"]},
                                  "then": {"properties": {"fetch_metadata_gate": {"const": "enforce"}},
                                           "required": ["fetch_metadata_gate"]}}]
    # the download clients other than qBittorrent: arrtool's DL_CLIENT_KEYS (dl_client_conf_errors checks the rest:
    # rTorrent's scgi:// takes a port and no login)
    for kind, keys in sorted(T.DL_CLIENT_KEYS.items()):
        schemes = "https?|HTTPS?" + ("|scgi|SCGI" if kind == "rtorrent" else "")
        url = {"type": "string", "pattern": f"^({schemes})://[^/\\s]+"}
        props[kind] = closed(keys, {"url": url, "user_env": ENV, "pass_env": ENV, "timeout": POSNUM, "days": POSNUM,
                                    "stuck_hours": POSNUM, "torrent_roots": STRS, "writes": {"type": "boolean"},
                                    "path_map": {"type": "object", "patternProperties": COMMENT,
                                                 "additionalProperties": STR}})
        props[kind]["required"] = ["url"]
        if kind in T.LIST_OK_SECTIONS:
            # several servers: one block, or a list of them each with its own name (arrtool.block_confs)
            props[kind]["properties"]["name"] = {"type": "string",
                                                 "pattern": "^" + T.SERVER_NAME_RX.pattern.replace("\\Z", "$")}
            props[kind] = {"oneOf": [props[kind], {"type": "array", "minItems": 1, "items": props[kind]}]}
    # 1.0.7: Keep it fixed, one true/false switch per kind of fix (arrtool.keep_fixed_conf_errors)
    props["keep_fixed"] = closed(T.KEEP_FIXED_SWITCHES, {k: {"type": "boolean"} for k in T.KEEP_FIXED_SWITCHES})
    props["connection"] = {"type": "object", "properties": {"method": {"enum": ["static", "local", "ssh-discovery"]}}}
    return {"$schema": DRAFT, "$id": "instances.schema.json", "title": "Optimizearr config (instances.json)",
            "description": "Generated by tools/gen_schemas.py from arrtool's known keys. Keys starting with _ are "
                           "comments.",
            "type": "object", "required": ["schema", "instances"], "properties": props,
            "patternProperties": COMMENT, "additionalProperties": False, "$defs": {"instance": inst}}


def overlay_schema():
    ident = {"type": ["integer", "null"]}
    entry = {"type": "object", "required": ["title"],
             "properties": {"title": STR, "year": ident, "tvdbId": ident, "tmdbId": ident}}
    block = {"type": "object", "properties": {"variants": {"type": "object", "additionalProperties": {
        "type": "array", "items": {"$ref": "#/$defs/entry"}}}}}
    return {"$schema": DRAFT, "$id": "overlay.schema.json", "title": "Optimizearr per-title lists (overlay.json)",
            "description": "Generated by tools/gen_schemas.py. Keep / Efficient (and other variant) lists per "
                           "instance, keyed by title + year, pinned by tvdbId / tmdbId.",
            "type": "object", "required": ["schema", "instances"],
            "properties": {"schema": {"const": 1}, "instances": {"type": "object", "additionalProperties": block}},
            "patternProperties": COMMENT, "additionalProperties": False, "$defs": {"entry": entry}}


def rendered():
    return {name: json.dumps(fn(), indent=1, sort_keys=False) + "\n"
            for name, fn in (("instances.schema.json", instances_schema), ("overlay.schema.json", overlay_schema))}


def main(argv):
    stale = []
    for name, text in rendered().items():
        path = os.path.join(OUT, name)
        try:
            with open(path, encoding="utf-8") as fh:
                same = fh.read() == text
        except OSError:
            same = False
        if same:
            continue
        stale.append(name)
        if "--check" not in argv:
            os.makedirs(OUT, exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
    if "--check" in argv and stale:
        print("out of date: " + ", ".join(stale) + " (run python3 tools/gen_schemas.py)")
        return 1
    print(("wrote " if stale else "up to date: ") + ", ".join(stale or sorted(rendered())))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
