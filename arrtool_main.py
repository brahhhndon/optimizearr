"""Runs arrtool exactly as `python3 arrtool.py ...` does. The service starts jobs with this file: Python never keeps
the compiled bytecode of a script it runs directly, so each start of arrtool.py compiles all of it again, while an
imported module loads its .pyc (the image compiles it at build time). Owners keep typing `python3 arrtool.py`."""
import os
import sys


def cant_start(e):
    """arrtool didn't import (its parts don't match, a part can't be read, arrtool.py is missing): exit 3, the code for
    "failed", never 1, which drift and groups-report use for "found something". The owner's sentence is the last
    line, as "STOP: Optimizearr can't start: …", hints above it, as arrtool.py itself prints it"""
    msg = str(e).strip()
    if msg.startswith("Optimizearr can't start:"):              # arrtool's own refusal: its hint lines, then its sentence
        lines = [x for x in msg.splitlines() if x.strip()]
        out = lines[1:] + ["STOP: " + lines[0]]
    else:                                                     # anything else: the traceback (for a developer), then one line
        import traceback
        out = [traceback.format_exc().rstrip(),
               "STOP: Optimizearr can't start: " + (type(e).__name__ + ": " + (msg.splitlines() or [""])[0]).rstrip(": ")
               + ". Install the whole release again (every file, the same version)."]
    for line in out:
        print(line, file=sys.stderr)
    sys.exit(3)


if __name__ == "__main__":
    try:
        import arrtool
    except SystemExit:
        raise
    except BaseException as e:    # noqa: BLE001  KeyboardInterrupt too: a job that never started is a failed job
        cant_start(e)
    sys.argv[0] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "arrtool.py")   # usage lines, as before
    arrtool.run_script()
