"""Ember: a small language with types, closures, pattern matching and several ways to run it. MIT License."""
from pathlib import Path

from .checker import Checker
from .lexer import KEYWORDS, EmberError, lex
from .modules import library, load
from .parser import parse, tree

VERSION = "1.1"
_HERE = Path(__file__).resolve().parent


def check(src: str, keywords=None, folder=None, dialect="ember") -> Checker:
    if dialect == "bloch": from . import bloch; return bloch.check(src, folder, keywords)
    items = load(src, keywords, folder); return Checker(items, library(_HERE / "prelude.em"))
