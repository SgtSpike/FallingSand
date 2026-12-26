layout(local_size_x = 64) in;
void main() {
    int k = int(gl_GlobalInvocationID.x);
    if (k < NG * NG) start[k] += row[k / NG];
}
