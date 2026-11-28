from __future__ import annotations

import csv
import json
import re
import shutil
import subprocess
import tempfile
import unicodedata
import zipfile
from pathlib import Path
from typing import Any, Iterable

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp"}


def slugify(*parts: str) -> str:
    text = "-".join(str(p).strip() for p in parts if str(p).strip())
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return text or "untitled-song"


def _directive(name: str, value: Any) -> str:
    value = str(value or "").strip()
    return f"{{{name}: {value}}}" if value else ""


def _ocr(images: Iterable[Path]) -> str:
    if shutil.which("tesseract") is None:
        raise RuntimeError("Tesseract is not installed in the container.")
    chunks: list[str] = []
    for image in sorted(images):
        result = subprocess.run(
            ["tesseract", str(image), "stdout", "-l", "por+eng"],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(f"OCR failed for {image.name}: {result.stderr.strip()}")
        text = result.stdout.strip()
        if text:
            chunks.append(f"{{comment: OCR source: {image.name}}}\n{text}")
    return "\n\n".join(chunks)


def _text_for_folder(folder: Path, use_ocr: bool) -> str:
    for filename in ("lyrics.txt", "chordpro.txt", "song.txt"):
        path = folder / filename
        if path.exists():
            return path.read_text(encoding="utf-8")
    if use_ocr:
        return _ocr(p for p in folder.iterdir() if p.suffix.lower() in IMAGE_EXTENSIONS)
    return ""


def _metadata(folder: Path) -> dict[str, Any]:
    path = folder / "metadata.json"
    if not path.exists():
        raise ValueError(f"{folder.name}: metadata.json is required")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not data.get("title") or not data.get("artist"):
        raise ValueError(f"{folder.name}: metadata.json needs title and artist")
    return data


def _apply_links(data: dict[str, Any], links: dict[str, dict[str, str]]) -> dict[str, Any]:
    row = links.get(data.get("folder_id", ""), {})
    merged = dict(data)
    key_map = {
        "youtube": "youtube_url",
        "spotify": "spotify_url",
        "youtube_music": "youtube_music_url",
        "deezer": "deezer_url",
    }
    for provider, url in row.items():
        if url and provider in key_map:
            merged[key_map[provider]] = url
    return merged


def _read_links(path: Path | None) -> dict[str, dict[str, str]]:
    if not path:
        return {}
    result: dict[str, dict[str, str]] = {}
    with path.open(newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            folder = (row.get("folder") or "").strip()
            if folder:
                result[folder] = {k: (v or "").strip() for k, v in row.items() if k != "folder"}
    return result


def _render(data: dict[str, Any], song_text: str) -> str:
    lines = [_directive("title", data["title"]), _directive("artist", data["artist"])]
    field_map = {
        "composer": "composer", "author": "author", "key": "key", "language": "language",
        "bpm": "bpm", "time": "time", "duration": "duration", "genre": "genre",
        "source": "source", "youtube_url": "youtube", "spotify_url": "spotify",
        "youtube_music_url": "youtube_music", "deezer_url": "deezer",
    }
    for key, directive in field_map.items():
        if data.get(key):
            lines.append(_directive(directive, data[key]))
    tags = data.get("tags", [])
    if isinstance(tags, str):
        tags = [tags]
    if tags:
        lines.append(_directive("tags", ", ".join(str(tag) for tag in tags)))
    lines += ["", "{comment: Generated from user-provided lyrics or screenshot OCR}", "", song_text.strip()]
    return "\n".join(lines).rstrip() + "\n"


def build_song(data: dict[str, Any], song_text: str, output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"{slugify(data['artist'], data['title'])}.cho"
    path.write_text(_render(data, song_text), encoding="utf-8")
    return path


def process_single(data: dict[str, Any], images: list[Path], output_dir: Path, use_ocr: bool) -> Path:
    song_text = _ocr(images) if use_ocr and images else ""
    return build_song(data, song_text, output_dir)


def process_bulk(archive: Path, links_path: Path | None, output_dir: Path, use_ocr: bool) -> Path:
    links = _read_links(links_path)
    with tempfile.TemporaryDirectory(prefix="chordpro-unzip-") as temp:
        unpacked = Path(temp)
        with zipfile.ZipFile(archive) as source:
            for info in source.infolist():
                target = (unpacked / info.filename).resolve()
                if not str(target).startswith(str(unpacked.resolve()) + "/"):
                    raise ValueError("Unsafe ZIP path detected")
            source.extractall(unpacked)
        songs = sorted(p for p in unpacked.iterdir() if p.is_dir())
        if not songs:
            raise ValueError("ZIP must contain one or more song folders")
        output_dir.mkdir(parents=True, exist_ok=True)
        for folder in songs:
            data = _metadata(folder)
            data["folder_id"] = folder.name
            data = _apply_links(data, links)
            build_song(data, _text_for_folder(folder, use_ocr), output_dir)
        result = output_dir / "gigboy-chordpro-output.zip"
        with zipfile.ZipFile(result, "w", compression=zipfile.ZIP_DEFLATED) as archive_out:
            for file in sorted(output_dir.glob("*.cho")):
                archive_out.write(file, file.name)
        return result
