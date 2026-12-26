// Draws the wall, the frame, and everything in it, in linear HDR.
out vec4 color;
uniform vec2 res, center;    // pixels, y down
uniform float scale;         // pixels per world unit
uniform vec2 rot;            // cos, sin of the frame's angle
uniform float time;
uniform sampler2D lightTex, occTex;

const float WOOD = @WOOD@;
const vec3 LAMP = normalize(vec3(-0.5, -0.75, 0.62));     // towards the lamp; fixed in the room
const vec3 GLOW = vec3(0.50, 0.42, 1.0);

vec2 toRoom(vec2 v) { return vec2(rot.x * v.x - rot.y * v.y, rot.y * v.x + rot.x * v.y); }
vec2 toFrame(vec2 v) { return vec2(rot.x * v.x + rot.y * v.y, -rot.y * v.x + rot.x * v.y); }

float hash(vec2 p) {
    uvec2 q = uvec2(ivec2(p) + 32768);
    return float(hashu(q.x + hashu(q.y)) >> 8) / 16777216.0;
}
float noise(vec2 p) {
    vec2 i = floor(p), f = p - i;
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}
float fbm(vec2 p) { return 0.53 * noise(p) + 0.27 * noise(p * 2.1 + 7.0) + 0.13 * noise(p * 4.3 + 3.0) + 0.07 * noise(p * 8.7); }

float box(vec2 p, float half_, float r) {
    vec2 q = abs(p) - half_ + r;
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}

vec3 wall(vec2 w) {          // w: room position from the frame's centre
    float pool = exp(-dot(w - vec2(-140, -260), w - vec2(-140, -260)) / 620000.0);
    vec3 c = mix(vec3(0.010, 0.012, 0.019), vec3(0.085, 0.078, 0.080), pool);
    c *= 0.90 + 0.20 * fbm(w * 0.05) ;
    float s = box(toFrame(w - vec2(16, 30)), LIM + WOOD, 8.0);
    return c * mix(0.22, 1.0, smoothstep(-24.0, 62.0, s));
}

vec3 wood(vec2 p) {          // p: frame position
    bool side = abs(p.x) > abs(p.y);
    vec2 along = side ? p.yx : p;                         // x along the plank, y across it
    float plank = (side ? 2.0 : 0.0) + (along.y > 0.0 ? 1.0 : 0.0);
    float across = (abs(along.y) - LIM) / WOOD;           // 0 inside edge, 1 outside edge
    vec2 g = vec2(along.x * 0.007, along.y * 0.10) + plank * 17.3;
    float bend = fbm(g * vec2(1.0, 0.6));
    float rings = 0.5 + 0.5 * sin(26.0 * bend + along.y * 0.35);
    float pores = noise(vec2(along.x * 0.09, along.y * 1.7) + plank * 9.0);
    vec3 c = mix(vec3(0.105, 0.042, 0.016), vec3(0.34, 0.165, 0.065), rings * 0.55 + 0.45 * bend);
    c *= 0.72 + 0.40 * pores;
    // Rounded profile, with a lip on the inside.
    float slope = across < 0.16 ? -1.1 : smoothstep(0.62, 1.0, across) * 1.5 - smoothstep(0.34, 0.16, across) * 0.35;
    vec2 outward = (side ? vec2(1, 0) : vec2(0, 1)) * sign(along.y);
    vec3 n = normalize(vec3(toRoom(outward) * slope + (pores - 0.5) * 0.10, 1.0));
    float dif = max(dot(n, LAMP), 0.0);
    vec3 h = normalize(LAMP + vec3(0, 0, 1));
    float spec = pow(max(dot(n, h), 0.0), 38.0);
    c = c * (0.28 + 1.65 * dif) + vec3(1.0, 0.86, 0.68) * spec * 0.16;
    c *= mix(0.35, 1.0, smoothstep(0.0, 1.8, abs(abs(p.x) - abs(p.y))));    // mitre joints
    return c * mix(0.5, 1.0, smoothstep(0.0, 0.05, abs(across - 0.16)));
}

vec3 panel(vec2 p, vec2 w) {  // the backing board behind the sand
    float pool = exp(-dot(w - vec2(-120, -230), w - vec2(-120, -230)) / 420000.0);
    vec3 c = mix(vec3(0.007, 0.008, 0.015), vec3(0.032, 0.036, 0.058), pool);
    c *= 0.93 + 0.14 * fbm(p * vec2(0.22, 0.22));
    // Shadow the contents throw on it.
    vec2 off = toFrame(vec2(11, 19));
    float sh = textureLod(occTex, (p - off + LIM) / (NG * CELL), 2.0).r * 0.6
             + textureLod(occTex, (p - off * 1.8 + LIM) / (NG * CELL), 3.2).r * 0.5;
    return c * exp(-1.5 * sh);
}

struct Bee { float cover; vec3 col; };
Bee bee(vec2 e, vec4 att, vec2 v, float aa) {
    // e: pixel from the bee's centre, in room axes; drawn upright, facing the way it flies.
    float dir = v.x < 0.0 ? -1.0 : 1.0;
    vec2 q = vec2(e.x * dir, e.y) / D;
    float lean = clamp(v.y * dir / 260.0, -0.6, 0.6);
    q = vec2(cos(lean) * q.x + sin(lean) * q.y, -sin(lean) * q.x + cos(lean) * q.y);
    float px = aa / D;
    Bee b = Bee(0.0, vec3(0));
    float flap = sin(time * 95.0 + att.y * 700.0);
    for (int k = 0; k < 2; k++) {
        vec2 u = q - vec2(-0.10 - 0.42 * float(k), -0.95);
        float a = 0.35 * flap + (k == 0 ? 0.25 : -0.35);
        u = vec2(cos(a) * u.x + sin(a) * u.y, -sin(a) * u.x + cos(a) * u.y);
        float s = (length(u / vec2(0.36, 0.72)) - 1.0) * 0.36;
        float m = smoothstep(px, -px, s) * 0.55;
        b.col = mix(b.col, vec3(0.75, 0.85, 1.0), m);
        b.cover = max(b.cover, m);
    }
    float body = (length(q / vec2(1.30, 0.72)) - 1.0) * 0.72;
    float head = length(q - vec2(1.15, -0.05)) - 0.46;
    float m = smoothstep(px, -px, body);
    float stripe = smoothstep(-0.25, 0.25, sin(q.x * 6.2 + 0.6));
    vec3 c = mix(vec3(0.035, 0.022, 0.012), vec3(1.0, 0.56, 0.03), stripe);
    c *= 0.65 + 0.75 * smoothstep(0.7, -0.7, q.y);
    b.col = mix(b.col, c, m);
    b.cover = max(b.cover, m);
    m = smoothstep(px, -px, head);
    b.col = mix(b.col, vec3(0.05, 0.035, 0.025), m);
    m *= smoothstep(px, -px, length(q - vec2(1.28, -0.16)) - 0.13);
    b.col = mix(b.col, vec3(0.9), m);
    b.cover = max(b.cover, smoothstep(px, -px, head));
    return b;
}

vec3 contents(vec2 p, vec2 w, float aa) {
    vec4 L = textureLod(lightTex, (p + LIM) / (NG * CELL), 0.0);
    vec3 glow = GLOW * L.g;

    float water = 0.0, foam = 0.0, rock = 0.0, bulk = 0.0, cover = 0.0;
    vec2 dWater = vec2(0), dRock = vec2(0);
    vec3 bulkCol = vec3(0), grains = vec3(0), beeCol = vec3(0);
    float beeCover = 0.0, submerged = 0.0;
    const float RW = 2.1 * D, RB = 1.15 * D;

    ivec2 c = cellOf(p);
    int x0 = max(c.x - 2, 0), x1 = min(c.x + 2, NG - 1);
    if (count > 0)
    for (int cy = max(c.y - 2, 0); cy <= min(c.y + 2, NG - 1); cy++)
        for (int j = start[cy * NG + x0]; j < start[cy * NG + x1 + 1]; j++) {
            vec4 P = Apos[j], a = Aatt[j];
            int t = typeOf(a);
            vec2 e = p - P.xy;
            float l2 = dot(e, e), seed = fract(a.y);
            if (t == WATER || t == STONE) {
                float q = 1.0 - l2 / (RW * RW);
                if (q <= 0.0) continue;
                float f = q * q * q;
                vec2 g = -6.0 * q * q * e / (RW * RW);
                if (t == WATER) { water += f; dWater += g; foam += f * a.z; }
                else { rock += f; dRock += g; }
                continue;
            }
            if (t == EMPTY) continue;
            if (t == BEES) {
                Bee b = bee(toRoom(e), a, toRoom(Avel[j]), aa);
                beeCol = mix(beeCol, b.col, b.cover);
                beeCover = max(beeCover, b.cover);
                continue;
            }
            // Moving grains are drawn as short streaks: 1/120 s of motion blur.
            vec2 trail = -(P.xy - P.zw) * (@SUBRATE@ / 120.0);
            float len = length(trail), reach = 1.4 * D;
            if (len > reach) { trail *= reach / len; len = reach; }
            vec2 s = e - trail * (len > 0.05 * D ? clamp(dot(e, trail) / (len * len), 0.0, 1.0) : 0.0);
            float r = a.x * 1.05, d = length(s);
            float body = 1.0 - l2 / (RB * RB);
            if (d > r + aa && body <= 0.0) continue;

            vec2 nn = toRoom(s) / r;
            vec3 n = vec3(nn, sqrt(max(1.0 - dot(nn, nn), 0.04)));
            float dif = max(dot(n, LAMP), 0.0);
            vec3 col, lamp = vec3(1.0, 0.93, 0.82) * L.r;
            if (t == SAND) {
                col = mix(vec3(0.50, 0.30, 0.125), vec3(0.80, 0.58, 0.30), seed);
                if (seed > 0.93) col = vec3(0.24, 0.13, 0.07);
                if (seed < 0.05) col = vec3(0.92, 0.80, 0.62);
                col *= mix(vec3(1), vec3(0.40, 0.34, 0.30), a.z);
                col *= 0.16 + 0.30 * L.r + 1.15 * dif * lamp;
                col += lamp * a.z * 0.35 * pow(max(dot(n, normalize(LAMP + vec3(0, 0, 1))), 0.0), 24.0);
            } else if (t == GOLD) {
                // Each flake has its own facing, so it flashes as the frame turns.
                float ph = seed * 6.2832 * 13.0 + atan(rot.y, rot.x);
                vec3 m = normalize(n + 0.75 * vec3(cos(ph), sin(ph), 0.0));
                float refl = 0.5 + 0.5 * dot(m, LAMP);
                col = vec3(1.0, 0.60, 0.13) * (0.10 + 0.95 * refl * refl * (0.25 + 0.75 * L.r));
                col += vec3(1.0, 0.80, 0.42) * pow(max(dot(m, normalize(LAMP + vec3(0, 0, 1))), 0.0), 30.0) * 1.3 * L.r;
                float tw = pow(0.5 + 0.5 * sin(ph * 3.0 + time * (1.0 + 2.0 * fract(seed * 91.7))), 120.0);
                col += vec3(1.0, 0.86, 0.55) * 7.0 * tw * step(0.72, fract(seed * 37.3)) * (0.2 + 0.8 * L.r);
            } else if (t == ANTIGRAV) {
                float pulse = 0.85 + 0.15 * sin(time * 2.2 + seed * 6.2832);
                col = mix(GLOW, vec3(1.0, 0.98, 1.15), n.z * n.z) * (0.45 + 0.75 * n.z) * pulse;
            } else {
                col = vec3(0.80, 0.83, 0.88) * (0.95 + 0.08 * seed);
                col *= 0.24 + 0.22 * L.r + 0.85 * smoothstep(-0.2, 1.0, dot(n, LAMP)) * lamp;
            }
            if (t != ANTIGRAV) col += glow * (t == STYROFOAM ? 0.9 : 0.55) * (0.5 + 0.5 * n.z);
            if (body > 0.0) { bulk += body * body; bulkCol += body * body * col; }
            float k = smoothstep(aa, -aa, d - r) * (r / (r + 0.35 * len));
            grains += k * col;
            cover += k;
        }

    // Backing board, seen through water where there is any.
    float wet = smoothstep(0.75, 0.75 + 1.1 * max(aa / D, 0.12), water);
    vec2 bend = vec2(0);
    vec3 wn = vec3(0, 0, 1);
    if (wet > 0.0) {
        float thin = smoothstep(4.0, 1.0, water);
        vec2 ripple = vec2(noise(w * 0.035 + vec2(time * 0.7, 0)), noise(w * 0.035 + vec2(9, time * 0.6))) - 0.5;
        wn = normalize(vec3(-toRoom(dWater) * D * 0.55 * thin + ripple * 0.35, 1.0));
        bend = toFrame(-wn.xy) * 16.0;
    }
    vec3 col = panel(p + bend, w + toRoom(bend));
    col += glow * 0.35;

    if (wet > 0.0) {
        float sky = L.r;
        vec3 body = mix(vec3(0.010, 0.060, 0.165), vec3(0.040, 0.23, 0.42), sky * sky);
        // Caustics: shafts of light that lean with the lamp and drift, strongest near the surface.
        float along = dot(w, vec2(-LAMP.y, LAMP.x)), down_ = -dot(w, LAMP.xy);
        float a1 = noise(vec2(along * 0.050 + time * 0.35, down_ * 0.008)),
              a2 = noise(vec2(along * 0.085 - time * 0.45, down_ * 0.011 + 5.0));
        body *= 0.86 + 0.55 * a1 * a2 * (0.4 + sky);
        body += vec3(0.05, 0.16, 0.19) * pow(a1 * a2, 2.0) * sky;
        body += glow * 0.45;
        float edge = smoothstep(2.1, 0.75, water);                    // the skin of the water
        float up = clamp(dot(normalize(-toRoom(dWater) + 1e-5), normalize(LAMP.xy)), 0.0, 1.0);
        vec3 h = normalize(LAMP + vec3(0, 0, 1));
        float spec = pow(max(dot(wn, h), 0.0), 42.0);
        body += vec3(0.55, 0.85, 1.0) * edge * (0.10 + 0.75 * up * up) * (0.3 + 0.7 * sky);
        body += vec3(1.0, 0.97, 0.9) * spec * edge * 0.9 * sky;
        float f = clamp(foam / max(water, 1e-3), 0.0, 1.0);
        body = mix(body, vec3(0.78, 0.88, 0.94) * (0.35 + 0.75 * sky), smoothstep(0.12, 0.8, f) * 0.85);
        col = mix(col, col * 0.30 + body, wet);
        submerged = wet;
    }

    float rk = smoothstep(0.75, 0.75 + 1.1 * max(aa / D, 0.12), rock);
    if (rk > 0.0) {
        float thin = smoothstep(4.2, 0.9, rock);
        float n0 = fbm(p * 0.11), e1 = 1.6;
        vec2 bump = vec2(fbm((p + vec2(e1, 0)) * 0.11) - n0, fbm((p + vec2(0, e1)) * 0.11) - n0) * 9.0;
        vec3 n = normalize(vec3(toRoom(-dRock * D * 0.75 * thin - bump), 1.0));
        vec3 base = mix(vec3(0.10, 0.105, 0.115), vec3(0.27, 0.27, 0.275), smoothstep(0.25, 0.75, n0));
        base *= 0.80 + 0.35 * noise(p * 0.9);
        float lampLight = mix(L.r, 1.0, 0.35);      // solid rock is lit from the front too
        col = mix(col, base * (0.20 + 1.35 * max(dot(n, LAMP), 0.0) * lampLight) + glow * 0.35 * base * 3.0, rk);
    }

    if (bulk > 0.0) {
        vec3 back = bulkCol / bulk * 0.50;
        col = mix(col, back, smoothstep(0.35, 0.95, bulk));
    }
    if (cover > 0.0) {
        vec3 g = grains / cover;
        if (submerged > 0.0) g = mix(g, g * vec3(0.42, 0.72, 0.86) + vec3(0.0, 0.015, 0.035), submerged * 0.8);
        col = mix(col, g, min(cover, 1.0));
    }
    return mix(col, beeCol * (0.35 + 0.75 * L.r) + glow * 0.4 * beeCol, beeCover);
}

void main() {
    vec2 px = vec2(gl_FragCoord.x, res.y - gl_FragCoord.y);
    vec2 w = (px - center) / scale, p = toFrame(w);
    float aa = 0.75 / scale;
    float outer = box(p, LIM + WOOD, 5.0), inner = max(abs(p.x), abs(p.y)) - LIM;
    vec3 c = vec3(0);
    float a = smoothstep(aa, -aa, outer);
    if (a < 1.0) c = wall(w);
    if (a > 0.0) {
        float in_ = smoothstep(aa, -aa, inner);
        vec3 f = vec3(0);
        if (in_ < 1.0) f = wood(p);
        if (in_ > 0.0) {
            vec3 k = contents(clamp(p, -LIM, LIM), w, aa);
            // The frame's inside edge shades the contents, most on the side of the lamp.
            vec2 lp = toFrame(LAMP.xy);
            float dx = lp.x < 0.0 ? p.x + LIM : LIM - p.x, dy = lp.y < 0.0 ? p.y + LIM : LIM - p.y;
            k *= mix(0.35, 1.0, smoothstep(-2.0, 26.0 * abs(lp.x) + 4.0, dx) * smoothstep(-2.0, 26.0 * abs(lp.y) + 4.0, dy));
            // Glass: broad reflections that stay put in the room while the frame turns.
            float s = w.x * 0.80 + w.y * 0.60;
            float streak = smoothstep(-300.0, -285.0, s) * smoothstep(-150.0, -165.0, s)
                         + 0.6 * smoothstep(-120.0, -112.0, s) * smoothstep(-80.0, -88.0, s);
            k += vec3(0.80, 0.90, 1.0) * 0.011 * streak * smoothstep(420.0, -380.0, w.y);
            f = mix(f, k, in_);
        }
        c = mix(c, f, a);
    }
    color = vec4(max(c, 0.0), 1);
}
