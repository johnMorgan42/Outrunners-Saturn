BACK=tonumber(os.getenv("BACK") or 0)
local m=manager.machine local cpu=m.devices[":mainpcb:maincpu"] local mm=cpu.spaces["program"]
TAP=mm:install_write_tap(0x208800,0x208803,"q",function(o,d,mk) if mk==0xff00 and cpu.state["PC"].value==0x11ef0+BACK then return mm:read_u8(0x208801)*256 end end)
local steps={} for s in os.getenv("CODES"):gmatch("[^ ]+") do steps[#steps+1]=s end
local n=0 local cur={}
local function W(a,v) mm:write_u8(0x700700+a,v) end
T2=mm:install_write_tap(0x700710,0x70071b,"r",function(o,d,mk) local pc=cpu.state["PC"].value if pc>0x11f00+BACK and pc<0x12030+BACK then return mm:read_u32(o&~3) end end)
emu.register_frame_done(function() n=n+1 if n==880 then W(0x13,tonumber(os.getenv("ENGINE") or 5)) W(0x14,0x10) W(0x10,1) W(0x12,0xa0) end if n<900 then return end
 local i=(n-900)//150+1 local s=steps[i] if not s then m:exit() return end
 if (n-900)%150==0 then for kv in s:gmatch("[^,]+") do local k,v=kv:match("(%x+)=(%x+)") cur[tonumber(k,16)]=tonumber(v,16) end
  print(string.format("%d %.3f %s idx 0",n,m.time:as_double(),s)) end
 if (n-900)%150==80 then local z="S " for a=0x700710,0x70071f do z=z..string.format("%02x ",mm:read_u8(a)) end print(z) end
 for k,v in pairs(cur) do W(k,v) end
end)
