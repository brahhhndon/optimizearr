**Notifications and jobs**

- **Weekly checks missed during a stop now run after the start.** A server that is off on Sunday morning never ran them,
  and nothing said so. They only read, and start a minute apart. The storage and torrent checks may wake sleeping disks.
  A job on a cron line still waits for its next time.
