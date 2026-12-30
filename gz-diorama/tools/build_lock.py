"""Serialize writers to the same checkout's raster intermediates and manifests."""
from contextlib import contextmanager
import os


@contextmanager
def city_build():
    # Lock this checkout's own file. Closing the descriptor releases the lock
    # even when the process is interrupted. No stale PID file to clean up.
    with open(__file__, "rb") as handle:
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBRLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (BlockingIOError, PermissionError):
            raise SystemExit("同一工作区正在生成城市素材或打包。请在当前构建结束后再试。")
        yield
