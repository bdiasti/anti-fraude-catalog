import re
from dataclasses import dataclass, field

from azure.ai.documentintelligence import DocumentIntelligenceClient
from azure.ai.documentintelligence.models import AnalyzeDocumentRequest
from azure.core.credentials import AzureKeyCredential

from app.config import settings


@dataclass
class CardAnalysisResult:
    is_card_detected: bool = False
    card_number_exposed: bool = False
    card_number_masked: str = ""
    expiry_date_found: bool = False
    cardholder_name: str = ""
    issuer: str = ""
    fraud_risk: str = "low"
    warnings: list[str] = field(default_factory=list)
    raw_fields: dict = field(default_factory=dict)


# Luhn algorithm to validate credit card numbers
def luhn_check(number: str) -> bool:
    digits = [int(d) for d in number]
    digits.reverse()
    total = 0
    for i, d in enumerate(digits):
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def find_card_numbers_in_text(text: str) -> list[str]:
    """Find potential credit card numbers in raw text using regex + Luhn."""
    cleaned = re.sub(r"[^0-9\s\-]", "", text)
    # Match 13-19 digit sequences (with optional spaces/dashes)
    patterns = re.findall(r"\b[\d]{4}[\s\-]?[\d]{4}[\s\-]?[\d]{4}[\s\-]?[\d]{1,7}\b", cleaned)
    results = []
    for p in patterns:
        digits_only = re.sub(r"[\s\-]", "", p)
        if 13 <= len(digits_only) <= 19 and luhn_check(digits_only):
            results.append(digits_only)
    return results


def mask_card_number(number: str) -> str:
    """Mask all but last 4 digits: **** **** **** 1234"""
    if len(number) < 8:
        return "*" * len(number)
    last4 = number[-4:]
    masked_len = len(number) - 4
    return "*" * masked_len + last4


def assess_fraud_risk(result: CardAnalysisResult) -> str:
    """Determine fraud risk level based on analysis findings."""
    if result.card_number_exposed:
        return "critical"
    if result.is_card_detected and result.expiry_date_found:
        return "high"
    if result.is_card_detected:
        return "medium"
    return "low"


def _get_client() -> DocumentIntelligenceClient:
    return DocumentIntelligenceClient(
        endpoint=settings.azure_endpoint,
        credential=AzureKeyCredential(settings.azure_key),
    )


def analyze_credit_card(image_bytes: bytes) -> CardAnalysisResult:
    """
    Analyze a credit card image using Azure Document Intelligence
    prebuilt-idDocument model and check for exposed card numbers.
    """
    client = _get_client()
    result = CardAnalysisResult()

    # Use prebuilt-idDocument which can detect credit cards
    poller = client.begin_analyze_document(
        model_id="prebuilt-idDocument",
        body=AnalyzeDocumentRequest(bytes_source=image_bytes),
    )
    analysis = poller.result()

    if not analysis.documents:
        return result

    doc = analysis.documents[0]
    result.is_card_detected = True
    doc_fields = doc.fields or {}
    result.raw_fields = {k: v.content for k, v in doc_fields.items() if v and v.content}

    # Extract known fields
    if "CardNumber" in doc_fields and doc_fields["CardNumber"].content:
        raw_number = re.sub(r"\s", "", doc_fields["CardNumber"].content)
        result.card_number_exposed = True
        result.card_number_masked = mask_card_number(raw_number)
        result.warnings.append(
            "CRITICAL: Full credit card number detected in the image."
        )

    if "ExpirationDate" in doc_fields and doc_fields["ExpirationDate"].content:
        result.expiry_date_found = True
        result.warnings.append("Expiration date detected in the image.")

    if "CardHolderName" in doc_fields and doc_fields["CardHolderName"].content:
        result.cardholder_name = doc_fields["CardHolderName"].content

    if "IssuingBank" in doc_fields and doc_fields["IssuingBank"].content:
        result.issuer = doc_fields["IssuingBank"].content

    # Also scan raw text content for card numbers the model might have missed
    if analysis.content:
        found_numbers = find_card_numbers_in_text(analysis.content)
        if found_numbers and not result.card_number_exposed:
            result.card_number_exposed = True
            result.card_number_masked = mask_card_number(found_numbers[0])
            result.warnings.append(
                "CRITICAL: Credit card number found in OCR text content."
            )

    result.fraud_risk = assess_fraud_risk(result)
    return result
