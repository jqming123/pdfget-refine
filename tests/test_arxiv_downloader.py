import sys
from pathlib import Path
from unittest.mock import Mock

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pdfget.downloader import PDFDownloader


class TestArxivDownloader:
    def test_download_arxiv_pdf_success(self, tmp_path):
        session = Mock()
        downloader = PDFDownloader(str(tmp_path / "pdfs"), session)
        downloader._try_download_from_url = Mock(
            return_value={"success": True, "path": "/path/to/arxiv.pdf"}
        )

        result = downloader.download_arxiv_pdf("2301.12345v2")

        assert result["success"] is True
        downloader._try_download_from_url.assert_called_once_with(
            "https://arxiv.org/pdf/2301.12345v2.pdf",
            "2301.12345v2",
            "",
        )

    def test_download_paper_routes_arxiv(self, tmp_path):
        session = Mock()
        downloader = PDFDownloader(str(tmp_path / "pdfs"), session)
        downloader.download_arxiv_pdf = Mock(
            return_value={"success": True, "path": "/path/to/arxiv.pdf"}
        )

        paper = {"arxiv_id": "2301.12345", "title": "Test arXiv paper"}
        result = downloader.download_paper(paper)

        assert result["success"] is True
        downloader.download_arxiv_pdf.assert_called_once_with("2301.12345")


def test_legacy_arxiv_id_downloads_to_a_flat_filename(tmp_path, requests_mock):
    url = "https://arxiv.org/pdf/hep-th/9901001v1.pdf"
    pdf = b"%PDF-1.4\n%%EOF\n"
    requests_mock.get(url, content=pdf, headers={"Content-Type": "application/pdf"})
    downloader = PDFDownloader(str(tmp_path), requests.Session())

    result = downloader.download_arxiv_pdf("arXiv:hep-th/9901001v1")

    assert result["success"]
    assert Path(result["path"]) == tmp_path / "hep-th_9901001v1.pdf"
    assert Path(result["path"]).read_bytes() == pdf
    assert requests_mock.last_request.url == url


def test_retryable_download_status_retries_and_closes_both_responses(
    tmp_path, monkeypatch
):
    url = "https://arxiv.org/pdf/2301.12345.pdf"
    pdf = b"%PDF-1.4\n%%EOF\n"
    throttled = Mock(status_code=429)
    throttled.raise_for_status.side_effect = requests.HTTPError(
        "limited", response=throttled
    )
    success = Mock(headers={"content-type": "application/pdf"}, content=pdf)
    session = Mock()
    session.get.side_effect = [throttled, success]
    sleep = Mock()
    monkeypatch.setattr("pdfget.retry.time.sleep", sleep)

    result = PDFDownloader(str(tmp_path), session).download_arxiv_pdf("2301.12345")

    assert result["success"] is True
    assert session.get.call_count == 2
    session.get.assert_called_with(url, timeout=30, stream=True)
    sleep.assert_called_once()
    throttled.close.assert_called_once()
    success.close.assert_called_once()


def test_permanent_download_status_is_not_retried(tmp_path, requests_mock, monkeypatch):
    url = "https://arxiv.org/pdf/2301.12345.pdf"
    not_found = requests_mock.get(url, status_code=404)
    sleep = Mock()
    monkeypatch.setattr("pdfget.retry.time.sleep", sleep)

    result = PDFDownloader(str(tmp_path), requests.Session()).download_arxiv_pdf(
        "2301.12345"
    )

    assert result["success"] is False
    assert not_found.call_count == 1
    sleep.assert_not_called()
