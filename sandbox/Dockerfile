FROM alpine:3.20

# 1. Установка Lua 5.4 и сокетов
# 2. Создание симлинка lua -> lua5.4
# 3. Создание системного непривилегированного пользователя luabox
RUN apk add --no-cache lua5.4 lua5.4-socket && \
    ln -sf /usr/bin/lua5.4 /usr/bin/lua && \
    addgroup -S luabox && adduser -S luabox -G luabox

WORKDIR /usr/src/app

# Копируем скрипты с владельцем root и правами "только чтение и исполнение" (555)
COPY --chown=root:root repl_daemon.lua repl_client.lua ./
RUN chmod 555 repl_daemon.lua repl_client.lua

# Переключаемся на непривилегированного пользователя
USER luabox

# Запуск демона
CMD ["/usr/bin/lua5.4", "./repl_daemon.lua"]