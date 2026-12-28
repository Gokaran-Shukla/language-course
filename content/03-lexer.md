---
title: "The Lexer: Characters to Words"
part: Part II · The Front End
focus: ★ Core
time: 5 h
summary: The first real part of the compiler. How to cut a text into words with a loop and a few rules - names, numbers, texts with escapes and with programs inside, comments, line ends that matter. Then the theory that makes it fast - patterns become machines with states. Words in any script of the world. Project - a generator that builds a lexer from a list of patterns.
---

## 3.1 What's a token?

A token is a word with a **kind**, its **text**, and its **place**. The place (line and column) is needed for error messages: never throw it away.

```text
let price = 12.50   →   let   NAME(price)   =   FLOAT(12.5)   end of line
```

The kind matters for the parser: for it every name is the same. The text matters later: *which* name?

Look at the tokens of your own program in [Ember Studio](../studio.html?tab=tokens).

## 3.2 The main loop

The lexer looks at one character and decides from it what begins here:

```python
def lex(src):
    out, i, line, start = [], 0, 1, 0
    while i < len(src):
        c, col = src[i], i - start + 1
        if c == "\n": i += 1; line += 1; start = i; continue
        if c.isspace(): i += 1; continue
        if src.startswith("//", i):                                  # a comment: up to the end of the line
            while i < len(src) and src[i] != "\n": i += 1
            continue
        j = i
        if c.isdigit():
            while j < len(src) and src[j].isdigit(): j += 1
            if src[j:j + 1] == "." and src[j + 1:j + 2].isdigit():   # 1.5 yes; but 1..5 is a range
                j += 1
                while j < len(src) and src[j].isdigit(): j += 1
                kind = "FLOAT"
            else: kind = "INT"
        elif c.isalpha() or c == "_":
            while j < len(src) and (src[j].isalnum() or src[j] == "_"): j += 1
            kind = src[i:j] if src[i:j] in ("let", "if", "while", "fn") else "NAME"
        else:
            two = src[i:i + 2]
            j = i + (2 if two in ("==", "!=", "<=", ">=", "->", "..") else 1); kind = src[i:j]
        out.append((kind, src[i:j], line, col)); i = j
    return out

for t in lex("let n = 10 // ten\nif n >= 1.5 { f(1..n) }"): print(t)
```

Three rules are hidden in it:

- **Longest match**: `>=` is one word, not `>` and `=`. So test the long signs first.
- **Keywords are names** at first; a dictionary decides at the end. So `iffy` isn't `if` + `fy`.
- **Look one character further** where needed: `1.5` against `1..5`.

:::quiz single
Why isn't `-5` a single token in most languages, but two: `-` and `5`?
- [x] Otherwise `a-5` would be the two words `a` and `-5`, with no operator between them
- [ ] Because negative numbers are rare
- [ ] Because the lexer doesn't know numbers
- [ ] To save memory
> The lexer doesn't know whether something stands before the minus. The parser does: there `-` is either an operator between two values or a sign before one.
:::

## 3.3 Line ends

Should a statement end with `;` or with the line? Semicolons are easy for the machine, line ends are nice for people. Ember does it like Go, with one rule in the lexer:

> A line end counts as "end of statement" if the last word could be the end of a statement (a name, a number, a text, `)`, `]`, `}`, `return`, `break` …) **and** no round or square bracket is open.

So a long call or a long list may run over many lines, and `a +` at the end of a line goes on in the next. In the code of the real lexer this is a single line:

```python norun
if out and out[-1].kind in ENDS and (not open_ or open_[-1] == "{"): out.append(Token("NL", "\n", line, col))
```

`open_` is a stack of the open brackets. Inside `{ }` line ends count again, even if this block lies inside a call.

## 3.4 Texts

Texts are the hardest tokens, because a second little language lives in them:

- **Escapes**: `\n`, `\"`, `\\`. While reading, translate them into the real characters.
- **An end that's missing**: report the *beginning* of the text, not the end of the file.
- **Programs inside**: `"sum = {a + b}"`. The lexer cuts it into parts: `"sum = "` and the source text `a + b` with its place. The parser later calls itself for the second part. Watch out for braces and quotes inside the braces: `"{f("}")}"`.

:::exercise Read a text
Write `read_text(src, i)`: `src[i]` is the opening quote. Returns `(parts, end)`: `end` is the index after the closing quote; `parts` is a list of texts (with escapes `\n`, `\t`, `\"`, `\\`, `\{` translated) and of tuples `("code", source)` for `{…}`. Braces may be nested. Without a closing quote: `SyntaxError`. Empty texts between the parts are left out, but `""` gives `[""]`.

```python starter
def read_text(src, i):
    end = src.index('"', i + 1)
    return [src[i + 1:end]], end + 1
```

```python solution
def read_text(src, i):
    parts, text, j = [], "", i + 1
    while True:
        if j >= len(src) or src[j] == "\n": raise SyntaxError("this text has no closing quote")
        c = src[j]
        if c == '"': break
        if c == "\\":
            text += {"n": "\n", "t": "\t", '"': '"', "\\": "\\", "{": "{"}[src[j + 1]]; j += 2
        elif c == "{":
            k, depth = j + 1, 1
            while depth:
                if k >= len(src): raise SyntaxError("this { has no closing }")
                depth += (src[k] == "{") - (src[k] == "}"); k += 1
            if text: parts.append(text); text = ""
            parts.append(("code", src[j + 1:k - 1])); j = k
        else: text += c; j += 1
    if text or not parts: parts.append(text)
    return parts, j + 1
```

```python tests
check(read_text('x = "hi" + y', 4) == (["hi"], 8), "a simple text")
check(read_text(r'"a\n\"b\""', 0) == (['a\n"b"'], 10), "escapes")
check(read_text('"n = {a + b}!"', 0)[0] == ["n = ", ("code", "a + b"), "!"], "a program inside")
check(read_text('"{ {1} }"', 0)[0] == [("code", " {1} ")], "nested braces")
check(read_text(r'"\{x}"', 0)[0] == ["{x}"], "an escaped brace is just a brace")
check(read_text('""', 0) == ([""], 2), "the empty text")
try: read_text('"abc', 0); check(False, "no end")
except SyntaxError: check(True, "no end")
```

**Line by line.** `text` collects ordinary characters until a brace or the end comes. For `{` a counter finds the matching `}`: +1 for each opening, −1 for each closing one. `src[j + 1:k - 1]` is the program without its braces. The real lexer also skips quotes inside the braces and remembers the line and the column, so that an error in the inner program points to the right place.
:::

## 3.5 Words in every script

Half the world writes in letters outside of a–z. Python's `isalpha` knows them all, so names like `größe`, `число` or `値` cost nothing. A trap: in Hindi and other Indian scripts the vowel signs are characters of their own that *aren't* letters by this test: `लिखो` is ल + ि + ख + ो. Ember's lexer allows such combining signs inside a word. And if keywords come from a dictionary, the language can speak any language:

```python
from ember import lexer, check
from ember.lower import lower
from ember.bytecode import VM

lexer.ACTIVE = {"काम": "fn", "अगर": "if", "वरना": "else", "लौटाओ": "return", "लिखो": "print"}
src = """
काम बड़ा(a: int, b: int) -> int { अगर a > b { लौटाओ a } वरना { लौटाओ b } }
लिखो("बड़ा:", बड़ा(3, 7))
"""
VM(lower(check(src))).run()
lexer.ACTIVE = None
```

That's the whole trick behind the [Language Designer](../designer.html).

## 3.6 The theory: patterns and machines

A lexer rule can be written as a **regular expression**: `[0-9]+`, `[a-z][a-z0-9]*`. Each regular expression can be turned into a **finite automaton**: a machine that has only a state, and changes it with every character. For a number with fraction:

```text
(start) --digit--> (whole: INT) --.--> (dot) --digit--> (fraction: FLOAT)
                    ↺ digit                              ↺ digit
```

Run it as long as a move is possible; remember the last accepting state: that's the longest match. One table lookup per character: nothing is faster.

- **Thompson** (1968) builds from a pattern a machine with "free" moves (an NFA): it may be in several states at once.
- The **subset construction** turns this into a machine with exactly one state (a DFA): each of its states stands for a *set* of the old ones.

What automata can't do: count. "As many `)` as `(`" needs unlimited memory. That's the border between lexer and parser, and the reason why there are two of them.

:::exercise A machine with a table
Write `longest(table, accepting, text, i)`: runs a DFA from `text[i]` on. `table[state]` is a dictionary from character classes to states; the classes are "digit", "letter", or the character itself. Start state 0. Returns `(kind, end)` of the longest match; `accepting` maps states to kinds. If nothing fits: `None`.

```python starter
def longest(table, accepting, text, i):
    state = 0
    while i < len(text) and text[i] in table[state]:
        state = table[state][text[i]]; i += 1
    return accepting[state], i
```

```python solution
def longest(table, accepting, text, i):
    state, best = 0, None
    while i < len(text):
        c = text[i]
        cls = "digit" if c.isdigit() else "letter" if c.isalpha() else c
        if cls not in table.get(state, {}): break
        state = table[state][cls]; i += 1
        if state in accepting: best = (accepting[state], i)
    return best
```

```python tests
T = {0: {"digit": 1, "letter": 4, "<": 5}, 1: {"digit": 1, ".": 2}, 2: {"digit": 3}, 3: {"digit": 3}, 4: {"letter": 4, "digit": 4}, 5: {"=": 6}}
A = {1: "INT", 3: "FLOAT", 4: "NAME", 5: "<", 6: "<="}
check(longest(T, A, "3.25+x", 0) == ("FLOAT", 4), "3.25")
check(longest(T, A, "1..5", 0) == ("INT", 1), "1..5: the dot was a wrong track, go back to the last good place")
check(longest(T, A, "a<=b1", 1) == ("<=", 3), "<= is longer than <")
check(longest(T, A, "a<=b1", 3) == ("NAME", 5), "b1")
check(longest(T, A, "?", 0) is None, "nothing fits")
```

**Line by line.** The important line is `if state in accepting: best = …`. In `1..5` the machine happily goes from "whole" to "dot", but there it gets stuck, in a state that isn't accepting. The answer is the last good place: `1`. Without this memory the lexer would choke on every range.
:::

:::quiz multi
Which jobs can a finite automaton do?
- [x] Recognise numbers with an exponent
- [x] Recognise comments that begin with `//`
- [ ] Recognise nested comments `/* /* */ */` of any depth
- [x] Find the longest operator
> Nested comments need counting. A handwritten lexer simply takes a counter: practice may leave the theory at such a point.
:::

## Challenge questions

1. **Maximal munch goes wrong.** In older C++, `vector<vector<int>>` was a syntax error. Why, and how would you solve it?

:::answer Answer
The longest match makes `>>` a single token, the shift operator. The parser wanted two closing brackets. The old rule: write a space, `> >`. Since 2011 the parser splits a `>>` into two when it's waiting for a closing bracket. Ember avoids the whole problem: type parameters stand in `[ ]`, which are never operators. A lexer and a grammar must be designed together: every reuse of a sign costs something later.
:::

2. **How fast can a lexer be?** Estimate the time for a file of one megabyte with (a) our Python loop, (b) a table-driven automaton in C, (c) a lexer with SIMD instructions.

:::answer Answer
(a) Around 100–200 ns per character: some 0.15 s. (b) One table lookup and one branch per character, 1–2 ns: a millisecond or two. (c) simdjson classifies 32 or 64 bytes at once: about a gigabyte per second and more, a millisecond or less. For a programming language (a) is a problem only with large programs; compilers spend at most some percent of their time in the lexer once it's written in a fast language. But formats like JSON consist *only* of lexing: there it's worth everything.
:::

## Plan your project: a lexer generator

Give it a list of names and patterns, and get a lexer, as with the classic tool `lex` of 1975.

**What to build.** (1) A parser for small regular expressions: characters, `.`, classes `[a-z_]`, `( )`, `|`, `* + ?`. (2) Thompson's construction to an NFA. (3) The subset construction to a DFA. (4) The driver: longest match, and among equally long ones the first rule. (5) Compare with Python's `re`.

**Milestones.** The rules for Ember's numbers, names and operators work; `while` is a keyword but `whiles` a name; the DFA has fewer than 60 states.

:::answer Full solution with line-by-line explanation
```python
import random, re, string
from collections import defaultdict

ALL = frozenset(string.printable)

def parse(p):
    """Regular expression -> tree: ('set', characters), ('cat', a, b), ('or', a, b), ('star', a), ('empty',)"""
    i = 0
    def alt():
        nonlocal i
        a = cat()
        while i < len(p) and p[i] == "|": i += 1; a = ("or", a, cat())
        return a
    def cat():
        a = ("empty",)
        while i < len(p) and p[i] not in "|)": b = repeat(); a = b if a == ("empty",) else ("cat", a, b)
        return a
    def repeat():
        nonlocal i
        a = atom()
        while i < len(p) and p[i] in "*+?":
            a = ("star", a) if p[i] == "*" else ("cat", a, ("star", a)) if p[i] == "+" else ("or", a, ("empty",)); i += 1
        return a
    def atom():
        nonlocal i
        c = p[i]; i += 1
        if c == "(": a = alt(); i += 1; return a
        if c == ".": return ("set", ALL - {"\n"})
        if c == "\\": i += 1; return ("set", frozenset({"d": string.digits, "n": "\n", "s": " \t"}.get(p[i - 1], p[i - 1])))
        if c == "[":
            chars, neg = set(), p[i] == "^"; i += neg
            while p[i] != "]":
                if p[i + 1] == "-" and p[i + 2] != "]": chars |= {chr(x) for x in range(ord(p[i]), ord(p[i + 2]) + 1)}; i += 3
                else: chars.add(p[i]); i += 1
            i += 1; return ("set", ALL - chars if neg else frozenset(chars))
        return ("set", frozenset(c))
    return alt()

class NFA:
    def __init__(self): self.free, self.moves, self.n = defaultdict(set), defaultdict(list), 0
    def state(self): self.n += 1; return self.n - 1
    def add(self, t):
        """Thompson: every tree becomes a piece with one entrance and one exit."""
        a, z = self.state(), self.state(); k = t[0]
        if k == "empty": self.free[a].add(z)
        elif k == "set": self.moves[a].append((t[1], z))
        elif k == "cat": (b, c), (d, e) = self.add(t[1]), self.add(t[2]); self.free[a].add(b); self.free[c].add(d); self.free[e].add(z)
        elif k == "or":
            for x in t[1:]: b, c = self.add(x); self.free[a].add(b); self.free[c].add(z)
        else: b, c = self.add(t[1]); self.free[a] |= {b, z}; self.free[c] |= {b, z}
        return a, z

class Lexer:
    def __init__(self, rules):
        nfa = NFA(); start = nfa.state(); ends = {}
        for prio, (name, pattern) in enumerate(rules):
            a, z = nfa.add(parse(pattern)); nfa.free[start].add(a); ends[z] = (prio, name)
        def closure(states):
            work, seen = list(states), set(states)
            while work:
                for t in nfa.free[work.pop()]:
                    if t not in seen: seen.add(t); work.append(t)
            return frozenset(seen)
        first = closure({start}); self.table, self.accept, number, work = [], [], {first: 0}, [first]
        for s in work:                                            # the list grows while we walk along it
            to = defaultdict(set)
            for q in s:
                for chars, t in nfa.moves[q]:
                    for c in chars: to[c].add(t)
            row = {}
            for c, targets in to.items():
                n = closure(targets)
                if n not in number: number[n] = len(number); work.append(n)
                row[c] = number[n]
            self.table.append(row); hit = [ends[q] for q in s if q in ends]; self.accept.append(min(hit)[1] if hit else None)
    def lex(self, text):
        i, out = 0, []
        while i < len(text):
            state, best, j = 0, None, i
            while j < len(text) and (state := self.table[state].get(text[j], -1)) >= 0:
                j += 1
                if self.accept[state]: best = (self.accept[state], j)
            if not best: raise SyntaxError(f"unexpected {text[i]!r} at {i}")
            if best[0] != "SPACE": out.append((best[0], text[i:best[1]]))
            i = best[1]
        return out

RULES = [("SPACE", r"[ \n]+"), ("COMMENT", r"//[^\n]*"), ("KEYWORD", r"while|if|let|fn"), ("NAME", r"[a-z_][a-z0-9_]*"),
         ("FLOAT", r"\d+\.\d+(e[-+]?\d+)?"), ("INT", r"\d+"), ("TEXT", r'"([^"\\]|\\.)*"'), ("OP", r"==|<=|>=|->|\.\.|[-+*/<>=(){},.]")]
lx = Lexer(RULES)
print(f"{len(lx.table)} states")
for t in lx.lex('while whiles <= 2.5e-3 { f(1..9, "a\\"b") } // done'): print(t, end=" ")
print()
rng = random.Random(1); pattern = re.compile("|".join(f"(?P<{n}>{p})" for n, p in RULES)); same = 0
for _ in range(300):                                             # compare with the re module on random texts
    text = "".join(rng.choice("ab_while19.e+-<=> \n") for _ in range(12))
    try: mine = lx.lex(text)
    except SyntaxError: mine = None
    back = "".join(t for _, t in mine) if mine is not None else None
    same += mine is None or back == re.sub(r"[ \n]+", "", text)
print("300 random texts: nothing lost in", same)
```

**`parse`** is again a recursive descent parser, for the language of patterns: "or" binds weakest, then "one after the other", then the repetitions. `x+` becomes `x x*`, `x?` becomes "x or nothing": sugar, so the rest has only five cases.

**`NFA.add`** glues pieces together with free moves. No cleverness needed: that's the beauty of Thompson's construction.

**`closure`** collects everything reachable by free moves. A state of the DFA is such a set: "the NFA could be in one of these places".

**Priority.** `while` fits KEYWORD and NAME equally well. `min(hit)` takes the rule that comes first in the list. For `whiles` the NAME is longer, and the longest match wins before priority is asked.

**What do real compilers do?** Most (gcc, clang, Go, Rust, Ember) have handwritten lexers: better error messages, easier exceptions, and just as fast. But the theory lives on in every text search, and you know now what happens inside `re`.
:::
