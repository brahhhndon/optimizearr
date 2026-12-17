# fonts

The page can use one bundled, open-licensed variable font. Put it here as `font.woff2`, with its license in
`LICENSES/`, in a reviewed commit. The page then serves it at `/ui/font.woff2` (the CSP allows `font-src 'self'`) and
adds an `@font-face` rule for it. With no file here the page uses the system font stack (`system-ui`), which is the
fallback in every case.

Never fetch a font from the network at run time.

Today: `font.woff2` is Inter 4.1's `InterVariable.woff2` (SIL OFL 1.1, license in `LICENSES/Inter-OFL.txt`, see NOTICE).
