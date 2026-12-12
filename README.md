# UAE VAT & Invoice Reconciliation Agent

An AI-powered accounting automation and UAE Federal Tax Authority (FTA) compliance tool built with **FastAPI**, **Pydantic**, and **Gemini 3.5 Flash-Lite**.

## What It Does
- **Multi-Format Receipt & Invoice Ingestion:** Accepts supplier invoices and mobile photos (JPG, PNG, WEBP, PDF, and Apple HEIC images with automatic in-memory JPEG conversion).
- **FTA Tax Registration Number (TRN) Validation:** Extracts the supplier's 15-digit UAE TRN and validates active FTA prefixes (100-109 series, 15 digits) while flagging missing or malformed numbers.
- **Deterministic 5% UAE VAT Reconciliation:** Independently verifies whether the printed VAT amount matches 5% of the subtotal within a 0.05 AED rounding tolerance before logging input VAT.
- **One-Click ERP / Excel Export:** Accumulates verified invoices in a live session ledger and exports clean CSV files ready for **Odoo**, **Zoho Books**, or **Microsoft Excel**.

## Tech Stack
- **Backend:** Python, FastAPI, Uvicorn, Pydantic
- **Vision & Structured Extraction:** Google GenAI SDK (gemini-3.5-flash-lite with JSON Schema enforcement)
- **Image Processing:** Pillow, pillow-heif

## Quickstart
    git clone https://github.com/mirzashameer/uae-vat-invoice-agent.git
    cd uae-vat-invoice-agent
    python3 -m venv venv
    source venv/bin/activate
    pip install -r requirements.txt
    export GEMINI_API_KEY="your_api_key_here"
    uvicorn main:app --reload

Open http://127.0.0.1:8000 in your browser to upload UAE invoices and export your reconciled VAT ledger.
