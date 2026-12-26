// Contacts, friction, water pressure and viscosity.
layout(local_size_x = 64) in;
uniform float dt;
uniform vec2 turn;
uniform vec2 down;        // direction of gravity in the frame's axes
uniform uint seep;        // nonzero on substeps where water may seep
const float RHO0 = @RHO0@;
const float KN = @KN@, KT = @KT@, BN = @BN@, BT = @BT@;
const float DENSITY[8] = float[](@DENSITY@);
const float MU[8] = float[](@FRICTION@);

float invMass(int t, float r) {
    float a = 2.0 * r / D;
    return t == STONE ? 0.0 : 1.0 / (DENSITY[t] * a * a);
}

// The neighbour that particle i would most like to trade places with, or -1: one of the pair
// is water, they touch, and the denser one is on top.
int seepPick(int i) {
    const float RHO[8] = float[](0.0, 2.0, 1.0, 0.0, 5.0, -1.0, 0.5, 0.2);
    vec4 a = Batt[i];
    int t = typeOf(a), best = -1;
    float score = 0.4;
    vec2 p = Bpos[i].xy;
    ivec2 c = cellOf(p);
    for (int cy = max(c.y - 1, 0); cy <= min(c.y + 1, NG - 1); cy++)
        for (int j = start[cy * NG + max(c.x - 1, 0)]; j < start[cy * NG + min(c.x + 1, NG - 1) + 1]; j++) {
            int tj = typeOf(Batt[j]);
            if (tj == STONE || (tj == WATER) == (t == WATER)) continue;
            vec2 e = Bpos[j].xy - p;
            float l = length(e) + 1e-6;
            if (l > 1.08 * (a.x + Batt[j].x)) continue;
            float s = dot(e, down) / l * (RHO[t] > RHO[tj] ? 1.0 : -1.0);
            if (s > score) { score = s; best = j; }
        }
    return best;
}

// Both sides work out the same answer on their own, so the trade needs no communication.
int seepPartner(int i, int t) {
    if (seep == 0u || t == STONE) return -1;
    int j = seepPick(i);
    if (j < 0) return -1;
    uint s = hashu(uint(min(i, j)) + hashu(uint(max(i, j)) + hashu(seep)));
    return rnd(s) < @SEEP_CHANCE@ && seepPick(j) == i ? j : -1;
}

// Grains here do not spin, so one that is free to roll, touching at most two others, gets
// little grip instead.  Without this, one-grain-wide towers would balance on end.
float grip(int t, float contacts) { return MU[t] * mix(0.12, 1.0, smoothstep(2.0, @GRIP@, contacts)); }

int nh = 0, hid[HIST], old[HIST];
float hxi[HIST];

// Friction with memory: a tangential spring that stretches until it slips at the Coulomb limit.
float friction(int src, int key, float ut, float cap) {
    float xi = ut;
    for (int m = 0; m < HIST; m++) if (old[m] == key) { xi += histIn[src].xi[m]; break; }
    float f = KT * xi + BT * ut;
    if (abs(f) > cap) { f = cap * sign(f); xi = clamp(xi, -cap / KT, cap / KT); }
    if (nh < HIST) { hid[nh] = key; hxi[nh] = xi; nh++; }
    return f;
}

void main() {
    int i = int(gl_GlobalInvocationID.x);
    if (i >= count) return;
    for (int m = 0; m < HIST; m++) { hid[m] = -1; hxi[m] = 0.0; }
    vec4 att = Batt[i];
    int t = typeOf(att);
    vec2 p = Bpos[i].xy, o = Bpos[i].zw, v = vec2(0);

    int src = from[i], other = seepPartner(i, t);
    if (other >= 0) {
        vec2 q = Bpos[other].xy;
        o += q - p;
        p = q;
        v = (p - vec2(turn.x * o.x + turn.y * o.y, -turn.y * o.x + turn.x * o.y)) / dt;
    } else {
    if (t != STONE && t != WATER)
        for (int m = 0; m < HIST; m++) {
            int q = histIn[src].id[m];
            if (q >= 0) q = slot[q].x < 0 ? -1 : start[slot[q].x] + slot[q].y;
            old[m] = q;
        }

    if (t != STONE) {
        vec2 move = vec2(0), mine = p - o;
        float r = att.x, w = invMass(t, r), wet = 0.0, mu = grip(t, t == BEES ? 3.0 : att.w);
        ivec2 c = cellOf(p);
        int R = t == WATER ? 2 : 1;
        int x0 = max(c.x - R, 0), x1 = min(c.x + R, NG - 1);
        for (int cy = max(c.y - R, 0); cy <= min(c.y + R, NG - 1); cy++)
            for (int j = start[cy * NG + x0]; j < start[cy * NG + x1 + 1]; j++) {
                if (j == i) continue;
                vec4 Pj = Bpos[j];
                vec2 e = p - Pj.xy;
                float l2 = dot(e, e);
                if (l2 >= H * H) continue;
                vec4 aj = Batt[j];
                int tj = typeOf(aj);
                float l = sqrt(l2) + 1e-6;
                vec2 n = e / l, rel = mine - (Pj.xy - Pj.zw);
                float un = dot(rel, n);
                if (t == WATER && tj == WATER) {
                    float q = 1.0 - l / H;
                    move += (lam[i] + lam[j]) * (2.0 * q / (H * RHO0)) * n;     // pressure
                    move -= 0.006 * q * rel;                                    // viscosity
                    if (un < 0.0) move -= 0.05 * q * un * n;
                    continue;
                }
                float gap = r + aj.x - l;
                if (gap <= 0.0) continue;
                vec2 tan_ = vec2(-n.y, n.x);
                float share = w / (w + invMass(tj, aj.x)), ut = dot(rel, tan_);
                // The lighter of a pair takes most of the correction.  Soften lopsided pairs so
                // that a light grain among heavy ones stays inside the stability limit.
                float soft = tj == STONE ? 1.0 : min(1.0, 0.5 / max(share, 1.0 - share));
                share *= soft;
                float push = max(KN * min(gap, 0.2 * D) - BN * un, 0.0);
                move += share * push * n;
                if (t == WATER || tj == WATER) {
                    move -= share * 0.03 * ut * tan_;
                    if (tj == WATER) wet = 1.0;
                } else {
                    move -= share * friction(src, j, ut, min(mu, tj == STONE ? MU[tj] : grip(tj, aj.w)) * push) * tan_;
                    if (tj == SAND) wet = max(wet, aj.z - 0.13);
                }
            }

        // Each wall is one more contact, fixed to the frame.
        for (int k = 0; k < 4; k++) {
            vec2 n = k == 0 ? vec2(1, 0) : k == 1 ? vec2(-1, 0) : k == 2 ? vec2(0, 1) : vec2(0, -1);
            float gap = r - (dot(p, n) + LIM);
            if (gap <= 0.0) continue;
            vec2 tan_ = vec2(-n.y, n.x);
            float ut = dot(mine, tan_);
            float push = max(KN * min(gap, 0.3 * D) - BN * dot(mine, n), 0.0);
            move += push * n;
            move -= (t == WATER ? 0.01 * ut : friction(src, -2 - k, ut, mu * push)) * tan_;
        }

        if (t != BEES) att.w += (float(nh) - att.w) * 0.1;
        if (t == SAND) att.z += (wet - att.z) * min((wet > att.z ? 6.0 : 0.12) * dt, 1.0);

        p = clamp(p + move, -LIM, LIM);
        // Velocity against the room: undo only the frame's own rotation.
        v = (p - vec2(turn.x * o.x + turn.y * o.y, -turn.y * o.x + turn.x * o.y)) / dt;
    }
    }
    Apos[i] = vec4(p, o);
    Avel[i] = v;
    Aatt[i] = att;
    if (t != WATER) for (int m = 0; m < HIST; m++) { histOut[i].id[m] = hid[m]; histOut[i].xi[m] = hxi[m]; }
}
