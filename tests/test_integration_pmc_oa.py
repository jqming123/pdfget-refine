"""Offline CLI regressions for PMC PDF routing, including worker fetchers."""

import logging
import sys

import pytest

from pdfget import main as cli

PMCID = "PMC10079098"
VERSION = f"{PMCID}.1"
S3 = "https://pmc-oa-opendata.s3.amazonaws.com"
S3_LIST = f"{S3}/?list-type=2&prefix={PMCID}.&delimiter=/"
S3_METADATA = f"{S3}/metadata/{VERSION}.json"
S3_PDF = f"{S3}/{VERSION}/{VERSION}.pdf"
EUROPE_PMC = f"https://europepmc.org/articles/{PMCID}?pdf=render"
PDF = b"%PDF-1.7\nfixture\n%%EOF\n"


@pytest.mark.integration
@pytest.mark.parametrize(
    ("flag", "s3_available", "europe_available", "expected_requests", "downloaded"),
    [
        ([], True, True, [S3_LIST, S3_METADATA, S3_PDF], True),
        ([], False, True, [S3_LIST, EUROPE_PMC], True),
        ([], False, False, [S3_LIST, EUROPE_PMC], False),
        (["-aws"], True, True, [S3_LIST, S3_METADATA, S3_PDF], True),
        (["-aws"], False, True, [S3_LIST], False),
        (["--europe-pmc"], True, True, [EUROPE_PMC], True),
        (["--europe-pmc"], True, False, [EUROPE_PMC], False),
    ],
    ids=[
        "auto-s3",
        "auto-fallback",
        "auto-both-fail",
        "s3-only",
        "s3-only-no-fallback",
        "europe-only",
        "europe-only-no-fallback",
    ],
)
def test_pmcid_cli_download_sources(
    monkeypatch,
    requests_mock,
    tmp_path,
    flag,
    s3_available,
    europe_available,
    expected_requests,
    downloaded,
):
    # Do not leave the CLI's named logger bound to this test's stderr.
    monkeypatch.setattr(cli, "get_main_logger", lambda: logging.getLogger(__name__))
    output = tmp_path / "pdfs"
    monkeypatch.setenv("PDFGET_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(
        sys, "argv", ["pdfget", "-m", PMCID, "-d", "-o", str(output), *flag]
    )
    if s3_available:
        requests_mock.get(
            S3_LIST,
            text=(
                '<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
                f"<CommonPrefixes><Prefix>{VERSION}/</Prefix></CommonPrefixes>"
                "</ListBucketResult>"
            ),
        )
        requests_mock.get(
            S3_METADATA,
            json={"pdf_url": f"s3://pmc-oa-opendata/{VERSION}/{VERSION}.pdf"},
        )
        requests_mock.get(S3_PDF, content=PDF)
    else:
        requests_mock.get(S3_LIST, text="<ListBucketResult />")

    if europe_available:
        requests_mock.get(
            EUROPE_PMC, content=PDF, headers={"Content-Type": "application/pdf"}
        )
    else:
        requests_mock.get(EUROPE_PMC, text="not a PDF")

    if downloaded:
        cli.main()
    else:
        with pytest.raises(SystemExit) as exc:
            cli.main()
        assert exc.value.code == 1

    assert [
        request.url for request in requests_mock.request_history
    ] == expected_requests
    pdf_path = output / f"{PMCID}.pdf"
    if downloaded:
        assert pdf_path.read_bytes() == PDF
    else:
        assert not pdf_path.exists()


def test_cli_rejects_multiple_pmc_sources(monkeypatch, requests_mock, capsys):
    monkeypatch.setattr(
        sys, "argv", ["pdfget", "-m", PMCID, "-d", "-aws", "--europe-pmc"]
    )
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 2
    assert "not allowed with argument -aws" in capsys.readouterr().err
    assert not requests_mock.request_history
