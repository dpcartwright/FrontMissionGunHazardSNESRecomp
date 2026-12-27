-- No movie: hold P1 Start on frames FROM..TO via joypad.set and log $7E:0046 (frame counter; it
-- stops when the intro is skipped, as in the port's run of the movie at 536) every 10 frames to 700.
local here = debug.getinfo(1, "S").source:match("^@(.*[/\\])") or "./"
dofile(here .. "dump_params.lua")
local log = io.open(OUT .. "dump.log", "w")
client.speedmode(6400)
client.unpause()
while emu.framecount() < 700 do
  local f = emu.framecount() + 1
  if f >= FROM and f <= TO then joypad.set({ ["P1 Start"] = true }) end
  emu.frameadvance()
  if f % 10 == 0 or (f >= FROM and f <= TO + 5) then
    log:write(string.format("f %d $0046=%02X lag %s\n", f, memory.read_u8(0x46, "WRAM"), tostring(emu.islagged())))
  end
end
log:close()
client.exit()
