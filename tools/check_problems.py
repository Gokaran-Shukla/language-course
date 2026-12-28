#!/usr/bin/env python3
"""Run the numerical check of every problem: python3 tools/check_problems.py [module ...]"""
import sys, traceback, warnings
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from problems import load
SETUP = """
import math, re, sys, itertools, io, contextlib, heapq
from collections import *
from fractions import Fraction
def near(a, b, tol=1e-9): assert abs(a - b) <= tol * max(abs(b), 1e-300), f"got {a}, expected {b}"
def eq(a, b): assert a == b, f"got {a!r}, expected {b!r}"
def em(src, dialect="ember"):
    import ember; from ember.bytecode import VM; from ember.lower import lower; o = io.StringIO()
    with contextlib.redirect_stdout(o): VM(lower(ember.check(src, dialect=dialect))).run()
    return o.getvalue().strip()
def em_error(src):
    import ember
    try: em(src)
    except ember.EmberError as e: return e.msg
    raise AssertionError("no error")
"""
only = [int(a) for a in sys.argv[1:]]
n = bad = unchecked = 0
warnings.simplefilter("ignore")
for num, ps in load(Path(__file__).resolve().parent.parent / "content" / "problems").items():
    if only and num not in only:
        continue
    for p in ps:
        n += 1
        if not p["check"]:
            unchecked += 1
            continue
        ns = {}
        try:
            exec(SETUP, ns)
            exec(p["check"], ns)
        except Exception as ex:
            bad += 1
            print("✗", p["no"], p["title"], "|", type(ex).__name__, str(ex)[:300])
print(f"{n} problems, {n - unchecked} with a numerical check, {bad} failed")
sys.exit(bad > 0)
