"""CLI credentials reach the NCBI client used for downloads."""

import sys
from unittest.mock import Mock

import pytest

from pdfget import main as cli
from pdfget.fetcher import PaperFetcher


@pytest.mark.parametrize("mode", [["-m", "38238491"], ["-s", "example", "-d"]])
def test_download_modes_forward_ncbi_credentials(monkeypatch, tmp_path, mode):
    monkeypatch.setenv("PDFGET_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "pdfget",
            *mode,
            "-o",
            str(tmp_path),
            "-e",
            "example@example.com",
            "-k",
            "fake-key",
        ],
    )
    seen = []

    def observe(fetcher, *_args, **_kwargs):
        seen.append(fetcher)
        return [{"success": True, "pmcid": "PMC123"}]

    monkeypatch.setattr(PaperFetcher, "download_from_unified_input", observe)
    monkeypatch.setattr(PaperFetcher, "search_papers", observe)
    monkeypatch.setattr(
        cli.UnifiedDownloadManager,
        "download_batch",
        Mock(return_value=[{"success": True, "pmcid": "PMC123"}]),
    )

    cli.main()

    (fetcher,) = seen
    assert fetcher.pmcid_retriever.email == "example@example.com"
    assert fetcher.pmcid_retriever.api_key == "fake-key"
    with cli.UnifiedDownloadManager(fetcher)._create_thread_fetcher() as worker:
        assert (worker.email, worker.api_key) == ("example@example.com", "fake-key")
