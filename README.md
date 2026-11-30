# PDFGet-refine - 智能文献搜索与批量下载工具

![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue) [![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](docs/LICENSE.md)

> 注意：本仓库为 [gqy20/pdfget](https://github.com/gqy20/pdfget) 的 fork，基于上游 commit `e0f5da8a493ed88dad50b477f407214e3ca3d4f9`（记录时间：2026-04-01T16:17:46+08:00）。
> 原始作者：gqy；维护者/贡献者：jqming123。


PDFGet-refine 是一个面向科研场景的命令行工具，支持 PubMed、Europe PMC 和 arXiv 的检索、统计与批量下载。

## 当前能力

- 支持 `-s` 按关键词搜索，或 `-m` 直接输入 CSV / TSV / 单个标识符 / 逗号分隔列表
- 支持混合标识符下载：PMCID、PMID、DOI、arXiv ID
- 支持数据源切换：`pubmed`、`europe_pmc`、`arxiv`、`both`、`all`
- 支持统计模式、下载模式，以及 `console` / `json` / `markdown` 输出
- 支持并发下载和本地缓存，适合批量处理

## 安装

### 环境要求

- Python 3.12 或更高版本

### 从源码安装

```bash
git clone https://github.com/jqming123/pdfget-refine.git
cd pdfget-refine
pip install -e .

# 开发环境（推荐）
uv sync --dev
```

> 说明：当前仓库暂未发布到 PyPI，因此这里不提供 `pip install pdfget-refine` 或 `uv add pdfget-refine` 的安装方式。

### CLI 命名说明

当前分发包名已改为 `pdfget-refine`，但为了兼容上游使用习惯，控制台命令仍暂时保留为 `pdfget`。后续如果需要统一命名，可以在不影响现有脚本的前提下再评估是否迁移为 `pdfget-refine`，迁移前会先在文档和发布说明中明确提示。

## 快速开始

### PMC OA 下载

按 PMCID 下载时，默认先尝试 [PMC Cloud Service 的公开 S3 桶](https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/)（无需 AWS 账号），失败后回退到 Europe PMC。NCBI 已[停用旧 PMC OA Web Service](https://pmc.ncbi.nlm.nih.gov/tools/oa-service/)，不再尝试该接口。

```bash
pdfget -m PMC10079098 -d                # 自动：S3 → Europe PMC
pdfget -m PMC10079098 -d -aws           # 只走 S3；失败不回退
pdfget -m PMC10079098 -d --europe-pmc   # 只走 Europe PMC；失败不回退
```

`-aws` 和 `--europe-pmc` 不能同时使用，且只控制 PMCID 的 PDF 下载，不改变 `-S` 的检索来源或 arXiv 下载。旧脚本如果需要自动回退，请移除 `-aws`。S3 下载先校验临时文件，再替换目标 PDF；下载中断或校验失败时会保留已有文件。

### 搜索和统计

```bash
# 搜索并显示 PMCID 统计
pdfget -s "cancer immunotherapy" -l 100

# 统计 PubMed 中收录于 PMC 的文献
pdfget -s "machine learning AND pubmed pmc[sb]" -l 50

# 搜索 arXiv
pdfget -s "vision transformer" -S arxiv -l 20

# 联合搜索三个数据源，并输出 PMCID 统计
pdfget -s "large language model" -S all -l 30
```

`both` 查询 PubMed 和 Europe PMC；`all` 再加上 arXiv。联合搜索按 PMID 去重，保留其他来源补齐的 PMCID 和摘要，合并后最多处理 `-l` 条。缓存覆盖不足时会重新搜索。统计里的 `unchecked` 表示未能确认 PMCID 状态的文献，不计入比例分母。

### 下载

```bash
# 下载搜索结果
pdfget -s "cancer AND pubmed pmc[sb]" -l 20 -d

# 下载 arXiv 论文
pdfget -s "diffusion model" -S arxiv -l 10 -d

# 直接下载单个标识符
pdfget -m "PMC5764346" -d
pdfget -m "10.1186/s12916-020-01690-4" -d
pdfget -m "2301.12345" -d
pdfget -m "hep-th/9901001v1" -d        # 旧式 arXiv ID，保存为 hep-th_9901001v1.pdf

# 批量下载混合标识符
pdfget -m "PMC123456,38238491,10.1038/xxxx,2301.12345" -d -t 5
```

DOI 回退查询必须核对 DOI，不会仅凭标题认定是同一篇。下载遇到 HTTP 429 等临时错误会退避重试。

### CSV / TSV 批量输入

```bash
# 自动识别列名
pdfget -m identifiers.csv -d

# TSV 文件同样支持
pdfget -m identifiers.tsv -d

# 指定 CSV / TSV 列名
pdfget -m data.csv -c PMCID -d
```

`-l` 在转换前按原顺序选取前 N 个非空标识符，保留重复项和逐条失败结果。用 `-c` 指定的列不存在时会报错，不会改读第一列。

## 常用参数

- `-s QUERY` 搜索文献
- `-m INPUT` CSV / TSV 文件、单个标识符或逗号分隔列表
- `-c COLUMN` CSV / TSV 列名，默认自动检测 `ID`、`PMCID`、`doi`、`pmid`、第一列
- `-d` 下载搜索结果的 PDF；不加时，`-s` 默认输出 PMCID 统计（`-S arxiv` 输出搜索结果）。`-m` 不需要 `-d`
- `-l NUM` 处理数量，默认 200
- `-t NUM` 并发线程数，默认 3
- `--delay SEC` 下载基础延迟，默认 1.0 秒，适用于搜索下载和直接输入
- `-o DIR` 输出目录，默认 `pdfs`
- `-v` 详细输出
- `-S SOURCE` 数据源，支持 `pubmed`、`europe_pmc`、`arxiv`、`both`、`all`
- `-aws` PMCID PDF 只从 S3 下载，不回退
- `--europe-pmc` PMCID PDF 只从 Europe PMC 下载，不回退
- `--format FORMAT` 输出格式，支持 `console`、`json`、`markdown`
- `-e EMAIL` NCBI API 邮箱
- `-k KEY` NCBI API 密钥

缓存目录默认 `~/.cache/pdfget`，可通过 `PDFGET_CACHE_DIR` 环境变量覆盖。

## 结构化输出

当使用 `--format json` 时，标准输出可直接解析：

- arXiv 搜索结果使用 `paper_record.v1`；其他不带 `-d` 的搜索输出 `statistics` 统计对象。
- 下载结果使用 `download_result.v1`，同时写入输出目录的 `download_results.json`。批量输入结果保留原标识符和位置，CSV / TSV 还保留原文件行号。
- 即使没有任何下载成功，也会写出结果报告，再以状态码 `1` 退出。部分成功仍返回 `0`，可检查报告中的逐条结果。

示例：

```bash
pdfget -s "vision transformer" -S arxiv --format json > search.json
pdfget -s "vision transformer" -S arxiv -d --format json > download.json
```

## 适用场景

- 需要从 PubMed / Europe PMC 检索开放获取文献
- 已知 PMCID、PMID、DOI 或 arXiv ID，想批量下载 PDF
- 需要对搜索结果做自动化处理、统计或二次集成

## 文档

- [用户详细文档](docs/USER_GUIDE.md)
- [Schema Guide](docs/SCHEMA.md)
- [许可证](docs/LICENSE.md)

## 相关链接

- [更新日志](docs/CHANGELOG.md)
