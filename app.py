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

TAG_LABELS = {
    "praise": {"en": "Praise", "pt": "Louvor"},
    "worship": {"en": "Worship", "pt": "Adoração"},
    "kids": {"en": "Kids", "pt": "Infantil"},
    "hymn": {"en": "Hymn", "pt": "Hino"},
    "christmas": {"en": "Christmas", "pt": "Natal"},
    "easter": {"en": "Easter", "pt": "Páscoa"},
}
TAGS = list(TAG_LABELS)


@app.get("/")
def index():
    return render_template("index.html", tags=TAGS, tag_labels=TAG_LABELS)


@app.get("/templates/links.csv")
def links_template():
    content = "folder,source_url,playback_url\nnew-folder-1,,\n"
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
        "language": "Portuguese",
        "key": "E",
        "capo": "",
        "tempo": "",
        "timeSignature": "4/4",
        "tags": ["worship"],
        "lyrics_file": "lyrics.txt",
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
        images: list[Path] = []
        metadata: dict[str, Any] = {
            "title": request.form.get("title", "").strip(),
            "artist": request.form.get("artist", "").strip(),
            "composer": request.form.get("composer", "").strip(),
            "key": request.form.get("key", "").strip(),
            "language": request.form.get("language", "Portuguese"),
            "tags": request.form.getlist("tags"),
            "source": request.form.get("source_url", "").strip(),
            "playback_url": request.form.get("playback_url", "").strip(),
            "capo": request.form.get("capo", "").strip(),
            "tempo": request.form.get("tempo", "").strip(),
            "timeSignature": request.form.get("time_signature", "").strip(),
        }
        song_text = request.form.get("chord_sheet", "")
        if not metadata["title"] or not metadata["artist"] or not song_text.strip():
            return jsonify(error="Title, artist, and pasted chord sheet are required."), 400
        output = root / "output"
        try:
            result = process_single(metadata, images, output, use_ocr=False, song_text=song_text)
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
            result = process_bulk(archive_path, links_path, output, use_ocr=False)
        except Exception as exc:
            return jsonify(error=str(exc)), 400
        return send_file(result, as_attachment=True, download_name="gigboy-chordpro-output.zip")


@app.get("/health")
def health():
    return {"status": "ok"}


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
