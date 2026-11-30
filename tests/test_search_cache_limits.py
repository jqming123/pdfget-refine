"""Cached searches must respect the requested result range."""

from unittest.mock import Mock, call

from pdfget.fetcher import PaperFetcher


def test_search_cache_grows_and_slices_without_overwriting_coverage(
    tmp_path, monkeypatch
):
    fetcher = PaperFetcher(
        cache_dir=tmp_path / "cache", output_dir=str(tmp_path / "pdfs")
    )
    search = Mock(
        side_effect=lambda _query, limit, _source: [
            {"pmid": str(index)} for index in range(limit)
        ]
    )
    monkeypatch.setattr(fetcher.searcher, "search_papers", search)

    assert len(fetcher.search_papers("example", 2)) == 2
    assert len(fetcher.search_papers("example", 5)) == 5
    assert len(fetcher.search_papers("example", 2)) == 2
    assert len(fetcher.search_papers("example", 5)) == 5
    assert search.call_args_list == [
        call("example", 2, "pubmed"),
        call("example", 5, "pubmed"),
    ]


def test_cache_records_requested_range_even_if_fewer_results_exist(
    tmp_path, monkeypatch
):
    fetcher = PaperFetcher(
        cache_dir=tmp_path / "cache", output_dir=str(tmp_path / "pdfs")
    )
    search = Mock(return_value=[{"pmid": "1", "pmcid": "PMC1"}, {"pmid": "2"}])
    enrich = Mock(
        side_effect=lambda papers: [
            {**paper, "pmcid_checked": True} for paper in papers
        ]
    )
    monkeypatch.setattr(fetcher.searcher, "search_papers", search)
    monkeypatch.setattr(fetcher, "add_pmcids", enrich)

    assert len(fetcher.search_papers("example", 5)) == 2
    assert len(fetcher.search_papers("example", 4, fetch_pmcid=True)) == 2
    assert len(fetcher.search_papers("example", 5, fetch_pmcid=True)) == 2
    assert len(fetcher.search_papers("example", 1)) == 1
    search.assert_called_once_with("example", 5, "pubmed")
    enrich.assert_called_once()
