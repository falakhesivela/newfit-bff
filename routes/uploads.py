from fastapi import APIRouter, Depends

from database.models.user import UserPublic
from dependencies.user import require_admin
from services.r2_service import (
    PresignUploadRequest,
    PresignUploadResponse,
    R2Service,
)

router = APIRouter(prefix="/uploads", tags=["uploads"])


@router.post("/presign", response_model=PresignUploadResponse)
async def presign_upload(
    body: PresignUploadRequest,
    current_user: UserPublic = Depends(require_admin),
):
    return R2Service.create_presigned_upload(body)
