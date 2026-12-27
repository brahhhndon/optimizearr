**Fixes**

- **Queue cleaning follows a library's own order of ranks.** With places or scores of your own, it could call a download worse
  than your file, and remove it, though your order puts it higher. It now removes fewer, never more.
