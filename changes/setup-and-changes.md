**Setup and Changes**

- **The setup wizard never puts old settings back.** When a library, profile, app address or report changed on Settings
  after you started it, or an update did, its old answers are dropped and it says so. Review and the confirm list each
  type, profile and tracker that would change.
- **Discard and Unstage wait for a running Apply.** They said "nothing reached Radarr/Sonarr" while the change was going
  live. A settings save waits too when Apply is about to write the same file.
- **Discard takes only what its confirm page listed.** If the list changed meanwhile, it is shown again first.
- **A staged change for a library you took out of the config** is named in words, with what to do, instead of an
  error page.
- **Hide on To fix keeps your place on every list**, and "See Config check" works on a filtered Tasks page.
- **A setup that only watches is finished.** With every library Read only, the config check says "not needed" instead of
  failing, and Setup no longer asks for a plan and an Apply. The upgrade search stays locked.
- **Remuxes that win over every score are said.** Radarr's stock HD-1080p profile allows remuxes above the 1080p group,
  so a remux beats any x265. The plan, the config check and Profiles now warn, and say how to turn it off.
- **Efficient says what it can't do.** It stops at Tier 7's score, so a better-ranked file stays, however big. The
  pages say so, and Storage ideas counts only the space an Efficient copy could really give back.
- **The Ladder's Place list offers only places it can take.** Tier 6, Tier 7 and the compact ranks listed places that
  were always refused.
- **A title no longer says "still looks" when the upgrade search is off,** stopped or held. The page says so instead,
  and Why no upgrade gives no place in line. A file at its profile's best rank says only bonus formats can replace it.
- **Find doesn't clear a title it hasn't seen.** One that isn't in the last library audit is named as such, not as
  needing nothing.
- **The Ladder of an anime or 4K library** shows that library's own scores. It showed another library's ladder without
  saying so. Preferences says it too.
- **The wizard warns earlier.** Step 3 names the libraries that already score formats of their own, before you pick
  Managed, and the last page says that the first plan is part 1 of 2.
- **Anime file names keep the audio languages and bit depth** in the example config, for new setups. A naming format you
  already have stays as it is.
