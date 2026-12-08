import html
from typing import List

TELEGRAM_MAX_LENGTH = 4096
# Безопасный размер текстового чанка с учетом служебных HTML-тегов
CHUNK_SIZE = 3800


def escape_html(text: str) -> str:
    """Экранирует специальные символы HTML."""
    return html.escape(text, quote=False)


def _split_into_chunks(text: str, max_chunk_size: int = CHUNK_SIZE) -> List[str]:
    """
    Разбивает текст построчно, предотвращая переполнение буфера одного сообщения.
    """
    lines = text.splitlines(keepends=True)
    chunks: List[str] = []
    current_chunk: List[str] = []
    current_len = 0

    for line in lines:
        if current_len + len(line) > max_chunk_size:
            if current_chunk:
                chunks.append("".join(current_chunk))
                current_chunk = []
                current_len = 0

            # Если сама строка больше максимального чанка, режем принудительно
            while len(line) > max_chunk_size:
                chunks.append(line[:max_chunk_size])
                line = line[max_chunk_size:]

        current_chunk.append(line)
        current_len += len(line)

    if current_chunk:
        chunks.append("".join(current_chunk))

    return chunks or [""]


def format_lua_output(output: str) -> List[str]:
    """
    Форматирует сырой stdout/stderr в список сообщений с подсветкой Lua-кода.
    Возвращает пустой список, если вывод полностью отсутствует.
    """
    if not output:
        return []

    if not output.strip():
        line_count = max(1, output.count("\n"))
        cleaned = "-- (empty line)" if line_count == 1 else f"-- ({line_count} empty lines)"
    else:
        cleaned = output.rstrip()

    chunks = _split_into_chunks(cleaned)
    total_parts = len(chunks)
    messages: List[str] = []

    for idx, chunk in enumerate(chunks, start=1):
        escaped_chunk = escape_html(chunk)
        header = f"<b>[Part {idx}/{total_parts}]</b>\n" if total_parts > 1 else ""
        messages.append(
            f"{header}<pre><code class=\"language-lua\">{escaped_chunk}</code></pre>"
        )

    return messages

