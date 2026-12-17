"""Private Supabase S3 storage. All downloads remain behind Django's authorized routes."""
from io import BytesIO
from tempfile import SpooledTemporaryFile
from pathlib import PurePosixPath
import mimetypes

from django.conf import settings
from django.core.files import File
from django.core.files.storage import Storage
from django.core.exceptions import SuspiciousFileOperation
from django.utils.deconstruct import deconstructible
from django.utils.functional import cached_property


@deconstructible
class SupabaseStorage(Storage):
    @cached_property
    def client(self):
        import boto3
        from botocore.config import Config
        return boto3.client("s3", endpoint_url=settings.SUPABASE_S3_ENDPOINT,
                            region_name=settings.SUPABASE_S3_REGION,
                            aws_access_key_id=settings.SUPABASE_S3_ACCESS_KEY,
                            aws_secret_access_key=settings.SUPABASE_S3_SECRET_KEY,
                            config=Config(signature_version="s3v4", s3={"addressing_style": "path"},
                                          request_checksum_calculation="when_required", response_checksum_validation="when_required",
                                          connect_timeout=5, read_timeout=20, retries={"max_attempts": 2}))

    @property
    def bucket(self):
        return settings.SUPABASE_STORAGE_BUCKET

    @staticmethod
    def key(name):
        name = str(name).replace("\\", "/")
        if not name or name.startswith("/") or ".." in PurePosixPath(name).parts:
            raise SuspiciousFileOperation("Invalid storage path")
        return name

    def _open(self, name, mode="rb"):
        if mode not in ("r", "rb"):
            raise ValueError("Storage opens files for reading only")
        data = self.client.get_object(Bucket=self.bucket, Key=self.key(name))["Body"]
        file = SpooledTemporaryFile(max_size=2*1024*1024, mode="w+b")
        try:
            for chunk in data.iter_chunks(chunk_size=64*1024):
                file.write(chunk)
            file.seek(0)
        except Exception:
            file.close()
            raise
        finally:
            data.close()
        return File(file, name=name)

    def _save(self, name, content):
        key = self.key(name)
        content.seek(0)
        self.client.put_object(Bucket=self.bucket, Key=key, Body=content.read(),
                               ContentType=mimetypes.guess_type(key)[0] or "application/octet-stream")
        return key

    def delete(self, name):
        if name:
            self.client.delete_object(Bucket=self.bucket, Key=self.key(name))

    def exists(self, name):
        from botocore.exceptions import ClientError
        key = self.key(name)
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
            return True
        except ClientError as exc:
            if str(exc.response.get("Error", {}).get("Code")) not in ("404", "NoSuchKey", "NotFound"):
                raise
            # Django maintenance checks whether the drafts prefix exists.
            if key == "drafts":
                return bool(self.client.list_objects_v2(Bucket=self.bucket, Prefix="drafts/", MaxKeys=1).get("Contents"))
            return False

    def size(self, name):
        return self.client.head_object(Bucket=self.bucket, Key=self.key(name))["ContentLength"]

    def get_modified_time(self, name):
        return self.client.head_object(Bucket=self.bucket, Key=self.key(name))["LastModified"]

    def listdir(self, path):
        prefix = self.key(path).rstrip("/") + "/" if path else ""
        dirs, files = set(), set()
        for page in self.client.get_paginator("list_objects_v2").paginate(Bucket=self.bucket, Prefix=prefix, Delimiter="/"):
            dirs.update(row["Prefix"][len(prefix):].rstrip("/") for row in page.get("CommonPrefixes", []))
            files.update(row["Key"][len(prefix):] for row in page.get("Contents", []) if row["Key"] != prefix)
        return sorted(dirs), sorted(files)

    def url(self, name):
        raise NotImplementedError("Private media is served by permission-checked Django views.")
