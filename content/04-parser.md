---
title: "The Parser: Words to Trees"
part: Part II · The Front End
focus: ★★ Core
time: 7 h
summary: The parser finds the structure in a row of words. One function per rule for statements; one short loop with a table of numbers for all expressions, however many operators there are. What a good tree looks like, how newlines, calls and lambdas fit in, and how to add a new statement in ten minutes. Project - the complete parser of a language with functions, loops and lists.
---

## 4.1 One function per rule

In Module 2 we wrote a grammar. Now each rule becomes a function, and the translation is almost mechanical:

| In the grammar | In the parser |
|---|---|
| a word `"while"` | `expect("while")` |
| a rule `block` | call `block()` |
| `a \| b` | look at the next word, choose |
| `{ a }` | `while` the next word can begin an a |
| `[ a ]` | `if` the next word can begin an a |

Three small helpers do the work with the words: `at(kind)` looks, `next()` takes, `expect(kind)` takes or complains.

```python norun
def while_statement(self):
    t = self.expect("while")
    condition = self.expression()
    body = self.block()
    return Node("While", t, cond=condition, body=body)
```

Every node keeps the place `t` of its first word: later stages need it for messages.

## 4.2 A tree without decoration

The tree should contain what matters for the *meaning* and nothing else. Brackets, commas and semicolons have done their duty once the structure stands: `(a + b)` and `a + b` give the same node. One speaks of an **abstract syntax tree** (AST).

```text
if x < 0 { print("minus") }        If
                                     cond: Bin <  (Name x, Int 0)
                                     then: Block
                                             Call print (Str "minus")
```

See the tree of your own program: [Ember Studio, tab 2](../studio.html?tab=ast).

**Sugar.** Some forms are only a nicer way to write others. `x += 1` is `x = x + 1`; `xs.map(f)` in Ember is `map(xs, f)`; `for x in xs` is a `while` with a counter. The parser may translate them at once, or keep them for better error messages and let a later stage do it. Rule of thumb: keep the tree close to the source text.

:::quiz single
Why should the tree remember that the user wrote `x += "a"` and not simply `x = x + "a"`?
- [ ] Because += is faster
- [x] So that error messages speak about what the user wrote, and the place `x` is calculated only once
- [ ] The parser can't translate it
- [ ] For the lexer
> With `xs[f()] += 1` the function f must run once, not twice. The later translation takes care of it (Module 12).
:::

## 4.3 Expressions with a table: Pratt's loop

One function per level, as in Module 1, becomes tedious with ten levels of precedence. Vaughan Pratt found a wonderful solution in 1973: **one** function, and a table with a number for each operator that says how strongly it binds.

```python
POWER = {"or": 1, "and": 2, "==": 4, "<": 4, ">": 4, "+": 9, "-": 9, "*": 10, "/": 10}

def parse(words):
    words = words + ["end"]; i = 0
    def expression(least=0):
        nonlocal i
        left = words[i]; i += 1                           # an operand (here only simple words)
        while POWER.get(words[i], -1) > least:            # does the next operator bind more strongly than what waits outside?
            op = words[i]; i += 1
            left = (op, left, expression(POWER[op]))      # then it takes 'left' as its left side
        return left
    return expression()

for text in ("a + b * c", "a * b + c", "a - b - c", "a < b + c and d or e"): print(text, "→", parse(text.split()))
```

Read the loop as a contest: the word between two operators goes to the one that pulls harder. In `a + b * c`: after `+` the function calls itself with `least = 9`. There `b` is read, and `*` (10) is stronger than 9: so it takes b. In `a * b + c` the inner call sees `+` (9), not stronger than 10, and returns only `b`.

**Left or right?** With `expression(POWER[op])` an equal operator is *not* stronger: so `a - b - c` closes on the left. For a right-associative operator like `**` call `expression(POWER[op] - 1)`.

:::exercise Powers and signs
Extend the loop: write `parse(words)` with the operators `+ -` (9), `* /` (10), `**` (12, right-associative), the prefix `-` (as `("neg", x)`), brackets, and calls `f ( a , b )` as `("call", "f", [args])`. The sign binds like multiplication from the left: `- a * b` is `(-a) * b`, but `- a ** 2` is `-(a ** 2)`, as in mathematics.

```python starter
def parse(words):
    POWER = {"+": 9, "-": 9, "*": 10, "/": 10, "**": 12}
    words = words + ["end"]; i = 0
    def expression(least=0):
        nonlocal i
        left = words[i]; i += 1
        while POWER.get(words[i], -1) > least:
            op = words[i]; i += 1
            left = (op, left, expression(POWER[op]))
        return left
    return expression()
```

```python solution
def parse(words):
    POWER = {"+": 9, "-": 9, "*": 10, "/": 10, "**": 12}
    words = words + ["end"]; i = 0
    def expression(least=0):
        nonlocal i
        w = words[i]; i += 1
        if w == "-": left = ("neg", expression(10))
        elif w == "(":
            left = expression()
            if words[i] != ")": raise SyntaxError("a ) is missing")
            i += 1
        else: left = w
        while words[i] == "(":
            i += 1; args = []
            while words[i] != ")":
                args.append(expression())
                if words[i] == ",": i += 1
            i += 1; left = ("call", left, args)
        while POWER.get(words[i], -1) > least:
            op = words[i]; i += 1
            left = (op, left, expression(POWER[op] - (op == "**")))
        return left
    return expression()
```

```python tests
p = lambda t: parse(t.split())
check(p("a ** b ** c") == ("**", "a", ("**", "b", "c")), "powers close on the right")
check(p("a - b - c") == ("-", ("-", "a", "b"), "c"), "minus on the left")
check(p("- a * b") == ("*", ("neg", "a"), "b"), "(-a) * b")
check(p("- a ** 2") == ("neg", ("**", "a", "2")), "-(a ** 2)")
check(p("2 * ( a + b )") == ("*", "2", ("+", "a", "b")), "brackets")
check(p("f ( a + 1 , g ( ) ) * 2") == ("*", ("call", "f", [("+", "a", "1"), ("call", "g", [])]), "2"), "calls inside calls")
```

**Line by line.** A sign is an operator without a left side: it calls `expression(10)`, so it takes everything stronger than 10, that is only `**`. Brackets start again with `least = 0`: inside them everything is allowed. For `**` the number is lowered by one, so an equal operator on the right side wins. A call binds more strongly than any operator, so it's processed right after the operand.
:::

## 4.4 Statements

The first word decides almost always: `let`, `while`, `for`, `return`. Everything else begins with an expression; if an `=` follows, it was an assignment. Then check that the left side is a *place* (a variable, an element, a field): `f(x) = 3` is well-formed for the grammar, but nonsense.

**Where does a statement end?** With the word NL from the lexer, or before a `}`. The parser says it explicitly, because the message "expected the end of the line" is far better than a strange error two lines below.

**`if` as an expression.** In Ember `if` stands among the *operands*, so `let s = if a { 1 } else { 2 }` works without any special rule. `else if` is an `else` whose block contains only an `if`.

**Lambdas.** `|x| x + 1`: a `|` at the place of an operand can't be the or-operator, so it begins a lambda. The same sign with two meanings, and no ambiguity: the *position* decides.

## 4.5 A new statement in ten minutes

Let's add `loop 3 { … }` to Ember. (Not `repeat`: the library already has a function of that name. Every new keyword takes a name away from somebody.) Three places:

1. **Lexer**: the word `loop` into the keywords.
2. **Parser**: in `statement()` a rule that reads `loop`, an expression and a block.
3. The rest of the compiler? Nothing, if the parser builds from it a tree that already exists: `for _ in 0..3 { … }`.

```python
import ember
from ember import lexer, parser
from ember.lower import lower
from ember.bytecode import VM

lexer.KEYWORDS["loop"] = "loop"
old = parser.Parser.statement

def statement(self):
    if self.at("loop"):
        t = self.next(); times = self.expr(); body = self.block()
        return parser.Node("For", t, name="_", start=parser.Node("Int", t, value=0), stop=times, body=body)
    return old(self)
parser.Parser.statement = statement

VM(lower(ember.check('var s = 1\nloop 5 { s *= 2 }\nprint("s =", s)'))).run()
del lexer.KEYWORDS["loop"]; parser.Parser.statement = old
```

Our small extension runs through the type checker, all engines and the optimiser, although none of them has ever heard of `loop`. That's the power of sugar.

:::exercise until
Write `until(tokens)`: a small parser for a list of words of the form `until CONDITION { BODY }`, where CONDITION is one word and BODY a list of single-word statements or further `until` loops. It returns nested tuples and translates the sugar at once: `until c { a b }` becomes `("while", ("not", "c"), ["a", "b"])`. Missing braces: `SyntaxError`.

```python starter
def until(tokens):
    return ("while", tokens[1], tokens[3:-1])
```

```python solution
def until(tokens):
    toks = list(tokens) + [None]; i = 0
    def expect(w):
        nonlocal i
        if toks[i] != w: raise SyntaxError(f"expected {w}, found {toks[i]}")
        i += 1
    def loop():
        nonlocal i
        expect("until"); cond = toks[i]; i += 1; expect("{"); body = []
        while toks[i] != "}":
            if toks[i] is None: raise SyntaxError("this { is never closed")
            if toks[i] == "until": body.append(loop())
            else: body.append(toks[i]); i += 1
        expect("}"); return ("while", ("not", cond), body)
    tree = loop(); expect(None)
    return tree
```

```python tests
check(until("until done { work rest }".split()) == ("while", ("not", "done"), ["work", "rest"]), "one loop")
check(until("until a { x until b { y } z }".split()) == ("while", ("not", "a"), ["x", ("while", ("not", "b"), ["y"]), "z"]), "a loop inside a loop")
check(until("until a { }".split()) == ("while", ("not", "a"), []), "an empty body")
for bad in ("until a { x", "until a x }", "until a { x } }"):
    try: until(bad.split()); check(False, bad)
    except SyntaxError: check(True, bad)
```

**Line by line.** `loop` calls itself for the inner loop and leaves `i` right behind its `}`: each function eats exactly its own words. That's the contract of recursive descent; if every function keeps it, everything fits together. The `None` at the end is a sentinel: it saves the test for the end of the list at every access. `expect(None)` at the end finds superfluous words.
:::

:::quiz multi
What's true of Pratt's method?
- [x] A new binary operator is one more entry in a table
- [x] Prefix operators and brackets are handled where an operand is expected
- [ ] It needs one function per level of precedence
- [x] Associativity is decided by a difference of one in the binding power
> That's why even large compilers with handwritten parsers (clang, V8, rustc) use it for expressions.
:::

## Challenge questions

1. **Users who define operators.** In Haskell or Swift programs can define new operators with their own precedence. What does this mean for the parser?

:::answer Answer
The table isn't known when the parser starts: a definition may stand behind the use, or in another file. Common solution: the parser first reads an expression as a flat list `a op b op c`; only when all definitions are known does a second pass build the trees (Haskell calls it "fixity resolution"). Swift demands that operators and their precedence groups are declared, with imports read first. For the reader the freedom has a price: one can't read `a <+> b *> c` without looking up two tables. Ember says no.
:::

2. **Chained comparisons.** Python understands `0 <= x < 10`. C also accepts it, with a different meaning. Ember refuses. Explain all three, and implement Python's version in words.

:::answer Answer
C: `(0 <= x) < 10` compares 0 or 1 with 10: always true: a trap. Ember: comparisons aren't associative; if after a comparison another one follows, there's an error message that says what to write. Python: the parser collects operands and operators into *one* node `Compare(0, [<=, <], [x, 10])`, whose meaning is `0 <= x and x < 10`, but x is calculated only once: so a temporary variable is needed. In the Pratt loop: after building a comparison look whether the next operator is on the same level; if so, append to the node instead of nesting.
:::

## Plan your project: a parser for a real language

Statements, functions, lists, and all operators: "Spark", a smaller sister of Ember.

**What to build.** (1) A lexer with the newline rule of Module 3. (2) The parser with `fn`, `let`, assignment, `if/else`, `while`, `return`, calls, indexing, list literals. (3) A printer that turns the tree back into source text with as few brackets as possible. (4) The best test for a parser: `parse(print(tree)) == tree` for many random trees.

**Milestones.** The example program survives the round trip; 500 random expressions too.

:::answer Full solution with line-by-line explanation
```python
import random, re

KEY = {"fn", "let", "if", "else", "while", "return", "and", "or", "not"}
POWER = {"or": 1, "and": 2, "==": 4, "!=": 4, "<": 4, "<=": 4, ">": 4, ">=": 4, "+": 9, "-": 9, "*": 10, "/": 10, "%": 10}

def lex(src):
    out, open_ = [], []
    for m in re.finditer(r'(\d+)|([A-Za-z_]\w*)|("[^"\n]*")|(==|!=|<=|>=|[-+*/%<>=(){}\[\],])|(\n)|//[^\n]*|[ \t]+|(.)', src + "\n"):
        num, name, text, op, nl, bad = m.groups()
        if bad: raise SyntaxError(f"unexpected {bad!r}")
        if num: out.append(("num", int(num)))
        elif name: out.append((name, name) if name in KEY else ("name", name))
        elif text: out.append(("text", text[1:-1]))
        elif op:
            if op in "([{": open_.append(op)
            elif op in ")]}" and open_: open_.pop()
            out.append((op, op))
        elif nl and out and out[-1][0] in ("num", "name", "text", ")", "]", "}", "return") and (not open_ or open_[-1] == "{"): out.append(("nl", "\n"))
    return out + [("eof", "")]

class Parser:
    def __init__(self, src): self.t, self.i = lex(src), 0
    def at(self, *k): return self.t[self.i][0] in k
    def next(self): self.i += 1; return self.t[self.i - 1][1]
    def expect(self, k):
        if not self.at(k): raise SyntaxError(f"expected {k}, found {self.t[self.i][1]!r}")
        return self.next()
    def skip(self):
        while self.at("nl"): self.next()
    def program(self):
        out = []; self.skip()
        while not self.at("eof"): out.append(self.statement()); self.skip()
        return out
    def block(self):
        self.expect("{"); out = []; self.skip()
        while not self.at("}"): out.append(self.statement()); self.skip()
        self.next(); return out
    def many(self, close, item):
        out = []
        while not self.at(close):
            out.append(item())
            if self.at(","): self.next()
            else: break
        self.expect(close); return out
    def end(self):
        if self.at("nl"): self.next()
        elif not self.at("}", "eof"): raise SyntaxError(f"expected the end of the line, found {self.t[self.i][1]!r}")
    def statement(self):
        if self.at("fn"): self.next(); n = self.expect("name"); self.expect("("); return ("fn", n, self.many(")", lambda: self.expect("name")), self.block())
        if self.at("while"): self.next(); return ("while", self.expr(), self.block())
        if self.at("if"):
            self.next(); c, a, b = self.expr(), self.block(), []
            if self.at("else"): self.next(); b = [self.statement()] if self.at("if") else self.block()
            return ("if", c, a, b)
        if self.at("return"): self.next(); e = None if self.at("nl", "}") else self.expr(); self.end(); return ("return", e)
        if self.at("let"): self.next(); n = self.expect("name"); self.expect("="); e = self.expr(); self.end(); return ("let", n, e)
        e = self.expr()
        if self.at("="):
            if e[0] not in ("var", "index"): raise SyntaxError("only a variable or an element can be assigned")
            self.next(); v = self.expr(); self.end(); return ("set", e, v)
        self.end(); return ("do", e)
    def expr(self, least=0):
        a = self.operand()
        while POWER.get(self.t[self.i][0], -1) > least: op = self.next(); a = ("bin", op, a, self.expr(POWER[op]))
        return a
    def operand(self):
        if self.at("-"): self.next(); return ("neg", self.expr(10))
        if self.at("not"): self.next(); return ("not", self.expr(3))
        if self.at("num"): a = ("num", self.next())
        elif self.at("text"): a = ("text", self.next())
        elif self.at("name"): a = ("var", self.next())
        elif self.at("("): self.next(); a = self.expr(); self.expect(")")
        elif self.at("["): self.next(); a = ("list", self.many("]", self.expr))
        else: raise SyntaxError(f"expected an expression, found {self.t[self.i][1]!r}")
        while self.at("(", "["):
            if self.next() == "(": a = ("call", a, self.many(")", self.expr))
            else: a = ("index", a, self.expr()); self.expect("]")
        return a

def show(e, least=0):
    """Tree -> text. Brackets only where the tree would come out differently without them."""
    k = e[0]
    if k in ("num", "var"): return str(e[1])
    if k == "text": return f'"{e[1]}"'
    if k == "list": return "[" + ", ".join(map(show, e[1])) + "]"
    if k == "call": return show(e[1], 11) + "(" + ", ".join(map(show, e[2])) + ")"
    if k == "index": return show(e[1], 11) + "[" + show(e[2]) + "]"
    if k == "bin": p = POWER[e[1]]; s = f"{show(e[2], p - 1)} {e[1]} {show(e[3], p)}"
    elif k == "neg": p = 10.5; s = "-" + show(e[1], 10)
    else: p = 3; s = "not " + show(e[1], 3)
    return f"({s})" if p <= least else s

def pretty(ss, pad=""):
    out = []
    for s in ss:
        k = s[0]; inner = lambda b: "{\n" + pretty(b, pad + "  ") + pad + "}"
        out.append(pad + (f"fn {s[1]}({', '.join(s[2])}) {inner(s[3])}" if k == "fn" else f"while {show(s[1])} {inner(s[2])}" if k == "while" else f"if {show(s[1])} {inner(s[2])}" + (f" else {inner(s[3])}" if s[3] else "") if k == "if"
                   else "return" + (f" {show(s[1])}" if s[1] else "") if k == "return" else f"let {s[1]} = {show(s[2])}" if k == "let" else f"{show(s[1])} = {show(s[2])}" if k == "set" else show(s[1])) + "\n")
    return "".join(out)

source = '''
fn biggest(xs, n) {
  let best = xs[0]; '''.replace(";", "") + '''
  let i = 1
  while i < n and not (i == 100) {
    if xs[i] > best { best = xs[i] } else if xs[i] == best { print("again",
        xs[i]) }
    i = i + 1
  }
  return (best)
}
print(biggest([3, 9, 2 * (4 + 1), -1], 4))
'''
tree = Parser(source).program(); again = pretty(tree)
print(again); print("round trip:", Parser(again).program() == tree)

rng = random.Random(3)
def tree_of(d):
    if d == 0: return rng.choice([("num", rng.randint(0, 9)), ("var", rng.choice("abc")), ("text", "t")])
    k = rng.random(); s = lambda: tree_of(d - rng.randint(1, d))
    if k < 0.6:
        op = rng.choice(list(POWER)); return ("bin", op, s(), s())
    return ("neg", s()) if k < 0.7 else ("not", s()) if k < 0.8 else ("call", ("var", "f"), [s(), s()]) if k < 0.9 else ("index", s(), s())
trees = [tree_of(5) for _ in range(500)]
print("random expressions that survive:", sum(Parser(show(t)).expr() == t for t in trees), "of 500; for example", show(max(trees[:40], key=lambda t: len(show(t))))[:90])
```

**The lexer** is a single pattern with groups; the group that matched tells the kind. The newline rule needs the stack of open brackets.

**`many`** reads lists with commas for calls, parameters and list literals: written once, used three times. It allows a comma at the end.

**`show`** is the mirror image of the Pratt loop: `least` is the strength of the operator outside. The left child gets `p - 1`, the right one `p`: so `a - (b - c)` keeps its brackets and `(a - b) - c` loses them.

**The round trip** is a very strong test: 500 random trees go through printer and parser. A mistake in either shows up at once. (It did: the first version printed the tree of `(not a) < b` without its brackets, and 25 of the 500 came back different.) The formatter of your language (Module 22) begins exactly here.
:::
