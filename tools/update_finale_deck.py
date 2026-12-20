"""Correct verified claim language in Jalebi.pptx.

This script preserves the 14-slide layout and only replaces text.
Run from the repository root.
"""
from pathlib import Path
from shutil import copy2

from pptx import Presentation
from pptx.util import Inches


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "Jalebi.pptx"
BACKUP = ROOT / "Jalebi.before-implementation.pptx"

if not BACKUP.exists():
    copy2(SOURCE, BACKUP)
deck = Presentation(SOURCE)

replacements = {
    "paid down fastest": "limits new exposure fastest",
    "pays it down fastest": "limits new exposure fastest",
    "measured and paid down in the right order": "measured and migration ordered to limit new exposure",
    "a debt that keeps growing until it is paid": "a debt that keeps growing until exposure is limited",
    "So nobody can choose the order of fixes, or cost a delay.":
        "An institution may still lack a model that prices and compares the monthly cost of delay.",
    "≥25%": "FEASIBLE",
    "less harvest debt than their current roadmap order, same effort":
        "independent reproduction · deadline feasibility · decision stability",
    "Runs inside the institution on a mirror port or pcap/Zeek export; read-only mount for file stores.":
        "Pilot scope: a read-only mirror-port or approved export on a non-production segment.",
    "works at scale": "runs in a controlled testbed at scale",
    "The sensor now works at scale": "The controlled testbed now runs at scale",
    "432": "432",
    "Success test\n≥25%\nless harvest debt than their current roadmap order, same effort":
        "SUCCESS TEST\nFeasible deadlines · robust ranking · reproduced decision",
}


def replace_in_shape(shape):
    if not getattr(shape, "has_text_frame", False):
        return
    for paragraph in shape.text_frame.paragraphs:
        for run in paragraph.runs:
            for old, new in replacements.items():
                if old in run.text:
                    run.text = run.text.replace(old, new)


for slide in deck.slides:
    for shape in slide.shapes:
        replace_in_shape(shape)
    notes = slide.notes_slide.notes_text_frame
    if notes:
        for paragraph in notes.paragraphs:
            for run in paragraph.runs:
                for old, new in replacements.items():
                    if old in run.text:
                        run.text = run.text.replace(old, new)

# Add explicit synthetic/controlled caveats to the two headline slides.
slide6 = deck.slides[5]
if not any(
    getattr(shape, "text", "").startswith("Synthetic 35-task bank")
    for shape in slide6.shapes
):
    slide6.shapes.add_textbox(
        Inches(1.0), Inches(6.8), Inches(11.5), Inches(0.55)
    ).text_frame.text = (
        "Synthetic 35-task bank; result reproduced against this project's "
        "Mosca-style implementation, not an institution's approved roadmap."
    )

slide8 = deck.slides[7]
if not any(
    getattr(shape, "text", "").startswith("Pilot gate:")
    for shape in slide8.shapes
):
    slide8.shapes.add_textbox(
        Inches(1.0), Inches(6.8), Inches(11.5), Inches(0.55)
    ).text_frame.text = (
        "Pilot gate: independent reproduction, deadline feasibility, "
        "decision stability and one accepted reprioritization."
    )

deck.save(SOURCE)
print(f"Updated {SOURCE}")
print(f"Backup saved at {BACKUP}")
