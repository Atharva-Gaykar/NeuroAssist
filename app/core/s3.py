import uuid
from pathlib import Path
import aioboto3
from botocore.config import Config
from pydantic import BaseModel
from app.core.config import settings  

cfg = {
    "endpoint": settings.AWS_ENDPOINT_URL_S3,
    "bucket": settings.NEON_BUCKET,
    "region": settings.AWS_REGION,
    "folder": "mri_scan",
    "expires_in": 600,
}

session = aioboto3.Session(
    aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
    aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
)

s3_config = Config(
    region_name=cfg["region"],
    signature_version="s3v4",
    s3={"addressing_style": "path"},
    request_checksum_calculation="when_required",
    response_checksum_validation="when_required",
)


def s3_client():
    return session.client("s3", endpoint_url=cfg["endpoint"], config=s3_config)


def user_prefix(user_id: str) -> str:
    return f"{user_id}/{cfg['folder']}/"


def owns_key(user_id: str, file_key: str) -> bool:
    return file_key.startswith(user_prefix(user_id)) and ".." not in file_key


class PresignRequest(BaseModel):
    filename: str
    content_type: str = "application/octet-stream"


async def sign_put(key: str, content_type: str) -> str:
    async with s3_client() as s3:
        return await s3.generate_presigned_url(
            "put_object",
            Params={"Bucket": cfg["bucket"], "Key": key, "ContentType": content_type},
            ExpiresIn=cfg["expires_in"],
        )

        


async def presigned_upload_url(user_id: str, req: PresignRequest,task_id: str) -> dict:

    key = f"{user_prefix(user_id)}{task_id}{Path(req.filename).suffix.lower()}"

    async with s3_client() as s3:
        url = await s3.generate_presigned_url(
            "put_object",
            Params={"Bucket": cfg["bucket"], "Key": key, "ContentType": req.content_type},
            ExpiresIn=cfg["expires_in"],
        )
    return {"upload_url": url, "file_key": key}


async def presigned_download_url(user_id: str, file_key: str) -> dict:
    if not owns_key(user_id, file_key):
        raise PermissionError("file_key does not belong to this user")
    async with s3_client() as s3:
        url = await s3.generate_presigned_url(
            "get_object",
            Params={"Bucket": cfg["bucket"], "Key": file_key},
            ExpiresIn=cfg["expires_in"],
        )
    return {"download_url": url}
    

async def list_scans(user_id: str) -> list[str]:
    async with s3_client() as s3:
        resp = await s3.list_objects_v2(Bucket=cfg["bucket"], Prefix=user_prefix(user_id))
    return [o["Key"] for o in resp.get("Contents", [])]


async def delete_scan(user_id: str, file_key: str) -> None:
    if not owns_key(user_id, file_key):
        raise PermissionError("file_key does not belong to this user")
    async with s3_client() as s3:
        await s3.delete_object(Bucket=cfg["bucket"], Key=file_key)