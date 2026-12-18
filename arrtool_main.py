"""Runs arrtool exactly as `python3 arrtool.py ...` does. The service starts jobs with this file: Python never keeps
the compiled bytecode of a script it runs directly, so each start of arrtool.py compiles all of it again, while an
imported module loads its .pyc (the image compiles it at build time). Owners keep typing `python3 arrtool.py`."""
import os
import sys

import arrtool

if __name__ == "__main__":
    sys.argv[0] = os.path.join(os.path.dirname(os.path.abspath(__file__)), "arrtool.py")   # usage lines, as before
    arrtool.run_script()
