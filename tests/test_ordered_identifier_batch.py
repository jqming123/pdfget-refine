"""Mixed identifier input keeps the row identity and result order."""

from unittest.mock import Mock

import pytest

from pdfget.fetcher import PaperFetcher
from pdfget.manager import UnifiedDownloadManager


@pytest.fixture
def fetcher(tmp_path):
    return PaperFetcher(cache_dir=tmp_path / "cache", output_dir=str(tmp_path / "pdfs"))


def test_string_limit_applies_before_any_conversion(fetcher, monkeypatch):
    doi = Mock()
    pmid = Mock()
    download = Mock(return_value=[{"success": True, "arxiv_id": "2401.01234"}])
    monkeypatch.setattr(fetcher.doi_converter, "batch_doi_to_pmcid", doi)
    monkeypatch.setattr(fetcher.pmcid_retriever, "process_papers", pmid)
    monkeypatch.setattr(UnifiedDownloadManager, "download_batch", download)

    results = fetcher.download_from_unified_input(
        "2401.01234,10.1000/outside,38238491,PMC123456", limit=1
    )

    doi.assert_not_called()
    pmid.assert_not_called()
    assert download.call_args.args[0][0]["arxiv_id"] == "2401.01234"
    assert results == [
        {
            "input_identifier": "2401.01234",
            "input_index": 1,
            "arxiv_id": "2401.01234",
            "success": True,
        }
    ]


@pytest.mark.parametrize("file_format, delimiter", [("csv", ","), ("tsv", "\t")])
def test_mixed_file_preserves_positions_duplicates_and_failures(
    fetcher, monkeypatch, tmp_path, file_format, delimiter
):
    path = tmp_path / f"batch.{file_format}"
    path.write_text(
        "\n".join(
            f"{identifier}{delimiter}{note}"
            for identifier, note in [
                ("Paper ID", "Note"),
                ("2401.01234", '"First\ncontinued"'),
                ("", "Blank"),
                ("10.1000/known", "Known DOI"),
                ("38238491", "Unknown PMID"),
                ("not-an-id", "Invalid"),
                ("10.1000/known", "Duplicate"),
                ("10.1000/unknown", "Unknown DOI"),
                ("10.1000/outside-limit", "Outside limit"),
            ]
        ),
        encoding="utf-8-sig",
    )
    doi = Mock(return_value={"10.1000/known": "PMC222222", "10.1000/unknown": None})
    pmid = Mock(return_value=[{"pmid": "38238491"}])
    download = Mock(
        side_effect=lambda papers: [
            {
                "success": bool(paper.get("arxiv_id")),
                "error": "" if paper.get("arxiv_id") else "source failed",
            }
            for paper in papers
        ]
    )
    monkeypatch.setattr(fetcher.doi_converter, "batch_doi_to_pmcid", doi)
    monkeypatch.setattr(fetcher.pmcid_retriever, "process_papers", pmid)
    monkeypatch.setattr(UnifiedDownloadManager, "download_batch", download)

    results = fetcher.download_from_unified_input(str(path), column="paper id", limit=6)

    doi.assert_called_once_with(["10.1000/known", "10.1000/unknown"])
    pmid.assert_called_once()
    assert [paper["identifier"] for paper in download.call_args.args[0]] == [
        "2401.01234",
        "PMC222222",
        "PMC222222",
    ]
    assert [result["input_identifier"] for result in results] == [
        "2401.01234",
        "10.1000/known",
        "38238491",
        "not-an-id",
        "10.1000/known",
        "10.1000/unknown",
    ]
    assert [result["input_index"] for result in results] == [1, 3, 4, 5, 6, 7]
    assert [result["input_row"] for result in results] == [2, 5, 6, 7, 8, 9]
    assert [result["success"] for result in results] == [
        True,
        False,
        False,
        False,
        False,
        False,
    ]
    assert "PMID" in results[2]["error"]
    assert "DOI" in results[5]["error"]
    assert results[1]["error"] == results[4]["error"] == "source failed"


def test_explicit_column_must_exist_and_auto_can_use_first_column(
    fetcher, monkeypatch, tmp_path
):
    path = tmp_path / "batch.csv"
    path.write_text("Isbn,Notes\nPMC123456,Example\n", encoding="utf-8")
    download = Mock(return_value=[{"success": True, "pmcid": "PMC123456"}])
    monkeypatch.setattr(UnifiedDownloadManager, "download_batch", download)

    with pytest.raises(ValueError, match="Typo"):
        fetcher.download_from_unified_input(str(path), column="Typo")
    download.assert_not_called()
    assert (
        fetcher.download_from_unified_input(str(path))[0]["input_identifier"]
        == "PMC123456"
    )


@pytest.mark.parametrize("delay", [0.0, 2.5])
def test_direct_input_forwards_delay(fetcher, monkeypatch, delay):
    from pdfget import manager

    constructor = Mock(
        return_value=Mock(download_batch=Mock(return_value=[{"success": True}]))
    )
    monkeypatch.setattr(manager, "UnifiedDownloadManager", constructor)

    assert fetcher.download_from_unified_input("PMC123456", base_delay=delay)[0][
        "success"
    ]
    assert constructor.call_args.kwargs["base_delay"] == delay
