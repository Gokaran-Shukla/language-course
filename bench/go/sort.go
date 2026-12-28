package main
import "fmt"
func sort(xs []int, less func(a, b int) bool) []int { n := len(xs); if n < 2 { return append([]int{}, xs...) }; a, b := sort(xs[:n/2], less), sort(xs[n/2:], less); o := []int{}; i, j := 0, 0; for i < len(a) && j < len(b) { if less(b[j], a[i]) { o = append(o, b[j]); j++ } else { o = append(o, a[i]); i++ } }; o = append(o, a[i:]...); return append(o, b[j:]...) }
func main() { x := 12345; xs := []int{}; for i := 0; i < 500000; i++ { x = (x*1103515245 + 12345) % 2147483648; xs = append(xs, x) }; y := sort(xs, func(a, b int) bool { return a < b }); ok := true; for i := 1; i < len(y); i++ { ok = ok && y[i-1] <= y[i] }; fmt.Println(ok, y[0], y[len(y)-1]) }
