**Setup and the first day**

- **A wrong key is put right in its own row.** When a key or an address fails its test on the setup wizard's step 2, the
  answer says what to do in that row. It used to send you to Settings → Keys, where the right key failed too.
- **An address without its URL Base is named.** Radarr and Sonarr answered such a read, but every change would have failed.
  The test now says which address to use, with a button that fills it in. Test on Settings → Keys says it too.
- **Only have Radarr, or only Sonarr?** Press I don't use this one on step 2 of a new setup, and Save leaves the other
  example library out.
- **Save saves what its confirm page listed.** When another tab changed an answer since, nothing is saved and you check
  again. A private tracker you tick is saved by its name, also when the list changed meanwhile.
- **An address that was refused is kept without its login or key.** What followed a ? or # in it is no longer kept in the
  setup's draft file.
- **A /config folder that can't lock files is named as the reason** when Optimizearr doesn't start. It used to say that
  another copy was running.
