-- Logs movie input vs what the core sees for frames 505..520, then exits (input-mapping check).
local here = debug.getinfo(1, "S").source:match("^@(.*[/\\])") or "./"
dofile(here .. "dump_params.lua")
local log = io.open(OUT .. "dump.log", "w")
client.speedmode(6400)
client.unpause()
local function keys(t)
  local s = {}
  for k, v in pairs(t) do if v == true then s[#s + 1] = k end end
  table.sort(s)
  return table.concat(s, ",")
end
log:write("buttons: " .. keys(setmetatable({}, {})) .. "\n")
local first = true
while emu.framecount() < 520 do
  emu.frameadvance()
  local f = emu.framecount()
  if first then
    local all = {}
    for k, _ in pairs(joypad.get()) do all[#all + 1] = k end
    table.sort(all)
    log:write("joypad keys: " .. table.concat(all, ",") .. "\n")
    first = false
  end
  if f >= 505 then
    log:write(string.format("f %d lag %s movie[%s] pad[%s]\n", f, tostring(emu.islagged()),
              keys(movie.getinput(f - 1)), keys(joypad.get())))
  end
end
log:close()
client.exit()
