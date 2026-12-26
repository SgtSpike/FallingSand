#version 430
// One step of the bloom chain: shrink (13-tap) or grow (tent), at half or double size.
out vec4 color;
uniform sampler2D src;
uniform vec2 size;        // of the target
uniform int mode;         // 0: shrink and keep only bright light, 1: shrink, 2: grow
void main() {
    vec2 uv = gl_FragCoord.xy / size, t = 1.0 / vec2(textureSize(src, 0));
    vec3 c = vec3(0);
    if (mode == 2) {
        for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++)
            c += texture(src, uv + vec2(x, y) * t).rgb * float((2 - abs(x)) * (2 - abs(y))) / 16.0;
    } else {
        for (int y = -1; y <= 1; y += 2) for (int x = -1; x <= 1; x += 2) {
            vec3 s = texture(src, uv + vec2(x, y) * t).rgb;
            if (mode == 0) { float l = max(s.r, max(s.g, s.b)); s *= smoothstep(0.75, 1.6, l); s = min(s, vec3(6)); }
            c += s * 0.25;
        }
    }
    color = vec4(c, 1);
}
