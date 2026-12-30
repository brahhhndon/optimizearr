# Ranks (tiers)

The ladder ranks **encoders, not sources**: at 1080p a careful x265 encode beats a generic x264 encode of the same
Bluray at about a third of the size. Ranks are at least 500 points apart and all the bonuses together add up to
less, so a bigger, worse release can never "upgrade" a better one; the tests check that for both apps. To see how a
change would score your own files before you make it, use **What if**, and to see why a release scored what it did,
**Explain** ([why-not.md](why-not.md)). The upgrade search's x264 lane is what turns these ranks into smaller files
([upgrade-search.md](upgrade-search.md)); when a grab looks wrong, [diagnostics.md](diagnostics.md#why-did-it-grab-that).

> **Commands in this guide:** in the container, run a command like this (here `doctor`; `-u` is your PUID:PGID): `docker exec -u 99:100 optimizearr python3 /app/arrtool.py --config /config/instances.json doctor`. Most commands have a page button; [commands.md](commands.md) says where.

This page lists every rank and every score, and why each sits where it does. The page and these docs call them
ranks; the format names keep the word Tier. For the short version see [the README's ladder](../README.md#the-ladder). To change scores on your own server, see
[Changing the ranks on your server](#changing-the-ranks-on-your-server) below.

Data version 2026.12.28. All numbers come from `data/tiers.json`. Edit that file only to fix a real bug in this repo
([Fixing a rank or regex in this repo](#fixing-a-rank-or-regex-in-this-repo-contributors), CONTRIBUTING.md).

**Numbering.** x265 tiers are numbered 1 to 8 and x264 tiers 1 to 3. "Tier 6" on its own always means x265 Tier 6;
the x264 ones are always written "x264 Tier 1" to "x264 Tier 3". The format names keep the word Tier (`x265 Tier 5`,
`x264 Tier 2`); everywhere else the page says rank.

## Principles

1. **Encoder over source.** At 1080p, a good x265 encode from a careful encoder beats a generic x264 encode of the same Bluray, at a third of the size. So the ladder ranks *encoders*.
2. **Tiers are far apart; bonuses are small.** The x265 tiers are at least 500 points apart, and all the small bonuses together (edition, streaming service, repack, Bluray source, lossless and surround audio, Criterion, season pack) add up to less. So a bonus never lifts a release into the tier above, a Large x264 file over x265 Tier 6, or an x265 Tier 7 release far enough to replace a Large or `LEGACY264HQ` file. The three x264 tiers are the exception, on purpose: 50 points apart (1800, 1750, 1700), under the 100-point upgrade step, so a group's tier alone never swaps one listed x264 file for another. Your own custom formats count as bonuses too, and in a Managed library they must also fit the room between an unknown group's fully stacked x264 Bluray release and the lowest listed x264 release (Tier 3 Hulu stereo): about 20 points on Radarr and 40 on Sonarr, so Templates shows that range and Changes refuses a score over it (a library that sets the x264 tiers itself skips this). The tests check all of this for both apps (`tests/test_regex.py`).
3. **Keep what's already good, and rank new releases on merit.** A big x264 *file* you already own from a group the lists don't know keeps Large x264 (2450), above x265 Tier 7, so a 12 GB encode isn't swapped for a mid-tier 2 GB x265. A listed x264 *file* you own counts as if it were in the size sweet spot (`x264 kept`), so it is not swapped for another listed group's. A new *release* from an unknown group is ranked on merit: one fixed lift (1200), under every listed group and over Tier 8. Owned files never score lower than before, except a file whose extension `File on disk` does not list (for example `.mts`): it scores as a release would. The Lossless profile variant goes further.
4. **Block, don't just lower.** Wrong-language dubs, 3D, Hi10P x264 and known-bad groups get −10000 (HDR/DV on 1080p −20000), so they are never grabbed. The language guards assume an English library: `features.language_guards: false` turns them off for one that isn't (docs/FAQ.md).
5. **Files must carry codec and group in their names.** Otherwise files can't be scored like releases. See diagnostics.md.
6. **Dictionary-word group names match only in the group position.** Names that are also ordinary words (Ghost, Silence, Prof, Panda, PiRaTeS … the `risky_names` list) match only at the end of a release title or file name, optionally followed by the id tag of a file name format (`[tmdbid-…]`, `{imdb-…}`, `{tvdb-…}`) and by a public tracker's tag (`[TGx]`, `[EZTVx.to]`, `[ UIndex.org ]`, ` EZTV`; `regex.tracker_suffix`). So an episode titled "Pirates" doesn't count as the PiRaTeS group, while `…H.265-PiRaTeS[TGx]` still does.

## x265 ladder

| Tier key | Format | Score | Groups | Source rule | x265 tier |
|---|---|---:|---|---|---:|
| `prof` | x265 Prof | 5200 | Prof | any | 1 |
| `sev` | x265 SEV | 4700 | eSev, SEV, D0ct0rLew, Kira | any | 2 |
| `sartre` | x265 Sartre | 4200 | Sartre | bluray | 3 |
| `qxr` | x265 QxR | 3700 | QxR, SAMPA, Silence, Ghost, t3nzin, Bluespots, r00t, Garshasp, ImE, Celdra, afm72, Bandi, FreetheFish, Kappa, Langbard, LION, Panda, MONOLITH, Natty, RCVR, RZeroX, YOGI | any | 4 |
| `taoe` | x265 Tier 5 (TAoE, NAN0, SQS, Vialle) | 3200 | TAoE, NAN0, SQS, Vialle, Ainz, AJJMIN, ANONAZ, ArcX, bccornfo, DNU, DrainedDay, DUHIT, Goki, HxD, jb2049, JBENT, r0b0t, Species180, TheSickle, xtrem3x, Erie, Frys, Nostradamus, WEM, YAWNTiC | any | 5 |
| `tigole` | x265 Tier 6 (Tigole, DarQ, LSt, HONE) | 2700 | Tigole, DarQ, honeyvera, LSt, MNHD, ARCADE, HONE | any | 6 |
| `mid` | x265 Tier 7 (dkore, GRiMM, TimeDistortion) | 2200 | dkore, GRiMM, TimeDistortion, jmux | any | 7 |
| `midweb` | x265 Tier 7 WEB (PiRaTeS, Sartre) | 2200 | PiRaTeS, Sartre | web | 7 |
| `trusted265` | x265 Tier 7 (HEVC by trusted WEB/x264 groups) | 2200 | (trusted x264/WEB groups releasing HEVC) | any | 7 |
| `compact` | x265 Tier 8 compact (Edge2020, Vyndros) | 600 | edge2020, bluegreeen, Chivaman, noxxus, R1GY3B, Ralphy, ToNaTo, YELLO, cXcY, OnlyWeb, Vyndros, KONTRAST | any | 8 |
| `compact2` | x265 Tier 8 compact (NeoNoir, HODL, EmHD) | 600 | NeoNoir, TRB, INFINITY, HODL, BONE, ELiTE, EmHD, RL, tQx, PHOCiS, YAWNiX | any | 8 |
| `megusta` | x265 MeGusta | 650 | MeGusta | any | - |
| `fallback` | x265 fallback | 650 | UTR | any | - |

`fallback` and `megusta` (no tier number) score 650/650, and `compact`/`compact2` score 600. The Efficient style raises both compact tiers (`compact`, `compact2`) and MeGusta to 2200 and stops there (cutoff 2200). It refuses AI upscales and extra-language dual audio in full (-10000): at 2200 their usual -2000 and -3000 left a release above the -1000 minimum, so the arr took one when nothing better was on offer. A UTR re-post that names its encoder QxR's way ("(1080p Bluray x265 ... Tigole) [UTR]") scores as that encoder's tier; any other UTR title ("... Tigole-UTR", a REUP) is `fallback`.

## x264 tiers

<!-- gen:x264-tiers -->
| Tier | Score | Built from |
|---|---:|---|
| x264 Tier 1 | 1800 | ATELiER, BBQ, BMF, c0kE, Chotab, CRiSC, CtrlHD, D-Z0N3, Dariush, decibeL, DON, EbP, EDPH, Geek, LolHD, NCmt, PTer, TayTO, TDD, TnP, VietHD, ZQ, SWTYBLZ, REBORN, SoLaR, TeamSyndicate, coffee, ABBIE, AJP69, APEX, BLUTONiUM, BYNDR, CMRG, CRFW, CRUD, FLUX, GNOME, HONE, KiNGS, Kitsune, MADSKY, NOSiViD, NTb, NTG, RAWR, SiC, TEPES, TheFarm, ANDY, Archie, ECLiPSE, HeavenlyOppa, iTsOK, JKCT, LoveBug, MARK, MMR, MrHulk, Phanteam, SH3LBY, SYNFM, Wendy, KOGi |
| x264 Tier 2 | 1750 | EA, HiDt, HiSD, iFT, QOQ, SA89, sbR, 0BSiDiAN, BV, FoRM, HiP, Skazhutin, WMING, Grym, FHC, dB, Flights, MiU, monkee, MZABI, PHOENiX, playWEB, SMURF, TOMMY, XEBEC, CHORTLE, ALLEYESONME, ETHEL, EDITH, SuccessfulCrab, AccomplishedYak, CBFM, CBGB, InquisitiveHonestWeaselOfStorm, CAKES, GRACE, AMIABLE, DEFLATE, INFLATE, BAE, PFa, STRONTiUM, CRYPTIC, RUGGED, DiRT, HOTDOGWATER, OUTPOST31, CUPCAKES, PECULATE, NAISU, HTFS, WhiteHat, DOLORES, SALT, AFO, GPRS, PandaMoon, KNiVES, WATCHABLE, FHC_CREW, Replica, SPRiNTER, GECKOS, DRONES, ROVERS, SADPANDA, iNFAMOUS, PSYCHD, SiNNERS, DEPTH, VETO, UNVEiL, CAPRiCORN, BiPOLAR, GUACAMOLE, CiNEFiLE, DiMEPiECE, ASCENDANCE, STRiFE, DIMENSION, METCON |
| x264 Tier 3 | 1700 | BHDStudio, hallowed, HiFi, LoRD, playHD, SPHD, W4NK3R, BLOOM, Dooky, GNOMiSSiON, NINJACENTRAL, NPMS, ROCCaT, SiGMA, SLiGNOME, SwAgLaNdEr, HDMaNiAcS, IDE, de[42], eXterminator, FIEND, ABM, IMNEWHERE, BTN, DARKFLiX, PLUTONiUM, ViETNAM, FULCRUM, KOMPOST, CRiMSON, W4F, BiOMA, KyoGo, RGB, POKE, TRB, GLHF, GGWP, GGEZ, AMRAP, KBOX, SLOT, SPWEB, SCOPE, NGP, OPUS, AGLET, SECTOR7, PiGNUS, USURY, ALLiANCE, TENEIGHTY, ADWeb, CHDWEB, HDCTV, HHWEB, OurTV, SHiNE |
<!-- /gen:x264-tiers -->

Sonarr uses its own WEB lists (`sonarr_web1-3`) in place of the Radarr ones.

A group is in one x264 tier, whatever the source: the first list that names it wins, so a group TRaSH ranks higher for WEB than for Bluray (HONE, NTb, QOQ) scores its WEB tier on its Bluray x264 encodes too. TRaSH keeps separate Bluray and WEB tiers; one x264 tier format per group keeps the format count, the overlay and `what-if` simple, and those groups' Bluray x264 encodes are rare next to their WEB releases.

**Large x264** scores 2450 and is a rule for **files you own**: any 1080p x264 file from a group not listed above, larger than 6 GiB for movies, or larger than 2.5 GiB and up to 12 GiB per episode on Sonarr (packs and remuxes excluded). A *release* (what Interactive Search or the RSS feed offers) from an unknown group does not score Large x264 any more: see the next section. Listed groups keep their tier score (an 8.9 GiB FLUX WEB-DL is x264 Tier 1, not 2450). Before data version 2026.12.08 a listed group's big release scored 2450 too, through `Large x264 (Tier 1)` to `(Tier 3)`; those formats are retired (`retired_formats`): a copy left in the arr is scored 0 and deleted like any unused format when `decisions.delete_unmanaged_formats` is on.

### How size and unknown groups score (1.0.9)

1. A group's tier ranks its x264 first: x264 Tier 1 1800, Tier 2 1750, Tier 3 1700. A step (50) is smaller than one upgrade step (100), so a tier alone never swaps one listed x264 file for another.
2. Hulu-sourced x264 from a listed group sits 200 lower (one band of quality worse), so Tier 1 Hulu is 1610.
3. For a named group's 1080p x264 **Bluray release** (any group with a name that is not a legacy label, while Large x264 keeps an unknown group's file you own; listed groups only in a library with `large264: false`, where nothing would give an unknown group's file its band back), size is a sweet spot, never higher for bigger: movies 8-14 GiB +90, 6-8 GiB +30, 14-20 GiB +20, over 20 GiB −30, under 6 GiB +0; episodes (per file) 2.5-6 GiB +90, 1.5-2.5 +30, 6-9 +20, over 9 GiB −30 (not a multi-episode release such as S01E01E02: its size is two episodes). A 10 GiB Tier 2 Bluray (1925, plain DD5.1) beats a 20 GiB Tier 1 one (1905).
4. An unknown group's big x264 Bluray **release** (movies over 7 GiB, episodes 3-12 GiB) gets one fixed lift of 1200: under every listed group, Hulu included, and over Tier 8 compact x265.
5. An unknown group's big x264 **WEB-DL** release (movies over 7 GiB, episodes 3-12 GiB, not Hulu) gets one lift of 1000 (1.1.0): under every listed group and over Tier 8 compact x265, like the Bluray lift. It starts above the Large x264 size for the same reason: the file it becomes scores Large x264, so the release never scores over its own file and is never grabbed again. Under 7 GiB (most Netflix 1080p) it stays at the service bonus only. A Hulu WEB-DL gets no lift. From 1.1.1 a big x264 **WEBRip** from an unknown group gets its own lift, 900 (`x264 WEBRip (other group, release)`, the same sizes, not Hulu): a WEBRip is a re-encode, so it sits under the WEB-DL lift, and still over Tier 8 compact x265 and under every listed x264 group. Its file scores Large x264 like the WEB-DL's, so it is never grabbed again.
6. A file you already own is never exposed to that: a big unknown x264 **file** keeps Large x264 (2450), exactly as before.
7. A listed x264 file you own scores as if it were in the sweet spot (+90, `x264 kept (listed group)`); a listed group's repack or proper release carries the same +90, so a repack still replaces its own file.
8. A listed x264 WEB file whose name lost its service tag gets the top service bonus back (+60, `x264 kept WEB file, no service tag`).
9. x265 first is unchanged: every x265 Tier 7 release beats every x264 release and replaces every listed x264 file, like for like. One case to know: a listed x264 **repack file that names an edition** (a Tier 1 Director's Cut REPACK DTS-HD MA Bluray, 2125) is replaced by a Tier 7 release only when that release names the same edition (2240, +115). A plain Tier 7 release (2200) is +75, under the 100 step, and stays put: a release that doesn't name the Director's Cut is often the theatrical cut. This is on purpose (the owner's call in 1.1.0); it keeps an edition you chose.
10. Files and releases are told apart by one 0-point format, **File on disk** (the file name ends in a media extension; the arr strips one from a release title before any format sees it). It is added in two plan/apply rounds that stop if the arr does not behave (see [write-gates.md](write-gates.md#the-file-marker-and-its-two-round-rollout-109)). `instances.<name>.features.file_marker: false` keeps 1.0.9 without the size rules and without the marker.

**Season packs** (1.1.0): Sonarr's Size sees a pack's whole size and a format can't divide it by the episode count, so the per-episode bands never apply to a pack. A listed group's x264 Bluray season pack of **15 GiB or more** gets one band instead, `x264 Bluray season pack` +90 (the sweet spot's value; not a repack, which keeps `x264 kept`). A Tier 2 KNiVES Bluray pack of 40 GiB goes from 1885 to 1975, over Tier 1 NTb's AMZN WEB-DL pack (1920). Under 15 GiB a pack keeps 1885. **The one exception to "a tier alone never swaps one listed x264 file for another"** (the owner's call): a pack one tier higher replaces a listed x264 Bluray episode file by tier alone (Tier 1 pack over a Tier 2 episode file: 50 + 50 + 90 − 90 = 100, the upgrade step). It is packs only: a single release one tier higher still doesn't, and a pack of the same tier never does (`verify` checks both). A multi-episode file reads as its whole size.

**Listed groups only** (1.2.5): 1.1.0 gave the season pack bands to any named group. An unknown group's episode files don't keep the 90 points once imported, so two such packs could replace each other in turn. That choice is now narrower: a pack from a group in no x264 tier gets no pack band, of any size. A 40 GiB one scores 135 again, not 225. No file scores differently, and no listed group's pack does.

**Pack size by what a season could hold** (1.1.1): Sonarr hands a custom format the pack's whole size (the release's size, as it is; no episode count and no runtime reach a format), so a format can't divide it per episode. The pack bands assume a season of 6 to 24 episodes instead. A one-season pack keeps the +90 up to **144 GiB** (24 episodes at the sweet spot's top, 6 GiB); from there to **216 GiB** (24 at the big band's top, 9 GiB) no such season is in the sweet spot, so it gets the big band (+20, `x264 Bluray season pack: a bit big`); past 216 GiB every such season is too big (−30, `x264 Bluray season pack: too big`). A multi-season pack (`S01-S03`, `Seasons 1-3`, `Complete Series`) keeps +90 up to 144 GiB and gets no band past it: its episode count is anyone's guess. The cut is generous on purpose (it assumes 24 episodes; a 10-episode season at 150 GiB is 15 GiB an episode and gets +20, not −30), and like every band it is release-only, so no file you own scores differently. The one size setting that sees each episode is the quality size: Sonarr multiplies a quality's MB per minute by the runtime of every episode in the pack ([profiles.md](profiles.md#quality_sizes)).

**Too big** (1.1.0): the −30 band past the big one is the first negative size band. It is release-only, so no file you own scores lower and nothing is upgraded because of it; it only decides between two offers that otherwise score the same. Before it, a 30 GiB Tier 2 Bluray (1835) tied a 3 GiB one, and on a tie the arr takes the larger file. Now the 30 GiB one is 1805. From 1.1.1 a second step, **far too big** (−60, movies over 30 GiB, episodes over 13 GiB, the same conditions), so two very big copies of one tier don't tie either: a 40 GiB Tier 2 Bluray (1775) now loses to a 25 GiB one (1805), where both were 1805. Inside one band two offers of the same tier and bonuses still tie; the arr's last tie-break then takes the one nearer the quality's `preferred` size, or the larger one when none is set, so the suggested Bluray-1080p `preferred` of 95 MB/min ([profiles.md](profiles.md#quality_sizes)) is what settles those. The bands are in `x264_size` in `data/tiers.json` (GiB, per file on Sonarr); they are not config keys. The Recyclarr, Configarr and Profilarr exports in `dist/` have no rollout gate: whoever imports them gets file-only Large x264 and the size rules straight away, with `File on disk` (the marker) in the same import. From 1.1.1 their profiles import with upgrades off for that reason, and a note at the top of each file says to check the scores, then turn upgrades on ([install.md](install.md#only-the-formats-recyclarr-configarr-or-profilarr)).

| Key | Score | Notes |
|---|---:|---|
| `x264_size_small` | 30 | `x264 Bluray size: a bit small`: named non-legacy group (listed groups only with `large264: false`), Bluray x264 1080p release, movies 6-8 GiB, episodes 1.5-2.5 GiB |
| `x264_size_sweet` | 90 | `x264 Bluray size: sweet spot` (movies 8-14 GiB, episodes 2.5-6 GiB). The same 90 is `x264 kept (listed group)`, on a listed x264 file or repack release; under the 100-point upgrade step, so size alone never forces a re-download |
| `x264_size_big` | 20 | `x264 Bluray size: a bit big`: movies 14-20 GiB, episodes 6-9 GiB |
| `unknown_x264_lift` | 1200 | `x264 Bluray (other group, release)`: one lift for an unknown group's big x264 Bluray release, never for a file |
| `x264_size_too_big` | −30 | `x264 Bluray size: too big` (1.1.0): movies over 20 GiB, episodes over 9 GiB (1.1.1: up to 30 and 13 GiB), not a multi-episode release; releases only, so it breaks ties and never lowers a file |
| `x264_size_far_too_big` | −60 | `x264 Bluray size: far too big` (1.1.1): movies over 30 GiB, episodes over 13 GiB, the same conditions |
| `x264_size_pack` | 90 | `x264 Bluray season pack` (1.1.0, Sonarr): a listed group's (1.2.5; before, any named group's) x264 Bluray season pack, the whole pack 15 GiB or more (1.1.1: up to 144 GiB), not a repack |
| `x264_size_big` / `x264_size_too_big` | 20 / −30 | also `x264 Bluray season pack: a bit big` (one season, 144-216 GiB) and `: too big` (one season, over 216 GiB) (1.1.1, Sonarr; listed groups only from 1.2.5) |
| `unknown_x264_web_lift` | 1000 | `x264 WEB-DL (other group, release)` (1.1.0): an unknown group's x264 WEB-DL release, movies over 7 GiB, episodes 3-12 GiB, not Hulu, never a file |
| `unknown_x264_webrip_lift` | 900 | `x264 WEBRip (other group, release)` (1.1.1): the same for an x264 WEBRip, under the WEB-DL lift |

What a release scores now (Radarr, plain DD5.1 unless said):

| Case | Before 1.0.9 | Now |
|---|---:|---:|
| Unknown group x264 Bluray, 7.1 GiB, release | 2525 | 1315 |
| The same, as a file you own | 2515 | 2515 (unchanged) |
| Tier 2 x264 Bluray, 10.2 GiB, release or file | 1535 | 1925 |
| Tier 1 x264 AMZN WEB-DL, 5.9 GiB | 1870 | 1870 |
| Unknown group x264 WEB-DL, 8 GiB, release | 2520 | 1070 (1.1.0) |
| Unknown group Hulu WEB x264, 7 GiB, release | 2460 | 10 |

What 1.1.0 changed (releases only; no file you own scores differently):

| Case | 1.0.9 | 1.1.0 |
|---|---:|---:|
| Unknown group AMZN x264 WEB-DL, 8 GiB | 70 | 1070 |
| Unknown group AMZN x264 WEB-DL, 6 GiB | 70 | 70 |
| Tier 2 x264 Bluray, 30 GiB | 1835 | 1805 |
| Tier 1 x264 Bluray DTS-HD MA, 40 GiB | 1895 | 1865 |
| Unknown group x264 Bluray, 30 GiB | 1285 | 1255 |
| Tier 2 x264 Bluray season pack, 40 GiB (Sonarr) | 1885 | 1975 |
| Unknown group x264 Bluray season pack, 40 GiB (Sonarr); 135 again from 1.2.5 | 135 | 225 |

## Penalties and blocks

| Key | Score |
|---|---:|
| `lq` | -10000 |
| `lq_soft` | -25 |
| `small265` | 0 (no format; see [Smallest files](#smallest-files-125)) |
| `obfuscated` | -25 |
| `hdr_block` | -20000 |
| `threed_block` | -10000 |
| `ai_upscale` | -2000 |
| `suspicious_block` | -10000 |
| `extras_block` | -10000 |
| `edition_trap` | -10000 |
| `foreign_block` | -10000 |
| `audio_description` | -10000 |
| `dual_extra` | -3000 |
| `dual_extra_addon` | -2000 |
| `dual_english` | -10000 |
| `not_original` | -10000 |
| `polish_block` | -10000 |
| `lang_code_block` | -10000 |
| `ai_dub_block` | -10000 |
| `av1` | -500 |
| `vvc` | -900 |
| `hi10p_block` | -10000 |
| `remux_block_new` | -3000 |

<!-- gen:lq-groups -->
LQ groups (-10000): 4K4U, VISIONPLUSHDR, Rifftrax, Scene, STUTTERSHIT, RU4HD, RGzsRutracker, EniaHD, ZiroMB, tarunk9c, HDHUB4U, Aisha, BeyondHD, BiTOR, BLASPHEMY, BOLS, Casius08, CLASSiCALHD, DeViSiVE, jennaortega, jennaortegaUHD, MAMA, MgB, NAHOM, NaNi, NiCEHEVC, Nostromo, OEPlus, seedpool, SM737, SPx, SumVision, UnKn0wn, VD0N, VisionXpert, WKS, 4kHdHub, CPTN5DW, CYPHER, KiNGSMAN, LACTATO, NIMA4K, PMI, pmHD, SiGLA, alfahd, tokar86a, TvR, ViSTA, AppleTor, Luvmichelle, MagicStar, NEXT, Taengoo, unco, SPiRiT, TOSSATO, BAT, BlackBit, BNd, C.A.A, C76, Cory, EXTREME, FF, FOXX, G4RiS, GUEIRA, LCD, MGE, MLH, N3G4N, OldT, ONLYMOViE, PD, PTHome, RiPER, RK, Tars, TM, TURG, vnlls, WTV, XiQUEXiQUE, Yatogam1, YusukeFLA, ZigZag, ZNM, Will1869.
<!-- /gen:lq-groups -->

**NoGroup and NOGRP** (1.2.10) are not on the list: the name says that nobody knows the group, not that it is a bad one. Such a release
or file scores like one from any unknown group. TRaSH's own `LQ` format in Radarr still matches the name; in a Managed
library the plan sets that format to 0, because `LQ groups (block)` does its job. To block them
yourself, move the group to LQ: moving `NoGroup` blocks both spellings, moving `NOGRP` only that one.

## Bonuses (tie-breakers only)

| Key | Score | Notes |
|---|---:|---|
| `x265br` | 100 | x265 Bluray source (TV). A tier encoder is matched in the title, as the tiers are, and one whose name counts only at the end in `x265 Bluray source (name at the end)`, for the same score and never on top of it; a trusted HEVC group by its release group, in `x265 Bluray source (trusted group)` (its names include END, DEEP and SALT, which are title words) |
| `x265br_radarr` | 160 | x265 Bluray source, movies only: a same-tier Bluray encode replaces the WEB encode the group released a month earlier (by 100 against a top-service WEB with the same audio). Not given to the WEB-only tier (`midweb`): its Bluray encodes are the last-resort PiRaTeS ones |
| `x264br` | 75 | x264 Bluray source (never x265, AV1 or VVC): beats a top-service WEB of the same tier by 15 |
| `large264br` | -10 | On a Large x264 Bluray file, on top of `x264br`: 2450 + 65, so with every other bonus it still stays under Tier 6, and still beats a top-service Large WEB file by 5 |
| `streaming_top` | 60 | AMZN, ATVP, DSNP, iT, MA |
| `streaming_good` | 40 | HBO, HMAX, MAX, NF, PCOK |
| `streaming_ma_1080` | +10 | MA (Movies Anywhere) below 2160p, on top of `streaming_top`: it breaks a tie with AMZN and the other top services, never more (under the 100-point upgrade gap) |
| `streaming` | 25 | any other known service |
| `streaming_hulu` | −200 | Hulu, only on x264 releases from an x264 tier group: one band of quality under its own tier (a Tier 1 Hulu WEB is 1610), so it loses to a same-tier release from any other service, still ranks over every unknown-group x264 release, and upgrades when a better source appears. Unknown-group Hulu releases stay at 0 |
| `repack` | 100 | |
| `repack2` | 102 | REPACK2 / PROPER2 / REAL.REPACK / REAL.PROPER: beats a first repack |
| `repack3` | 104 | REPACK3 / PROPER3 / REAL.REAL |
| `edition` | 40 | |
| `season_pack` | 50 | |
| `criterion` | 10 | Scores a `Criterion Collection` format of your own, if the library has one |

Audio formats (`audio` in the data, scores per format): `Audio lossless` +20 (TrueHD, DTS-HD MA, DTS:X, FLAC, LPCM; a DD+ Atmos track is lossy and doesn't count), `Audio surround` +10 (a 5.1 or 7.1 lossy track), `Audio stereo only` -20 (movies only: a 2.0 track and nothing better; a last resort, not refused).

Service bonuses stay under the 100-point upgrade gap, so the service alone never triggers a re-download.

With every bonus at once (two audio tracks, an edition, a third repack, Criterion, a season pack) a release still stays under the tier above, a Large x264 file under Tier 6, and a Tier 7 release under the step that would replace a Large x264 file; `verify` checks the same on your own scores (`score_overrides`).

## Profile thresholds

Sonarr stops upgrading at `cutoffFormatScore` 3700, QxR's score (from 1.1.1; 5600, over every tier, before), and Radarr at 4100 (from 1.2.10; 3700 before). A file at that line or over it (QxR or better for TV; Sartre, SEV or Prof for movies) is kept once it also has the quality its profile asks for (quality comes before score: 1080p still replaces 720p): the arr and the upgrade search's cutoff lane leave it alone, so a good encode isn't swapped for one a step better. Everything under QxR (Tier 5 to Tier 8, MeGusta, x264, Large x264, the legacy labels under 3700) still upgrades, up to QxR or better, and a missing film or episode still takes the best release on offer, Prof first. `LEGACY265` (5600) stays over the line, never replaced. `minFormatScore` -1000, `minUpgradeFormatScore` 100.

**Movies stop at 4100, not 3700 (1.2.10).** At 3700 every QxR file was already at the line, so nothing replaced it: a QxR web file (3700 to 3780 without an edition or a repack) never got its Bluray (3860 with no audio bonus), however high that scored. 4100 lies over QxR's best file (4044 with every bonus) and under Sartre (4200). So a QxR movie can be replaced by its Bluray, a repack, Sartre, SEV or Prof, and a Sartre, SEV or Prof file is finished. Expect more searches, downloads and disk use: those three groups make bigger files. A QxR Bluray is downloaded at most once more for a better group, a QxR web file perhaps twice (its Bluray, then a better group), and a repack can add one. Each new copy scores at least 100 more than the file, so two copies don't take turns while each file keeps the name it was released with. Radarr scores a file by the release name it stored; where it stored none (a download with more than one video file, a file added by hand), it reads the file's own name. If that name lacks "REPACK", the same release scores 100 more than its own file and can be downloaded again, each time it is found. Your files are listed under FILES DEMOTED before Apply. TV keeps 3700, or whole seasons would open. Lossless copies, and your own styles without a stop score of their own, go to 4100 too; Efficient copies stay at 2200. After the update the upgrade search waits until you Apply the plan, for TV too. To keep the old line, or pick another, set **Upgrade until score** for that library on the Ladder (`"thresholds": {"cutoffFormatScore": 3700}`).

A library that sets its own `thresholds.cutoffFormatScore` in `config/instances.json` keeps it: the plan changes only the profiles that use the shipped value, and shows each one as a PROFILE line (`cutoffFormatScore: 3700 -> 4100`) before Apply. To keep upgrading to the top as before, set `"thresholds": {"cutoffFormatScore": 5600}` on that library. Efficient copies keep their own 2200, Keep copies don't upgrade at all, and `rank_places`' `top` still lands over every rank (and never under the until score).

The floor is -1000, not 0, so a last resort stays a last resort: a release from a group no list knows scores 0, and AV1 (-500), VVC (-900), a stereo-only movie (-20) or a last-resort group (-25) ranks below the same release from such a group, but is still taken when nothing else exists, even with every other last-resort penalty on top (VVC, stereo, a last-resort group and an obfuscated name: -995). The blocks (-10000 and lower) never get near it. The graded penalties are set 1000 lower to keep the line they had at a 0 floor: `ai_upscale` -2000 and `dual_extra` -3000 pass only on a group scoring at least 1000 or 2000 (as -1000 and -2000 did), and `remux_block_new` -3000 with `legacy_remux` 3150 leaves a legacy remux file where it was. An add-on library keeps its own `minFormatScore`, so its `Dual audio (extra language)` gets `dual_extra_addon` (-2000).

## How resolution is ranked

No format here scores resolution: a 720p and a 1080p release from the same group and codec get the same score. The arr
ranks resolution by the quality profile's own order (Settings → Profiles in Radarr or Sonarr) and compares format
scores only between qualities at the same level. A 1080p quality above 720p always wins, whatever the scores; two
qualities in one group (a "WEB" group holding WEBDL-720p and WEBDL-1080p) rank the same, so the format score alone
decides and a higher-scoring 720p release is taken over a 1080p one. `doctor`, `verify` and the Profiles page warn when
a scored profile groups several resolutions; the fix is in the profile (take the qualities out of the group, highest
on top), never a score, and Optimizearr changes a profile only when you stage `quality_profiles`.

### Remuxes in a Managed profile

Radarr's own `HD-1080p` profile allows `Remux-1080p`. A Managed plan puts WEB, Bluray and HDTV 1080p in one group, where
the score decides, and leaves the remux quality above it. So for a title Radarr still looks for, a remux wins over
every encode, whatever the scores, and no encode replaces it later. The plan, `verify`, `doctor` and the Profiles page
warn about it. For small files, untick the remux quality in that profile in Radarr, or stage the allowed qualities on
Profiles; a title that only exists as a remux is then not taken. If you want remuxes, list the qualities under
`quality_profiles` and the warning goes away.

## Size floors

With the `size_floor` feature, minimum sizes for HDTV-1080p, WEBDL-1080p, WEBRip-1080p, Bluray-1080p are raised to 10 MB/min where they are lower. By default the tool never lowers a floor (Radarr ships Bluray-1080p at 25). The `size_floor_exact` decision sets every listed quality to exactly the floor, lowering stricter ones; leave it off unless you want small x265 Bluray encodes.

## Legacy labels

Files imported before you had tiers carry no group. `label-files small`, `label-files no-group` and `label-files title-piece` write a group label so they score as `LEGACY264`, `LEGACY264LO` or `LEGACY265` (`label-files high-bitrate` and `relabel-replace` give the two below):

- `LEGACY264` scores 1990 (just under plain Tier 7 once the +90 `x264 kept` bonus moved listed x264 files up; a big legacy file still totals 2450 through `Large x264 (legacy import)`, 460).
- `LEGACY264LO` scores 1050. It's for files under 2.0 GB per hour. From 1.1.0 `label-files small` also gives it to a named group's x264 1080p file that the arr scores Large x264 by size but that is under 2.0 GB per hour for its runtime (a 6.5 GiB file over 4 hours): Large x264 kept that starved encode from ever being replaced. Turning this on makes those files replaceable, so run the dry run first; it labels at most 50 of them a run in a library (`lo_label_cap`, 1 to 500, in the library's config), and says up to how many more wait; `audit` counts them (up to N) ("files score Large but are under 2 GB/h").
- `LEGACY265` scores 5600, over the until score (3700; 4100 for movies), so it's never replaced.
- `LEGACY264` or `LEGACY265` remux files score 3150 (`legacy_remux`), against the −3000 every remux gets (`remux_block_new`), on a Radarr library with `"remux": "replace"`: kept until a new release replaces them, while new remux releases are blocked (`remux_block_new`).
- `LEGACY264HQ` scores 2450, like a Large x264 file. `label-files high-bitrate` gives it to x264 files at or above `hq_gbh` (3.5 GB per hour), at any size from 1.1.0 (before, only under the Large x264 size), when the instance sets `features.hq_label`. Above the Large size this lifts a big listed file (a 15.8 GiB CtrlHD at 6 GB/h, about 1965) to 2450, so plain Tier 7 x265 no longer replaces it; Tier 6 and up still do. The label replaces the file's real group name (undo-labels puts it back). `audit` counts these files ("listed files are over the HQ rate above the Large size"). No x264 release replaces them (a bigger x264 is not an upgrade); Tier 6 x265 and above still do.
- `LEGACYREPLACE` scores 100 (`legacyreplace`). `relabel-replace` (To fix → Audio language and Files far smaller than usual: **Let the upgrade search replace…**) gives it to a legacy-labeled file a new copy would fix: its first (or default) audio track is a language you don't want while a wanted one is in the file, it has no audio in a wanted language, or it is a `LEGACY265` file far smaller than the library's other `LEGACY265` files (group-audit's own size rule). 100 is under every rank (Tier 8 compact 600, MeGusta and fallback 650, `LEGACY264LO` 1050) by more than the upgrade step plus the small bonuses, so any ranked release replaces it; a group the tiers don't know (0) needs 200 points of bonuses to, and a low-quality one never does. The language guards don't score these files (like the other labels), so their own score is what they score. A remux keeps its label (`legacy_remux` keeps it on purpose). The format reaches the arr through the plan: apply it before the first relabel.

### Giving legacy files their real group

From 1.3.0 Optimizearr can look for the group a legacy file really came from. It reads what Radarr and Sonarr recorded about the
file: press **Run now** on Tasks → **Real groups of legacy files**. To fix then lists what it is sure of, and **Give the real
group…** puts the group in Radarr/Sonarr and in the file name.

- The gain is a true name. A real group rarely scores higher than `LEGACY265` (5600).
- Files whose score drops are in a list of their own, **Legacy files that score lower after a fix**, with nothing ticked. One that falls under
  the score where upgrades stop can be replaced afterwards. Leave them as they are unless you want that.
- A file with no sure group keeps its label. So does `LEGACYREPLACE`.

### Moving a legacy label

The scores above are defaults. To keep legacy files longer (or let them go sooner) in one library, open **Ladder →
Your ranks and formats**, pick the library, and open **Legacy labels**. Each label is named in words (`Legacy import
x265 (LEGACY265)`), with its score in every Managed library (default, your override, or staged) and where it sits on
that library's ladder in words: which rank's releases replace a file with that label and which don't.

**Rank it like** picks the place, and the score is worked out from that library's own ladder (its score overrides
included):

- **never replaced**: the upgrade until score (3700 from 1.1.1; 4100 for movies from 1.2.10: a movie label placed here before is still at 3700, so place it again). The arr stops upgrading a file there. A label already over the
  score (`LEGACY265`, 5600) isn't lowered to it.
- **just above a rank**: 100 (the upgrade step) under the rank above it, so that rank's releases don't replace the
  file and the rank above's do (over the upgrade until score, from QxR up, the file is never replaced either way; the place still
  says which ranks it outranks. Where the rank itself is under the upgrade until score and the place
  would reach it, the place is one point under the score where upgrades stop, whatever score you set: just above QxR
  is 4099 for movies by default. Sartre replaces a plain file there. A file with any bonus (service, edition, repack,
  lossless sound) reaches the upgrade until score and is kept). On the default ladder: above Tier 1 5500, Tier 2 5100, Tier 3 4600, Tier 4 4100, Tier 5
  3600, Tier 6 3100, Large x264 2600, Tier 7 2350, x264 Tier 1 2100, x264 Tier 2 1700, x264 Tier 3 1650, Tier 8 1600. The three x264 tiers are 50 apart, less than
  the upgrade step, so the places among them score under the tier they are about. The list names those by where they
  land: 1700 is *level with x264 Tier 3*, 1650 *just below x264 Tier 3*, and a release of it doesn't replace the file.
- **just below a rank**: 100 under that rank, so its releases replace the file and the rank under it doesn't (the
  same number as just above the rank under it; below Tier 8: 500).
- **the default**: your override comes out.

`LEGACYREPLACE` is listed too, as "marked for replacement: any ranked release replaces it", with no Rank it like:
its low score is the point of the label, and the preset leaves it alone.

Ranks less than 100 apart (MeGusta and fallback at 650, Tier 8 at 600) count as one step: no release of one replaces
a file of the other. A place never lands inside another rank's band; from 1.1.1 one over the upgrade until score (above QxR or
higher) keeps its own score, so a label placed there still outranks the ranks under it. Pick one library
or all Managed libraries; Read only and Language guards only libraries keep their own scores and aren't listed.

**Prefer legacy files over low ranks** does it for the common case: LEGACY264, LEGACY264HQ and LEGACY265 that score
less than just above Tier 7 are staged there (2350 on the default ladder), so only a Large x264 or a Tier 6 or better
release replaces them. Tier 7 is the line because the ladder already treats it as the mid tier a good big encode
shouldn't be swapped for (Large x264 sits above it). It only raises: on the default ladder only LEGACY264 moves
(1990 to 2350); LEGACY265 (5600) and LEGACY264HQ (2450) are already higher, and low-bitrate files (LEGACY264LO) stay
easy to replace.

Each place is staged as a score override on **Changes**, one line per library (`radarr: Legacy import x264
(LEGACY264) ranks just above x265 Tier 7 (dkore, GRiMM, TimeDistortion) (score 2,350)`); plan and Apply it there, or
Unstage or Discard it. Ranks are named as the ladder names them; once a place is staged, its row says where the label
will sit after Apply. It is the
same score override as Changes → Add a change → Score override, so nothing reaches Radarr or Sonarr until you
Apply. A LEGACY264 file over the Large x264 size scores as Large x264 (2450) whatever LEGACY264's score (`Large x264 (legacy import)` makes up the difference).

`label-files title-piece` also catches files whose "group" is really a fragment of the episode title (e.g. `-Stabilized`): in tiered libraries x264 files get `LEGACY264`, in ladder libraries (cartoons) the group is cleared.

`repair-imports` fixes recent imports that lost their release group (the group is stored but missing from the file name, or the reverse) and renames them. The upgrade search runs it after every batch.

## The Ladder and your own ranks

The **Ladder** (`/ladder`, 1.1.2: the rank editor; the old Organize page was folded into it) shows one Managed
library's whole ladder by score, worked out offline by the same builder the plan uses:

- this tool's ranks (x265, x264, Large x264), each with a link to its groups on the Ladder's Groups tab
- your legacy labels (LEGACY264, LEGACY265, LEGACYREPLACE …), at the score this library gives them
- your own ranks (below)
- the stop line: a dashed line where Radarr/Sonarr stops upgrading, one line per upgrade until score when profiles differ

Each row counts the files on it, from the last audit. With changes staged on Changes, each row also shows the count
once they are applied (`4 → 6`), and a row that would come or go says so.

The stop line comes from the last Apps check: each scored profile's "Upgrade until score" in Radarr/Sonarr. Profiles
with the same score share one line. When the arr's number differs from what the next Apply sets, the line says
both. Before the first Apps check it shows your config's score and says so.

A legacy label's **▲**, **▼** and **Move** stage the same score override as **Rank it like** (above); your own
rank's stage its new score. Each press is staged on Changes at once, with no
confirm page, and nothing reaches the arr before you plan and Apply. Up and Down move a row one place from where it
sits now, with the changes already staged, so pressing Up twice moves it two places, even without reloading the page.

### Placing this version's x265 ranks in one library (1.1.1)

An x265 rank of this version's (x265 Prof down to MeGusta and Tier 8 compact, not the fallback) has **▲**, **▼**
and **Move** on the Ladder too. They place the whole rank in that library only, and stage its `rank_places` entry in
`instances.json`: a place, never a number. The tool works the score out, so the ladder keeps its 500-point spacing
and verify's promises:

- **at the top**: over every rank by the tier gap, and never under the library's until score. A file of that rank is
  never replaced, and a new release of it is grabbed first. On a Sonarr library of reality shows where MeGusta is the
  house group: `"rank_places": {"megusta": "top"}` (MeGusta 5,700 there; every other library keeps 650).
- **just above or just below another rank** (1.1.2): the rank leaves its level and stands right above (or below)
  that rank's level; the ranks in between move one place, and every level keeps one of this version's scores, so
  nothing ties. Each rank whose score moves is stored as `"slot:<rank>"` (it takes that rank's default score), or
  goes back to its own place.
- **same level as another rank**: the same score as that rank, a tie, only when you pick it (`"with:qxr"`). A place in
  the list that would tie anyway says "same level as" with that rank's name.
- **this version's own place**: the entry comes out.

▲ and ▼ swap the rank with the rank above or below it (just above or just below it). A rank that shares its level
with others (x265 Tier 7's three rows) has no swap: tick the whole level and move it together, or pick a place. A
swap that would break the ladder's checks (Tier 7 under MeGusta) isn't offered. Tick several ranks and **Preview the
move** to see the new order before it is staged; **In every Managed library** stages the same place in each
Managed library that has those ranks. A rank whose score you set yourself
(`score_overrides`) has no buttons: a rank is placed or scored by hand, never both (the config check refuses both).
The Efficient copy keeps a placed rank where it is if that is higher than Efficient's own line. Before you stage one,
`arrtool.py what-if --place megusta=top --library NAME` shows the files and grabs that would score differently and
how many reach the until score; after it, the plan's FILES DEMOTED lists any file a place lowers.
`config/examples/rank-places.json` has the example. To move a single group instead, use What if.

### Your own ranks

A rank of your own puts release groups you pick at a score you pick, in one library. Add one at the foot of
the Ladder (**Add a rank of your own**): a name, the groups, a codec (any, x265 only or x264 only) and a place on the
ladder (the same places as Rank it like). A confirm page shows what will be staged.

- Each rank becomes one custom format, named `Your rank: NAME`, after you plan and Apply on Changes.
- It is a rank, not a bonus: it counts in the ladder's checks (a block still blocks, the cutoff still holds), so a
  place the checks refuse is refused when you stage it.
- A group in it leaves the rank it had in that library: the staged change adds a rank move to "no rank" for that
  library, so a file never scores two ranks. The move stays when you remove your rank later; move the group back
  with What if.
- Legacy labels can't go in one. A group that is the only one in its x265 rank can't either (the rank would be
  empty).
- Up to 12 ranks a library and 40 groups a rank; a score from 0 to 10000; a group in one of your ranks only.
- Managed libraries only. Read only, Language guards only and add-on libraries refuse it.
- Remove one with **Remove…** (a confirm page). The next plan scores its format 0 in every profile; the format
  itself stays in the arr until you delete it there.
- Removing a rank leaves its groups on "no rank" in that library. The confirm page says so.
  Their files get no rank score until you move each group back: with the Ladder's Move a release group, or **Stage:
  every library's rank** under Ranks in use on the Ladder.

They are kept in `config/instances.json`, per library, under `custom_tiers`:

```json
"custom_tiers": [{"name": "Favorites", "groups": ["GroupA", "GroupB"], "score": 4100, "codec": "x265"}]
```

The upgrade search and Mis-scored files count your ranks by their score, like any format; they don't treat them as
x265 ranks. A version before 1.0.9 refuses a config with `custom_tiers` (roll back by removing the key).

## 4K and anime packs (opt-in)

> Every score below is a policy choice. Nothing here runs unless a library names a
> pack; the 1080p tiers above are unchanged.

The tiers above are a 1080p SDR, x265-first ladder: they block HDR/DV and skip 2160p. A 4K or anime library can still be
managed through the same `plan` -> `apply` -> `verify` with a **pack**: a set of TRaSH Guides formats and scores in
`data/tiers.json` under `packs`. A library selects one in its instance config:

```json
"radarr-4k": {"app": "radarr", "mode": "addon", "pack": "uhd", "url": "...", "api_key_env": "RADARR4K_API_KEY",
              "features": {"language_blocks": true}}
```

Templates: `radarr-4k-pack` and `sonarr-anime` in `config/examples/extra-libraries.json`. On the page they are library
types: **Managed (4K)** (`addon` + `uhd`) and **Managed (anime)** (`addon` + `anime`) on the setup wizard's step 3 and
Settings → Libraries. Managed (4K) is offered only for a 4K library (where plain Managed is grayed) and suggested there;
Managed (anime) is offered for any other Radarr/Sonarr (an anime library isn't always named so) and suggested only for
one whose name says anime. Neither is ever suggested as the 1080p ladder. Choosing one is staged on Changes: nothing is
written until you plan and Apply.

- **`uhd` needs a 4K library.** Config load stops when `pack: "uhd"` is on a library whose name doesn't say 4K/UHD/2160
  and that has no `"uhd": true` (and `"uhd": false` always refuses it): on a 1080p library the pack's SDR block would
  refuse most releases. `plan` also prints a `!!` line when none of the scored profiles allows a 2160p quality.
- **`anime` on Sonarr** scores what Sonarr parses as anime: set each anime series' type to **Anime** (the
  `hygiene-audit` job lists those that aren't on To fix) and merge the qualities as TRaSH's anime profile does. `plan`
  says so for every Sonarr anime library.
- **Plain Managed on an anime library.** Made Managed on Settings → Libraries, a library whose name says anime gets the
  language guards and codec rules off (dual audio and Hi10P x264 are normal there); Managed (anime) is the better fit.
  The setup wizard sets the language guards from its Languages answer only, never from the name.

How a pack library behaves:

- **Mode `addon` only** (config load stops otherwise). The library keeps its own quality profiles, qualities and any
  format the tool didn't build; nothing of yours is deleted or rewritten. The tool creates the pack's formats (or
  uses one you already have under the same name, such as one Recyclarr made from TRaSH: it stays yours, is never
  rewritten, and only its score is set), sets their scores and the pack's thresholds in every scored profile (or the ones in
  `score_profiles`).
- **Don't run two writers.** If Recyclarr, Configarr or Notifiarr also syncs this library's formats, turn that off for
  the pack's formats first, or the two will undo each other (`drift` shows it).
- **Change a score per library** by format name (on a pack library; a tiered library uses the score keys above): `"score_overrides": {"DV (w/o HDR fallback)": 0}`. Thresholds:
  `"thresholds": {"minFormatScore": 100}`. An override you set skips the ordering checks for that ladder (your call),
  never the "a block stays a block" check.
- **Language guards.** The pack lists which of the 1080p language guards it keeps (`guards`). `uhd` keeps all of them
  (the dual-audio and language-code blocks only with `features.language_blocks`). `anime` keeps only `Foreign dub
  (RU/UA)`, without its `MULTi`, and `Not original language`: the dual-audio guard would score a Japanese + English
  release -2000.
- **`verify`** runs the pack's own parser titles (`packs.<pack>.verify`) through the arr's `/parse`, on top of the guard
  cases, and checks the pack's promises (`packs.<pack>.checks`, see below) on the live profiles. Pack formats are not
  x265 tiers: the upgrade search, `what-if` and the mis-scored-file reports don't rank by them.
- **Sources.** Formats, conditions, regexes and `trash_id`s are copied from TRaSH-Guides/Guides, unchanged except for the
  HDR and Dolby Vision names below and one group's typing slip (`tests/trash-kept.json` lists both), at commit
  `51ee012` (`docs/json/{radarr,sonarr}/cf/<file>.json`, MIT); each entry in `data/tiers.json` names its file, the
  TRaSH `trash_id` per app and TRaSH's score. `tools/generate.py` also writes the pack formats to
  `dist/packs/<pack>/docs/json/<app>/cf/`. Those generated files carry their own `trash_id`, named after the pack (md5 of `arr-tiers:<app>:pack:<pack>:<name>`), not TRaSH's: a pack's `Repack/Proper` or `Remux Tier 01` differs from the main set's or another pack's format of that name, so two definitions never share an id.

Checks each pack makes (`checks` in its data; `verify` fails if one breaks):

- `ladders`: adjacent group tiers are at least `minUpgradeFormatScore` apart (a one-tier step upgrades), and the
  tie-breakers together (`tie_breakers`: the largest of each group) stay under every gap.
- `exclusive`: groups of formats only one of which can match a title; with the other positive formats they give the
  best possible bonus stack, which must stay below `-score` of every `block` format (a blocked release never reaches
  `minFormatScore`).
- `below_upgrade`: these alone never trigger a re-download. `at_least_upgrade`: these alone always do.
- `increasing`: each step at least `minUpgradeFormatScore` (anime versions v0 < v1 < ... < v4).

### `uhd`: 2160p HDR / Dolby Vision / Atmos

Based on TRaSH's `UHD Bluray + WEB` and `Remux + WEB 2160p` profiles (`docs/json/<app>/quality-profiles/`) with the
`hdr-formats-*` and `audio-formats` format groups. Thresholds: `minFormatScore` 0, `cutoffFormatScore` 10000 (both as
TRaSH), `minUpgradeFormatScore` **25** (TRaSH 1).

Order of preference: **picture format first** (DV with an HDR10/HDR10+ layer +1500, HDR10+ +600, HDR10/HLG-with-HDR10
+500), **then release group** (tiers 50 apart, within one quality: Remux, UHD Bluray encode and WEB rank first by the
profile's quality order, not by these scores), **then audio and repacks** as tie-breakers.

- **Dolby Vision.** `DV Boost` +1000 on any DV; `HDR` +500 also matches DV *with* an HDR10 fallback. `DV (w/o HDR
  fallback)` -10000 refuses a DV WEB release with no HDR10 layer (profile 5, wrong colors on a player without DV);
  Hulu (whose DV WEB keeps HDR10) and Flights are excepted, as in TRaSH. `DV (Disk)` (FraMeSToR DV remuxes) is not
  included.
- **Names in one word** (1.3.0, not in TRaSH). `DVHDR10`, `HDR10DV`, `DoViHDR`, `HDRVivid`, `PQ10` and `HLG10` count like the
  same words apart. `DVP5`, `DV5` and `DoVi5` name profile 5, so a WEB release with one is refused; `DVP7`, `DVP8` and `DoVi8`
  name a profile with an HDR10 layer.
- **HDR10+ / HDR10 / HLG / PQ.** `HDR` +500 for any of them, `HDR10+ Boost` +100 on top. `HLG` matches HLG without
  HDR10/HDR10+/PQ.
- **SDR at 2160p.** `SDR (no WEBDL)` -10000 refuses SDR UHD Bluray encodes and remuxes but allows an SDR 2160p WEB-DL
  (TRaSH's alternative `SDR` would refuse those too).
- **MP4.** `MP4 release` -125 on a 2160p HDR or Dolby Vision release with "MP4" in its name (1.2.6, not in TRaSH). An MKV
  of the same kind wins, also one without HDR10+; Dolby Vision or a listed group still counts for more. An MP4 from a
  first-tier WEB group ranks just under an MKV from the third tier. SDR and HLG-only releases don't get it: they would
  fall under the minimum of 0 and be refused. The `.mp4` extension of a file doesn't count, only the release's name.
  If the app doesn't rename files, and a release has no MP4 in its title but the file inside does, the imported file
  scores 125 lower than its release, so the same release can look like an upgrade. Renaming on import avoids that.
- **IMAX Enhanced** +800, plain **IMAX** +800 (Radarr only; TRaSH has no Sonarr version).
- **Remux vs WEB-DL tiers.** TRaSH's Remux Tier 01-03 (Sonarr 01-02), UHD Bluray Tier 01-03 (Radarr only) and WEB
  Tier 01-03 (+ Sonarr `WEB Scene`), unchanged.
- **Audio** (TrueHD Atmos, DTS:X, DD+ Atmos, Atmos, TrueHD, DTS-HD MA, DD+): TRaSH scores these 1750-5000, which
  outranks the group tiers and every HDR format. Here they are 5-20: they pick the better track between otherwise equal
  releases and never re-download a 4K file on their own.

Not included (TRaSH has them, add them by hand if you want them): `DV (Disk)`, `FLAC`/`PCM`/`DTS`/`AAC`/`DD`/`DTS-ES`/
`DTS-HD HRA`, streaming-service boosts, `x265 (no HDR/DV)` (a 1080p rule), the TRaSH unwanted set (`BR-DISK`, `LQ`,
`Upscaled`, `3D`, `Extras`: keep the library's own if it has them).

**Where this differs from the repo's 1080p policy.** x265-first doesn't apply: virtually every 2160p release is HEVC,
and the 1080p encoder ladder (Prof, Sev, QxR, ...) mostly doesn't release 4K, so the pack ranks TRaSH's source groups
instead. HDR/DV, which the 1080p tiers block at -20000, is the point of a 4K library.

Scores:

| Format | Radarr | Sonarr | TRaSH | TRaSH file | Why |
|---|---:|---:|---:|---|---|
| Remux Tier 01 | 1950 | 1900 | 1950/1900 | `remux-tier-01.json` | TRaSH default |
| Remux Tier 02 | 1900 | 1850 | 1900/1850 | `remux-tier-02.json` | TRaSH default |
| Remux Tier 03 | 1850 | - | 1850 | `remux-tier-03.json` | TRaSH default (Radarr only in TRaSH) |
| UHD Bluray Tier 01 | 1800 | - | 1800 | `uhd-bluray-tier-01.json` | TRaSH default (Radarr only in TRaSH) |
| UHD Bluray Tier 02 | 1750 | - | 1750 | `uhd-bluray-tier-02.json` | TRaSH default |
| UHD Bluray Tier 03 | 1700 | - | 1700 | `uhd-bluray-tier-03.json` | TRaSH default |
| WEB Tier 01 | 1700 | 1700 | 1700 | `web-tier-01.json` | TRaSH default |
| WEB Tier 02 | 1650 | 1650 | 1650 | `web-tier-02.json` | TRaSH default |
| WEB Tier 03 | 1600 | 1600 | 1600 | `web-tier-03.json` | TRaSH default |
| WEB Scene | - | 1600 | 1600 | `web-scene.json` | TRaSH default (Sonarr only in TRaSH) |
| DV Boost | 1000 | 1000 | 1000 | `dv-boost.json` | TRaSH default: DV (with an HDR10/HDR10+ layer) above plain HDR, crosses group tiers on purpose |
| HDR | 500 | 500 | 500 | `hdr.json` | TRaSH default: any HDR (HDR10, HDR10+, DV with HDR10 fallback, HLG, PQ) |
| HDR10+ Boost | 100 | 100 | 100 | `hdr10plus-boost.json` | TRaSH default: HDR10+ a little above HDR10 |
| MP4 release | -125 | -125 | - | - | POLICY: not in TRaSH. The same release as MKV wins: 125 is HDR10+ Boost (100) plus the upgrade step (25) |
| DV (w/o HDR fallback) | -10000 | -10000 | -10000 | `dv-wo-hdr-fallback.json` | TRaSH default: DV WEB releases with no HDR10 layer (profile 5) play with wrong colors on players without DV. Set 0 only if every player supports DV |
| HLG | -500 | -500 | -10000 | `hlg.json` | POLICY: TRaSH -10000. Here -500 cancels the +500 HDR gives HLG, so an HLG-only release ranks like SDR instead of being refused (mostly BBC/broadcast 4K, often the only 4K there is) |
| SDR (no WEBDL) | -10000 | -10000 | -10000 | `sdr-no-webdl.json` | TRaSH default (its 'SDR (no WEBDL)' variant, not 'SDR'): refuses 2160p SDR Bluray encodes and remuxes, still allows a 2160p SDR WEB-DL when that is all a title has |
| Generated Dynamic HDR | -10000 | - | -10000 | `generated-dynamic-hdr.json` | TRaSH default (Radarr only in TRaSH): DV/HDR10+ metadata made by a tool, not the studio |
| IMAX Enhanced | 800 | - | 800 | `imax-enhanced.json` | TRaSH default (Radarr only in TRaSH) |
| IMAX | 800 | - | 800 | `imax.json` | TRaSH default (Radarr only in TRaSH) |
| TrueHD ATMOS | 20 | 20 | 5000 | `truehd-atmos.json` | POLICY: TRaSH 5000. A tie-breaker here: under the 25-point upgrade step, so audio alone never re-downloads a 4K file |
| DTS X | 18 | 18 | 4500 | `dts-x.json` | POLICY: TRaSH 4500 |
| DD+ ATMOS | 15 | 15 | 3000 | `ddplus-atmos.json` | POLICY: TRaSH 3000 |
| ATMOS (undefined) | 12 | 12 | 3000 | `atmos-undefined.json` | POLICY: TRaSH 3000 |
| TrueHD | 10 | 10 | 2750 | `truehd.json` | POLICY: TRaSH 2750 |
| DTS-HD MA | 8 | 8 | 2500 | `dts-hd-ma.json` | POLICY: TRaSH 2500 |
| DD+ | 5 | 5 | 1750 | `ddplus.json` | POLICY: TRaSH 1750 |
| Repack/Proper | 25 | 25 | 5 | `repack-proper.json` | POLICY: TRaSH 5. Raised to the upgrade step so a repack replaces the broken release (minUpgradeFormatScore is 25 here, TRaSH 1) |
| Repack2 | 26 | 26 | 6 | `repack2.json` | POLICY: TRaSH 6 |
| Repack3 | 27 | 27 | 7 | `repack3.json` | POLICY: TRaSH 7 |

### `anime`: TRaSH anime tiers

Based on TRaSH's `[Anime] Remux-1080p` profile (`docs/json/<app>/quality-profiles/anime-remux-1080p.json`, score sets
`anime-radarr` / `anime-sonarr`) and the format groups `release-groups-anime`, `required-anime-versions` and
`optional-anime-optional`. TRaSH ranks groups by SeaDex's "best release". Thresholds: `minFormatScore` **-1000** (TRaSH
100), `cutoffFormatScore` 10000, `minUpgradeFormatScore` 1 (both as TRaSH). In Sonarr set the series type to Anime and
merge the qualities as TRaSH's guide describes; the pack doesn't touch qualities.

- **BD and web tiers by group:** Anime BD Tier 01-08 (1400 down to 700, BD/DVD/remux sources) and Anime Web Tier 01-06
  (600 down to 100), 100 apart, unchanged. Remux Tier 01-03 with TRaSH's anime scores (975/950/925).
- **v2+ repacks:** `v0` -51, `v1`..`v4` +1..+4; `v2` also matches REPACK/PROPER, `v3` REPACK2, `v4` REPACK3. With
  `minUpgradeFormatScore` 1 a v2 replaces the v1.
- **Blocks:** `Anime Raws` and `Anime LQ Groups` (TRaSH's LQ anime groups) -10000, `Dubs Only` -10000 (an English dub
  without the Japanese track).
- **Dual Audio, Uncensored, 10-bit:** TRaSH scores them 0 (optional). Here `Anime Dual Audio` +10 and `Uncensored` +10
  (TRaSH's own "prefer within the same tier"; 101 would lift one tier, 2000 over every tier), `10bit` +1 (a nudge).
  Their sum with v4 (25) stays under the 100-point tier gap. Dual Audio also needs the arr to parse Japanese, Chinese or
  Korean audio from the release.
- **AV1** -500 (TRaSH -10000): this repo's AV1 rule elsewhere, a last resort, not refused (the -1000 floor lets an AV1 web release through when nothing else exists).

**Where this differs from the repo's 1080p policy.** The 1080p tiers block x264 Hi10P (10-bit) and score dual-language
releases -3000; anime 10-bit (Hi10P included) is normal and dual audio (Japanese + English) is preferred, so neither
1080p rule applies here. Groups are ranked as TRaSH ranks them, not by codec: x265 is not preferred over x264.

Scores:

| Format | Radarr | Sonarr | TRaSH | TRaSH file | Why |
|---|---:|---:|---:|---|---|
| Anime BD Tier 01 | 1400 | 1400 | 1400 | `anime-bd-tier-01.json` | TRaSH anime default |
| Anime BD Tier 02 | 1300 | 1300 | 1300 | `anime-bd-tier-02.json` | TRaSH anime default |
| Anime BD Tier 03 | 1200 | 1200 | 1200 | `anime-bd-tier-03.json` | TRaSH anime default |
| Anime BD Tier 04 | 1100 | 1100 | 1100 | `anime-bd-tier-04.json` | TRaSH anime default |
| Anime BD Tier 05 | 1000 | 1000 | 1000 | `anime-bd-tier-05.json` | TRaSH anime default |
| Anime BD Tier 06 | 900 | 900 | 900 | `anime-bd-tier-06.json` | TRaSH anime default |
| Anime BD Tier 07 | 800 | 800 | 800 | `anime-bd-tier-07.json` | TRaSH anime default |
| Anime BD Tier 08 | 700 | 700 | 700 | `anime-bd-tier-08.json` | TRaSH anime default |
| Anime Web Tier 01 | 600 | 600 | 600 | `anime-web-tier-01.json` | TRaSH anime default |
| Anime Web Tier 02 | 500 | 500 | 500 | `anime-web-tier-02.json` | TRaSH anime default |
| Anime Web Tier 03 | 400 | 400 | 400 | `anime-web-tier-03.json` | TRaSH anime default |
| Anime Web Tier 04 | 300 | 300 | 300 | `anime-web-tier-04.json` | TRaSH anime default |
| Anime Web Tier 05 | 200 | 200 | 200 | `anime-web-tier-05.json` | TRaSH anime default |
| Anime Web Tier 06 | 100 | 100 | 100 | `anime-web-tier-06.json` | TRaSH anime default |
| Remux Tier 01 | 975 | 975 | 975 | `remux-tier-01.json` | TRaSH anime score set (anime-radarr / anime-sonarr) |
| Remux Tier 02 | 950 | 950 | 950 | `remux-tier-02.json` | TRaSH anime score set |
| Remux Tier 03 | 925 | - | 925 | `remux-tier-03.json` | TRaSH anime score set (Radarr only in TRaSH) |
| Anime Raws | -10000 | -10000 | -10000 | `anime-raws.json` | TRaSH default: untranslated raws |
| Anime LQ Groups | -10000 | -10000 | -10000 | `anime-lq-groups.json` | TRaSH default |
| Dubs Only | -10000 | -10000 | -10000 | `dubs-only.json` | TRaSH default: English dub without the Japanese track |
| AV1 | -500 | -500 | -10000 | `av1.json` | POLICY: TRaSH -10000. This repo's AV1 rule everywhere else: last resort, not refused |
| v0 | -51 | -51 | -51 | `v0.json` | TRaSH default |
| v1 | 1 | 1 | 1 | `v1.json` | TRaSH default |
| v2 | 2 | 2 | 2 | `v2.json` | TRaSH default: v2 and REPACK/PROPER replace v1 |
| v3 | 3 | 3 | 3 | `v3.json` | TRaSH default |
| v4 | 4 | 4 | 4 | `v4.json` | TRaSH default |
| Anime Dual Audio | 10 | 10 | 0 | `anime-dual-audio.json` | POLICY: TRaSH 0 (optional). 10 = TRaSH's 'prefer within the same tier'; 101 lifts it one tier, 2000 over every tier |
| Uncensored | 10 | 10 | 0 | `uncensored.json` | POLICY: TRaSH 0 (optional). 10 = TRaSH's 'prefer within the same tier'; 101 lifts it one tier |
| 10bit | 1 | 1 | 0 | `10bit.json` | POLICY: TRaSH 0 (optional). A 1-point nudge only. Note: the 1080p tiers block x264 Hi10P; anime 10-bit (Hi10P included) is normal and is NOT blocked here |

### Before you turn a pack on

1. Pick the pack per library (`uhd` for a 4K Radarr/Sonarr, `anime` for an anime one), and turn off any other tool
   syncing that library's formats.
2. `uhd`: does every player in the house play Dolby Vision? If yes, set `DV (w/o HDR fallback)` to 0. If some can't
   tone-map HLG, set `HLG` to -10000 (TRaSH's default).
3. `uhd`: audio as tie-breakers (5-20) vs TRaSH's 1750-5000, and `minUpgradeFormatScore` 25 vs TRaSH's 1. TRaSH's
   numbers would re-download for audio alone and rank a lossless-audio WEB over a better group.
4. `uhd`: repacks +25/+26/+27 (TRaSH 5/6/7), raised so a repack still upgrades under the 25-point step.
5. `uhd`: `SDR (no WEBDL)` (allows SDR 2160p WEB-DL) vs TRaSH's stricter `SDR`.
6. `anime`: `minFormatScore` -1000 (takes unranked groups and AV1 as a last resort) vs TRaSH's 100.
7. `anime`: Dual Audio +10, Uncensored +10, 10bit +1 (TRaSH 0), and AV1 -500 (TRaSH -10000).
8. Run `plan` and read it: on a library that already has TRaSH formats with these names, the plan lists score and
   threshold changes in every scored profile; `apply`, then `verify`.

## Smallest files (1.2.5)

The shipped order puts the best encoders first and stops at x265 QxR. **Smallest files** is a second order for a Managed
library where space matters more than picture quality. Nothing uses it until you pick it.

| Score | Ranks | Shipped score |
|---|---|---|
| 5,200 | x265 Tier 8 compact (both rows) | 600 |
| 4,700 | MeGusta (Sonarr only: Radarr has no rank for it) | 650 |
| 4,200 | x265 Tier 7 (all three rows) | 2,200 |
| 3,700 | x265 Tier 6 | 2,700 |
| 3,200 | x265 QxR | 3,700 |
| 2,700 | x265 Tier 5, Sartre, SEV and Prof | 3,200 to 5,200 |
| 1,000 | x265 encodes of PSA, RARBG, iVy and Pahe (`small265` 1,025, less the 25 every last-resort group loses) | -25 |
| 700, 650, 600 | x264 Tier 1, 2 and 3 | 1,800, 1,750, 1,700 |
| -25 | Every other last-resort release (`lq_soft`: YTS, CHD, WiKi …), and any x264 of the four above | -25 |

- **Upgrades stop** at 4,700 in Sonarr and 5,200 in Radarr. Radarr stops a rank higher because its Tier 7 files aren't
  clearly smaller than QxR's.
- **An old x265 file with no group name** (labeled `LEGACY265`) keeps its 5,600, over the stop, so it is left alone. Two
  kinds are not: one whose name says AI upscale (2,000 less, under the stop), and one that names a group no rank lists: it
  scores 0 and can be replaced, as in the shipped ranking. To protect one, press **Keep** on its title: that holds the
  whole title.
- **Large x264 is off** (`large264: false`), so a big x264 file gets no points for its size.
- **The four x265 groups** are `small265_groups` in `data/tiers.json`. RARBG, iVy and PSA were measured on real files (PSA on
  two only); Pahe is there by plan, not measured. Their format is built only for a library with this order. On a
  Lossless copy it scores 0.
- **It goes by release group, not by file size.** Now and then the new file is bigger.
- **The upgrade search holds many x264 files.** Their score falls by more than 500 points, and its score-drift guard holds
  such files. New releases can still replace them, so the library shrinks slowly. **To fix → Held** lets the search look for them too.
- **Picture quality goes down.** A good, bigger file can be replaced by a small one, and only the app's Recycle Bin can
  bring it back. Titles on Keep stay as they are.
- **The size floor** (below 10 MB per minute at 1080p) still refuses some of the smallest releases. This choice doesn't
  change it: see [profiles.md](profiles.md#quality_sizes).
- **No size is suggested.** The page's suggested 95 MB per minute for Bluray-1080p is for the shipped order only.

**An existing library:** Settings → Libraries → **Files** → Smallest files, then Save…. That only stages it. The plan counts
the files that more releases could replace, with examples, under FILES DEMOTED, and Apply asks about them. **Best encoders, still small**
takes it back: only these scores go, and yours stay. It can't be picked over a score, a place or a stop of your own.
**A new library:** the setup wizard's Smallest files preset, for the libraries you tick.
**By hand, or for single titles only:** `config/examples/smallest-files.json` has the keys, and the same order as a style.

## Changing the ranks on your server

The shipped ranks are one person's taste: x265 first, the best encoders, still small. You can change them for your own server
in the ways below. They are not the same, and which one you use is your call:

| Way | Where it is kept | Later releases' rank and regex fixes |
|---|---|---|
| **A score:** `score_overrides` on the library in `instances.json`, e.g. `{"tigole": 2900, "av1": -750}` (or a score staged on Changes to apply) | Your `instances.json` | Still reach you: only that score is yours |
| **Per title:** Keep this copy, Efficient or Lossless | Your `overlay.json` and profiles | Still reach you |
| **Move a group to another rank:** **Move a release group** on the Ladder (see it first on **What if**, or `arrtool.py what-if --move GROUP=TIER`), then Run plan and Apply. Suggested ranks (on the Ladder) stage the same kind of move; What if, Ranks, Other guides and To fix's **Stage: block this group** link to the Ladder with the move filled in (1.1.2: the Ladder is the only place a rank change is staged) | Only the move, in `/config/rank-moves.json`, laid on top of the image's tier data | Still reach you for every group you didn't move; your move wins for the groups you did |
| **Place a whole x265 rank in one library:** ▲, ▼ or Move on its row on the Ladder, or `rank_places` in `instances.json` (`{"megusta": "top"}`, `{"megusta": "with:qxr"}`, `{"qxr": "slot:sartre"}`) | That library's `rank_places` | Still reach you: the score follows the ladder |
| **Move a group in one library only:** the same, with **in LIBRARY only** in the Ladder's Move a release group list (the Ladder's own library is picked first; What if's list fills it in), or `what-if --move GROUP=TIER --library NAME` | The move, under that library in `/config/rank-moves.json` | As above; in that library its own move wins over a move for every library |

The score keys for `score_overrides` are the left column of the x265 table above (`prof`, `sev`, `qxr`, `tigole` …)
and the keys in the Penalties and Bonuses tables (on a 4K or anime library, the pack's format names). An unknown key
stops the config from loading and lists the valid ones, and `verify` fails if a change lets a blocked release through
or lets a bonus alone trigger a re-download.

**Notes about the order (1.2.5).** `verify` also looks at whether the order of a Managed library's ranks makes sense, with
your scores, places, own ranks and styles in it. It scores made-up releases of every rank and says, in a `note` line:

- small bonuses lift a release over one of a better rank, or a better rank's release scores too little to replace a file
  of the next rank
- two releases of one rank would replace each other, or one small bonus alone would do it
- a release has two ranks, a group of a rank is blocked, or a block doesn't stop the best release
- the best made-up release is under the until score, or a rank reaches it only with bonuses
- a last-resort group or a re-post is lifted over a rank by its own score, or an old file with a legacy label is replaced
  by the lowest rank (1.3.0)

The Efficient and Lossless copies are looked at too, each with its own scores (1.3.0). A Lossless copy that keeps an until
score none of its releases reaches gets a note: upgrades of the titles in it never stop at a rank.

Each note names the releases and their scores. Formats of your own (`custom_formats`) aren't tried on the made-up names, and a
line says so. A note never fails `verify`, never stops the upgrade search and sends no
alert: your order may be on purpose. At most six are shown for a library. What `verify` failed on before still fails.
**Ladder** shows a library's notes too, folded under its table and with your staged changes in them (1.3.0). **This is on
purpose** puts a note away until its releases or scores change.

After a rank move, **Ladder → Groups → Ranks in use** lists each of your moves with the image's rank for
that group, says when the image's rank changed since your move (your move still wins), and has **Stage: this
version's rank** to take a move out through Changes to apply. Each Apply that changes `rank-moves.json` keeps the
old copy too: Settings → General → Config backups → Rank moves copies → **Roll back…** puts one back (a confirm lists
each group whose rank changes; then plan and Apply so the arrs get the old scores). The file looks like this:

```json
{"schema": 1, "moves": {"NTb": {"to": "t3", "shipped": ["x264 list br1"]}, "SomeGroup": {"to": "none", "shipped": ["lq_groups"]}}}
```

`to` is a rank (an x265 tier key, `t1` to `t3`, `lq`, or `none` to take the group out of every list); `shipped` is
where the image's data had the group when you moved it. Every command loads `data/tiers.json` and lays the moves on
top (`arrtool.load_tier_data`; `--rank-moves FILE` names another file). A move to a rank a later version no longer
has is left out and said, never a stop. `tools/generate.py` exports the shipped ranks only.

### One library first, from a terminal

A new version's ranks, or a move for every library, reach all your Managed libraries with one Apply on the page. To see it in
one library first, use the terminal. (A change you made for one library only, such as its own `score_overrides`, needs none
of this.) `plan` reads the saved settings, not what is staged on the page.

1. `plan --only sonarr` (your library's name). Read it. Its last lines name the plan file and the command for step 2.
2. `apply <plan file>`, with the flags that line shows. `apply` takes no `--only`: it writes what the plan holds, one library.
3. `verify --only sonarr` checks that library.
4. Look at the result: the Ladder, and what Sonarr or Radarr grabs over the next days.
5. Then `plan`, `apply <plan file>` and `verify` without `--only`, or **Run plan** and **Apply** on the page, for the rest.

Between steps 3 and 5 the other libraries still have the old scores, and the tool says so. That is expected:

- **Check for edits** and the full config check name them as different, or as waiting for Apply after an update. You may get an alert.
- The upgrade search doesn't start while a Managed library it would search isn't checked, and queue
  cleaning may leave "not an upgrade" downloads alone.
- **Apply** on the page writes every library, so don't press it before step 5.

### Moving a group in one library only

A library here is one Radarr or Sonarr in your config (a Managed one): its formats are its own, so a group can sit in
another rank there. Say a Disney library should rank Edge2020 (shipped in `compact`, 600) with QxR (3,700): on
**What if** pick Edge2020, `x265 QxR` and **in radarr-disney only**, read what changes in that library, then Stage,
Run plan and Apply. Only that library's formats change: its QxR format lists Edge2020 and its compact format no longer
does; every other library keeps the shipped rank. Scores don't move, so the ladder's promises (a Large x264 file
stays under Tier 6, a block stays a block) hold as before. To lift every group of a rank in one library instead, set
that rank's score with a Score override on Changes. A Disney *profile* inside one Radarr can't have its own ranks:
the formats belong to the Radarr, so give it its own Radarr or use a style.

The file then has schema 2, with the library's moves under `libraries`:

```json
{"schema": 2, "written_by": "1.0.8", "moves": {}, "libraries": {"radarr-disney": {"Edge2020": {"to": "qxr", "shipped": ["compact"]}}}}
```

How it works, and why it is safe:

- **One more layer, laid on last.** The moves for every library are laid on the shipped data as before (`Model.d`);
  a library's own moves are laid on that, only for that library (`Model.d_for`). Every format and score is built by
  `Builder`, which takes its library's data, so plan, apply, verify and drift change only that library. The
  library-aware reads that decide something (verify's invariants and parser cases, the audit's mis-scored files, the
  queue review and queue clean, the upgrade search's minimum rank) use the library's data too. Pages that show the one
  ladder (Other guides) show the ranks every library uses; Ranks in use lists each library move.
- **A library move wins in its library.** A move for every library never takes a library's own move out, and a
  library move never changes the move for every library. **Stage: every library's rank** on Ranks in use takes a
  library's move out.
- **Old files keep working.** A schema-1 file loads and means what it did. A file with no library move is still
  written as schema 1, so an older version reads it; `written_by` names the version that wrote it.
- **A newer file stops in words.** A schema this version doesn't know stops every command with one sentence naming
  the version that wrote it ("written by Optimizearr X (rank-moves schema N); this version reads schemas 1 and 2
  only"), never a traceback, and the file is left as it is. Update, or Roll back… to an older copy on Settings →
  General → Config backups; each Apply keeps the old file there, whichever schema.
- **Fail closed.** Staging refuses a library that isn't Managed (Read only or Language guards only: its ranks are
  never planned) and a move that would empty a rank in that library. A saved library move that can't be laid on (a
  rank this version lacks, one that would empty a rank) is left out and said, and `verify` fails for that library
  until you take it out, so the sweep stays locked. A move for a library the config no longer lists, or one made Read
  only since, does nothing and is said at load.
- **verify checks your moves.** Its built-in parser cases name groups at their shipped rank; a case that names a group
  you moved (for every library, or for this one) is replaced by one that checks the rank you moved it to.

**An old full copy.** Before rank-moves.json, a rank move saved a full copy of the tier data as `/config/tiers.json`,
used in place of the image's. That copy is still read until you convert it: the Ladder shows **Your rank moves
are in an old full copy** with **Stage the conversion** (Changes to apply links there), which stages one move per group the copy ranks differently
from the image (each marked *from your old tiers copy*) and lists any difference no single move makes (a group in a
WEB or scene list: the image's rank applies to it). When the copy's data version differs from the image's, a
difference can also be a rank an older version shipped: remove those lines before you Apply. Staging any rank move
while the copy is in use stages the conversion with it. On Apply, rank-moves.json goes live and the old copy is kept
as `state/config-backups/tiers-<date-time>.json` and no longer read. To undo the conversion, copy that file back to
`/config/tiers.json` and remove `/config/rank-moves.json`.

## Fixing a rank or regex in this repo (contributors)

To fix a real tier or regex bug in this repo, follow CONTRIBUTING.md, "Fixing a tier or regex": a fixture case first,
then the change in `data/tiers.json`, then the generated files and the tests. Then run `arrtool.py plan`, `apply` and
`verify` on your server.

Per-server tweaks (`score_overrides`, `bonus`, `tier_names`) belong in your `config/instances.json`, not here.

## Suggested ranks

For a release group none of your ranks or lists place, the tool suggests one from what the TRaSH and Dictionarry
checks last read (`trash-watch`, `dict-watch`): TRaSH first, Dictionarry as the second opinion. TRaSH's LQ and bad
dual-audio lists and Dictionarry's Banned lists suggest **LQ, blocked (never grabbed)**; TRaSH's HD Bluray / WEB Tier 0N and
Dictionarry's "Quality Tier N" (N 1 to 3) suggest **x264 Tier N** (the best one listed). No x265 rank is ever
suggested: the guides' x265 lists don't follow this ladder's order. The suggestion shows on To fix's new-group rows
("suggested: x264 Tier 2 (TRaSH)", with a link that fills the move in on the Ladder) and under **Suggested ranks**
on the Ladder's Groups tab, each with a Stage button (the usual `/changes/move`, for every library, so it is a rank move as above);
`groups-report` prints it too. Nothing is moved until you stage it and Apply.

**From your own grabs.** A new group neither guide knows gets an estimate from local data only (nothing is fetched):
the codec and source in its grabbed release names, their size an hour against the usual size of the groups you rank
(the last `group-audit`; without one, fixed sizes: 1 GB/h for x265, `lo_gbh` for x264 at 1080p) and the LQ title
patterns in `data/tiers.json`. It is never above x265 Tier 7 or x264 Tier 2, and never Tier 8 compact while a
library is on [Smallest files](#smallest-files-125), where that is the top rank; a big x264 encode (Large x264 size) is
told to stay unranked: as a file you own it keeps 2450, and a new Bluray release of it gets the 1200 lift; an x264 rank would score its releases higher but its files lower. To fix says it beside the rank list ("Suggested: x265 Tier 7
(based on 3 grabs: x265 WEB-DL, about 3 GB/h)") with an Open What if link, and picks it in the list only when at
least 3 grabs agree on codec, source, rank and size (within 2× of each other); otherwise the list stays on "pick a
rank…" and the row says "not enough to suggest". Leaving the group unranked (scores 0) is always an option, and
nothing is staged until you press **Stage this rank**.
