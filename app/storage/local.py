from pathlib import Path

from app.storage.base import StorageBackend


class LocalStorage(StorageBackend):
    def __init__(self, base_path: str = "./uploads") -> None:
        self.base_path = Path(base_path)
        self.base_path.mkdir(parents=True, exist_ok=True)

    def _resolve(self, key: str) -> Path:
        # Prevent directory traversal
        safe_key = key.lstrip("/\\")
        if safe_key.startswith("uploads/") or safe_key.startswith("uploads\\"):
            safe_key = safe_key[8:]
        target = (self.base_path / safe_key).resolve()
        if not str(target).startswith(str(self.base_path.resolve())):
            raise ValueError(f"Invalid path traversal attempt: {key}")
        return target

    async def upload(self, key: str, data: bytes, content_type: str) -> str:
        target = self._resolve(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        safe_key = key.lstrip("/\\").replace("\\", "/")
        return f"/uploads/{safe_key}"

    async def download(self, key: str) -> bytes:
        target = self._resolve(key)
        if not target.is_file():
            raise FileNotFoundError(f"Key not found in local storage: {key}")
        return target.read_bytes()

    async def delete(self, key: str) -> None:
        target = self._resolve(key)
        if target.is_file():
            target.unlink()

