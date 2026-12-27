/* framecmp: picture comparison of the recomp against an emulator, by best-matching frame.
 *
 *   cc -O2 -o framecmp tools/oracle/framecmp.c
 *   framecmp RECOMP_PREFIX EMU_DIR FROM TO STEP WIN
 *
 * RECOMP_PREFIX: gh-verify screenshots, GH_SHOT_PATH=P with GH_SHOT_EVERY/_FROM
 * (P.FRAME.ppm). EMU_DIR: snesref SNESREF_FRAME_DUMP_DIR output (frame_NNNNNN.raw, 256x224
 * BGRX). For each recomp frame FROM, FROM+STEP, ... below TO, prints the emulator frame within
 * +-WIN with the fewest differing pixels (any channel off by more than 24) as
 * "frame:offset:share", then the mean share. The two sides do not run in lockstep
 * (docs/status/2026-12-20-timing.md), hence the search. Same-run baseline: about 0.2 %.
 */
#include <stdio.h>
#include <stdlib.h>

enum { W = 256, H = 224 };
static unsigned char R[W * H * 3], B[W * H * 4];

static int read_tail(const char *path, unsigned char *buf, size_t n)
{
    FILE *f = fopen(path, "rb");
    if (!f) return 0;
    int ok = fseek(f, -(long)n, SEEK_END) == 0 && fread(buf, 1, n, f) == n;
    fclose(f);
    return ok;
}

int main(int argc, char **argv)
{
    if (argc != 7) {
        fprintf(stderr, "usage: framecmp RECOMP_PREFIX EMU_DIR FROM TO STEP WIN\n");
        return 2;
    }
    const char *rp = argv[1], *ed = argv[2];
    long from = atol(argv[3]), to = atol(argv[4]), step = atol(argv[5]), win = atol(argv[6]);
    double total = 0;
    int count = 0;
    char path[1024];
    for (long f = from; f < to; f += step) {
        snprintf(path, sizeof path, "%s.%07ld.ppm", rp, f);
        if (!read_tail(path, R, sizeof R)) continue;
        double best = 2;
        long best_g = 0;
        for (long g = f - win; g <= f + win; g++) {
            snprintf(path, sizeof path, "%s/frame_%06ld.raw", ed, g);
            if (!read_tail(path, B, sizeof B)) continue;
            long d = 0;
            for (int i = 0; i < W * H; i++) {
                int dr = abs(R[i * 3] - B[i * 4 + 2]), dg = abs(R[i * 3 + 1] - B[i * 4 + 1]),
                    db = abs(R[i * 3 + 2] - B[i * 4]);
                d += dr > 24 || dg > 24 || db > 24;
            }
            double share = d / (double)(W * H);
            if (share < best) { best = share; best_g = g; }
        }
        if (best > 1) continue; /* no emulator frame in the window */
        printf("%ld:%+ld:%.2f%% ", f, best_g - f, best * 100);
        total += best;
        count++;
    }
    printf("\nmean %.2f%% over %d frames\n", count ? total / count * 100 : 0, count);
    return 0;
}
