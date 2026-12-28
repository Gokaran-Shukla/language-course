# Build Your Own Programming Language

**Website:** https://gokaran-shukla.github.io/language-course/

An interactive course by Gokaran Shukla: everything that a programming language consists of, built from scratch. 31 modules with tutorials, 65 quizzes, 62 auto-graded exercises, 62 questions with answers, 31 projects with full solutions, and 253 problems whose solutions open line by line. Everything runs in the browser.

| Page | What it does |
|---|---|
| [Modules](https://gokaran-shukla.github.io/language-course/) | design, lexer, parser, error messages, interpreter, types and inference, bytecode, a fast machine in C, garbage collection, SSA, optimisation, x86-64, WebAssembly, JIT, linking, concurrency, tools, benchmarks, bootstrapping, threads, packages, garbage collection in WebAssembly, a language for physics |
| [Problems](https://gokaran-shukla.github.io/language-course/problems.html) | 253 problems by topic or by book, with hints, an answer check, and hidden solutions line by line |
| [Ember Studio](https://gokaran-shukla.github.io/language-course/studio.html) | write a program and look into every stage of the compiler, with a debugger that also steps backwards |
| [Bloch](https://gokaran-shukla.github.io/language-course/bloch.html) | a language for physics on top of Ember: units, complex numbers, matrices, eigenvalues, pictures, sparse matrices for 100 000 sites, models from Wannier90, spin and orbital Hall conductivities; with LAPACK if your computer has it; measured against Julia and NumPy |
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
./ember.sh run program.bloch                   run a program in Bloch, the language for physics
./ember.sh add ADDRESS[#TAG]                   get a package (any git repository); ember get fetches all of packages.txt
python3 bench/run.py --rounds=3                the benchmarks, with the languages that you have
python3 tests/fuzz.py 100 1                    random programs through all engines
```

| Folder | Contents |
|---|---|
| `ember/` | the compiler (Python), the runtime and the fast virtual machine (C), the library (Ember) |
| `ember/bloch/` | the additions that make Bloch out of Ember |
| `bench/hall/` | how the Hall conductivities were checked against Wannier90 |
| `bench/` | eight programs in eight languages, seven physics problems in four, and the measured results |
| `tests/` | the language in examples, and the fuzzer |
| `content/`, `assets/`, `tools/` | the course; `python3 tools/build.py` makes the website in `docs/` |

**What Ember is not:** a production language. It has no classes, no central place for packages and no debugger for native code; tasks take turns in every version except the native ones; integers are always 64 bits. It is meant for learning, and as a start for a language of your own.

Code: MIT. Text: CC BY 4.0. The platinum model in `assets/samples/Pt_tb.dat` was made with Wannier90 from the DFT data of its public test suite (https://github.com/wannier-developers/wannier90).
