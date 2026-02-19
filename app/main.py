from fastapi import FastAPI, File, HTTPException, UploadFile
from pydantic import BaseModel

from app.analyzer import CardAnalysisResult, analyze_credit_card
from app.config import settings

app = FastAPI(
    title="Anti-Fraud Credit Card Analyzer",
    description="Detects exposed credit card numbers in document images using Azure Document Intelligence.",
    version="1.0.0",
)

ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/png", "image/bmp", "image/tiff", "application/pdf"}
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB


class AnalysisResponse(BaseModel):
    is_card_detected: bool
    card_number_exposed: bool
    card_number_masked: str
    expiry_date_found: bool
    cardholder_name: str
    issuer: str
    fraud_risk: str
    warnings: list[str]


class HealthResponse(BaseModel):
    status: str
    azure_configured: bool


@app.get("/health", response_model=HealthResponse)
def health_check():
    return HealthResponse(
        status="healthy",
        azure_configured=bool(settings.azure_endpoint and settings.azure_key),
    )


@app.post("/analyze", response_model=AnalysisResponse)
async def analyze_document(file: UploadFile = File(...)):
    if file.content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type: {file.content_type}. Allowed: {', '.join(ALLOWED_CONTENT_TYPES)}",
        )

    if not settings.azure_endpoint or not settings.azure_key:
        raise HTTPException(
            status_code=503,
            detail="Azure Document Intelligence is not configured. Set AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT and AZURE_DOCUMENT_INTELLIGENCE_KEY.",
        )

    contents = await file.read()
    if len(contents) > MAX_FILE_SIZE:
        raise HTTPException(status_code=400, detail="File exceeds 10 MB limit.")

    try:
        result: CardAnalysisResult = analyze_credit_card(contents)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Azure analysis failed: {e}")

    return AnalysisResponse(
        is_card_detected=result.is_card_detected,
        card_number_exposed=result.card_number_exposed,
        card_number_masked=result.card_number_masked,
        expiry_date_found=result.expiry_date_found,
        cardholder_name=result.cardholder_name,
        issuer=result.issuer,
        fraud_risk=result.fraud_risk,
        warnings=result.warnings,
    )
