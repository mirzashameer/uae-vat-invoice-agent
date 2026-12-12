cat << 'EOF' > main.py
import io
import os
import json
import mimetypes
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from PIL import Image
from pillow_heif import register_heif_opener
from google import genai
from google.genai import types

register_heif_opener()

app = FastAPI(title="UAE VAT & Invoice Reconciliation Agent")

ALLOWED_MIME_TYPES = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
    "image/heic",
    "image/heif",
    "application/pdf",
}

class UAEInvoice(BaseModel):
    supplier_name: str
    supplier_trn: str = Field(description="15-digit UAE Tax Registration Number, or 'N/A' if missing")
    invoice_number: str
    invoice_date: str
    currency: str = "AED"
    subtotal_aed: float
    vat_amount_aed: float
    total_aed: float
    trn_valid: bool = Field(default=False, description="True if supplier_trn is 15 digits starting with 10")
    vat_reconciled: bool = Field(description="True if vat_amount_aed is 5% of subtotal_aed")

@app.get("/", response_class=HTMLResponse)
async def home():
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>UAE VAT & Invoice Reconciliation Agent</title>
        <style>
            body { font-family: -apple-system, BlinkMacSystemFont, sans-serif; max-width: 920px; margin: 36px auto; padding: 20px; background: #0d1117; color: #e6edf3; }
            .card { background: #161b22; border: 1px solid #30363d; border-radius: 12px; padding: 24px; margin-bottom: 20px; }
            h2 { margin-top: 0; color: #58a6ff; }
            h3 { margin-top: 0; color: #e6edf3; font-size: 16px; }
            .controls { display: flex; gap: 12px; margin-top: 14px; flex-wrap: wrap; }
            input[type=file] { flex: 1; padding: 10px; border-radius: 6px; border: 1px solid #30363d; background: #0d1117; color: #e6edf3; }
            button { padding: 11px 18px; border-radius: 6px; border: none; font-weight: 600; cursor: pointer; }
            .btn-primary { background: #238636; color: white; }
            .btn-primary:hover { background: #2ea043; }
            .btn-secondary { background: #1f6feb; color: white; }
            .btn-secondary:hover { background: #388bfd; }
            .btn-secondary:disabled { background: #21262d; color: #484f58; cursor: not-allowed; }
            pre { background: #0d1117; padding: 14px; border-radius: 6px; border: 1px solid #30363d; overflow-x: auto; margin-top: 16px; font-size: 13px; }
            table { width: 100%; border-collapse: collapse; margin-top: 12px; font-size: 13px; }
            th, td { padding: 10px 12px; text-align: left; border-bottom: 1px solid #30363d; }
            th { color: #8b949e; font-weight: 600; }
            .badge-ok { background: rgba(46, 160, 67, 0.15); color: #3fb950; border: 1px solid rgba(46, 160, 67, 0.4); padding: 3px 8px; border-radius: 12px; font-size: 11px; font-weight: 600; }
            .badge-warn { background: rgba(248, 81, 73, 0.15); color: #f85149; border: 1px solid rgba(248, 81, 73, 0.4); padding: 3px 8px; border-radius: 12px; font-size: 11px; font-weight: 600; }
            .summary-bar { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px; }
        </style>
    </head>
    <body>
        <div class="card">
            <h2>UAE VAT & Invoice Reconciliation Agent</h2>
            <p style="color:#8b949e;">Upload any UAE supplier invoice or receipt photo (JPG, PNG, WEBP, HEIC, or PDF) to extract FTA TRN details, verify 5% UAE VAT, and build an exportable accounting ledger.</p>
            <div class="controls">
                <input type="file" id="invoiceFile" accept="image/*,.pdf,.heic,.heif" />
                <button class="btn-primary" onclick="uploadInvoice()">Extract & Reconcile VAT</button>
            </div>
            <pre id="output">Awaiting invoice upload...</pre>
        </div>

        <div class="card">
            <div class="summary-bar">
                <h3>Reconciled Session Ledger (<span id="rowCount">0</span> Invoices | Total Input VAT: <span id="totalVat">0.00</span> AED)</h3>
                <button id="exportBtn" class="btn-secondary" onclick="downloadCSV()" disabled>Download CSV (Excel / Odoo)</button>
            </div>
            <table>
                <thead>
                    <tr>
                        <th>Date</th>
                        <th>Supplier</th>
                        <th>UAE TRN</th>
                        <th>Invoice #</th>
                        <th>Subtotal</th>
                        <th>VAT (5%)</th>
                        <th>Total</th>
                        <th>FTA Status</th>
                    </tr>
                </thead>
                <tbody id="ledgerBody">
                    <tr><td colspan="8" style="color:#8b949e; text-align:center;">No invoices extracted yet. Upload a receipt above to populate your ledger.</td></tr>
                </tbody>
            </table>
        </div>

        <script>
            const ledger = [];

            async function uploadInvoice() {
                const fileInput = document.getElementById('invoiceFile');
                const output = document.getElementById('output');
                if (!fileInput.files.length) { output.textContent = "Please select an image or PDF invoice first."; return; }
                output.textContent = "Processing invoice..............";
                const formData = new FormData();
                formData.append("file", fileInput.files[0]);
                try {
                    const res = await fetch("/extract-invoice", { method: "POST", body: formData });
                    const text = await res.text();
                    try {
                        const data = JSON.parse(text);
                        if (!res.ok) {
                            output.textContent = "Error (" + res.status + "): " + (data.detail || text);
                            return;
                        }
                        output.textContent = JSON.stringify(data, null, 2);
                        ledger.push(data);
                        renderLedger();
                    } catch {
                        output.textContent = "Server Error (" + res.status + "): " + text;
                    }
                } catch (err) {
                    output.textContent = "Network Error: " + err.message;
                }
            }

            function renderLedger() {
                const tbody = document.getElementById('ledgerBody');
                const exportBtn = document.getElementById('exportBtn');
                document.getElementById('rowCount').textContent = ledger.length;
                const totalVat = ledger.reduce((sum, item) => sum + Number(item.vat_amount_aed || 0), 0);
                document.getElementById('totalVat').textContent = totalVat.toFixed(2);
                exportBtn.disabled = ledger.length === 0;

                tbody.innerHTML = ledger.map(row => `
                    <tr>
                        <td>${row.invoice_date}</td>
                        <td>${row.supplier_name}</td>
                        <td>${row.supplier_trn} ${row.trn_valid ? '✓' : '⚠'}</td>
                        <td>${row.invoice_number}</td>
                        <td>${Number(row.subtotal_aed).toFixed(2)}</td>
                        <td>${Number(row.vat_amount_aed).toFixed(2)}</td>
                        <td><strong>${Number(row.total_aed).toFixed(2)}</strong></td>
                        <td>${row.vat_reconciled && row.trn_valid
                            ? '<span class="badge-ok">VAT Reconciled</span>'
                            : '<span class="badge-warn">Check Required</span>'}</td>
                    </tr>
                `).join('');
            }

            function downloadCSV() {
                if (!ledger.length) return;
                const headers = ["Date", "Supplier Name", "Supplier TRN", "TRN Valid", "Invoice Number", "Currency", "Subtotal (AED)", "VAT Amount (AED)", "Total (AED)", "VAT Reconciled"];
                const rows = ledger.map(r => [
                    r.invoice_date,
                    `"${String(r.supplier_name).replace(/"/g, '""')}"`,
                    r.supplier_trn,
                    r.trn_valid,
                    r.invoice_number,
                    r.currency,
                    Number(r.subtotal_aed).toFixed(2),
                    Number(r.vat_amount_aed).toFixed(2),
                    Number(r.total_aed).toFixed(2),
                    r.vat_reconciled
                ].join(","));
                const csvContent = "data:text/csv;charset=utf-8," + [headers.join(","), ...rows].join("\\n");
                const link = document.createElement("a");
                link.setAttribute("href", encodeURI(csvContent));
                link.setAttribute("download", "uae_vat_reconciled_ledger.csv");
                document.body.appendChild(link);
                link.click();
                document.body.removeChild(link);
            }
        </script>
    </body>
    </html>
    """

@app.post("/extract-invoice", response_model=UAEInvoice)
async def extract_invoice(file: UploadFile = File(...)):
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="GEMINI_API_KEY is not set in this terminal session.")

    mime_type = (file.content_type or "").lower()
    if not mime_type or mime_type == "application/octet-stream":
        guessed_type, _ = mimetypes.guess_type(file.filename or "")
        mime_type = (guessed_type or "").lower()

    if mime_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type ({mime_type}). Upload a JPG, PNG, WEBP, HEIC image or PDF."
        )

    file_bytes = await file.read()

    if mime_type in {"image/heic", "image/heif"}:
        img = Image.open(io.BytesIO(file_bytes)).convert("RGB")
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=92)
        file_bytes = buf.getvalue()
        mime_type = "image/jpeg"

    try:
        client = genai.Client(api_key=api_key)
        prompt = """
        Extract structured accounting fields from this UAE supplier tax invoice or receipt.
        If any text field like TRN or invoice number is not printed, return 'N/A'.
        Verify if the VAT amount equals 5% of the subtotal (within 0.05 AED rounding tolerance)
        and set vat_reconciled accordingly.
        """

        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=[
                types.Part.from_bytes(data=file_bytes, mime_type=mime_type),
                prompt,
            ],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=UAEInvoice,
            ),
        )

        data = json.loads(response.text)
        clean_trn = "".join(ch for ch in str(data.get("supplier_trn", "")) if ch.isdigit())
        data["trn_valid"] = len(clean_trn) == 15 and clean_trn.startswith("10")
        expected_vat = round(data["subtotal_aed"] * 0.05, 2)
        data["vat_reconciled"] = abs(data["vat_amount_aed"] - expected_vat) <= 0.05
        return data
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Extraction failed: {str(e)}")
EOF

cat << 'EOF' > README.md
# UAE VAT & Invoice Reconciliation Agent

An AI-powered accounting automation and UAE Federal Tax Authority (FTA) compliance tool built with **FastAPI**, **Pydantic**, and **Gemini 3.5 Flash-Lite**.

## What It Does
- **Multi-Format Receipt & Invoice Ingestion:** Accepts supplier invoices and mobile photos (`JPG`, `PNG`, `WEBP`, `PDF`, and Apple `.heic` images with automatic in-memory JPEG conversion).
- **FTA Tax Registration Number (TRN) Validation:** Extracts the supplier's 15-digit UAE TRN and validates active FTA prefixes (`100`–`109` series, 15 digits) while flagging missing or malformed numbers.
- **Deterministic 5% UAE VAT Reconciliation:** Independently verifies whether the printed VAT amount matches 5% of the subtotal within a `0.05 AED` rounding tolerance before logging input VAT.
- **One-Click ERP / Excel Export:** Accumulates verified invoices in a live session ledger and exports clean `.csv` files ready for **Odoo**, **Zoho Books**, or **Microsoft Excel**.

## Tech Stack
- **Backend:** Python, FastAPI, Uvicorn, Pydantic
- **Vision & Structured Extraction:** Google GenAI SDK (`gemini-3.5-flash-lite` with JSON Schema enforcement)
- **Image Processing:** Pillow, `pillow-heif`

## Quickstart
```bash
git clone [https://github.com/mirzashameer/uae-vat-invoice-agent.git](https://github.com/mirzashameer/uae-vat-invoice-agent.git)
cd uae-vat-invoice-agent
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
export GEMINI_API_KEY="your_api_key_here"
uvicorn main:app --reload
import io
import os
import json
import mimetypes
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from PIL import Image
from pillow_heif import register_heif_opener
from google import genai
from google.genai import types

register_heif_opener()

app = FastAPI(title="UAE VAT & Invoice Reconciliation Agent")

ALLOWED_MIME_TYPES = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
    "image/heic",
    "image/heif",
    "application/pdf",
}

class UAEInvoice(BaseModel):
    supplier_name: str
    supplier_trn: str = Field(description="15-digit UAE Tax Registration Number, or 'N/A' if missing")
    invoice_number: str
    invoice_date: str
    currency: str = "AED"
    subtotal_aed: float
    vat_amount_aed: float
    total_aed: float
    trn_valid: bool = Field(default=False, description="True if supplier_trn is 15 digits starting with 100")
    vat_reconciled: bool = Field(description="True if vat_amount_aed is 5% of subtotal_aed")

@app.get("/", response_class=HTMLResponse)
async def home():
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>UAE VAT & Invoice Reconciliation Agent</title>
        <style>
            body { font-family: -apple-system, BlinkMacSystemFont, sans-serif; max-width: 920px; margin: 36px auto; padding: 20px; background: #0d1117; color: #e6edf3; }
            .card { background: #161b22; border: 1px solid #30363d; border-radius: 12px; padding: 24px; margin-bottom: 20px; }
            h2 { margin-top: 0; color: #58a6ff; }
            h3 { margin-top: 0; color: #e6edf3; font-size: 16px; }
            .controls { display: flex; gap: 12px; margin-top: 14px; flex-wrap: wrap; }
            input[type=file] { flex: 1; padding: 10px; border-radius: 6px; border: 1px solid #30363d; background: #0d1117; color: #e6edf3; }
            button { padding: 11px 18px; border-radius: 6px; border: none; font-weight: 600; cursor: pointer; }
            .btn-primary { background: #238636; color: white; }
            .btn-primary:hover { background: #2ea043; }
            .btn-secondary { background: #1f6feb; color: white; }
            .btn-secondary:hover { background: #388bfd; }
            .btn-secondary:disabled { background: #21262d; color: #484f58; cursor: not-allowed; }
            pre { background: #0d1117; padding: 14px; border-radius: 6px; border: 1px solid #30363d; overflow-x: auto; margin-top: 16px; font-size: 13px; }
            table { width: 100%; border-collapse: collapse; margin-top: 12px; font-size: 13px; }
            th, td { padding: 10px 12px; text-align: left; border-bottom: 1px solid #30363d; }
            th { color: #8b949e; font-weight: 600; }
            .badge-ok { background: rgba(46, 160, 67, 0.15); color: #3fb950; border: 1px solid rgba(46, 160, 67, 0.4); padding: 3px 8px; border-radius: 12px; font-size: 11px; font-weight: 600; }
            .badge-warn { background: rgba(248, 81, 73, 0.15); color: #f85149; border: 1px solid rgba(248, 81, 73, 0.4); padding: 3px 8px; border-radius: 12px; font-size: 11px; font-weight: 600; }
            .summary-bar { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px; }
        </style>
    </head>
    <body>
        <div class="card">
            <h2>UAE VAT & Invoice Reconciliation Agent</h2>
            <p style="color:#8b949e;">Upload any UAE supplier invoice or receipt photo (JPG, PNG, WEBP, HEIC, or PDF) to extract FTA TRN details, verify 5% UAE VAT, and build an exportable accounting ledger.</p>
            <div class="controls">
                <input type="file" id="invoiceFile" accept="image/*,.pdf,.heic,.heif" />
                <button class="btn-primary" onclick="uploadInvoice()">Extract & Reconcile VAT</button>
            </div>
            <pre id="output">Awaiting invoice upload...</pre>
        </div>

        <div class="card">
            <div class="summary-bar">
                <h3>Reconciled Session Ledger (<span id="rowCount">0</span> Invoices | Total Input VAT: <span id="totalVat">0.00</span> AED)</h3>
                <button id="exportBtn" class="btn-secondary" onclick="downloadCSV()" disabled>Download CSV (Excel / Odoo)</button>
            </div>
            <table>
                <thead>
                    <tr>
                        <th>Date</th>
                        <th>Supplier</th>
                        <th>UAE TRN</th>
                        <th>Invoice #</th>
                        <th>Subtotal</th>
                        <th>VAT (5%)</th>
                        <th>Total</th>
                        <th>FTA Status</th>
                    </tr>
                </thead>
                <tbody id="ledgerBody">
                    <tr><td colspan="8" style="color:#8b949e; text-align:center;">No invoices extracted yet. Upload a receipt above to populate your ledger.</td></tr>
                </tbody>
            </table>
        </div>

        <script>
            const ledger = [];

            async function uploadInvoice() {
                const fileInput = document.getElementById('invoiceFile');
                const output = document.getElementById('output');
                if (!fileInput.files.length) { output.textContent = "Please select an image or PDF invoice first."; return; }
                output.textContent = "Processing invoice......";
                const formData = new FormData();
                formData.append("file", fileInput.files[0]);
                try {
                    const res = await fetch("/extract-invoice", { method: "POST", body: formData });
                    const text = await res.text();
                    try {
                        const data = JSON.parse(text);
                        if (!res.ok) {
                            output.textContent = "Error (" + res.status + "): " + (data.detail || text);
                            return;
                        }
                        output.textContent = JSON.stringify(data, null, 2);
                        ledger.push(data);
                        renderLedger();
                    } catch {
                        output.textContent = "Server Error (" + res.status + "): " + text;
                    }
                } catch (err) {
                    output.textContent = "Network Error: " + err.message;
                }
            }

            function renderLedger() {
                const tbody = document.getElementById('ledgerBody');
                const exportBtn = document.getElementById('exportBtn');
                document.getElementById('rowCount').textContent = ledger.length;
                const totalVat = ledger.reduce((sum, item) => sum + Number(item.vat_amount_aed || 0), 0);
                document.getElementById('totalVat').textContent = totalVat.toFixed(2);
                exportBtn.disabled = ledger.length === 0;

                tbody.innerHTML = ledger.map(row => `
                    <tr>
                        <td>${row.invoice_date}</td>
                        <td>${row.supplier_name}</td>
                        <td>${row.supplier_trn} ${row.trn_valid ? '✓' : '⚠'}</td>
                        <td>${row.invoice_number}</td>
                        <td>${Number(row.subtotal_aed).toFixed(2)}</td>
                        <td>${Number(row.vat_amount_aed).toFixed(2)}</td>
                        <td><strong>${Number(row.total_aed).toFixed(2)}</strong></td>
                        <td>${row.vat_reconciled && row.trn_valid
                            ? '<span class="badge-ok">VAT Reconciled</span>'
                            : '<span class="badge-warn">Check Required</span>'}</td>
                    </tr>
                `).join('');
            }

            function downloadCSV() {
                if (!ledger.length) return;
                const headers = ["Date", "Supplier Name", "Supplier TRN", "TRN Valid", "Invoice Number", "Currency", "Subtotal (AED)", "VAT Amount (AED)", "Total (AED)", "VAT Reconciled"];
                const rows = ledger.map(r => [
                    r.invoice_date,
                    `"${String(r.supplier_name).replace(/"/g, '""')}"`,
                    r.supplier_trn,
                    r.trn_valid,
                    r.invoice_number,
                    r.currency,
                    Number(r.subtotal_aed).toFixed(2),
                    Number(r.vat_amount_aed).toFixed(2),
                    Number(r.total_aed).toFixed(2),
                    r.vat_reconciled
                ].join(","));
                const csvContent = "data:text/csv;charset=utf-8," + [headers.join(","), ...rows].join("\\n");
                const link = document.createElement("a");
                link.setAttribute("href", encodeURI(csvContent));
                link.setAttribute("download", "uae_vat_reconciled_ledger.csv");
                document.body.appendChild(link);
                link.click();
                document.body.removeChild(link);
            }
        </script>
    </body>
    </html>
    """

@app.post("/extract-invoice", response_model=UAEInvoice)
async def extract_invoice(file: UploadFile = File(...)):
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="GEMINI_API_KEY is not set in this terminal session.")

    mime_type = (file.content_type or "").lower()
    if not mime_type or mime_type == "application/octet-stream":
        guessed_type, _ = mimetypes.guess_type(file.filename or "")
        mime_type = (guessed_type or "").lower()

    if mime_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type ({mime_type}). Upload a JPG, PNG, WEBP, HEIC image or PDF."
        )

    file_bytes = await file.read()

    if mime_type in {"image/heic", "image/heif"}:
        img = Image.open(io.BytesIO(file_bytes)).convert("RGB")
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=92)
        file_bytes = buf.getvalue()
        mime_type = "image/jpeg"

    try:
        client = genai.Client(api_key=api_key)
        prompt = """
        Extract structured accounting fields from this UAE supplier tax invoice or receipt.
        If any text field like TRN or invoice number is not printed, return 'N/A'.
        Verify if the VAT amount equals 5% of the subtotal (within 0.05 AED rounding tolerance)
        and set vat_reconciled accordingly.
        """

        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=[
                types.Part.from_bytes(data=file_bytes, mime_type=mime_type),
                prompt,
            ],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=UAEInvoice,
            ),
        )

        data = json.loads(response.text)
        clean_trn = "".join(ch for ch in str(data.get("supplier_trn", "")) if ch.isdigit())
        data["trn_valid"] = len(clean_trn) == 15 and clean_trn.startswith("100")
        expected_vat = round(data["subtotal_aed"] * 0.05, 2)
        data["vat_reconciled"] = abs(data["vat_amount_aed"] - expected_vat) <= 0.05
        return data
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Extraction failed: {str(e)}")
