import threading
import time
from dataclasses import asdict, dataclass, field


@dataclass
class Task:
    id: int
    source_url: str
    platform: str = ""
    video_id: str = ""
    title: str = ""
    author: str = ""
    status: str = "queued"
    progress: float = 0.0
    error: str = ""
    file_path: str = ""
    width: int = 0
    height: int = 0
    created_at: float = field(default_factory=time.time)


class TaskStore:
    """内存任务表。重启后清空，已下载文件仍在磁盘。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._tasks: dict[int, Task] = {}
        self._next_id = 1

    def create(self, urls: list[str]) -> list[Task]:
        with self._lock:
            tasks = []
            for url in urls:
                task = Task(id=self._next_id, source_url=url)
                self._next_id += 1
                self._tasks[task.id] = task
                tasks.append(task)
            return tasks

    def get(self, task_id: int) -> Task | None:
        with self._lock:
            return self._tasks.get(task_id)

    def get_all(self) -> list[dict]:
        with self._lock:
            return [asdict(task) for task in self._tasks.values()]

    def update(self, task_id: int, **fields) -> None:
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                return
            for key, value in fields.items():
                setattr(task, key, value)

    def remove(self, task_ids: list[int]) -> None:
        with self._lock:
            for task_id in task_ids:
                self._tasks.pop(task_id, None)


task_store = TaskStore()
