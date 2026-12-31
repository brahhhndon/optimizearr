"""deploy/: the Helm chart and the plain manifests stay locked down, agree with each other, and match the image."""
import json, os, re, subprocess, sys, tempfile, textwrap, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _testenv  # noqa: E402,F401  each test starts clean (tests/_testenv.py)
import arrtool as T  # noqa: E402
import service as S  # noqa: E402

CHART = os.path.join(ROOT, "deploy", "helm", "optimizearr")
PLAIN = os.path.join(ROOT, "deploy", "kubernetes", "optimizearr.yaml")


def read(*p):
    with open(os.path.join(*p), encoding="utf-8") as fh:
        return fh.read()


def top_keys(text):
    """the top-level keys of a simple YAML file (values.yaml): stdlib only, no YAML parser"""
    return {m.group(1) for m in re.finditer(r"^([A-Za-z][A-Za-z0-9]*):", text, re.M)}


class InstallCommand(unittest.TestCase):
    def test_every_docker_run_gives_the_service_time_to_stop(self):
        """docker's own 10 s would cut an upgrade search's batch short (S16-2)"""
        docs = {"README.md": read(ROOT, "README.md")}
        docs.update((f, read(ROOT, "docs", f)) for f in sorted(os.listdir(os.path.join(ROOT, "docs"))) if f.endswith(".md"))
        found = [(f, c) for f, t in docs.items() for c in re.findall(r"(?m)^\s*docker run -d(?:.*\\\n)*.*", t)]
        self.assertTrue(found)
        for f, c in found:
            self.assertIn("--stop-timeout 70", c, f)


class DeployTests(unittest.TestCase):
    def setUp(self):
        self.dep = read(CHART, "templates", "deployment.yaml")
        self.values = read(CHART, "values.yaml")
        self.plain = read(PLAIN)

    def test_chart_app_version_is_the_tool_version(self):
        self.assertIn(f'appVersion: "{T.VERSION}"', read(CHART, "Chart.yaml"))
        self.assertIn(f"image: ghcr.io/brahhhndon/optimizearr:v{T.VERSION}", self.plain)
        self.assertIn("repository: ghcr.io/brahhhndon/optimizearr", self.values)

    def test_both_are_locked_down(self):
        for name, text in (("chart", self.dep), ("manifests", self.plain)):
            for want in ("runAsNonRoot: true", "readOnlyRootFilesystem: true", "allowPrivilegeEscalation: false",
                         'drop: ["ALL"]', "type: RuntimeDefault", "automountServiceAccountToken: false",
                         "replicas: 1", "type: Recreate", "terminationGracePeriodSeconds: 70",
                         "mountPath: /config", "mountPath: /tmp", "path: /healthz", "containerPort: 8484",
                         '"--config", "/config/instances.json"'):
                self.assertIn(want, text, f"{name}: {want}")
            self.assertNotIn("privileged: true", text)
            self.assertNotIn("hostNetwork", text)
            self.assertEqual(text.count("path: /healthz"), 3, name)     # startup, liveness, readiness
            # liveness (and startup) never fail on a config edit that can't be read: that would crash-loop the pod
            # nor readiness: a NotReady pod leaves its Services, taking the page that shows the error (and the
            # Cloudflare cache) offline with it
            self.assertEqual(text.count("path: /healthz?live=1"), 3, name)
            ready = text.split("readinessProbe:")[1].split("\n")
            self.assertIn("path: /healthz?live=1", ready[2])
        # the image's own HEALTHCHECK is a liveness check too: an autoheal container restarting on a bad config
        # edit would stop at start and crash-loop the same way
        self.assertIn("/healthz?live=1\"", read(ROOT, "Dockerfile"))

    def test_plain_manifests_match_chart_defaults(self):
        for key in ("runAsUser", "runAsGroup", "fsGroup"):
            self.assertIn(f"{key}: 1000", self.values)
            self.assertIn(f"{key}: 1000", self.plain)
        self.assertIn("size: 1Gi", self.values)
        self.assertIn("storage: 1Gi", self.plain)
        self.assertEqual(self.plain.count("\n---\n"), 2)                # PVC, Deployment, Service
        for kind in ("PersistentVolumeClaim", "Deployment", "Service"):
            self.assertIn(f"kind: {kind}\n", self.plain)

    def test_every_value_the_templates_use_exists(self):
        keys = top_keys(self.values)
        used = set()
        for f in os.listdir(os.path.join(CHART, "templates")):
            used |= set(re.findall(r"\.Values\.([A-Za-z]+)", read(CHART, "templates", f)))
        self.assertEqual(used - keys, set())
        self.assertEqual(keys - used, set(), "values.yaml keys no template reads")

    def test_no_secret_in_values_and_risky_parts_off(self):
        self.assertNotRegex(self.values, r"(?i)api_?key\s*:\s*\S|token\s*:\s*\S|password\s*:\s*\S")
        self.assertRegex(self.values, r"(?m)^ingress:\n  enabled: false$")
        self.assertRegex(self.values, r"(?m)^media:\n  enabled: false$")
        self.assertRegex(self.values, r"(?m)^  readOnly: true$")
        self.assertRegex(self.values, r"(?m)^  cfcache: false$")
        self.assertIn("helm.sh/resource-policy: keep", read(CHART, "templates", "pvc.yaml"))

    def test_one_set_of_assistant_rules(self):
        # no CLAUDE.md, so Claude Code reads AGENTS.md like every other assistant; CONTRIBUTING points there
        self.assertFalse(os.path.lexists(os.path.join(ROOT, "CLAUDE.md")))
        self.assertIn("Working on the code", read(ROOT, "CONTRIBUTING.md"))
        self.assertNotIn('AGENTS.md, "Apply from the page"', _testenv.service_source())

    def test_one_version_for_the_image(self):
        import cfcache
        self.assertEqual(cfcache.VERSION, T.VERSION)
        self.assertGreaterEqual(tuple(map(int, T.VERSION.split("."))), (1, 0, 0))   # public versions count from 1.0.0
        self.assertRegex(read(CHART, "Chart.yaml"), r"(?m)^version: \d+\.\d+\.\d+$")

    def test_no_version_release_while_private(self):
        wf = read(ROOT, ".github", "workflows", "image.yml")
        gate, inspect = wf.find("github.event.repository.private"), wf.find("imagetools inspect")
        self.assertTrue(0 < gate < inspect)          # checked before :v<ver> and the release are added

    def test_a_missing_release_is_made_even_when_the_tag_exists(self):
        """a run that pushed :v<ver> but failed to create its release: the next run makes the release (About's
        update check reads releases/latest), without moving the tag"""
        wf = read(ROOT, ".github", "workflows", "image.yml")
        self.assertIn('echo "release=true"', wf)
        self.assertIn("release: ${{ steps.meta.outputs.release }}", wf)
        self.assertIn("needs.image.outputs.release == 'true'", wf.split("\n  release:\n")[1])
        self.assertNotIn("if: steps.meta.outputs.new == 'true'", wf)
        rel = wf.split("echo \"release=true\"")[0].rsplit("\n", 2)[-2]
        self.assertIn("private", rel)                 # never for a private repo
        self.assertIn('gh release view "v${VER}"', wf)  # the job re-checks: one release only

    def test_the_package_token_and_the_code_token_are_never_in_one_job(self):
        """1.3.0 (S16-5): the image job runs Docker's actions and holds the package token; only the release job may write to the
        repository, and it uses nothing but the checkout"""
        wf = read(ROOT, ".github", "workflows", "image.yml")
        jobs = dict(re.findall(r"(?m)^  ([a-z-]+):\n((?:(?:    .*|  #.*)\n|\n)+)", wf.split("\njobs:\n")[1]))
        self.assertEqual([n for n, b in jobs.items() if re.search(r"(?m)^      contents: write\b", b)], ["release"])
        self.assertEqual([n for n, b in jobs.items() if re.search(r"(?m)^      packages: write\b", b)], ["image"])
        self.assertEqual(re.findall(r"uses: ([\w./-]+)@", jobs["release"]), ["actions/checkout"])
        self.assertNotRegex(wf, r"write-all")
        for f in os.listdir(os.path.join(ROOT, ".github", "workflows")):
            if f != "image.yml":
                self.assertNotRegex(read(ROOT, ".github", "workflows", f), r"(?m)^\s+[a-z-]+: write\b|write-all", f)

    def release_step(self, commit, sha="a" * 40, there=False):
        """run the release job's shell with a made-up gh -> (exit code, what it said, gh's calls)"""
        wf = read(ROOT, ".github", "workflows", "image.yml")
        sh = wf.split("\n  release:\n")[1].split("        run: |\n")[1]
        self.assertNotIn("${{", sh)
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "gh"), "w") as fh:
                fh.write('#!/bin/sh\necho "$*" >> "$CALLS"\n[ "$2" != view ] || exit %d\n' % (0 if there else 1))
            os.chmod(os.path.join(d, "gh"), 0o755)
            with open(os.path.join(d, "python3"), "w") as fh:      # the notes are tests/test_release.py's
                fh.write("#!/bin/sh\necho notes\n")
            os.chmod(os.path.join(d, "python3"), 0o755)
            calls = os.path.join(d, "calls")
            r = subprocess.run(["bash", "-e", "-c", textwrap.dedent(sh).replace("/tmp/notes.md", os.path.join(d, "notes.md"))],
                               env={"PATH": d + os.pathsep + os.environ["PATH"], "CALLS": calls, "VER": "9.9.9", "COMMIT": commit,
                                    "GITHUB_SHA": sha, "GITHUB_REPOSITORY": "someone/optimizearr"},
                               capture_output=True, text=True, timeout=60)
            return r.returncode, r.stdout + r.stderr, read(calls).splitlines()

    def test_a_release_is_made_only_for_the_commit_its_image_was_built_from(self):
        """1.3.0 (I8-5): a run after a failed release step would name its own, newer commit"""
        rc, said, calls = self.release_step("a" * 40)
        self.assertEqual((rc, len(calls)), (0, 2), said)
        self.assertIn("release create v9.9.9 --target " + "a" * 40, calls[1])
        for other in ("b" * 40, ""):
            rc, said, calls = self.release_step(other)
            self.assertEqual((rc, len(calls)), (1, 1), said)
            self.assertIn("No release made for v9.9.9", said)
        self.assertEqual(self.release_step("b" * 40, there=True)[0], 0)          # it has one: nothing to make

    def packages_step(self, docker):
        """run the weekly job's shell with a made-up docker"""
        sh = read(ROOT, ".github", "workflows", "packages.yml").split("        run: |\n")[1]
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "docker"), "w") as fh:
                fh.write('#!/bin/sh\n[ "$1" = run ] || exit 0\n' + docker + "\n")
            os.chmod(os.path.join(d, "docker"), 0o755)
            r = subprocess.run(["bash", "-e", "-c", textwrap.dedent(sh).replace("${OWNER,,}", "${OWNER}")],     # bash 3 on a Mac
                               env={"PATH": d + os.pathsep + os.environ["PATH"], "OWNER": "someone",
                                    "GITHUB_STEP_SUMMARY": os.path.join(d, "summary")}, capture_output=True, text=True, timeout=60)
            return r.returncode, r.stdout

    def test_the_weekly_package_job_only_reports(self):
        """1.3.0 (S16-7)"""
        wf = read(ROOT, ".github", "workflows", "packages.yml")
        self.assertIn("\npermissions: {}\n", wf)
        self.assertNotRegex(wf, r"docker (?:build|push|login|tag)\b|uses:|secrets\.")
        rc, said = self.packages_step("echo 'Installed:   Available:'")
        self.assertEqual(rc, 0, said)
        self.assertIn("Alpine's current one", said)
        rc, said = self.packages_step("echo 'Installed:   Available:'; echo 'ffmpeg-8.0-r1   < 8.0-r2'")
        self.assertEqual(rc, 1)
        self.assertIn("ffmpeg-8.0-r1   < 8.0-r2", said)
        rc, said = self.packages_step("exit 2")                                    # Alpine's list wasn't read
        self.assertNotEqual(rc, 0)
        self.assertNotIn("current one", said)

    def test_a_build_takes_in_the_base_images_newer_packages(self):
        """1.3.1 (opt-1027): apk add alone leaves the base image's own packages as they are, so the weekly job would stay red"""
        runs = re.findall(r"(?m)^RUN (.*(?:\\\n.*)*)", read(ROOT, "Dockerfile"))
        apk = [r for r in runs if "apk " in r]
        self.assertEqual(len(apk), 1, apk)                                         # one layer: both read the same list
        self.assertRegex(apk[0], r"^apk upgrade --no-cache && apk add --no-cache ")
        self.assertNotRegex(apk[0], r"--repository|-X |/etc/apk|edge")              # never another Alpine line

    def test_values_schema_covers_every_value(self):
        """values.schema.json refuses a misspelled key; every top-level and nested key of values.yaml must be in it,
        or the chart's own defaults would fail to install"""
        schema = json.loads(read(CHART, "values.schema.json"))
        self.assertFalse(schema.get("additionalProperties", True))
        props = schema["properties"]
        parent = None
        for line in self.values.splitlines():
            m = re.match(r"^(\s*)([A-Za-z][\w]*):", line)
            if not m or line.lstrip().startswith("#"):
                continue
            if not m.group(1):
                parent = m.group(2)
                self.assertIn(parent, props, parent)
            elif len(m.group(1)) == 2 and parent in props and "properties" in props[parent]:
                self.assertIn(m.group(2), props[parent]["properties"], f"{parent}.{m.group(2)}")

    def test_ci_checkout_keeps_no_token_and_helm_is_pinned(self):
        wf = read(ROOT, ".github", "workflows", "image.yml")
        self.assertEqual(wf.count("actions/checkout@"), wf.count("persist-credentials: false"))
        self.assertRegex(wf, r"setup-helm@[0-9a-f]{40}[^\n]*\n\s+with:\n\s+version: v\d+\.\d+\.\d+")

    def test_every_action_is_pinned_to_a_commit(self):
        """a moved tag can't change what runs: every uses: is a full commit SHA, with its version beside it"""
        for path in (os.path.join(ROOT, ".github", "workflows", f) for f in os.listdir(
                os.path.join(ROOT, ".github", "workflows")) if f.endswith((".yml", ".yaml"))):
            for line in read(path).splitlines():
                if "uses:" in line:
                    self.assertRegex(line, r"uses: [\w.-]+/[\w.-]+@[0-9a-f]{40} # v\d+\.\d+\.\d+$", line)

    def test_seed_init_container_has_resources(self):
        """a namespace LimitRange or an admission policy can require them on every container, init ones too"""
        init = self.dep.split("initContainers:")[1].split("containers:")[0]
        self.assertIn("resources:", init)
        self.assertIn("limits:", init)

    def test_publish_runs_one_at_a_time_after_every_check(self):
        wf = read(ROOT, ".github", "workflows", "image.yml")
        image = wf.split("\n  image:\n")[1]
        # 1.1.0: the page script's checks too; 1.1.3: every test shard and the check that they cover every module
        self.assertIn("needs: [plan, test, test-all, js, lint, helm, release-check, image-check]", image)
        self.assertIn("group: image-${{ github.ref }}", image)
        self.assertIn("cancel-in-progress: false", image)
        jobs = re.findall(r"(?m)^  ([a-z-]+):\n((?:    .*\n|\n)+)", wf.split("\njobs:\n")[1])
        for name, body in jobs:
            self.assertIn("timeout-minutes:", body, name)       # never GitHub's 6-hour default

    def test_ci_runs_the_suite_with_the_state_database_on_too(self):
        # an owner's container has the state database on (statedb.py: Find's title index); the suite runs with it off
        # (tests/_testenv.py) unless OPTIMIZEARR_STATE_DB says otherwise: one leg says 1
        wf = read(ROOT, ".github", "workflows", "image.yml")
        test_job = wf.split("\n  test:\n")[1].split("\n  js:\n")[0]
        # 1.1.5: one Python, the floor, with the state database off and on, each in shards; no leg is left out
        self.assertIn('python: ["3.14"]\n        statedb: ["0", "1"]\n', test_job)
        self.assertNotIn("exclude:", test_job)
        self.assertNotIn("include:", test_job)
        self.assertIn("env:\n      OPTIMIZEARR_STATE_DB: ${{ matrix.statedb }}\n", test_job)
        self.assertIn("timeout-minutes: 75", test_job)                  # per shard: each matrix entry is its own job
        self.assertIn("python3 -m unittest discover -s tests", test_job)   # what each shard's share is taken from
        self.assertIn("exec python3 tools/run_tests.py --jobs 3 --job \"${SHARD}\" --of 4\n", test_job)
        self.assertIn("needs: [plan, lint, js]", test_job)             # ruff once, in its own job, before the shards
        self.assertIn('os.environ.setdefault("OPTIMIZEARR_STATE_DB", "0")', read(ROOT, "tests", "_testenv.py"))

    def test_image_check_starts_the_built_image(self):
        # a module the Dockerfile doesn't copy passes every test (they run from the tree): every run starts the image
        wf = read(ROOT, ".github", "workflows", "image.yml")
        job = wf.split("\n  image-check:\n")[1].split("\n  helm:\n")[0]
        self.assertIn("load: true", job)
        self.assertIn("tags: optimizearr:check", job)
        runs = [ln.strip() for ln in job.splitlines() if ln.strip().startswith("docker run ")]
        self.assertEqual(len(runs), 5, runs)
        # 1.3.0 (P6-2): the image's own health check, read from the image, tried with its own wget
        self.assertEqual(runs[4], "docker run --rm -i --network none --entrypoint python3 optimizearr:check - "
                         "\"${check}\" < tools/check_health_command.py")
        self.assertIn("check=$(docker inspect -f '{{index .Config.Healthcheck.Test 1}}' optimizearr:check)\n", job)
        for ln in runs[:4]:
            self.assertIn("--rm --network none --entrypoint python3 optimizearr:check", ln)   # no network, no keys
            self.assertNotIn(" -e ", ln)
            self.assertNotIn("-v ", ln)
        self.assertIn("import service, arrtool, arrtool_main, cfcache, statedb;", runs[0])
        self.assertIn("service.page(", runs[0])
        self.assertTrue(runs[1].endswith("/app/arrtool_main.py --help > /dev/null"))
        self.assertTrue(runs[2].endswith("/app/service.py --help > /dev/null"))
        # and one with a part changed refuses to start (the image has no .git)
        self.assertIn("/app/arrtool_parts/gates.py", runs[3])
        self.assertIn("r.returncode == 3", runs[3])
        # every top-level module the image ships is imported there
        df = read(ROOT, "Dockerfile")
        copy = next(ln for ln in df.splitlines() if ln.startswith("COPY arrtool.py"))
        mods = {f[:-3] for f in copy.split()[1:-1] if f.endswith(".py")}
        self.assertTrue(mods)
        imported = set(runs[0].split("import ", 1)[1].split(";", 1)[0].replace(" ", "").split(","))
        self.assertEqual(mods - imported, set(), "a module the image ships that the smoke step doesn't import")

    def test_publish_always_waits_for_the_image_check(self):
        # a skipped needed job skips the dependent one, and a run without the check would push :latest unstarted:
        # image-check has no `if:`, so it runs on pull requests, pushes and manual runs, and the publish job needs it
        wf = read(ROOT, ".github", "workflows", "image.yml")
        check = wf.split("\n  image-check:\n")[1].split("\n  helm:\n")[0]
        self.assertNotRegex(check, r"(?m)^    if:")
        publish = wf.split("\n  image:\n")[1]
        self.assertRegex(publish, r"(?m)^    needs: \[[^\]]*\bimage-check\b[^\]]*\]")

    def test_old_chart_names_can_be_kept(self):
        helpers = read(CHART, "templates", "_helpers.tpl")
        self.assertIn(".Values.nameOverride", helpers)
        self.assertIn(".Values.fullnameOverride", helpers)
        self.assertNotIn("app.kubernetes.io/name: {{ .Chart.Name }}", helpers)   # the selector follows nameOverride

    def test_seed_never_overwrites(self):
        self.assertIn("[ -e /config/instances.json ] || cp", self.dep)

    def test_dockerignore_keeps_what_the_image_copies(self):
        rules = [ln.strip() for ln in read(ROOT, ".dockerignore").splitlines() if ln.strip() and ln[0] != "#"]
        for want in ("secrets.json", "private/", ".git/", "config/*", "!config/instances.example.json",
                     "!config/overlay.example.json"):
            self.assertIn(want, rules)
        srcs = []
        for ln in read(ROOT, "Dockerfile").splitlines():
            if ln.startswith("COPY "):
                srcs += ln.split()[1:-1]
        dirs = {r.rstrip("/") for r in rules if r.endswith("/") and not r.startswith("**")}
        for src in srcs:
            self.assertNotIn(src.split("/")[0], dirs, src)
            if src.startswith("config/"):
                self.assertIn("!" + src, rules)

    def test_cfcache_service_is_always_cluster_ip(self):
        t = read(CHART, "templates", "service.yaml")
        main, extra = t.split("---", 1)
        self.assertNotIn("cfcachePort", main)
        self.assertNotIn("name: cfcache", main)
        self.assertIn("type: ClusterIP", extra)
        self.assertNotIn(".Values.service.type", extra)

    def test_templates_balance(self):
        for f in os.listdir(os.path.join(CHART, "templates")):
            t = read(CHART, "templates", f)
            opens = len(re.findall(r"\{\{-?\s*(?:if|with|range|define)\b", t))
            ends = len(re.findall(r"\{\{-?\s*end\s*-?\}\}", t))
            self.assertEqual(opens, ends, f)
            self.assertEqual(t.count("{{"), t.count("}}"), f)
            self.assertNotIn("\t", t, f)

    def test_docs_and_image_agree(self):
        doc = read(ROOT, "docs", "kubernetes.md")
        for want in ("allowed_hosts", "static", "LAN", "existingSecret", "imagePullSecrets", "dist/profilarr"):
            self.assertIn(want, doc)
        df = read(ROOT, "Dockerfile")
        self.assertIn("EXPOSE 8484 8191", df)
        self.assertIn("VOLUME /config", df)
        self.assertIn('PORT_FILE = "/tmp/optimizearr.port"', _testenv.service_source())   # why /tmp is an emptyDir


class HealthCheck(unittest.TestCase):
    """the image's HEALTHCHECK, run as Docker runs it, against a page on one address. The machine that runs the tests may have no
    wget, or another one, so a stand-in asks here; the image's own is tried in CI's image-check"""

    def test_the_page_is_asked_where_it_answers(self):
        import http.server
        cmd = re.search(r'(?m)^HEALTHCHECK [^\n]*\n\s*CMD (.+)$', read(ROOT, "Dockerfile")).group(1)
        asked, answer = [], [200]

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                asked.append(self.path)
                self.send_response(answer[0])
                self.end_headers()

            def log_message(self, *a):
                pass
        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        _testenv.serve(srv)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "port")
            with open(os.path.join(d, "wget"), "w") as fh:
                fh.write(f"#!{sys.executable}\nimport sys, urllib.request as u\n"
                         "u.build_opener(u.ProxyHandler({})).open(sys.argv[-1], timeout=10)\n")
            os.chmod(os.path.join(d, "wget"), 0o755)
            run = lambda c: subprocess.run(["/bin/sh", "-c", c.replace("/tmp/optimizearr.port", f)],   # noqa: E731
                                           env=dict(os.environ, PATH=d + os.pathsep + os.environ["PATH"]),
                                           capture_output=True, timeout=30).returncode
            with open(f, "w") as fh:
                fh.write(f"127.0.0.1:{srv.server_address[1]}")
            self.assertEqual(run(cmd), 0)
            answer[0] = 503
            self.assertEqual(run(cmd), 1)
            answer[0] = 200
            os.remove(f)                                          # a read-only container with no /tmp
            self.assertEqual(run(cmd.replace(":8484", f":{srv.server_address[1]}")), 0)
        self.assertEqual(asked, ["/healthz?live=1"] * 3)

    def test_an_ipv6_bind_is_refused_by_the_config_check(self):
        with self.assertRaises(ValueError):
            S.service_config({"service": {"bind": "::"}})
        self.assertEqual(S.service_config({"service": {"bind": "192.0.2.4"}})["bind"], "192.0.2.4")


class DockerSocketNote(unittest.TestCase):
    def test_a_socket_beside_the_mover_flag_is_named(self):
        import socket, tempfile
        d = tempfile.mkdtemp(dir="/tmp")             # a short path: AF_UNIX names are limited to ~100 bytes
        self.addCleanup(__import__("shutil").rmtree, d, True)
        m = type("M", (), {"c": {"connection": {"mover_pid": os.path.join(d, "mover.pid")}}})()
        self.assertEqual(T.docker_socket_note(m), "")
        s = socket.socket(socket.AF_UNIX)
        self.addCleanup(s.close)
        s.bind(os.path.join(d, "docker.sock"))
        note = T.docker_socket_note(m)
        self.assertIn("docker.sock", note)
        self.assertIn("could control Docker", note)
        e = socket.socket(socket.AF_UNIX)
        self.addCleanup(e.close)
        e.bind(os.path.join(d, "emhttpd.socket"))
        os.chmod(os.path.join(d, "emhttpd.socket"), 0o666)
        note = T.docker_socket_note(m)
        self.assertIn("emhttpd.socket", note)
        self.assertIn("management daemon", note)          # one this tool's user can write to is named as such
        m.c["connection"] = {}
        self.assertEqual(T.docker_socket_note(m), "")

    def test_template_and_install_doc_say_so(self):
        xml = read(ROOT, "unraid", "optimizearr.xml")
        for doc in (xml, read(ROOT, "docs", "install.md")):
            self.assertIn("docker.sock", doc)
            self.assertIn("emhttpd.socket", doc)
        # the template ships the /var/run mount empty: the owner adds it knowing what it exposes
        import re
        m = re.search(r'<Config Name="Host /var/run[^>]*>([^<]*)</Config>|<Config Name="Host /var/run[^>]*/>', xml)
        self.assertTrue(m)
        self.assertIn('Default=""', m.group(0))
        self.assertEqual((m.group(1) or "").strip(), "")


class UnraidTemplateEntries(unittest.TestCase):
    """1.0.7: entries whose blank value did harm on Unraid stay out of the template"""

    def setUp(self):
        self.xml = read(ROOT, "unraid", "optimizearr.xml")

    def test_no_tz_entry(self):
        # Unraid passes its own TZ unless the template defines one: an empty one gave TZ= (UTC)
        self.assertNotIn('Target="TZ"', self.xml)
        self.assertIn("Settings → Date and Time", self.xml)

    def test_no_cloudflare_port_entry(self):
        # a Port entry with a blank host port made Docker publish 8191 on a random host port, open on the LAN
        import re
        ports = re.findall(r'<Config [^>]*Type="Port"[^>]*>', self.xml)
        self.assertEqual([re.search(r'Target="(\d+)"', p).group(1) for p in ports], ["8484"])
        self.assertIn("http://optimizearr:8191", self.xml)
        self.assertIn("custom Docker network", self.xml)

    def test_cloudflare_doc_says_how_prowlarr_reaches_it(self):
        doc = read(ROOT, "docs", "cloudflare.md")
        self.assertIn("http://optimizearr:8191", doc)
        self.assertIn("custom network", doc)
        self.assertIn("add a port mapping for 8191 yourself", doc)


class Entrypoint(unittest.TestCase):
    """docker-entrypoint.sh runs as root before dropping to PUID: it re-owns only the service's own paths, each when
    its own owner differs, and never follows a link the service (which owns /config) could have planted. Run on a
    temp tree with stand-in chown/stat/id that log what would happen, so no root is needed."""

    def run_entrypoint(self, owner="1:1", strays=None, state_link=True):
        """strays: what find reports as owned by someone else, by path inside /config (None: the real find, where
        every file is the test's own user, not 99:100)"""
        import shutil, subprocess, tempfile
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        cfg, out, bin_ = os.path.join(tmp, "config"), os.path.join(tmp, "outside"), os.path.join(tmp, "bin")
        for d in (cfg, out, bin_, os.path.join(cfg, "pending", "sub"), os.path.join(out, "media")):
            os.makedirs(d, exist_ok=True)
        with open(os.path.join(out, "entrypoint.sh"), "w") as fh:
            fh.write("x")
        if state_link:
            os.symlink(os.path.join(out, "media"), os.path.join(cfg, "state"))        # state -> the media mount
        else:
            os.makedirs(os.path.join(cfg, "state", "journals"))
        os.symlink(os.path.join(out, "entrypoint.sh"), os.path.join(cfg, "tiers.json"))
        os.symlink(os.path.join(out, "entrypoint.sh"), os.path.join(cfg, "secrets.json"))
        with open(os.path.join(cfg, "instances.json"), "w") as fh:
            fh.write("{}")
        log = os.path.join(tmp, "chown.log")
        cmds = [("chown", f'echo "$@" >> "{log}"'), ("stat", f'echo "{owner}"'), ("id", "echo 1000")]
        if strays is not None:
            cmds.append(("find", 'case "$1" in ' + "".join(
                f'"{cfg}/{p}"*) echo "{cfg}/{p}/x";; ' for p in strays) + "esac"))
        for name, body in cmds:
            p = os.path.join(bin_, name)
            with open(p, "w") as fh:
                fh.write("#!/bin/sh\n" + body + "\n")
            os.chmod(p, 0o755)
        env = dict(os.environ, PATH=bin_ + os.pathsep + os.environ.get("PATH", ""), PUID="99", PGID="100",
                   _OPTIMIZEARR_ENTRYPOINT_TEST=cfg)
        r = subprocess.run(["sh", os.path.join(ROOT, "docker-entrypoint.sh")], env=env, capture_output=True,
                           text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.said = r.stderr
        calls = read(log).splitlines() if os.path.exists(log) else []
        return cfg, out, calls

    def test_links_are_never_followed(self):
        cfg, out, calls = self.run_entrypoint()
        joined = "\n".join(calls)
        self.assertNotIn(out, joined)                                   # nothing outside /config
        for link in ("state", "tiers.json", "secrets.json"):
            self.assertNotIn(os.path.join(cfg, link), joined)          # a link is skipped, not chowned
        self.assertTrue(all(c.startswith("-h") for c in calls), calls)  # every chown changes a link itself
        self.assertIn(f"-hR 99:100 {os.path.join(cfg, 'pending')}", calls)
        self.assertIn(f"-h 99:100 {os.path.join(cfg, 'instances.json')}", calls)

    def test_a_chown_that_did_nothing_is_said(self):
        """S16-3: the failed chown was hidden, and nothing named PUID"""
        self.run_entrypoint(owner="1000:1000")                    # the test's chown changes nothing
        self.assertIn("belongs to 1000:1000 and could not be given to 99:100 (PUID:PGID)", self.said)
        self.run_entrypoint(owner="99:100")
        self.assertEqual(self.said, "")

    def test_puid_and_pgid_must_be_numbers(self):
        """a name made su-exec fail after the chowns, and the container restart-looped with no hint why"""
        import shutil, subprocess, tempfile
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        for puid, pgid in (("abc", "100"), ("99", "users"), ("9 9", "100"), ("-1", "100")):
            env = dict(os.environ, PUID=puid, PGID=pgid, _OPTIMIZEARR_ENTRYPOINT_TEST=os.path.join(tmp, "c"))
            r = subprocess.run(["sh", os.path.join(ROOT, "docker-entrypoint.sh")], env=env, capture_output=True,
                               text=True, timeout=30)
            self.assertEqual(r.returncode, 64, (puid, pgid, r.stderr))
            self.assertIn("must be numbers", r.stderr)
            self.assertFalse(os.path.exists(os.path.join(tmp, "c")))   # stopped before touching anything

    def test_each_path_is_checked_on_its_own(self):
        _, _, calls = self.run_entrypoint(owner="99:100", strays=())
        self.assertFalse([c for c in calls if c.startswith("-hR")], calls)   # nothing differs: no recursive chown
        src = read(ROOT, "docker-entrypoint.sh")
        for p in ("state", "pending", "secrets.json"):
            self.assertRegex(src, rf'(owner|tree)_differs "\$C/{p}"')
        self.assertNotIn("chown -R", src)

    def test_a_file_inside_with_another_owner_is_repaired(self):
        """a command run as root in the container left a file inside: the folder's own owner is right"""
        cfg, _, calls = self.run_entrypoint(owner="99:100", strays=("pending",))
        self.assertIn(f"-hR 99:100 {os.path.join(cfg, 'pending')}", calls)
        cfg, _, calls = self.run_entrypoint(owner="99:100", strays=("state",), state_link=False)
        self.assertIn(f"-hR 99:100 {os.path.join(cfg, 'state')}", calls)
        cfg, _, calls = self.run_entrypoint(owner="99:100")           # the real find, on files 99:100 doesn't own
        self.assertIn(f"-hR 99:100 {os.path.join(cfg, 'pending')}", calls)


if __name__ == "__main__":
    unittest.main()
