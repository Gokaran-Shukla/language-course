package main
import "fmt"
type Tree struct{ a, b *Tree }
func build(d int) *Tree { if d == 0 { return &Tree{} }; return &Tree{build(d - 1), build(d - 1)} }
func check(t *Tree) int { if t == nil { return 0 }; return 1 + check(t.a) + check(t.b) }
func main() { most := 17; long := build(most); for d := 4; d <= most; d += 4 { r := 1 << (most - d + 4); s := 0; for i := 0; i < r; i++ { s += check(build(d)) }; fmt.Println(r, "trees of depth", d, "check", s) }; fmt.Println("long lived tree", check(long)) }
