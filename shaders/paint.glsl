// Fill the stroke from a to b with particles where there is room, one lattice point per
// invocation.  The lattice is fixed for the whole stroke, so new particles never overlap.
layout(local_size_x = 8, local_size_y = 8) in;
uniform vec2 a, b;
uniform float radius;     // negative: fill the rectangle a..b instead
uniform int type;
uniform float spacing, prob;
uniform vec2 phase, tilt;    // of the lattice, random so that it leaves no grain in the pile
uniform ivec2 origin, size;
uniform uint tick;
const float RMIN[8] = float[](@RADIUS_MIN@);
const float RMAX[8] = float[](@RADIUS_MAX@);

bool blocked(vec2 q, float r) {
    ivec2 c = cellOf(q);
    for (int cy = max(c.y - 1, 0); cy <= min(c.y + 1, NG - 1); cy++)
        for (int j = start[cy * NG + max(c.x - 1, 0)]; j < start[cy * NG + min(c.x + 1, NG - 1) + 1]; j++)
            if (typeOf(Aatt[j]) != EMPTY && distance(Apos[j].xy, q) < 0.86 * (r + Aatt[j].x)) return true;
    return false;
}

void main() {
    ivec2 g = ivec2(gl_GlobalInvocationID.xy);
    if (any(greaterThanEqual(g, size))) return;
    ivec2 k = origin + g;
    vec2 q = vec2((float(k.x) + phase.x + 0.5 * float(k.y & 1)) * spacing,
                  (float(k.y) + phase.y) * spacing * 0.8660254);
    q = 0.5 * (a + b) + vec2(tilt.x * q.x - tilt.y * q.y, tilt.y * q.x + tilt.x * q.y);
    float mid = 0.5 * (RMIN[type] + RMAX[type]) * D;
    if (max(abs(q.x), abs(q.y)) > LIM - mid) return;
    if (radius >= 0.0) {
        vec2 ab = b - a;
        if (distance(q, a + ab * clamp(dot(q - a, ab) / (dot(ab, ab) + 1e-9), 0.0, 1.0)) > radius) return;
    } else if (any(lessThan(q, a)) || any(greaterThan(q, b))) return;
    uint s = hashu(uint(g.y * size.x + g.x) + hashu(tick));
    if (rnd(s) > prob || blocked(q, mid)) return;
    int n = atomicAdd(count, 1);
    if (n >= CAP) { atomicMin(count, CAP); return; }
    Apos[n] = vec4(q, q);
    Avel[n] = vec2(0);
    Aatt[n] = vec4(mix(RMIN[type], RMAX[type], rnd(s)) * D, float(type) + 0.98 * rnd(s), 0.0, 6.2832 * rnd(s));
    for (int m = 0; m < HIST; m++) { histIn[n].id[m] = -1; histIn[n].xi[m] = 0.0; }
}
