// Write each particle to its sorted place.  Contact memory stays put; solve finds it by `from`.
layout(local_size_x = 64) in;
void main() {
    uint i = gl_GlobalInvocationID.x;
    if (i >= count || slot[i].x < 0) return;
    int k = start[slot[i].x] + slot[i].y;
    Bpos[k] = Apos[i];
    Batt[k] = Aatt[i];
    from[k] = int(i);
}
