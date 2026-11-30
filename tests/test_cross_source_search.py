"""Combined searches preserve downloads and include the requested sources."""

from unittest.mock import Mock

import requests

from pdfget.paper_schema import normalize_paper_record
from pdfget.searcher import PaperSearcher


def test_combined_search_fills_duplicate_metadata_before_applying_limit(monkeypatch):
    searcher = PaperSearcher(requests.Session())
    pubmed = normalize_paper_record({"pmid": "1", "title": "PubMed title"}, "pubmed")
    europe = normalize_paper_record(
        {"pmid": "1", "pmcid": "PMC123", "abstract": "Full abstract"}, "europe_pmc"
    )
    monkeypatch.setattr(searcher, "search_pubmed", Mock(return_value=[pubmed]))
    monkeypatch.setattr(
        searcher, "search_europepmc", Mock(return_value=[{"pmid": "2"}, europe])
    )

    (paper,) = searcher.search_all_sources("example", limit=1)
    assert paper["title"] == "PubMed title"
    assert paper["source"] == "pubmed"
    assert paper["abstract"] == "Full abstract"
    assert paper["pmcid"] == paper["identifier"] == "PMC123"
    assert paper["is_downloadable"] is True


def test_combined_limit_does_not_exclude_arxiv(monkeypatch):
    searcher = PaperSearcher(requests.Session())
    monkeypatch.setattr(
        searcher,
        "search_pubmed",
        Mock(return_value=[{"pmid": "1"}, {"pmid": "2"}, {"pmid": "3"}]),
    )
    monkeypatch.setattr(
        searcher, "search_europepmc", Mock(return_value=[{"pmid": "4"}])
    )
    monkeypatch.setattr(
        searcher, "search_arxiv", Mock(return_value=[{"arxiv_id": "2401.01234"}])
    )

    assert searcher.search_all_sources("example", limit=3, include_arxiv=True) == [
        {"pmid": "1"},
        {"pmid": "4"},
        {"arxiv_id": "2401.01234"},
    ]


def test_cli_combined_statistics_use_requested_sources(monkeypatch, tmp_path, capsys):
    import json
    import sys

    from pdfget import main as cli

    monkeypatch.setenv("PDFGET_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.chdir(tmp_path)
    pubmed = Mock(return_value=[{"pmid": "1", "source": "pubmed"}])
    europe = Mock(return_value=[{"pmid": "1", "pmcid": "PMC1", "source": "europe_pmc"}])
    arxiv = Mock(return_value=[{"arxiv_id": "2401.01234", "source": "arxiv"}])
    monkeypatch.setattr(PaperSearcher, "search_pubmed", pubmed)
    monkeypatch.setattr(PaperSearcher, "search_europepmc", europe)
    monkeypatch.setattr(PaperSearcher, "search_arxiv", arxiv)
    for source, total in [("both", 1), ("all", 2)]:
        monkeypatch.setattr(
            sys,
            "argv",
            ["pdfget", "-s", "example", "-S", source, "-l", "2", "--format", "json"],
        )

        cli.main()

        result = json.loads(capsys.readouterr().out)["statistics"]
        assert result["total"] == total
        assert result["with_pmcid"] == 1
        assert result["unchecked"] == total - 1
    assert pubmed.call_count == europe.call_count == 2
    arxiv.assert_called_once_with("example", 2)
