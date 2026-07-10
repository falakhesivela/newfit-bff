from fastapi import APIRouter, Depends
from fastapi.responses import Response

from database.models.user import UserPublic
from dependencies.user import require_admin
from services.r2_service import (
    PresignUploadRequest,
    PresignUploadResponse,
    R2Service,
)

router = APIRouter(tags=["uploads"])


@router.post("/uploads/presign", response_model=PresignUploadResponse)
async def presign_upload(
    body: PresignUploadRequest,
    current_user: UserPublic = Depends(require_admin),
):
    return R2Service.create_presigned_upload(body)


@router.get("/media/{key:path}")
async def get_media(key: str):
    """Proxy R2 objects so images work when *.r2.dev DNS is unavailable."""
    body, content_type = R2Service.get_object(key)
    return Response(
        content=body,
        media_type=content_type,
        headers={
            "Cache-Control": "public, max-age=86400",
        },
    )
