import io
import os
import json
import mimetypes
from datetime import datetime
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from PIL import Image
from pillow_heif import register_heif_opener
from google import genai
from google.genai import types

register_heif_opener()

app = FastAPI(title="UAE VAT & Invoice Agent")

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
    invoice_date: str = Field(description="Invoice date strictly formatted as DD-MM-YYYY")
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
        <title>UAE VAT & Invoice Agent</title>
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
            .btn-primary:disabled { background: #21262d; color: #484f58; cursor: not-allowed; }
            .btn-secondary { background: #1f6feb; color: white; }
            .btn-secondary:hover { background: #388bfd; }
            .btn-secondary:disabled { background: #21262d; color: #484f58; cursor: not-allowed; }
            pre { background: #0d1117; padding: 14px; border-radius: 6px; border: 1px solid #30363d; overflow-x: auto; margin-top: 16px; font-size: 13px; }
            table { width: 100%; border-collapse: collapse; margin-top: 12px; font-size: 13px; }
            th, td { padding: 10px 12px; text-align: left; border-bottom: 1px solid #30363d; }
            th { color: #8b949e; font-weight: 600; }
            .badge-ok { background: rgba(46, 160, 67, 0.15); color: #3fb950; border: 1px solid rgba(46, 160, 67, 0.4); padding: 4px 10px; border-radius: 999px; white-space: nowrap; display: inline-block; font-size: 11px; font-weight: 600; }
            .badge-warn { background: rgba(248, 81, 73, 0.15); color: #f85149; border: 1px solid rgba(248, 81, 73, 0.4); padding: 4px 10px; border-radius: 999px; white-space: nowrap; display: inline-block; font-size: 11px; font-weight: 600; }
            .summary-bar { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px; }
        </style>
    </head>
    <body>
        <div class="card">
            <h2>UAE VAT & Invoice Agent</h2>
            <p style="color:#8b949e;">Upload 1 to 10 UAE supplier invoices or receipt photos (JPG, PNG, WEBP, HEIC, or PDF) to extract FTA TRN details, verify 5% UAE VAT, and build an exportable accounting ledger.</p>
            <div class="controls">
                <input type="file" id="invoiceFile" accept="image/*,.pdf,.heic,.heif" multiple />
                <button id="uploadBtn" class="btn-primary" onclick="uploadInvoices()">Extract & Reconcile VAT</button>
            </div>
            <pre id="output">Awaiting invoice upload (1 to 10 files)...</pre>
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
                    <tr><td colspan="8" style="color:#8b949e; text-align:center;">No invoices extracted yet. Upload 1 to 10 receipts above to populate your ledger.</td></tr>
                </tbody>
            </table>
        </div>

        <script>
            const ledger = [];

            async function uploadInvoices() {
                const fileInput = document.getElementById('invoiceFile');
                const output = document.getElementById('output');
                const uploadBtn = document.getElementById('uploadBtn');
                const files = Array.from(fileInput.files);

                if (files.length < 1) {
                    output.textContent = "Please select at least 1 invoice or receipt file.";
                    return;
                }
                if (files.length > 10) {
                    output.textContent = "Maximum 10 files allowed per batch. You selected " + files.length + " files.";
                    return;
                }

                uploadBtn.disabled = true;
                const batchResults = [];

                for (let i = 0; i < files.length; i++) {
                    output.textContent = files.length === 1
                        ? "Processing invoice………………."
                        : "Processing invoice " + (i + 1) + " of " + files.length + " (" + files[i].name + ")……………….";

                    const formData = new FormData();
                    formData.append("file", files[i]);

                    try {
                        const res = await fetch("/extract-invoice", { method: "POST", body: formData });
                        const text = await res.text();
                        try {
                            const data = JSON.parse(text);
                            if (!res.ok) {
                                batchResults.push({ file: files[i].name, error: data.detail || text });
                            } else {
                                ledger.push(data);
                                batchResults.push(data);
                                renderLedger();
                            }
                        } catch {
                            batchResults.push({ file: files[i].name, error: "Server Error (" + res.status + "): " + text });
                        }
                    } catch (err) {
                        batchResults.push({ file: files[i].name, error: "Network Error: " + err.message });
                    }
                }

                output.textContent = JSON.stringify(
                    batchResults.length === 1 ? batchResults[0] : batchResults,
                    null,
                    2
                );
                uploadBtn.disabled = false;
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
                    '"' + String(r.supplier_name).replace(/"/g, '""') + '"',
                    '="' + String(r.supplier_trn) + '"',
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
                const now = new Date();
                const pad = n => String(n).padStart(2, "0");
                const stamp = `${now.getFullYear()}-${pad(now.getMonth()+1)}-${pad(now.getDate())}_${pad(now.getHours())}-${pad(now.getMinutes())}-${pad(now.getSeconds())}`;
                link.setAttribute("download", `uae_vat_ledger_${stamp}.csv`);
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
        Format invoice_date strictly as DD-MM-YYYY (for example 12-12-2026 or 03-02-2026).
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
        raw_curr = str(data.get("currency", "AED")).strip().upper()
        data["currency"] = "AED" if raw_curr in {"", "AED", "DHS", "DH", "DIRHAM", "DIRHAMS", "د.إ", "N/A"} else raw_curr

        raw_date = str(data.get("invoice_date", "")).strip()
        for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%d-%b-%Y", "%d %b %Y", "%d-%B-%Y", "%Y-%m-%d", "%Y/%m/%d", "%d.%m.%Y"):
            try:
                data["invoice_date"] = datetime.strptime(raw_date, fmt).strftime("%d-%m-%Y")
                break
            except ValueError:
                pass

        clean_trn = "".join(ch for ch in str(data.get("supplier_trn", "")) if ch.isdigit())
        data["trn_valid"] = len(clean_trn) == 15 and clean_trn.startswith("10")
        expected_vat = round(data["subtotal_aed"] * 0.05, 2)
        data["vat_reconciled"] = abs(data["vat_amount_aed"] - expected_vat) <= 0.05
        return data
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Extraction failed: {str(e)}")
