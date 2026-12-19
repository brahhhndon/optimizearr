# HTTPS through a reverse proxy

Optimizearr serves its page over plain HTTP on port 8484. It has no HTTPS of its own. To open it over HTTPS, put the
reverse proxy you already run in front of it: SWAG, Nginx Proxy Manager, Caddy or Traefik.

[SWAG](#swag) · [Nginx Proxy Manager](#nginx-proxy-manager) · [Caddy](#caddy) · [Traefik](#traefik) ·
[Check it](#check-it) · [Under a path](#under-a-path)

## Why HTTPS

Plain HTTP on your LAN works, and every button still has its confirm page. HTTPS adds two browser safeguards:

- **Fetch Metadata.** The browser tells the page whether a person opened it or another site sent the request. Browsers
  send it only to HTTPS addresses and `localhost`, never to `http://192.168.x.x:8484`.
- **The in-page confirm** (from 1.1.0). On HTTPS and `localhost` some confirms open over the page. On plain HTTP they
  stay full pages.

Settings → General shows one quiet line while the page is open over plain HTTP on a LAN address. It goes away on
HTTPS and on `localhost`.

## What every proxy needs

Three things, whichever proxy you use:

1. **Your host name in `service.allowed_hosts`.** Settings → General → Advanced: other web addresses for this page, one a line (for
   example `optimizearr.example.com`). Any other name gets "Unknown host name" (421).
2. **The browser's host name passed on unchanged.** Buttons check that the browser's `Origin` matches the `Host` the
   page sees. Every example below keeps the `Host` header, which is each proxy's default.
3. **The proxy listed in `service.trusted_proxy`,** so the page believes its `X-Forwarded-Proto: https` and
   `X-Forwarded-For`. Use the proxy's own address as Optimizearr's container sees it, as a `/32`, with
   `"header": null` (no single sign-on):

   ```json
   "service": {"allowed_hosts": ["optimizearr.example.com"],
               "trusted_proxy": {"cidrs": ["172.18.0.5/32"], "header": null}}
   ```

   With that, the login cookie gets the `Secure` flag, and the HTTP line on Settings goes away. Not sure of the
   address? Once the page has a login, the status page names a proxy it sees but doesn't trust. Or ask Docker:
   `docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}' swag`. Give the proxy a fixed
   address on its Docker network so the `/32` stays right. Don't list the whole network: see
   [Single sign-on](status-page.md#single-sign-on-behind-authentik-or-authelia-forwardauth) for why.

Keep the page's password set. Keep port 8484 off the internet: the proxy is the only way in from outside. The arrs'
and media servers' webhooks still call the page on its LAN address, never through the proxy
([Webhooks](integrations.md#webhooks)).

The examples use `optimizearr` as the container's name on the proxy's Docker network. If the two aren't on one
network, use the server's LAN address instead, such as `192.168.1.10`.

## SWAG

Save as `/config/nginx/proxy-confs/optimizearr.subdomain.conf` in SWAG's appdata, then restart SWAG:

```nginx
server {
    listen 443 ssl;
    listen [::]:443 ssl;

    server_name optimizearr.*;

    include /config/nginx/ssl.conf;

    client_max_body_size 0;

    location / {
        include /config/nginx/proxy.conf;      # sets Host, X-Forwarded-For and X-Forwarded-Proto
        include /config/nginx/resolver.conf;
        set $upstream_app optimizearr;
        set $upstream_port 8484;
        set $upstream_proto http;
        proxy_pass $upstream_proto://$upstream_app:$upstream_port;
    }
}
```

Add the `optimizearr` subdomain to SWAG's `SUBDOMAINS` so its certificate covers it.

## Nginx Proxy Manager

Hosts → Proxy Hosts → Add Proxy Host:

- **Details:** Domain Names `optimizearr.example.com`, Scheme `http`, Forward Hostname / IP `optimizearr` (or the
  server's LAN address), Forward Port `8484`. Tick **Block Common Exploits**.
- **SSL:** pick or request a certificate, tick **Force SSL** and **HTTP/2 Support**.

Nginx Proxy Manager already sets `Host`, `X-Forwarded-For` and `X-Forwarded-Proto`. Nothing goes in the Advanced tab.

## Caddy

In the Caddyfile:

```caddy
optimizearr.example.com {
    reverse_proxy optimizearr:8484
}
```

Caddy gets the certificate itself and keeps the `Host` header. It sets `X-Forwarded-Proto` and `X-Forwarded-For`, and
ignores the ones a client sends.

## Traefik

Labels on the Optimizearr container (Traefik v2 or v3, with an entrypoint `websecure` on 443 and a certificate
resolver `letsencrypt`):

```yaml
labels:
  - traefik.enable=true
  - traefik.http.routers.optimizearr.rule=Host(`optimizearr.example.com`)
  - traefik.http.routers.optimizearr.entrypoints=websecure
  - traefik.http.routers.optimizearr.tls.certresolver=letsencrypt
  - traefik.http.services.optimizearr.loadbalancer.server.port=8484
```

Traefik keeps the `Host` header (`passHostHeader` is on by default) and sets `X-Forwarded-Proto`. Leave
`forwardedHeaders.insecure` off on the entrypoint, so Traefik replaces any `X-Forwarded-*` a client sends.

## Check it

1. Open `https://optimizearr.example.com` and log in.
2. Settings → General: the plain HTTP line is gone.
3. Press a harmless button, such as Run now on a job that only reads. It works.

If something is off:

| What you see | Why | Fix |
|---|---|---|
| **Unknown host name** (421) | The name isn't in `service.allowed_hosts` | Add it on Settings → General → Advanced: other web addresses for this page |
| A button answers **403** | The proxy changed the `Host` header, so it no longer matches the browser's `Origin` | Keep the proxy's default `Host` (nginx: `proxy_set_header Host $host;`; on a port other than 443, `$http_host`) |
| The plain HTTP line stays on Settings | The page doesn't trust the proxy's `X-Forwarded-Proto` | List the proxy in `service.trusted_proxy` (above) |
| Logins from everyone wait after a few wrong passwords | Every request seems to come from the proxy's one address | The same: list the proxy in `service.trusted_proxy` |

`"service": {"secure_cookies": true}` also marks the cookie `Secure` and hides the line. Use it only when the page is
never opened over plain HTTP: a browser won't keep a `Secure` cookie from an `http://` address, so a login on the LAN
address would fail.

## Under a path

To serve the page under a path such as `https://home.example/optimizearr/` instead of its own host name, set
`service.url_base` too: [Under a path on a reverse proxy](integrations.md#under-a-path-on-a-reverse-proxy).
