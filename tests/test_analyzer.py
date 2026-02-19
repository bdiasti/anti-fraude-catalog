from unittest.mock import MagicMock, patch

import pytest

from app.analyzer import (
    CardAnalysisResult,
    analyze_credit_card,
    assess_fraud_risk,
    find_card_numbers_in_text,
    luhn_check,
    mask_card_number,
)


# --- luhn_check ---

class TestLuhnCheck:
    def test_valid_visa(self):
        assert luhn_check("4539578763621486") is True

    def test_valid_mastercard(self):
        assert luhn_check("5425233430109903") is True

    def test_valid_amex(self):
        assert luhn_check("374245455400126") is True

    def test_invalid_number(self):
        assert luhn_check("1234567890123456") is False

    def test_single_digit_zero(self):
        assert luhn_check("0") is True

    def test_invalid_single_digit(self):
        assert luhn_check("1") is False


# --- mask_card_number ---

class TestMaskCardNumber:
    def test_mask_16_digits(self):
        assert mask_card_number("4539578763621486") == "************1486"

    def test_mask_15_digits_amex(self):
        assert mask_card_number("374245455400126") == "***********0126"

    def test_short_number(self):
        assert mask_card_number("1234") == "****"

    def test_empty_string(self):
        assert mask_card_number("") == ""


# --- find_card_numbers_in_text ---

class TestFindCardNumbersInText:
    def test_finds_valid_visa(self):
        text = "Card: 4539 5787 6362 1486 exp 12/25"
        result = find_card_numbers_in_text(text)
        assert "4539578763621486" in result

    def test_finds_dashed_number(self):
        text = "Number: 4539-5787-6362-1486"
        result = find_card_numbers_in_text(text)
        assert "4539578763621486" in result

    def test_ignores_invalid_number(self):
        text = "Not a card: 1234 5678 9012 3456"
        result = find_card_numbers_in_text(text)
        assert len(result) == 0

    def test_no_numbers_in_text(self):
        text = "This is just plain text with no numbers."
        result = find_card_numbers_in_text(text)
        assert result == []

    def test_multiple_cards(self):
        text = "4539 5787 6362 1486 and 5425 2334 3010 9903"
        result = find_card_numbers_in_text(text)
        assert len(result) == 2


# --- assess_fraud_risk ---

class TestAssessFraudRisk:
    def test_critical_when_number_exposed(self):
        r = CardAnalysisResult(is_card_detected=True, card_number_exposed=True)
        assert assess_fraud_risk(r) == "critical"

    def test_high_when_card_and_expiry(self):
        r = CardAnalysisResult(is_card_detected=True, expiry_date_found=True)
        assert assess_fraud_risk(r) == "high"

    def test_medium_when_only_card(self):
        r = CardAnalysisResult(is_card_detected=True)
        assert assess_fraud_risk(r) == "medium"

    def test_low_when_nothing(self):
        r = CardAnalysisResult()
        assert assess_fraud_risk(r) == "low"


# --- analyze_credit_card (integration with mock) ---

def _make_mock_analysis(fields: dict | None = None, content: str = ""):
    """Build a mock AnalyzeResult returned by the Azure SDK."""
    mock_doc = MagicMock()
    if fields is not None:
        mock_fields = {}
        for k, v in fields.items():
            f = MagicMock()
            f.content = v
            mock_fields[k] = f
        mock_doc.fields = mock_fields
    else:
        mock_doc.fields = {}

    analysis = MagicMock()
    analysis.documents = [mock_doc]
    analysis.content = content
    return analysis


class TestAnalyzeCreditCard:
    @patch("app.analyzer._get_client")
    def test_detects_card_number(self, mock_get_client):
        analysis = _make_mock_analysis(
            fields={"CardNumber": "4539 5787 6362 1486", "ExpirationDate": "12/25"},
        )
        mock_client = MagicMock()
        mock_client.begin_analyze_document.return_value.result.return_value = analysis
        mock_get_client.return_value = mock_client

        result = analyze_credit_card(b"fake-image-bytes")

        assert result.is_card_detected is True
        assert result.card_number_exposed is True
        assert result.card_number_masked == "************1486"
        assert result.expiry_date_found is True
        assert result.fraud_risk == "critical"
        assert len(result.warnings) >= 1

    @patch("app.analyzer._get_client")
    def test_no_documents_returns_empty(self, mock_get_client):
        analysis = MagicMock()
        analysis.documents = []
        mock_client = MagicMock()
        mock_client.begin_analyze_document.return_value.result.return_value = analysis
        mock_get_client.return_value = mock_client

        result = analyze_credit_card(b"fake-image-bytes")

        assert result.is_card_detected is False
        assert result.fraud_risk == "low"

    @patch("app.analyzer._get_client")
    def test_card_number_in_ocr_text(self, mock_get_client):
        analysis = _make_mock_analysis(
            fields={},
            content="Some OCR text 4539 5787 6362 1486 more text",
        )
        mock_client = MagicMock()
        mock_client.begin_analyze_document.return_value.result.return_value = analysis
        mock_get_client.return_value = mock_client

        result = analyze_credit_card(b"fake-image-bytes")

        assert result.card_number_exposed is True
        assert "OCR" in result.warnings[0]

    @patch("app.analyzer._get_client")
    def test_card_detected_no_number(self, mock_get_client):
        analysis = _make_mock_analysis(
            fields={"CardHolderName": "JOHN DOE"},
        )
        mock_client = MagicMock()
        mock_client.begin_analyze_document.return_value.result.return_value = analysis
        mock_get_client.return_value = mock_client

        result = analyze_credit_card(b"fake-image-bytes")

        assert result.is_card_detected is True
        assert result.card_number_exposed is False
        assert result.cardholder_name == "JOHN DOE"
        assert result.fraud_risk == "medium"
