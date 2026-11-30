import os
import logging
from app.config import settings

logger = logging.getLogger("local_storage")

def save_dpr_pdf(pdf_bytes: bytes, filename: str) -> str:
    """
    Save generated DPR PDF directly to local static storage.
    Returns the accessible relative URL (/static/dprs/...) for the report.
    """
    local_dir = os.path.join(os.getcwd(), "static", "dprs")
    os.makedirs(local_dir, exist_ok=True)
    local_filepath = os.path.join(local_dir, filename)
    with open(local_filepath, "wb") as f:
        f.write(pdf_bytes)

    _archive_to_s3(pdf_bytes, filename)

    # Return relative URL so frontend/browser requests resolve to current host
    local_url = f"/static/dprs/{filename}"
    logger.info(f"Saved DPR PDF locally at {local_filepath}, public URL: {local_url}")
    return local_url


def _archive_to_s3(pdf_bytes: bytes, filename: str) -> None:
    """Durable copy of every DPR in S3 (the local copy is what the bot streams to the user)."""
    bucket = (settings.S3_DPR_BUCKET or "").strip()
    if not bucket or os.environ.get("PYTEST_CURRENT_TEST"):
        return
    try:
        import boto3

        boto3.client("s3", region_name=settings.AWS_REGION).put_object(
            Bucket=bucket,
            Key=f"dprs/{filename}",
            Body=pdf_bytes,
            ContentType="application/pdf",
            ServerSideEncryption="AES256",
        )
        logger.info(f"Archived DPR to s3://{bucket}/dprs/{filename}")
    except Exception as e:
        logger.warning(f"S3 archive of {filename} failed (local copy kept): {e}")

# Alias for backward compatibility
upload_dpr_pdf = save_dpr_pdf

def get_public_url(filename: str) -> str:
    """Get URL for a saved DPR file."""
    return f"/static/dprs/{filename}"
