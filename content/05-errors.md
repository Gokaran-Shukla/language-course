---
title: "Error Messages That Help"
part: Part II · The Front End
focus: ★ Core
time: 4 h
summary: Programmers see error messages more often than anything else your language says. A good one tells what's wrong, where, and what to do. Places, underlines, suggestions for misspelled names, going on after the first mistake without a flood of false alarms, warnings, and stack traces while the program runs. Project - a message printer in the quality of Rust's.
---

## 5.1 The three questions

A message must answer: **What** is wrong? **Where**? **What can I do?** Compare:

```text
syntax error near '}'
```

```text
error: 'cout' is unknown
 --> shop.em:7:11
7 |     print(cout)
  |           ^^^^
hint: did you mean 'count'?
```

The second needs no more knowledge in the compiler than the first: only care. Break this program on purpose, in different places, and read the messages:

```ember error
fn average(xs: [float]) -> float { sum(xs) / len(xs) }
print(average([1.0, 2.0]))
```

## 5.2 Rules for the text

- **Speak the language of the user**, not of the compiler. Not "unexpected token RBRACE" but "this `(` is never closed". Not "unification failed" but "expected float, found int".
- **Say what you found and what you expected.** Both.
- **Show the source line** with the exact place underlined.
- **No blame, no jokes, no exclamation marks.** Somebody may read it at three in the morning.
- **One mistake, one message.** If a name is unknown, then its type is unknown too: don't report that as well.
- **A hint only when it's probably right.** A wrong hint costs more time than none.

:::quiz single
A closing brace is missing somewhere in a function of 80 lines. The parser notices it at the end of the file. Which place should the message point to?
- [ ] The end of the file, because the parser is there
- [x] The opening brace that was never closed, and mention the end of the file at most
- [ ] The first line of the program
- [ ] The middle of the function
> The end of the file is where the *parser* got stuck, not where the mistake is. Better still: compare the indentation and guess the missing place, as some compilers do.
:::

## 5.3 "Did you mean …?"

How similar are two words? The **edit distance** (Levenshtein, 1965) counts the least number of steps (insert, delete, replace a letter) that turn one into the other: `cout → count` needs one step.

It's calculated with a table: `d[i][j]` is the distance between the first i letters of one word and the first j of the other. Each cell follows from its three neighbours.

:::exercise The spelling helper
Write `distance(a, b)` and `suggest(name, known)`: the most similar known word, if its distance is at most a third of the length of `name` (but at least 1 is always allowed); otherwise `None`. Capital letters don't count as a difference.

```python starter
def distance(a, b):
    return sum(x != y for x, y in zip(a, b)) + abs(len(a) - len(b))

def suggest(name, known):
    return min(known, key=lambda k: distance(name, k))
```

```python solution
def distance(a, b):
    row = list(range(len(b) + 1))                         # distance from the empty word to every beginning of b
    for i, x in enumerate(a, 1):
        diagonal, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            diagonal, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, diagonal + (x != y))
    return row[-1]

def suggest(name, known):
    d = lambda k: distance(name.lower(), k.lower())
    best = min(known, key=d, default=None)
    return best if best is not None and d(best) <= max(1, len(name) // 3) else None
```

```python tests
check(distance("kitten", "sitting") == 3, "the classic example")
check(distance("cout", "count") == 1, "one letter is missing")
check(distance("", "abc") == 3, "from nothing")
check(suggest("pritn", ["print", "point", "push"]) is None or suggest("pritn", ["print", "point"]) == "print", "two swapped letters are two steps")
check(suggest("lenght", ["length", "len"]) == "length", "a common mistake")
check(suggest("Count", ["count"]) == "count", "only the case is different")
check(suggest("xyz", ["print", "push"]) is None, "better no hint than a silly one")
```

**Line by line.** The table is processed row by row, so one row in memory is enough; `diagonal` remembers the value at the upper left. The three candidates: delete a letter, insert one, or replace (free if they're equal). The starter compares place by place: a single missing letter shifts the rest, and `cout`/`count` would have the distance 2.
:::

## 5.4 Going on after an error

A compiler that stops at the first mistake is a slow teacher. After an error the parser must find firm ground again. The method with the honest name **panic mode**: throw away words until one comes that surely begins something new (`fn`, `struct`, the end of a line at the top level), and go on there.

The danger: after a wrong recovery come a dozen false messages. So:

- Resume only at really safe places.
- Suppress further messages within a few words after an error.
- Give broken pieces of the tree a special type "error" that fits everything and causes no further messages.

:::exercise Collect several errors
A mini-parser reads statements `NAME = NUMBER ;` from a list of words. Write `parse_all(words)`: returns `(assignments, errors)`: a dictionary of the correct ones, and a list of `(index, message)`. After an error skip to the word *behind* the next `;`. Messages: `"expected a name"`, `"expected ="`, `"expected a number"`, `"expected ;"`. If `;` is missing but the next word begins a new line of the form `NAME =`, don't skip it: report and go on there.

```python starter
def parse_all(words):
    out = {}
    for i in range(0, len(words) - 3, 4):
        out[words[i]] = int(words[i + 2])
    return out, []
```

```python solution
def parse_all(words):
    out, errors, i = {}, [], 0
    w = lambda k: words[k] if k < len(words) else ""
    while i < len(words):
        for k, (ok, msg) in enumerate(((str.isalpha, "expected a name"), ("=".__eq__, "expected ="), (str.isdigit, "expected a number"), (";".__eq__, "expected ;"))):
            if not ok(w(i + k)): break
        else: out[w(i)] = int(w(i + 2)); i += 4; continue
        errors.append((i + k, msg))
        if k == 3:                                        # everything was there except the semicolon
            out[w(i)] = int(w(i + 2)); i += 3
            if w(i).isalpha() and w(i + 1) == "=": continue
        while i < len(words) and words[i] != ";": i += 1
        i += 1
    return out, errors
```

```python tests
check(parse_all("a = 1 ; b = 2 ;".split()) == ({"a": 1, "b": 2}, []), "no errors")
check(parse_all("a = ; b = 2 ;".split()) == ({"b": 2}, [(2, "expected a number")]), "go on after the first")
check(parse_all("a = 1 b = 2 ;".split()) == ({"a": 1, "b": 2}, [(3, "expected ;")]), "a forgotten semicolon causes only one message")
o, e = parse_all("a 1 ; = 3 ; c = x ; d = 4 ;".split())
check(o == {"d": 4} and [m for _, m in e] == ["expected =", "expected a name", "expected a number"], "three mistakes, three messages")
check(parse_all("a = 1".split()) == ({"a": 1}, [(3, "expected ;")]), "the end of the text")
```

**Line by line.** The table of tests describes the statement; `enumerate` says at which place it failed. The forgotten semicolon gets special treatment, because it's the most frequent mistake: what's there is used, and only if a new statement obviously begins does the parser stay where it is. Such special cases are what makes a compiler pleasant.
:::

## 5.5 Warnings

Some programs are allowed but suspicious: a variable that's never used, code after a `return`, an arm of a `match` that can never fit. A **warning** doesn't stop. Rules: few false alarms (otherwise nobody reads them), always a way to say "on purpose" (in Ember an underscore: `_unused`), and never change what's a warning lightly.

## 5.6 Errors while running

A `panic` needs the same three answers. The place must survive the translation: in Ember every instruction that can fail carries its line number, down to the machine code. A **stack trace** also shows who called whom. And the message should contain the *values*: not "index out of bounds", but

```ember error
let xs = [1, 2, 3]
for i in 0..4 { print(xs[i]) }
```

:::quiz multi
Which measures reduce false follow-up messages?
- [x] A type "error" that fits everything
- [x] Continuing only at safe words like `fn`
- [ ] Printing all messages twice
- [x] Entering a misspelled variable once as known, after the first message
> Then the second and third use of the same misspelled name stay silent.
:::

## Challenge questions

1. **Error messages as documentation.** Rust has a number for every error (E0382) and a page for each. Elm wrote its messages as small conversations. What do you gain, and what does it cost?

:::answer Answer
A number can be searched in the web, in every language, and stays the same when the text improves; the page has room for examples. The cost: several hundred pages that must be maintained, and tests that check the examples. Elm's conversational style helps beginners greatly, but experts who see the same error for the hundredth time want one line. A compromise that's become common: a short first line, the place, one hint, and the long explanation on request (`--explain`). In an editor the first line is all that's seen: it must stand by itself.
:::

2. **Whose fault?** `fn f(x: int) -> str { x }` and, in another file, `f("a")`. Two type errors. Where should each be reported, and why does the annotation of functions help?

:::answer Answer
The first inside f: the body doesn't keep the promise "str". The second at the call: the argument isn't an int. The signature is a *contract*, and it decides who has broken it. Without written types an inferring compiler would find a contradiction somewhere between definition and use and report an arbitrary place, often far away from the mistake. That's the main reason why Ember (like Rust and modern Haskell style) demands types at functions although it could often infer them: not for the compiler, but for the messages.
:::

## Plan your project: a printer for messages

Input: the source text and a list of diagnostics with several marked places. Output: a picture as in Rust, with colours if wanted.

**What to build.** (1) A class for a message: level, text, main place, further places with short labels, hint. (2) The layout: line numbers, several marks in one line, a gap between distant lines (`...`). (3) Tabs and wide characters (Chinese signs take two columns). (4) A summary at the end.

**Milestones.** Two marks in one line are both labelled without overlapping; a message over two distant lines works; the underline fits under Chinese text.

:::answer Full solution with line-by-line explanation
```python
import unicodedata

def width(s):                                              # columns on the screen, not characters
    return sum(4 if c == "\t" else 0 if unicodedata.combining(c) else 2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)

class Message:
    def __init__(self, level, text, line, col, length=1, label="", hint=""):
        self.level, self.text, self.hint = level, text, hint
        self.marks = [(line, col, length, label, True)]
    def also(self, line, col, length, label): self.marks.append((line, col, length, label, False)); return self

def render(src, name, m, color=False):
    paint = lambda s, c: f"\033[{c}m{s}\033[0m" if color else s
    lines = src.split("\n"); used = sorted({l for l, *_ in m.marks}); g = len(str(used[-1])); red = 31 if m.level == "error" else 33
    out = [paint(m.level, red) + ": " + m.text, " " * g + f"--> {name}:{m.marks[0][0]}:{m.marks[0][1]}", " " * (g + 1) + "|"]
    for k, n in enumerate(used):
        if k and n - used[k - 1] == 2: out.append(f"{n - 1:{g}} | {lines[n - 2]}".replace("\t", "    "))
        elif k and n - used[k - 1] > 2: out.append("...")
        text = lines[n - 1]; out.append(f"{n:{g}} | " + text.replace("\t", "    "))
        here = sorted((x for x in m.marks if x[0] == n), key=lambda x: x[1])
        at = [width(text[:c - 1]) for _, c, *_ in here]
        row = ""                                           # all underlines in one row; the last label fits right behind it
        for (_, c, length, label, main), p in zip(here, at):
            row += " " * (p - width(row)) + ("^" if main else "-") * max(1, width(text[c - 1:c - 1 + length]))
        out.append(" " * (g + 1) + "| " + row + (" " + here[-1][3] if here[-1][3] else ""))
        for i in range(len(here) - 2, -1, -1):             # the others hang below, from right to left
            if not here[i][3]: continue
            bars = ""
            for p in at[:i + 1]: bars += " " * (p - len(bars)) + "|"
            out.append(" " * (g + 1) + "| " + bars)
            bars = ""
            for p in at[:i]: bars += " " * (p - len(bars)) + "|"
            out.append(" " * (g + 1) + "| " + bars + " " * (at[i] - len(bars)) + here[i][3])
    if m.hint: out += [" " * (g + 1) + "|", " " * (g + 1) + "= hint: " + m.hint]
    return "\n".join(out)

src = '''fn area(w: float, h: float) -> float {
\tw * h
}

let 幅 = "3"
print(area(幅, 2.0) + 1)
let total = 3
total = total + 1
'''
messages = [
    Message("error", "the first argument of area must be float", 6, 12, 1, "this is a str", "float(\"3\") turns a text into a number").also(5, 9, 3, "it gets its value here").also(1, 9, 8, "area wants a float"),
    Message("error", "'+' needs two values of the same type", 6, 21, 1, "").also(6, 7, 12, "float").also(6, 23, 1, "int"),
    Message("error", "'total' can't be changed", 8, 1, 5, "second assignment", "write 'var total' in line 7").also(7, 5, 5, "declared with let"),
    Message("warning", "the result of area is never used", 2, 2, 5),
]
for m in messages: print(render(src, "shop.em", m)); print()
n = sum(m.level == "error" for m in messages)
print(f"{n} errors, {len(messages) - n} warning")
```

**`width`** is the difference between a toy and a tool: a Chinese sign fills two columns, a combining accent none, a tab four. Counting characters would shift every underline.

**The marks.** The main place gets `^`, further places `-`. All underlines of a line share one row; the label of the last one fits behind it. The others hang below on little lines `|`, from right to left: so they never cross.

**Distant lines** are joined by `...`; if only a single line lies between, it's shown, since the dots would need the same space.

**Several places** make the real difference: "this is a str", "it gets its value here", "area wants a float" tell the whole story of the mistake, and the reader needn't search. In Ember's checker each type knows where it came from only roughly; a good extension for your language.
:::
