"""Run: uv run --with numpy --with opencv-python-headless python tests/test_piggy.py"""
import sys
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from piggy import claim_button, find_pigs, same, slide, solve

NAMES = {(0, 1): "DR", (0, -1): "UL", (1, 1): "UR", (1, -1): "DL"}
boards = {}
for name, want in {
    "combo_glow.jpg": {"UL": 5, "UR": 4, "DL": 3, "DR": 2},
    "level1.jpg": {"DL": 4, "DR": 3, "UL": 1},
    "level2.png": {"DL": 9, "DR": 6, "UL": 4, "UR": 4},
    "level1_hint.png": {"DL": 4, "DR": 3, "UL": 1},
    "game_over.png": {},
    "revive.png": {},
    "two_left.jpg": {"DR": 2},
    "complete.jpg": {},
}.items():
    full = cv2.imread(str(ROOT / "tests/screens" / name))[:, :, ::-1]
    # Other phones: smaller and larger screens, then a taller and a shorter one.
    for size, extra in ((1, 0), (2 / 3, 0), (3 / 4, 0), (4 / 3, 0), (1, 120), (1, -140)):
        img = full
        if extra > 0:
            img = np.insert(img, [2030] * extra, img[2030], axis=0)
        elif extra < 0:
            img = np.delete(img, slice(1900, 1900 - extra), axis=0)
        if size != 1:
            img = cv2.resize(img, None, fx=size, fy=size, interpolation=cv2.INTER_AREA if size < 1 else cv2.INTER_CUBIC)
        pigs, unclear, scale = find_pigs(img)
        assert not pigs or unclear == 0, (name, size, extra, unclear)
        assert not pigs or abs(scale - size) < 0.015, (name, size, scale)
        got = Counter(NAMES[p[2:]] for p in pigs)
        assert got == want, (name, size, extra, got, want)
        assert len(solve(pigs)) == len(solve(boards.setdefault(name, pigs))), (name, size, extra)
        assert bool(claim_button(img, size)) == (name == "game_over.png"), (name, size, extra)
    print(name, dict(want), "solved in", len(solve(boards[name])))

# A real 720x1560 board with a banner ad: the ad is below the floor, so it is never read or tapped.
pigs, unclear, scale = find_pigs(cv2.imread(str(ROOT / "tests/screens/banner_720p.png"))[:, :, ::-1])
assert (len(pigs), unclear) == (49, 0) and 0.55 < scale < 0.57
assert max(y for _, y in pigs.values()) < 1100
boards["banner_720p.png"] = pigs

for name, pigs in boards.items():
    assert sum(leaves for _, leaves in solve(pigs)) == len(pigs), name

assert same(boards["level1.jpg"], boards["level1_hint.png"])  # hint pig wiggles
over = cv2.imread(str(ROOT / "tests/screens/game_over.png"))[:, :, ::-1].copy()
over[1700:1740, 340:400] = 255  # an icon before "Get"
assert claim_button(over, 1) is None

# Head-on pair in one lane: neither can ever leave.
assert not any(l for _, l in solve([(0, 0, 0, 1), (10, 0, 0, -1)]))
# Slide stops at contact, and a neighbouring lane does not block.
assert slide((0, 0, 0, 1), [(10, 0, 0, -1)]) == 6
assert slide((0, 0, 0, 1), [(10, 2, 0, -1)]) is None
# No pig can leave at first; one partial slide opens the board.
ring = [(0, 2, 1, 1), (1, 12, 0, 1), (11, 12, 1, -1), (9, 0, 0, -1)]
assert [leaves for _, leaves in solve(ring)] == [False, True, True, True, True]
print("ok")
