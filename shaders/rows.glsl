// Prefix sum of the cell counts: one workgroup per row, scanned in shared memory.
layout(local_size_x = @SCAN@) in;
shared int s[@SCAN@];
void main() {
    int x = int(gl_LocalInvocationID.x), y = int(gl_WorkGroupID.y), k = y * NG + x;
    bool on = x < NG;
    int own = on ? cnt[k] : 0;
    s[x] = own;
    barrier();
    for (int step_ = 1; step_ < @SCAN@; step_ <<= 1) {
        int add = x >= step_ ? s[x - step_] : 0;
        barrier();
        s[x] += add;
        barrier();
    }
    if (on) { start[k] = s[x] - own; cnt[k] = 0; }
    if (x == NG - 1) row[y] = s[x];
}
