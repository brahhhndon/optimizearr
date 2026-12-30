# fonts

The page can use one bundled, open-licensed variable font, cut in two files, with its license in `LICENSES/`, added in a
reviewed commit. The page serves them at `/ui/font-latin.woff2` and `/ui/font-rest.woff2` (the CSP allows
`font-src 'self'`) with an `@font-face` rule each. Unless both files are here the page uses the system font stack
(`system-ui`), which is the fallback in every case.

- `font-latin.woff2`: the letters of western and central European languages, digits, and the signs the pages use.
- `font-rest.woff2`: every other character. A browser fetches it only when a page shows one of them.

`tools/split_font.py` made both from Inter 4.1's `InterVariable.woff2` (SIL OFL 1.1, license in
`LICENSES/Inter-OFL.txt`, see NOTICE). It runs by hand when the font changes, never in the image.

Never fetch a font from the network at run time.
