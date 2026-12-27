from io import BytesIO
from time import perf_counter

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError

from app.api.dependencies import require_api_key
from app.services.api_keys import check_rate_limit, require_api_key_scope
from app.services.developer_usage import record_developer_api_usage, reserve_developer_api_usage
from app.services.inference import InferenceService

router = APIRouter(prefix="/api/v1/predict", tags=["prediction"])
inference_service = InferenceService()


@router.post("")
async def predict(
    image_type: str,
    file: UploadFile = File(...),
    api_key: str = Depends(require_api_key),
) -> dict:
    started = perf_counter()
    status_code = 200
    usage_id = None
    try:
        require_api_key_scope(api_key, "inference:predict")
        check_rate_limit(api_key)

        if image_type not in {"xray", "skin"}:
            raise HTTPException(status_code=400, detail="image_type must be 'xray' or 'skin'")
        if not file.filename:
            raise HTTPException(status_code=400, detail="A filename is required")
        if not (file.content_type or "").startswith("image/"):
            raise HTTPException(status_code=400, detail="File must be an image")

        # Only accepted, rate-limit-eligible requests consume a monthly quota slot.
        usage_id = reserve_developer_api_usage(api_key)

        try:
            image = Image.open(BytesIO(await file.read())).convert("RGB")
        except (UnidentifiedImageError, OSError) as exc:
            raise HTTPException(status_code=400, detail="Unable to read a valid image file") from exc

        try:
            result = inference_service.predict(image, image_type)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=503, detail="No trained model is available for this image type") from exc

        return {
            "status": "ok",
            "image_type": image_type,
            "result": result,
        }
    except HTTPException as exc:
        status_code = exc.status_code
        raise
    except Exception:
        status_code = 500
        raise
    finally:
        record_developer_api_usage(
            raw_key=api_key,
            endpoint="/api/v1/predict",
            image_type=image_type,
            status_code=status_code,
            latency_ms=int((perf_counter() - started) * 1000),
            usage_id=usage_id,
        )
