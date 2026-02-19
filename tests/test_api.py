from io import BytesIO
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.analyzer import CardAnalysisResult
from app.main import app

client = TestClient(app)


class TestHealthEndpoint:
    def test_health_returns_200(self):
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"

    @patch("app.main.settings")
    def test_health_shows_azure_not_configured(self, mock_settings):
        mock_settings.azure_endpoint = ""
        mock_settings.azure_key = ""
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json()["azure_configured"] is False


class TestAnalyzeEndpoint:
    @patch("app.main.settings")
    def test_rejects_unsupported_file_type(self, mock_settings):
        mock_settings.azure_endpoint = "https://test.cognitiveservices.azure.com/"
        mock_settings.azure_key = "test-key"
        response = client.post(
            "/analyze",
            files={"file": ("test.txt", BytesIO(b"hello"), "text/plain")},
        )
        assert response.status_code == 400
        assert "Unsupported file type" in response.json()["detail"]

    @patch("app.main.settings")
    def test_rejects_when_azure_not_configured(self, mock_settings):
        mock_settings.azure_endpoint = ""
        mock_settings.azure_key = ""
        response = client.post(
            "/analyze",
            files={"file": ("card.jpg", BytesIO(b"\xff\xd8\xff"), "image/jpeg")},
        )
        assert response.status_code == 503
        assert "not configured" in response.json()["detail"]

    @patch("app.main.analyze_credit_card")
    @patch("app.main.settings")
    def test_successful_analysis(self, mock_settings, mock_analyze):
        mock_settings.azure_endpoint = "https://test.cognitiveservices.azure.com/"
        mock_settings.azure_key = "test-key"
        mock_analyze.return_value = CardAnalysisResult(
            is_card_detected=True,
            card_number_exposed=True,
            card_number_masked="************1486",
            expiry_date_found=True,
            cardholder_name="JOHN DOE",
            issuer="VISA",
            fraud_risk="critical",
            warnings=["CRITICAL: Full credit card number detected in the image."],
        )

        response = client.post(
            "/analyze",
            files={"file": ("card.png", BytesIO(b"\x89PNG"), "image/png")},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["is_card_detected"] is True
        assert data["card_number_exposed"] is True
        assert data["fraud_risk"] == "critical"
        assert data["card_number_masked"] == "************1486"

    @patch("app.main.analyze_credit_card")
    @patch("app.main.settings")
    def test_azure_failure_returns_502(self, mock_settings, mock_analyze):
        mock_settings.azure_endpoint = "https://test.cognitiveservices.azure.com/"
        mock_settings.azure_key = "test-key"
        mock_analyze.side_effect = Exception("Azure timeout")

        response = client.post(
            "/analyze",
            files={"file": ("card.jpg", BytesIO(b"\xff\xd8\xff"), "image/jpeg")},
        )
        assert response.status_code == 502
        assert "Azure analysis failed" in response.json()["detail"]

    @patch("app.main.analyze_credit_card")
    @patch("app.main.settings")
    def test_clean_card_returns_low_risk(self, mock_settings, mock_analyze):
        mock_settings.azure_endpoint = "https://test.cognitiveservices.azure.com/"
        mock_settings.azure_key = "test-key"
        mock_analyze.return_value = CardAnalysisResult()

        response = client.post(
            "/analyze",
            files={"file": ("doc.pdf", BytesIO(b"%PDF"), "application/pdf")},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["is_card_detected"] is False
        assert data["fraud_risk"] == "low"
        assert data["warnings"] == []
