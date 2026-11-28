import unittest

from converter import OCRLine, OCRWord, convert_ocr_lines, convert_plain_text


class ConverterTests(unittest.TestCase):
    def test_merges_chords_above_lyrics_using_x_positions(self):
        lines = [
            OCRLine([OCRWord("E", 10, 100, 8, 12)]),
            OCRLine([OCRWord("A", 105, 100, 8, 12)]),
            OCRLine([OCRWord("Nao", 10, 120, 24, 12), OCRWord("tenha", 39, 120, 38, 12), OCRWord("medo", 82, 120, 30, 12), OCRWord("Gideao", 116, 120, 48, 12)]),
        ]
        result = convert_ocr_lines(lines)
        self.assertIn("[E]Nao tenha medo [A]Gideao", result)
        self.assertNotIn("\nE\n", result)

    def test_converts_sections_and_ignores_tabs(self):
        lines = [
            OCRLine([OCRWord("[Intro]", 10, 10, 55, 12), OCRWord("E", 75, 10, 8, 12), OCRWord("A", 90, 10, 8, 12)]),
            OCRLine([OCRWord("E|----------------|", 10, 30, 130, 12)]),
            OCRLine([OCRWord("B|----------------|", 10, 45, 130, 12)]),
            OCRLine([OCRWord("[Verse]", 10, 70, 55, 12)]),
            OCRLine([OCRWord("[E]Nao", 10, 90, 60, 12), OCRWord("tenha", 75, 90, 38, 12)]),
        ]
        result = convert_ocr_lines(lines)
        self.assertIn("{comment: Intro}", result)
        self.assertIn("[E][A]", result)
        self.assertNotIn("{start_of_tab}", result)
        self.assertNotIn("{end_of_tab}", result)
        self.assertNotIn("E|----------------|", result)
        self.assertIn("{start_of_verse}", result)
        self.assertIn("[E]Nao tenha", result)

    def test_ignores_metadata_and_ocr_artifacts(self):
        lines = [
            OCRLine([OCRWord("Tom:", 10, 10, 30, 12), OCRWord("E", 45, 10, 8, 12)]),
            OCRLine([OCRWord("900", 10, 30, 20, 12), OCRWord("-", 35, 30, 5, 12), OCRWord("o", 45, 30, 8, 12)]),
            OCRLine([OCRWord("[Tab - Intro]", 10, 50, 100, 12)]),
            OCRLine([OCRWord("[E]Nao", 10, 70, 50, 12), OCRWord("tenha", 65, 70, 35, 12)]),
        ]
        result = convert_ocr_lines(lines)
        self.assertNotIn("Tom:", result)
        self.assertNotIn("900", result)
        self.assertNotIn("Tab - Intro", result)
        self.assertIn("[E]Nao tenha", result)

    def test_existing_chordpro_is_not_double_processed(self):
        lines = [OCRLine([OCRWord("[E]Nao", 10, 10, 50, 12), OCRWord("tenha", 65, 10, 35, 12)])]
        result = convert_ocr_lines(lines)
        self.assertEqual(result, "[E]Nao tenha")

    def test_plain_text_fallback_merges_chord_rows(self):
        result = convert_plain_text("E    A\nNao tenha medo Gideao")
        self.assertIn("[E]Nao [A]tenha medo Gideao", result)

    def test_plain_text_removes_zero_width_copy_artifacts(self):
        result = convert_plain_text("\u200bE    A\n\u200bExample lyric line")
        self.assertNotIn("\u200b", result)
        self.assertIn("[E]Example", result)
        self.assertIn("[A]", result)


if __name__ == "__main__":
    unittest.main()
