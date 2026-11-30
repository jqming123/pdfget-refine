#!/usr/bin/env python3
"""Unit tests for PMC OA AWS downloader."""

from pathlib import Path
from unittest.mock import Mock

import pytest
import requests

from src.pdfget.pmc_oa_aws import PMCOAAWSService

PDF_BYTES = b"%PDF-1.7\nfixture\n%%EOF\n"


def _make_response(status_code: int = 200, text: str | None = None, json_data=None):
    response = Mock(spec=requests.Response)
    response.status_code = status_code
    response.text = text or ""
    response.json.return_value = json_data
    response.iter_content.return_value = [PDF_BYTES]
    response.raise_for_status.return_value = None
    return response


def test_select_latest_version():
    session = Mock(spec=requests.Session)
    service = PMCOAAWSService("/tmp", session)

    prefixes = ["PMC13115980.1/", "PMC13115980.3/", "PMC13115980.2/"]
    latest = service._select_latest_version("PMC13115980", prefixes)

    assert latest == "PMC13115980.3"


def test_select_latest_version_alt():
    session = Mock(spec=requests.Session)
    service = PMCOAAWSService("/tmp", session)

    prefixes = ["PMC8696154.1/", "PMC8696154.2/"]
    latest = service._select_latest_version("PMC8696154", prefixes)

    assert latest == "PMC8696154.2"


def test_download_pdf_uses_metadata(tmp_path: Path):
    session = Mock(spec=requests.Session)
    service = PMCOAAWSService(str(tmp_path), session)

    list_xml = """<?xml version="1.0" encoding="UTF-8"?>
<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">
    <CommonPrefixes><Prefix>PMC10160550.1/</Prefix></CommonPrefixes>
    <CommonPrefixes><Prefix>PMC10160550.2/</Prefix></CommonPrefixes>
</ListBucketResult>"""
    metadata = {
        "pdf_url": "s3://pmc-oa-opendata/PMC10160550.2/PMC10160550.2.pdf?md5=abc"
    }

    list_response = _make_response(text=list_xml)
    metadata_response = _make_response(json_data=metadata)
    pdf_response = _make_response()

    def _side_effect(url, *args, **kwargs):
        if "list-type=2" in url:
            return list_response
        if "/metadata/" in url:
            return metadata_response
        return pdf_response

    session.get.side_effect = _side_effect

    output_path = tmp_path / "PMC10160550.pdf"
    result = service.download_pdf("PMC10160550", output_path)

    assert result["success"] is True
    assert output_path.exists()
    assert output_path.read_bytes() == PDF_BYTES
    pdf_response.close.assert_called_once_with()


@pytest.mark.parametrize("previously_present", [False, True])
def test_interrupted_stream_never_replaces_destination(tmp_path, previously_present):
    session = Mock(spec=requests.Session)
    response = _make_response()
    session.get.return_value = response
    service = PMCOAAWSService(str(tmp_path), session)
    destination = tmp_path / "paper.pdf"
    if previously_present:
        destination.write_bytes(PDF_BYTES)

    def interrupted_chunks():
        yield b"%PDF-1.7\npartial"
        raise requests.exceptions.ChunkedEncodingError("mock interrupted stream")

    response.iter_content.return_value = interrupted_chunks()
    assert not service._download_pdf("https://example.invalid/paper.pdf", destination)
    if previously_present:
        assert destination.read_bytes() == PDF_BYTES
        assert list(tmp_path.iterdir()) == [destination]
    else:
        assert not list(tmp_path.iterdir())
    response.close.assert_called_once_with()


@pytest.mark.parametrize(
    "chunks", [[], [b"<html>invalid</html>"], [b"%PDF-1.7\ntruncated"]]
)
def test_invalid_pdf_keeps_previous_file(tmp_path, chunks):
    session = Mock(spec=requests.Session)
    response = _make_response()
    response.iter_content.return_value = chunks
    session.get.return_value = response
    service = PMCOAAWSService(str(tmp_path), session)
    destination = tmp_path / "paper.pdf"
    destination.write_bytes(PDF_BYTES)

    assert not service._download_pdf("https://example.invalid/paper.pdf", destination)
    assert destination.read_bytes() == PDF_BYTES
    assert list(tmp_path.iterdir()) == [destination]
    response.close.assert_called_once_with()


def test_complete_pdf_replaces_destination_after_stream_finishes(tmp_path):
    session = Mock(spec=requests.Session)
    response = _make_response()
    session.get.return_value = response
    service = PMCOAAWSService(str(tmp_path), session)
    destination = tmp_path / "paper.pdf"
    previous = b"%PDF-1.7\nprevious\n%%EOF\n"
    destination.write_bytes(previous)

    def valid_chunks():
        yield b""
        yield PDF_BYTES[:2]
        yield PDF_BYTES[2:-3]
        assert destination.read_bytes() == previous
        yield PDF_BYTES[-3:]

    response.iter_content.return_value = valid_chunks()
    assert service._download_pdf("https://example.invalid/paper.pdf", destination)
    assert destination.read_bytes() == PDF_BYTES
    assert list(tmp_path.iterdir()) == [destination]
    response.close.assert_called_once_with()


def test_replace_failure_preserves_destination_and_cleans_temporary_file(
    tmp_path, monkeypatch
):
    session = Mock(spec=requests.Session)
    response = _make_response()
    session.get.return_value = response
    service = PMCOAAWSService(str(tmp_path), session)
    destination = tmp_path / "paper.pdf"
    previous = b"%PDF-1.7\nprevious\n%%EOF\n"
    destination.write_bytes(previous)
    monkeypatch.setattr(
        Path, "replace", Mock(side_effect=PermissionError("mock replace failed"))
    )

    assert not service._download_pdf("https://example.invalid/paper.pdf", destination)
    assert destination.read_bytes() == previous
    assert list(tmp_path.iterdir()) == [destination]
    response.close.assert_called_once_with()
