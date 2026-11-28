from __future__ import annotations

import csv
import io
import json
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import Any

from flask import Flask, jsonify, render_template, request, send_file

from processor import process_bulk, process_single

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 250 * 1024 * 1024

TAGS = [
    "praise",
    "worship",
    "kids",
    "hymn",
    "christmas",
    "easter",
]


@app.get("/")
def index():
    return render_template("index.html", tags=TAGS)


@app.get("/templates/links.csv")
def links_template():
    content = "folder,youtube,spotify,youtube_music,deezer\nnew-folder-1,,,,\n"
    return send_file(
        io.BytesIO(content.encode("utf-8")),
        mimetype="text/csv",
        as_attachment=True,
        download_name="links-template.csv",
    )


@app.get("/templates/metadata.json")
def metadata_template():
    content = {
        "title": "Song title",
        "artist": "Artist or band",
        "composer": "",
        "key": "",
        "language": "Portuguese",
        "bpm": "",
        "time": "4/4",
        "duration": "",
        "genre": "Gospel",
        "tags": ["worship"],
        "source": "",
        "youtube_url": "",
        "spotify_url": "",
        "youtube_music_url": "",
        "deezer_url": "",
    }
    return send_file(
        io.BytesIO((json.dumps(content, ensure_ascii=False, indent=2) + "\n").encode("utf-8")),
        mimetype="application/json",
        as_attachment=True,
        download_name="metadata-template.json",
    )


def _save_uploads(files, target: Path) -> list[Path]:
    saved = []
    for uploaded in files:
        if not uploaded or not uploaded.filename:
            continue
        name = Path(uploaded.filename).name
        path = target / name
        uploaded.save(path)
        saved.append(path)
    return saved


@app.post("/api/single")
def single():
    with tempfile.TemporaryDirectory(prefix="chordpro-single-") as temp:
        root = Path(temp)
        image_dir = root / "images"
        image_dir.mkdir()
        images = _save_uploads(request.files.getlist("screenshots"), image_dir)
        metadata: dict[str, Any] = {
            "title": request.form.get("title", "").strip(),
            "artist": request.form.get("artist", "").strip(),
            "composer": request.form.get("composer", "").strip(),
            "key": request.form.get("key", "").strip(),
            "language": request.form.get("language", "Portuguese"),
            "genre": request.form.get("genre", "").strip(),
            "tags": request.form.getlist("tags"),
            "source": request.form.get("source", "").strip(),
            "youtube_url": request.form.get("youtube_url", "").strip(),
            "spotify_url": request.form.get("spotify_url", "").strip(),
            "youtube_music_url": request.form.get("youtube_music_url", "").strip(),
            "deezer_url": request.form.get("deezer_url", "").strip(),
        }
        if not metadata["title"] or not metadata["artist"]:
            return jsonify(error="Title and artist are required."), 400
        output = root / "output"
        try:
            result = process_single(metadata, images, output, use_ocr=True)
        except Exception as exc:
            return jsonify(error=str(exc)), 400
        return send_file(result, as_attachment=True, download_name=result.name)


@app.post("/api/bulk")
def bulk():
    archive = request.files.get("archive")
    links = request.files.get("links")
    if not archive or not archive.filename:
        return jsonify(error="A ZIP archive is required."), 400
    with tempfile.TemporaryDirectory(prefix="chordpro-bulk-") as temp:
        root = Path(temp)
        archive_path = root / "input.zip"
        archive.save(archive_path)
        links_path = None
        if links and links.filename:
            links_path = root / "links.csv"
            links.save(links_path)
        output = root / "output"
        try:
            result = process_bulk(archive_path, links_path, output, use_ocr=True)
        except Exception as exc:
            return jsonify(error=str(exc)), 400
        return send_file(result, as_attachment=True, download_name="gigboy-chordpro-output.zip")


@app.get("/health")
def health():
    return {"status": "ok"}


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
