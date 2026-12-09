# Order Platform

Order Processing Service (System A) with a lightweight web UI that routes incoming orders to downstream Inventory (`8002`) or Reporting (`8003`) services.

## Project Structure

```text
order-platform/
├── .gitignore
├── README.md
├── ui/
│   └── index.html
└── order-processing-service/
    ├── .env.example
    ├── requirements.txt
    └── main.py
```

## Setup & Local Run

### 1. Configure the Order Processing Service

```bash
cd order-processing-service
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

### 2. Start the FastAPI Service (Port 8001)

```bash
uvicorn main:app --host 0.0.0.0 --port 8001 --reload
```

Verify health:

```bash
curl http://localhost:8001/health
```

### 3. Serve the UI (Port 8000)

In a separate terminal:

```bash
cd ui
python3 -m http.server 8000
```

Open [http://localhost:8000](http://localhost:8000) in your browser.

### 4. Test Order Routing (Inventory + Reporting)

Ensure your downstream services are running on ports `8002` (Inventory) and `8003` (Reporting), then test via the UI or `curl`. Each order routes to both `POST /api/v1/inventory/reserve` (`8002`) and `POST /api/v1/reports/events` (`8003`):

```bash
curl -X POST http://localhost:8001/api/v1/orders \
  -H "Content-Type: application/json" \
  -d '{
    "customer_id": "CUST-101",
    "sku": "SKU-WIDGET-01",
    "quantity": 2,
    "notes": "Quarterly summary event"
  }'
```
