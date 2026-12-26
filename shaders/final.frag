#version 430
// Tone mapping, bloom, brush ring, and the interface on top.
out vec4 color;
uniform sampler2D scene, bloom, ui;
uniform vec2 res, uiSize;
uniform vec4 brush;       // x, y, radius in pixels; 0 radius hides it
uniform vec3 brushColor;
float hash(vec2 p) { return fract(52.9829189 * fract(dot(p, vec2(0.06711056, 0.00583715)))); }
void main() {
    vec2 uv = gl_FragCoord.xy / res, px = vec2(gl_FragCoord.x, res.y - gl_FragCoord.y);
    vec3 c = texture(scene, uv).rgb + 0.55 * texture(bloom, uv).rgb;
    vec2 v = (uv - 0.5) * vec2(res.x / res.y, 1.0);
    c *= 1.0 - 0.38 * smoothstep(0.35, 0.95, length(v));
    c *= 1.35;
    c = clamp(c * (2.51 * c + 0.03) / (c * (2.43 * c + 0.59) + 0.14), 0.0, 1.0);
    c = pow(c, vec3(1.0 / 2.2));
    if (brush.z > 0.0) {
        float d = abs(distance(px, brush.xy) - brush.z);
        c = mix(c, vec3(0), 0.35 * smoothstep(2.6, 1.0, d));
        c = mix(c, brushColor, 0.95 * smoothstep(1.5, 0.4, d));
    }
    if (px.x < uiSize.x && px.y < uiSize.y) {
        vec4 u = texelFetch(ui, ivec2(px), 0);
        c = mix(c, u.rgb, u.a);
    }
    color = vec4(c + (hash(gl_FragCoord.xy) - 0.5) / 255.0, 1);
}
