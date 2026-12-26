layout(local_size_x = 64) in;
uniform vec2 a, b;
uniform float radius;
void main() {
    uint i = gl_GlobalInvocationID.x;
    if (i >= count) return;
    vec2 ab = b - a, q = Apos[i].xy;
    if (distance(q, a + ab * clamp(dot(q - a, ab) / (dot(ab, ab) + 1e-9), 0.0, 1.0)) <= radius) Aatt[i].y = 0.0;
}
