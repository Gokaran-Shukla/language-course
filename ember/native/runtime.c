/* The runtime of Ember. MIT License.

   Garbage collection: mark, without a sweep. Memory is one large reserved region, cut into blocks of 64 KB. A block holds cells of one size,
   and one mark byte per cell lies in a table outside. After marking, "not marked" means "free": the allocator simply walks along the marks.
   The collector is conservative: every word on the stack that looks like the address of a cell keeps this cell alive, so the compiler doesn't
   have to tell where its pointers are. */
#define _GNU_SOURCE
#include "runtime.h"
#include <dlfcn.h>
#include <math.h>
#include <pthread.h>
#include <sched.h>
#include <setjmp.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

#define BLOCK 65536
#define MAXBLOCKS (1 << 19)                       /* 32 GB of address space; only touched pages cost memory */
#define SMALL 16384
#define NCLASS 53                                 /* 16, 32 ... 512 in steps of 16, then four steps per doubling */
#define CELLS (BLOCK / 16)

typedef struct { int32_t size, leaf, next, span; } Block;                /* size 0: free, -1: start of a large object, -2: its continuation */
typedef struct { int32_t first, last, now; } Class;                     /* all blocks of one size; now: the next one to be handed out */
typedef struct { int32_t now, cursor; } Cache;                          /* the block that a thread is just filling */

static char *base; static uint8_t *marks; static Block *blocks; static int32_t nblocks = 0, freelist = -1;
static Class classes[2][NCLASS]; static int32_t csize[NCLASS];
static inline int class_of(i64 n) { if (n <= 512) return n <= 16 ? 0 : (int)((n - 1) >> 4); int e = 63 - __builtin_clzll(n - 1); return 32 + (e - 9) * 4 + (int)(((n - 1) >> (e - 2)) & 3); }
typedef struct Thread {                                                  /* what the collector must know about a thread */
  Cache cache[2][NCLASS]; volatile sig_atomic_t busy, pending; int running, done; char *base, *sp; i64 work; pthread_t id; pthread_cond_t finished; int joined; struct Thread *next;
} Thread;
static Thread first_thread, *threads = &first_thread; static __thread Thread *me; static int alive = 1, asleep = 0;
static pthread_mutex_t heap = PTHREAD_MUTEX_INITIALIZER, world = PTHREAD_MUTEX_INITIALIZER;
static i64 *globals, nglobals, **vm_from, **vm_to; 
static i64 since = 0, limit_ = 64 << 20, floor_ = 64 << 20, live = 0;
i64 em_collections = 0, em_allocated = 0;
static void collect(void);

static void die(const char *m) { fflush(stdout); fprintf(stderr, "ember: %s\n", m); _exit(2); }

static void park_signal(int sig);
static void overflow(int sig) { (void)sig; fflush(stdout); static const char m[] = "panic: too many nested calls\n"; if (write(2, m, sizeof m - 1)) {} _exit(1); }

void em_init(void *sb, i64 *g, i64 n) {
  me = &first_thread; me->base = sb; me->running = 1; me->id = pthread_self(); globals = g; nglobals = n;
  int fl = MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE;
  char *p = mmap(0, (size_t)BLOCK * (MAXBLOCKS + 1), PROT_READ | PROT_WRITE, fl, -1, 0);
  marks = mmap(0, (size_t)CELLS * MAXBLOCKS, PROT_READ | PROT_WRITE, fl, -1, 0); blocks = mmap(0, sizeof(Block) * MAXBLOCKS, PROT_READ | PROT_WRITE, fl, -1, 0);
  if (p == MAP_FAILED || marks == MAP_FAILED || blocks == MAP_FAILED) die("no memory");
  for (int c = 0; c < 32; c++) csize[c] = 16 * (c + 1);
  for (int c = 32; c < NCLASS; c++) csize[c] = (1 << (9 + (c - 32) / 4)) / 4 * (5 + (c - 32) % 4);
  base = (char *)(((uintptr_t)p + BLOCK - 1) & ~(uintptr_t)(BLOCK - 1));
  for (int l = 0; l < 2; l++) for (int c = 0; c < NCLASS; c++) classes[l][c] = (Class){-1, -1, -1}, me->cache[l][c] = (Cache){-1, 0};
  static char alt[65536]; stack_t st = {.ss_sp = alt, .ss_size = sizeof alt}; sigaltstack(&st, 0);              /* endless recursion: say so instead of crashing */
  struct sigaction sa = {.sa_handler = overflow, .sa_flags = SA_ONSTACK}; sigaction(SIGSEGV, &sa, 0);
  struct sigaction sp = {.sa_handler = park_signal, .sa_flags = SA_RESTART}; sigaction(SIGUSR1, &sp, 0);
  char *kb = getenv("EMBER_GC_KB"); if (kb) limit_ = floor_ = atoll(kb) << 10;                    /* collect often: finds mistakes */
  static char buf[1 << 16]; setvbuf(stdout, buf, _IOFBF, sizeof buf);
}
void em_roots(i64 **a, i64 **b) { vm_from = a; vm_to = b; }

static int32_t get_blocks(int32_t n) {
  if (n == 1 && freelist >= 0) { int32_t b = freelist; freelist = blocks[b].next; return b; }
  if (n > 1) for (int32_t i = 0, run = 0; i < nblocks; i++) {              /* a run of free blocks for a large object */
    run = blocks[i].size == 0 ? run + 1 : 0;
    if (run == n) { int32_t b = i - n + 1, *p = &freelist; while (*p >= 0) { if (*p >= b && *p <= i) *p = blocks[*p].next; else p = &blocks[*p].next; } return b; }
  }
  if (nblocks + n > MAXBLOCKS) die("out of memory");
  nblocks += n; return nblocks - n;
}

static void *large(i64 bytes, int leaf) {                                 /* the caller holds the lock */
  int32_t n = (int32_t)((bytes + BLOCK - 1) / BLOCK), b = get_blocks(n); blocks[b] = (Block){-1, leaf, -1, n};
  for (int32_t i = 1; i < n; i++) blocks[b + i] = (Block){-2, leaf, b, 0};
  marks[(i64)b * CELLS] = 1; void *p = base + (i64)b * BLOCK;
  if (bytes > 1 << 20) madvise(p, (size_t)n * BLOCK, MADV_DONTNEED); else memset(p, 0, bytes);
  return p;
}

/* Threads and the collector. Every thread fills a block of its own, so the usual allocation needs no lock. To collect, all others must stand still:
   they get a signal. If it arrives in the middle of an allocation (busy), the thread finishes that first and parks afterwards. */
static volatile int stopping = 0, parked = 0;
__attribute__((noinline)) static void park(void) {
  jmp_buf regs; __builtin_unwind_init(); setjmp(regs); me->sp = (char *)((uintptr_t)&regs & ~(uintptr_t)7); __atomic_add_fetch(&parked, 1, __ATOMIC_SEQ_CST);
  for (int n = 0; __atomic_load_n(&stopping, __ATOMIC_ACQUIRE); n++) if (n > 200) { struct timespec t = {0, 20000}; nanosleep(&t, 0); } else sched_yield();
  __atomic_sub_fetch(&parked, 1, __ATOMIC_SEQ_CST);
}
static void park_signal(int sig) { (void)sig; if (!me || !me->running) return; if (me->busy) me->pending = 1; else park(); }
static inline void leave(void) { __atomic_signal_fence(__ATOMIC_SEQ_CST); me->busy = 0; __atomic_signal_fence(__ATOMIC_SEQ_CST); if (__builtin_expect(me->pending, 0)) { me->pending = 0; park(); } }
static inline void enter(void) { me->busy = 1; __atomic_signal_fence(__ATOMIC_SEQ_CST); }

static int32_t next_block(int leaf, int c) {                               /* a block with free cells for this thread; collects if it's time */
  if (since > limit_) collect();
  Class *k = &classes[leaf][c]; int size = csize[c], n = BLOCK / size;
  while (k->now >= 0) {
    int32_t b = k->now; k->now = blocks[b].next; uint8_t *m = marks + (i64)b * CELLS; int f = 0; for (int i = 0; i < n; i++) f += !m[i];
    if (f) { since += (i64)f * size; em_allocated += (i64)f * size; return b; }
  }
  int32_t b = get_blocks(1); blocks[b] = (Block){size, leaf, -1, 1}; memset(marks + (i64)b * CELLS, 0, n);
  if (k->last >= 0) blocks[k->last].next = b; else k->first = b;
  k->last = b; since += BLOCK; em_allocated += BLOCK; return b;
}

void *em_alloc(i64 bytes, int leaf) {
  if (bytes > SMALL) { pthread_mutex_lock(&heap); enter(); if ((since += bytes) > limit_) collect(); em_allocated += bytes; void *p = large(bytes, leaf); pthread_mutex_unlock(&heap); leave(); return p; }
  int c = class_of(bytes), size = csize[c], n = BLOCK / size;
  for (enter();;) {
    Cache *k = &me->cache[leaf][c];
    if (k->now >= 0) {
      uint8_t *m = marks + (i64)k->now * CELLS; int i = k->cursor;
      while (i < n && m[i]) i++;
      if (i < n) { k->cursor = i + 1; i64 *p = (i64 *)(base + (i64)k->now * BLOCK + (i64)i * size); for (int j = 0; j < size / 8; j += 2) p[j] = p[j + 1] = 0; leave(); return p; }
      k->now = -1;
    }
    leave(); pthread_mutex_lock(&heap); enter(); int32_t b = next_block(leaf, c); k->now = b; k->cursor = 0; pthread_mutex_unlock(&heap);
  }
}

/* ---------------------------------------------------------------- the collector */
static uintptr_t *grey; static i64 ngrey = 0, cgrey = 0;
static inline void look(uintptr_t w) {
  uintptr_t off = w - (uintptr_t)base; if (off >= (uintptr_t)nblocks * BLOCK) return;
  int32_t b = (int32_t)(off / BLOCK); Block *k = &blocks[b]; if (k->size == 0) return;
  if (k->size == -2) { b = k->next; k = &blocks[b]; }
  int32_t cell = k->size > 0 ? (int32_t)((off & (BLOCK - 1)) / k->size) : 0; if (k->size > 0 && cell >= BLOCK / k->size) return;
  uint8_t *m = marks + (i64)b * CELLS + cell; if (*m) return;
  *m = 1; i64 n = k->size > 0 ? k->size : (i64)k->span * BLOCK; live += n; if (k->leaf) return;
  if (ngrey == cgrey) { cgrey = cgrey ? 2 * cgrey : 4096; uintptr_t *n = mmap(0, cgrey * sizeof *grey, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0); if (n == MAP_FAILED) die("no memory");      /* no malloc here: a stopped thread may hold its lock */
    if (grey) { memcpy(n, grey, ngrey * sizeof *grey); munmap(grey, cgrey / 2 * sizeof *grey); } grey = n; }
  grey[ngrey++] = (uintptr_t)base + (uintptr_t)b * BLOCK + (uintptr_t)cell * (k->size > 0 ? k->size : 0);
}
static void drain(void) {
  while (ngrey) { uintptr_t p = grey[--ngrey]; Block *k = &blocks[(p - (uintptr_t)base) / BLOCK]; i64 n = (k->size > 0 ? k->size : (i64)k->span * BLOCK) / 8; for (i64 i = 0; i < n; i++) look(((uintptr_t *)p)[i]); }
}
__attribute__((noinline)) static void scan_stack(void) { jmp_buf regs; __builtin_unwind_init(); setjmp(regs); char *p = (char *)((uintptr_t)&regs & ~(uintptr_t)7); for (; p < me->base; p += 8) look(*(uintptr_t *)p); }

static void collect(void) {                                                /* the caller holds the lock of the heap */
  int others = 0; __atomic_store_n(&stopping, 1, __ATOMIC_SEQ_CST);
  for (Thread *t = threads; t; t = t->next) if (t != me && t->running) others++, pthread_kill(t->id, SIGUSR1);
  while (__atomic_load_n(&parked, __ATOMIC_SEQ_CST) < others) sched_yield();
  em_collections++; live = 0;
  for (int32_t b = 0; b < nblocks; b++) if (blocks[b].size > 0) memset(marks + (i64)b * CELLS, 0, BLOCK / blocks[b].size); else marks[(i64)b * CELLS] = 0;
  for (i64 i = 0; i < nglobals; i++) look(globals[i]);
  if (vm_from) for (i64 *p = *vm_from; p < *vm_to; p++) look(*p);
  for (Thread *t = threads; t; t = t->next) { look(t->work); if (t != me && t->running) for (char *p = t->sp; p < t->base; p += 8) look(*(uintptr_t *)p); }
  scan_stack(); drain();
  for (int l = 0; l < 2; l++) for (int c = 0; c < NCLASS; c++) { classes[l][c] = (Class){-1, -1, -1}; for (Thread *t = threads; t; t = t->next) t->cache[l][c].now = -1; }
  freelist = -1;
  for (int32_t b = nblocks - 1; b >= 0; b--) {                              /* empty blocks go back, the others are chained again */
    Block *k = &blocks[b]; int used = 0;
    if (k->size == -2) { if (blocks[k->next].size == -1 && marks[(i64)k->next * CELLS]) continue; }
    else if (k->size == -1) used = marks[(i64)b * CELLS];
    else if (k->size > 0) used = memchr(marks + (i64)b * CELLS, 1, BLOCK / k->size) != 0;
    if (!used) { k->size = 0; k->next = freelist; freelist = b; continue; }
    if (k->size > 0) { Class *c = &classes[k->leaf][class_of(k->size)]; k->next = c->first; c->first = c->now = b; if (c->last < 0) c->last = b; }
  }
  since = 0; limit_ = live > floor_ ? live : floor_;
  __atomic_store_n(&stopping, 0, __ATOMIC_SEQ_CST); while (__atomic_load_n(&parked, __ATOMIC_SEQ_CST)) sched_yield();
}

/* ---------------------------------------------------------------- texts */
#define S(x) ((Str *)(x))
#define L(x) ((List *)(x))
static Str *str_new(i64 n) { Str *s = em_alloc(sizeof(Str) + n + 1, 1); s->len = n; s->s[n] = 0; return s; }
i64 em_lit(const char *c, i64 n) { Str *s = str_new(n); memcpy(s->s, c, n); return (i64)s; }
i64 em_concat(i64 a, i64 b) { if (!S(a)->len) return b; if (!S(b)->len) return a; Str *s = str_new(S(a)->len + S(b)->len); memcpy(s->s, S(a)->s, S(a)->len); memcpy(s->s + S(a)->len, S(b)->s, S(b)->len); return (i64)s; }
i64 em_streq(i64 a, i64 b) { return a == b || (S(a)->len == S(b)->len && !memcmp(S(a)->s, S(b)->s, S(a)->len)); }
i64 em_strcmp(i64 a, i64 b) { i64 n = S(a)->len < S(b)->len ? S(a)->len : S(b)->len; int c = memcmp(S(a)->s, S(b)->s, n); return c ? (c > 0) - (c < 0) : (S(a)->len > S(b)->len) - (S(a)->len < S(b)->len); }
i64 em_str_i(i64 a) { char b[24]; int n = 24; uint64_t u = a < 0 ? 0 - (uint64_t)a : (uint64_t)a; do b[--n] = '0' + u % 10; while (u /= 10); if (a < 0) b[--n] = '-'; return em_lit(b + n, 24 - n); }
i64 em_str_f(double x) {                                                     /* the shortest text that reads back as the same number */
  char b[40], o[48]; int n = 0; if (isnan(x)) return em_lit("nan", 3); if (isinf(x)) return x > 0 ? em_lit("inf", 3) : em_lit("-inf", 4);
  for (int p = 0; p < 17; p++) { snprintf(b, sizeof b, "%.*e", p, x); if (strtod(b, 0) == x) break; }
  char *c = b; if (*c == '-') { o[n++] = '-'; c++; }
  char d[24] = ""; int nd = 0; for (; *c && *c != 'e'; c++) if (*c != '.') d[nd++] = *c;
  int e = atoi(c + 1);
  if (e < -4 || e >= 16) { o[n++] = d[0]; if (nd > 1) { o[n++] = '.'; for (int i = 1; i < nd; i++) o[n++] = d[i]; } n += sprintf(o + n, "e%c%02d", e < 0 ? '-' : '+', abs(e)); }
  else if (e < 0) { o[n++] = '0'; o[n++] = '.'; for (int i = -1; i > e; i--) o[n++] = '0'; for (int i = 0; i < nd; i++) o[n++] = d[i]; }
  else { for (int i = 0; i <= e; i++) o[n++] = i < nd ? d[i] : '0'; o[n++] = '.'; if (nd <= e + 1) o[n++] = '0'; else for (int i = e + 1; i < nd; i++) o[n++] = d[i]; }
  return em_lit(o, n);
}
i64 em_str_b(i64 a) { return a ? em_lit("true", 4) : em_lit("false", 5); }
i64 em_quote(i64 a) {
  Str *s = S(a); i64 n = 2; for (i64 i = 0; i < s->len; i++) n += 1 + (strchr("\\\"\n\t", s->s[i]) && s->s[i]);
  Str *r = str_new(n); char *o = r->s; *o++ = '"';
  for (i64 i = 0; i < s->len; i++) { char c = s->s[i]; if (c == '\\' || c == '"') *o++ = '\\', *o++ = c; else if (c == '\n') *o++ = '\\', *o++ = 'n'; else if (c == '\t') *o++ = '\\', *o++ = 't'; else *o++ = c; }
  *o = '"'; return (i64)r;
}
__attribute__((weak)) const char em_files[] = "";                          /* the names of the modules, one in each line; the program brings its own */
static void where(i64 line) {
  fprintf(stderr, "panic in line %lld", (long long)(line & 0xFFFFF)); i64 k = line >> 20; if (k <= 0) return; const char *p = em_files; while (--k && *p) { while (*p && *p != '\n') p++; if (*p) p++; }
  if (*p) fprintf(stderr, " of %.*s", (int)strcspn(p, "\n"), p); else fprintf(stderr, " of a module");
}
static void panicf(i64 line, const char *f, ...) { va_list v; __builtin_va_start(v, f); fflush(stdout); where(line); fputs(": ", stderr); vfprintf(stderr, f, v); fputc('\n', stderr); em_exit(1); }
i64 em_slen(i64 s) { return S(s)->len; }
i64 em_byte(i64 s, i64 i, i64 line) { if ((uint64_t)i >= (uint64_t)S(s)->len) panicf(line, "index %lld is outside of a text with length %lld", i, S(s)->len); return (uint8_t)S(s)->s[i]; }
i64 em_stridx(i64 s, i64 i, i64 line) { em_byte(s, i, line); return em_lit(S(s)->s + i, 1); }
i64 em_slice(i64 s, i64 a, i64 b, i64 line) { if (a < 0 || b < a || b > S(s)->len) panicf(line, "slice %lld..%lld of a text with length %lld", a, b, S(s)->len); Str *r = str_new(b - a); memcpy(r->s, S(s)->s + a, b - a); return (i64)r; }
i64 em_chr(i64 n) {
  char b[4]; if (n < 0 || n > 0x10FFFF || (n >= 0xD800 && n < 0xE000)) n = 0xFFFD;
  if (n < 0x80) { b[0] = n; return em_lit(b, 1); } if (n < 0x800) { b[0] = 0xC0 | n >> 6; b[1] = 0x80 | (n & 63); return em_lit(b, 2); }
  if (n < 0x10000) { b[0] = 0xE0 | n >> 12; b[1] = 0x80 | (n >> 6 & 63); b[2] = 0x80 | (n & 63); return em_lit(b, 3); }
  b[0] = 0xF0 | n >> 18; b[1] = 0x80 | (n >> 12 & 63); b[2] = 0x80 | (n >> 6 & 63); b[3] = 0x80 | (n & 63); return em_lit(b, 4);
}
i64 em_chars(i64 s) { i64 l = em_list_new(0); for (i64 i = 0; i < S(s)->len;) { i64 j = i + 1; while (j < S(s)->len && ((uint8_t)S(s)->s[j] & 0xC0) == 0x80) j++; em_push(l, em_lit(S(s)->s + i, j - i)); i = j; } return l; }

/* ---------------------------------------------------------------- lists and records */
i64 em_new(i64 n) { return (i64)em_alloc(n * 8, 0); }
i64 em_list_new(i64 n) { List *l = em_alloc(sizeof(List), 0); if (n) { l->at = em_alloc(n * 8, 0); l->cap = n; } l->len = n; return (i64)l; }
void em_push(i64 x, i64 v) { List *l = L(x); if (l->len == l->cap) { i64 c = l->cap ? 2 * l->cap : 4; i64 *a = em_alloc(c * 8, 0); if (l->len) memcpy(a, l->at, l->len * 8); l->at = a; l->cap = c; } l->at[l->len++] = v; }
i64 em_pop(i64 x, i64 line) { List *l = L(x); if (!l->len) panicf(line, "pop from an empty list"); i64 v = l->at[--l->len]; l->at[l->len] = 0; return v; }
i64 em_fill(i64 v, i64 n) { i64 x = em_list_new(n < 0 ? 0 : n); if (v) for (i64 i = 0; i < n; i++) L(x)->at[i] = v; return x; }

/* ---------------------------------------------------------------- maps: entries in the order of insertion, and a table of positions with open addressing */
#define M(x) ((Map *)(x))
static uint64_t hash(Map *m, i64 k) { uint64_t h; if (m->text) { h = 14695981039346656037ull; for (i64 i = 0; i < S(k)->len; i++) h = (h ^ (uint8_t)S(k)->s[i]) * 1099511628211ull; } else h = (uint64_t)k; h ^= h >> 32; h *= 0x9E3779B97F4A7C15ull; return h ^ h >> 29; }
static i64 find(Map *m, i64 k, i64 *place) {
  for (uint64_t i = hash(m, k) & (m->cap * 2 - 1);; i = (i + 1) & (m->cap * 2 - 1)) { int32_t e = m->index[i]; if (!e) { if (place) *place = i; return -1; } i64 *q = m->entry + 3 * (e - 1); if (q[2] && (m->text ? em_streq(q[0], k) : q[0] == k)) return e - 1; }
}
static void rebuild(Map *m) {
  i64 c = 4; while (c < m->len * 2 + 2) c *= 2; i64 *old = m->entry, n = m->used; i64 *e = em_alloc(c * 24, 0); int32_t *ix = em_alloc(c * 8, 1); m->entry = e; m->index = ix; m->cap = c; m->used = 0;
  for (i64 i = 0; i < n; i++) if (old[3 * i + 2]) { i64 p; find(m, old[3 * i], &p); memcpy(e + 3 * m->used, old + 3 * i, 24); m->index[p] = (int32_t)++m->used; }
}
i64 em_map_new(i64 text) { Map *m = em_alloc(sizeof(Map), 0); m->text = text; rebuild(m); return (i64)m; }
void em_map_set(i64 x, i64 k, i64 v) { Map *m = M(x); i64 p, e = find(m, k, &p); if (e >= 0) { m->entry[3 * e + 1] = v; return; } if (m->used == m->cap) { rebuild(m); find(m, k, &p); } i64 *q = m->entry + 3 * m->used; q[0] = k; q[1] = v; q[2] = 1; m->index[p] = (int32_t)++m->used; m->len++; }
i64 em_map_get(i64 x, i64 k, i64 line) { Map *m = M(x); i64 e = find(m, k, 0); if (e < 0) { if (m->text) panicf(line, "the key %s isn't in the map", S(em_quote(k))->s); else panicf(line, "the key %lld isn't in the map", k); } return m->entry[3 * e + 1]; }
i64 em_map_has(i64 x, i64 k) { return find(M(x), k, 0) >= 0; }
void em_map_del(i64 x, i64 k) { Map *m = M(x); i64 e = find(m, k, 0); if (e >= 0) { m->entry[3 * e] = m->entry[3 * e + 1] = m->entry[3 * e + 2] = 0; m->len--; } }
i64 em_map_len(i64 x) { return M(x)->len; }
i64 em_map_keys(i64 x) { Map *m = M(x); i64 l = em_list_new(0); for (i64 i = 0; i < m->used; i++) if (m->entry[3 * i + 2]) em_push(l, m->entry[3 * i]); return l; }

/* ---------------------------------------------------------------- the rest */
double em_atan2(double a, double b) { return atan2(a, b); }
double em_pow(double a, double b) { return pow(a, b); }
double em_clock(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + 1e-9 * t.tv_nsec; }
i64 em_read_line(void) { char *b = 0; size_t c = 0; ssize_t n = getline(&b, &c, stdin); if (n < 0) n = 0; if (n && b[n - 1] == '\n') n--; i64 s = em_lit(b ? b : "", n); free(b); return s; }
i64 em_read_file(i64 p, i64 line) { FILE *f = fopen(S(p)->s, "rb"); if (!f) panicf(line, "the file %s can't be read", S(em_quote(p))->s); fseek(f, 0, SEEK_END); i64 n = ftell(f); rewind(f); Str *s = str_new(n); n = fread(s->s, 1, n, f); fclose(f); return (i64)s; }
double em_s2f(i64 s, i64 line) { char *e; double x = strtod(S(s)->s, &e); while (*e == ' ') e++; if (*e || !S(s)->len) panicf(line, "%s isn't a number", S(em_quote(s))->s); return x; }
i64 em_f2i(double x) { return x != x ? 0 : x <= -9223372036854775808.0 ? INT64_MIN : x >= 9223372036854775807.0 ? INT64_MAX : (i64)x; }
void em_panic(i64 s, i64 line) { panicf(line, "%s", S(s)->s); }
void em_bounds(i64 i, i64 n, i64 line) { panicf(line, "index %lld is outside of a list with length %lld", i, n); }
void em_divzero(i64 line) { panicf(line, "division by zero"); }
void em_deep(void) { panicf(0, "too many nested calls"); }
void em_print(i64 s) { flockfile(stdout); fwrite(S(s)->s, 1, S(s)->len, stdout); fputc('\n', stdout); funlockfile(stdout); }
void em_exit(int code) { static int once = 0; if (__atomic_exchange_n(&once, 1, __ATOMIC_SEQ_CST)) for (;;) pause();
   if (getenv("EMBER_STATS")) fprintf(stderr, "[%lld collections, %.1f MB allocated, %.1f MB of blocks]\n", (long long)em_collections, em_allocated / 1048576.0, nblocks / 16.0); fflush(stdout); fflush(stderr); _exit(code); }

/* ---------------------------------------------------------------- tasks: one thread of the operating system each */
static void deadlock(void) { if (alive && asleep == alive) { fflush(stdout); fprintf(stderr, "panic: deadlock, every task is waiting for another one\n"); em_exit(1); } }      /* the caller holds world */
static void *body(void *x) {
  Thread *t = x; static __thread char alt[32768]; stack_t st = {.ss_sp = alt, .ss_size = sizeof alt}; sigaltstack(&st, 0);
  pthread_mutex_lock(&heap); t->base = __builtin_frame_address(0); t->id = pthread_self(); me = t; t->running = 1; pthread_mutex_unlock(&heap);
  ((void (*)(i64))*(i64 *)t->work)(t->work);
  pthread_mutex_lock(&heap); t->running = 0; for (Thread **p = &threads; *p; p = &(*p)->next) if (*p == t) { *p = t->next; break; } pthread_mutex_unlock(&heap);
  pthread_mutex_lock(&world); t->done = 1; alive--; if (t->joined) { asleep -= t->joined; t->joined = 0; pthread_cond_broadcast(&t->finished); } deadlock(); pthread_mutex_unlock(&world); return 0;
}
i64 em__thread_start(i64 work) {                                           /* -1: no more threads, the caller does the work itself */
  if (__atomic_load_n(&alive, __ATOMIC_RELAXED) > 200) return -1;
  volatile i64 seen = work; (void)seen;                                    /* until the thread is in the list, the collector finds the closure only here, on the stack */
  Thread *t = calloc(1, sizeof *t); t->work = work; for (int l = 0; l < 2; l++) for (int c = 0; c < NCLASS; c++) t->cache[l][c].now = -1;
  pthread_cond_init(&t->finished, 0); pthread_mutex_lock(&heap); t->next = threads; threads = t; pthread_mutex_unlock(&heap); pthread_mutex_lock(&world); alive++; pthread_mutex_unlock(&world);
  pthread_attr_t a; pthread_attr_init(&a); pthread_attr_setstacksize(&a, 16 << 20); pthread_attr_setdetachstate(&a, PTHREAD_CREATE_DETACHED); pthread_t id;
  if (pthread_create(&id, &a, body, t)) { pthread_mutex_lock(&heap); for (Thread **p = &threads; *p; p = &(*p)->next) if (*p == t) { *p = t->next; break; } pthread_mutex_unlock(&heap); pthread_mutex_lock(&world); alive--; pthread_mutex_unlock(&world); return -1; }
  return (i64)t;
}
void em__thread_join(i64 x) { Thread *t = (Thread *)x; pthread_mutex_lock(&world); while (!t->done) { t->joined++; asleep++; deadlock(); pthread_cond_wait(&t->finished, &world); } pthread_mutex_unlock(&world); }
i64 em_cores(void) { long n = sysconf(_SC_NPROCESSORS_ONLN); return n < 1 ? 1 : n; }

/* A monitor: a lock, and a place to wait until somebody has changed something */
typedef struct { pthread_mutex_t lock; pthread_cond_t changed; int waiting; unsigned round; } Monitor;
i64 em__mon_new(void) { Monitor *m = calloc(1, sizeof *m); pthread_mutex_init(&m->lock, 0); pthread_cond_init(&m->changed, 0); return (i64)m; }
void em__mon_enter(i64 x) { pthread_mutex_lock(&((Monitor *)x)->lock); }
void em__mon_leave(i64 x) { pthread_mutex_unlock(&((Monitor *)x)->lock); }
i64 em__mon_wait(i64 x) { Monitor *m = (Monitor *)x; unsigned r = m->round; pthread_mutex_lock(&world); m->waiting++; asleep++; deadlock(); pthread_mutex_unlock(&world); while (r == m->round) pthread_cond_wait(&m->changed, &m->lock); return 1; }
void em__mon_wake(i64 x) { Monitor *m = (Monitor *)x; if (!m->waiting) return; pthread_mutex_lock(&world); asleep -= m->waiting; m->waiting = 0; m->round++; pthread_mutex_unlock(&world); pthread_cond_broadcast(&m->changed); }

/* ---- LAPACK, if this computer has it. Nothing is needed for compiling: the library is looked for while the program runs. If there's none, the
   answer is 0, and the library of Bloch calculates by itself. EMBER_LAPACK is the path of a library, or "none".
   Whole numbers are passed as 64 bits with small values: on little-endian machines that's right for libraries with 32 bits as well. */
typedef void (*Fortran)();
static Fortran zheevd, zgesv, zgemm, zgbtrf, zgbtrs; static pthread_once_t looked = PTHREAD_ONCE_INIT;
static Fortran symbol(void *lib, const char *name) {
  const char *form[] = {"%s_", "scipy_%s_", "scipy_%s_64_", "%s_64_", "%s"}; char s[64];
  for (int i = 0; i < 5; i++) { snprintf(s, sizeof s, form[i], name); void *p = dlsym(lib, s); if (p) return (Fortran)p; }
  return 0;
}
static void find_lapack(void) {
  const char *own = getenv("EMBER_LAPACK"), *names[] = {"libopenblas.so.0", "libopenblas.so", "libmkl_rt.so", "liblapack.so.3", "liblapack.so", "libopenblas.dylib", "/System/Library/Frameworks/Accelerate.framework/Accelerate"};
  if (own && !strcmp(own, "none")) return;
  for (int i = own && *own ? -1 : 0; i < 7; i++) {
    void *lib = dlopen(i < 0 ? own : names[i], RTLD_NOW | RTLD_LOCAL); if (!lib) continue;
    zheevd = symbol(lib, "zheevd"); zgesv = symbol(lib, "zgesv"); zgemm = symbol(lib, "zgemm"); zgbtrf = symbol(lib, "zgbtrf"); zgbtrs = symbol(lib, "zgbtrs"); if (zheevd && zgesv) return;
  }
}
/* two lists (real and imaginary parts, row by row) <-> one array as Fortran wants it: column by column, real and imaginary part side by side */
static double *pack(List *re, List *im, i64 rows, i64 cols) {
  double *z = malloc(16 * (rows * cols + 1)); if (!z) die("no memory"); double *x = (double *)re->at, *y = (double *)im->at;
  for (i64 i = 0; i < rows; i++) for (i64 j = 0; j < cols; j++) { double *p = z + 2 * (j * rows + i); p[0] = x[i * cols + j]; p[1] = y[i * cols + j]; }
  return z;
}
static void unpack(double *z, List *re, List *im, i64 rows, i64 cols) {
  double *x = (double *)re->at, *y = (double *)im->at;
  for (i64 i = 0; i < rows; i++) for (i64 j = 0; j < cols; j++) { double *p = z + 2 * (j * rows + i); x[i * cols + j] = p[0]; y[i * cols + j] = p[1]; }
}
/* a factorised band matrix */
typedef struct { i64 n, band, lead; double *a; i64 *piv; } Band;
static i64 band_factor(i64 n, i64 b, i64 count, List **p) {
  Band *f = calloc(1, sizeof *f); f->n = n; f->band = b; f->lead = 3 * b + 1; f->a = calloc((size_t)f->lead * n, 16); f->piv = calloc(n, 8); i64 info = 0;
  if (!f->a || !f->piv) { free(f->a); free(f->piv); free(f); return 0; }
  double *row = (double *)p[0]->at, *col = (double *)p[1]->at, *re = (double *)p[2]->at, *im = (double *)p[3]->at, e = *(double *)p[4]->at;
  for (i64 q = 0; q < count; q++) { i64 i = row[q], j = col[q]; double *z = f->a + 2 * (j * f->lead + 2 * b + i - j); z[0] += re[q]; z[1] += im[q]; }
  for (i64 i = 0; i < n; i++) f->a[2 * (i * f->lead + 2 * b)] -= e;
  zgbtrf(&n, &n, &b, &b, f->a, &f->lead, f->piv, &info);
  if (info) { free(f->a); free(f->piv); free(f); return 0; }                                                   /* E is exactly an eigenvalue: the caller takes another way */
  return (i64)f;
}
/* 1: eigenvalues of a (n x n), parts = [re, im, values]; the vectors replace a.   2: a x = b, b is n x m, parts = [a.re, a.im, b.re, b.im, det]; x replaces b.
   4: factorise the band matrix a - E, parts = [row, column, re, im, [E]] with k entries, m = width of the band; returns its number.  5: solve with number m, parts = [x].  6: forget number m.
   3: c = a b with n x k times k x m, parts = [a.re, a.im, b.re, b.im, c.re, c.im]. Returns 1 if it was done. */
i64 em__lapack(i64 op, i64 n, i64 m, i64 k, i64 parts) {
  pthread_once(&looked, find_lapack); if (op == 3 ? !zgemm : op > 3 ? !zgbtrf || !zgbtrs : !zheevd) return 0;
  if (op == 6) { Band *f = (Band *)m; free(f->a); free(f->piv); free(f); return 1; }
  List **p = (List **)((List *)parts)->at; volatile i64 seen = parts; i64 info = 0; (void)seen;
  if (op == 4) return band_factor(n, m, k, p);
  if (op == 5) { Band *f = (Band *)m; i64 one = 1; zgbtrs("N", &f->n, &f->band, &f->band, &one, f->a, &f->lead, f->piv, (double *)p[0]->at, &f->n, &info, (i64)1); return 1; }
  if (op == 1) {
    double *a = pack(p[0], p[1], n, n), w1[2], r1; i64 l = -1, i1 = 0;
    zheevd("V", "L", &n, a, &n, (double *)p[2]->at, w1, &l, &r1, &l, &i1, &l, &info, (i64)1, (i64)1);          /* first question: how much room do you need? */
    i64 lw = (i64)w1[0] + 1, lr = (i64)r1 + 1, li = (int32_t)i1 + 1; double *w = malloc(16 * lw), *r = malloc(8 * lr); i64 *iw = malloc(8 * li); if (!w || !r || !iw) die("no memory");
    zheevd("V", "L", &n, a, &n, (double *)p[2]->at, w, &lw, r, &lr, iw, &li, &info, (i64)1, (i64)1);
    if (!info) unpack(a, p[0], p[1], n, n); free(a); free(w); free(r); free(iw);
  } else if (op == 2) {
    double *a = pack(p[0], p[1], n, n), *b = m ? pack(p[2], p[3], n, m) : calloc(n + 1, 16), *d = (double *)p[4]->at; i64 *piv = calloc(n + 1, 8), one = m ? m : 1;                           /* without a right side: one of zeros, because some libraries do nothing at all for none */
    int32_t *p32 = (int32_t *)piv;
    zgesv(&n, &one, a, &n, piv, b, &n, &info);
    d[0] = 1; d[1] = 0; int wide = n > 1 && p32[1] == 0;                                                       /* 64-bit numbers? then every second half is 0, but no row has the number 0 */
    for (i64 i = 0; i < n; i++) {
      double x = a[2 * (i * n + i)], y = a[2 * (i * n + i) + 1], u = d[0] * x - d[1] * y; d[1] = d[0] * y + d[1] * x; d[0] = u;
      if ((wide ? piv[i] : n > 1 ? p32[i] : 1) != i + 1) d[0] = -d[0], d[1] = -d[1];
    }
    if (!info) unpack(b, p[2], p[3], n, m); else if (info > 0 && info <= n) d[0] = d[1] = 0, info = 0;         /* singular */
    free(a); free(b); free(piv);
  } else {
    double *a = pack(p[0], p[1], n, k), *b = pack(p[2], p[3], k, m), *c = malloc(16 * (n * m + 1)), one[] = {1, 0}, zero[] = {0, 0}; if (!c) die("no memory");
    zgemm("N", "N", &n, &m, &k, one, a, &n, b, &k, zero, c, &n, (i64)1, (i64)1); unpack(c, p[4], p[5], n, m); free(a); free(b); free(c);
  }
  return info == 0;
}
