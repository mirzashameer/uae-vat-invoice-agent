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
    vat_reconciled: bool = Field(description="True if vat_amount_aed is 5% of subtotal_aed")

@app.get("/", response_class=HTMLResponse)
async def home():
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>UAE VAT & Invoice Reconciliation Agent</title>
        <style>
            body { font-family: -apple-system, sans-serif; max-width: 680px; margin: 40px auto; padding: 20px; background: #0d1117; color: #e6edf3; }
            .card { background: #161b22; border: 1px solid #30363d; border-radius: 10px; padding: 24px; }
            h2 { margin-top: 0; color: #58a6ff; }
            input[type=file], button { margin-top: 12px; display: block; width: 100%; padding: 10px; border-radius: 6px; }
            button { background: #238636; color: white; border: none; font-weight: 600; cursor: pointer; }
            button:hover { background: #2ea043; }
            pre { background: #0d1117; padding: 16px; border-radius: 6px; border: 1px solid #30363d; overflow-x: auto; margin-top: 16px; white-space: pre-wrap; }
        </style>
    </head>
    <body>
        <div class="card">
            <h2>UAE VAT & Invoice Reconciliation Agent</h2>
            <p>Upload any UAE supplier invoice or receipt photo (JPG, PNG, WEBP, HEIC, or PDF) to extract TRN, validate 5% UAE VAT, and generate structured accounting JSON.</p>
            <input type="file" id="invoiceFile" accept="image/*,.pdf,.heic,.heif" />
            <button onclick="uploadInvoice()">Extract & Reconcile VAT</button>
            <pre id="output">Awaiting invoice upload...</pre>
        </div>
        <script>
            async function uploadInvoice() {
                const fileInput = document.getElementById('invoiceFile');
                const output = document.getElementById('output');
                if (!fileInput.files.length) { output.textContent = "Please select an image or PDF invoice first."; return; }
                output.textContent = "Processing invoice with Gemini AI...";
                const formData = new FormData();
                formData.append("file", fileInput.files[0]);
                try {
                    const res = await fetch("/extract-invoice", { method: "POST", body: formData });
                    const text = await res.text();
                    try {
                        output.textContent = JSON.stringify(JSON.parse(text), null, 2);
                    } catch {
                        output.textContent = "Server Error (" + res.status + "): " + text;
                    }
                } catch (err) {
                    output.textContent = "Network Error: " + err.message;
                }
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
        expected_vat = round(data["subtotal_aed"] * 0.05, 2)
        data["vat_reconciled"] = abs(data["vat_amount_aed"] - expected_vat) <= 0.05
        return data
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Extraction failed: {str(e)}")
