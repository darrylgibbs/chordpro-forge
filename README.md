# ChordPro Worksheet

> **Transparency notice:** This project was vibe-coded with AI assistance for Darryl as a companion utility for preparing user-supplied chord sheets for import into GigBoy. It is not affiliated with, endorsed by, or maintained by GigBoy. Generated files should be reviewed before import, and users should process only material they are authorized to use.

## License and ownership

The original source code, tests, documentation, templates, and interface created for this repository by Darryl and AI assistance are released under the **MIT License** in the [`LICENSE`](LICENSE) file. The MIT License permits copying, modification, redistribution, and commercial use, provided the copyright and license notice are retained.

This license does **not** claim ownership of anything supplied by users or owned by third parties. In particular, it does not cover:

- GigBoy, its source code, trademarks, branding, or other project assets.
- Third-party libraries, base images, fonts, icons, or other dependencies; each remains under its own applicable license.
- User-provided lyrics, chord sheets, screenshots, URLs, recordings, or other song material.
- Copyrighted song content copied from a third-party website.

No user-provided song content is included in the repository. Examples and tests use generic placeholder text only. Before publishing changes, check that no real lyrics, screenshots, downloaded media, private URLs, credentials, or generated song files have been added.

Attribution to this repository is appreciated but not required beyond the MIT License notice.

A small self-hosted Flask/Docker app for turning **manually pasted chord sheets** into clean ChordPro files for GigBoy.

The workflow is intentionally deterministic:

1. Copy the chord-and-lyric text from a page.
2. Paste it into the worksheet.
3. Enter the song facts yourself.
4. Download the generated `.cho` file.
5. Import it into GigBoy and review it.

This version does not use OCR, screenshots, automatic scraping, or guessed metadata in the primary workflow.

## What changed

The app now treats pasted text as the source of truth. The user supplies:

- Song title
- Artist or band
- Composer / author (worksheet reference only; not exported)
- Main key / tom
- Song language
- Time signature
- Optional capo and tempo
- Tags
- Chord sheet text

The converter's job is only to transform chord rows above lyric rows into inline ChordPro markers and to keep the generated file clean.

## Output contract

The generated file uses YAML frontmatter compatible with the GigBoy importer examined for this project:

```yaml
---
title: Example Song
artist: Example Artist
language: pt
tags: [worship, kids]
key: E
timeSignature: 4/4
---
```

The song body contains only:

- ChordPro lyric lines
- Inline `[Chord]` markers
- Readable section comments such as `{comment: Refrão}`
- Chord-only lines for intros or instrumentals when supplied

The body does **not** contain:

- OCR artifacts
- Guitar tablature
- `{language: ...}`, `{tags: ...}`, or `{youtube: ...}` directives
- Processing notes
- Scraped guesses

Only fields that the current GigBoy importer reliably maps are emitted. Composer, source, and playback metadata are intentionally omitted rather than being written into the file and then silently discarded.

## Example conversion

Input:

```text
E              A
Example lyric line one
             E
Example lyric line two
```

Output:

```chordpro
[E]Example lyric line [A]one
[E]Example lyric line two
```

The converter also understands already-inline ChordPro and does not double-process it.

## Run locally

Requirements:

- Docker Engine
- Docker Compose v2
- A host that can expose port 8080

From this directory:

```bash
docker compose up --build
```

Open:

```text
http://localhost:8080
```

Stop it with:

```bash
docker compose down
```

For a clean rebuild after changing files:

```bash
docker compose down --remove-orphans --volumes --rmi local
docker compose build --no-cache --pull
docker compose up -d --force-recreate
```

## Individual workflow

Use **Build one song**:

1. Enter the title and artist.
2. Enter the key and other GigBoy-supported facts.
3. Paste the copied chord sheet into the large text area.
4. Click **Convert and download .cho**.
5. Import the file into GigBoy.

The form does not require screenshots. The spacing in pasted text is useful because it preserves the relationship between chord rows and lyric rows.

## Bulk workflow

Use **Build a batch** with a ZIP containing one folder per song:

```text
songs.zip
├── song-one/
│   ├── metadata.json
│   └── lyrics.txt
└── song-two/
    ├── metadata.json
    └── chordpro.txt
```

Text files are preferred in this order:

1. `lyrics.txt`
2. `chordpro.txt`
3. `song.txt`

A folder's `metadata.json` must contain at least `title` and `artist`.

Example:

```json
{
  "title": "Example Song",
  "artist": "Example Artist",
  "language": "Portuguese",
  "key": "E",
  "timeSignature": "4/4",
  "tags": ["worship", "kids"]
}
```

The current workflow does not export source or playback links because GigBoy's importer does not map them from imported files. The links template remains available only for possible future use.

## Templates

The app exposes downloadable templates:

- `/templates/metadata.json`
- `/templates/links.csv`

They are also linked from the **Output rules** panel.

## Tags

The initial controlled tag list is:

- Praise
- Worship
- Kids
- Hymn
- Christmas
- Easter

Custom tags remain possible through `metadata.json` in bulk mode.

## Project structure

```text
app.py                Flask routes, forms, and downloads
processor.py          Metadata rendering, pasted-text conversion, and ZIP processing
converter.py          Chord-row and inline-ChordPro conversion
test_converter.py     Converter regression tests
requirements.txt      Python dependencies
Dockerfile             Container definition
docker-compose.yml     Deployment configuration
templates/index.html   Bilingual worksheet UI
static/style.css       Nord-inspired responsive theme
static/app.js          Language switcher and tabs
examples/              Downloadable example templates
```

## Development checks

Run from `/home/darryl/chordpro-web`:

```bash
python3 -m unittest -q test_converter.py
python3 -m py_compile app.py processor.py converter.py
```

The batch importer tests remain in `/home/darryl/chordpro-batch`:

```bash
python3 -m unittest -q test_song_importer.py
```

## Scope and safety

Use lyrics, chord sheets, screenshots, and links that you supplied or are authorized to process. The app does not bypass CAPTCHA, login walls, robots rules, rate limits, or other access controls, and it does not automatically copy lyrics from third-party websites.
