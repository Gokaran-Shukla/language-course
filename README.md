# Build Your Own Programming Language

**Website:** https://gokaran-shukla.github.io/language-course/

An interactive course by Gokaran Shukla: everything that a programming language consists of, built from scratch. 25 modules with tutorials, 50 quizzes, 50 auto-graded exercises, 50 questions with answers and 25 projects with full solutions explained line by line. Everything runs in the browser.

| Page | What it does |
|---|---|
| [Modules](https://gokaran-shukla.github.io/language-course/) | design, lexer, parser, error messages, interpreter, types and inference, bytecode, a fast machine in C, garbage collection, SSA, optimisation, x86-64, WebAssembly, JIT, linking, concurrency, tools, benchmarks, bootstrapping |
| [Ember Studio](https://gokaran-shukla.github.io/language-course/studio.html) | write a program and look into every stage of the compiler, with a debugger that also steps backwards |
| [Language Designer](https://gokaran-shukla.github.io/language-course/designer.html) | give the language your own words in any script, and download it as a complete compiler in one file |
| [Benchmarks](https://gokaran-shukla.github.io/language-course/benchmarks.html) | Ember against C, Rust, Go, Java, JavaScript, Julia and Python, with sources |

## Ember, the language of the course

```
enum Shape { Circle(float), Rect(float, float) }

fn area(s: Shape) -> float {
    match s { Circle(r) => 3.14159 * r * r, Rect(w, h) => w * h }
}

let shapes = [Circle(1.0), Rect(2.0, 3.5)]
for s in shapes { print("{s} has the area {area(s)}") }
print(shapes.map(area).sum())
```

You need Python 3.10 or later; for native programs also gcc or clang (the own x86-64 back end works on Linux).

```
./ember.sh run program.em                      run (native if there is a C compiler)
./ember.sh build program.em -o program         make a program (--backend=c, x86 or wasm)
./ember.sh test | fmt | check | doc | profile | repl | lsp
python3 bench/run.py --rounds=3                the benchmarks, with the languages that you have
python3 tests/fuzz.py 100 1                    random programs through all engines
```

| Folder | Contents |
|---|---|
| `ember/` | the compiler (Python), the runtime and the fast virtual machine (C), the library (Ember) |
| `bench/` | eight programs in eight languages, and the measured results |
| `tests/` | the language in examples, and the fuzzer |
| `content/`, `assets/`, `tools/` | the course; `python3 tools/build.py` makes the website in `docs/` |

**What Ember is not:** a production language. It has no threads, no classes and no packages; the WebAssembly version never frees memory; integers are always 64 bits. It is meant for learning, and as a start for a language of your own.

Code: MIT. Text: CC BY 4.0.
