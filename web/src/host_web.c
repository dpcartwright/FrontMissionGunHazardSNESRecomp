/* Host contract for the web core and its native verifier: the symbols the
 * framework leaves to a host, for a single-threaded headless machine without
 * SDL, threads or files (the shape of a server-hosted web core's host
 * contract).
 *
 * The desktop recorder (port/src/replay.c, runner diagnostics/replay_session.c)
 * needs SDL and a filesystem, so it is not in this build; the browser records
 * its own pad log instead (web/client), and these are its no-op hooks. */

#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

#include "types.h"
#include "spc_player.h"
#include "beam_frame_driver.h"

void Die(const char *str)
{
    fprintf(stderr, "fatal: %s\n", str ? str : "(no message)");
    fflush(stderr);
    abort();
}

void RtlApuLock(void) {}
void RtlApuUnlock(void) {}
bool RtlTryApuLock(void) { return true; }

SpcPlayer *g_spc_player;
void RtlDrawPpuFrame(void) { snes_beam_frame_driver_draw_ppu_frame(); }
void ChangeWindowScale(int delta) { (void)delta; }
void MkDir(const char *path) { (void)path; }

/* port/src/game_rtl.c wires these into kGameInfo for the desktop recorder. */
bool GameFrameBegin(uint32_t *inputs) { (void)inputs; return true; }
void GameFrameEnd(void) {}
/* Desktop recorder hooks the framework calls on every ROM/state load. */
void SnesReplaySessionRomLoaded(const uint8_t *rom, size_t size) { (void)rom; (void)size; }
void SnesReplaySessionStateLoaded(void) {}

/* The desktop crash recorder's breadcrumb ring: no file IO here. */
void host_report_breadcrumb(const char *fmt, ...) { (void)fmt; }
