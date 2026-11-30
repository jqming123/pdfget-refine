"""Regression tests for CLI download reports and process status."""

import json
from unittest.mock import Mock

import pytest

from pdfget import main as cli


@pytest.mark.parametrize(
    ("mode", "papers", "results", "should_fail"),
    [
        ("direct", None, [{"success": False, "error": "unavailable"}], True),
        ("direct", None, [], True),
        (
            "search",
            [{"pmcid": "PMC123"}],
            [{"success": False, "error": "unavailable"}],
            True,
        ),
        ("search", [{"pmid": "123456"}], [], True),
        ("search", [], [], True),
        (
            "direct",
            None,
            [{"success": False, "error": "unavailable"}, {"success": True}],
            False,
        ),
    ],
)
def test_download_always_reports_results(
    monkeypatch, tmp_path, capsys, mode, papers, results, should_fail
):
    fetcher = Mock()
    fetcher.search_papers.return_value = papers
    fetcher.download_from_unified_input.return_value = results
    manager = Mock()
    manager.download_batch.return_value = results
    monkeypatch.setattr(cli, "PaperFetcher", Mock(return_value=fetcher))
    monkeypatch.setattr(cli, "UnifiedDownloadManager", Mock(return_value=manager))
    monkeypatch.setattr(cli, "get_main_logger", Mock())
    mode_args = ["-m", "PMC123"] if mode == "direct" else ["-s", "test"]
    monkeypatch.setattr(
        "sys.argv",
        ["pdfget", *mode_args, "-d", "--format", "json", "-o", str(tmp_path)],
    )
    report_path = tmp_path / "download_results.json"
    report_path.write_text('{"success":42}', encoding="utf-8")

    if should_fail:
        with pytest.raises(SystemExit) as exc_info:
            cli.main()
        assert exc_info.value.code == 1
    else:
        assert cli.main() is None

    payload = json.loads(capsys.readouterr().out)
    assert payload["schema"] == "download_result.v1"
    assert payload["source"] == ("unified_input" if mode == "direct" else "search")
    assert payload["total"] == len(results)
    assert payload["success"] == (0 if should_fail else 1)
    assert payload["results"] == results
    assert json.loads(report_path.read_text(encoding="utf-8")) == payload
    if mode == "search":
        assert manager.download_batch.called == bool(papers and papers[0].get("pmcid"))
    else:
        assert payload["input_value"] == "PMC123"


def test_pmcid_stats_console_displays_unchecked_separately(capsys):
    cli.print_pmcid_stats(
        {
            "query": "test",
            "total": 2,
            "checked": 1,
            "with_pmcid": 0,
            "without_pmcid": 1,
            "unchecked": 1,
            "rate": 0,
            "elapsed_seconds": 1,
        }
    )
    output = capsys.readouterr().out
    assert "无 PMCID: 1 篇" in output
    assert "未能检查: 1 篇" in output


def test_failed_download_path_is_not_counted_as_saved_output():
    stats = cli.log_download_stats(
        Mock(),
        [
            {"success": False, "path": "partial.pdf", "full_text_url": "example"},
            {"success": True, "path": "complete.pdf"},
        ],
    )
    assert stats["success_count"] == 1
    assert stats["pdf_count"] == 1
    assert stats["html_count"] == 0
