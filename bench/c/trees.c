#include <stdio.h>
#include <stdlib.h>
typedef struct Tree { struct Tree *a, *b; } Tree;
static Tree *build(long d) { Tree *t = malloc(sizeof *t); if (d == 0) t->a = t->b = NULL; else { t->a = build(d - 1); t->b = build(d - 1); } return t; }
static long check(Tree *t) { return t ? 1 + check(t->a) + check(t->b) : 0; }
static void drop(Tree *t) { if (t) { drop(t->a); drop(t->b); free(t); } }
int main(void) { long most = 17; Tree *lng = build(most); for (long d = 4; d <= most; d += 4) { long r = 1L << (most - d + 4), s = 0; for (long i = 0; i < r; i++) { Tree *t = build(d); s += check(t); drop(t); } printf("%ld trees of depth %ld check %ld\n", r, d, s); } printf("long lived tree %ld\n", check(lng)); }
