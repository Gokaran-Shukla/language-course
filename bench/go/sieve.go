package main
import "fmt"
func main() { n := 20000000; p := make([]int, n+1); for i := range p { p[i] = 1 }; c := 0; for i := 2; i <= n; i++ { if p[i] != 0 { c++; for j := i * i; j <= n; j += i { p[j] = 0 } } }; fmt.Println(c) }
