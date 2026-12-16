- Finishing the setup wizard runs the config check by itself (read-only, after its first look and plan). Its done
  page says "Checking your config now" and then whether it passed; when it passes, an upgrade search that is on
  starts by its own rules (Report only and its safety checks still hold it). If that first check fails before any
  check has ever passed, it is said on the done page and Setup instead of being pushed as an alert.
- Keep it fixed: the Fake 4K labels and No audio in your language switches now fix the files already there too, not
  only new ones: oldest found first, at most 25 (fake 4K) or 50 (audio) a run, run after run until done, then new
  ones as they arrive. The switch's dry run and its red confirm say how many ("6 files now, then new ones as they
  arrive; at most 25 a run"). A list of "files there before" left by an earlier 1.0.7 build is ignored.
