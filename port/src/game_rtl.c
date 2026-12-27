/*
 * Front Mission Gun Hazard — per-game runtime glue.
 *
 * THIS FILE IS THE PORT. Everything else the scaffold produced is layout,
 * build wiring, and packaging; this is where the actual work happens.
 *
 * The framework does not, and cannot, drive an arbitrary SNES game on its
 * own. Two responsibilities always land on the game host:
 *
 *   1. Deciding what "one frame" means for THIS title, and returning from
 *      run_frame() at that boundary. A real ROM's reset vector never
 *      returns — it enters a main loop that waits on vblank — so somebody
 *      has to choose the yield point.
 *   2. Delivering NMI/IRQ at the hardware edge (see
 *      snesrecomp/docs/FRAME_MODEL_HOSTS.md).
 *
 * A new port starts on the framework's beam-aligned driver
 * (runner/src/beam_frame_driver.h): one frame is one PPU field, cut at the
 * beam's vblank edge; interrupts -- raster splits and a coprocessor's IRQ
 * line -- are taken where the beam latches them; parked time still runs the
 * beam, APU and coprocessors; and the field is rasterized from the raster
 * journal with real HDMA. It is the framework's, so a fix to it reaches this
 * port on a submodule pull.
 *
 * This file used to hold its own copy of a simpler driver: frames measured
 * from wherever the CPU last stopped, NMI delivered at an arbitrary beam
 * position, the field drawn with end-of-frame register state. A game that
 * uploads in vblank between INIDISP=$80 and $0F flickered black, and one
 * that chains raster splits fell apart. Replace these calls only for what
 * the driver does not do; MetalWarriorsSNESRecomp's src/mw_rtl.c and
 * GundamWingEndlessDuelSNESRecomp's src/game_rtl.c are developed examples of
 * title-specific drivers.
 */

#include "game_rtl.h"

#include "beam_frame_driver.h"
#include "common_rtl.h"
#include "snes/saveload.h"

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* Runtime model inherited from cybernator-recomp (docs/status/2026-12-19-boot.md there):
 * the APU runs on the master-clock timeline (matches bsnes port timing; the default
 * CPU-cycle ratio drifted frames per thousand handshakes), and IRQs are delivered as
 * ordinary slices (runtime patch 0001) so an RTI nested inside an IRQ handler returns
 * where the guest stack says rather than ending the host interrupt run. */
static void GameInitialize(void)
{
    RtlApuUseMasterClock(true, 0);
    snes_beam_frame_driver_set_irq_as_slice(true);
    /* NMI landing (runtime: a compiled body entered by a jump inside an interrupt run, ended
     * by the handler's RTI) does not fit this game. Its NMI handler task-switches: in a lag
     * frame it saves the main task's S ($7E:15BE), loads the other task's and returns into
     * that task's code, so a landed body can end in an RTS/RTL to a compiled entry, which the
     * runtime aborts on ($C1:D052, AGTP difftest prefix 20,000 seed 12, 2026-12-23). Off, every
     * gate matches the interpreter. SNESRECOMP_NMI_LANDING=1 in the environment overrides.
     * Landings in scheduler runs outside the NMI stay on (runtime patch 0012 gives them their own
     * lever, SNESRECOMP_LOOP_LANDING): they run the task scheduler's idle scan at $C0:06ED
     * compiled, which took the interpreted share on the re-timed TAS from 74 % to 11 %. */
#ifdef _WIN32
    if (!getenv("SNESRECOMP_NMI_LANDING")) _putenv("SNESRECOMP_NMI_LANDING=0");
#else
    setenv("SNESRECOMP_NMI_LANDING", "0", 0);
#endif
}

/* Development hook: GH_SAVE_STATE_AT=N:PATH writes a snapshot after the process has run N frames,
 * then exits. The host's --save-state-at exists only in SNES_COSIM builds; tools/resync.py uses this
 * to cut a long input movie into windows (a run resumed with --load-state counts its frames from 0,
 * so the script for it is rebased). */
static long s_save_at = -2, s_frames;
static char s_save_path[1024];

/* Development hook: GH_POKE_ADD=N:ADDR:DELTA[,...] adds DELTA to the 16-bit WRAM word at ADDR
 * (hex, 0-1FFFF) at the end of process frame N. tools/oracle/rs_brute.py uses it to move a game
 * timer's phase ($7E:0046 frame counter) and see whether the TAS's later spawns then match. */
extern uint8_t g_ram[0x20000];
typedef struct { long frame; unsigned addr; int delta; } PokeAdd;
static PokeAdd s_pokes[8];
static int s_npokes = -1;

static void PokeAddParse(void)
{
    const char *v = getenv("GH_POKE_ADD");
    s_npokes = 0;
    while (v && *v && s_npokes < 8) {
        PokeAdd p;
        if (sscanf(v, "%ld:%x:%d", &p.frame, &p.addr, &p.delta) != 3 || p.addr >= 0x1FFFF) {
            fprintf(stderr, "bad GH_POKE_ADD at '%s'\n", v);
            exit(2);
        }
        s_pokes[s_npokes++] = p;
        v = strchr(v, ',');
        if (v) v++;
    }
}

static void GameFrameEnd(void)
{
    if (s_save_at == -2) {
        const char *v = getenv("GH_SAVE_STATE_AT");
        const char *colon = v ? strchr(v, ':') : NULL;
        s_save_at = -1;
        if (colon && snprintf(s_save_path, sizeof s_save_path, "%s", colon + 1) < (int)sizeof s_save_path)
            s_save_at = strtol(v, NULL, 10);
    }
    s_frames++;
    if (s_npokes < 0) PokeAddParse();
    for (int i = 0; i < s_npokes; i++)
        if (s_pokes[i].frame == s_frames) {
            unsigned w = g_ram[s_pokes[i].addr] | (g_ram[s_pokes[i].addr + 1] << 8);
            w = (w + (unsigned)s_pokes[i].delta) & 0xFFFF;
            g_ram[s_pokes[i].addr] = (uint8_t)w;
            g_ram[s_pokes[i].addr + 1] = (uint8_t)(w >> 8);
        }
    if (s_save_at >= 0 && s_frames == s_save_at) {
        bool ok = RtlSaveSnapshot(s_save_path);
        fprintf(stderr, "GH_SAVE_STATE_AT: frame %ld -> %s %s\n", s_frames, s_save_path, ok ? "saved" : "FAILED");
        fflush(stderr);
        exit(ok ? 0 : 3);
    }
}

void GameRunOneFrame(void)
{
    snes_beam_frame_driver_run_frame();
}

void GameDrawPpuFrame(void)
{
    snes_beam_frame_driver_draw_ppu_frame();
}

void GameSessionReset(void)
{
    /* Rematch / soft-return: clear anything that must not survive a new
     * session. recomp-ai-rules/NETPLAY.md §3 — sticky state that "has always
     * been fine" is the usual desync culprit, because single-player never
     * re-enters the boot path twice in one process. */
    snes_beam_frame_driver_reset();
}

/* Snapshot chunks: the beam driver's, then the APU re-anchor offset. Without the offset a
 * load into a fresh process re-anchors the SPC clock at its first port access, one cycle off
 * the process that saved it once a reset has moved the anchor (cybernator-recomp
 * docs/status/2026-12-21-softlock-scene10.md). */
#define APU_CHUNK_MAGIC 0x31435041u /* "APC1" */
typedef struct ApuChunk {
    uint32_t magic, size;
    int64_t spc_offset;
} ApuChunk;

static bool ApuChunkValid(const void *data)
{
    ApuChunk c;
    memcpy(&c, data, sizeof c);
    return c.magic == APU_CHUNK_MAGIC && c.size == sizeof c;
}

static void GameStateSave(SaveLoadInfo *sli)
{
    snes_beam_frame_driver_state_save(sli);
    ApuChunk c = { APU_CHUNK_MAGIC, sizeof c, RtlApuSpcOffset() };
    sli->func(sli, &c, sizeof c);
}

static size_t GameStateBound(void)
{
    return snes_beam_frame_driver_state_bound() + sizeof(ApuChunk);
}

static void GameStateLoad(SaveLoadInfo *sli, uint32_t version)
{
    snes_beam_frame_driver_state_load(sli, version);
    ApuChunk c;
    sli->func(sli, &c, sizeof c);
    if (!ApuChunkValid(&c)) { RtlStateStreamFail(sli); return; }
    RtlApuSetSpcOffset(c.spc_offset);
}

static bool GameStatePreflight(const void *data, size_t size)
{
    size_t a = sizeof(ApuChunk);
    const uint8_t *d = data;
    return data && size > a && snes_beam_frame_driver_state_preflight(data, size - a) &&
           ApuChunkValid(d + size - a);
}

const RtlGameInfo kGameInfo = {
    .title = "frontmissiongunhazard",
    .initialize = &GameInitialize,
    .frame_end = &GameFrameEnd,
    .run_frame = &GameRunOneFrame,
    .draw_ppu_frame = &GameDrawPpuFrame,
    .save_name_prefix = "save",
    .session_reset = &GameSessionReset,
    .hardware_reset = &GameSessionReset,
    .state_save_extra = &GameStateSave,
    .state_extra_bound = &GameStateBound,
    .state_load_extra = &GameStateLoad,
    .on_state_loaded = &snes_beam_frame_driver_state_loaded,
    .snapshot_guard_identity = &snes_beam_frame_driver_state_identity,
    .snapshot_preflight = &GameStatePreflight,
};
