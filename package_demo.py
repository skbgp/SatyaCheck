"""Bundle the original verifier and its already-public evaluation inputs."""
import argparse
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from PIL import Image

parser = argparse.ArgumentParser()
parser.add_argument("repo", type=Path)
options = parser.parse_args()
repo = options.repo
site = Path(__file__).resolve().parent
names = """
candidate.py finance.py gate.py policy.py replay.py roles.py satya.py score.py
scoring.py v5.py v6.py v7.py v8.py v9.py v10.py v11.py verify.py views.py
freeze.json freeze.sha256 rules.lock.json protocol.md run.json vanilla-run.json
testdata/manifest.json testdata/responses.jsonl.gz
""".split()

with ZipFile(site / "assets" / "replay.zip", "w", ZIP_DEFLATED) as archive:
    for name in names:
        archive.write(repo / name, name)
    archive.write(site / "engine.py", "engine.py")

cases = {
    "INK-04-02": (12, 425, 622, 822),
    "INK-04-04": (17, 450, 622, 904),
    "INK-01-10": (21, 500, 741, 1031),
}
for case, box in cases.items():
    with Image.open(repo / "testdata" / f"{case}.png") as image:
        image.crop(box).convert("RGB").save(site / "assets" / f"{case}.webp", quality=92)
