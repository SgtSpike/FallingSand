// Water density, and from it the pressure each water particle asks for.
layout(local_size_x = 64) in;
uniform float dt;
const float RHO0 = @RHO0@;
const float PRESSURE = @PRESSURE@;

void main() {
    int i = int(gl_GlobalInvocationID.x);
    if (i == 0) count = row[NG];            // dead particles are gone after the sort
    if (i >= row[NG] || typeOf(Batt[i]) != WATER) return;
    vec2 p = Bpos[i].xy, gsum = vec2(0);
    float rho = 1.0, g2 = 0.0;
    ivec2 c = cellOf(p);
    int x0 = max(c.x - 2, 0), x1 = min(c.x + 2, NG - 1);
    for (int cy = max(c.y - 2, 0); cy <= min(c.y + 2, NG - 1); cy++)
        for (int j = start[cy * NG + x0]; j < start[cy * NG + x1 + 1]; j++) {
            vec2 r = p - Bpos[j].xy;
            float l2 = dot(r, r);
            if (j == i || l2 >= H * H || typeOf(Batt[j]) != WATER) continue;
            float l = sqrt(l2) + 1e-6, q = 1.0 - l / H;
            rho += q * q;
            vec2 g = (2.0 * q / (H * RHO0 * l)) * r;
            gsum += g;
            g2 += dot(g, g);
        }
    rho /= RHO0;
    // A little tension below rest density keeps streams and drops together.
    float C = max(rho - 1.0, -0.015);
    lam[i] = PRESSURE * C / (g2 + dot(gsum, gsum) + 0.02 / (D * D));

    // Foam: thin and fast.
    float v = length(p - Bpos[i].zw) / dt, f = Batt[i].z;
    f += dt * (8.0 * smoothstep(0.85, 0.5, rho) * smoothstep(180.0, 600.0, v) - 1.4 * f);
    Batt[i].z = clamp(f, 0.0, 1.0);
}
