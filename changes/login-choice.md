**Login**

- **The page is locked until you choose a login.** With no password and no `OPTIMIZEARR_TOKEN`, it shows only how to set
  one, with the setup code from the container's log. If yours has neither, do this at your first visit after the update.
  Scheduled jobs keep running.
- **No login on this network** is a choice you can make there. Anyone at home can then read the page, stage changes and
  run the checks that only read. Changing an app or a setting still needs a password.
- **It never counts from outside.** A public or Tailscale address, or a request through a proxy or a tunnel, still needs
  a password. A webhook that comes through a proxy is refused too, even when the proxy's
  header is empty.
- **A page with a password or `OPTIMIZEARR_TOKEN` works exactly as before.**
