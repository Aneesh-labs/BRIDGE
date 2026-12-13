"""Provider-independent persistent object storage package."""

from .base import (
    FileStorageReference,
    ObjectMetadata,
    ObjectStorageProvider,
    build_tenant_object_key,
    compute_sha256,
    sanitize_object_name,
    validate_storage_key,
)
from .exceptions import StorageError
from .factory import create_storage_provider
from .local import LocalStorageProvider
from .s3 import S3ObjectStorageProvider

__all__ = [
    "FileStorageReference",
    "LocalStorageProvider",
    "ObjectMetadata",
    "ObjectStorageProvider",
    "S3ObjectStorageProvider",
    "StorageError",
    "build_tenant_object_key",
    "compute_sha256",
    "create_storage_provider",
    "sanitize_object_name",
    "validate_storage_key",
]
