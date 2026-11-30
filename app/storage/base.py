from abc import ABC, abstractmethod


class StorageBackend(ABC):
    @abstractmethod
    async def upload(self, key: str, data: bytes, content_type: str) -> str:
        """Uploads data and returns the accessible storage URL or relative path."""

    @abstractmethod
    async def download(self, key: str) -> bytes:
        """Downloads data by key."""

    @abstractmethod
    async def delete(self, key: str) -> None:
        """Deletes data by key."""

