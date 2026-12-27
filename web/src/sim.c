/* Gun Hazard browser core (from cybernator-recomp web/): the one ABI the wasm module exports (and the native
 * verifier links, so a session recorded in the browser replays here).
 *
 * Modelled on a server-hosted multi-seat web core, cut to what a
 * single local player needs: boot, one frame, the picture, the sound, a
 * resume snapshot, and a checkpoint hash for the recorded session.
 *
 * The machine is the port's own (port/src/game_rtl.c kGameInfo: master-clock
 * APU, IRQ-as-slice), booted exactly as the desktop host boots it
 * (RtlRegisterGame + SnesInit, no extra reset), so a pad log from the browser
 * is a pad log for the desktop build too. */

#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#include "types.h"
#include "common_cpu_infra.h"
#include "common_rtl.h"
#include "apu_frame_clock.h"
#include "beam_frame_driver.h"
#include "snes/snes.h"
#include "snes/ppu.h"

#include "sim.h"

#include "game_rtl.h" /* kGameInfo */

#define SIM_AUDIO_RING 8192u
#define SIM_AUDIO_MAX_PER_FIELD 1024u
#define SIM_MASTER_CLOCK_HZ 21477270ull

static int g_booted;
static uint8_t g_pixels[SIM_HEIGHT * SIM_PITCH];
static int16_t g_audio_ring[SIM_AUDIO_RING * 2];
static int16_t g_audio_scratch[SIM_AUDIO_MAX_PER_FIELD * 2];
static uint32_t g_audio_head, g_audio_queued;
static uint64_t g_audio_rem;
static int g_audio_rate = 48000;
static uint32_t g_frame;
/* kPpuRenderFlags_NewRenderer: the span renderer. Over owner run 1 and the TAS
 * session (186,963 frames) it drew every frame identically to the per-pixel
 * reference rasteriser (verify.c GH_PIXEL_TRACE, both flags), at roughly
 * half the host cost. docs/status/2026-12-20-host-speed.md. */
static uint32_t g_render_flags = kPpuRenderFlags_NewRenderer;

/* ── boot ─────────────────────────────────────────────────────────────── */

int sim_init(const uint8_t *rom, size_t len, int audio_rate)
{
    if (rom == NULL || len == 0 || g_booted) return 1;
    RtlRegisterGame(&kGameInfo);
    if (SnesInit(rom, (int)len) == NULL) return 2;
    g_audio_rate = audio_rate > 0 ? audio_rate : 48000;
    RtlSetAudioOutputRate(g_audio_rate);
    PpuSetExtraSpace(g_ppu, 0);
    PpuBeginDrawing(g_ppu, g_pixels, SIM_PITCH, g_render_flags);
    g_booted = 1;
    g_frame = 0;
    return 0;
}

/* ── audio: a fixed amount per field, owned by the core ─────────────────
 * Same reasoning as sim_core.c: the host's drain rate must not reach the
 * machine, so the field always renders its nominal share into our ring. */

static void sim_audio_enqueue(uint32_t frames)
{
    uint32_t room = SIM_AUDIO_RING - g_audio_queued;
    if (frames > room) { /* the player stopped draining: drop the oldest */
        uint32_t drop = frames - room;
        g_audio_head = (g_audio_head + drop) % SIM_AUDIO_RING;
        g_audio_queued -= drop;
    }
    uint32_t tail = (g_audio_head + g_audio_queued) % SIM_AUDIO_RING;
    for (uint32_t i = 0; i < frames; i++) {
        uint32_t at = (tail + i) % SIM_AUDIO_RING;
        g_audio_ring[at * 2] = g_audio_scratch[i * 2];
        g_audio_ring[at * 2 + 1] = g_audio_scratch[i * 2 + 1];
    }
    g_audio_queued += frames;
}

static void sim_audio_produce(void)
{
    uint64_t next = g_audio_rem + (uint64_t)g_audio_rate * RTL_MASTER_CYCLES_PER_FRAME;
    uint64_t want = next / SIM_MASTER_CLOCK_HZ;
    g_audio_rem = next % SIM_MASTER_CLOCK_HZ;
    if (want > SIM_AUDIO_MAX_PER_FIELD) want = SIM_AUDIO_MAX_PER_FIELD;
    if (want == 0) return;
    RtlRenderAudio(g_audio_scratch, (int)want, 2);
    sim_audio_enqueue((uint32_t)want);
}

int sim_audio(int16_t *out, int frames)
{
    if (!g_booted || out == NULL || frames <= 0) return 0;
    uint32_t n = (uint32_t)frames < g_audio_queued ? (uint32_t)frames : g_audio_queued;
    for (uint32_t i = 0; i < n; i++) {
        uint32_t at = (g_audio_head + i) % SIM_AUDIO_RING;
        out[i * 2] = g_audio_ring[at * 2];
        out[i * 2 + 1] = g_audio_ring[at * 2 + 1];
    }
    g_audio_head = (g_audio_head + n) % SIM_AUDIO_RING;
    g_audio_queued -= n;
    return (int)n;
}

/* ── frames ───────────────────────────────────────────────────────────── */

int sim_frame(uint32_t pad)
{
    if (!g_booted) return 1;
    /* SIM_PAD_RESET: the console's reset button, pressed before this frame
     * (WRAM kept, CPU/PPU/APU reset; patch 0007). It rides in the recorded
     * pad word, so replays reset on the same frame. g_frame keeps counting:
     * it is the session's position, not the machine's age. */
    if (pad & SIM_PAD_RESET) RtlReset(1 | 2);
    (void)RtlRunFrame(pad & 0x0fffu);
    sim_audio_produce();
    PpuSetExtraSpace(g_ppu, 0);
    PpuBeginDrawing(g_ppu, g_pixels, SIM_PITCH, g_render_flags);
    snes_beam_frame_driver_draw_ppu_frame();
    g_frame++;
    return 0;
}

const uint8_t *sim_pixels(void) { return g_pixels; }

void sim_set_render_flags(uint32_t flags) { g_render_flags = flags; }

void sim_poke(uint32_t addr, uint8_t value)
{
    if (addr < sizeof(g_ram)) g_ram[addr] = value;
}
/* Add delta to the 16-bit little-endian WRAM word at addr (gh-verify session corrections). */
void sim_poke_add16(uint32_t addr, int delta)
{
    if (addr + 1 >= sizeof(g_ram)) return;
    unsigned w = (unsigned)(g_ram[addr] | g_ram[addr + 1] << 8) + (unsigned)delta;
    g_ram[addr] = (uint8_t)w;
    g_ram[addr + 1] = (uint8_t)(w >> 8);
}
uint32_t sim_frame_count(void) { return g_frame; }
double sim_apu_offset(void) { return (double)RtlApuSpcOffset(); }
void sim_set_apu_offset(double offset) { RtlApuSetSpcOffset((int64_t)offset); }

/* ── checkpoint hash ──────────────────────────────────────────────────────
 * FNV-1a 64 over the parts the desktop recorder checks (port/src/replay.c):
 * WRAM, CGRAM, OAM + high table, VRAM. Byte-wise, so it is the same number on
 * wasm32 and x86-64. Cost ~260 KiB a call; the client asks once a second. */

static uint64_t fnv(uint64_t h, const void *p, size_t n)
{
    const uint8_t *b = (const uint8_t *)p;
    for (size_t i = 0; i < n; i++) {
        h ^= b[i];
        h *= 0x100000001b3ull;
    }
    return h;
}

static char g_hash_hex[17];

const char *sim_hash_hex(void)
{
    uint64_t h = 0xcbf29ce484222325ull;
    h = fnv(h, g_ram, sizeof(g_ram));
    h = fnv(h, g_ppu->cgram, sizeof(g_ppu->cgram));
    h = fnv(h, g_ppu->oam, sizeof(g_ppu->oam));
    h = fnv(h, g_ppu->highOam, sizeof(g_ppu->highOam));
    h = fnv(h, g_ppu->vram, sizeof(g_ppu->vram));
    static const char hex[] = "0123456789abcdef";
    for (int i = 0; i < 16; i++) g_hash_hex[i] = hex[(h >> (60 - 4 * i)) & 15];
    g_hash_hex[16] = '\0';
    return g_hash_hex;
}

/* Raw dump of the hashed parts, in hash order (native diagnostics only). */
int sim_dump(const char *path)
{
    FILE *f = fopen(path, "wb");
    if (!f) return -1;
    fwrite(g_ram, 1, sizeof(g_ram), f);
    fwrite(g_ppu->cgram, 1, sizeof(g_ppu->cgram), f);
    fwrite(g_ppu->oam, 1, sizeof(g_ppu->oam), f);
    fwrite(g_ppu->highOam, 1, sizeof(g_ppu->highOam), f);
    fwrite(g_ppu->vram, 1, sizeof(g_ppu->vram), f);
    return fclose(f);
}

/* Low WRAM as a tools/oracle/bizhawk/dump116.lua record (u32 frame, u32 0, len bytes). */
int sim_dump_record(FILE *f, long frame, size_t len)
{
    uint32_t h[2] = {(uint32_t)frame, 0};
    if (len > sizeof(g_ram)) len = sizeof(g_ram);
    if (fwrite(h, 4, 2, f) != 2 || fwrite(g_ram, 1, len, f) != len) return -1;
    return 0;
}

/* ── resume snapshot (build-local: the browser loads what it saved) ────── */

size_t sim_save_bound(void) { return g_booted ? RtlRollbackSnapshotBound() + 8 : 0; }

size_t sim_save(uint8_t *out, size_t cap)
{
    if (!g_booted || out == NULL || cap < 8) return 0;
    size_t n = RtlRollbackSaveToMemory(out + 8, cap - 8);
    if (n == 0) return 0;
    memcpy(out, "GHS1", 4);
    memcpy(out + 4, &g_frame, 4);
    return n + 8;
}

int sim_load(const uint8_t *in, size_t len)
{
    if (!g_booted || in == NULL || len <= 8 || memcmp(in, "GHS1", 4) != 0) return 1;
    if (!RtlRollbackLoadFromMemory(in + 8, len - 8)) return 2;
    memcpy(&g_frame, in + 4, 4);
    g_audio_head = 0;
    g_audio_queued = 0;
    return 0;
}

void *sim_alloc(size_t n) { return malloc(n); }
void sim_free(void *p) { free(p); }
