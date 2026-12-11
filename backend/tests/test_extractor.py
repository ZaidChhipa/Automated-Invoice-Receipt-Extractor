import base64
import json
from types import SimpleNamespace

import pytest
from google.genai import errors

from app import schemas
from app.services import extractor


@pytest.mark.parametrize(
    ("mime_type", "content_type", "suffix"),
    [
        ("image/jpeg", "image", ".jpg"),
        ("application/pdf", "document", ".pdf"),
    ],
)
def test_extract_uses_interactions_structured_output(
    monkeypatch, tmp_path, mime_type, content_type, suffix
):
    file_path = tmp_path / f"invoice{suffix}"
    file_bytes = b"sample uploaded document"
    file_path.write_bytes(file_bytes)
    captured = {}
    expected = {
        "vendor_name": "Acme",
        "invoice_number": "INV-1",
        "invoice_date": "2025-01-02",
        "currency": "USD",
        "subtotal": 10,
        "tax_amount": 1,
        "total_amount": 11,
        "line_items": [],
    }

    class FakeInteractions:
        def create(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(output_text=json.dumps(expected))

    class FakeClient:
        def __init__(self, *, api_key):
            assert api_key == "test-key"
            self.interactions = FakeInteractions()

    monkeypatch.setattr(extractor.genai, "Client", FakeClient)
    monkeypatch.setattr(
        extractor,
        "get_settings",
        lambda: SimpleNamespace(gemini_api_key="test-key"),
    )

    result = extractor.extract_invoice_data(str(file_path), mime_type)

    assert isinstance(result, schemas.InvoiceExtraction)
    assert result.vendor_name == "Acme"
    assert captured["model"] == "gemini-3.6-flash"
    assert captured["store"] is False
    assert 0 < captured["timeout"] <= extractor.REQUEST_TIMEOUT_SECONDS
    assert captured["input"][0] == {
        "type": content_type,
        "data": base64.b64encode(file_bytes).decode("ascii"),
        "mime_type": mime_type,
    }
    assert captured["response_format"]["mime_type"] == "application/json"
    assert captured["response_format"]["schema"] == schemas.InvoiceExtraction.model_json_schema()


def test_temporary_gemini_overload_is_retried(monkeypatch, tmp_path):
    file_path = tmp_path / "invoice.jpg"
    file_path.write_bytes(b"sample image")
    attempts = []
    delays = []

    class FakeInteractions:
        def create(self, **_kwargs):
            attempts.append(True)
            if len(attempts) < 3:
                raise errors.ServerError(
                    503,
                    {"error": {"message": "Temporarily overloaded", "status": "UNAVAILABLE"}},
                )
            return SimpleNamespace(
                output_text=json.dumps({"vendor_name": "Acme", "total_amount": 12})
            )

    class FakeClient:
        def __init__(self, *, api_key):
            self.interactions = FakeInteractions()

    monkeypatch.setattr(extractor.genai, "Client", FakeClient)
    monkeypatch.setattr(
        extractor,
        "get_settings",
        lambda: SimpleNamespace(gemini_api_key="test-key"),
    )
    monkeypatch.setattr(extractor.time, "sleep", delays.append)

    result = extractor.extract_invoice_data(str(file_path), "image/jpeg")

    assert result.vendor_name == "Acme"
    assert len(attempts) == 3
    assert delays == [2, 5]
