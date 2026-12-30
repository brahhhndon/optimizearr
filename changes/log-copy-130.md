**The state folder**

- **The app no longer keeps a second copy of its logs and Trends in the database.** The first start empties that copy and makes
  `optimizearr.db` smaller. The log files stay as they are, and every page and Undo reads them. An earlier version copies them
  in again, so you can still go back.
