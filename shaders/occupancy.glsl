// How much matter, water, and glow each cell holds; the lighting is computed from this.
layout(local_size_x = 8, local_size_y = 8) in;
layout(rgba16f, binding = 0) writeonly uniform image2D occ;
const float OPAQUE[8] = float[](0.0, 1.0, 0.16, 1.0, 1.0, 0.15, 0.3, 0.75);
void main() {
    ivec2 c = ivec2(gl_GlobalInvocationID.xy);
    if (any(greaterThanEqual(c, ivec2(NG)))) return;
    vec3 s = vec3(0);
    int k = c.y * NG + c.x;
    if (count > 0)
        for (int j = start[k]; j < start[k + 1]; j++) {
            vec4 a = Aatt[j];
            int t = typeOf(a);
            float area = 3.1416 * a.x * a.x / (CELL * CELL);
            s += area * vec3(OPAQUE[t], t == WATER ? 1.0 : 0.0, t == ANTIGRAV ? 1.0 : 0.0);
        }
    imageStore(occ, c, vec4(s, 1));
}
