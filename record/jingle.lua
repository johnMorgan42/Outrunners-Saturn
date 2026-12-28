BACK=tonumber(os.getenv("BACK") or 0)
MINE=false
local m=manager.machine
local cpu=m.devices[":mainpcb:maincpu"] local mm=cpu.spaces["program"]
TAP=mm:install_write_tap(0x208800,0x208803,"q",function(o,d,mk) if not MINE and mk==0xff00 and cpu.state["PC"].value==0x11ef0+BACK then return mm:read_u8(0x208801)*256 end end)
TAP2=mm:install_write_tap(0x700700,0x700703,"r",function(o,d,mk) local pc=cpu.state["PC"].value if pc<0x13000+BACK then print(string.format("D %x %x pc %x",d,mk,pc)) return 0 end end)
local n=0
local codes={} for c in os.getenv("CODES"):gmatch("%x+") do codes[#codes+1]=tonumber(c,16) end
local gap=tonumber(os.getenv("GAP")) local start=900
local function put(c) MINE=true local i=mm:read_u8(0x208801) mm:write_u8(0x208802+i,c) mm:write_u8(0x208801,(i+1)%32) MINE=false end
emu.register_frame_done(function() n=n+1
 local k=n-start if k>=0 and (k%gap==0 or k%gap==gap-60) then local i=(k//gap)*2+1+((k%gap==0) and 0 or 1) local c=codes[i] if c then put(c) print(string.format("%d %.3f %02x idx %d",n,m.time:as_double(),c,0)) elseif k>3300 then m:exit() end end
end)
