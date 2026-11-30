from app.config import settings
from app.storage.base import StorageBackend
from app.storage.local import LocalStorage

_storage_instance: StorageBackend | None = None


def get_storage() -> StorageBackend:
    global _storage_instance
    if _storage_instance is None:
        if settings.STORAGE_BACKEND == "local":
            _storage_instance = LocalStorage(base_path=settings.STORAGE_PATH)
        else:
            # Fallback to local storage if S3 is not yet configured
            _storage_instance = LocalStorage(base_path=settings.STORAGE_PATH)
    return _storage_instance


__all__ = ["LocalStorage", "StorageBackend", "get_storage"]

