# Brother Label Printer

A small self-hosted web app for printing labels on a networked Brother QL label printer
(built for the QL-820NWB). It's made for a phone: pick a fastener, punch in a length on the
number pad, tap Print.

<p>
  <img src="docs/hardware.png" width="300" alt="Hardware mode">
  &nbsp;
  <img src="docs/freeform.png" width="300" alt="Freeform mode">
</p>

## Features

**Hardware mode** – labels for fastener bins on 12 mm continuous tape
- Size buttons (M1.6 … M12, or type any size) and type buttons (SHCS, BHCS, FHCS, INSERT, NUT, NYLOC, SQ NUT, T-NUT, WASHER)
- Length field opens the numeric keypad on iPhone/Android. After each print the field clears and the
  keypad stays up, so you can do a whole organizer quickly: `20` → Print → `25` → Print …
- Max label length (default 31 mm, which fits Stanley organizer bins), feed margins included
- Auto layout puts the type on a second line when that makes the text bigger
- Optional fixed text height, so every bin's label matches
- Recent prints list for quick reprints

**Freeform mode** – any text on any roll
- Line-by-line editor with Title / Bold / Text / Small styles, alignment, border and wrap
- Uses the roll that's loaded in the printer (or pick one: 62×29, 29×90, 62 mm continuous, round, …)

**Both modes**
- Live preview, drawn by the same code that makes the print data, shown at true proportions
- The page shows which roll is loaded (read from the printer over SNMP) and refuses to print
  a label made for a different roll
- Add to Home Screen for a full-screen, app-like page

## Run it

Needs Docker and a Brother QL printer that your Docker host can reach on TCP port 9100
(and UDP 161 for reading the loaded roll).

```sh
git clone https://github.com/jmedlin/brother-label-printer.git
cd brother-label-printer
cp .env.example .env        # set PRINTER_HOST to your printer's IP
docker compose up -d
```

Open `http://<docker-host>:8000`.

The compose file pulls the prebuilt image `ghcr.io/jmedlin/brother-label-printer` (amd64 and arm64).
To build it yourself, uncomment `build: .` in `docker-compose.yml`.

### Coolify

1. New resource → **Public repository** → this repo's URL → build pack **Docker Compose**.
2. In **Environment Variables**, set `PRINTER_HOST` (and anything else from `.env.example`).
3. Give the `labels` service a domain, then deploy.

## Settings

All settings are environment variables (see `.env.example`):

| Variable | Default | |
|---|---|---|
| `PRINTER_HOST` | – (required) | Printer IP or hostname |
| `PRINTER_PORT` | `9100` | Raw print port |
| `PRINTER_MODEL` | `QL-820NWB` | Any model [brother_ql](https://github.com/matmair/brother_ql-inventree) supports |
| `LABEL_ID` | `12` | Tape for hardware mode (`12` = 12 mm continuous, `29` = 29 mm continuous, …) |
| `MAX_LENGTH_MM` | `31` | Default max label length, feed margins included |
| `MIN_LENGTH_MM` | `15` | Shortest label when "Trim to text" is on |
| `LENGTH_TRIM_MM` | `0` | Length calibration (see below) |
| `ACROSS_OFFSET_MM` | `0` | Shift across the tape (see below) |
| `CHECK_MEDIA` | `true` | Check the loaded roll over SNMP before printing |
| `SNMP_COMMUNITY` | `public` | SNMP read community |
| `SIZES` | M1.6 … M12 | Comma-separated size buttons |
| `PORT` | `8000` | Host port for `docker compose` |

### Label length

On continuous tape the printer feeds about 3 mm before and after the printed area, and the app
counts both in the max length. If your labels come out a little long or short, print one at
31 mm, measure it, and set `LENGTH_TRIM_MM` to the difference (measured − 31).

### Centering across the tape

brother_ql positions narrow tape a fixed distance from the edge of the print head, and on some
printers the text lands off-center (on a QL-820NWB with 12 mm tape it sat about 1.8 mm low).
Set `ACROSS_OFFSET_MM` to move it: positive moves the text toward its top edge, negative toward its bottom.

## Development

```sh
python -m venv .venv && .venv/bin/pip install -r requirements.txt httpx
PRINTER_HOST=192.168.1.50 .venv/bin/uvicorn app.main:app --reload
.venv/bin/python -m tests.smoke     # renders sample labels, no printer needed
```

The fastener types live in `app/hardware.py`.

## License

MIT
