"""Step 1 of Ember: characters -> tokens. MIT License."""
from __future__ import annotations

KEYWORDS = {w: w for w in ("fn let var if else while for in return break continue struct enum match import and or not true false").split()}
ACTIVE: dict | None = None                                              # another vocabulary for the whole program, see designer.html
OPERATORS = ["<<=", ">>=", "...", "->", "=>", "==", "!=", "<=", ">=", "+=", "-=", "*=", "/=", "%=", "<<", ">>", "..",
             "+", "-", "*", "/", "%", "=", "<", ">", "(", ")", "[", "]", "{", "}", ",", ":", ";", ".", "|", "&", "^", "~", "_"]
ENDS = {"IMAG", "INT", "FLOAT", "STR", "NAME", "true", "false", "return", "break", "continue", ")", "]", "}", "_"}     # a line may end after these
IMAGINARY = False                                                         # is 2.0i a number? (in Bloch)
FILES: list = [None]                                                    # (name, text) of the modules; the line numbers of module k begin at k << 20
ESC = {"n": "\n", "t": "\t", "r": "\r", "0": "\0", '"': '"', "\\": "\\", "{": "{", "}": "}"}


def place(line: int) -> str:
    """How a line is called in a message: 7, or 7 of geometry.em"""
    k = line >> 20; return f"{line & 0xFFFFF} of {FILES[k][0]}" if 0 < k < len(FILES) else str(line)


class EmberError(Exception):
    """An error with a place in the source text."""
    def __init__(self, msg: str, line: int = 0, col: int = 0, hint: str = "", width: int = 1):
        super().__init__(msg)
        self.msg, self.line, self.col, self.hint, self.width = msg, line, col, hint, width

    def show(self, src: str = "", name: str = "program") -> str:
        out = [f"error: {self.msg}"]; k, line = self.line >> 20, self.line & 0xFFFFF
        if 0 < k < len(FILES): name, src = FILES[k]
        lines = src.split("\n")
        if 0 < line <= len(lines):
            n = str(line)
            out += [f"{' ' * len(n)}--> {name}:{line}:{self.col}", f"{n} | {lines[line - 1]}", f"{' ' * len(n)} | {' ' * (self.col - 1)}{'^' * max(1, self.width)}"]
        if self.hint: out.append(f"hint: {self.hint}")
        return "\n".join(out)


class Token:
    __slots__ = ("kind", "text", "line", "col", "val")

    def __init__(self, kind, text, line, col, val=None):
        self.kind, self.text, self.line, self.col, self.val = kind, text, line, col, val

    def __repr__(self): return f"{self.kind}({self.text!r})" if self.kind in ("INT", "FLOAT", "STR", "NAME") else (self.kind if self.kind != "NL" else "NL")


def lex(src: str, keywords: dict | None = None, comments: bool = False) -> list[Token]:
    """keywords maps the words of the source text to the canonical ones: that's all it takes to give the language another vocabulary."""
    kw = keywords or ACTIVE or KEYWORDS
    out: list[Token] = []
    i, line, start, n = 0, 1, 0, len(src)
    open_: list[str] = []
    while i < n:
        c = src[i]
        col = i - start + 1
        if c == "\n":
            if out and out[-1].kind in ENDS and (not open_ or open_[-1] == "{"): out.append(Token("NL", "\n", line, col))
            i += 1; line += 1; start = i; continue
        if c in " \t\r": i += 1; continue
        if src.startswith("//", i) or (c == "#"):
            j = src.find("\n", i); j = n if j < 0 else j
            if comments: out.append(Token("COMMENT", src[i:j], line, col))
            i = j; continue
        if c.isdigit():
            j = i
            if c == "0" and i + 1 < n and src[i + 1] in "xb":
                j = i + 2
                while j < n and (src[j].isalnum() or src[j] == "_"): j += 1
                try: v = int(src[i:j].replace("_", ""), 0)
                except ValueError: raise EmberError(f"'{src[i:j]}' isn't a number", line, col, width=j - i) from None
                kind = "INT"
            else:
                kind = "INT"
                while j < n and (src[j].isdigit() or src[j] == "_"): j += 1
                if j + 1 < n and src[j] == "." and src[j + 1].isdigit():
                    kind = "FLOAT"; j += 1
                    while j < n and (src[j].isdigit() or src[j] == "_"): j += 1
                if j < n and src[j] in "eE" and (src[j + 1:j + 2].isdigit() or (src[j + 1:j + 2] in ("+", "-") and src[j + 2:j + 3].isdigit())):
                    kind = "FLOAT"; j += 2
                    while j < n and src[j].isdigit(): j += 1
                if IMAGINARY and src[j:j + 1] == "i" and not src[j + 1:j + 2].isalnum(): out.append(Token("IMAG", src[i:j + 1], line, col, float(src[i:j].replace("_", "")))); i = j + 1; continue
                if IMAGINARY and j < n and src[j].isalpha(): out.append(Token(kind, src[i:j], line, col, float(src[i:j].replace("_", "")) if kind == "FLOAT" else int(src[i:j].replace("_", "")))); i = j; continue          # 2nm
                if j < n and (src[j].isalpha()): raise EmberError(f"a name can't begin with a digit: '{src[i:j + 1]}…'", line, col, width=j - i + 1)
                text = src[i:j].replace("_", "")
                v = float(text) if kind == "FLOAT" else int(text)
            if kind == "INT" and v > (1 << 64) - 1: raise EmberError("this number doesn't fit into 64 bits", line, col, width=j - i)
            out.append(Token(kind, src[i:j], line, col, v)); i = j; continue
        if c.isalpha() or (c == "_" and i + 1 < n and (src[i + 1].isalnum() or src[i + 1] == "_")):
            j = i
            while j < n and (src[j].isalnum() or src[j] == "_" or (ord(src[j]) > 0x900 and not src[j].isspace())): j += 1       # combining vowel signs belong to the word
            w = src[i:j]
            k = kw.get(w, w); out.append(Token(k, w, line, col) if k in KEYWORDS else Token("NAME", k, line, col)); i = j; continue          # built-in functions can have other names too
        if c == '"':
            parts, text, j = [], "", i + 1                                # "a = {a}" becomes ["a = ", (source, line, col)]
            while True:
                if j >= n or src[j] == "\n": raise EmberError("this text has no closing quote", line, col, width=j - i)
                d = src[j]
                if d == '"': break
                if d == "\\":
                    e = src[j + 1:j + 2]
                    if e not in ESC or not e: raise EmberError(f"unknown escape '\\{e}'", line, j - start + 1, "known: \\n \\t \\r \\0 \\\" \\\\ \\{ \\}", 2)
                    text += ESC[e]; j += 2; continue
                if d == "{":
                    k, depth = j + 1, 1
                    while k < n and src[k] != "\n":
                        if src[k] == '"':
                            k += 1
                            while k < n and src[k] not in '"\n': k += 1 + (src[k] == "\\")
                        depth += (src[k:k + 1] == "{") - (src[k:k + 1] == "}")
                        if depth == 0: break
                        k += 1
                    if depth or k >= n: raise EmberError("this { has no closing }", line, j - start + 1, "write \\{ if you want the character itself")
                    if text: parts.append(text); text = ""
                    parts.append((src[j + 1:k], line, j - start + 2)); j = k + 1; continue
                text += d; j += 1
            if text or not parts: parts.append(text)
            out.append(Token("STR", src[i:j + 1], line, col, parts)); i = j + 1; continue
        for op in OPERATORS:
            if src.startswith(op, i):
                if op in "([{" : open_.append(op)
                elif op in ")]}" and open_: open_.pop()
                out.append(Token(op, op, line, col)); i += len(op); break
        else:
            raise EmberError(f"unexpected character '{c}'", line, col, "a single = assigns, == compares, 'not' negates" if c == "!" else "")
    if out and out[-1].kind != "NL": out.append(Token("NL", "\n", line, i - start + 1))
    out.append(Token("EOF", "end of the file", line, i - start + 1))
    return out
