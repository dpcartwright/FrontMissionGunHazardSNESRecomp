/* Gun Hazard browser core ABI (web/src/sim.c). Exported to JS by the wasm build
 * and linked by the native verifier (web/src/verify.c). */
#ifndef GH_WEB_SIM_H
#define GH_WEB_SIM_H

#include <stddef.h>
#include <stdio.h>
#include <stdint.h>

#define SIM_WIDTH 256
#define SIM_HEIGHT 224
#define SIM_PITCH (SIM_WIDTH * 4)

/* 0 on success. Boots exactly as the desktop host does. */
int sim_init(const uint8_t *rom, size_t len, int audio_rate);
/* Bit 15 of a pad word: press the console's reset button before that frame
 * (WRAM kept; recorded with the pads, so replays reset on the same frame). */
#define SIM_PAD_RESET 0x8000u
/* One field with seat-0 pad bits (SNES_PAD_* layout, bits 0..11, plus
 * SIM_PAD_RESET), then the raster. Always both: the raster replays the
 * DMA/HDMA journals, so a run without it is a different machine
 * (as in the server-hosted web core this ABI was cut from). */
int sim_frame(uint32_t pad);
const uint8_t *sim_pixels(void); /* 256x224, SIM_PITCH bytes a line */
uint32_t sim_frame_count(void);
/* The APU re-anchor offset (patch 0008). Snapshots carry it since then; replays of chains
 * recorded before set it at session boundaries as the page had it. */
double sim_apu_offset(void);
void sim_set_apu_offset(double offset);
/* kPpuRenderFlags_* for the next frames (runner/src/snes/ppu.h). Pixels only:
 * the checkpoint hash does not cover them. */
void sim_set_render_flags(uint32_t flags);
/* Write one WRAM byte ($7E:0000 = 0 ... $7F:FFFF = 0x1FFFF); native diagnostics. */
void sim_poke(uint32_t addr, uint8_t value);
void sim_poke_add16(uint32_t addr, int delta);
int sim_audio(int16_t *out, int frames);
/* 16 hex digits: FNV-1a 64 over WRAM, CGRAM, OAM + high OAM, VRAM. */
const char *sim_hash_hex(void);
/* Write WRAM, CGRAM, OAM, high OAM, VRAM (hash order) to PATH; native diagnostics. */
int sim_dump(const char *path);
/* Native diagnostics: low WRAM as one dump116 record (u32 frame, u32 0, len bytes) appended to f. */
int sim_dump_record(FILE *f, long frame, size_t len);
size_t sim_save_bound(void);
size_t sim_save(uint8_t *out, size_t cap);
int sim_load(const uint8_t *in, size_t len);
void *sim_alloc(size_t n);
void sim_free(void *p);

#endif
