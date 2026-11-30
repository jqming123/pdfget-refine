# PDFGet-refine

用命令行检索 PubMed、Europe PMC 和 arXiv，统计收录在 PubMed Central（PMC）的文献，或批量下载可获取的论文 PDF。

![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue) [![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](docs/LICENSE.md)

## 安装

需要 Python 3.12 或更高版本。安装完成后，运行 `pdfget --help` 查看选项。

```bash
git clone https://github.com/jqming123/pdfget-refine.git
cd pdfget-refine
python -m pip install .
pdfget --help
```

## 快速开始

| 如果你想… | 可以这样做 |
| --- | --- |
| 查看某个主题下有多少篇文献收录在 PMC | `pdfget -s "cancer immunotherapy" -l 100` |
| 搜索并下载某个主题的论文 | `pdfget -s "cancer immunotherapy" -l 20 -d` |
| 只检索 arXiv | `pdfget -s "vision transformer" -S arxiv -l 20` |
| 下载已知文献 | `pdfget -m PMC10079098` |
| 从表格批量下载 | `pdfget -m identifiers.csv -c ID -l 50 -t 3` |

PDF 和下载报告默认保存在 `pdfs/`，用 `-o DIR` 更改输出目录。

## 选择搜索来源

- 默认用 PubMed。用 `-S europe_pmc` 或 `-S arxiv` 单独检索 Europe PMC 或 arXiv。
- `-S both` 查询 PubMed 和 Europe PMC；`-S all` 再加上 arXiv。联合搜索按 PMID 去重，并合并缺失的 PMCID 和摘要。合并后最多处理 `-l` 条；缓存覆盖不足时会重新检索。
- `-s` 不加 `-d` 时输出 PMCID 统计，只有 `-S arxiv` 直接列出搜索结果。统计中的 `unchecked` 表示未能确认 PMCID 状态，不计入比例分母。已有 PMCID 也不保证 PDF 一定可以下载。

## 按标识符下载

`-m` 支持 PMCID、PMID、DOI 和 arXiv ID，可以混用，也可以传入 CSV 或 TSV。不需要加 `-d`。

```bash
pdfget -m "PMC123456,38238491,10.1186/s12916-020-01690-4,2301.12345"
pdfget -m "hep-th/9901001v1"  # 旧式 arXiv ID，文件名为 hep-th_9901001v1.pdf
pdfget -m identifiers.tsv -c DOI -l 50 -t 3 -o papers
```

表格首行应为列名。不指定 `-c` 时，程序按 `ID`、`PMCID`、`DOI`、`PMID` 的顺序找列，均未找到则读第一列。显式指定的列不存在时会报错。程序在转换前按原顺序选取前 `-l` 个非空标识符，保留重复项和逐条失败记录。

### 只用一个 PMC 下载来源

按 PMCID 下载时，默认先从 PMC Cloud Service 的公开 S3 桶取 PDF（无需 AWS 账号），失败后回退到 Europe PMC，不再调用已停用的 PMC OA Web Service。S3 下载只有校验通过才替换文件；中断或校验失败时会保留已有 PDF。

```bash
pdfget -m PMC10079098 -aws           # 只用 S3，不回退
pdfget -m PMC10079098 --europe-pmc  # 只用 Europe PMC，不回退
```

两个选项互斥，只影响按 PMCID 下载 PDF，不改变搜索来源。**从 1.0.0 升级：** 如果旧脚本加了 `-aws`，但仍希望 S3 失败后自动回退，请移除该选项。

## 在脚本里读取结果

```bash
pdfget -s "vision transformer" -S arxiv --format json > search.json
pdfget -m identifiers.csv --format json > download.json
```

下载模式会把 `download_result.v1` 写入输出目录的 `download_results.json`；加 `--format json` 时，标准输出也是同一份 JSON。表格输入保留原始标识符、输入位置和文件行号。没有任何下载成功时，程序仍写出报告，再以状态码 `1` 退出；部分成功则返回 `0`，请检查报告中的逐条结果。

常用设置：`-l` 默认 200，`-t` 默认 3，`--delay` 默认基础延迟 1 秒。`-e` 和 `-k` 分别设置 NCBI 邮箱和 API 密钥。缓存默认在 `~/.cache/pdfget`，可用 `PDFGET_CACHE_DIR` 更改。

## 更多信息

- [用户指南](docs/USER_GUIDE.md)
- [JSON 字段说明](docs/SCHEMA.md)
- [更新日志](docs/CHANGELOG.md)
- [MIT 许可证](docs/LICENSE.md)

本项目派生自 [gqy20/pdfget](https://github.com/gqy20/pdfget)；原作者 gqy，维护者 jqming123。
