# ChordPro Forge

ChordPro Forge is a small self-hosted Docker web app for turning user-provided song screenshots or lyric/chord text into GigBoy-ready ChordPro files.

It supports individual songs and bulk ZIP processing, English/Brazilian Portuguese UI switching, metadata, tags, and links to YouTube, Spotify, YouTube Music, and Deezer.

The app is designed for material you supplied or are authorized to process. It does not bypass anti-scraping controls or fetch and reproduce copyrighted lyrics from third-party websites.

## Features

- Individual-song form with multiple screenshot uploads
- Bulk ZIP upload with one folder per song
- Optional `links.csv` joined by folder name
- Portuguese as the default song language
- English / Brazilian Portuguese interface switcher
- British and Brazilian flag language controls
- Nord-inspired dark, high-contrast responsive layout
- Predefined tags: praise, worship, kids, hymn, Christmas, Easter
- Custom tags through bulk `metadata.json`
- Downloadable `metadata.json` and `links.csv` templates
- Tesseract OCR with Portuguese and English language data
- Individual `.cho` download
- Bulk ZIP download containing `.cho` files
- ZIP path-traversal validation

## Requirements

For the recommended deployment:

- Docker Engine
- Docker Compose v2
- A server or laptop where the container can listen on port 8080

The Docker image installs:

- Python 3.12
- Flask
- Gunicorn
- Tesseract OCR
- Portuguese Tesseract language data

## Run locally

From this directory:

```bash
docker compose up --build
```

Open:

```text
http://localhost:8080
```

Stop the app with:

```bash
docker compose down
```

The Compose file uses `restart: unless-stopped`, so the service will come back after a host reboot while Docker is running.

## Individual mode

Fill in the title and artist, select the song language, add optional metadata and tags, upload screenshots in reading order, and add any available music links.

The generated file includes metadata such as:

```text
{title: Fruto do Espírito}
{artist: Minha Vida É Uma Viagem}
{key: E}
{language: Portuguese}
{tags: worship, kids}
{youtube: https://www.youtube.com/watch?v=...}
```

The form defaults the song language to Portuguese even when the interface is displayed in English.

## Bulk mode

Create a ZIP with one folder per song:

```text
songs.zip
├── new-folder-1/
│   ├── metadata.json
│   ├── screenshot-01.png
│   └── screenshot-02.png
└── new-folder-2/
    ├── metadata.json
    └── lyrics.txt
```

The folder name may be random. `metadata.json` supplies the reliable song identity and output filename.

Upload the ZIP and, optionally, a `links.csv` file. The app returns:

```text
gigboy-chordpro-output.zip
├── artist-one-song-one.cho
├── artist-two-song-two.cho
└── ...
```

## Bulk `metadata.json`

Required fields:

```json
{
  "title": "Song title",
  "artist": "Artist or band"
}
```

Full example:

```json
{
  "title": "Fruto do Espírito",
  "artist": "Minha Vida É Uma Viagem",
  "composer": "Daniel Ludtke",
  "key": "E",
  "language": "Portuguese",
  "bpm": "",
  "time": "4/4",
  "duration": "",
  "genre": "Gospel",
  "tags": ["worship", "kids"],
  "source": "https://example.com/song",
  "youtube_url": "",
  "spotify_url": "",
  "youtube_music_url": "",
  "deezer_url": ""
}
```

The built-in `/templates/metadata.json` endpoint downloads the same structure as a ready-to-edit file.

## Bulk `links.csv`

Use the folder name as the deterministic match key:

```csv
folder,youtube,spotify,youtube_music,deezer
new-folder-1,https://www.youtube.com/watch?v=...,https://open.spotify.com/track/...,https://music.youtube.com/watch?v=...,https://www.deezer.com/track/...
new-folder-2,,,,
```

The built-in `/templates/links.csv` endpoint downloads a blank template.

The association is performed by ordinary script logic, not AI. A link in `metadata.json` takes precedence over the corresponding CSV value.

## Input text and OCR

Inside each song folder, the processor checks for:

1. `lyrics.txt`
2. `chordpro.txt`
3. `song.txt`
4. Screenshot OCR when no text file exists

OCR is best effort. Review chord names, Portuguese accents, section boundaries, and chord placement before importing into GigBoy.

## Project structure

```text
app.py                 Flask routes, forms, downloads
processor.py           OCR, metadata, links, ChordPro, ZIP processing
requirements.txt       Python runtime dependencies
Dockerfile             Container image definition
docker-compose.yml     Local/server deployment
 templates/index.html  Bilingual web interface
 static/style.css      Nord-style responsive theme
 static/app.js         Language switcher and tabs
 examples/              Downloadable example templates
```

## Configuration and deployment

For a reverse-proxy deployment, proxy the public HTTPS hostname to port 8080 on the machine running the container. Put TLS, authentication, and request-size limits at the reverse proxy.

The application currently stores uploads in temporary directories and returns generated files directly. It does not persist a song library or user accounts.

Before exposing it publicly, add at least:

- Authentication
- HTTPS
- Reverse-proxy upload-size limits
- Rate limiting
- Automatic cleanup of failed or abandoned jobs
- Malware scanning for uploaded archives and images
- Persistent job logs if auditability is needed

## Troubleshooting

### Docker cannot connect

Check that Docker is installed and running:

```bash
docker version
docker compose version
```

### Port 8080 is already in use

Change the host-side port in `docker-compose.yml`, for example:

```yaml
ports:
  - "8090:8080"
```

Then open `http://localhost:8090`.

### OCR reports missing Tesseract

Rebuild the image:

```bash
docker compose build --no-cache
docker compose up
```

### A bulk folder is rejected

Confirm that it contains a valid `metadata.json` with both `title` and `artist`. The app intentionally reports and rejects incomplete song folders rather than creating misleading filenames.

## Development checks

The processing module can be syntax-checked without Docker:

```bash
python3 -m py_compile app.py processor.py
```

The current repository keeps the processing logic separate from the web UI so it can also be reused by a command-line interface or background worker later.

## Scope and safety

Use the application only for screenshots, lyrics, and links that you supplied or are authorized to process. It does not defeat CAPTCHA, login walls, rate limits, robots rules, or other access controls, and it should not be used to bulk-copy copyrighted lyrics from third-party websites.
