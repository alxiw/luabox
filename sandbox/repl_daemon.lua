local socket = require("socket")

-- Настройки безопасности
local INSTRUCTION_LIMIT = 500000 -- ~0.1-0.3 сек CPU
local MAX_MEMORY_KB = 16 * 1024  -- 16 МБ (с запасом под жёсткий Docker-лимит 24 МБ)

-- Приватная таблица-маркер для гарантированной защиты от подделки пользователем
local EXIT_SIGNAL = {}

-- Фабрика для создания чистого окружения сессии
local function create_session()
    local env = {}

    -- Копируем безопасные базовые функции
    local allowed_globals = {
        "assert", "error", "ipairs", "next", "pairs", "pcall", "print",
        "select", "tonumber", "tostring", "type", "unpack", "_VERSION",
        "xpcall", "math", "string", "table", "utf8", "coroutine"
    }

    for _, name in ipairs(allowed_globals) do
        if _G[name] then
            if type(_G[name]) == "table" then
                -- Поверхностная копия стандартных библиотек
                env[name] = {}
                for k, v in pairs(_G[name]) do env[name][k] = v end
            else
                env[name] = _G[name]
            end
        end
    end

    -- Безопасный subset os
    env.os = {
        clock = os.clock,
        date = os.date,
        difftime = os.difftime,
        time = os.time,
        exit = function()
            error(EXIT_SIGNAL)
        end,
        execute = function()
            error("os.execute() is forbidden", 0)
        end
    }

    -- debug, io, package полностью удалены из окружения, _G зацикливается на само окружение
    env._G = env
    return env
end

local server = assert(socket.bind("127.0.0.1", 6000))
local ip, port = server:getsockname()
io.stderr:write(string.format("Stateful Lua REPL daemon listening on %s:%d\n", ip, port))

local session_env = create_session()

while true do
    local client = server:accept()
    if client then
        client:settimeout(10)
        local raw_code = client:receive("*a")

        if raw_code and raw_code ~= "" then
            local output = {}

            -- Локальный перехват вывода print
            session_env.print = function(...)
                local args = {...}
                for i = 1, #args do
                    table.insert(output, tostring(args[i]))
                    if i < #args then table.insert(output, "\t") end
                end
                table.insert(output, "\n")
            end

            -- Сначала пробуем вычислить выражение, затем блок кода
            local chunk, compile_err = load("return " .. raw_code, "chunk", "t", session_env)
            if not chunk then
                chunk, compile_err = load(raw_code, "chunk", "t", session_env)
            end

            if chunk then
                local counter = 0
                -- Жесткий счетчик инструкций
                debug.sethook(function()
                    counter = counter + 1000
                    if counter > INSTRUCTION_LIMIT then
                        debug.sethook()
                        error("Execution timeout: instruction limit exceeded", 0)
                    end
                end, "", 1000)

                local results = table.pack(pcall(chunk))
                local success = results[1]
                debug.sethook() -- Снимаем хук после выполнения

                if not success then
                    local err = results[2]
                    if err == EXIT_SIGNAL then
                        session_env = create_session()
                        collectgarbage("collect")
                        table.insert(output, "Session has been reset.\n")
                    else
                        table.insert(output, "[Error] " .. tostring(err) .. "\n")
                    end
                elseif results.n > 1 then
                    local ret_parts = {}
                    for i = 2, results.n do
                        table.insert(ret_parts, tostring(results[i]))
                    end
                    table.insert(output, table.concat(ret_parts, "\t") .. "\n")
                end

                -- Предупреждение о высоком потреблении RAM внутри Lua
                local current_mem_kb = collectgarbage("count")
                if current_mem_kb > MAX_MEMORY_KB then
                    table.insert(output, string.format("[Warning] High memory usage: %.2f MB / 24 MB\n", current_mem_kb / 1024))
                end
            else
                table.insert(output, "[Syntax Error] " .. tostring(compile_err) .. "\n")
            end

            local payload = table.concat(output)
            client:send(payload)
        end

        client:close()
    end
end
