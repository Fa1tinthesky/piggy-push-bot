"""Run: uv run --with numpy --with opencv-python-headless python tests/test_piggy.py"""
import sys
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import piggy
from piggy import find_pigs, same, slide, solve, tap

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
    print(name, dict(want), "solved in", len(solve(boards[name])))

# A real 720x1560 board with a banner ad: the ad is below the floor, so it is never read or tapped.
pigs, unclear, scale = find_pigs(cv2.imread(str(ROOT / "tests/screens/banner_720p.png"))[:, :, ::-1])
assert (len(pigs), unclear) == (49, 0) and 0.55 < scale < 0.57
assert max(y for _, y in pigs.values()) < 1100
boards["banner_720p.png"] = pigs

for name, pigs in boards.items():
    assert sum(leaves for _, leaves in solve(pigs)) == len(pigs), name

assert same(boards["level1.jpg"], boards["level1_hint.png"])  # hint pig wiggles

# Head-on pair in one lane: neither can ever leave.
assert not any(l for _, l in solve([(0, 0, 0, 1), (10, 0, 0, -1)]))
# Slide stops at contact, and a neighbouring lane does not block.
assert slide((0, 0, 0, 1), [(10, 0, 0, -1)]) == 6
assert slide((0, 0, 0, 1), [(10, 2, 0, -1)]) is None
# No pig can leave at first; one partial slide opens the board.
ring = [(0, 2, 1, 1), (1, 12, 0, 1), (11, 12, 1, -1), (9, 0, 0, -1)]
assert [leaves for _, leaves in solve(ring)] == [False, True, True, True, True]

# Waits through other apps, Widgetable's own screens and landscape; plays on a board; pauses when it is left.
blank = np.zeros((2340, 1080, 3), np.uint8)
level = cv2.imread(str(ROOT / "tests/screens/level1.jpg"))[:, :, ::-1]
assert not find_pigs(np.rot90(level))[0]
now, shown, taps = ["chrome", blank], [], []
steps = iter([("widgetable/main", blank), ("chrome", level), ("widgetable/main", level),
              ("widgetable/main", blank), ("widgetable/main", level)])


def next_step(_):
    if (step := next(steps, None)) is None:
        raise KeyboardInterrupt
    now[:] = step


def fake_tap(points, app):
    taps.append((app, len(points)))
    now[:] = "widgetable/ad", blank


piggy.watch_stop_key = lambda: None
piggy.focus = lambda: now[0]
piggy.screenshot = lambda: now[1]
piggy.notify = lambda title, *_: shown.append(title)
piggy.tap = fake_tap
piggy.time.sleep = next_step
try:
    piggy.main()
except KeyboardInterrupt:
    pass
assert taps == [("widgetable/main", 8)] * 2, taps
assert shown == ["Piggy bot is playing", "Piggy bot paused"] * 2, shown

# Leaving the game in the middle of a burst cancels the remaining taps instead of quitting.
cancelled = []


class Burst:
    returncode = None
    poll = staticmethod(lambda: None)
    wait = staticmethod(lambda timeout: cancelled.append("wait"))


tap.__globals__["subprocess"].Popen = lambda *_: Burst
piggy.stop_taps = lambda: cancelled.append("stop")
tap([(1, 1)], "widgetable/main")
assert cancelled == ["stop", "wait"]
print("ok")
