# System themes

The portfolio's web pages and generated reports share one set of colour themes,
defined once in [`themes/themes.toml`](../themes/themes.toml). A page never picks
a colour; it uses a named token, so switching the theme restyles every page that
follows this guide.

## The themes

| Theme | Scheme | Use |
|---|---|---|
| `midnight` | dark | Default dark; the Clockwork palette (bg `#0f1117`, accent `#5b7fff`) |
| `daylight` | light | Default light; bright rooms and print |
| `ember` | dark | Warm dark, easier on the eyes at night |
| `contrast-dark` | dark | High contrast dark: black and white with strong colours, for low vision and glare (formerly `contrast`; a saved `contrast` still resolves) |
| `contrast-light` | light | High contrast white: black on white with black outlines, for low vision and sunlight |
| `hulk` | dark | The Incredible Hulk: gamma green on deep purple, with a purple and green stripe under the top bar |
| `neon` | dark | Electric cyan, magenta and lime on near-black, with a four-colour neon stripe |
| `liberty` | light | Red, white and blue, like a Bomb Pop: navy accent, red status colour, and a red/white/blue stripe under the top bar |

With no saved choice a page follows the system: `daylight` when the system prefers
light, `midnight` otherwise. A page picks its theme in this order: `?theme=ember` on the URL,
then this site's own choice, then the **global theme**, then the system.

**This site** and **Everywhere** are the two scopes of the theme menu in the top bar. Choosing a
theme for *This site* is saved in the browser (`localStorage`, key `portfolio-theme`), and each
site is its own origin, so it applies to that site only. Choosing it *Everywhere* sets the global
theme on the server (`[global] theme` in the owner-only local layer, rendered into `theme.js` and
`chrome.js`), clears this site's own choice, and every site that has no choice of its own follows
it from its next page load. "Follow the global theme" in the menu drops a site's own choice.

The global theme can be read as JSON from `GET /_portfolio/global` on the site's own origin.
The write goes to `POST /_portfolio/global`, answered by `scripts/portfolio_theme_writer.py`
(127.0.0.1 only; the shared ingress routes the path to it and decides who may reach it). The
service also requires the `X-Portfolio-Global: 1` header and, when the browser sends `Origin`, the
same host, so a page on another origin cannot drive it. On a site with no such route the post fails
and the choice is kept for that site only, with a note in the menu. Set it from a terminal with
`scripts/portfolio_themes.py set-global NAME` (`none` clears it).

## Type

Colour themes do not choose a font. Every page shares one font and one page scale, from `[type]` in
`themes/themes.toml`:

| | |
|---|---|
| `font` | `system` (the portfolio default), `serif`, or `mono` |
| `size` | `tiny` (80%), `small` (90%), `medium` (100%, the current page), or `large` (125%) |

Pages set `font-family: var(--font)` and `font-size: var(--font-size)`, and `var(--mono)` for code.
`--font-size` stays the design size. The size is a zoom of the whole page, so a heading and a label
that sets its own pixel size grow and shrink together. A `data-font` / `data-size` attribute overrides
the published choice.

The font rotator and the size rotator sit beside the theme rotator. Each button steps to the next
choice, and its menu lists that choice only, so the font and the scale move independently. A choice
stays in this browser (`localStorage` keys `portfolio-font` and `portfolio-size`, or
`?font=serif&size=large` on a URL), the same way a colour theme does. The Themes page edits the shared default,
which is what a browser uses before it has a choice of its own. The faces and the four scales are a
fixed list: an editor cannot supply a font stack or a zoom value, because those values are written into CSS.

## Tokens

A theme may also set `stripe`, a CSS background for a 3px strip under the top bar (Liberty uses
a red, white and blue gradient); it is `transparent` elsewhere. Renaming a theme? Add the old
name under `[meta.aliases]` in `themes/themes.toml` so saved choices and `?theme=` links keep
working.

Every theme defines every token; `scripts/render_portfolio_theme.py` rejects a
theme with a missing token, a value that is not `#rrggbb`, or a default theme of
the wrong scheme.

| Token | Meaning |
|---|---|
| `--bg`, `--surface`, `--surface2` | page background, cards and panels, raised or hovered rows |
| `--border` | rules and outlines |
| `--text`, `--muted` | body text, secondary text |
| `--accent`, `--accent-dim`, `--accent-ink` | primary colour, its low-emphasis fill, and text on a solid accent fill |
| `--green`, `--red`, `--yellow`, `--purple` | status and chart colours |
| `--green-dim`, `--red-dim`, `--yellow-dim`, `--purple-dim` | fills that carry text in the matching colour |

Rules for pages:

- Write `var(--surface)`, never `#1a1d27`. A literal colour does not change with the theme.
- Put text on `--bg`, `--surface` or `--surface2` in `--text` or `--muted`; put a
  status colour on its own `-dim` fill. The tests hold these pairs to WCAG AA
  (4.5:1) in every theme.
- Use `--accent` for the primary action and selection, `--green`/`--red`/`--yellow`
  for pass/fail/warn, and `--purple` as a second chart series. Do not rely on
  colour alone for meaning; pair it with a word or a mark.
- Set nothing on `color-scheme` yourself; each theme declares it.

## Using the theme in a page

```html
<head>
  <style>/* contents of portfolio-theme.css */</style>
  <script>/* contents of portfolio-theme.js */</script>
</head>
<body>
  <select data-theme-switcher></select>
```

The top bar's theme control has two parts: a button that steps to the next theme on each
click, and a drop-down caret beside it that lists every theme as a menu (swatch, name and
light or dark), so a theme can be picked directly. Pages that build their own bar can get the
same by adding an empty `<div data-theme-menu></div>` (inside a `<details>`, so choosing a
theme closes it); the script fills it.

A top bar can offer a rotator instead of a menu: a `<button data-theme-cycle>`
steps to the next theme on each click (Midnight, Daylight, Ember, High contrast,
then Midnight again) and shows the current theme's icon and name. Put
`<span data-theme-icon></span><span data-theme-name></span>` inside it to control
the layout, or leave it empty and the script writes the text. Its label and tooltip
name the theme it will switch to. Other open tabs of the same site follow a change.

Generated reports and pages served from several places inline both files so the
page works from disk and behind a proxy. Place the script in `<head>` so the theme
is applied before first paint. `window.PortfolioTheme.set("ember")` switches from
code. A chart drawn as a standalone SVG cannot see the page's theme; use
`var(--token, #fallback)` with the Midnight value as the fallback, and inline the
SVG when it should follow the theme.

## The top bar for services

Every service behind the shared Caddy can show the portfolio top bar (Home, Lists, Media,
Search, System, Operations, Apps, and the theme rotator) with one line in its page template:

```html
<script src="/_portfolio/chrome.js" defer></script>
```

`themes/portfolio-chrome.js` is one self-contained script: it applies the theme,
defines the `--pf-*` tokens on the bar only (so the page keeps its own palette until it
adopts the tokens), builds the bar, and loads `/_portfolio/nav.json`. wiring-harness's
Caddy serves `/_portfolio/` from a shared directory on every proxied site; Clockwork
writes `nav.json` (and the script) into it. If the file or the directory is missing the
bar still shows the rotator, from the last navigation cached in the browser.

`nav.json`:

```json
{"home": {"label": "Home", "icon": "🏠", "url": "https://…/home"},
 "items": [
   {"label": "Lists", "icon": "✅", "menu": [
     {"label": "Groceries", "icon": "🛒", "url": "https://…/groceries"}]},
   {"label": "Operations", "mobile": "Ops", "icon": "📊", "menu": [
     {"section": "Monitoring"},
     {"label": "Metrics", "icon": "📈", "url": "https://…/", "service": true}]},
   {"label": "Apps", "icon": "🧩", "align": "right", "menu": [
     {"section": "Infrastructure"},
     {"label": "Bench", "icon": "🏁", "url": "https://…/", "service": true}]}]}
```

A menu entry with `"service": true` is highlighted when the page is on that site. Only
`http` and `https` URLs are used. The script does nothing on a page that already has a
Clockwork nav or a `.pf-topbar`, and nothing when the page has no `<body>`.

Pages that serve their own copy of the top bar markup instead should use
`themes/topbar.css` and `themes/topbar.js` as the reference for the styling.

## Making a service follow the theme

The top bar changes only itself. To make the page follow the theme, load the tokens and
use them in the page's CSS. Clockwork publishes both files next to `chrome.js`:

```html
<link rel="stylesheet" href="/_portfolio/theme.css">
<script src="/_portfolio/theme.js"></script>   <!-- synchronous: applies the saved theme before first paint -->
```

Then map the page's colours to tokens by role instead of by value:

| Page colour | Token |
|---|---|
| page background | `var(--bg)` |
| cards, panels, inputs | `var(--surface)`; raised or hovered `var(--surface2)` |
| rules and outlines | `var(--border)` |
| text, secondary text | `var(--text)`, `var(--muted)` |
| primary action; text on it | `var(--accent)`; `var(--accent-ink)` |
| status and series hues | `var(--green)` `var(--red)` `var(--yellow)` `var(--purple)` |
| a tinted fill carrying text in that hue | the matching `-dim` token |
| translucent tints | `color-mix(in srgb, var(--accent) 12%, transparent)` |

Rules that keep it working: delete the page's own dark-mode media query (the theme
replaces it); delete or rename page variables that share a token's name (`--bg: var(--bg)`
is a cycle) and alias the rest (`--panel: var(--surface)`); leave black shadows and scrims
alone; for data that needs its own hue, set `--hue` and mix it with tokens. Without the two
tags (direct access, no Caddy) tokens are undefined and the page falls back to the browser's
defaults, so keep the tags in every page head. A test in each repository keeps literal colours
out of its CSS (see crew-chief's `tests/test_theme.py`).

## One content width

Text boxes, tables, cards and media grids on a page share one column, so their left and right edges line up. This
applies to every page served under the portfolio top bar.

- The maximum width is `90rem` on every page, so desktop screens are used; narrower windows and phones fill the
  screen. It is set once on the page's content container
  (`main { box-sizing: border-box; max-width: 90rem; margin: 0 auto; }`), not per block. Full-width data dashboards
  and full-screen apps are the exception.
- Blocks fill that column: tables are `width: 100%` (never `auto`), and quotes, callouts and boxed text have no side
  margins of their own. Lists holding boxes drop their indent.
- A table too wide for the column scrolls inside a full-width wrapper (`overflow-x: auto`); it does not widen the page.
  Let long labels wrap before resorting to scrolling.
- Small controls (dropdowns, buttons), popups and dialogs keep their natural size.
- Check a change by comparing the rendered widths of those blocks at a desktop and a phone width.

## Deploying pages with less tooling

A page asks for the same `/_portfolio/*` files whether or not the shared Caddy or Clockwork is
present, and works under every agent profile and ingress. [Portfolio sites](portfolio-sites.md)
describes the central store, the resolution order, the fallback copy each repository keeps, and how
private repositories are enrolled.

## Changing or adding a theme

1. Edit `themes/themes.toml` (add a `[themes.<name>]` table with every token).
2. Run `python3 scripts/render_portfolio_theme.py` and commit the toml, the CSS and
   the JS together. `--check` (a pre-commit hook) fails on stale outputs.
3. `python3 -m unittest discover -s tests -p test_portfolio_theme.py` checks the
   contrast pairs and the completeness of every theme.
4. Consumers refresh their copies with
   `python3 scripts/render_portfolio_theme.py --install <repo>/<dir>`.

## Your own themes

The tracked themes are the portfolio's defaults. Your changes (a renamed or recoloured theme, themes of your
own, which themes are offered, saved colours and emoji) live in one owner-only file that is never committed:

```
~/.config/traction-control/themes.local.toml          0600
~/.config/traction-control/themes/rendered/           0700   the one rendered copy
~/.config/traction-control/sites/_shared/theme.css    a symlink to the rendered copy
```

```toml
[active]                       # which themes are offered, in menu order (omit for all)
themes = ["midnight", "daylight", "mine"]
[palette]                      # named colours to pick from when editing
brand = "#1f6feb"
[emoji]                        # named emoji to pick from for icons
rocket = "🚀"
[type]                         # the shared font and page scale (omit a field to keep the tracked one)
font = "serif"                 # system, serif or mono
size = "large"                 # tiny, small, medium or large
[override.midnight]            # change a tracked theme: label, icon, description, stripe, any token
label = "Night"
accent = "#ff8800"
[themes.mine]                  # a theme of your own, starting from a tracked one
based_on = "ember"
label = "Mine"
icon = "🚀"
[labels."/groceries"]          # a new name and/or icon for a card, menu entry or top-bar item
name = "Pantry"
icon = "🥫"
```

`scripts/portfolio_themes.py` reads, validates, merges and publishes it (`show`, `apply --stdin`, `render`,
`reset`, `check`, `path`). Validation is the tracked file's (every token a `#rrggbb` colour, defaults that
exist) plus limits, because the values end up in CSS and HTML: names are lowercase slugs, labels and
descriptions have no markup or comment markers, icons are non-ASCII symbols of at most 8 characters, and a
tracked theme cannot be redefined (override it instead). Nothing is written when validation fails.

**One render, linked.** The merged themes are rendered once into `themes/rendered/` and the store's `_shared`
files are relative symlinks to it, so there is a single copy rather than one per consumer, and replacing a copy
with a link is atomic. `portfolio_sites.py publish` and `check` understand this and keep the links. The
Caddy-served `/srv/portfolio-chrome` stays a *copy*: Caddy cannot read through an owner-only home directory.
Each repository's vendored fallback is the tracked theme and is not affected, so a page still works with no
local layer present.

**The library.** `themes/library.toml` is a tracked, curated list of colours (twelve hue families in five steps plus a
neutral ramp, using the widely used Tailwind CSS v3 palette values) and about a hundred and thirty emoji in
groups. `portfolio_themes.py show --json` returns it as `library` so an editor can offer a picker; it is
read-only, and what you save from it lands in your own `[palette]` and `[emoji]`.

**Names and icons.** `[labels."<id>"]` renames or re-icons a card or menu entry. The id is a Clockwork page's
path (`/groceries`), a registry service's name, or a fixed top-bar item (`nav:home`, `nav:clockwork`, `nav:lists`,
`nav:media`, `nav:services`). Names are up to 32 characters of plain text and icons are non-ASCII symbols, like
theme labels. They are rendered to `themes/rendered/labels.json` (owner-only, not a published asset) for
Clockwork to read; the desired state sent to `apply` is the complete set, so a call that leaves `labels` out
clears them.

The tracked `themes/portfolio-theme.*` files never contain your changes (`render_portfolio_theme.py --check`
ignores the local file). Clockwork's themes page edits this layer through `apply`.

## Adopting it in a repository

Vendor the two generated files (`--install`), inline them into the pages, use only
tokens in the page CSS, and add a test that the vendored files equal
`themes/portfolio-theme.{css,js}` whenever traction-control sits next to the
repository. `crew-chief` is the reference consumer. The Clockwork pages predate
the themes and still carry their own copy of the Midnight values; moving them to
tokens is tracked in `BACKLOG.md`.
