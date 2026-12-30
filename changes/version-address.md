**Dashboards and exports**

- **`/version` says which version runs.** It needs no login and returns only `{"version": "…"}`, so another tool on your network
  can read it. A public or Tailscale address, a proxy or a tunnel gets nothing from it.
