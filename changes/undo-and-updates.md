**Undo and updates**

- **Restore stops at the first library that isn't right**, as Apply does. It names the libraries done, the one that isn't
  right and those not touched, and says how to go on. Before, it went on writing to the next library.
- **An Apply that a restart cut off says how far it got**: the libraries done, the one it was part way through and those not
  touched. When its log doesn't tell, it says that instead of guessing.
- **After an update, one plan runs by itself.** It only reads. When the update changes nothing for your libraries, the "1 step
  to do" goes away; else it says how many changes to read before you Apply. The upgrade search waits for it, an hour at most.
