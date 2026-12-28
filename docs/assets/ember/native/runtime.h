/* The runtime of Ember: memory with garbage collection, texts, lists, maps. Used by the virtual machine and by compiled programs. MIT License. */
#ifndef EMBER_RUNTIME_H
#define EMBER_RUNTIME_H
#include <stdint.h>
typedef int64_t i64;
typedef struct { i64 len; char s[]; } Str;
typedef struct { i64 len, cap; i64 *at; } List;
typedef struct { i64 text, len, used, cap; i64 *entry; int32_t *index; } Map;          /* entry: key, value, alive */

void em_init(void *stack_base, i64 *globals, i64 nglobals);
void em_roots(i64 **from, i64 **to);                                                /* one more region that holds pointers: the stack of the VM */
void *em_alloc(i64 bytes, int leaf);
void em_exit(int code);
extern i64 em_collections, em_allocated;

i64 em_lit(const char *s, i64 n);
i64 em_list_new(i64 n);
i64 em_new(i64 n);
i64 em_concat(i64 a, i64 b); i64 em_streq(i64 a, i64 b); i64 em_strcmp(i64 a, i64 b); i64 em_str_i(i64 a); i64 em_str_f(double a); i64 em_str_b(i64 a); i64 em_quote(i64 a);
i64 em_stridx(i64 s, i64 i, i64 line); i64 em_slen(i64 s); i64 em_byte(i64 s, i64 i, i64 line); i64 em_slice(i64 s, i64 a, i64 b, i64 line); i64 em_chr(i64 n); i64 em_chars(i64 s);
void em_push(i64 l, i64 v); i64 em_pop(i64 l, i64 line); i64 em_fill(i64 v, i64 n);
i64 em_map_new(i64 text); void em_map_set(i64 m, i64 k, i64 v); i64 em_map_get(i64 m, i64 k, i64 line); i64 em_map_has(i64 m, i64 k); void em_map_del(i64 m, i64 k); i64 em_map_len(i64 m); i64 em_map_keys(i64 m);
double em_pow(double a, double b); double em_atan2(double a, double b); double em_clock(void); i64 em_read_line(void); i64 em_read_file(i64 p, i64 line); double em_s2f(i64 s, i64 line);
void em_panic(i64 s, i64 line); void em_print(i64 s);
void em_bounds(i64 i, i64 n, i64 line); void em_divzero(i64 line); void em_deep(void);
i64 em__thread_start(i64 work); void em__thread_join(i64 t); i64 em_cores(void); i64 em__lapack(i64 op, i64 n, i64 m, i64 k, i64 parts); i64 em__mon_new(void); void em__mon_enter(i64 m); void em__mon_leave(i64 m); i64 em__mon_wait(i64 m); void em__mon_wake(i64 m);
i64 em_f2i(double x);
static inline double em_f(i64 x) { union { i64 i; double d; } u = {x}; return u.d; }
static inline i64 em_b(double x) { union { double d; i64 i; } u = {x}; return u.i; }
#endif
