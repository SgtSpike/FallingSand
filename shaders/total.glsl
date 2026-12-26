// Prefix sum of the row totals.
layout(local_size_x = @SCAN@) in;
shared int s[@SCAN@];
void main() {
    int x = int(gl_LocalInvocationID.x);
    int own = x < NG ? row[x] : 0;
    s[x] = own;
    barrier();
    for (int step_ = 1; step_ < @SCAN@; step_ <<= 1) {
        int add = x >= step_ ? s[x - step_] : 0;
        barrier();
        s[x] += add;
        barrier();
    }
    if (x < NG) row[x] = s[x] - own;
    if (x == NG - 1) { row[NG] = s[x]; start[NG * NG] = s[x]; }
}
