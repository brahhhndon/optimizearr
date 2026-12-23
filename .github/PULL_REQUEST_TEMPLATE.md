**What this changes**, for someone using the page or the commands:


**Checklist**
- [ ] `python3 -m unittest discover -s tests` passes
- [ ] New behavior has tests (a tier or regex fix has a case in `tests/fixtures.json`)
- [ ] Generated files are current (`python3 tools/generate.py`, `python3 tools/gen_schemas.py`, `python3 tools/gen_docs.py`, `python3 tools/gen_samples.py`)
- [ ] A new or changed write has its gate, confirm page and journal entry (docs/write-gates.md)
- [ ] Runs on Python 3.14 with the standard library only; every write, confirm and setting works without JavaScript
- [ ] A changelog note in `changes/`, when someone using it would notice the change (changes/README.md)
- [ ] No keys, host names, IP addresses or library lists anywhere in the change
