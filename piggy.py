#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy"]
# ///
"""Plays Widgetable's Piggy Push through adb, from a PC or from Termux on the phone itself.

Run ./piggy.py (Termux: python piggy.py), then open a level. Volume down, Ctrl+C or leaving the game stops it.
"""
import atexit
import os
import shlex
import signal
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path

import numpy as np

# Boards are 45-degree grids, so work in a = x+y, b = x-y, where pigs are axis-aligned.
# Sizes are for a 1080x2340 screen; find_scale() measures the pigs to adapt them to other phones.
PIG = 87            # width and height of a pig's pink area
UNIT = 49           # half a cell, in a/b pixels
HALF_LEN, HALF_WID = 2, 1  # pig half-size in units
HEADER = 700        # space at the top that is never board
TAP_GAP = 0.12      # seconds between taps on pigs that can all leave
MAX_STATES = 20000
GIVE_UP = 60        # seconds without a move; game over + revive offer take about 30
GET = Path(__file__).with_name("get.npy")


def blobs(mask, min_area):
    """Yield (x, y, w, h, area, cropped mask) for each 8-connected region of min_area+ pixels."""
    edges = np.diff(np.pad(mask, ((0, 0), (1, 1))).astype(np.int8), axis=1)
    rows, starts = np.nonzero(edges == 1)
    ends = np.nonzero(edges == -1)[1]
    runs = list(zip(rows.tolist(), starts.tolist(), ends.tolist()))
    parent = list(range(len(runs)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    j = 0  # first run in the row above that can still touch run i
    for i, (y, x0, x1) in enumerate(runs):
        while runs[j][0] < y - 1 or runs[j][0] == y - 1 and runs[j][2] < x0:
            j += 1
        k = j
        while runs[k][0] == y - 1 and runs[k][1] <= x1:
            parent[root(k)] = root(i)
            k += 1
    groups = {}
    for i, run in enumerate(runs):
        groups.setdefault(root(i), []).append(run)
    for group in groups.values():
        area = sum(x1 - x0 for _, x0, x1 in group)
        if area < min_area:
            continue
        x, y = min(g[1] for g in group), group[0][0]
        w, h = max(g[2] for g in group) - x, group[-1][0] + 1 - y
        crop = np.zeros((h, w), bool)
        for row, x0, x1 in group:
            crop[row - y, x0 - x:x1 - x] = True
        yield x, y, w, h, area, crop


def enclosed(m, axis):
    """Pixels with part of m on both sides of them along axis."""
    return np.logical_or.accumulate(m, axis) & np.flip(np.logical_or.accumulate(np.flip(m, axis), axis), axis)


def tilt(body):
    """Correlation of x and y: about 0.57 for a pig facing down-right or up-left, -0.57 for the others."""
    ys, xs = np.nonzero(body)
    return np.corrcoef(xs, ys)[0, 1] if len(set(xs)) > 1 and len(set(ys)) > 1 else 0


def find_scale(shapes, width):
    """Size of the pigs relative to a 1080x2340 screen, or None if there are none."""
    sizes = [(w + h) / 2 for _, _, w, h, area, body in shapes
             if 0.04 < w / width < 0.2 and 0.9 < w / h < 1.1 and 0.5 < area / (w * h) < 0.65
             and 0.48 < abs(tilt(body)) < 0.66]
    if not sizes:
        return None
    middle = sorted(sizes)[len(sizes) // 2]
    return float(np.mean([z for z in sizes if abs(z - middle) < 0.06 * middle])) / PIG


def find_floor(img, scale):
    """Top of the three blue booster buttons. Below it are buttons and sometimes a banner ad, never pigs."""
    half = img.shape[0] // 2
    r, g, b = (img[half:, :, i].astype(np.int16) for i in range(3))
    blue = ((b > 190) & (b - r > 40)).sum(axis=1) > 200 * scale
    # Rows count together because a shine animation splits the buttons.
    rows = np.nonzero(blue & np.roll(blue, -round(30 * scale)))[0]
    return half + int(rows[0]) - round(10 * scale) if len(rows) else None


# A pig is (a, b, axis, sign): centre in units, axis 0 = moves along a, 1 = along b.
def find_pigs(img):
    """Return ({pig: (x, y) to tap}, number of pink shapes that could not be read, scale). img is RGB."""
    width = img.shape[1]
    r, g, b = (img[:, :, i].astype(np.int16) for i in range(3))
    # Loose on purpose: the green glow during a combo tints pigs near the screen edges.
    pink = (r > 185) & (g - r < 8) & (g > 165) & (b > 165) & (g - b < 30)
    shapes = list(blobs(pink, 600 * (width / 1080 / 2) ** 2))
    scale = find_scale(shapes, width)
    pigs, unclear = {}, 0
    floor = scale and find_floor(img, scale)
    if not scale or not floor:  # no pigs, or not the game board
        return pigs, unclear, scale
    for x, y, w, h, area, body in shapes:
        if y < HEADER * scale or y + h > floor or area < 600 * scale ** 2:
            continue
        if not (0.92 < w / PIG / scale < 1.1 and 0.92 < h / PIG / scale < 1.1 and 0.46 < area / PIG ** 2 / scale ** 2 < 0.69):
            unclear += 1
            continue
        axis = 0 if tilt(body) > 0 else 1
        dark = img[y:y + h, x:x + w].max(axis=2) < 110
        ys, xs = np.nonzero(enclosed(body, 0) & enclosed(body, 1) & dark)  # eyes and ear notches, both at the head
        if len(xs) < 3:
            unclear += 1
            continue
        ex, ey = xs.mean() - w / 2, ys.mean() - h / 2
        sign = 1 if (ex + ey if axis == 0 else ex - ey) > 0 else -1
        cx, cy = x + w / 2, y + h / 2
        pigs[(cx + cy) / UNIT / scale, (cx - cy) / UNIT / scale, axis, sign] = (round(cx), round(cy))
    return pigs, unclear, scale


def slide(pig, others):
    """How far the pig can move forward; None means it leaves the board."""
    axis, sign = pig[2], pig[3]
    best = None
    for o in others:
        if o == pig:
            continue
        o_len, o_wid = (HALF_LEN, HALF_WID) if o[2] == axis else (HALF_WID, HALF_LEN)
        if abs(o[1 - axis] - pig[1 - axis]) > HALF_WID + o_wid - 0.4:
            continue  # different lane
        ahead = (o[axis] - pig[axis]) * sign
        if ahead > 0:
            gap = max(0, ahead - HALF_LEN - o_len)
            best = gap if best is None else min(best, gap)
    return best


def solve(pigs):
    """Return [(pig, leaves)] freeing as many pigs as possible."""
    def free_all(state, moves):
        # A pig leaving only opens space, so taking every free exit is always safe.
        while out := next((p for p in state if slide(p, state) is None), None):
            state, moves = state - {out}, moves + [(out, True)]
        return state, moves

    best = start = free_all(frozenset(pigs), [])
    queue, seen = deque([start]), {start[0]}
    while queue and len(seen) < MAX_STATES:
        state, moves = queue.popleft()
        if len(state) < len(best[0]):
            best = state, moves
        if not state:
            break
        for p in state:
            gap = slide(p, state)
            if gap is None or gap < 0.5:
                continue
            moved = list(p)
            moved[p[2]] += gap * p[3]
            nxt = free_all(state - {p} | {tuple(moved)}, moves + [(p, False)])
            if nxt[0] not in seen:
                seen.add(nxt[0])
                queue.append(nxt)
    return best[1]


def adb(*args):
    return subprocess.run(["adb", *args], check=True, capture_output=True, timeout=20).stdout


def screenshot():
    raw = adb("exec-out", "screencap")  # header with width, height and pixel format, then RGBA
    w, h, pixels = np.frombuffer(raw[:12], "<u4").tolist() if len(raw) > 16 else (0, 0, 0)
    if pixels != 1 or h <= w:
        sys.exit(f"Need a portrait RGBA screen, got {w}x{h} in format {pixels}")
    return np.frombuffer(raw, np.uint8, offset=len(raw) - w * h * 4).reshape(h, w, 4)[:, :, :3]


def focus():
    out = adb("shell", "dumpsys window | grep mCurrentFocus").decode()
    return out.split()[-1].rstrip("}") if out.split() else ""


def same(pigs, before):
    # The hint pig on level 1 wiggles by about 0.4 units.
    return len(pigs) == len(before) and all(
        any(p[2:] == q[2:] and abs(p[0] - q[0]) < 0.6 and abs(p[1] - q[1]) < 0.6 for q in before) for p in pigs)


def settled(expected=None):
    """Screenshot once pigs have stopped moving and every one of them is readable."""
    before, tries = None, 0
    while True:
        img = screenshot()
        pigs, unclear, scale = find_pigs(img)
        tries += 1
        steady = before is not None and same(pigs, before)
        if steady and (tries > 8 or not unclear and (expected in (None, len(pigs)) or tries > 4)):
            return img, pigs, scale
        before = pigs


def resize(img, scale):
    """Bilinear resize by scale."""
    h, w = (round(n * scale) for n in img.shape[:2])
    y = np.clip((np.arange(h) + 0.5) / scale - 0.5, 0, img.shape[0] - 1)
    x = np.clip((np.arange(w) + 0.5) / scale - 0.5, 0, img.shape[1] - 1)
    y0, x0 = y.astype(int), x.astype(int)
    y1, x1 = np.minimum(y0 + 1, img.shape[0] - 1), np.minimum(x0 + 1, img.shape[1] - 1)
    fy, fx = (y - y0)[:, None, None], (x - x0)[None, :, None]
    img = img.astype(float)
    return ((img[y0][:, x0] * (1 - fx) + img[y0][:, x1] * fx) * (1 - fy)
            + (img[y1][:, x0] * (1 - fx) + img[y1][:, x1] * fx) * fy)


def claim_button(img, scale):
    """Where to tap the free "Get" button on the results screen, or None."""
    brown = (np.abs(img.astype(np.int16) - (199, 115, 52)) < 12).all(axis=2)
    word = np.load(GET).astype(float)
    wh, ww = word.shape[:2]
    for x, y, w, h, _, _ in blobs(brown, 40000 * scale ** 2):
        # The "Revive via Ad" button has the same colour but is wider.
        if not (610 < w / scale < 710 and 110 < h / scale < 150):
            continue
        row = resize(img[y:y + h, x:x + w], 1 / scale)
        middle = (row.shape[0] - wh) // 2
        diff, left = min((np.abs(row[top:top + wh, i:i + ww] - word).mean(), i)
                         for top in range(max(0, middle - 8), middle + 9) for i in range(150, 300)
                         if top + wh <= row.shape[0] and i + ww <= row.shape[1])
        # Anything else before the word would be an icon, such as an ad.
        if diff < 20 and row[25:-25, 40:left - 5].std(axis=(0, 1)).max() < 6:
            return x + round((left + ww / 2) * scale), y + h // 2
    return None


def stop(why):
    path = Path(__file__).with_name("stopped.png")  # one file, overwritten each time
    path.write_bytes(adb("exec-out", "screencap", "-p"))
    sys.exit(f"Stopped: {why}. Screenshot: {path}")


def notify(title, text, buzz):
    """Show a phone notification and vibrate. Never fails: old Android versions lack these commands."""
    try:
        subprocess.run(["adb", "shell", f"cmd notification post -t {shlex.quote(title)} piggy-bot {shlex.quote(text)};"
                        f" cmd vibrator_manager synced -f {buzz}"], capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        pass


def watch_stop_key():
    """Make the volume down key stop the bot, and make sure no taps are left running when it ends."""
    # -tt: without a terminal, getevent holds its output back.
    keys = subprocess.Popen(["adb", "shell", "-tt", "getevent -lq"], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

    def cleanup():
        keys.kill()
        # Taps are sent in bursts that would otherwise carry on for seconds. [t] keeps pkill from matching itself.
        subprocess.run(["adb", "shell", "pkill -f 'input [t]ap'"], capture_output=True, timeout=10)

    def watch():
        for line in keys.stdout or ():
            if b"KEY_VOLUMEDOWN" in line and line.split()[-1] == b"DOWN":
                os.kill(os.getpid(), signal.SIGINT)
                return

    atexit.register(cleanup)
    threading.Thread(target=watch, daemon=True).start()


def tap(points, app):
    """Tap all points in one go, but quit as soon as the game is no longer in front."""
    taps = subprocess.Popen(["adb", "shell", f"; sleep {TAP_GAP}; ".join(f"input tap {x} {y}" for x, y in points)])
    while taps.poll() is None:
        if focus() != app:
            sys.exit("Stopped: you left the game, or an ad opened")
        time.sleep(0.2)
    if taps.returncode:
        sys.exit("adb lost the phone")


def main():
    watch_stop_key()
    print("Waiting for Piggy Push, open it now. Volume down stops the bot.", flush=True)
    while "widgetable" not in (app := focus()).lower():
        time.sleep(1)
    notify("Piggy bot is playing", "Don't touch the screen. Press volume down to stop.", "oneshot 250")
    last_move, expected, last, repeats, scale = time.time(), None, {}, 0, None
    while True:
        img, pigs, seen = settled(expected)
        scale = seen or scale or img.shape[1] / 1080  # keep the last known scale when no pigs are left
        expected = None
        if focus() != app:
            sys.exit("Stopped: you left the game, or an ad opened")
        moves = solve(pigs)
        if not moves:
            if button := claim_button(img, scale):
                print("Game over, claiming coins and starting again", flush=True)
                tap([button], app)
                last_move = time.time()
                time.sleep(3)
            elif time.time() - last_move > GIVE_UP:
                stop("nothing to do")
            continue
        repeats = repeats + 1 if same(pigs, last) else 0
        last = pigs
        if repeats == 5:
            stop("taps do not change the board")
        batch = []
        for pig, leaves in moves:
            if pig not in pigs:
                break
            batch.append(pigs[pig])
            if not leaves:
                break  # look again after a partial slide
        freed = sum(leaves for _, leaves in moves)
        print(f"{len(pigs)} pigs, can free {freed}, tapping {len(batch)}", flush=True)
        tap(batch, app)
        # None when the level is finished: the next board can have any size.
        expected = len(pigs) - sum(leaves for _, leaves in moves[:len(batch)]) or None
        last_move = time.time()


if __name__ == "__main__":
    reason = "Stopped by an unexpected error, see the terminal"
    try:
        main()
    except KeyboardInterrupt:
        reason = "Stopped by you"  # volume down or Ctrl+C
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
        reason = f"adb failed: {e} {(e.stderr or b'').decode()}"
    except SystemExit as e:
        reason = str(e)
    finally:
        signal.signal(signal.SIGINT, signal.SIG_IGN)  # a second press must not cut the goodbye short
        notify("Piggy bot stopped", reason, "waveform 0 200 150 200")
    print(reason)
