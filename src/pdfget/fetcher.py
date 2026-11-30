#!/usr/bin/env python3
"""
简化版文献获取器 - Linus风格
只做一件事：下载开放获取文献
遵循KISS原则：Keep It Simple, Stupid
"""

import csv
import json
import time
from collections.abc import Iterator
from itertools import islice
from pathlib import Path
from typing import Any, NamedTuple, cast

import requests

from .abstract_supplementor import AbstractSupplementor
from .base.ncbi_base import NCBIBaseModule
from .config import (
    DEFAULT_OUTPUT_DIR,
    DEFAULT_SOURCE,
    DOWNLOAD_BASE_DELAY,
    NCBI_API_KEY,
    NCBI_EMAIL,
    SOURCES,
    PMCDownloadSource,
    get_cache_dir,
)
from .doi_converter import DOIConverter
from .downloader import PDFDownloader
from .paper_schema import normalize_paper_record
from .pmcid import PMCIDRetriever
from .searcher import PaperSearcher
from .utils.cache_manager import CacheManager
from .utils.error_handling import handle_ncbi_errors
from .utils.identifier_utils import IdentifierUtils


class _InputIdentifier(NamedTuple):
    value: str
    position: int
    row: int | None = None


class PaperFetcher(NCBIBaseModule):
    """简单文献获取器"""

    def __init__(
        self,
        cache_dir: str | Path | None = None,
        output_dir: str = DEFAULT_OUTPUT_DIR,
        default_source: str | None = None,
        sources: "list[str] | None" = None,
        email: str = "",
        api_key: str = "",
        use_aws: bool = False,
        *,
        pmc_source: PMCDownloadSource = "auto",
    ):
        """
        初始化获取器

        Args:
            cache_dir: 缓存目录
            output_dir: PDF输出目录
            default_source: 默认数据源 (pubmed, europe_pmc)
            sources: 支持的数据源列表
            email: NCBI邮箱
            api_key: NCBI API密钥
            use_aws: 旧参数；为 True 时只使用 S3（除非指定 pmc_source）
            pmc_source: 仅用于按 PMCID 下载，不改变搜索来源
        """
        # 使用配置中的默认值或传入的参数
        email = email or NCBI_EMAIL
        api_key = api_key or NCBI_API_KEY

        # 初始化NCBI基类
        super().__init__(session=requests.Session(), email=email, api_key=api_key)

        # 设置获取器特有属性（缓存目录默认使用 XDG 标准路径）
        self.cache_dir = Path(cache_dir) if cache_dir else get_cache_dir()
        self.output_dir = Path(output_dir)
        self.default_source = default_source or DEFAULT_SOURCE
        self.sources = sources or SOURCES

        # 初始化缓存管理器
        self.cache_manager = CacheManager(cache_dir=self.cache_dir)

        # 确保输出目录存在
        self.output_dir.mkdir(parents=True, exist_ok=True)

        # 初始化子模块
        self.searcher = PaperSearcher(
            self.session, email=self.email, api_key=self.api_key
        )
        self.pmcid_retriever = PMCIDRetriever(
            self.session, email=self.email, api_key=self.api_key
        )
        self.doi_converter = DOIConverter(
            self.session, email=self.email, api_key=self.api_key
        )
        self.pdf_downloader = PDFDownloader(
            str(self.output_dir), self.session, use_aws, pmc_source=pmc_source
        )
        self.pmc_source = self.pdf_downloader.pmc_source
        self.use_aws = self.pdf_downloader.use_aws
        self.abstract_supplementor = AbstractSupplementor(timeout=5, delay=0.2)

    def _get_cache_key(self, query: str, source: str) -> str:
        """获取缓存键"""
        return f"search:v2:{source}:{query}"

    @handle_ncbi_errors(default_return=[])
    def search_papers(
        self,
        query: str,
        limit: int = 50,
        source: "str | None" = None,
        use_cache: bool = True,
        fetch_pmcid: bool = False,
    ) -> list[dict[Any, Any]]:
        """
        搜索文献

        Args:
            query: 检索词
            limit: 返回数量限制
            source: 数据源
            use_cache: 是否使用缓存
            fetch_pmcid: 是否自动获取PMCID

        Returns:
            文献列表
        """
        if limit <= 0:
            return []
        source = source or self.default_source
        cache_key = self._get_cache_key(query, source)
        cached = self.cache_manager.get(cache_key) if use_cache else None
        cache_entry = cached if isinstance(cached, dict) else {}
        cache_hit = (
            bool(cache_entry)
            and isinstance(cache_entry.get("requested_limit"), int)
            and cache_entry["requested_limit"] >= limit
            and isinstance(cache_entry.get("papers"), list)
        )
        if cache_hit:
            papers = cast(list[dict[Any, Any]], cache_entry["papers"])
            self.logger.info(f"从缓存加载最多 {limit} 条结果")
        else:
            papers = self.searcher.search_papers(query, limit, source)[:limit]
            if papers and source == "europe_pmc":
                papers = self.abstract_supplementor.supplement_abstracts_batch(papers)

        selected = papers[:limit]
        pending = [
            index
            for index, paper in enumerate(selected)
            if fetch_pmcid
            and source in ("pubmed", "both", "all")
            and paper.get("source", "pubmed") == "pubmed"
            and paper.get("pmid")
            and not paper.get("pmcid")
            and not paper.get("pmcid_checked")
        ]
        if pending:
            enriched = self.add_pmcids([selected[index] for index in pending])
            for index, paper in zip(pending, enriched, strict=True):
                selected[index] = {
                    **paper,
                    **normalize_paper_record(paper),
                }

        if use_cache and papers and (not cache_hit or pending):
            self.cache_manager.set(
                cache_key,
                {
                    "requested_limit": cache_entry["requested_limit"]
                    if cache_hit
                    else limit,
                    "papers": selected + papers[limit:],
                },
                ttl=3600,
            )

        return selected

    def add_pmcids(
        self, papers: list[dict], use_fallback: bool | None = None
    ) -> list[dict]:
        """
        批量添加 PMCID

        Args:
            papers: 论文列表
            use_fallback: 是否使用逐个获取作为备选
                         如果为None，则使用配置文件中的PMCID_USE_FALLBACK值

        Returns:
            更新后的论文列表
        """
        self.logger.info(f"为 {len(papers)} 篇论文添加 PMCID")
        # 传递None让PMCIDRetriever自己使用配置的默认值
        return self.pmcid_retriever.process_papers(papers, use_fallback)

    def get_cache_info(self) -> dict:
        """获取缓存信息"""
        cache_files = list(self.cache_dir.glob("search_*.json"))
        total_size = sum(f.stat().st_size for f in cache_files)

        return {
            "search_cache_count": len(cache_files),
            "search_cache_size_bytes": total_size,
            "search_cache_size_mb": round(total_size / (1024 * 1024), 2),
            "pdf_cache": self.pdf_downloader.get_cache_info(),
        }

    def clear_cache(self, search_cache: bool = True, pdf_cache: bool = False) -> None:
        """
        清理缓存

        Args:
            search_cache: 是否清理搜索缓存
            pdf_cache: 是否清理 PDF 缓存
        """
        if search_cache:
            cache_files = list(self.cache_dir.glob("search_*.json"))
            for f in cache_files:
                f.unlink()
            self.logger.info(f"清理了 {len(cache_files)} 个搜索缓存文件")

        if pdf_cache:
            deleted_count = self.pdf_downloader.cleanup_old_pdfs(max_age_days=0)
            self.logger.info(f"清理了 {deleted_count} 个 PDF 文件")

    def _get_delimiter_for_path(self, file_path: str) -> str:
        """根据文件扩展名返回分隔符，默认 CSV 分隔符。"""
        import os

        _, ext = os.path.splitext(file_path.lower())
        return "\t" if ext == ".tsv" else ","

    def _read_identifiers_from_csv(
        self, csv_path: str, id_column: str | None = None
    ) -> dict[str, list[str]]:
        """Compatibility helper returning identifiers grouped by type."""
        identifiers: dict[str, list[str]] = {
            "pmcids": [],
            "pmids": [],
            "dois": [],
            "arxiv_ids": [],
        }
        for row in self._iter_csv_identifiers(csv_path, id_column):
            kind = IdentifierUtils.detect_identifier_type(row.value)
            if kind == "pmcid":
                normalized = IdentifierUtils.format_pmcid(row.value)
                if normalized:
                    identifiers["pmcids"].append(normalized)
            elif kind in ("pmid", "doi"):
                identifiers[f"{kind}s"].append(row.value)
            elif kind == "arxiv":
                arxiv_id = IdentifierUtils.normalize_arxiv_id(row.value)
                if arxiv_id:
                    identifiers["arxiv_ids"].append(arxiv_id)

        self.logger.info(
            f"从 CSV/TSV 读取标识符: PMCID={len(identifiers['pmcids'])}, "
            f"PMID={len(identifiers['pmids'])}, DOI={len(identifiers['dois'])}, "
            f"arXiv={len(identifiers['arxiv_ids'])}"
        )

        return identifiers

    def _read_pmcid_from_csv(
        self, csv_path: str, pmcid_column: str = "PMCID"
    ) -> list[str]:
        """
        从 CSV/TSV 文件读取 PMCID 列表

        Args:
            csv_path: CSV/TSV 文件路径
            pmcid_column: PMCID 列名（默认 "PMCID"）

        Returns:
            有效的 PMCID 列表
        """
        import csv
        import os

        if not os.path.exists(csv_path):
            raise FileNotFoundError(f"CSV/TSV 文件不存在: {csv_path}")

        delimiter = self._get_delimiter_for_path(csv_path)

        pmcid_list = []

        with open(csv_path, encoding="utf-8") as f:
            csv_reader = csv.reader(f, delimiter=delimiter)

            # 读取第一行作为表头
            header = next(csv_reader, None)

            # 如果没有表头，假设第一列就是PMCID
            if header is None:
                return []

            # 查找PMCID列的索引
            pmcid_col_index = 0  # 默认第一列
            if header:
                # 尝试查找列名
                for i, col in enumerate(header):
                    if col.strip().lower() == pmcid_column.lower():
                        pmcid_col_index = i
                        break

            # 读取数据行
            for row in csv_reader:
                if not row:  # 空行
                    continue

                if pmcid_col_index < len(row):
                    # 尝试标准化 PMCID
                    pmcid = IdentifierUtils.format_pmcid(row[pmcid_col_index])
                    if pmcid:
                        pmcid_list.append(pmcid)

        return pmcid_list

    def download_from_pmcid_csv(
        self,
        csv_path: str,
        limit: int | None = None,
        max_workers: int = 1,
        pmcid_column: str = "PMCID",
    ) -> list[dict]:
        """
        从 CSV/TSV 文件读取 PMCID 列表并下载 PDF

        Args:
            csv_path: CSV/TSV 文件路径
            limit: 限制下载数量
            max_workers: 最大并发数
            pmcid_column: PMCID 列名（默认 "PMCID"）

        Returns:
            下载结果列表
        """
        # 1. 读取并解析 CSV 文件
        pmcid_list = self._read_pmcid_from_csv(csv_path, pmcid_column)

        # 2. 转换为标准论文格式
        papers = [
            normalize_paper_record(
                {"pmcid": pmcid, "title": f"PMCID: {pmcid}", "source": "direct_pmcid"},
                "direct_pmcid",
                matched_by="pmcid",
            )
            for pmcid in pmcid_list
        ]

        # 3. 应用 limit 限制
        if limit is not None and limit > 0:
            papers = papers[:limit]

        # 4. 如果没有论文，直接返回空列表
        if not papers:
            return []

        # 5. 使用统一下载管理器下载
        from .manager import UnifiedDownloadManager

        download_manager = UnifiedDownloadManager(fetcher=self, max_workers=max_workers)

        return download_manager.download_batch(papers)

    def _convert_pmids_to_pmcids(self, pmids: list[str]) -> list[str]:
        """
        将 PMID 列表转换为 PMCID 列表

        Args:
            pmids: PMID 列表

        Returns:
            PMCID 列表（只包含成功转换的）
        """
        if not pmids:
            return []

        self.logger.info(f"开始转换 {len(pmids)} 个 PMID 为 PMCID")

        # 构建伪论文列表（只包含 PMID）
        fake_papers = [{"pmid": pmid, "title": f"PMID: {pmid}"} for pmid in pmids]

        # 使用 PMCIDRetriever 批量获取 PMCID
        papers_with_pmcid = self.pmcid_retriever.process_papers(fake_papers)

        # 提取成功获得 PMCID 的记录
        pmcids = []
        for paper in papers_with_pmcid:
            pmcid = paper.get("pmcid", "")
            if pmcid:
                pmcids.append(pmcid)

        success_rate = (len(pmcids) / len(pmids) * 100) if pmids else 0
        self.logger.info(
            f"PMID 转换完成: {len(pmcids)}/{len(pmids)} ({success_rate:.1f}%)"
        )

        return pmcids

    def _convert_dois_to_pmcids(self, dois: list[str]) -> list[str]:
        """
        将 DOI 列表转换为 PMCID 列表

        Args:
            dois: DOI 列表

        Returns:
            PMCID 列表（只包含成功转换的）
        """
        if not dois:
            return []

        self.logger.info(f"开始转换 {len(dois)} 个 DOI 为 PMCID")

        # 使用 DOIConverter 批量转换
        doi_pmcid_mapping = self.doi_converter.batch_doi_to_pmcid(dois)

        # 提取成功获得 PMCID 的记录
        pmcids = []
        for doi, pmcid in doi_pmcid_mapping.items():
            if pmcid:
                pmcids.append(pmcid)
                self.logger.debug(f"DOI转换成功: {doi} -> {pmcid}")
            else:
                self.logger.debug(f"DOI转换失败: {doi}")

        success_rate = (len(pmcids) / len(dois) * 100) if dois else 0
        self.logger.info(
            f"DOI 转换完成: {len(pmcids)}/{len(dois)} ({success_rate:.1f}%)"
        )

        return pmcids

    def _iter_csv_identifiers(
        self, csv_path: str, id_column: str | None
    ) -> Iterator[_InputIdentifier]:
        """Yield nonblank identifiers with their original CSV/TSV positions."""
        with open(csv_path, encoding="utf-8-sig", newline="") as file:
            reader = csv.reader(file, delimiter=self._get_delimiter_for_path(csv_path))
            header = next(reader, [])
            columns = [name.strip().casefold() for name in header]
            if id_column is not None:
                try:
                    column_index = columns.index(id_column.strip().casefold())
                except ValueError:
                    raise ValueError(
                        f"CSV/TSV 中找不到指定的标识符列: {id_column}"
                    ) from None
            elif not columns:
                return
            else:
                column_index = next(
                    (
                        columns.index(name)
                        for name in ("id", "pmcid", "doi", "pmid")
                        if name in columns
                    ),
                    0,
                )

            index = 0
            while True:
                row_number = reader.line_num + 1
                row = next(reader, None)
                if row is None:
                    break
                index += 1
                if column_index < len(row) and (value := row[column_index].strip()):
                    yield _InputIdentifier(value, index, row_number)

    def _download_identifier_rows(
        self,
        rows: Iterator[_InputIdentifier],
        limit: int | None,
        max_workers: int,
        base_delay: float | None,
    ) -> list[dict[str, Any]]:
        """Resolve a bounded input prefix and keep one result per original entry."""
        selected = list(
            islice(rows, limit) if limit is not None and limit > 0 else rows
        )
        if not selected:
            return []
        identifiers = [
            (row, IdentifierUtils.detect_identifier_type(row.value)) for row in selected
        ]

        pmids = dict.fromkeys(row.value for row, kind in identifiers if kind == "pmid")
        pmid_map = (
            {
                paper["pmid"]: paper["pmcid"]
                for paper in self.pmcid_retriever.process_papers(
                    [{"pmid": pmid, "title": f"PMID: {pmid}"} for pmid in pmids]
                )
                if paper.get("pmid") and paper.get("pmcid")
            }
            if pmids
            else {}
        )
        dois = list(
            dict.fromkeys(row.value for row, kind in identifiers if kind == "doi")
        )
        doi_map = self.doi_converter.batch_doi_to_pmcid(dois) if dois else {}

        results: list[dict[str, Any]] = []
        pending: list[tuple[int, dict[str, Any]]] = []
        for row, kind in identifiers:
            metadata: dict[str, Any] = {
                "input_identifier": row.value,
                "input_index": row.position,
            }
            if row.row is not None:
                metadata["input_row"] = row.row
            pmcid = ""
            arxiv_id = ""
            if kind == "pmcid":
                pmcid = IdentifierUtils.format_pmcid(row.value)
            elif kind == "pmid":
                pmcid = pmid_map.get(row.value, "")
            elif kind == "doi":
                pmcid = doi_map.get(row.value) or ""
            elif kind == "arxiv":
                arxiv_id = IdentifierUtils.normalize_arxiv_id(row.value) or ""

            if pmcid or arxiv_id:
                source = "mixed_identifiers" if row.row is not None else "direct_pmcid"
                if arxiv_id:
                    source = "direct_arxiv"
                paper = normalize_paper_record(
                    {
                        "pmcid": pmcid,
                        "arxiv_id": arxiv_id,
                        "title": f"PMCID: {pmcid}" if pmcid else f"arXiv: {arxiv_id}",
                        "source": source,
                    },
                    source,
                    matched_by=kind,
                )
                pending.append((len(results), cast(dict[str, Any], paper)))
            else:
                metadata["success"] = False
                metadata["error"] = (
                    f"无法将 {kind.upper()} 转换为 PMCID"
                    if kind in ("doi", "pmid")
                    else "无法识别的标识符"
                )
            results.append(metadata)

        if pending:
            from .manager import UnifiedDownloadManager

            manager = UnifiedDownloadManager(
                fetcher=self,
                max_workers=max_workers,
                base_delay=base_delay
                if base_delay is not None
                else DOWNLOAD_BASE_DELAY,
            )
            downloaded = manager.download_batch([paper for _, paper in pending])
            for (slot, _), result in zip(pending, downloaded, strict=True):
                results[slot] = {**result, **results[slot]}

        return results

    def download_from_identifiers(
        self,
        csv_path: str,
        id_column: str | None = None,
        limit: int | None = None,
        max_workers: int = 1,
        base_delay: float | None = None,
    ) -> list[dict]:
        """Download mixed CSV/TSV identifiers in their original input order."""
        return self._download_identifier_rows(
            self._iter_csv_identifiers(csv_path, id_column),
            limit,
            max_workers,
            base_delay,
        )

    def export_results(
        self, papers: list[dict], format: str = "json", filename: "str | None" = None
    ) -> str:
        """
        导出搜索结果

        Args:
            papers: 论文列表
            format: 导出格式 (json, csv, tsv)
            filename: 输出文件名（可选）

        Returns:
            输出文件路径
        """
        if not filename:
            timestamp = time.strftime("%Y%m%d_%H%M%S")
            filename = f"papers_{timestamp}.{format}"

        output_path = self.cache_dir / filename

        if format.lower() == "json":
            with open(output_path, "w", encoding="utf-8") as f:
                json.dump(papers, f, ensure_ascii=False, indent=2)
        elif format.lower() in ["csv", "tsv"]:
            import csv

            delimiter = "," if format.lower() == "csv" else "\t"

            with open(output_path, "w", encoding="utf-8", newline="") as f:
                if papers:
                    writer = csv.DictWriter(
                        f, fieldnames=papers[0].keys(), delimiter=delimiter
                    )
                    writer.writeheader()
                    writer.writerows(papers)
        else:
            raise ValueError(f"不支持的格式: {format}")

        self.logger.info(f"结果已导出到: {output_path}")
        return str(output_path)

    def _detect_input_type(self, input_str: str) -> str:
        """
        检测输入类型

        Args:
            input_str: 输入字符串

        Returns:
            'csv_file': CSV/TSV文件路径
            'single': 单个标识符
            'multiple': 多个标识符（逗号分隔）
            'invalid': 无效输入
        """
        import os

        # 检查空输入
        if not input_str or not input_str.strip():
            return "invalid"

        input_str = input_str.strip()

        # 检查是否是文件路径
        if os.path.exists(input_str):
            return "csv_file"

        # 检查是否包含逗号（多个标识符）
        if "," in input_str:
            return "multiple"

        # 单个标识符
        return "single"

    def _auto_detect_column(self, csv_path: str) -> str | None:
        """
        自动检测CSV/TSV列名

        优先级: ID > PMCID > doi > pmid > 第一列

        Args:
            csv_path: CSV/TSV文件路径

        Returns:
            检测到的列名，如果文件为空返回None
        """
        import csv

        priority_columns = ["ID", "PMCID", "doi", "pmid"]

        try:
            delimiter = self._get_delimiter_for_path(csv_path)
            with open(csv_path, encoding="utf-8") as f:
                csv_reader = csv.reader(f, delimiter=delimiter)
                header = next(csv_reader, None)

                if header is None or not header:
                    return None

                # 大小写不敏感的列名映射
                header_map = {col.upper(): col for col in header}

                # 按优先级查找
                for priority_col in priority_columns:
                    if priority_col.upper() in header_map:
                        return header_map[priority_col.upper()]

                # 都没找到，返回第一列
                return header[0] if header else None

        except Exception as e:
            self.logger.error(f"自动检测列名失败: {e}")
            return None

    def _parse_identifier_string(self, id_str: str) -> list[str]:
        """
        解析标识符字符串

        支持：
        - 单个: "PMC123456"
        - 多个: "PMC123456,38238491,10.1038/xxx"

        Args:
            id_str: 标识符字符串

        Returns:
            标识符列表
        """
        if not id_str or not id_str.strip():
            return []

        # 按逗号分隔
        identifiers = [s.strip() for s in id_str.split(",")]

        # 过滤掉空字符串
        identifiers = [s for s in identifiers if s]

        return identifiers

    def download_from_unified_input(
        self,
        input_value: str,
        column: str | None = None,
        limit: int | None = None,
        max_workers: int = 1,
        base_delay: float | None = None,
    ) -> list[dict]:
        """
        统一的输入处理入口

        自动判断输入类型并调用相应的处理逻辑

        Args:
            input_value: 输入值（文件路径/标识符/逗号分隔列表）
            column: CSV/TSV列名（可选，None时自动检测）
            limit: 下载数量限制
            max_workers: 并发线程数
            base_delay: 基础延迟时间（秒，None时使用默认值）

        Returns:
            下载结果列表
        """
        input_type = self._detect_input_type(input_value)
        if input_type == "invalid":
            raise ValueError(f"无效的输入: {input_value}")

        if input_type == "csv_file":
            self.logger.info(f"检测到CSV/TSV文件输入: {input_value}")
            return self.download_from_identifiers(
                csv_path=input_value.strip(),
                id_column=column,
                limit=limit,
                max_workers=max_workers,
                base_delay=base_delay,
            )

        rows = (
            _InputIdentifier(value, index)
            for index, field in enumerate(input_value.split(","), start=1)
            if (value := field.strip())
        )
        return self._download_identifier_rows(rows, limit, max_workers, base_delay)

    def __enter__(self) -> "PaperFetcher":
        """支持上下文管理器"""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """退出时清理资源"""
        self.session.close()


# 便捷函数
def quick_search(
    query: str, limit: int = 20, source: str | None = None
) -> list[dict[Any, Any]]:
    """
    快速搜索文献

    Args:
        query: 搜索关键词
        limit: 结果数量
        source: 数据源

    Returns:
        文献列表
    """
    with PaperFetcher() as fetcher:
        return cast(
            list[dict[Any, Any]],
            fetcher.search_papers(query, limit, source or DEFAULT_SOURCE),
        )
