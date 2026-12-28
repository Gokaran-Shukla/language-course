"""Ember: a small language with types, closures, pattern matching and several ways to run it. MIT License."""
from pathlib import Path

from .checker import Checker
from .lexer import KEYWORDS, EmberError, lex
from .modules import load
from .parser import parse, tree

VERSION = "1.1"
_HERE = Path(__file__).resolve().parent


def check(src: str, keywords=None, folder=None) -> Checker:
    items = load(src, keywords, folder); return Checker(items, parse((_HERE / "prelude.em").read_text(), KEYWORDS))
