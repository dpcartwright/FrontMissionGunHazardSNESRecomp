/* Native verifier for browser sessions.
 *
 *   gh-verify ROM SESSION_DIR...       replay a session chain from power-on
 *   gh-verify ROM --trace N            print the checkpoint hash every 60
 *                                          frames of a fixed pad trace (parity
 *                                          with the wasm build: web/tools/parity.mjs)
 *
 * A session chain is the directories the server wrote (web/server/serve.py),
 * oldest first: each holds inputs.bin (one little-endian u16 pad word a
 * frame, starting at meta.json's start_frame) and checks.txt ("FRAME HASH"
 * lines the browser computed after that frame). The verifier boots the same
 * core the browser ran, feeds the words, and compares every checkpoint.
 * Per-session QoL settings (meta.json flags, read with meta_flag) come with the
 * first Gun Hazard QoL feature; none exist yet.
 * A session may declare state corrections: meta.json "poke_add": "F:ADDR:DELTA[,...]" (the
 * runtime's GH_POKE_ADD, port/src/game_rtl.c: add DELTA to the 16-bit WRAM word at ADDR after
 * frame F, counted from power-on, so a GH_LOAD_SNAP resume applies them too). Only the TAS gates
 * past 51,874 use them (docs/research/09): counters the re-timing's inserted frames advanced. The
 * environment's GH_POKE_ADD (the runtime's, process frames), when set, wins.
 * meta.json "allow_opposing": "1" plays Left+Right / Up+Down as given (SNESRECOMP_ALLOW_OPPOSING,
 * patch 0013) instead of cancelling them: BizHawk passes them through and movie 3180M holds them
 * on 10 frames. Sessions recorded in the page never set it (the page's core cancels them).
 * meta.json "hdma_v087": "PHASE" selects bsnes v087's HDMA overhead (SNESRECOMP_HDMA_V087, patch 0014)
 * for TAS sessions re-timed against the v087 reference; page sessions never set it.
 * Exit 0 = every checkpoint matched; 2 = mismatch; 1 = usage/IO.
 *
 * --script OUT additionally writes the chain's input in the form
 * tools/bk2_to_input.py emits ("<frame> BUTTONS" on change, frames
 * 1-based), for the desktop build's --input-script (not its command-style
 * --script). The desktop then matches this core's WRAM frame for frame.
 *
 * Diagnostics (environment):
 *   GH_TRACE_EVERY=K     --trace hash every K frames (default 60)
 *   GH_DUMP_FRAME=F      with GH_DUMP_PATH=P: sim_dump() after frame F
 *   GH_DUMP_EVERY=K      with GH_DUMP_PATH=P: sim_dump() every K frames, to P.FRAME
 *                            (from frame GH_DUMP_FROM on, default 0)
 *   GH_DUMP_REC=P        low WRAM as dump116 records (tools/oracle/bh_cmp.py) appended to one
 *                            file P, after every frame f >= GH_DUMP_FROM with f % GH_DUMP_REC_EVERY
 *                            (default 4) == GH_DUMP_REC_PHASE (default 0); GH_DUMP_REC_LEN bytes
 *                            (default 8192)
 *   GH_STOP_FRAME=F      end either mode after frame F
 *   GH_WRITE_CHECKS=P    "FRAME HASH" every 60th frame to P: the checks.txt of a
 *                            synthetic session, written by a reference build
 *   GH_PIXEL_TRACE=P     "FRAME PIXELHASH" for every frame to P
 *   GH_SHOT_EVERY=K      with GH_SHOT_PATH=P: the picture every K frames, to P.FRAME.ppm
 *                            (from frame GH_SHOT_FROM on, default 0)
 *   GH_WAV=P             the audio, 48 kHz 16-bit stereo WAV
 *   GH_VRAM_LOG=LO:HI:P  every VRAM byte write with LO <= byte address < HI (hex), to P:
 *                            "frame vline src addr value [dma source]" (src cpu/dma/hdma)
 *   GH_LOAD_SNAP=P       start from page snapshot P (resume.snap, states/slotN.snap) at
 *                            its frame instead of power-on; earlier sessions are skipped
 *   GH_APU_OFFSETS=L     per-session start value of the APU re-anchor offset ("-" keep,
 *                            "f" fresh page, or a number), for chains recorded before patch
 *                            0008; the run ends by printing "apu offset N"
 *   GH_SAVE_SNAP=F:P     write a page-format snapshot after frame F to P
 *   GH_SELF_RELOAD=F     save and load straight back into the same core after frame F
 *   GH_POKE=F-T:ADDR:VAL write WRAM byte ADDR (hex, 0-1FFFF) = VAL after frames F..T;
 *                            comma-separated, up to 16
 *   GH_PPU_FLAGS=N       kPpuRenderFlags_* (1 = span renderer, the default) */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "sim.h"
#include "common_cpu_infra.h" /* g_snes */
#include "common_rtl.h"
#include "snes/snes.h"
#include "snes/dma.h"
#include "snes/ppu.h"

static uint8_t *read_file(const char *path, size_t *len)
{
    FILE *f = fopen(path, "rb");
    if (!f) return NULL;
    fseek(f, 0, SEEK_END);
    long n = ftell(f);
    fseek(f, 0, SEEK_SET);
    uint8_t *buf = malloc(n > 0 ? (size_t)n : 1);
    if (buf && n > 0 && fread(buf, 1, (size_t)n, f) != (size_t)n) { free(buf); buf = NULL; }
    fclose(f);
    if (buf) *len = (size_t)n;
    return buf;
}

static long meta_long(const char *dir, const char *key, long missing)
{
    char path[1024];
    snprintf(path, sizeof path, "%s/meta.json", dir);
    size_t n = 0;
    char *s = (char *)read_file(path, &n);
    if (!s) return missing;
    s = realloc(s, n + 1);
    s[n] = 0;
    char quoted[64];
    snprintf(quoted, sizeof quoted, "\"%s\"", key);
    char *p = strstr(s, quoted);
    long v = missing;
    if (p && (p = strchr(p, ':'))) {
        char *end;
        long parsed = strtol(p + 1, &end, 10);
        if (end != p + 1) v = parsed; /* "null" and the like keep MISSING */
    }
    free(s);
    return v;
}

/* 1 for a JSON true, else 0 (false, null, missing). */
static __attribute__((unused)) int meta_flag(const char *dir, const char *key)
{
    char path[1024];
    snprintf(path, sizeof path, "%s/meta.json", dir);
    size_t n = 0;
    char *s = (char *)read_file(path, &n);
    if (!s) return 0;
    s = realloc(s, n + 1);
    s[n] = 0;
    char quoted[64];
    snprintf(quoted, sizeof quoted, "\"%s\"", key);
    char *p = strstr(s, quoted);
    int v = 0;
    if (p && (p = strchr(p + strlen(quoted), ':'))) {
        p++;
        while (*p == ' ' || *p == '\t' || *p == '\n') p++;
        v = !strncmp(p, "true", 4);
    }
    free(s);
    return v;
}

/* A JSON string value from meta.json into OUT (empty when missing). */
static void meta_str(const char *dir, const char *key, char *out, size_t cap)
{
    char path[1024];
    snprintf(path, sizeof path, "%s/meta.json", dir);
    out[0] = 0;
    size_t n = 0;
    char *s = (char *)read_file(path, &n);
    if (!s) return;
    s = realloc(s, n + 1);
    s[n] = 0;
    char quoted[64];
    snprintf(quoted, sizeof quoted, "\"%s\"", key);
    char *p = strstr(s, quoted);
    if (p && (p = strchr(p + strlen(quoted), ':')) && (p = strchr(p, '"'))) {
        char *end = strchr(++p, '"');
        if (end && (size_t)(end - p) < cap) { memcpy(out, p, (size_t)(end - p)); out[end - p] = 0; }
    }
    free(s);
}

typedef struct { uint32_t frame; char hash[17]; } Check;

static long g_dump_frame = -1, g_stop_frame = -1;
static const char *g_dump_path;

/* After each frame: the optional dump; returns 1 when the run should stop. */
static FILE *g_pix_trace;
static FILE *g_write_checks;
static long g_shot_every, g_shot_from;
static const char *g_shot_path;
/* GH_POKE="FROM-TO:ADDR:VALUE[,...]" (hex ADDR/VALUE): after each frame in
 * [FROM, TO], write WRAM[ADDR] = VALUE. Same pokes on both builds keep a
 * differential comparison valid. */
typedef struct { long from, to; uint32_t addr; uint8_t value; } Poke;
typedef struct { long frame; uint32_t addr; int delta; } PokeAdd;
static PokeAdd *g_padd;  /* session poke_add, absolute frames */
static int g_npadd;
static Poke g_pokes[16];
static int g_npokes;

static void parse_pokes(const char *spec)
{
    while (spec && *spec && g_npokes < 16) {
        Poke p;
        unsigned addr, value;
        if (sscanf(spec, "%ld-%ld:%x:%x", &p.from, &p.to, &addr, &value) != 4) {
            fprintf(stderr, "bad GH_POKE entry at '%s'\n", spec);
            exit(1);
        }
        p.addr = addr;
        p.value = (uint8_t)value;
        g_pokes[g_npokes++] = p;
        spec = strchr(spec, ',');
        if (spec) spec++;
    }
}

static void write_shot(long frame)
{
    char path[1024];
    snprintf(path, sizeof path, "%s.%07ld.ppm", g_shot_path, frame);
    FILE *f = fopen(path, "wb");
    if (!f) { fprintf(stderr, "cannot write %s\n", path); return; }
    fprintf(f, "P6\n%d %d\n255\n", SIM_WIDTH, SIM_HEIGHT);
    const uint8_t *px = sim_pixels();
    for (int i = 0; i < SIM_WIDTH * SIM_HEIGHT; i++) {
        const uint8_t rgb[3] = {px[i * 4 + 2], px[i * 4 + 1], px[i * 4]}; /* B,G,R,x */
        fwrite(rgb, 1, 3, f);
    }
    fclose(f);
}
static long g_dump_every, g_dump_from;
static FILE *g_dump_rec;
static long g_rec_every, g_rec_phase, g_rec_len;

/* FNV-1a 64 of the picture, for renderer comparisons (GH_PIXEL_TRACE). */
static uint64_t pixel_hash(void)
{
    const uint8_t *p = sim_pixels();
    uint64_t h = 0xcbf29ce484222325ull;
    for (size_t i = 0; i < (size_t)SIM_HEIGHT * SIM_PITCH; i++) {
        h ^= p[i];
        h *= 0x100000001b3ull;
    }
    return h;
}

/* GH_VRAM_LOG */
static FILE *g_vram_log;
static uint32_t g_vram_lo, g_vram_hi;

static void vram_log(uint32_t byte_addr, uint8_t value)
{
    if (byte_addr < g_vram_lo || byte_addr >= g_vram_hi) return;
    static const char *const kSrc[] = {"cpu", "dma", "hdma", "replay"};
    fprintf(g_vram_log, "%u %u %s %05X %02X", sim_frame_count(), g_snes ? g_snes->vPos : 0,
            kSrc[g_ppu_wlog_src & 3], byte_addr, value);
    if (g_ppu_wlog_src == kPpuWlogDma && g_snes)
        for (int c = 0; c < 8; c++)
            if (g_snes->dma->channel[c].dmaActive) {
                fprintf(g_vram_log, " %02X:%04X", g_snes->dma->channel[c].aBank,
                        g_snes->dma->channel[c].aAdr);
                break;
            }
    fputc('\n', g_vram_log);
}

/* GH_WAV: PCM appended as produced; the header is written at exit. */
static FILE *g_wav;
static uint32_t g_wav_frames;

static void wav_header(void)
{
    if (!g_wav) return;
    uint32_t data = g_wav_frames * 4, rate = 48000;
    uint8_t h[44] = {'R', 'I', 'F', 'F', 0, 0, 0, 0, 'W', 'A', 'V', 'E', 'f', 'm', 't', ' ',
                     16, 0, 0, 0, 1, 0, 2, 0, 0, 0, 0, 0, 0, 0, 0, 0, 4, 0, 16, 0,
                     'd', 'a', 't', 'a', 0, 0, 0, 0};
    uint32_t riff = data + 36, bps = rate * 4;
    memcpy(h + 4, &riff, 4);
    memcpy(h + 24, &rate, 4);
    memcpy(h + 28, &bps, 4);
    memcpy(h + 40, &data, 4);
    fseek(g_wav, 0, SEEK_SET);
    fwrite(h, 1, sizeof h, g_wav);
    fclose(g_wav);
    g_wav = NULL;
}

static void take_audio(int16_t *buf, int cap)
{
    int n = sim_audio(buf, cap);
    if (g_wav && n > 0) {
        fwrite(buf, 4, (size_t)n, g_wav);
        g_wav_frames += (uint32_t)n;
    }
}

/* GH_SAVE_SNAP=F:P writes a page-format snapshot after frame F; GH_SELF_RELOAD=F saves
 * and loads it straight back into the running core (load-path diagnostics). */
static long g_save_frame = -1, g_reload_frame = -1;
static const char *g_save_path;

static int after_frame(void)
{
    long f = (long)sim_frame_count();
    /* First, as the runtime's GH_POKE_ADD did at the frame's end: snapshots and hashes see it. */
    for (int i = 0; i < g_npadd; i++)
        if (g_padd[i].frame == f) sim_poke_add16(g_padd[i].addr, g_padd[i].delta);
    if (f == g_save_frame || f == g_reload_frame) {
        size_t cap = sim_save_bound(), n;
        uint8_t *buf = malloc(cap);
        n = buf ? sim_save(buf, cap) : 0;
        if (n && f == g_save_frame) {
            FILE *o = fopen(g_save_path, "wb");
            if (!o || fwrite(buf, 1, n, o) != n) fprintf(stderr, "cannot write %s\n", g_save_path);
            if (o) fclose(o);
        }
        if (n && f == g_reload_frame && sim_load(buf, n) != 0) fprintf(stderr, "self reload failed\n");
        free(buf);
    }
    for (int i = 0; i < g_npokes; i++)
        if (f >= g_pokes[i].from && f <= g_pokes[i].to) sim_poke(g_pokes[i].addr, g_pokes[i].value);
    if (g_shot_every > 0 && g_shot_path && f >= g_shot_from && f % g_shot_every == 0) write_shot(f);
    if (g_write_checks && f % 60 == 0) fprintf(g_write_checks, "%ld %s\n", f, sim_hash_hex());
    if (g_pix_trace) fprintf(g_pix_trace, "%ld %016llx\n", f, (unsigned long long)pixel_hash());
    if (f == g_dump_frame && g_dump_path && sim_dump(g_dump_path) != 0)
        fprintf(stderr, "cannot write %s\n", g_dump_path);
    if (g_dump_every > 0 && g_dump_path && f >= g_dump_from && f % g_dump_every == 0) {
        char path[1024];
        snprintf(path, sizeof path, "%s.%07ld", g_dump_path, f);
        if (sim_dump(path) != 0) fprintf(stderr, "cannot write %s\n", path);
    }
    if (g_dump_rec && f >= g_dump_from && f % g_rec_every == g_rec_phase &&
        sim_dump_record(g_dump_rec, f, (size_t)g_rec_len) != 0)
        fprintf(stderr, "cannot write a GH_DUMP_REC record\n");
    return g_stop_frame >= 0 && f >= g_stop_frame;
}

static long env_long(const char *name, long dflt)
{
    const char *v = getenv(name);
    return v && *v ? strtol(v, NULL, 10) : dflt;
}

static const char *kNames[12] = {"B", "Y", "Select", "Start", "Up", "Down",
                                 "Left", "Right", "A", "X", "L", "R"};

static void script_line(FILE *f, uint32_t frame, uint16_t pad)
{
    fprintf(f, "%u ", frame);
    if (!pad) { fputs("-\n", f); return; }
    int first = 1;
    for (int b = 0; b < 12; b++)
        if (pad & (1u << b)) { fprintf(f, "%s%s", first ? "" : "+", kNames[b]); first = 0; }
    fputc('\n', f);
}

int main(int argc, char **argv)
{
    if (argc < 3) {
        fprintf(stderr, "usage: %s ROM SESSION_DIR... [--script OUT] | ROM --trace N\n", argv[0]);
        return 1;
    }
    /* Session state corrections (meta.json "poke_add"), applied here after the absolute frame
     * (sim frame count) is done, the point the runtime's GH_POKE_ADD uses, so they also hold for
     * a run resumed from a snapshot (GH_LOAD_SNAP). The environment's GH_POKE_ADD, when set, is
     * the runtime's (process frames) and the sessions' are ignored. */
    if (!getenv("GH_POKE_ADD")) {
        int n = 0;
        for (int a = 2; a < argc; a++) {
            if (!strcmp(argv[a], "--script") || !strcmp(argv[a], "--trace")) { a++; continue; }
            static char one[8192];
            meta_str(argv[a], "poke_add", one, sizeof one);
            for (char *t = strtok(one, ","); t; t = strtok(NULL, ",")) {
                long fr; unsigned addr; int delta;
                if (sscanf(t, "%ld:%x:%d", &fr, &addr, &delta) != 3) {
                    fprintf(stderr, "bad poke_add '%s'\n", t);
                    return 1;
                }
                g_padd = realloc(g_padd, (size_t)(g_npadd + 1) * sizeof *g_padd);
                g_padd[g_npadd++] = (PokeAdd){fr, addr, delta};
                n++;
            }
        }
        if (n) fprintf(stderr, "session poke_add: %d corrections\n", n);
    }
    /* meta.json "hdma_v087": "PHASE": bsnes v087's HDMA overhead (patch 0014) for a session
     * re-timed against the v087 reference (tools/oracle/v087_resync.py); first session wins. */
    if (!getenv("SNESRECOMP_HDMA_V087")) {
        for (int a = 2; a < argc; a++) {
            if (!strcmp(argv[a], "--script") || !strcmp(argv[a], "--trace")) { a++; continue; }
            char v[16];
            meta_str(argv[a], "hdma_v087", v, sizeof v);
            if (v[0]) {
                setenv("SNESRECOMP_HDMA_V087", "1", 1);
                setenv("SNESRECOMP_HDMA_PHASE", v, 1);
                fprintf(stderr, "session hdma_v087 phase %s\n", v);
                break;
            }
        }
    }
    if (!getenv("SNESRECOMP_ALLOW_OPPOSING")) {
        for (int a = 2; a < argc; a++) {
            if (!strcmp(argv[a], "--script") || !strcmp(argv[a], "--trace")) { a++; continue; }
            char v[16];
            meta_str(argv[a], "allow_opposing", v, sizeof v);
            if (v[0] == '1') {
                setenv("SNESRECOMP_ALLOW_OPPOSING", "1", 1);
                fprintf(stderr, "session allow_opposing\n");
                break;
            }
        }
    }
    size_t rom_len = 0;
    uint8_t *rom = read_file(argv[1], &rom_len);
    if (!rom) { fprintf(stderr, "cannot read %s\n", argv[1]); return 1; }
    if (sim_init(rom, rom_len, 48000) != 0) { fprintf(stderr, "boot failed\n"); return 1; }
    static int16_t audio[2048 * 2];
    g_dump_frame = env_long("GH_DUMP_FRAME", -1);
    g_dump_path = getenv("GH_DUMP_PATH");
    g_stop_frame = env_long("GH_STOP_FRAME", -1);
    g_dump_every = env_long("GH_DUMP_EVERY", 0);
    g_dump_from = env_long("GH_DUMP_FROM", 0);
    if (getenv("GH_DUMP_REC")) {
        g_dump_rec = fopen(getenv("GH_DUMP_REC"), "wb");
        if (!g_dump_rec) fprintf(stderr, "cannot open GH_DUMP_REC\n");
        g_rec_every = env_long("GH_DUMP_REC_EVERY", 4);
        if (g_rec_every < 1) g_rec_every = 1;
        g_rec_phase = env_long("GH_DUMP_REC_PHASE", 0) % g_rec_every;
        g_rec_len = env_long("GH_DUMP_REC_LEN", 8192);
    }
    g_shot_every = env_long("GH_SHOT_EVERY", 0);
    g_shot_from = env_long("GH_SHOT_FROM", 0);
    g_shot_path = getenv("GH_SHOT_PATH");
    const char *ss = getenv("GH_SAVE_SNAP");
    if (ss && strchr(ss, ':')) { g_save_frame = strtol(ss, NULL, 10); g_save_path = strchr(ss, ':') + 1; }
    g_reload_frame = env_long("GH_SELF_RELOAD", -1);
    parse_pokes(getenv("GH_POKE"));
    const char *vl = getenv("GH_VRAM_LOG");
    if (vl && *vl) {
        char path[512];
        if (sscanf(vl, "%x:%x:%511s", &g_vram_lo, &g_vram_hi, path) != 3 || !(g_vram_log = fopen(path, "w"))) {
            fprintf(stderr, "GH_VRAM_LOG=LO:HI:PATH\n");
            return 1;
        }
        ppu_set_vram_write_log_hook(vram_log);
    }
    if (getenv("GH_PPU_FLAGS")) sim_set_render_flags((uint32_t)env_long("GH_PPU_FLAGS", 0));
    const char *wav = getenv("GH_WAV");
    if (wav && *wav) {
        if (!(g_wav = fopen(wav, "wb"))) { fprintf(stderr, "cannot write %s\n", wav); return 1; }
        fseek(g_wav, 44, SEEK_SET);
        atexit(wav_header);
    }
    const char *wck = getenv("GH_WRITE_CHECKS");
    if (wck && *wck && !(g_write_checks = fopen(wck, "w"))) { fprintf(stderr, "cannot write %s\n", wck); return 1; }
    const char *pix = getenv("GH_PIXEL_TRACE");
    if (pix && *pix && !(g_pix_trace = fopen(pix, "w"))) { fprintf(stderr, "cannot write %s\n", pix); return 1; }

    if (!strcmp(argv[2], "--trace")) {
        int n = argc > 3 ? atoi(argv[3]) : 600;
        long every = env_long("GH_TRACE_EVERY", 60);
        if (every < 1) every = 1;
        for (int i = 0; i < n; i++) {
            /* Same arithmetic as web/tools/parity.mjs. */
            uint32_t pad = (i % 16) < 8 ? 0 : (1u << ((i / 16) % 12));
            if (i < 400) pad = (i % 40) < 2 ? 0x8 : 0; /* Start taps through the intro */
            sim_frame(pad);
            take_audio(audio, 2048);
            if ((i + 1) % every == 0) printf("%d %s\n", i + 1, sim_hash_hex());
            if (after_frame()) break;
        }
        return 0;
    }

    const char *script_path = NULL;
    FILE *script = NULL;
    uint16_t last_pad = 0xffff;
    long mismatches = 0, checked = 0;

    for (int a = 2; a < argc; a++) {
        if (!strcmp(argv[a], "--script") && a + 1 < argc) { script_path = argv[++a]; continue; }
    }
    if (script_path && !(script = fopen(script_path, "w"))) {
        fprintf(stderr, "cannot write %s\n", script_path);
        return 1;
    }

    /* A "Continue" resumes from the last snapshot, which can be older than
     * the end of the previous session's log (play after the last save is
     * lost with the tab). Each session therefore runs only up to the frame
     * the next one starts at. */
    const char *dirs[256];
    long starts[256];
    int ndirs = 0;
    for (int a = 2; a < argc; a++) {
        if (!strcmp(argv[a], "--script")) { a++; continue; }
        if (ndirs == 256) { fprintf(stderr, "too many sessions\n"); return 1; }
        dirs[ndirs] = argv[a];
        starts[ndirs] = meta_long(argv[a], "start_frame", -1);
        ndirs++;
    }

    /* GH_LOAD_SNAP=P: start from a page snapshot (Continue / a state slot file) instead
     * of power-on. Sessions that end at or before its frame are skipped; the one holding it
     * loads it after its settings are applied and plays on from the snapshot's frame. */
    const char *apu_offsets = getenv("GH_APU_OFFSETS");
    const char *snap_path = getenv("GH_LOAD_SNAP");
    size_t snap_len = 0;
    uint8_t *snap = snap_path ? read_file(snap_path, &snap_len) : NULL;
    if (snap_path && (!snap || snap_len <= 8)) { fprintf(stderr, "%s: no snapshot\n", snap_path); return 1; }
    uint32_t snap_frame = snap ? (uint32_t)(snap[4] | snap[5] << 8 | snap[6] << 16 | (uint32_t)snap[7] << 24) : 0;

    for (int di = 0; di < ndirs; di++) {
        const char *dir = dirs[di];
        long start = starts[di];
        long limit = di + 1 < ndirs ? starts[di + 1] : -1;
        if (g_stop_frame >= 0 && (long)sim_frame_count() >= g_stop_frame) break;
        if (snap && limit >= 0 && limit <= (long)snap_frame) continue;
        if (snap && (start < 0 || (long)snap_frame < start)) {
            fprintf(stderr, "%s: snapshot frame %u is not in the chain\n", snap_path, snap_frame);
            return 1;
        }
        if (!snap && (start < 0 || (uint32_t)start != sim_frame_count())) {
            fprintf(stderr, "%s starts at frame %ld but the chain is at %u (wrong order or a gap)\n",
                    dir, start, sim_frame_count());
            return 1;
        }
        /* GH_APU_OFFSETS=V0,V1,...: the APU re-anchor offset each session starts with, as
         * the page had it before snapshots carried it (patch 0008): "-" keeps the replay's, "f"
         * is a fresh page (0, re-anchored at the first port access), a number is the live
         * page's value at an in-page state load. */
        if (apu_offsets) {
            const char *v = apu_offsets;
            for (int k = 0; k < di && v; k++) { v = strchr(v, ','); if (v) v++; }
            if (v && *v == 'f') RtlApuSetSpcOffset(0);
            else if (v && *v && *v != '-' && *v != ',') RtlApuSetSpcOffset(strtoll(v, NULL, 10));
        }
        if (snap) {
            if (sim_load(snap, snap_len) != 0 || sim_frame_count() != snap_frame) {
                fprintf(stderr, "%s: does not load on this build\n", snap_path);
                return 1;
            }
            fprintf(stderr, "loaded %s at frame %u\n", snap_path, snap_frame);
            free(snap);
            snap = NULL;
        }
        char path[1024];
        size_t in_len = 0, ck_len = 0;
        snprintf(path, sizeof path, "%s/inputs.bin", dir);
        uint8_t *in = read_file(path, &in_len);
        snprintf(path, sizeof path, "%s/checks.txt", dir);
        char *ck = (char *)read_file(path, &ck_len);
        if (!in) { fprintf(stderr, "%s: no inputs.bin\n", dir); return 1; }

        size_t ncheck = 0, cap = 1024;
        Check *checks = malloc(cap * sizeof *checks);
        if (ck) {
            ck = realloc(ck, ck_len + 1);
            ck[ck_len] = 0;
            for (char *line = strtok(ck, "\n"); line; line = strtok(NULL, "\n")) {
                Check c;
                if (sscanf(line, "%u %16s", &c.frame, c.hash) == 2) {
                    if (ncheck == cap) checks = realloc(checks, (cap *= 2) * sizeof *checks);
                    checks[ncheck++] = c;
                }
            }
        }

        size_t ci = 0;
        for (size_t i = 0; i + 1 < in_len; i += 2) {
            if (limit >= 0 && (long)sim_frame_count() >= limit) break;
            if ((long)(start + i / 2) < (long)sim_frame_count()) continue;  /* before a loaded snapshot */
            uint16_t pad = (uint16_t)(in[i] | (in[i + 1] << 8));
            uint32_t frame = sim_frame_count();
            /* 1-based: the desktop's --input-script line N is the Nth field. */
            if (script && pad != last_pad) { script_line(script, frame + 1, pad); last_pad = pad; }
            sim_frame(pad);
            take_audio(audio, 2048);
            int stop = after_frame();
            uint32_t done = sim_frame_count();
            while (ci < ncheck && checks[ci].frame < done) ci++;
            if (ci < ncheck && checks[ci].frame == done) {
                const char *h = sim_hash_hex();
                checked++;
                if (strcmp(h, checks[ci].hash) != 0) {
                    if (mismatches++ == 0)
                        printf("MISMATCH %s frame %u: browser %s, native %s\n", dir, done,
                               checks[ci].hash, h);
                }
                ci++;
            }
            if (stop) break;
        }
        printf("%s: frames %ld..%u, %zu checkpoints recorded\n", dir, start, sim_frame_count(), ncheck);
        free(in);
        free(ck);
        free(checks);
    }
    if (script) fclose(script);
    printf("apu offset %lld\n", (long long)RtlApuSpcOffset());
    printf("%ld checkpoints compared, %ld mismatched, final frame %u, hash %s\n", checked, mismatches,
           sim_frame_count(), sim_hash_hex());
    return mismatches ? 2 : 0;
}
