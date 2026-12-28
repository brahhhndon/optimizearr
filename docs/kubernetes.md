# Running outside Unraid: Kubernetes and Helm

Optimizearr is one container with one volume (`/config`). Anything that runs a container can run it. This page
covers Kubernetes, with a Helm chart (`deploy/helm/optimizearr`) and plain manifests
(`deploy/kubernetes/optimizearr.yaml`). For a single Docker host, use `docker-compose.example.yml` (see
[install.md](install.md#one-radarr--one-sonarr-any-docker-host)).

## What changes off Unraid

- **Connection.** Use `"connection": {"method": "static"}`, which the first start writes. Each instance lists its
  `url` as the pod reaches it (`http://radarr.media.svc:7878`) and an `api_key_env`. The `local` and `ssh`
  connections read Unraid's appdata and don't apply here.
- **Sweep guards.** With `static`, the cache-pool, mover and parity guards read Unraid and are skipped during a
  sweep; every other check still runs: the queue, free space at the root folders, the arrs' health, indexer limits,
  quiet hours and your caps (and `sweep.disk_guards`, if you set them). If your storage has its own busy windows (a RAID scrub, a ZFS resilver), schedule the
  sweep away from them.
- **Media.** storage-audit, torrent-audit and integrity-scan read media at `media.mountPath` (default `/host/media`). Mount the same media
  volume your arrs use, read-only. Quarantine moves files, so it needs the mount read/write; leave it read-only
  unless you turn quarantine on.
- **State volume.** Use local or block storage for `/config`. The state database (`optimizearr.db`) uses WAL, which a
  shared (RWX) or network volume can't give it, so it falls back to a slower mode and the page says "Local storage is
  recommended". See [the state database](safety.md#the-state-database).
- **One replica.** The scheduler runs in the pod. Two replicas would run every job twice. Both the chart and the
  manifests use `replicas: 1` and the `Recreate` strategy.

## Install with Helm

The chart isn't in a Helm repository yet. Install it from a checkout:

```bash
kubectl create namespace media
kubectl -n media create secret generic optimizearr-keys \
  --from-literal=RADARR_API_KEY=... --from-literal=SONARR_API_KEY=...
helm install optimizearr deploy/helm/optimizearr -n media --set existingSecret=optimizearr-keys
kubectl -n media port-forward svc/optimizearr 8484:8484      # then open http://127.0.0.1:8484
```

If you pull the image from a private registry (your own build, say), the cluster needs a pull secret. Create one with
`kubectl create secret docker-registry ghcr-pull --docker-server=ghcr.io --docker-username=<you> --docker-password=<a read:packages token>`,
then pass it with `--set imagePullSecrets[0].name=ghcr-pull`.

Main values (see `values.yaml` for all of them):

| Value | Default | What it does |
|---|---|---|
| `existingSecret` | `""` | A Secret whose keys become environment variables: the API keys your config names |
| `timezone` | `UTC` | Job times are local to it |
| `securityContext.runAsUser` / `runAsGroup` / `fsGroup` | `1000` | The pod never runs as root |
| `persistence.size` / `storageClass` / `existingClaim` | `1Gi` | `/config`: config, keys saved on Settings, state and history |
| `seedConfig` | `""` | An `instances.json` to start from. It is copied only when `/config` has none, so later page edits stick. Pass it with `--set-file seedConfig=instances.json` |
| `media.enabled` / `existingClaim` / `hostPath` / `readOnly` / `mountPath` | off / read-only / `/host/media` | Media mounted at `mountPath` |
| `service.cfcache` | `false` | Opens 8191 for the Cloudflare cookie cache, on a Service of its own (`<release>-optimizearr-cfcache`) that is always ClusterIP, whatever `service.type` is |
| `ingress.enabled` | `false` | See "Keep it on your LAN" below |
| `image.tag` | `v<appVersion>` | Use `latest` to follow main |
| `nameOverride` / `fullnameOverride` | `""` | Other resource names (`nameOverride`), or the whole name (`fullnameOverride`) |

`helm uninstall` keeps the `/config` claim (`helm.sh/resource-policy: keep`). Delete it yourself if you want it gone.

## Plain manifests

`deploy/kubernetes/optimizearr.yaml` contains a PVC, the Deployment and a ClusterIP Service, with the same
security settings as the chart. Its header has the commands to run. To add media, uncomment the `media` mount and
volume.

## How the pod is locked down

- It runs as 1000:1000 with `runAsNonRoot`. The image's entrypoint only drops privileges when it starts as root, so
  here it runs `service.py` directly. `fsGroup` makes `/config` writable.
- `readOnlyRootFilesystem`, no capabilities, no privilege escalation, the `RuntimeDefault` seccomp profile, and no
  service-account token. The service writes only to `/config` and to `/tmp`, which is a small `emptyDir`.
- Keys come from your Secret as environment variables, as on Docker. Keys you save on the page's Settings go to
  `/config/secrets.json` (mode 0600) on the volume.
- `terminationGracePeriodSeconds: 70`. On SIGTERM a sweep stops at the end of its batch, which takes up to 60 s.
- The startup, liveness and readiness probes call `/healthz?live=1`. It fails when the scheduler stops ticking, and
  it never needs a login. The kubelet sends the pod IP as the Host header, which the page accepts. A config edit that
  can't be read doesn't fail it: the service keeps the last good config and the page says what is wrong. (A failing
  readiness probe would take the pod out of its Services, and the page that shows the error, Settings to fix it, and
  the Cloudflare cache with it; a failing liveness probe would restart it into a crash loop.) Plain `/healthz` also
  fails on an unreadable config, for a monitor outside the cluster. A config that is refused when the pod starts
  starts safe mode instead of a crash loop: the page is up with nothing running until the config loads
  ([diagnostics.md](diagnostics.md#safe-mode-the-config-was-refused-at-start)).

This was checked by running the image as 1000:1000 with `--read-only --tmpfs /tmp --cap-drop ALL` and an empty
`/config`: first start seeded the config, `/healthz` answered 200, the pages loaded, and the container stopped
cleanly. The chart is linted and rendered by `helm lint` and `helm template` in CI.

## Keep it on your LAN

The status page is locked until you choose how it is protected: a password (with the setup code printed in the pod's
log: `kubectl logs -n media deploy/optimizearr`), a token, or **No login on this network**
([Login](status-page.md#login); not for use through an ingress or a proxy). It must never be public.

- **Host names.** The page answers 421 to any Host header that isn't an IP address or a name listed in
  `service.allowed_hosts`. This blocks DNS rebinding. Port-forwarding and pod IPs work as they are. For a Service DNS
  name (`optimizearr.media.svc`, used by a Homepage widget, for example) or an ingress host, add the name to
  `service.allowed_hosts` on Settings → General.
- **Ingress.** It is off by default. If you turn it on, keep it on an internal ingress class, set a page password
  first, and never route it through a public tunnel.
- **Webhooks** (Radarr, Sonarr, Tautulli, Seerr, Jellyfin or Emby → Optimizearr) are LAN only. The service refuses calls that carry proxy headers
  (`X-Forwarded-For`, `CF-Connecting-IP`) or that come from a non-private address. Point your arrs at the Service
  name (`http://optimizearr.media.svc:8484/...`, with that name in `allowed_hosts`), not at an ingress.
  In-cluster pod addresses are private, so these calls pass.

## Profilarr

`python3 tools/generate.py` also writes `dist/profilarr/`. This is a Profilarr v2 database (a "PCD"): `pcd.json`
plus `ops/0.optimizearr.sql`, built over Dictionarry's schema 1.1.0. It contains:

- every format;
- its conditions:
  - title and group regexes, unsplit;
  - source, resolution, quality modifier, release type, language and size;
- one quality profile per score set (`1080p`, `1080p (lossless)`, `1080p (keep)`, `1080p (efficient)`), with the
  scores and thresholds.

A format whose conditions match in Radarr and Sonarr is written once, for both apps (`arr_type 'all'`). Otherwise
each app's conditions are kept apart.

Profilarr reads a database from a git repository's root, so copy `dist/profilarr/` into a repository of its own and
add that repository's URL in Profilarr. The profiles carry scores only: pick each profile's qualities in Profilarr.
Profilarr records that choice as your own change on top of the database. The export is a snapshot of your
`data/tiers.json`, so re-run the generator after you change tiers.

Some features need Optimizearr itself and aren't in the export:

- the Lossless, Keep and Efficient profile moves;
- size floors;
- the naming fix;
- queue review;
- the sweep.

The tests replay the export over the vendored schema (`tests/fixtures/pcd-schema-1.1.0`, MIT) with foreign keys
on. It hasn't been loaded into a running Profilarr yet.
