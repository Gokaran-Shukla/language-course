"""Ember: a small language with types, closures, pattern matching and several ways to run it. MIT License."""
from pathlib import Path

from .checker import Checker
from .lexer import KEYWORDS, EmberError, lex
from .parser import parse, tree

VERSION = "1.0"
_HERE = Path(__file__).resolve().parent


def load(src: str, keywords=None, folder=None) -> list:
    """Source text -> syntax tree, with all imported files."""
    out, seen = [], set()
    def add(items, where):
        for n in items:
            if n.kind != "Import": out.append(n); continue
            p = (Path(where or ".") / n.name).resolve()
            if p in seen: continue
            seen.add(p)
            if not p.exists(): raise EmberError(f"the file '{n.name}' doesn't exist", n.line, n.col)
            add(parse(p.read_text(), keywords), p.parent)
    add(parse(src, keywords), folder)
    return out


def check(src: str, keywords=None, folder=None) -> Checker:
    return Checker(load(src, keywords, folder), parse((_HERE / "prelude.em").read_text(), KEYWORDS))
