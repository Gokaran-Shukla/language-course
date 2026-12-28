"""Step 2 of Ember: tokens -> syntax tree. Recursive descent for statements, precedence climbing (Pratt) for expressions. MIT License."""
from __future__ import annotations

from .lexer import EmberError, Token, lex


# what the checker writes into the tree later; not part of the syntax
NOTES = {"unit", "scale", "dims", "matrix", "public", "short", "shorts", "alias", "text", "kind", "line", "col", "ty", "callop", "ref", "targs", "locals", "local", "captures", "fty", "vty", "pty", "rty", "gty", "special", "builtin", "variant", "struct", "indirect", "valued", "is_global", "index", "method"}


class Node:
    """One node of the tree: a kind, a place, and named children."""
    def __init__(self, kind: str, tok, **kw):
        self.kind, self.line, self.col = kind, tok.line, tok.col
        self.ty = None
        self.__dict__.update(kw)

    def fields(self): return {k: v for k, v in self.__dict__.items() if k not in NOTES and v is not None}

    def __repr__(self): return self.kind + "(" + ", ".join(f"{v!r}" for v in self.fields().values()) + ")"


BINARY = {"or": 1, "and": 2, "==": 4, "!=": 4, "<": 4, "<=": 4, ">": 4, ">=": 4, "|": 5, "^": 6, "&": 7, "<<": 8, ">>": 8, "+": 9, "-": 9, "*": 10, "/": 10, "%": 10}
OVERLOAD = ("+", "-", "*", "/")


def head(t) -> str:
    """The name of a written type, as the checker spells it when it looks for an operator."""
    return f"[{head(t.args[0])}]" if t.name == "list" else t.name


ASSIGN = ("=", "+=", "-=", "*=", "/=", "%=", "<<=", ">>=")


class Parser:
    def __init__(self, src: str, keywords=None, line=1, col=1):
        self.kw = keywords
        self.toks = lex(src, keywords)
        if (line, col) != (1, 1):
            for t in self.toks:
                if t.line == 1: t.col += col - 1
                t.line += line - 1
                if t.kind == "STR": t.val = [p if isinstance(p, str) else (p[0], p[1] + line - 1, p[2] + (col - 1 if p[1] == 1 else 0)) for p in t.val]
        self.p = 0
        self.errors: list[EmberError] = []

    # ------------------------------------------------------------ helpers
    @property
    def t(self) -> Token: return self.toks[self.p]

    def next(self) -> Token: t = self.toks[self.p]; self.p += 1; return t

    def at(self, *kinds) -> bool: return self.toks[self.p].kind in kinds

    def take(self, *kinds):
        if self.at(*kinds): return self.next()

    def expect(self, kind: str, what: str = "") -> Token:
        if self.at(kind): return self.next()
        self.fail(f"expected {what or repr(kind)}, found {self.word()}")

    def word(self): return "the end of the line" if self.t.kind == "NL" else "the end of the file" if self.t.kind == "EOF" else f"'{self.t.text}'"

    def fail(self, msg, hint="", tok=None): t = tok or self.t; raise EmberError(msg, t.line, t.col, hint, len(t.text) if t.kind not in ("NL", "EOF") else 1)

    def newlines(self):
        while self.at("NL", ";"): self.next()

    def end(self):
        if self.at("NL", ";"): self.next()
        elif not self.at("}", "EOF"): self.fail(f"expected the end of the line, found {self.word()}", "one statement per line, or a semicolon between them")

    # ------------------------------------------------------------ program and declarations
    def program(self) -> list[Node]:
        out = []
        self.newlines()
        while not self.at("EOF"):
            try: out.append(self.item())
            except EmberError as e:                                      # panic mode: note the error, skip to the next declaration, go on
                self.errors.append(e)
                if len(self.errors) > 9: break
                while not self.at("EOF"):
                    if self.next().kind == "NL" and (self.at("fn", "struct", "enum", "let", "import", "EOF") or self.at("NAME") and self.t.text == "pub"): break
            self.newlines()
        if self.errors: raise self.errors[0]
        return out

    def item(self) -> Node:
        t = self.t
        if t.kind == "import":
            self.next()
            if self.at("STR"): s = self.next(); self.end(); return Node("Import", t, name=s.val[0], text=True)          # import "file.em": take in the whole text
            s = self.expect("NAME", "a module, or a file name in quotes"); alias = s
            if self.at("NAME") and self.t.text == "as": self.next(); alias = self.expect("NAME", "a short name")
            self.end(); return Node("Import", s, name=s.text, alias=alias.text, text=False)
        if t.kind == "NAME" and t.text == "pub" and self.toks[self.p + 1].kind in ("fn", "struct", "enum", "let", "var"): self.next(); n = self.item(); n.public = True; return n
        if t.kind == "fn" and self.toks[self.p + 1].kind == "NAME" and self.toks[self.p + 1].text != "str":
            self.next(); name = self.next().text; gen = self.generics(); ps = self.params(True)
            ret = self.type() if self.take("->") else None
            body = self.block(); return Node("Fn", t, name=name, generics=gen, params=ps, ret=ret, body=body)
        if t.kind == "fn" and self.toks[self.p + 1].text == "str" and self.toks[self.p + 2].kind == "(":       # fn str(p: Point) -> str: how print shows a Point
            self.next(); self.next(); ps = self.params(True); self.expect("->"); ret = self.type()
            if len(ps) != 1: self.fail("str takes one parameter", tok=t)
            return Node("Fn", t, name="str " + head(ps[0][1]), generics=[], params=ps, ret=ret, body=self.block())
        if t.kind == "fn" and self.toks[self.p + 1].kind in OVERLOAD:                     # fn +(a: Vec, b: Vec) -> Vec: what an operator means for own types
            self.next(); op = self.next().kind; ps = self.params(True); self.expect("->", "'->' and the type of the result"); ret = self.type()
            if len(ps) != 2 and (op, len(ps)) != ("-", 1): self.fail(f"the operator {op} needs {'one or ' if op == '-' else ''}two parameters", tok=t)
            return Node("Fn", t, name=" ".join([op] + [head(x) for _, x in ps]), generics=[], params=ps, ret=ret, body=self.block())
        if t.kind == "struct":
            self.next(); name = self.expect("NAME", "the name of the struct").text; gen = self.generics(); self.expect("{"); fs = []; self.newlines()
            while not self.at("}"):
                f = self.expect("NAME", "a field name").text; self.expect(":"); fs.append((f, self.type())); self.take(","); self.newlines()
            self.next(); return Node("Struct", t, name=name, generics=gen, fieldlist=fs)
        if t.kind == "enum":
            self.next(); name = self.expect("NAME", "the name of the enum").text; gen = self.generics(); self.expect("{"); vs = []; self.newlines()
            while not self.at("}"):
                v = self.expect("NAME", "a variant").text; args = []
                if self.take("("): args = self.many(")", self.type)
                vs.append((v, args)); self.take(","); self.newlines()
            self.next(); return Node("Enum", t, name=name, generics=gen, variants=vs)
        return self.statement()

    def generics(self):
        if not self.take("["): return []
        def one(): n = self.expect("NAME", "a type parameter").text; return (n, self.expect("NAME", "Num or Ord").text if self.take(":") else None)
        return self.many("]", one)

    def many(self, close: str, item):
        """item, item, ... close"""
        out = []
        while not self.at(close):
            out.append(item())
            if not self.take(","): break
        self.expect(close, f"',' or '{close}'"); return out

    def params(self, typed, close=")"):
        if close == ")": self.expect("(")
        def one():
            t = self.expect("NAME", "a parameter name")
            if typed and not self.at(":"): self.fail(f"parameter '{t.text}' needs a type", f"write {t.text}: int", t)
            return (t.text, self.type() if self.take(":") else None)
        return self.many(close, one)

    def type(self) -> Node:
        t = self.next()
        if t.kind == "NAME" and self.at(".") and self.toks[self.p + 1].kind == "NAME": self.next(); t.text += "." + self.next().text
        if t.kind == "NAME": return Node("Type", t, name=t.text, args=self.many("]", self.type) if self.take("[") else [])
        if t.kind == "[":
            a = self.type()
            if self.take(":"): b = self.type(); self.expect("]"); return Node("Type", t, name="map", args=[a, b])
            self.expect("]"); return Node("Type", t, name="list", args=[a])
        if t.kind == "fn": self.expect("("); ps = self.many(")", self.type); return Node("Type", t, name="fn", args=ps + [self.type() if self.take("->") else Node("Type", t, name="unit", args=[])])
        self.p -= 1; self.fail(f"expected a type, found {self.word()}", "types: int, float, bool, str, [int], [str: int], fn(int) -> int")

    # ------------------------------------------------------------ statements
    def block(self) -> Node:
        t = self.expect("{"); out = []; self.newlines()
        while not self.at("}"):
            if self.at("EOF"): self.fail("this { is never closed", tok=t)
            out.append(self.statement()); self.newlines()
        self.next(); return Node("Block", t, body=out)

    def statement(self) -> Node:
        t = self.t; k = t.kind
        if k in ("let", "var"):
            self.next(); name = self.expect("NAME", "a name"); ty = self.type() if self.take(":") else None
            self.expect("=", "'=' and a first value"); v = self.expr(); self.end(); return Node("Let", name, name=name.text, mutable=k == "var", type=ty, value=v)
        if k == "while": self.next(); c = self.expr(); return Node("While", t, cond=c, body=self.block())
        if k == "for":
            self.next(); name = self.expect("NAME", "a name for the loop").text; self.expect("in"); a = self.expr()
            b = self.expr() if self.take("..") else None
            return Node("For", t, name=name, start=a, stop=b, body=self.block())
        if k == "return": self.next(); v = None if self.at("NL", "}", ";", "EOF") else self.expr(); self.end(); return Node("Return", t, value=v)
        if k in ("break", "continue"): self.next(); self.end(); return Node(k.capitalize(), t)
        if k == "{": return self.block()
        if k in ("struct", "enum", "import"): self.fail(f"'{t.text}' is only allowed at the top level")
        e = self.expr()
        if self.at(*ASSIGN):
            op = self.next()
            if getattr(e, "matrix", False): v = self.expr(); self.end(); return self.assigned(e, op, v)
            if e.kind not in ("Name", "Index", "Field"): self.fail("only a variable, an element or a field can be assigned", tok=op)
            v = self.expr(); self.end(); return Node("Assign", op, target=e, op=op.kind[:-1] or None, value=v)
        if e.kind in ("If", "Match"): self.take("NL", ";")
        else: self.end()
        return Node("Expr", t, value=e)

    # ------------------------------------------------------------ expressions
    def expr(self, least: int = 0) -> Node:
        a = self.prefix()
        while True:
            t = self.t; bp = BINARY.get(t.kind, -1)
            if bp <= least: return a
            self.next()
            while self.at("NL"): self.next()
            b = self.expr(bp)                                            # everything that binds more strongly belongs to the right side
            if bp == 4 and self.at("==", "!=", "<", "<=", ">", ">="): self.fail("comparisons can't be chained", "write a < b and b < c")
            a = Node("Logic" if t.kind in ("and", "or") else "Bin", t, op=t.kind, a=a, b=b)

    def prefix(self) -> Node:
        t = self.t
        if t.kind == "-": self.next(); return Node("Un", t, op="-", a=self.expr(10))
        if t.kind == "~": self.next(); return Node("Un", t, op="~", a=self.expr(10))
        if t.kind == "not": self.next(); return Node("Un", t, op="not", a=self.expr(3))
        return self.postfix(self.atom())

    def index(self, t, a): i = self.expr(); self.expect("]"); return Node("Index", t, a=a, i=i)
    def assigned(self, e, op, v): return None                             # a dialect may give a meaning to other targets

    def postfix(self, a: Node) -> Node:
        while True:
            t = self.t
            if t.kind == "(": self.next(); a = Node("Call", t, f=a, args=self.many(")", self.expr))
            elif t.kind == "[": self.next(); a = self.index(t, a)
            elif t.kind == ".":
                self.next(); name = self.expect("NAME", "a field or function name")
                if self.at("("): self.next(); a = Node("Call", name, f=Node("Name", name, name=name.text), args=[a] + self.many(")", self.expr), method=True)
                else: a = Node("Field", name, a=a, name=name.text)
            elif t.kind == "NL" and self.toks[self.p + 1].kind == ".": self.next()      # a chain may go on in the next line
            else: return a

    def atom(self) -> Node:
        t = self.next(); k = t.kind
        if k == "INT": return Node("Int", t, value=t.val if t.val < 1 << 63 else t.val - (1 << 64))
        if k == "FLOAT": return Node("Float", t, value=t.val)
        if k in ("true", "false"): return Node("Bool", t, value=k == "true")
        if k == "NAME": return Node("Name", t, name=t.text)
        if k == "STR":
            parts = [Node("Str", t, value=p) if isinstance(p, str) else type(self)(p[0], self.kw, p[1], p[2]).only_expr() for p in t.val]
            return parts[0] if len(t.val) == 1 and isinstance(t.val[0], str) else Node("Interp", t, parts=parts)
        if k == "(": e = self.expr(); self.expect(")"); return e
        if k == "[":
            if self.take(":"): self.expect("]"); return Node("MapLit", t, items=[])
            if self.take("]"): return Node("List", t, items=[])
            a = self.expr()
            if self.take(";"): n = self.expr(); self.expect("]"); return Node("Fill", t, value=a, count=n)
            if self.take(":"):
                items = [(a, self.expr())]
                if self.take(","): items += self.many("]", lambda: (self.expr(), self.expect(":") and self.expr()))
                else: self.expect("]")
                return Node("MapLit", t, items=items)
            items = [a]
            if self.take(","): items += self.many("]", self.expr)
            else: self.expect("]", "',' or ']'")
            return Node("List", t, items=items)
        if k == "if":
            c = self.expr(); a = self.block(); b = None
            if self.at("NL") and self.toks[self.p + 1].kind == "else": self.next()
            if self.take("else"): b = Node("Block", self.t, body=[Node("Expr", self.t, value=self.atom())]) if self.at("if") else self.block()
            return Node("If", t, cond=c, a=a, b=b)
        if k == "match":
            v = self.expr(); self.expect("{"); arms = []; self.newlines()
            while not self.at("}"):
                pt = self.t; p = self.pattern(); g = self.expr() if self.take("if") else None; self.expect("=>")
                b = self.block() if self.at("{") else Node("Block", self.t, body=[Node("Expr", self.t, value=self.expr())])
                arms.append((p, g, b, pt.line)); self.take(","); self.newlines()
            self.next(); return Node("Match", t, value=v, arms=arms)
        if k == "fn": ps = self.params(False); r = self.type() if self.take("->") else None; return Node("Lambda", t, params=ps, ret=r, body=self.block())
        if k == "|":
            ps = self.params(False, "|"); b = self.block() if self.at("{") else None
            if b is None: e = self.expr(); b = Node("Block", e, body=[Node("Expr", e, value=e)])
            return Node("Lambda", t, params=ps, ret=None, body=b)
        self.p -= 1
        self.fail(f"expected an expression, found {self.word()}")

    def only_expr(self): e = self.expr(); self.take("NL"); self.expect("EOF", "'}'"); return e

    def pattern(self) -> Node:
        t = self.next()
        if t.kind == "_": return Node("PAny", t)
        if t.kind in ("INT", "FLOAT"): return Node("PLit", t, value=t.val)
        if t.kind == "-" and self.at("INT", "FLOAT"): return Node("PLit", t, value=-self.next().val)
        if t.kind in ("true", "false"): return Node("PLit", t, value=t.kind == "true")
        if t.kind == "STR" and isinstance(t.val[0], str) and len(t.val) == 1: return Node("PLit", t, value=t.val[0])
        if t.kind == "NAME" and self.at(".") and self.toks[self.p + 1].kind == "NAME": self.next(); t.text += "." + self.next().text
        if t.kind == "NAME": return Node("PCon", t, name=t.text, args=self.many(")", self.pattern) if self.take("(") else None)
        self.p -= 1; self.fail(f"expected a pattern, found {self.word()}")


def parse(src: str, keywords=None) -> list[Node]: return Parser(src, keywords).program()


def tree(n, depth=0) -> str:
    """The syntax tree as indented text."""
    pad = "  " * depth
    if isinstance(n, Node):
        head, kids = [], []
        for k, v in n.fields().items():
            if isinstance(v, (Node, list, tuple)): kids.append((k, v))
            else: head.append(f"{k}={v!r}" if k != "op" else str(v))
        s = f"{pad}{n.kind} {' '.join(head)}".rstrip() + (f"  : {n.ty}" if isinstance(n.ty, str) else "") + "\n"
        return s + "".join(tree(v, depth + 1) for _, v in kids)
    if isinstance(n, (list, tuple)): return "".join(tree(v, depth) if isinstance(v, (Node, list, tuple)) else (f"{pad}{v}\n" if v is not None else "") for v in n)
    return f"{pad}{n}\n"
