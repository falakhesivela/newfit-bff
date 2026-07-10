import mimetypes
import os
import uuid
from urllib.parse import quote

import boto3
from botocore.client import Config
from dotenv import load_dotenv
from fastapi import HTTPException
from sqlmodel import SQLModel

load_dotenv()

ALLOWED_CONTENT_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/gif",
}


class PresignUploadRequest(SQLModel):
    filename: str
    content_type: str


class PresignUploadResponse(SQLModel):
    upload_url: str
    public_url: str
    key: str


class R2Service:
    @staticmethod
    def _settings() -> dict[str, str]:
        account_id = os.getenv("R2_ACCOUNT_ID")
        access_key = os.getenv("R2_ACCESS_KEY_ID")
        secret_key = os.getenv("R2_SECRET_ACCESS_KEY")
        bucket = os.getenv("R2_BUCKET_NAME")
        public_base = os.getenv("R2_PUBLIC_BASE_URL", "").rstrip("/")

        missing = [
            name
            for name, value in {
                "R2_ACCOUNT_ID": account_id,
                "R2_ACCESS_KEY_ID": access_key,
                "R2_SECRET_ACCESS_KEY": secret_key,
                "R2_BUCKET_NAME": bucket,
                "R2_PUBLIC_BASE_URL": public_base,
            }.items()
            if not value
        ]
        if missing:
            raise HTTPException(
                status_code=500,
                detail=f"R2 is not configured. Missing: {', '.join(missing)}",
            )

        return {
            "account_id": account_id,
            "access_key": access_key,
            "secret_key": secret_key,
            "bucket": bucket,
            "public_base": public_base,
        }

    @staticmethod
    def _client():
        settings = R2Service._settings()
        endpoint = f"https://{settings['account_id']}.r2.cloudflarestorage.com"
        return boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=settings["access_key"],
            aws_secret_access_key=settings["secret_key"],
            config=Config(signature_version="s3v4"),
            region_name="auto",
        )

    @staticmethod
    def _extension(filename: str, content_type: str) -> str:
        guessed = mimetypes.guess_extension(content_type) or ""
        if guessed == ".jpe":
            guessed = ".jpg"
        if guessed:
            return guessed

        if "." in filename:
            return f".{filename.rsplit('.', 1)[-1].lower()}"
        return ""

    @staticmethod
    def create_presigned_upload(
        request: PresignUploadRequest,
    ) -> PresignUploadResponse:
        if request.content_type not in ALLOWED_CONTENT_TYPES:
            raise HTTPException(status_code=400, detail="Unsupported file type")

        settings = R2Service._settings()
        extension = R2Service._extension(request.filename, request.content_type)
        key = f"products/{uuid.uuid4().hex}{extension}"
        client = R2Service._client()

        upload_url = client.generate_presigned_url(
            "put_object",
            Params={
                "Bucket": settings["bucket"],
                "Key": key,
                "ContentType": request.content_type,
            },
            ExpiresIn=900,
        )
        public_url = f"{settings['public_base']}/{quote(key)}"

        return PresignUploadResponse(
            upload_url=upload_url,
            public_url=public_url,
            key=key,
        )

    @staticmethod
    def get_object(key: str) -> tuple[bytes, str]:
        """Fetch an object from R2. Returns (body, content_type)."""
        from botocore.exceptions import ClientError

        normalized = key.lstrip("/")
        if not normalized or ".." in normalized.split("/"):
            raise HTTPException(status_code=400, detail="Invalid object key")

        settings = R2Service._settings()
        client = R2Service._client()
        try:
            response = client.get_object(Bucket=settings["bucket"], Key=normalized)
        except ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code", "")
            if error_code in {"404", "NoSuchKey", "NotFound"}:
                raise HTTPException(status_code=404, detail="Object not found") from exc
            raise HTTPException(
                status_code=502,
                detail="Failed to fetch object from storage",
            ) from exc

        body = response["Body"].read()
        content_type = response.get("ContentType") or "application/octet-stream"
        return body, content_type
