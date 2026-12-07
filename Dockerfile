FROM python:3.12-slim

# Отключаем буферизацию вывода Python (чтобы логи в docker logs появлялись мгновенно)
# и запрещаем создание .pyc файлов
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

# Устанавливаем зависимости
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Копируем исходный код бота
COPY . .

# Точка входа
CMD ["python", "bot.py"]