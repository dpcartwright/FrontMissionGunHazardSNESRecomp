// v087ref: replay a BizHawk 1.11.6 SNES movie on BizHawk's own libsnes (bsnes v087, built from the
// 1.11.6 tag by build.sh) and dump WRAM in tools/oracle/bizhawk/dump116.lua's record format:
// u32 frame, u32 lag count, LEN bytes of WRAM, after every frame f with FROM <= f <= TO, f % EVERY == 0.
//
//   v087ref ROM INPUT_LOG OUT FROM TO EVERY LEN
//
// INPUT_LOG is the movie's "Input Log.txt" (lines "|..|P1 12|P2 12|", BizHawk LogKey order
// Up Down Left Right Select Start Y B X A L R). Frame f uses input line f (1-based), as BizHawk plays it.
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cstdint>
#include <string>
#include <unordered_map>
#include <vector>
#include "libsnes.hpp"

namespace SNES { struct Interface; Interface *interface(); }  // creates the libsnes interface
void pwrap_init() {}  // BizHawk IPC wrapper hook (not used)

static std::vector<uint16_t> pad[2];  // libsnes id bit order (B Y Sel St U D L R A X L R)
static long cur = 0;                  // 0-based index of the frame being run
static bool polled;
static FILE *trace_out;               // V087_TRACE=F0:F1 V087_TRACE_OUT=path: "f pc V H" per instruction
static long trace_f0 = -1, trace_f1 = -1;
static void trace_cb(const char *m) {
  // bsnes v087's line: "pppppp <disassembly> A:.. X:.. ... V:vvv H:hhhh". Keep the PC and beam only.
  if (cur + 1 < trace_f0 || cur + 1 > trace_f1) return;
  const char *v = strstr(m, "V:"); const char *h = strstr(m, "H:");
  if (!v || !h) return;
  // V087_TRACE_EA=1: also the resolved effective address bsnes prints in brackets ("[7e1234]"),
  // an address only, no disassembly text.
  static int ea = -1; if (ea < 0) ea = getenv("V087_TRACE_EA") != nullptr;
  const char *b = ea ? strchr(m, '[') : nullptr;
  // V087_TRACE_P=1: append the M and X flags (1 = 8-bit) from bsnes's flag field "nvMXdizc" (the
  // eight characters before " V:", upper case = set), for checking the analyser's width tracking.
  static int pf = -1; if (pf < 0) pf = getenv("V087_TRACE_P") != nullptr;
  if (pf && v - m >= 9) {
    const char *p = v - 9;
    fprintf(trace_out, "%ld %.6s %d %d %d %d\n", cur + 1, m, atoi(v + 2), atoi(h + 2),
            p[2] == 'M', p[3] == 'X');
    return;
  }
  if (b && b < v && strlen(b) > 7 && b[7] == ']')
    fprintf(trace_out, "%ld %.6s %d %d %.6s\n", cur + 1, m, atoi(v + 2), atoi(h + 2), b + 1);
  else
    fprintf(trace_out, "%ld %.6s %d %d\n", cur + 1, m, atoi(v + 2), atoi(h + 2));
}

// V087_ENTRIES=F0:F1 V087_ENTRIES_OUT=path: every transfer into a routine in that frame window,
// aggregated: "kind site target m x e hits first last" (kind: call = JSR/JSL, icall = JSR (a,x),
// ret = RTS/RTL to an address no JSR/JSL precedes (a dispatch by return; site = the RTS),
// ijmp = JMP/JML through a pointer, cop = a COP and the PC its handler's RTI returned to; m/x/e the
// widths at the target's first instruction). Addresses
// and widths only. The line is parsed here: pc = first 6 hex, the mnemonic at +7, the bracketed
// effective address, flags = the 8 characters before " V:".
struct EntryKey { uint8_t kind; uint32_t site, target; uint8_t mxe;
  bool operator==(const EntryKey &o) const { return kind == o.kind && site == o.site && target == o.target && mxe == o.mxe; } };
struct EntryHash { size_t operator()(const EntryKey &k) const {
  return ((size_t)k.site * 1000003u) ^ ((size_t)k.target * 7919u) ^ ((size_t)k.kind << 3) ^ k.mxe; } };
struct EntryVal { uint64_t hits; long first, last; };
static std::unordered_map<EntryKey, EntryVal, EntryHash> entries;
static long ent_f0 = -1, ent_f1 = -1;
static FILE *ent_out;
static int ent_pending = 0;            // 0 none, else the kind of the previous instruction
static std::vector<uint32_t> cop_sites; // COPs whose RTI has not been seen yet (innermost last)
static uint32_t ent_site, ent_ea;
static std::vector<uint8_t> rom;
// HiROM: the ROM byte at pc24, or -1 where pc24 is not ROM.
static int rom_byte(uint32_t pc) {
  uint32_t bank = pc >> 16, a = pc & 0xFFFF, off;
  if (bank == 0x7E || bank == 0x7F) return -1;
  if (bank >= 0xC0) off = ((bank - 0xC0) << 16) | a;
  else if (bank >= 0x40 && bank < 0x7E) off = ((bank - 0x40) << 16) | a;
  else if ((bank & 0x7F) < 0x40 && a >= 0x8000) off = ((bank & 0x3F) << 16) | a;
  else return -1;
  return off < rom.size() ? rom[off] : -1;
}
static void entries_cb(const char *m) {
  uint32_t pc = (uint32_t)strtoul(std::string(m, 6).c_str(), nullptr, 16);
  const char *v = strstr(m, " V:");
  // A return whose target does not follow a call: a dispatch by return (PEA/PHA + RTS/RTL).
  if (ent_pending == 4 || ent_pending == 5) {
    uint32_t back = ent_pending == 4 ? 3 : 4;
    uint32_t prev = (pc & 0xFF0000) | ((pc - back) & 0xFFFF);
    int op = rom_byte(prev);
    bool after_call = ent_pending == 4 ? (op == 0x20 || op == 0xFC) : op == 0x22;
    if (after_call || rom_byte(pc) < 0) ent_pending = 0;
    else ent_pending = 4;
  }
  // The RTI that returns from a COP: kind cop, site = the COP, target = where its handler returned
  // (site + 2 + the inline bytes it consumed). An RTI that lands elsewhere ends an interrupt.
  if (ent_pending == 6) {
    ent_pending = 0;
    while (!cop_sites.empty()) {
      uint32_t s = cop_sites.back();
      if ((s & 0xFF0000) == (pc & 0xFF0000) && pc >= s + 2 && pc <= s + 32) {
        cop_sites.pop_back(); ent_pending = 6; ent_site = s; ent_ea = pc; break;
      }
      if (cop_sites.size() > 8) cop_sites.erase(cop_sites.begin()); else break;
    }
  }
  if (ent_pending && v && v - m >= 9) {
    const char *fl = v - 8;
    uint8_t e = (fl[2] == '0' || fl[2] == '1');
    uint8_t mm = (fl[2] == 'M' || fl[2] == '1'), xx = (fl[3] == 'X' || fl[3] == 'B');
    // A direct call's target is its bracketed address; anything else here is an interrupt that
    // came in between, not the callee.
    if ((ent_pending != 1 && ent_pending != 6) || ent_ea == pc) {
      EntryKey k{(uint8_t)ent_pending, ent_site, pc, (uint8_t)(mm | xx << 1 | e << 2)};
      auto it = entries.find(k);
      if (it == entries.end()) entries.emplace(k, EntryVal{1, cur + 1, cur + 1});
      else { it->second.hits++; it->second.last = cur + 1; }
    }
  }
  ent_pending = 0;
  const char *mn = m + 7;
  if (!strncmp(mn, "jsr (", 5)) ent_pending = 2;
  else if (!strncmp(mn, "jsr ", 4) || !strncmp(mn, "jsl ", 4)) ent_pending = 1;
  else if (!strncmp(mn, "jmp (", 5) || !strncmp(mn, "jml [", 5) || !strncmp(mn, "jml (", 5)) ent_pending = 3;
  else if (!strncmp(mn, "rts", 3)) ent_pending = 4;
  else if (!strncmp(mn, "rtl", 3)) ent_pending = 5;
  else if (!strncmp(mn, "rti", 3)) { if (!cop_sites.empty()) ent_pending = 6; }
  else if (!strncmp(mn, "cop", 3)) cop_sites.push_back(pc);
  if (ent_pending == 6) return;
  if (ent_pending) {
    ent_site = pc;
    const char *b = strchr(mn, '[');
    ent_ea = (b && (!v || b < v)) ? (uint32_t)strtoul(b + 1, nullptr, 16) : 0xFFFFFFFF;
  }
}
static void entries_write() {
  static const char *kn[7] = {"", "call", "icall", "ijmp", "ret", "", "cop"};
  for (auto &kv : entries)
    fprintf(ent_out, "%s %06x %06x %d %d %d %llu %ld %ld\n", kn[kv.first.kind], kv.first.site, kv.first.target,
            kv.first.mxe & 1, (kv.first.mxe >> 1) & 1, (kv.first.mxe >> 2) & 1,
            (unsigned long long)kv.second.hits, kv.second.first, kv.second.last);
  fclose(ent_out);
}

static void *alloc_mem(const char *, size_t n) { return calloc(1, n ? n : 1); }
static void free_mem(void *p) { free(p); }
static void video(const uint32_t *, unsigned, unsigned) {}
static void audio(uint16_t, uint16_t) {}
static void poll() { polled = true; }
static int16_t state(unsigned port, unsigned device, unsigned index, unsigned id) {
  polled = true;
  if (port > 1 || device != SNES_DEVICE_JOYPAD || id > 11) return 0;
  if (cur < 0 || (size_t)cur >= pad[port].size()) return 0;
  return (pad[port][cur] >> id) & 1;
}

int main(int argc, char **argv) {
  if (argc < 8) { fprintf(stderr, "usage: v087ref ROM INPUT_LOG OUT FROM TO EVERY LEN\n"); return 2; }
  long from = atol(argv[4]), to = atol(argv[5]), every = atol(argv[6]), len = atol(argv[7]);
  FILE *f = fopen(argv[1], "rb"); if (!f) { perror("rom"); return 1; }
  { uint8_t b[65536]; size_t n; while ((n = fread(b, 1, sizeof b, f)) > 0) rom.insert(rom.end(), b, b + n); }
  fclose(f);
  // bk2 column -> libsnes id
  static const int map[12] = {SNES_DEVICE_ID_JOYPAD_UP, SNES_DEVICE_ID_JOYPAD_DOWN, SNES_DEVICE_ID_JOYPAD_LEFT,
    SNES_DEVICE_ID_JOYPAD_RIGHT, SNES_DEVICE_ID_JOYPAD_SELECT, SNES_DEVICE_ID_JOYPAD_START, SNES_DEVICE_ID_JOYPAD_Y,
    SNES_DEVICE_ID_JOYPAD_B, SNES_DEVICE_ID_JOYPAD_X, SNES_DEVICE_ID_JOYPAD_A, SNES_DEVICE_ID_JOYPAD_L,
    SNES_DEVICE_ID_JOYPAD_R};
  f = fopen(argv[2], "r"); if (!f) { perror("input"); return 1; }
  char line[512];
  while (fgets(line, sizeof line, f)) {
    if (line[0] != '|') continue;
    std::vector<std::string> fld; std::string s(line + 1);
    size_t p; while ((p = s.find('|')) != std::string::npos) { fld.push_back(s.substr(0, p)); s = s.substr(p + 1); }
    if (fld.size() < 3) continue;
    if (fld[0].find_first_not_of('.') != std::string::npos) { fprintf(stderr, "reset/power column used: unsupported\n"); return 1; }
    for (int k = 0; k < 2; k++) {
      uint16_t v = 0; const std::string &q = fld[1 + k];
      for (int i = 0; i < 12 && i < (int)q.size(); i++) if (q[i] != '.' && q[i] != ' ') v |= 1u << map[i];
      pad[k].push_back(v);
    }
  }
  fclose(f);
  SNES::interface();  // the callback setters dereference it
  snes_set_allocSharedMemory(alloc_mem);
  snes_set_freeSharedMemory(free_mem);
  snes_init();
  snes_set_video_refresh(video);
  snes_set_audio_sample(audio);
  snes_set_input_poll(poll);
  snes_set_input_state(state);
  if (!snes_load_cartridge_normal(nullptr, rom.data(), rom.size())) { fprintf(stderr, "load failed\n"); return 1; }
  snes_set_controller_port_device(SNES_PORT_1, SNES_DEVICE_JOYPAD);
  snes_set_controller_port_device(SNES_PORT_2, SNES_DEVICE_JOYPAD);
  // As BizHawk 1.11.6's LibsnesCore: power again after the load, and (deterministic mode, always on
  // for the compatibility profile) serialise the core at load and before every frame. Serialising
  // runs bsnes's threads to their save points (system.runtosave), which moves the timing.
  snes_power();
  if (const char *t = getenv("V087_TRACE")) {
    if (sscanf(t, "%ld:%ld", &trace_f0, &trace_f1) == 2 && getenv("V087_TRACE_OUT")) {
      trace_out = fopen(getenv("V087_TRACE_OUT"), "w");
    }
  }
  if (const char *t = getenv("V087_ENTRIES")) {
    if (sscanf(t, "%ld:%ld", &ent_f0, &ent_f1) == 2 && getenv("V087_ENTRIES_OUT"))
      ent_out = fopen(getenv("V087_ENTRIES_OUT"), "w");
  }
  std::vector<uint8_t> st(snes_serialize_size());
  const bool det = getenv("V087_NODET") == nullptr;
  if (det) snes_serialize(st.data(), st.size());
  FILE *o = fopen(argv[3], "wb"); if (!o) { perror("out"); return 1; }
  uint8_t *wram = snes_get_memory_data(SNES_MEMORY_WRAM);
  uint32_t lag = 0;
  for (long fr = 1; fr <= to; fr++) {
    cur = fr - 1; polled = false;
    if (det) snes_serialize(st.data(), st.size());
    // Tracing disassembles every instruction: switch it on for the window only.
    if (trace_out && fr == trace_f0) snes_set_trace_callback(trace_cb);
    if (trace_out && fr == trace_f1 + 1) snes_set_trace_callback(nullptr);
    if (ent_out && fr == ent_f0) snes_set_trace_callback(entries_cb);
    if (ent_out && fr == ent_f1 + 1) { snes_set_trace_callback(nullptr); break; }
    snes_run();
    if (!polled) lag++;
    if (fr >= from && fr % every == 0) {
      uint32_t h[2] = {(uint32_t)fr, lag};
      fwrite(h, 4, 2, o); fwrite(wram, 1, len, o);
    }
  }
  fclose(o);
  if (trace_out) fclose(trace_out);
  if (ent_out) entries_write();
  fprintf(stderr, "v087ref: %ld frames, %u lag, %zu input lines\n", to, lag, pad[0].size());
  return 0;
}
