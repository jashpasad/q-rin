import unittest
from pathlib import Path

from pptx import Presentation

DECK = Path(__file__).resolve().parents[1] / "finale" / "Jalebi.pptx"


def deck_text():
    deck = Presentation(str(DECK))
    parts = []
    for slide in deck.slides:
        for shape in slide.shapes:
            if getattr(shape, "has_text_frame", False):
                parts.append(shape.text_frame.text)
            if getattr(shape, "has_table", False):
                parts.extend(c.text for row in shape.table.rows for c in row.cells)
        if slide.has_notes_slide:
            parts.append(slide.notes_slide.notes_text_frame.text)
    return "\n".join(parts)


class PresentationClaimTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = deck_text()
        cls.lower = cls.text.lower()

    def test_removed_unfounded_claims(self):
        for phrase in ("paid down", "pays down", "works at scale", "nobody prices", "no method prices", "dpdp act"):
            self.assertNotIn(phrase, self.lower)
        self.assertNotIn("≥25%", self.text)

    def test_boundaries_are_stated(self):
        self.assertIn("controlled", self.lower)
        self.assertIn("synthetic", self.lower)
        self.assertIn("mosca-style", self.lower)
        self.assertIn("not rupees", self.lower)

    def test_prior_work_is_named(self):
        for name in ("PQC Planner", "Shaw", "Yanes-Perez"):
            self.assertIn(name, self.text)


if __name__ == "__main__":
    unittest.main()
