local socket = require("socket")

local raw_arg = arg[1] or ""
local code = ""

-- Если передан HEX, декодируем его, иначе используем как есть
if raw_arg:match("^%x+$") and (#raw_arg % 2 == 0) then
    code = (raw_arg:gsub("..", function(cc)
        return string.char(tonumber(cc, 16))
    end))
else
    code = raw_arg
end

local client = socket.tcp()
client:settimeout(5)

local success, err = client:connect("127.0.0.1", 6000)
if not success then
    io.stderr:write("Could not connect to REPL daemon: " .. tostring(err) .. "\n")
    os.exit(1)
end

-- Передаем декодированный код в демон repl_daemon.lua
client:send(code)
client:shutdown("send")

local response, recv_err = client:receive("*a")
if response then
    io.write(response)
end

client:close()
