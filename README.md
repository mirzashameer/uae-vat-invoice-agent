# UAE VAT & Invoice Agent

An automated accounting ingestion and **UAE Federal Tax Authority (FTA)** compliance verification engine built with **FastAPI**, **Pydantic**, and structured vision extraction. Designed to eliminate manual supplier bill entry and catch 5% VAT or Tax Registration Number (TRN) discrepancies before ERP import.

![UAE VAT & Invoice Agent Demo](assets/demo-ledger.png)

## Key Capabilities

- **Multi-Format Document Ingestion:** Supports batch uploads (1 to 10 files) across `JPG`, `PNG`, `WEBP`, `PDF`, and Apple mobile `.heic` / `.heif` receipts with automatic in-memory RGB/JPEG conversion.
- **UAE FTA TRN Validation:** Extracts the supplier 15-digit Tax Registration Number and validates UAE series compliance (`10x` 15-digit format check), flagging missing or malformed TRNs before input VAT is claimed.
- **Deterministic 5% UAE VAT Reconciliation:** Recalculates expected 5% UAE VAT (`subtotal * 0.05`) and verifies mathematical alignment within a `0.05 AED` rounding tolerance.
- **Strict Accounting Data Normalization:** Normalizes regional currency variations (`Dhs`, `DH`, `Dirhams`) to ISO `AED`, enforces `DD-MM-YYYY` invoice dates, and preserves full 15-digit TRNs in CSV exports.
- **One-Click ERP / Accounting Export:** Accumulates verified invoices in a live **Reconciled Session Ledger** and downloads timestamped `.csv` files (`uae_vat_ledger_DD-MM-YYYY_HH-MM-SS.csv`) ready for **Odoo**, **Zoho Books**, or **Microsoft Excel**.

## System Architecture

```text
Supplier Receipt / Invoice (JPG, PNG, WEBP, HEIC, PDF)
                       |
                       v
       FastAPI Ingestion Endpoint (MIME & HEIC -> JPEG)
                       |
                       v
     Structured Schema Extraction (Pydantic JSON)
                       |
                       v
  Deterministic UAE FTA Compliance Layer
  - ISO Currency Normalization (-> AED)
  - Date Standardization (-> DD-MM-YYYY)
  - 15-Digit UAE TRN Check (10x Prefix)
  - 5% VAT Math Audit (+/- 0.05 AED Tolerance)
                       |
                       v
Live Session Ledger UI --> Timestamped CSV Export (Odoo / Excel)

```

## Tech Stack
- **Backend & API:** Python 3, FastAPI, Uvicorn, Pydantic
- **Image Processing:** Pillow, `pillow-heif`
- **Frontend:** Vanilla HTML5, CSS3, JavaScript

## Local Quickstart
```bash
git clone https://github.com/mirzashameer/uae-vat-invoice-agent.git
cd uae-vat-invoice-agent
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
export GEMINI_API_KEY="your_api_key_here"
uvicorn main:app --reload

```
