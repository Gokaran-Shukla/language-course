from math import pi, sqrt
SUN, YEAR = 4 * pi * pi, 365.24
class Body: __slots__ = ("x", "y", "z", "vx", "vy", "vz", "m")
def make(r): b = Body(); b.x, b.y, b.z = r[:3]; b.vx, b.vy, b.vz = (v * YEAR for v in r[3:6]); b.m = r[6] * SUN; return b
def energy(b):
    e = 0.0
    for i, p in enumerate(b):
        e += 0.5 * p.m * (p.vx * p.vx + p.vy * p.vy + p.vz * p.vz)
        for q in b[i + 1:]: dx, dy, dz = p.x - q.x, p.y - q.y, p.z - q.z; e -= p.m * q.m / sqrt(dx * dx + dy * dy + dz * dz)
    return e
def run(b, n, dt):
    pairs = [(b[i], b[j]) for i in range(5) for j in range(i + 1, 5)]
    for _ in range(n):
        for p, q in pairs:
            dx, dy, dz = p.x - q.x, p.y - q.y, p.z - q.z; d2 = dx * dx + dy * dy + dz * dz; mag = dt / (d2 * sqrt(d2)); pm, qm = p.m * mag, q.m * mag
            p.vx -= dx * qm; p.vy -= dy * qm; p.vz -= dz * qm; q.vx += dx * pm; q.vy += dy * pm; q.vz += dz * pm
        for p in b: p.x += dt * p.vx; p.y += dt * p.vy; p.z += dt * p.vz
b = [make(r) for r in [[0,0,0,0,0,0,1],[4.84143144246472090,-1.16032004402742839,-0.103622044471123109,0.00166007664274403694,0.00769901118419740425,-0.0000690460016972063023,0.000954791938424326609],[8.34336671824457987,4.12479856412430479,-0.403523417114321381,-0.00276742510726411831,0.00499852801234917238,0.0000230417297573763929,0.000285885980666130812],[12.8943695621391310,-15.1111514016986312,-0.223307578892655734,0.00296460137564761618,0.00237847173959480950,-0.0000296589568540237556,0.0000436624404335156298],[15.3796971148509165,-25.9193146099879641,0.179258772950371181,0.00268067772490389322,0.00162824170038242295,-0.0000951592254519715870,0.0000515138902046611451]]]
b[0].vx, b[0].vy, b[0].vz = (-sum(getattr(p, k) * p.m for p in b) / SUN for k in ("vx", "vy", "vz"))
print(energy(b)); run(b, 2000000, 0.01); print(energy(b))
