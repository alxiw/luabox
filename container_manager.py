import asyncio
import logging
import time
from pathlib import Path
from typing import Dict, Optional, Tuple

import docker
from docker.errors import APIError, NotFound

from config import config

logger = logging.getLogger(__name__)


class LuaContainerManager:
    """Управляет пулом контейнеров пользовательских REPL-сессий."""

    def __init__(self):
        self.client = docker.from_env()
        self.user_locks: Dict[int, asyncio.Lock] = {}
        self.last_activity: Dict[int, float] = {}
        self._pruner_task: Optional[asyncio.Task] = None

    def _get_container_name(self, chat_id: int) -> str:
        return f"lua_user_{chat_id}"

    def get_lock(self, chat_id: int) -> asyncio.Lock:
        """Возвращает персональный мьютекс пользователя для сериализации запросов."""
        if chat_id not in self.user_locks:
            self.user_locks[chat_id] = asyncio.Lock()
        return self.user_locks[chat_id]

    async def start_background_pruner(self) -> None:
        """Инициализирует фоновую корутину очистки неактивных контейнеров."""
        if self._pruner_task is None or self._pruner_task.done():
            self._pruner_task = asyncio.create_task(self._prune_loop())
            logger.info("Background TTL pruner worker started.")

    async def stop_background_pruner(self) -> None:
        """Корректно останавливает фоновый воркер."""
        if self._pruner_task and not self._pruner_task.done():
            self._pruner_task.cancel()
            try:
                await self._pruner_task
            except asyncio.CancelledError:
                pass
            logger.info("Background TTL pruner worker stopped.")

    async def _prune_loop(self) -> None:
        ttl_seconds = config.container_ttl_minutes * 60
        while True:
            try:
                await asyncio.sleep(config.cleanup_interval_seconds)
                now = time.time()
                expired_users = [
                    chat_id
                    for chat_id, last_seen in list(self.last_activity.items())
                    if now - last_seen > ttl_seconds
                ]

                for chat_id in expired_users:
                    lock = self.get_lock(chat_id)
                    if not lock.locked():
                        async with lock:
                            await asyncio.to_thread(self.stop_container, chat_id)
                            self.last_activity.pop(chat_id, None)
                            self.user_locks.pop(chat_id, None)
                            logger.info("Session for chat_id=%d expired and removed due to timeout of inactivity.", chat_id)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.error("Error in TTL cleanup loop: %s", exc, exc_info=True)

    def ensure_image(self) -> None:
        """Гарантирует наличие образа песочницы (собирает локально или скачивает из registry)."""
        image_name = config.sandbox_image
        try:
            self.client.images.get(image_name)
            return
        except docker.errors.ImageNotFound:
            pass

        if "/" in image_name:
            logger.info("Image %s not found locally. Pulling from registry...", image_name)
            self.client.images.pull(image_name)
            logger.info("Image %s pulled successfully.", image_name)
            return

        sandbox_dir = Path(__file__).resolve().parent / "sandbox"
        if not sandbox_dir.is_dir():
            raise FileNotFoundError(
                f"Local sandbox image '{image_name}' not found and build context '{sandbox_dir}' does not exist."
            )

        logger.info("Local image %s not found. Building from %s...", image_name, sandbox_dir)
        self.client.images.build(path=str(sandbox_dir), tag=image_name, rm=True)
        logger.info("Image %s built successfully.", image_name)

    def ensure_container(self, chat_id: int) -> docker.models.containers.Container:
        """Гарантирует существование и рабочий статус контейнера пользователя."""
        name = self._get_container_name(chat_id)
        try:
            container = self.client.containers.get(name)
            if container.status != "running":
                container.start()
            return container
        except NotFound:
            logger.info("Spawning new sandbox container for chat_id=%d", chat_id)
            self.ensure_image()

            return self.client.containers.run(
                image=config.sandbox_image,
                name=name,
                detach=True,
                network_mode="none",
                mem_limit=config.container_mem_limit,
                memswap_limit=config.container_mem_limit,
                restart_policy={"Name": "no"},
            )

    async def execute_lua(self, chat_id: int, code: str) -> Tuple[int, str]:
        """
        Выполняет код Lua в контейнере пользователя через сокет stdin.
        Сериализует вызовы с защитой от одновременных запросов.
        """
        lock = self.get_lock(chat_id)
        if lock.locked():
            return -1, "⚠️ A previous command is still running. Please wait."

        async with lock:
            self.last_activity[chat_id] = time.time()
            return await asyncio.to_thread(self._sync_execute_stream, chat_id, code)

    def _sync_execute_stream(self, chat_id: int, code: str) -> Tuple[int, str]:
        """
        Передача кода в repl_client.lua через API Docker exec.
        """
        try:
            container = self.ensure_container(chat_id)

            # Кодируем код в hex-строку для безопасной передачи без проблем с экранированием
            hex_payload = code.encode("utf-8").hex()

            # Запускаем через sh -c с автоопределением (сначала lua5.4, если нет — lua)
            exec_cmd = [
                "sh", "-c",
                f"if command -v lua5.4 >/dev/null 2>&1; then "
                f"  exec lua5.4 ./repl_client.lua {hex_payload}; "
                f"else "
                f"  exec lua ./repl_client.lua {hex_payload}; "
                f"fi"
            ]

            exec_res = container.exec_run(
                cmd=exec_cmd,
                stdout=True,
                stderr=True,
                demux=False,
            )

            output = exec_res.output.decode("utf-8", errors="replace") if exec_res.output else ""
            return exec_res.exit_code, output

        except APIError as exc:
            # Код 137 сигнализирует об отстреле контейнера ядром Linux (Out of Memory)
            if "137" in str(exc):
                self.stop_container(chat_id)
                return 137, "💥 Memory Limit Exceeded (OOM Killer). Container has been reset."
            return 1, f"Docker API Error: {str(exc)}"
        except Exception as exc:
            logger.error("Critical execution error for chat_id=%d: %s", chat_id, exc, exc_info=True)
            return 1, f"Internal Error: {str(exc)}"

    def stop_container(self, chat_id: int) -> None:
        """Останавливает и принудительно удаляет контейнер пользователя."""
        name = self._get_container_name(chat_id)
        try:
            container = self.client.containers.get(name)
            container.remove(force=True)
            logger.info("Container %s successfully removed.", name)
        except NotFound:
            pass
        except Exception as exc:
            logger.warning("Failed to remove container %s: %s", name, exc)
        finally:
            self.last_activity.pop(chat_id, None)

