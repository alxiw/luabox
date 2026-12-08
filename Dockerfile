FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Отключаем буферизацию вывода Python (чтобы логи в docker logs появлялись мгновенно),
# запрещаем создание .pyc файлов и настраиваем uv для контейнера
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

# Устанавливаем зависимости по lockfile (отдельным слоем для кэширования)
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-install-project

# Копируем исходный код бота
COPY . .

# Точка входа
CMD ["python", "bot.py"]