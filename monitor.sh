#!/usr/bin/env bash
# monitor.sh — мониторинг контейнеров LuaBox

echo "=== Статус основного бота ==="
docker ps --filter "name=luaboxbot" --format "table {{.Names}}\t{{.Status}}\t{{.Size}}"

echo ""
echo "=== Активные пользовательские песочницы ==="
docker ps --filter "name=lua_user_" --format "table {{.Names}}\t{{.Status}}\t{{.Size}}"

echo ""
echo "=== Потребление оперативной памяти (RAM) ==="
ACTIVE_CONTAINERS=$(docker ps -q --filter "name=lua_")
if [ -n "$ACTIVE_CONTAINERS" ]; then
    docker stats --no-stream --format "table {{.Name}}\t{{.MemUsage}}\t{{.MemPerc}}\t{{.CPUPerc}}" $ACTIVE_CONTAINERS
else
    echo "Нет активных пользовательских контейнеров."
fi

TOTAL_COUNT=$(docker ps -q --filter "name=lua_user_" | wc -l)
echo ""
echo "Всего активных пользовательских сессий: $TOTAL_COUNT"