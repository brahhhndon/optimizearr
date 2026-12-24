**Trends and reports**

- **Space saved says where the space went.** Status, Upgrades, Space hogs and the weekly report show the change in free
  space over the same days and what the Recycle Bins hold beside it, with why they differ. "Not known" when there is
  no reading.
- **A disk added, removed or wiped is no longer read as space won or used.** The count and the disk forecast start
  after it, and the page says so. The nightly audit now also keeps the disk's total size.
- **The weekly report tells upgrades from other replacements** in its line on space. It called all of it upgrades.
- **The disk forecast waits for a week of nightly audits.** It used to speak after three, and could halve in two nights.
  The "disk running out" alert doesn't wait: the pages then show the same early estimate and call it early.
- **The "disk running out" alert also comes for a disk that is nearly full** (under 50 GB, or 5% of a small disk),
  without any trend. A missing reading no longer ends it, and a library that joins an open alert is pushed at once.
- **The weekly report no longer ranks indexers that are turned off in Prowlarr.**
- **New numbers for dashboards:** `free_change_gb_30d` and `recycle_bins_gb` in `/api/summary`, and the same two in
  `/metrics`.
