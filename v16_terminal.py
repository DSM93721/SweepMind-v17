# -*- coding: utf-8 -*-
"""V16 terminal confirmation helpers (observation only).

V15's fast victory gate can accept a transient frame from the explosion animation as
a victory.  This module waits for the board to settle, checks the red-explosion
signal across all board cells, and only then accepts a win.  It does not change
the input backend, action selection, or game rules.
"""
import time
import numpy as np
from v6_vision import classify_board

RED_MIN_CELL = 150


def red_metrics(arr, rows, cols, pitch=20):
    """Return (total_red_pixels, max_red_pixels_in_one_cell) for a board-only frame."""
    a = np.asarray(arr, dtype=np.int32)
    rm = ((a[:, :, 0] > 150) & (a[:, :, 1] < 100) & (a[:, :, 2] < 100))
    per_cell = rm.reshape(rows, pitch, cols, pitch).sum(axis=(1, 3))
    return int(per_cell.sum()), int(per_cell.max()) if per_cell.size else 0


class TerminalConfirmer:
    """Poll a suspicious near-terminal board until its outcome is unambiguous."""

    def __init__(self, io, rows, cols, target_safe, settle_s=0.25, timeout_s=1.2, poll_s=0.006):
        self.io = io
        self.rows = int(rows)
        self.cols = int(cols)
        self.target_safe = int(target_safe)
        self.settle_s = float(settle_s)
        self.timeout_s = float(timeout_s)
        self.poll_s = float(poll_s)
        self.last = {}

    def confirm(self, arr, g=None):
        """Return ('win'|'loss'|'continue'|'unresolved', arr, grid)."""
        t0 = time.perf_counter()
        polls = 0
        redmax_seen = 0
        redtot_seen = 0
        if arr is None:
            arr = self.io.board.grab()
        next_classify = t0 + self.settle_s
        opened = int((g >= 0).sum()) if g is not None else -1
        while True:
            redtot, redmax = red_metrics(arr, self.rows, self.cols)
            redmax_seen = max(redmax_seen, int(redmax))
            redtot_seen = max(redtot_seen, int(redtot))
            now = time.perf_counter()
            if redmax >= RED_MIN_CELL:
                self.last = {'result': 'loss', 'elapsed_s': now - t0, 'polls': polls,
                             'redmax': redmax_seen, 'red_total': redtot_seen, 'opened': opened}
                return 'loss', arr, g
            if now >= next_classify:
                g = classify_board(arr, self.rows, self.cols)
                opened = int((g >= 0).sum())
                if opened == self.target_safe:
                    self.last = {'result': 'win', 'elapsed_s': now - t0, 'polls': polls,
                                 'redmax': redmax_seen, 'red_total': redtot_seen, 'opened': opened}
                    return 'win', arr, g
                if opened < self.target_safe:
                    self.last = {'result': 'continue', 'elapsed_s': now - t0, 'polls': polls,
                                 'redmax': redmax_seen, 'red_total': redtot_seen, 'opened': opened}
                    return 'continue', arr, g
                next_classify = now + 0.04
            if now - t0 >= self.timeout_s:
                if g is None:
                    g = classify_board(arr, self.rows, self.cols)
                    opened = int((g >= 0).sum())
                kind = 'win' if opened == self.target_safe else ('continue' if opened < self.target_safe else 'unresolved')
                self.last = {'result': kind, 'elapsed_s': now - t0, 'polls': polls,
                             'redmax': redmax_seen, 'red_total': redtot_seen, 'opened': opened}
                return kind, arr, g
            time.sleep(self.poll_s)
            polls += 1
            arr = self.io.board.grab()
