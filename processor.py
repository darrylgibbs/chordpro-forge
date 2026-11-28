from __future__ import annotations

import csv
import json
import io
import re
import shutil
import subprocess
import tempfile
import unicodedata
import zipfile
from pathlib import Path
from typing import Any, Iterable

from converter import OCRLine, OCRWord, convert_ocr_lines, convert_plain_text

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp"}


def slugify(*parts: str) -> str:
    text = "-".join(str(p).strip() for p in parts if str(p).strip())
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return text or "untitled-song"


def _directive(name: str, value: Any) -> str:
    value = str(value or "").strip()
    return f"{{{name}: {value}}}" if value else ""


def _language_code(value: Any) -> str:
    value = str(value or "Portuguese").strip().lower()
    return {"portuguese": "pt", "pt-br": "pt", "english": "en"}.get(value, value or "pt")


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
            chunks.append(text)
    return "\n\n".join(chunks)


def _ocr_chordpro(images: Iterable[Path]) -> str:
    """OCR screenshots with TSV geometry, then convert layout to ChordPro."""
    if shutil.which("tesseract") is None:
        raise RuntimeError("Tesseract is not installed in the container.")
    output: list[str] = []
    for image in sorted(images):
        result = subprocess.run(
            ["tesseract", str(image), "stdout", "--psm", "6", "-l", "por+eng", "tsv"],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(f"OCR failed for {image.name}: {result.stderr.strip()}")
        rows = csv.DictReader(io.StringIO(result.stdout), delimiter="\t")
        grouped: dict[tuple[str, str, str], list[OCRWord]] = {}
        for row in rows:
            text = (row.get("text") or "").strip()
            if not text:
                continue
            try:
                confidence = float(row.get("conf") or -1)
                if confidence >= 0 and confidence < 18:
                    continue
                word = OCRWord(
                    text=text,
                    left=int(row.get("left") or 0),
                    top=int(row.get("top") or 0),
                    width=int(row.get("width") or 0),
                    height=int(row.get("height") or 0),
                )
            except (TypeError, ValueError):
                continue
            key = (row.get("block_num", "0"), row.get("par_num", "0"), row.get("line_num", "0"))
            grouped.setdefault(key, []).append(word)
        lines = [OCRLine(sorted(words, key=lambda word: word.left)) for words in grouped.values()]
        lines.sort(key=lambda line: (line.top, line.left))
        converted = convert_ocr_lines(lines)
        if converted:
            output.append(converted)
    return "\n\n".join(output)


def _text_for_folder(folder: Path, use_ocr: bool) -> str:
    for filename in ("lyrics.txt", "chordpro.txt", "song.txt"):
        path = folder / filename
        if path.exists():
            return convert_plain_text(path.read_text(encoding="utf-8"))
    raise ValueError(f"{folder.name}: add lyrics.txt, chordpro.txt, or song.txt; screenshots are not processed")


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
        "youtube": "playback_url",
        "playback_url": "playback_url",
        "source_url": "source",
        "spotify": "playback_url",
        "youtube_music": "playback_url",
        "deezer": "playback_url",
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
    """Render the GigBoy-compatible YAML frontmatter plus ChordPro body."""
    tags = data.get("tags", [])
    if isinstance(tags, str):
        tags = [tag.strip() for tag in tags.split(",") if tag.strip()]
    frontmatter = ["---", f"title: {data['title']}", f"artist: {data['artist']}"]
    fields = (
        ("language", _language_code(data.get("language"))),
        ("tags", f"[{', '.join(str(tag) for tag in tags)}]" if tags else ""),
        ("key", data.get("key")),
        ("capo", data.get("capo")),
        ("tempo", data.get("bpm") or data.get("tempo")),
        ("timeSignature", data.get("time") or data.get("timeSignature")),
    )
    for key, value in fields:
        if value not in (None, ""):
            frontmatter.append(f"{key}: {value}")
    frontmatter += ["---", "", song_text.strip()]
    return "\n".join(frontmatter).rstrip() + "\n"


def build_song(data: dict[str, Any], song_text: str, output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"{slugify(data['artist'], data['title'])}.cho"
    path.write_text(_render(data, song_text), encoding="utf-8")
    return path


def process_single(
    data: dict[str, Any],
    images: list[Path],
    output_dir: Path,
    use_ocr: bool,
    song_text: str = "",
) -> Path:
    # Pasted chord sheets are the primary source. OCR remains only as a legacy fallback.
    body = convert_plain_text(song_text) if song_text.strip() else ""
    if not body and use_ocr and images:
        body = _ocr_chordpro(images)
    if not body:
        raise ValueError("The chord sheet is empty after conversion.")
    return build_song(data, body, output_dir)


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
        manifest_rows: list[dict[str, str]] = []
        for folder in songs:
            data = _metadata(folder)
            data["folder_id"] = folder.name
            data = _apply_links(data, links)
            build_song(data, _text_for_folder(folder, use_ocr), output_dir)
            tags = data.get("tags", [])
            if isinstance(tags, list):
                tags = ", ".join(str(tag) for tag in tags)
            manifest_rows.append({
                "folder": folder.name,
                "file": f"{slugify(data['artist'], data['title'])}.cho",
                "title": str(data.get("title", "")),
                "artist": str(data.get("artist", "")),
                "author_or_composer": str(data.get("author") or data.get("composer") or ""),
                "language": str(data.get("language", "Portuguese")),
                "tags": str(tags or ""),
                "source_url": str(data.get("source") or data.get("source_url") or ""),
                "playback_url": str(data.get("playback_url") or data.get("youtube_url") or ""),
            })
        manifest = output_dir / "gigboy-metadata.csv"
        with manifest.open("w", newline="", encoding="utf-8") as handle:
            fields = list(manifest_rows[0])
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(manifest_rows)
        result = output_dir / "gigboy-chordpro-output.zip"
        with zipfile.ZipFile(result, "w", compression=zipfile.ZIP_DEFLATED) as archive_out:
            for file in sorted(output_dir.glob("*.cho")) + [manifest]:
                archive_out.write(file, file.name)
        return result
