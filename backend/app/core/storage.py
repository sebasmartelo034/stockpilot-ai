"""Almacenamiento de documentos originales y archivos generados.

- local: carpeta en disco (desarrollo o un solo servidor).
- gcs: Google Cloud Storage (publicación en Google Cloud Run).
- r2: Cloudflare R2 (compatible con S3).
"""
from __future__ import annotations

from pathlib import Path
from typing import Protocol

from app.core.config import Settings


class Storage(Protocol):
    def put(self, key: str, content: bytes, content_type: str) -> None: ...
    def get(self, key: str) -> bytes: ...


class LocalStorage:
    def __init__(self, root: str):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if self.root not in p.parents:
            raise ValueError("Ruta de almacenamiento inválida.")
        return p

    def put(self, key: str, content: bytes, content_type: str) -> None:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_bytes(content)
        tmp.replace(p)

    def get(self, key: str) -> bytes:
        return self._path(key).read_bytes()


class R2Storage:
    def __init__(self, account_id: str, access_key_id: str, secret_access_key: str, bucket: str):
        import boto3  # dependencia solo necesaria con R2

        self.bucket = bucket
        self.client = boto3.client(
            "s3",
            endpoint_url=f"https://{account_id}.r2.cloudflarestorage.com",
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
            region_name="auto",
        )

    def put(self, key: str, content: bytes, content_type: str) -> None:
        self.client.put_object(Bucket=self.bucket, Key=key, Body=content, ContentType=content_type)

    def get(self, key: str) -> bytes:
        return self.client.get_object(Bucket=self.bucket, Key=key)["Body"].read()


class GCSStorage:
    """Usa las credenciales de la cuenta de servicio de Cloud Run (no requiere claves en el código)."""

    def __init__(self, bucket: str):
        from google.cloud import storage  # dependencia solo necesaria con GCS

        self.bucket = storage.Client().bucket(bucket)

    def put(self, key: str, content: bytes, content_type: str) -> None:
        self.bucket.blob(key).upload_from_string(content, content_type=content_type)

    def get(self, key: str) -> bytes:
        return self.bucket.blob(key).download_as_bytes()


_storage: Storage | None = None


def get_storage_from_settings(settings: Settings) -> Storage:
    global _storage
    if _storage is None:
        if settings.storage_backend == "gcs":
            if not settings.gcs_bucket:
                raise RuntimeError("Falta GCS_BUCKET para usar Google Cloud Storage.")
            _storage = GCSStorage(settings.gcs_bucket)
        elif settings.storage_backend == "r2":
            if not all([settings.r2_account_id, settings.r2_access_key_id, settings.r2_secret_access_key, settings.r2_bucket]):
                raise RuntimeError("Faltan variables R2_* para usar Cloudflare R2.")
            _storage = R2Storage(settings.r2_account_id, settings.r2_access_key_id, settings.r2_secret_access_key, settings.r2_bucket)  # type: ignore[arg-type]
        else:
            _storage = LocalStorage(settings.local_storage_dir)
    return _storage
