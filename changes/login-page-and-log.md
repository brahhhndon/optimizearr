**Login and page**

- **A link on another web site opens the page when you are logged in.** It showed the login before.
- **A damaged or unreadable `secrets.json` is said on the login page.** The right password was called wrong.
- **Grab shows the Working… page** when Radarr or Sonarr is slow to answer.
- **A slow webhook call no longer writes its secret into `service.log`.** If you use webhooks, look for
  `slow page: POST /api/webhooks/` there; if you find one, make a new address on Settings.
- **The health check works with `service.bind` set to one address**, and in a read-only container with no `/tmp`.
