// Move every particle freely, turn it into the frame's new axes, count it into its cell.
layout(local_size_x = 64) in;
uniform float dt;
uniform vec2 grav;        // in the frame's axes
uniform vec2 turn;        // cos, sin of this substep's frame rotation
uniform uint tick;

const float GSIGN[8] = float[](@GRAVITY_SIGN@);
const float DRAG[8] = float[](@AIR_DRAG@);

// Bees hold themselves up and chase a wandering heading.
vec2 beeThrust(uint i, vec2 x, vec2 v) {
    uint s = hashu(i + tick * 7919u);
    float a = Aatt[i].w + (rnd(s) - 0.5) * 0.12;
    vec2 want = vec2(cos(a), sin(a));
    if (max(abs(x.x), abs(x.y)) > 0.86 * LIM) {
        vec2 home = -normalize(x);
        a += 0.005 * sign(want.x * home.y - want.y * home.x);
    }
    Aatt[i].w = a;
    vec2 f = (want * 210.0 - v) * 9.0;
    float top = 1.6 * length(grav), m = length(f);
    return m > top ? f * (top / m) : f;
}

void main() {
    uint i = gl_GlobalInvocationID.x;
    if (i >= count) return;
    int t = typeOf(Aatt[i]);
    if (t == EMPTY) { slot[i] = ivec2(-1); return; }      // dropped by the sort
    vec2 x = Apos[i].xy, y = x;
    if (t != STONE) {
        vec2 v = Avel[i] + dt * GSIGN[t] * grav;
        if (t == BEES) v += dt * beeThrust(i, x, v);
        v /= 1.0 + dt * DRAG[t];
        float vmax = 0.35 * D / dt, sp = length(v);
        if (sp > vmax) v *= vmax / sp;
        y = x + dt * v;
        y = vec2(turn.x * y.x + turn.y * y.y, -turn.y * y.x + turn.x * y.y);
        y = clamp(y, -LIM, LIM);
    }
    Apos[i] = vec4(y, x);
    ivec2 c = cellOf(y);
    int k = c.y * NG + c.x;
    slot[i] = ivec2(k, atomicAdd(cnt[k], 1));
}
