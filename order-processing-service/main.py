from datetime import datetime, timezone
import os
from typing import Any, Optional
import uuid

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import httpx
from pydantic import BaseModel, Field

load_dotenv()

INVENTORY_SERVICE_URL = os.getenv(
    "INVENTORY_SERVICE_URL", "http://localhost:8002"
).rstrip("/")
REPORTING_SERVICE_URL = os.getenv(
    "REPORTING_SERVICE_URL", "http://localhost:8003"
).rstrip("/")
REQUEST_TIMEOUT = float(os.getenv("REQUEST_TIMEOUT_SECONDS", "5.0"))
ALLOWED_ORIGINS = [
    origin.strip().rstrip("/")
    for origin in os.getenv(
        "ALLOWED_ORIGINS", "http://localhost:8000,http://127.0.0.1:8000"
    ).split(",")
    if origin.strip()
]

app = FastAPI(
    title="Order Processing Service (System A)",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class OrderRequest(BaseModel):
    customer_id: str = Field(..., min_length=2, max_length=64)
    sku: str = Field(..., min_length=2, max_length=64)
    quantity: int = Field(..., gt=0, le=10000)
    notes: Optional[str] = Field(default=None, max_length=250)


class OrderResponse(BaseModel):
    order_id: str
    status: str
    routed_to: list[str]
    downstream_endpoints: dict[str, str]
    processed_at: str
    downstream_responses: dict[str, Any]


async def _post_downstream(
    client: httpx.AsyncClient,
    service_name: str,
    target_url: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Send a POST request to a downstream service and propagate errors cleanly."""
    try:
        res = await client.post(target_url, json=payload)
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Downstream {service_name} service is unreachable at {target_url}: {exc}",
        ) from exc

    if res.status_code >= 400:
        try:
            error_body: Any = res.json()
        except ValueError:
            error_body = res.text

        raise HTTPException(
            status_code=res.status_code,
            detail={
                "message": f"Downstream {service_name} service returned an error",
                "downstream_endpoint": target_url,
                "downstream_status": res.status_code,
                "downstream_error": error_body,
            },
        )

    return res.json()


@app.get("/health")
async def health_check() -> dict[str, str]:
    """Return service health status and configured downstream URLs."""
    return {
        "service": "order-processing-service",
        "status": "healthy",
        "inventory_url": INVENTORY_SERVICE_URL,
        "reporting_url": REPORTING_SERVICE_URL,
    }


@app.post("/api/v1/orders", response_model=OrderResponse)
async def create_order(order: OrderRequest) -> OrderResponse:
    """Validate an incoming order and route it to both Inventory and Reporting services."""
    order_id = f"ORD-{uuid.uuid4().hex[:8].upper()}"
    timestamp = datetime.now(timezone.utc).isoformat()

    inventory_url = f"{INVENTORY_SERVICE_URL}/api/v1/inventory/reserve"
    inventory_payload: dict[str, Any] = {
        "order_id": order_id,
        "customer_id": order.customer_id,
        "sku": order.sku,
        "quantity": order.quantity,
        "requested_at": timestamp,
    }

    reporting_url = f"{REPORTING_SERVICE_URL}/api/v1/reports/events"
    reporting_payload: dict[str, Any] = {
        "order_id": order_id,
        "customer_id": order.customer_id,
        "sku": order.sku,
        "quantity": order.quantity,
        "event_type": "ORDER_REPORT_EVENT",
        "notes": order.notes,
        "recorded_at": timestamp,
    }

    async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
        inventory_response = await _post_downstream(
            client, "inventory", inventory_url, inventory_payload
        )
        reporting_response = await _post_downstream(
            client, "reporting", reporting_url, reporting_payload
        )

    return OrderResponse(
        order_id=order_id,
        status="ROUTED_SUCCESSFULLY",
        routed_to=["inventory", "reporting"],
        downstream_endpoints={
            "inventory": inventory_url,
            "reporting": reporting_url,
        },
        processed_at=timestamp,
        downstream_responses={
            "inventory": inventory_response,
            "reporting": reporting_response,
        },
    )
