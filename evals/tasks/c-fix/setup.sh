#!/usr/bin/env bash
set -e
cat > stats.c <<'EOF'
#include <stdio.h>
int main(int argc, char **argv) {
    FILE *f = fopen(argv[1], "r");
    int nums[100], n = 0, x;
    while (fscanf(f, "%d", &x) == 1) nums[n++] = x;
    long sum = 0; int max = 0;
    for (int i = 0; i <= n; i++) { sum += nums[i]; if (nums[i] > max) max = nums[i]; }
    printf("sum=%ld max=%d\n", sum, max)
    return 0;
}
EOF
printf 'stats: stats.c\n\tcc -O2 -o stats stats.c\n' > Makefile
printf '5\n-3\n12\n7\n' > data.txt
