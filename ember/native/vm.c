/* The fast virtual machine of Ember. Runs the bytecode that ember/bytecode.py writes. The bodies of the instructions are short; the art lies in the
   jump from one to the next: "computed goto" gives every instruction a jump of its own, which the processor can predict separately. MIT License. */
#include "runtime.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct { void *op; i64 a; } Ins;
typedef struct { char *name; i64 nparams, nslots, stack, ret, n; Ins *code; } Fn;
typedef struct { Ins *code, *pc; i64 *s; } Frame;
#define STACK (1 << 23)
#define DEPTH 1000000
#define F(p) (*(double *)(p))
static i64 *stack, *top, *globals, *strings; static Fn *fns; static Frame *frames;

static i64 *runtime(i64 id, i64 *sp) {
  switch (id) {
    case 0: sp[-1] = em_concat(sp[-1], sp[0]); return sp - 1;
    case 1: sp[-1] = em_streq(sp[-1], sp[0]); return sp - 1;
    case 2: sp[-1] = em_strcmp(sp[-1], sp[0]); return sp - 1;
    case 3: sp[0] = em_str_i(sp[0]); return sp + 0;
    case 4: sp[0] = em_str_f(em_f(sp[0])); return sp + 0;
    case 5: sp[0] = em_str_b(sp[0]); return sp + 0;
    case 6: sp[0] = em_quote(sp[0]); return sp + 0;
    case 7: sp[-2] = em_stridx(sp[-2], sp[-1], sp[0]); return sp - 2;
    case 8: sp[0] = em_slen(sp[0]); return sp + 0;
    case 9: sp[-2] = em_byte(sp[-2], sp[-1], sp[0]); return sp - 2;
    case 10: sp[-3] = em_slice(sp[-3], sp[-2], sp[-1], sp[0]); return sp - 3;
    case 11: sp[0] = em_chr(sp[0]); return sp + 0;
    case 12: sp[0] = em_chars(sp[0]); return sp + 0;
    case 13: em_push(sp[-1], sp[0]); return sp - 2;
    case 14: sp[-1] = em_pop(sp[-1], sp[0]); return sp - 1;
    case 15: sp[-1] = em_fill(sp[-1], sp[0]); return sp - 1;
    case 16: sp[0] = em_map_new(sp[0]); return sp + 0;
    case 17: em_map_set(sp[-2], sp[-1], sp[0]); return sp - 3;
    case 18: sp[-2] = em_map_get(sp[-2], sp[-1], sp[0]); return sp - 2;
    case 19: sp[-1] = em_map_has(sp[-1], sp[0]); return sp - 1;
    case 20: em_map_del(sp[-1], sp[0]); return sp - 2;
    case 21: sp[0] = em_map_len(sp[0]); return sp + 0;
    case 22: sp[0] = em_map_keys(sp[0]); return sp + 0;
    case 23: sp[-1] = em_b(em_pow(em_f(sp[-1]), em_f(sp[0]))); return sp - 1;
    case 24: sp[1] = em_b(em_clock()); return sp + 1;
    case 25: sp[1] = em_read_line(); return sp + 1;
    case 26: sp[-1] = em_read_file(sp[-1], sp[0]); return sp - 1;
    case 27: sp[-1] = em_b(em_s2f(sp[-1], sp[0])); return sp - 1;
    case 28: em_panic(sp[-1], sp[0]); return sp - 2;
    case 29: em_print(sp[0]); return sp - 1;
    case 30: sp[0] = -1; return sp;                                         /* _thread_start: this machine runs tasks one after the other */
    case 31: return sp - 1;
    case 32: sp[1] = 1; return sp + 1;
    case 33: sp[1] = 0; return sp + 1;
    case 34: case 35: case 37: return sp - 1;
    case 36: sp[0] = 0; return sp;
    case 38: sp[-1] = em_b(em_atan2(em_f(sp[-1]), em_f(sp[0]))); return sp - 1;
    case 39: sp[-4] = em__lapack(sp[-4], sp[-3], sp[-2], sp[-1], sp[0]); return sp - 4;
  }
  return sp;
}

#define SAVE top = sp + 1
#define ENTER(n) { if (fp == frames + DEPTH || sp + f->nslots + f->stack >= stack + STACK) em_deep(); *fp++ = (Frame){code, pc, s}; s = sp - (n) + 1; sp = s + f->nslots - 1; for (i64 i = (n); i < f->nslots; i++) s[i] = 0; code = pc = f->code; }
#define LEAVE if (fp == frames) return; fp--
#define RESTORE code = fp->code; pc = fp->pc; s = fp->s
#define NEXT a = pc->a; goto *(pc++)->op

static void run(void **labels) {
  static void *table[] = {&&L_const, &&L_constf, &&L_str, &&L_get, &&L_set, &&L_get2, &&L_inc, &&L_gget, &&L_gset, &&L_pop, &&L_addi, &&L_subi, &&L_muli, &&L_divi, &&L_remi, &&L_andi, &&L_ori, &&L_xori, &&L_shli, &&L_shri, &&L_negi, &&L_inv, &&L_addc, &&L_addf, &&L_subf, &&L_mulf, &&L_divf, &&L_negf, &&L_eqi, &&L_nei, &&L_lti, &&L_lei, &&L_gti, &&L_gei, &&L_eqf, &&L_nef, &&L_ltf, &&L_lef, &&L_gtf, &&L_gef, &&L_not, &&L_i2f, &&L_f2i, &&L_jmp, &&L_jz, &&L_jnz, &&L_jz_eq, &&L_jz_ne, &&L_jz_lt, &&L_jz_le, &&L_jz_gt, &&L_jz_ge, &&L_call, &&L_calli, &&L_ret, &&L_retv, &&L_rt, &&L_math, &&L_idx, &&L_idx2, &&L_setidx, &&L_fld, &&L_setfld, &&L_new, &&L_list, &&L_llen, &&L_fnref, &&L_halt};
  if (labels) { memcpy(labels, table, sizeof table); return; }
  Fn *f = fns; Ins *code = f->code, *pc = code; i64 *s = stack, *sp = stack + f->nslots - 1, a; Frame *fp = frames;
  NEXT;
  L_const: *++sp = a; NEXT;
  L_constf: *++sp = a; NEXT;
  L_str: *++sp = strings[a]; NEXT;
  L_get: *++sp = s[a]; NEXT;
  L_set: s[a] = *sp--; NEXT;
  L_get2: sp[1] = s[a & 65535]; sp[2] = s[a >> 16]; sp += 2; NEXT;
  L_inc: s[a & 65535] += a >> 16; NEXT;
  L_gget: *++sp = globals[a]; NEXT;
  L_gset: globals[a] = *sp--; NEXT;
  L_pop: sp--; NEXT;
  L_addi: sp--; *sp = (i64)((uint64_t)*sp + (uint64_t)sp[1]); NEXT;
  L_subi: sp--; *sp = (i64)((uint64_t)*sp - (uint64_t)sp[1]); NEXT;
  L_muli: sp--; *sp = (i64)((uint64_t)*sp * (uint64_t)sp[1]); NEXT;
  L_divi: if (!*sp) { SAVE; em_divzero(a); } sp--; *sp = sp[1] == -1 ? -*sp : *sp / sp[1]; NEXT;
  L_remi: if (!*sp) { SAVE; em_divzero(a); } sp--; *sp = sp[1] == -1 ? 0 : *sp % sp[1]; NEXT;
  L_andi: sp--; *sp &= sp[1]; NEXT;
  L_ori: sp--; *sp |= sp[1]; NEXT;
  L_xori: sp--; *sp ^= sp[1]; NEXT;
  L_shli: sp--; *sp = (i64)((uint64_t)*sp << (sp[1] & 63)); NEXT;
  L_shri: sp--; *sp >>= sp[1] & 63; NEXT;
  L_negi: *sp = -*sp; NEXT;
  L_inv: *sp = ~*sp; NEXT;
  L_addc: *sp += a; NEXT;
  L_addf: sp--; F(sp) += F(sp + 1); NEXT;
  L_subf: sp--; F(sp) -= F(sp + 1); NEXT;
  L_mulf: sp--; F(sp) *= F(sp + 1); NEXT;
  L_divf: sp--; F(sp) /= F(sp + 1); NEXT;
  L_negf: F(sp) = -F(sp); NEXT;
  L_eqi: sp--; *sp = *sp == sp[1]; NEXT;
  L_nei: sp--; *sp = *sp != sp[1]; NEXT;
  L_lti: sp--; *sp = *sp < sp[1]; NEXT;
  L_lei: sp--; *sp = *sp <= sp[1]; NEXT;
  L_gti: sp--; *sp = *sp > sp[1]; NEXT;
  L_gei: sp--; *sp = *sp >= sp[1]; NEXT;
  L_eqf: sp--; *sp = F(sp) == F(sp + 1); NEXT;
  L_nef: sp--; *sp = F(sp) != F(sp + 1); NEXT;
  L_ltf: sp--; *sp = F(sp) < F(sp + 1); NEXT;
  L_lef: sp--; *sp = F(sp) <= F(sp + 1); NEXT;
  L_gtf: sp--; *sp = F(sp) > F(sp + 1); NEXT;
  L_gef: sp--; *sp = F(sp) >= F(sp + 1); NEXT;
  L_not: *sp = !*sp; NEXT;
  L_i2f: F(sp) = (double)*sp; NEXT;
  L_f2i: *sp = em_f2i(F(sp)); NEXT;
  L_jmp: pc = code + a; NEXT;
  L_jz: if (!*sp--) pc = code + a; NEXT;
  L_jnz: if (*sp--) pc = code + a; NEXT;
  L_jz_eq: sp -= 2; if (!(sp[1] == sp[2])) pc = code + a; NEXT;
  L_jz_ne: sp -= 2; if (!(sp[1] != sp[2])) pc = code + a; NEXT;
  L_jz_lt: sp -= 2; if (!(sp[1] < sp[2])) pc = code + a; NEXT;
  L_jz_le: sp -= 2; if (!(sp[1] <= sp[2])) pc = code + a; NEXT;
  L_jz_gt: sp -= 2; if (!(sp[1] > sp[2])) pc = code + a; NEXT;
  L_jz_ge: sp -= 2; if (!(sp[1] >= sp[2])) pc = code + a; NEXT;
  L_call: f = &fns[a]; ENTER(f->nparams); NEXT;
  L_calli: f = &fns[*(i64 *)sp[-a]]; ENTER(f->nparams); NEXT;
  L_ret: LEAVE; sp = s - 1; RESTORE; NEXT;
  L_retv: { i64 v = *sp; LEAVE; sp = s; *sp = v; RESTORE; } NEXT;
  L_rt: SAVE; sp = runtime(a, sp); NEXT;
  L_math: F(sp) = a == 0 ? sqrt(F(sp)) : a == 1 ? sin(F(sp)) : a == 2 ? cos(F(sp)) : a == 3 ? exp(F(sp)) : a == 4 ? log(F(sp)) : floor(F(sp)); NEXT;
  L_idx: { List *l = (List *)sp[-1]; i64 i = *sp--; if ((uint64_t)i >= (uint64_t)l->len) em_bounds(i, l->len, a); *sp = l->at[i]; } NEXT;
  L_idx2: { List *l = (List *)s[a & 65535]; i64 i = s[a >> 16 & 65535]; if ((uint64_t)i >= (uint64_t)l->len) em_bounds(i, l->len, a >> 32); *++sp = l->at[i]; } NEXT;
  L_setidx: { List *l = (List *)sp[-2]; i64 i = sp[-1]; if ((uint64_t)i >= (uint64_t)l->len) em_bounds(i, l->len, a); l->at[i] = *sp; sp -= 3; } NEXT;
  L_fld: *sp = ((i64 *)*sp)[a]; NEXT;
  L_setfld: ((i64 *)sp[-1])[a] = *sp; sp -= 2; NEXT;
  L_new: { SAVE; i64 *p = (i64 *)em_new(a); for (i64 i = 0; i < a; i++) p[i] = sp[i + 1 - a]; sp -= a - 1; *sp = (i64)p; } NEXT;
  L_list: { SAVE; List *p = (List *)em_list_new(a); for (i64 i = 0; i < a; i++) p->at[i] = sp[i + 1 - a]; sp -= a - 1; *sp = (i64)p; } NEXT;
  L_llen: *sp = ((List *)*sp)->len; NEXT;
  L_fnref: *++sp = a; NEXT;
  L_halt: em_panic(em_lit("no value returned", 17), 0); NEXT;
}

static char *file; static i64 at = 0;
static i64 word(void) { i64 w; memcpy(&w, file + at, 8); at += 8; return w; }
static char *text(i64 *n) { *n = word(); char *p = file + at; at += (*n + 7) & ~7; return p; }

int main(int argc, char **argv) {
  if (argc < 2) { fprintf(stderr, "usage: embervm program.emb\n"); return 2; }
  FILE *f = fopen(argv[1], "rb"); if (!f) { perror(argv[1]); return 2; }
  fseek(f, 0, SEEK_END); long size = ftell(f); rewind(f); file = malloc(size + 8); if (fread(file, 1, size, f) != (size_t)size || memcmp(file, "EMBER001", 8)) { fprintf(stderr, "not an Ember program\n"); return 2; } fclose(f); at = 8;
  i64 ng = word(), ns = word(), nf = word(), n; void *labels[68]; run(labels);
  globals = calloc(ng + ns + 1, 8); strings = globals + ng; em_init(__builtin_frame_address(0), globals, ng + ns);
  stack = malloc(sizeof(i64) * (STACK + 1024)); frames = malloc(sizeof(Frame) * DEPTH); top = stack; em_roots(&stack, &top);
  for (i64 i = 0; i < ns; i++) { char *t = text(&n); strings[i] = em_lit(t, n); }
  fns = calloc(nf, sizeof(Fn));
  for (i64 i = 0; i < nf; i++) { Fn *g = &fns[i]; g->name = text(&n); g->nparams = word(); g->nslots = word(); g->stack = word(); g->ret = word(); g->n = word(); g->code = malloc(sizeof(Ins) * (g->n + 1)); for (i64 j = 0; j < g->n; j++) { g->code[j].op = labels[word()]; g->code[j].a = word(); } }
  for (i64 i = 0; i < fns[0].nslots; i++) stack[i] = 0;
  run(0); em_exit(0);
}
