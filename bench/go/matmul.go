package main
import "fmt"
func matrix(n int, s float64) [][]float64 { m := make([][]float64, n); for i := range m { m[i] = make([]float64, n); for j := range m[i] { m[i][j] = s * float64(i-j) * float64(i+j) } }; return m }
func main() { n := 500; a := matrix(n, 1.0/float64(n)/float64(n)); c := matrix(n, 0); for i := 0; i < n; i++ { ci := c[i]; for k := 0; k < n; k++ { x := a[i][k]; bk := a[k]; for j := 0; j < n; j++ { ci[j] += x * bk[j] } } }; fmt.Println(c[n/2][n/2]) }
