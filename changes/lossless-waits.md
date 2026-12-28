**Upgrade search**

- **A new movie with lossless sound no longer stops the upgrade search.** In a Managed Radarr library it waits to move to its
  Lossless copy until you press Apply. The config check now passes and says so. The search leaves that movie alone.
- **Queue cleaning's removals still pause while such a movie waits**, and Queue, Status and Tasks say so.

**Changes**

- **A title that arrives between Run plan and Apply no longer fails the Apply.** The next plan moves it. When a planned title
  left meanwhile, the message says that, not "edited by hand?".
