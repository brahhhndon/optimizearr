**Undo and updates**

- **Restore stops at the first library that isn't right**, as Apply does. It names the libraries done, the one that isn't
  right and those not touched, and says how to go on. Before, it went on writing to the next library.
- **An Apply that a restart cut off says how far it got**: the libraries done, the one it was part way through and those not
  touched. When its log doesn't tell, it says that instead of guessing.
