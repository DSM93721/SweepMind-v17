# -*- coding: utf-8 -*-
"""ctypes bridge to the Rust v15 anytime belief-space planner.

The native library accepts bit-packed mine worlds (one bit per board cell) and
returns a solve record.  It is loaded lazily so the Python fallback remains
usable on machines where the DLL has not been built.
"""
from __future__ import annotations
import ctypes
from pathlib import Path
import numpy as np

CELL_WORDS = 8                 # 512 cells max (expert 16x30 = 480)
_DLL_CANDIDATES = [
    Path(__file__).resolve().parent / "native" / "target" / "release" / "sweep_core.dll",
    Path(__file__).resolve().parent / "native" / "sweep_core.dll",
]


class SolveResult(ctypes.Structure):
    _fields_ = [
        ("action", ctypes.c_int32),
        ("status", ctypes.c_int32),
        ("exact", ctypes.c_int32),
        ("value_is_lb", ctypes.c_int32),
        ("actions_total", ctypes.c_int32),
        ("actions_evaluated", ctypes.c_int32),
        ("actions_pruned", ctypes.c_int32),
        ("aborted", ctypes.c_int32),
        ("symmetry_pruned", ctypes.c_uint64),
        ("closure_macros", ctypes.c_uint64),
        ("closure_cells", ctypes.c_uint64),
        ("nodes", ctypes.c_uint64),
        ("memo_states", ctypes.c_uint64),
        ("memo_hits", ctypes.c_uint64),
        ("value", ctypes.c_double),
        ("root_value", ctypes.c_double),
        ("safe_prob", ctypes.c_double),
        ("elapsed_ms", ctypes.c_double),
    ]


_LIB = None
_LOAD_ERROR = None


def _load():
    global _LIB, _LOAD_ERROR
    if _LIB is not None or _LOAD_ERROR is not None:
        return _LIB
    p = next((q for q in _DLL_CANDIDATES if q.exists()), None)
    if p is None:
        _LOAD_ERROR = "sweep_core.dll missing from native/target/release and native/ (see README)"
        return None
    try:
        lib = ctypes.CDLL(str(p))
        lib.sweep_version.restype = ctypes.c_int
        lib.sweep_version.argtypes = []
        if int(lib.sweep_version()) != 15001:
            _LOAD_ERROR = "unexpected sweep_core.dll version"
            return None
        lib.sweep_solve.restype = ctypes.c_int
        lib.sweep_solve.argtypes = [
            ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            ctypes.POINTER(ctypes.c_uint64), ctypes.POINTER(ctypes.c_uint64),
            ctypes.c_double, ctypes.c_uint64, ctypes.POINTER(SolveResult),
        ]
        _LIB = lib
        return _LIB
    except Exception as e:  # pragma: no cover - platform dependent
        _LOAD_ERROR = repr(e)
        return None


def available():
    return _load() is not None


def load_error():
    _load()
    return _LOAD_ERROR or ""


def solve(rows, cols, mines, world_bits, hidden_words, time_ms, node_limit):
    """Call the native solver.

    world_bits: uint64 C-contiguous (n_worlds, ceil(N/64))
    hidden_words: uint64 sequence of length CELL_WORDS
    Returns a plain dict.  Raises RuntimeError if the native call failed.
    """
    lib = _load()
    if lib is None:
        raise RuntimeError(load_error() or "native planner unavailable")
    w = np.ascontiguousarray(world_bits, dtype=np.uint64)
    h = np.ascontiguousarray(hidden_words, dtype=np.uint64)
    if h.shape != (CELL_WORDS,):
        raise ValueError("hidden_words must have length %d" % CELL_WORDS)
    if w.ndim != 2 or w.shape[0] != int(world_bits.shape[0]) or w.shape[1] != (int(rows) * int(cols) + 63) // 64:
        raise ValueError("world_bits has wrong shape")
    out = SolveResult()
    rc = lib.sweep_solve(
        int(rows), int(cols), int(mines), int(w.shape[0]),
        w.ctypes.data_as(ctypes.POINTER(ctypes.c_uint64)),
        h.ctypes.data_as(ctypes.POINTER(ctypes.c_uint64)),
        float(time_ms), int(node_limit), ctypes.byref(out),
    )
    if rc != 0:
        raise RuntimeError("native sweep_solve failed rc=%d" % rc)
    d = {name: int(getattr(out, name)) for name in
         ("action", "status", "exact", "value_is_lb", "actions_total", "actions_evaluated",
          "actions_pruned", "aborted", "symmetry_pruned", "closure_macros", "closure_cells",
          "nodes", "memo_states", "memo_hits")}
    for name in ("value", "root_value", "safe_prob", "elapsed_ms"):
        d[name] = float(getattr(out, name))
    return d
