-- BizHawk 2.9.1 (core BSNES = bsnes v87, Compatibility profile): play the loaded movie unthrottled
-- and write WRAM snapshots, the reference RAM the 51,874 desync never had (docs/research/09).
--
-- Reads its parameters from dump_params.lua beside this file (written by tools/oracle/bh_ref.py):
--   OUT = "/abs/dir/", FROM = first frame, TO = last frame, EVERY = stride, LEN = bytes from $7E:0000
-- Output: OUT.."wram.bin", records of u32 LE frame (emu.framecount() after the advance), u32 LE
-- lag count, then LEN bytes of WRAM. OUT.."dump.log": start/end lines and timing. Exits the client.
local here = debug.getinfo(1, "S").source:match("^@(.*[/\\])") or "./"
dofile(here .. "dump_params.lua")

local log = io.open(OUT .. "dump.log", "w")
local out = io.open(OUT .. "wram.bin", "wb")
log:write(string.format("start frame %d movie %s core %s\n", emu.framecount(), movie.mode(),
                        tostring(emu.getsystemid())))
log:write("domains: " .. table.concat(memory.getmemorydomainlist(), ",") .. "\n")
log:flush()
client.speedmode(6400)
client.invisibleemulation(true)
client.unpause()

local function u32(n)
  return string.char(n & 0xFF, (n >> 8) & 0xFF, (n >> 16) & 0xFF, (n >> 24) & 0xFF)
end

local t0 = os.clock()
while true do
  emu.frameadvance()
  local f = emu.framecount()
  if f >= FROM and (f - FROM) % EVERY == 0 then
    local a = memory.read_bytes_as_array(0, LEN, "WRAM")
    local parts = { u32(f), u32(emu.lagcount()) }
    for i = 1, LEN, 4096 do
      parts[#parts + 1] = string.char(table.unpack(a, i, math.min(i + 4095, LEN)))
    end
    out:write(table.concat(parts))
  end
  if f % 5000 == 0 then
    log:write(string.format("frame %d secs %.1f lag %d\n", f, os.clock() - t0, emu.lagcount()))
    log:flush()
  end
  if f >= TO or movie.mode() == "FINISHED" then break end
end
out:close()
log:write(string.format("done frame %d secs %.1f lag %d movie %s\n", emu.framecount(), os.clock() - t0,
                        emu.lagcount(), movie.mode()))
log:close()
client.exit()
