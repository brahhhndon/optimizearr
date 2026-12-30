def loop_wait(svc, errors, sleep=None):
    """the main loop's wait between two ticks: IDLE_WAIT seconds, or until about 1 s after a job can start (1.1.3,
    O-01: a press, or the next one waiting, was up to 20 s away). After a tick that failed the whole wait, whatever is
    queued: a repeating error must not spin"""
    for _ in range(IDLE_WAIT):
        if svc.shutdown_at is not None or svc.signaled or svc.restart_wanted:
            return
        (sleep or time.sleep)(1)
        if not errors and svc.job_ready():
            return


class StopFlag:
    """the SIGTERM and SIGINT handler, set before anything else in main() (S4-1): it only sets a flag. One that took a
    lock (the log's, the state-write lock) could deadlock against this same thread holding it when the signal arrived.
    main() reads it between the start's steps; the loop and a running job's should_abort read svc.signaled"""

    def __init__(self):
        self.hit, self.svc = False, None

    def __call__(self, *_):
        self.hit = True
        if self.svc is not None:
            self.svc.signaled = True

    def watch(self, svc):
        self.svc = svc
        if self.hit:                           # it came while the Service was being built
            svc.signaled = True


def end_service(svc=None, srv=None, cf=None):
    """a stop: end whatever has started so far, and say so -> 0"""
    if svc is not None:
        svc.signaled = True
        svc.take_signal()
        svc.finish_shutdown()
    if cf is not None:
        cf.shutdown()
    if srv is not None:
        srv.shutdown()
    print("stopped", flush=True)
    return 0


def main(argv=None):
    stop = StopFlag()
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    hold_stop_signals(False)           # one that came while the program loaded is taken now
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="/config/instances.json")
    ap.add_argument("--overlay")
    ap.add_argument("--port", type=int)
    a = ap.parse_args(argv)
    if not os.path.exists(a.config):
        no = config_dir_refused(os.path.dirname(os.path.abspath(a.config)))
        if no:
            print(f"STOP: {no}", file=sys.stderr, flush=True)
            return 2
        seed_config(a.config)          # then carry on: the page shows what fails until the config is edited
    if config_volume_unnamed(os.path.dirname(os.path.abspath(a.config))):
        print(f"WARNING: {CONFIG_UNNAMED} {CONFIG_UNNAMED_DO}", file=sys.stderr, flush=True)
    # the lock first: building a Service changes state (it removes a sweep.stop left over), and a second
    # container must not do that to the first one's running sweep before it finds out it can't run
    one, sd = None, config_state_dir(a.config)
    if sd is None:                     # a file that isn't JSON: safe mode runs on the state folder its text names
        sd = os.path.expanduser(safe_mode_config(a.config)["state_dir"])
    try:
        one = take_service_lock(sd)
    except NoFileLocks as e:
        return _no_file_locks(sd, e)
    except OSError:                    # the folder can't be made: the Service's own build says why
        one, sd = None, None
    if sd is not None and one is None:
        return _second_service(sd)
    if stop.hit:                       # nothing is built yet: nothing to end
        return end_service()
    try:
        # a refused config starts safe mode (the page up, nothing running) instead of stopping here
        svc = Service(a.config, overlay_path=a.overlay, safe_mode_ok=True)
    except (OSError, ValueError) as e:      # the stand-in config can't be used either (its state folder unwritable)
        print(f"STOP: {arrtool.redact(e)}", file=sys.stderr)
        return 2
    stop.watch(svc)
    if isinstance(svc.safe_mode, str):
        print(f"SAFE MODE: the config was refused at start: {svc.safe_mode}. The page is up with every job, webhook "
              "and button that changes something off: " + (
                  "put a good config back on Settings → General → Roll back… "
                  f"(backups in {os.path.join(svc.state_dir, 'config-backups')}) or fix {svc.config_path}; the service "
                  "restarts on it once it loads." if svc.config_backups() else
                  f"there is no backup to roll back to. On a new install, delete {svc.config_path} and restart the container: "
                  "the setup starts again. Else fix the file; the service restarts on it once it loads."),
              file=sys.stderr, flush=True)
    if not isinstance(svc.safe_mode, str):
        svc.page_cache = True          # To fix, the sidebar and early ETags once per change (PAGE_CACHE_MAX_AGE)
    if sd != svc.state_dir:            # the file changed in between: lock the folder it names now
        try:
            one = take_service_lock(svc.state_dir)
        except NoFileLocks as e:
            return _no_file_locks(svc.state_dir, e)
        if one is None:
            return _second_service(svc.state_dir)
    if stop.hit:
        return end_service(svc)
    # 1.3.0: the second copy of the logs an earlier version kept in the state database goes, before the page and the scheduler
    # start; the log files are the record and aren't touched. What fails (a full disk, a lock) waits for the next start. A
    # damaged database is set aside
    aside = statedb.at_start(svc.state_dir)
    if aside:
        svc.log("service").write(f"{svc.clock():%m-%d %H:%M} the state database was damaged: kept as {aside}, and Find builds its "
                                 "title index again. No log, setting or Undo was in it\n")
    elif aside == "":
        svc.log("service").write(f"{svc.clock():%m-%d %H:%M} {(statedb.status(svc.state_dir) or {}).get('why')}\n")
    port = a.port or svc.svc["port"]
    try:
        srv = make_server(svc, port, svc.svc.get("bind") or "0.0.0.0")
    except OSError as e:
        if e.errno in (errno.EADDRINUSE, errno.EADDRNOTAVAIL):
            print(f"STOP: port {port} on {svc.svc.get('bind') or '0.0.0.0'} is "
                  f"{'in use by another program' if e.errno == errno.EADDRINUSE else 'not an address of this host'}: "
                  "set service.port (or service.bind) in the config, or pass --port", file=sys.stderr)
            return 2
        raise
    if stop.hit:
        srv.server_close()
        return end_service(svc)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(f"Optimizearr service: status page on port {port}; state in {svc.state_dir}", flush=True)
    svc.log("service").write(f"{datetime.datetime.now():%m-%d %H:%M} started, version {arrtool.VERSION}\n")
    global ANNOUNCE_SETUP_CODE
    ANNOUNCE_SETUP_CODE = True
    if svc.login_choice() is None:
        try:
            svc.setup_code(announce=True)      # in the log at every start until a login choice exists
        except OSError as e:
            print(f"setup code not written: {arrtool.redact(e)}", file=sys.stderr, flush=True)
    if stop.hit:                       # the page's thread runs already
        return end_service(svc, srv)
    try:
        cf = start_cfcache(svc.cfg, svc.state_dir, svc.svc.get("bind") or "0.0.0.0")   # service.bind covers it too
    except (OSError, ValueError, TypeError) as e:     # a busy port must not stop the scheduler
        cf = None
        svc.log("service").write(f"{svc.clock():%m-%d %H:%M} Cloudflare cache not started: {arrtool.redact(e)}\n")
        print(f"Cloudflare cache not started: {arrtool.redact(e)}", file=sys.stderr, flush=True)
    if cf is not None:
        svc.cfcache = cf
        print(f"Cloudflare cache on port {cf.server_address[1]} -> {cf.service.cfg.solver_url}", flush=True)
    try:                                   # for the image's HEALTHCHECK, which must not assume 8484
        with open(PORT_FILE, "w") as fh:
            bind = str(svc.svc.get("bind") or "0.0.0.0")
            fh.write(f"{'127.0.0.1' if bind == '0.0.0.0' else bind}:{port}")
    except OSError:
        pass
    errors = 0
    while svc.shutdown_at is None and not svc.signaled and not svc.restart_wanted:
        try:
            svc.tick()
            errors = 0
            if "service error" in svc.problems:
                svc.resolve("service error", "the scheduler runs again")
        except Exception as e:         # one bad tick must not end the service (and every alert with it)
            errors += 1
            traceback.print_exc(file=sys.stderr)
            try:
                svc.recover_after_error()
                svc.alert("service error", "Optimizearr's scheduler hit an error of its own. It keeps running and "
                          "tries again in a minute; the page keeps working. If this repeats, it is a bug: the "
                          f"container log has the details. ({type(e).__name__}: {arrtool.redact(e)[:200]})")
            except Exception:
                pass
            if errors > 3:
                time.sleep(min(300, 20 * errors))     # a repeating error: don't spin (the page keeps serving)
        loop_wait(svc, errors)
    if svc.restart_wanted and not svc.signaled and svc.shutdown_at is None:
        return restart_service(svc, srv, one, argv)
    return end_service(svc, srv, cf)
