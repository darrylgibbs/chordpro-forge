from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Iterable


@dataclass(frozen=True)
class OCRWord:
    text: str
    left: int
    top: int
    width: int
    height: int

    @property
    def right(self) -> int:
        return self.left + self.width


@dataclass(frozen=True)
class OCRLine:
    words: list[OCRWord]

    @property
    def text(self) -> str:
        return " ".join(word.text for word in self.words).strip()

    @property
    def left(self) -> int:
        return min((word.left for word in self.words), default=0)

    @property
    def right(self) -> int:
        return max((word.right for word in self.words), default=0)

    @property
    def top(self) -> int:
        return min((word.top for word in self.words), default=0)

    @property
    def bottom(self) -> int:
        return max((word.top + word.height for word in self.words), default=0)


CHORD_RE = re.compile(
    r"^(?:[A-G](?:#|b)?(?:m|min|maj|dim|aug|sus|add)?\d*(?:\([^)]*\))?(?:/[A-G](?:#|b)?)?)$"
)
SECTION_RE = re.compile(r"^\[?\s*([^\]]+?)\s*\]?$", re.IGNORECASE)
TAB_RE = re.compile(r"^[eEbBgGdDaA]\|[-–—0-9hHpPbBrRsSxX~vV/\\()[\]{}*|:.\s]+$")
INLINE_CHORD_RE = re.compile(r"\[([A-G](?:#|b)?[^\]]*)\]")
TAB_LABEL_RE = re.compile(r"^(?:\[?\s*)?tab(?:\s*[-:]\s*.*)?\s*\]?$", re.IGNORECASE)
METADATA_NOISE_RE = re.compile(r"^(?:tom|tono|key|bpm|tempo|capo|capotraste|time|duration)\s*:", re.IGNORECASE)
OCR_JUNK_RE = re.compile(r"^[\d\s|=_.:;,*°º()\[\]{}\\/+\-]+$")

SECTION_TYPES = {
    "verse": "verse", "verso": "verse", "estrofa": "verse", "verse 1": "verse", "verse 2": "verse",
    "chorus": "chorus", "coro": "chorus", "refrain": "chorus", "refrão": "chorus", "refrao": "chorus",
    "bridge": "bridge", "ponte": "bridge",
}


def normalize_text(text: str) -> str:
    replacements = {"\u200b": "", "\ufeff": "", "“": '"', "”": '"', "’": "'", "–": "-", "—": "-", "…": "..."}
    for old, new in replacements.items():
        text = text.replace(old, new)
    return re.sub(r"\s+", " ", text).strip()


def chord_token(text: str) -> bool:
    text = normalize_text(text).strip("|,;:")
    return bool(CHORD_RE.fullmatch(text))


def section_label(text: str) -> str | None:
    text = normalize_text(text)
    if not text:
        return None
    match = SECTION_RE.fullmatch(text)
    if not match:
        return None
    label = match.group(1).strip()
    key = label.lower()
    if key in SECTION_TYPES or key in {"intro", "outro", "solo", "instrumental", "final", "tab - intro", "tab"}:
        return label
    return None


def section_directive(label: str) -> tuple[str, str | None]:
    key = label.lower().strip()
    if key in SECTION_TYPES:
        return f"start_of_{SECTION_TYPES[key]}", SECTION_TYPES[key]
    return "comment", None


def is_chord_row(line: OCRLine) -> bool:
    text = normalize_text(line.text)
    if not text:
        return False
    if INLINE_CHORD_RE.search(text):
        return False
    tokens = [token.strip("|,;:") for token in text.split() if token.strip()]
    if not tokens:
        return False
    return sum(chord_token(token) for token in tokens) / len(tokens) >= 0.8


def is_tab_line(line: OCRLine) -> bool:
    return bool(TAB_RE.fullmatch(normalize_text(line.text)))


def is_ignored_artifact(text: str) -> bool:
    text = normalize_text(text)
    alpha_count = sum(character.isalpha() for character in text)
    non_space_count = sum(not character.isspace() for character in text)
    return (
        not text
        or TAB_LABEL_RE.fullmatch(text) is not None
        or METADATA_NOISE_RE.match(text) is not None
        or OCR_JUNK_RE.fullmatch(text) is not None
        or (non_space_count > 0 and alpha_count <= 1 and non_space_count >= alpha_count + 2)
        or ("|" in text and ("=" in text or re.search(r"\d", text) is not None))
        or text.lower() in {"tab", "tab intro", "tab - intro", "instrumental tab"}
    )


def _word_char_position(word: OCRWord, lyric: OCRLine, lyric_text: str) -> int:
    if not lyric_text:
        return 0
    offsets: list[tuple[int, OCRWord]] = []
    cursor = 0
    for lyric_word in lyric.words:
        offsets.append((cursor, lyric_word))
        cursor += len(lyric_word.text) + 1
    if offsets:
        _, nearest = min(offsets, key=lambda item: abs(item[1].left - word.left))
        return next(offset for offset, candidate in offsets if candidate is nearest)
    span = max(1, lyric.right - lyric.left)
    position = round((word.left - lyric.left) / span * len(lyric_text))
    return max(0, min(len(lyric_text), position))


def merge_chords(chord_line: OCRLine, lyric_line: OCRLine) -> str:
    lyric_text = normalize_text(lyric_line.text)
    if not lyric_text:
        return " ".join(f"[{normalize_text(w.text).strip('|,;:')}]" for w in chord_line.words if chord_token(w.text))
    insertions: list[tuple[int, str]] = []
    for word in chord_line.words:
        token = normalize_text(word.text).strip("|,;:")
        if chord_token(token):
            insertions.append((_word_char_position(word, lyric_line, lyric_text), token))
    result = lyric_text
    for position, chord in sorted(insertions, reverse=True):
        result = result[:position] + f"[{chord}]" + result[position:]
    return result


def _convert_inline(text: str) -> str:
    return normalize_text(text)


def convert_ocr_lines(lines: Iterable[OCRLine]) -> str:
    lines = list(lines)
    output: list[str] = []
    i = 0
    tab_open = False
    while i < len(lines):
        line = lines[i]
        text = normalize_text(line.text)
        if not text:
            if output and output[-1] != "":
                output.append("")
            i += 1
            continue

        if is_tab_line(line) or text.startswith("{start_of_tab}") or text.startswith("{end_of_tab}"):
            i += 1
            continue
        if tab_open:
            tab_open = False

        if is_ignored_artifact(text):
            i += 1
            continue

        label = section_label(text)
        prefix_section = re.match(r"^\[([^\]]+)\]\s*(.*)$", text)
        if prefix_section and section_label(f"[{prefix_section.group(1)}]"):
            label = section_label(f"[{prefix_section.group(1)}]")
            directive, _ = section_directive(label or prefix_section.group(1))
            output.append(f"{{{directive}}}" if directive.startswith("start_of_") else f"{{comment: {label}}}")
            remainder = prefix_section.group(2).strip()
            if remainder:
                tokens = [token for token in remainder.split() if chord_token(token)]
                if tokens:
                    output.append("".join(f"[{token}]" for token in tokens))
            i += 1
            continue

        if label:
            directive, _ = section_directive(label)
            if directive.startswith("start_of_"):
                output.append(f"{{{directive}}}")
            else:
                output.append(f"{{comment: {label}}}")
            i += 1
            continue

        if INLINE_CHORD_RE.search(text):
            output.append(_convert_inline(text))
            i += 1
            continue

        if is_chord_row(line):
            combined_words = list(line.words)
            next_chord = i + 1
            while next_chord < len(lines) and is_chord_row(lines[next_chord]):
                if abs(lines[next_chord].top - line.top) > max(30, line.bottom - line.top + 12):
                    break
                combined_words.extend(lines[next_chord].words)
                next_chord += 1
            chord_line = OCRLine(combined_words)
            next_index = next_chord
            while next_index < len(lines) and not normalize_text(lines[next_index].text):
                next_index += 1
            if next_index < len(lines):
                next_line = lines[next_index]
                next_text = normalize_text(next_line.text)
                if not is_chord_row(next_line) and not is_tab_line(next_line) and not section_label(next_text):
                    output.append(merge_chords(chord_line, next_line))
                    i = next_index + 1
                    continue
            output.append(merge_chords(chord_line, OCRLine([])))
            i = next_chord
            continue

        output.append(_convert_inline(text))
        i += 1

    while output and output[-1] == "":
        output.pop()
    return "\n".join(output)


def convert_plain_text(text: str) -> str:
    """Convert pasted text using character positions as a geometry fallback."""
    lines: list[OCRLine] = []
    for row, raw in enumerate(text.replace("\r\n", "\n").replace("\r", "\n").split("\n")):
        words: list[OCRWord] = []
        for match in re.finditer(r"\S+", raw):
            words.append(OCRWord(match.group(0), match.start(), row * 20, len(match.group(0)), 12))
        lines.append(OCRLine(words))
    return convert_ocr_lines(lines)
