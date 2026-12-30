**Dashboards and exports**

- **`/version` says which version runs.** It needs no login and returns only `{"version": "…"}`, so another tool on your network
  can read it. A public or Tailscale address, a proxy or a tunnel gets nothing from it.

**The page**

- **Error answers without a login are plain now.** They are words only, and the login page is shorter while the settings file
  can't be read. Once you are logged in, every page looks as before.
