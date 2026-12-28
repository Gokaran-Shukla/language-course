const PI: f64 = 3.141592653589793; const SUN: f64 = 4.0 * PI * PI; const YEAR: f64 = 365.24;
#[derive(Clone, Copy)] struct Body { x: f64, y: f64, z: f64, vx: f64, vy: f64, vz: f64, m: f64 }
fn b(x: f64, y: f64, z: f64, vx: f64, vy: f64, vz: f64, m: f64) -> Body { Body { x, y, z, vx: vx * YEAR, vy: vy * YEAR, vz: vz * YEAR, m: m * SUN } }
fn energy(b: &[Body]) -> f64 { let mut e = 0.0; for i in 0..b.len() { let p = b[i]; e += 0.5 * p.m * (p.vx * p.vx + p.vy * p.vy + p.vz * p.vz); for q in &b[i + 1..] { let (dx, dy, dz) = (p.x - q.x, p.y - q.y, p.z - q.z); e -= p.m * q.m / (dx * dx + dy * dy + dz * dz).sqrt(); } } e }
fn advance(b: &mut [Body], dt: f64) {
    for i in 0..b.len() { for j in i + 1..b.len() { let (dx, dy, dz) = (b[i].x - b[j].x, b[i].y - b[j].y, b[i].z - b[j].z); let d2 = dx * dx + dy * dy + dz * dz; let mag = dt / (d2 * d2.sqrt()); let (mi, mj) = (b[i].m, b[j].m);
        b[i].vx -= dx * mj * mag; b[i].vy -= dy * mj * mag; b[i].vz -= dz * mj * mag; b[j].vx += dx * mi * mag; b[j].vy += dy * mi * mag; b[j].vz += dz * mi * mag; } }
    for p in b.iter_mut() { p.x += dt * p.vx; p.y += dt * p.vy; p.z += dt * p.vz; }
}
fn main() {
    let mut v = vec![b(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0), b(4.84143144246472090, -1.16032004402742839, -0.103622044471123109, 0.00166007664274403694, 0.00769901118419740425, -0.0000690460016972063023, 0.000954791938424326609),
        b(8.34336671824457987, 4.12479856412430479, -0.403523417114321381, -0.00276742510726411831, 0.00499852801234917238, 0.0000230417297573763929, 0.000285885980666130812),
        b(12.8943695621391310, -15.1111514016986312, -0.223307578892655734, 0.00296460137564761618, 0.00237847173959480950, -0.0000296589568540237556, 0.0000436624404335156298),
        b(15.3796971148509165, -25.9193146099879641, 0.179258772950371181, 0.00268067772490389322, 0.00162824170038242295, -0.0000951592254519715870, 0.0000515138902046611451)];
    let (mut px, mut py, mut pz) = (0.0, 0.0, 0.0); for q in &v { px += q.vx * q.m; py += q.vy * q.m; pz += q.vz * q.m; } v[0].vx = -px / SUN; v[0].vy = -py / SUN; v[0].vz = -pz / SUN;
    println!("{}", energy(&v)); for _ in 0..2_000_000 { advance(&mut v, 0.01); } println!("{}", energy(&v));
}
