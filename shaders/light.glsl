// Per cell: light reaching it from the lamp, and glow gathered from antigrav nearby.
layout(local_size_x = 8, local_size_y = 8) in;
layout(rgba16f, binding = 1) writeonly uniform image2D outLight;
uniform sampler2D occTex, lastLight;
uniform vec2 lamp;        // direction towards the lamp, in the frame's axes
uniform uint tick;
void main() {
    ivec2 c = ivec2(gl_GlobalInvocationID.xy);
    if (any(greaterThanEqual(c, ivec2(NG)))) return;
    vec2 uv = (vec2(c) + 0.5) / float(NG);
    uint s = hashu(uint(c.y * NG + c.x) + hashu(tick));
    float j = rnd(s), a0 = 6.2832 * rnd(s);

    // March towards the lamp, spreading out for a soft shadow.
    float depth = 0.0, seen = 1.0;
    vec2 side = vec2(-lamp.y, lamp.x) * (rnd(s) - 0.5) * 0.5;
    for (int i = 0; i < 40; i++) {
        float d = 0.8 + (float(i) + j) * 1.3;
        vec2 q = uv + (lamp + side) * d / float(NG);
        if (any(lessThan(q, vec2(0))) || any(greaterThan(q, vec2(1)))) break;
        depth += textureLod(occTex, q, 0.0).r;
    }
    float lampLight = exp(-0.14 * depth);

    float glow = 0.0, wsum = 0.0;
    for (int i = 0; i < 32; i++) {
        float r = 26.0 * (float(i) + j) / 32.0, a = a0 + 2.39996 * float(i);
        vec2 q = uv + r * vec2(cos(a), sin(a)) / float(NG);
        float w = 1.0 / (1.0 + 0.06 * r * r) * r;
        glow += w * textureLod(occTex, clamp(q, 0.0, 1.0), 0.0).b;
        wsum += w;
    }
    vec4 now = vec4(lampLight, glow / wsum, textureLod(occTex, uv, 3.0).r, 1);
    imageStore(outLight, c, mix(textureLod(lastLight, uv, 0.0), now, 0.18));   // smoothed over time
}
