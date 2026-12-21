# Brother Label Printer — notes for agents

Self-hosted web app (FastAPI + vanilla JS, no build step) that prints labels on a networked
Brother QL printer (built and tested on a QL-820NWB). Used mostly from an iPhone in Safari, so
mobile responsiveness is the top UI priority. Published as a public GitHub repo, with an image
on GHCR that GitHub Actions builds.

Private deployment details (printer IP, Coolify app, current status) live in `CLAUDE.local.md`,
which is git-ignored. Never put LAN addresses or infrastructure IDs in tracked files.

## Layout

```
app/
  main.py        FastAPI routes: /api/config, /api/printer, /api/preview + /api/print (hardware),
                 /api/freeform/preview + /api/freeform/print, /healthz, static files
  config.py      every setting, read from env vars (documented in .env.example and README)
  hardware.py    fastener type list (code, name, has-length flag) shown as buttons
  render.py      hardware-mode renderer: continuous tape only, text along the tape
  freeform.py    freeform renderer: styled lines on any roll (die-cut, round, continuous)
  printer.py     SNMP roll detection, label catalog, TCP 9100 printing via brother_ql
  static/        index.html, app.js, style.css, manifest + icons (PWA / Add to Home Screen)
tests/smoke.py   renders labels through the API with TestClient; no printer needed
.github/workflows/docker.yml   smoke test, then multi-arch (amd64/arm64) build to ghcr.io/<owner>/brother-label-printer
```

## How a label gets made

- One renderer produces both the preview and the print data, so the preview matches the print.
  Keep it that way: never draw the preview in JS.
- Units: 300 dpi, `MM = 300 / 25.4` dots per mm.
- **Continuous tape:** the printer always feeds `lab.feed_margin` (35 dots, about 3 mm) before
  *and* after the image. `MAX_LENGTH_MM` counts both, so image length = max − 2 × feed. The
  default 31 mm (Stanley organizer bins) leaves about 25 mm for text.
- **12 mm tape** has only 106 printable dots across (about 9 mm). Text is drawn on a landscape
  canvas (along × across) and then `rotate(90, expand=True)`, because brother_ql needs the image
  exactly `dots_printable[0]` wide. If the width is wrong it silently rescales the image.
- Hardware layout `auto` uses two lines ("M3x20" / "SHCS") when that gives clearly bigger text
  (about 3.9 mm vs 2.9 mm caps). Font: DejaVu Sans Condensed Bold, from `fonts-dejavu-extra`
  in the image.
- Freeform layout is adapted from the user's older CLI label script: binary search for the
  largest base font size, per-line style multipliers, optional wrapping.

## Printer quirks (learned on real hardware)

- **Roll detection:** SNMP Printer-MIB OID `1.3.6.1.2.1.43.8.2.1.12.1.1` returns names like
  "12mm" or "62mm x 29mm". The raw ESC i S status over 9100 doesn't answer reliably on the
  QL-820NWB. The image installs `snmp` for `snmpget`. Results are cached for 8 s.
- **Across-tape offset:** brother_ql places 12 mm tape about 21 dots (1.8 mm) off-center on the
  QL-820NWB: text sat low, with the bottom line touching the edge. `ACROSS_OFFSET_MM` fixes this
  by changing brother_ql's `label_type_specs[id]['right_margin_dots']` for the duration of
  `convert()`, under the print lock. Positive moves the print toward the top of the text. The
  repo default is 0; the user's deployment uses 1.8 (still to be confirmed with a test print).
- `LENGTH_TRIM_MM` corrects physical length if a measured label differs from the setting.
- The first connection can fail while the printer wakes up; `send()` retries once after 2 s.
- `CHECK_MEDIA` makes printing refuse (HTTP 409) when the loaded roll isn't the one the label
  was rendered for.
- Library: `brother_ql-inventree` (a maintained fork), imported as `brother_ql`.

## UI conventions (iPhone Safari first)

- Every input is at least 16px so iOS doesn't zoom on focus. The length field uses
  `inputmode="decimal"`, which has no Return key, so Print sits next to it.
- The Print button handles `touchend` with `preventDefault` (ignoring drags) so the length field
  keeps focus and the number pad stays up between prints. Don't swap it for a plain `click`.
- No horizontal overflow: grids use `minmax(0, 1fr)`, `* { min-width: 0 }`, and
  `overflow-x: hidden` on html/body. Long `<select>` options used to push grids past the screen,
  which made Safari zoom the whole page out. Check new controls at 375 px wide.
- Keep it compact: a slim sticky preview strip, the length + Print row right under it, and
  rarely used options inside the "Label settings" `<details>`.
- Settings persist per device in localStorage (`bl.hw`, `bl.free`, `bl.mode`, `bl.recent`).
  The length field is deliberately not saved.

## Developing

```sh
python -m venv .venv && .venv/bin/pip install -r requirements.txt httpx
PRINTER_HOST=<printer-ip> .venv/bin/uvicorn app.main:app --reload --port 8000
.venv/bin/python -m tests.smoke
```

- Without a reachable printer, previews still work and printing returns HTTP 502.
- To check the UI, take Playwright screenshots at 375×667 and 393×852 with `is_mobile=True`.
  WebKit may not be installable in sandboxes; Chromium with an iPhone user agent is the
  fallback, but real Safari remains the final check.
- Look at rendered PNGs before calling a layout change done. Hardware previews come from
  `render.render(Params(...))`, freeform from `freeform.render(label_id, items)`.

## Deploying

- Pushing to `main` builds and publishes `ghcr.io/<owner>/brother-label-printer:latest` (plus
  sha and semver tags on `v*` tags). The GHCR package must stay public for pulls without login.
- On Coolify the app is a **Docker Image** resource on that tag. Redeploy after a build to pick
  up the new image.
- Coolify's health check runs `curl`/`wget` *inside* the container, which is why the image
  installs `curl`. Without it, deploys fail with "curl: not found" and roll back.
- The image also has its own Docker `HEALTHCHECK` on `/healthz`.

## Agent workflow gotchas

- Remote file tools may refuse to write `.env` or anything under `.github/`. Hand those files
  to the user instead of working around the restriction.
- `git push` (and any GitHub upload) may be blocked from agent sandboxes. Commit locally and ask
  the user to run `git push` from their own terminal.
- In mounted folders, git needs delete permission for its lock files and for `git mv`/`git rm`.
- Ask before printing anything on the real printer.
