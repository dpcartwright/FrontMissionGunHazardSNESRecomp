-- BizHawk 1.11.6 (Lua 5.1, core BSNES = libsneshawk-32-compatibility, the movie's own emulator)
-- under Wine: same records as dump.lua (u32 LE frame, u32 LE lag count, LEN bytes of WRAM from
-- $7E:0000), parameters from dump_params.lua beside this file. Lua 5.1 has no bitwise operators.
local here = "C:\\bh116\\work\\"
dofile(here .. "dump_params.lua")

local log = io.open(OUT .. "dump.log", "w")
local out = io.open(OUT .. "wram.bin", "wb")
log:write("start frame " .. emu.framecount() .. " movie " .. tostring(movie.mode()) .. "\n")
log:flush()
client.speedmode(6400)
client.unpause()
memory.usememorydomain("WRAM")
if LOAD ~= nil then                 -- resume a long run from a state saved by an earlier part
  savestate.load(LOAD)
  log:write("loaded " .. LOAD .. " at frame " .. emu.framecount() .. "\n")
end

local function u32(n)
  return string.char(n % 256, math.floor(n / 256) % 256, math.floor(n / 65536) % 256,
                     math.floor(n / 16777216) % 256)
end

local base = nil   -- readbyterange's first key: 0 or 1 (checked once)
local t0 = os.clock()
while true do
  emu.frameadvance()
  local f = emu.framecount()
  if f >= FROM and (f - FROM) % EVERY == 0 then
    local t = memory.readbyterange(0, LEN)
    if base == nil then
      base = (t[0] ~= nil) and 0 or 1
      log:write("readbyterange base " .. base .. "\n")
    end
    local parts = { u32(f), u32(emu.lagcount()) }
    for i = 0, LEN - 1 do parts[#parts + 1] = string.char(t[i + base] or 0) end
    out:write(table.concat(parts))
  end
  if f % 5000 == 0 then
    log:write("frame " .. f .. " secs " .. (os.clock() - t0) .. " lag " .. emu.lagcount() .. "\n")
    log:flush()
  end
  if f >= TO or movie.mode() == "FINISHED" then
    if SAVE ~= nil then savestate.save(SAVE); log:write("saved " .. SAVE .. "\n") end
    break
  end
end
out:close()
log:write("done frame " .. emu.framecount() .. " secs " .. (os.clock() - t0) .. " lag " .. emu.lagcount() ..
          " movie " .. tostring(movie.mode()) .. "\n")
log:close()
client.exit()
