import unittest
from pathlib import Path

from pptx import Presentation


class PresentationClaimTests(unittest.TestCase):
    def test_removed_unfounded_claims(self):
        deck = Presentation(str(Path(__file__).resolve().parents[1] / "Jalebi.pptx"))
        text = "\n".join(
            shape.text
            for slide in deck.slides
            for shape in slide.shapes
            if hasattr(shape, "text")
        )
        self.assertNotIn("paid down", text.lower())
        self.assertNotIn("≥25%", text)
        self.assertIn("controlled testbed", text.lower())
        self.assertIn("synthetic 35-task bank", text.lower())


if __name__ == "__main__":
    unittest.main()
