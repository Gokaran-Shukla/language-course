// Points and shapes.
import units as u
pub struct Vec { x: float, y: float }
pub enum Shape { Circle(Vec, float), Poly([Vec]) }
pub let origin = Vec(0.0, 0.0)
let secret = 42
pub fn +(a: Vec, b: Vec) -> Vec { Vec(a.x + b.x, a.y + b.y) }
fn area_of(xs: [Vec]) -> float { var s = 0.0; for i in 0..len(xs) { let a = xs[i]; let b = xs[(i + 1) % len(xs)]; s += a.x * b.y - a.y * b.x }; s / 2.0 }
pub fn area(s: Shape) -> float { match s { Circle(_, r) => u.pi * r * r, Poly(ps) => area_of(ps) } }
pub fn first(xs: [Vec]) -> Vec {
    let area = xs[0]      // a local name may be the same as a function
    area
}
pub fn hidden() -> int { secret }
