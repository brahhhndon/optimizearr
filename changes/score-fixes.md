**Ranks and scores**

- **Score fixes: run the plan once and press Apply.** Some files can score differently afterwards; the plan says which.
- **More German and other dubs are refused:** names such as `German.LPCM`, `German.FLAC`, `German.7.1` or `German.UNCUT`
  passed before. Slovak, Bulgarian, Catalan and Brazilian dubs too.
- **An episode whose name ends in "Ad" is no longer blocked** as audio description. `AD` in capitals before the resolution
  still is.
- **A Usenet re-post keeps its rank.** A name such as `x265-HONE-xpost` scored like an unknown group for 25 encoders.
- **A UTR re-post that names its encoder keeps that encoder's rank** for more encoders, such as `(… Ghost) [UTR]`,
  `(… Prof) [UTR]` and `(… SEV) [UTR]`.
- **AV1 and H.266 releases from x264 groups are a last resort now,** as the docs say. They had the group's x264 rank, and
  `x266` in a name wasn't known at all.
- **More HDR and AI upscale names are refused in 1080p libraries:** `DVHDR10`, `DVP5`, `DoVi5`, `HDRVivid`, `AIUP` and
  `AIUPS`.
- **Seven encoder names count only at the end of a release name** (SEV, SAMPA, Ainz, LSt, YELLO, Ralphy, Goki), so an episode
  title with such a word no longer gets a high rank. A QxR release by one of them gets QxR's rank.
