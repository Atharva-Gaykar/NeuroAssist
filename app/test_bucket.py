# import uuid
# from pathlib import Path
# import aioboto3
# from botocore.config import Config
# from fastapi import FastAPI
# from pydantic import BaseModel
# from app.core.config import settings

# app = FastAPI()

# cfg = {
#     "endpoint": settings.AWS_ENDPOINT_URL_S3,
#     "bucket": settings.NEON_BUCKET,
#     "region": settings.AWS_REGION,
#     "prefix": "neuroassist/mri_scans",
#     "expires_in": 600,
# }

# session = aioboto3.Session(
#     aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
#     aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
# )

# s3_config = Config(
#     region_name=cfg["region"],
#     signature_version="s3v4",
#     s3={"addressing_style": "path"},
#     request_checksum_calculation="when_required",
#     response_checksum_validation="when_required",
# )


# def s3_client():
#     return session.client("s3", endpoint_url=cfg["endpoint"], config=s3_config)


# class PresignRequest(BaseModel):
#     filename: str
#     content_type: str = "application/octet-stream"


# @app.post("/presigned-url")
# async def presigned_upload_url(req: PresignRequest):
#     key = f"{cfg['prefix']}/{uuid.uuid4().hex}{Path(req.filename).suffix.lower()}"
#     async with s3_client() as s3:
#         url = await s3.generate_presigned_url(
#             "put_object",
#             Params={"Bucket": cfg["bucket"], "Key": key},
#             ExpiresIn=cfg["expires_in"],
#         )
#     return {"upload_url": url, "file_key": key}


# @app.get("/presigned-download-url")
# async def presigned_download_url(file_key: str):
#     async with s3_client() as s3:
#         url = await s3.generate_presigned_url(
#             "get_object",
#             Params={"Bucket": cfg["bucket"], "Key": file_key},
#             ExpiresIn=cfg["expires_in"],
#         )
#     return {"download_url": url}


# if __name__ == "__main__":
#     import uvicorn

#     uvicorn.run(app, host="127.0.0.1", port=8000)