# 01 — Sources and prior art (2026-12-23)

Question: what public material exists for a static recompilation of *Front Mission: Gun Hazard*
(Super Famicom, Square, 1996), and what does it tell us before we have the ROM?

## The game
- Japan-only Super Famicom release by Square, 1996-02-23 ([Wikipedia][wp], [TASVideos 1788G][g]).
  Aeon Genesis' project page gives the release date as 1995-02-23 ([AGTP][agtp]); Wikipedia and
  TASVideos agree on 1996, so that page is taken as a typo.
- A side-scrolling action game with RPG elements (levels, equipment, wanzer customisation, allies),
  "just under a full hundred levels" ([AGTP readme][readme]).
- The readme says it was "developed in concert with members of the team who made Assault Suits:
  Valken" ([readme][readme]). That matters here: `cybernator-recomp` is Valken. Shared engine code is
  possible but [UNVERIFIED]; check once both ROMs can be compared (sound driver, object loop, DMA
  queue idioms).

## Cartridge
- 24 Mbit HiROM, 3,145,728 bytes bare / 3,146,240 with a copier header ([readme][readme]).
- Map mode, chipset byte (SRAM size, battery, any coprocessor) and region/version bytes:
  [UNVERIFIED] until the dump is in hand. Expected to be plain HiROM + battery SRAM (it saves), no
  coprocessor; check `$C0:FFD5`/`$FFD6`/`$FFD8`.
- Same size and mapping as FF6 (`ffvi-snes-recompilation`, `vanilla_rom_size = 3145728`, HiROM),
  which our snesrecomp fork already handles.

## The good dump
TASVideos game version "Front Mission - Gun Hazard (J) [!].smc" ([1788G][g]):
- SHA-1 `65DA5AEA2B08EF8A540A86710D9F97A590184848`
- MD5 `2FE3C9AF984BD684E1FE681D2901587E`

BizHawk hashes the headerless image, and the TAS below records the same SHA-1, so these are taken
as bare-image digests (`tools/rom_intake.py` checks both).

## English translation: Aeon Genesis v1.01
`docs/research/02-agtp-patch-footprint.md` has the byte-level footprint.
- v1.00 and v1.01 both 2004-08-13; v1.01 "fixes a few text issues that got saved to the wrong file"
  ([readme][readme]). Project page: current version 1.01, released 2004-08-23 ([AGTP][agtp]).
- Distributed as `fmgh-englishpatch.zip` (`readme.txt` + `ghazard.ips`). Fetched 2026-12-23 from
  `https://aeongenesis.net/download/fmgh` and `https://fantasyanime.com/squaresoft/fmgh-englishpatch.zip`
  (byte-identical). `ghazard.ips` SHA-256 `5ac1c3885e9d7344e35e5fc85e0527157fe25c6859728be794f5e89195b60bd2`.
- It applies to a **headered** image ("make sure your ROM HAS A HEADER").
- Team: Gideon Zhi (romhacking), akujin (translation), M (script editing), Klarth (Atlas, the
  script inserter, which was written for this game).
- The readme's notes that matter for recompilation:
  - The script contains "conditional jumps (has-wanzer clauses, ally-present clauses, event flag
    tests, etc)" and "actual 65816 assembly code built directly into the script". So there is code
    in data banks, reached through the script interpreter, that static discovery will not find.
    Expect capture-driven roots (as with Valken's `$80:FE60`/`$9F:A000` hooks) and probably WRAM or
    ROM-data routines.
  - The team added "simple compression for the game's text", so the text decoder is patch code.
  - Known issues: a rare green-screen lock-up "in a particular scene near the end of the game" that
    reportedly clears after a minute or two; occasionally a letter is dropped when text is drawn.
    Both are candidates for game/patch bugs to reproduce on bsnes before blaming the port (compare
    Valken's briefing-text bug, reproduced in Mesen2).

## Tool-assisted run (input corpus)
TASVideos publication [3180M][m] (submission [5164S][s]): Hetfield90, 2:06:15.37, published
2016-07-23.
- BizHawk 1.11.6, core `BSNES` (BizHawk's libsnes/bsnes core), sync setting `Profile: Compatibility`.
- 455,271 frames from power-on (no savestate start), 228,561 rerecords. No reset or power presses
  in the input log. 174 frames carry player-2 input [UNVERIFIED why: the game is single-player as
  far as we know; check what P2 does at those frames].
- Unpatched JP ROM (header SHA-1 = the [!] dump).
- Uses one glitch: entering the first Sentinel mission as a pilot overwrites the first special-
  weapon slot's ammo with the flamethrower's (the author: "the first and only glitch used in this
  run"). Heavy luck manipulation, so RNG-exact replay is needed to stay in sync.
- Stored as `corpus/movies/3180M/hetfield90-frontmissiongunhazard.bk2` (inputs only, SHA-256
  `2e0ca614adb256264edbacbe82c16050a5d81706c2e3423604769bc6a91e17ac`).
- Sync risk: Valken's TAS (Snes9x 1.43) did not sync on modern cores. This one is bsnes-based
  (bsnes v0.87-era in BizHawk 1.11.6 [UNVERIFIED version]), so it has a better chance on the
  framework's bsnes libretro oracle, but that has to be measured. It is the unpatched JP game, so it
  exercises the code but not the patch's text paths.

## Not found yet
- No public disassembly, RAM map or Data Crystal page turned up in a first search. TCRF has a page
  (`tcrf.net/Front_Mission:_Gun_Hazard`) that could not be fetched (HTTP 526) [UNVERIFIED content].
- No other English translation or revision of the AGTP patch turned up.

[wp]: https://en.wikipedia.org/wiki/Front_Mission:_Gun_Hazard
[g]: https://tasvideos.org/1788G
[m]: https://tasvideos.org/3180M
[s]: https://tasvideos.org/5164S
[agtp]: https://aeongenesis.net/projects/fmgh
[readme]: https://fantasyanime.com/squaresoft/fmgh-englishpatch.zip
