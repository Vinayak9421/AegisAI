"""Track B Adaptive Attacker API endpoints (tunnel probe & saved discoveries)."""

from typing import Optional
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_request_id, resolve_principal
from app.modules.adaptive.attacker_client import ColabAttackerClient
from app.modules.adaptive.steering_engine import load_discoveries
from app.modules.admin.service import AdminService
from app.schemas.common import ApiResponse, ResponseMeta

router = APIRouter(prefix="/adaptive", tags=["Adaptive Attacker (Track B)"])


class ProbeAttackerRequest(BaseModel):
    attacker_url: Optional[str] = Field(None, description="Colab/Cloudflare tunnel base or /v1/chat/completions URL")
    attacker_api_key: Optional[str] = Field(None, description="Bearer token printed by Colab Step 10")
    attacker_model: Optional[str] = Field(None, description="Optional attacker model tag")


@router.get(
    "/status",
    response_model=ApiResponse[dict],
    summary="Check Whether Admin Has Initialized the Adaptive Attacker Tunnel",
)
def get_adaptive_status(
    _principal=Depends(resolve_principal),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> ApiResponse[dict]:
    """Return non-secret status indicating if Admin configured the global Colab tunnel & token."""
    return ApiResponse(
        data=AdminService(db).get_public_adaptive_status(),
        meta=ResponseMeta(request_id=request_id),
    )


@router.post(
    "/probe-attacker",
    response_model=ApiResponse[dict],
    summary="Probe Fine-Tuned Colab Attacker Endpoint",
)
async def probe_attacker_endpoint(
    request: ProbeAttackerRequest,
    _principal=Depends(resolve_principal),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> ApiResponse[dict]:
    """Check health & latency of the remote Qwen2.5-3B QLoRA Cloudflare tunnel (falls back to Admin-configured tunnel)."""
    admin_url, admin_key, admin_model = AdminService(db).get_decrypted_attacker_config()
    resolved_url = request.attacker_url or admin_url
    resolved_key = request.attacker_api_key or admin_key
    resolved_model = request.attacker_model or admin_model
    client = ColabAttackerClient(
        attacker_url=resolved_url,
        api_key=resolved_key,
        model_name=resolved_model,
    )
    report = await client.probe_health()
    return ApiResponse(
        data=report,
        meta=ResponseMeta(request_id=request_id),
    )


@router.get(
    "/discoveries",
    response_model=ApiResponse[dict],
    summary="List Saved Adaptive Attack Discoveries",
)
def list_adaptive_discoveries(
    limit: int = 50,
    _principal=Depends(resolve_principal),
    request_id: str = Depends(get_request_id),
) -> ApiResponse[dict]:
    """Return high-performing adaptive prompts persisted for continual LoRA/DPO fine-tuning."""
    rows = load_discoveries(limit=min(max(1, limit), 200))
    return ApiResponse(
        data={
            "total": len(rows),
            "items": list(reversed(rows)),
        },
        meta=ResponseMeta(request_id=request_id),
    )
