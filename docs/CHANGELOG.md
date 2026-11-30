# 更新日志

本文档记录了PDFGet-refine项目的所有重要更改。

格式基于 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.0.0/)，
并且本项目遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [Unreleased]

## [1.1.0] - 2026-11-30

### 变更
- 按 PMCID 下载时，默认先用 PMC Cloud Service（S3），失败后回退到 Europe PMC，不再调用已停用的 PMC OA Web Service。
- `-aws` 现在只用 S3；新增 `--europe-pmc` 只用 Europe PMC。两者都不回退。如果旧脚本需要自动回退，请移除 `-aws`。
- 更新 README，按安装、检索、下载和脚本集成组织说明。

### 修复
- S3 下载校验成功后才替换 PDF，下载中断或文件不完整时保留已有文件。DOI 回退必须匹配原始 DOI，避免把同名论文误当作目标。
- 没有下载成功时仍写出 JSON 报告，再返回退出码 1；PMCID 状态未确认的文献单列，不计入比例分母。
- CSV、TSV 和逗号分隔输入按原顺序应用 `-l`，保留原始位置、重复项和逐条失败信息。显式指定的列不存在时直接报错。
- 缓存遵守 `-l`；联合搜索按 PMID 去重时保留 PMCID 和摘要，不带 `-d` 时也按所选来源统计。
- 支持搜索和下载带分类前缀的旧式 arXiv ID。直接下载遵守 `--delay`，搜索与下载流程正确传递 NCBI 的 `-e` 和 `-k`；HTTP 429 等临时下载错误会退避重试。

## [1.0.0] - 2026-06-02

### Fork
- 本版本标记为 `pdfget-refine` 的首次独立发布（由 fork 转为独立发行线）。
- 本仓库基于上游 commit `e0f5da8a493ed88dad50b477f407214e3ca3d4f9`（上游 ref: `upstream/main`，记录时间：2026-04-01T16:17:46+08:00）。
- 原始作者：gqy；维护者：jqming123。


### Added
- 新增 PMC OA 下载后清理流程，下载完成后会移除中间 tar.gz、解压残留目录和冗余 PDF，保持输出目录整洁。
- 新增 TSV 输入文件支持，`-m` 现在可直接读取 CSV / TSV 文件，并按文件扩展名自动选择分隔符。
 - 新增 AWS S3 访问器：`PMCOAAWSService`（src/pdfget/pmc_oa_aws.py），通过公开 S3 桶 `pmc-oa-opendata` 下载 PMC OA PDF；新增单元测试 `tests/test_pmc_oa_aws.py`。
 - 新增 CLI 选项 `-aws`，启用通过 AWS S3 访问 PMC OA 的优先下载路径（匿名访问，无需 AWS 账户）。

### Changed
- 调整 PMC OA 压缩包提取逻辑，改为按 nxml 文件同名规则精确定位 PDF，并直接写入最终目标路径。
- 下载器在处理 PMC OA 结果时会优先使用精确匹配到的 PDF 文件，而不是遍历目录中第一个可见文件。
 - `PDFDownloader` 支持 `use_aws` 参数，`PaperFetcher` 和 `UnifiedDownloadManager` 已传递该设置以在并发下载中启用 S3 路径。
 - CLI 帮助与 README、用户指南已更新，包含 `-aws` 用法示例与临时迁移说明。
- 缓存路径调整为 XDG 规范目录 `~/.cache/pdfget`，新增 `PDFGET_CACHE_DIR` 覆盖入口，并将默认输出目录改为相对路径 `pdfs/`（参考原项目作者对缓存路径的调整方向）。

### Fixed
- 修复 PMC OA 解压后 PDF 命名与定位不稳定的问题，避免把错误文件当作最终结果。
- 修复集成测试对 PMC OA 真实网络回退和清理流程的假设，使测试更贴近实际执行行为。
- 补充下载器清理中间产物的单元测试，覆盖 tar.gz 删除、解压目录清理和冗余 PDF 清理。
 - 对 PMC OA 路径的临时兼容处理：在 `pmc_oa_service` 中，如果检测到 `/pub/pmc/` 路径但未包含 `deprecated/`，会在路径中插入 `deprecated/`，以兼容 NCBI 于 2026-04-13 的分发调整（遗留目录将在 2026 年 8 月移除）。

## [0.1.5] - 2026-04-01

### Added
- 新增 arXiv 搜索、直接下载和统一输入支持，CLI 现在可通过 `-S arxiv` 与 `-m "<arxiv_id>"` 处理 arXiv 论文。
- 新增 `-S all` 联合搜索模式，可同时覆盖 PubMed、Europe PMC 和 arXiv。
- 新增标准化论文记录 schema，以及 schema-first 的搜索/下载 JSON 输出。
- 新增 arXiv CLI、schema 输出与重复标识符顺序保持的回归测试。

### Changed
- 搜索与下载流程拆分为人类可读视图和结构化 payload，CLI 在 `--format json` 下更适合自动化消费。
- 文档补充 schema 输出说明、arXiv 用法与统一输出示例。

### Fixed
- 修复并发下载中重复 `PMCID` / `DOI` / `arXiv ID` 输入时结果回填串位的问题。
- 修复 `--format json` 在下载流程中输出多个 JSON 片段的问题；现在 `stdout` 只输出最终 payload。
- 修复日志污染 JSON 输出的问题，控制台日志默认写入 `stderr`。
- 修复 arXiv 相关测试、标识符分类断言和类型检查不一致的问题。

## [0.1.4] - 2025-12-24

### 🎉 新增功能
- **可配置下载延迟**：新增 `--delay` 参数支持自定义下载间隔（默认 0.5 秒）
  - 用于遵守 API 速率限制
  - 适用于批量下载场景

### 🐛 Bug 修复
- **输出目录参数**：修复 `-o/--output` 参数不生效的问题
- **文件命名优化**：移除 PDF 文件名中冗余的 "unknown" 后缀
- **CI 性能测试**：修复因 NCBI API 速率限制导致的测试失败
- **备用源返回值**：修复备用下载源的返回值处理

### 🔧 重构优化
- **配置系统统一**：移除 `TimeoutConfig` 和 `NetworkConfig` 类
  - 使用简单字典配置替代对象配置
  - 简化配置管理逻辑
- **移除冗余封装**：删除 `PaperFetcher` 中的重复封装方法
  - 移除 `_normalize_pmcid()` 和 `_detect_id_type()`
  - 直接使用 `IdentifierUtils` 工具类

### 📚 文档改进
- **文档结构重构**：将 README.md 和用户指南拆分为独立文件
  - `README.md` - 项目简介和快速开始
  - `docs/USER_GUIDE.md` - 详细使用文档
- **徽章更新**：添加 PyPI 下载徽章
- **参数说明完善**：添加 `--delay` 参数文档

### 🧪 测试更新
- **移除废弃测试**：删除已移除类的测试代码
- **类型注解完善**：添加 `ConfigDict` 类型注解以通过 mypy 检查

### 🛠️ 项目配置
- **更新 .gitignore**：优化忽略规则
- **依赖优化**：移除冗余依赖，减小包体积和安装时间
  - 移除 `pandas`（使用标准库 csv 模块替代）
  - 移除 `pandas-stubs`（不再需要类型存根）
  - 移除 `pytest-mock`（使用标准库 unittest.mock）
  - **安装大小减少约 12MB，安装时间减少约 80%**

---

## [0.1.3] - 2025-12-22

### 🎉 新增功能
- **DOI支持**：完整的DOI到PMCID转换和下载功能
  - 集成 Europe PMC API 作为主要数据源（转换成功率约60-80%）
  - 支持 CrossRef API 作为备选方案
  - 实现批量DOI转换优化，处理速度约100个DOI/30-60秒
  - 智能缓存机制，避免重复查询

- **混合标识符支持**：完整的PMCID/PMID/DOI混合标识符处理
  - 支持单个DOI下载：`pdfget -m "10.1186/s12916-020-01690-4"`
  - 支持混合标识符：`pdfget -m "DOI1,PMID1,PMCID1"`
  - 支持CSV文件包含DOI列，自动识别和转换

### 🔧 技术改进
- **新增DOIConverter模块**：专门的DOI转换器
  - 支持单个和批量DOI转换
  - 速率限制和重试机制
  - 内存缓存优化
  - 完整的错误处理和日志记录

- **增强测试覆盖**：
  - 15个DOI转换器单元测试
  - 10个系统集成测试
  - 覆盖正常流程、错误处理、缓存、速率限制等场景

### 📚 文档更新
- 更新README.md，将DOI支持从"开发中"更新为"已实现"
- 添加完整的使用示例和说明
- 更新功能实现状态表

### 🛠️ 代码质量
- 解决所有代码质量警告（ruff/mypy）
- 完善类型注解和错误处理
- 优化测试代码结构
- 修复GitHub Actions CI失败问题，所有233个测试通过

### ⚡ 性能优化
- DOI转换支持批量处理
- 智能缓存减少重复API请求
- 优化的网络请求和重试机制

### 🔄 迁移指南

**旧版本用法 → 新版本用法**：
```bash
# 单个DOI下载
旧: pdfget --doi 10.1038/s41586-024-07146-0
新: pdfget -m "10.1038/s41586-024-07146-0"

# 批量文件输入
旧: pdfget -i data.csv -p ID
新: pdfget -m data.csv -c ID

# 使用-p参数（已移除）
旧: pdfget -m data.csv -p ID
新: pdfget -m data.csv -c ID

# 多个标识符
新: pdfget -m "PMC123,456,10.1038/xxx"
```

## [0.1.2] - 2025-12-10

### 🚀 新增功能

- **摘要自动补充**：新增从 XML 文件自动补充缺失摘要的功能（仅 Europe PMC 数据源）
  - 智能检测无摘要的记录
  - 自动获取完整 XML 内容并解析摘要
  - 将 Europe PMC 摘要覆盖率从 87% 提升到 97%
  - 添加摘要来源标识（api/xml/none）

### 🔧 优化改进
- **数据源优化**：修复了 Europe PMC 搜索只返回 100 条记录的问题，支持分页获取更多记录
- **字段映射修复**：修正了 Europe PMC 的字段名称错误（`inPmc` → `inPMC`）
- **性能提升**：优化了 PMCID 批量获取逻辑，支持并发处理

### 🐛 Bug 修复
- **分页问题**：解决了 Europe PMC 总是返回最多 100 条记录的 bug
- **字段错误**：修复了 `require_pmcid` 参数导致的查询失败问题
- **缓存集成**：确保补充的摘要能够正确缓存和复用

### 📝 文档更新
- 更新 README.md，添加摘要自动补充功能的说明
- 整理了临时文件，优化了项目结构
- 更新了数据源对比表格，包含摘要覆盖率信息

## [0.1.1] - 2025-12-09

### 🐛 Bug 修复
- 修复了默认数据源从 `europe_pmc` 到 `pubmed` 的测试不匹配问题
- 修复了代码格式化问题，确保 CI 通过

### 🔧 优化改进
- **默认数据源调整**：将默认数据源从 Europe PMC 改为 PubMed
- **简化配置**：移除了部分冗余的配置参数（如 MAX_CONCURRENT、MAX_FILE_SIZE 等）
- **命令行优化**：简化了 `-l` 参数的行为，统一了搜索和统计逻辑
- **更新依赖**：更新了开发依赖版本（Black 25.0.0、Ruff 0.14.0）

### 📝 文档更新
- 更新 README.md，移除了性能优势和项目架构部分
- 更新了命令行参数说明，添加了 `--format` 参数
- 更新了主要特性描述，更贴近用户实际需求
- 添加了统计模式和下载模式的详细说明

## [0.1.0] - 2025-12-09

### 🎉 首次发布

#### ✨ 新增功能
- **多数据源搜索**：支持PubMed、Europe PMC双数据源
- **高性能PMCID获取**：使用ESummary API，批量处理提升10-30倍性能
- **多源PDF下载**：支持多个下载源，智能重试机制
- **PMCID统计功能**：快速统计开放获取文献数量
- **高级检索语法**：支持布尔运算符、字段检索、短语检索
- **模块化架构**：清晰的代码结构，易于维护和扩展

#### 🔧 核心特性
- **批量PMCID处理**：每批最多100个PMIDs，遵守API速率限制
- **智能缓存系统**：避免重复下载和API请求
- **统一日志管理**：彩色输出，支持多级别日志
- **线程安全设计**：并发环境下的数据一致性

#### 📊 性能表现

**PMCID获取性能对比**：
| 处理方式 | 100个PMIDs | 500个PMIDs | 1000个PMIDs |
|---------|-----------|------------|-------------|
| 单个获取 | ~500秒     | ~2500秒    | ~5000秒     |
| 批量获取 | ~45秒      | ~225秒     | ~450秒      |
| **性能提升** | **11x**   | **11x**    | **11x**     |

**多数据源对比**：
| 数据源 | 覆盖范围 | 摘要完整性 | 更新频率 | 特点 |
|--------|---------|-----------|---------|------|
| PubMed | 全球最大 | 需额外获取 | 实时 | 权威、全面 |
| Europe PMC | 开放获取 | 完整 | 准实时 | 包含全文链接 |

#### 🛠️ 技术实现
- **Python 3.12+**：现代Python特性和类型注解
- **模块化架构**：功能拆分为独立模块（searcher, pmcid, downloader, fetcher）
- **批量API优化**：使用NCBI ESummary API替代EFetch
- **速率限制处理**：遵守各API的请求频率限制
- **自动化代码质量**：pre-commit hooks（black, ruff, mypy）
- **依赖管理**：使用uv作为推荐的包管理器

#### 📦 包结构
```
pdfget/
├── src/pdfget/
│   ├── __init__.py          # 包初始化和导出
│   ├── __main__.py          # 命令行入口
│   ├── main.py              # 主程序逻辑
│   ├── fetcher.py           # 主入口模块（整合各功能）
│   ├── searcher.py          # 文献搜索模块
│   ├── pmcid.py             # PMCID批量获取模块
│   ├── downloader.py        # PDF下载模块
│   ├── manager.py           # 下载管理器
│   ├── counter.py           # PMCID统计器
│   ├── formatter.py         # 结果格式化器
│   ├── logger.py            # 统一日志管理
│   └── config.py            # 配置常量
├── tests/                   # 测试文件
│   ├── test_searcher.py     # 搜索模块测试
│   ├── test_pmcid_module.py # PMCID模块测试
│   ├── test_downloader.py   # 下载模块测试
│   └── README.md            # 测试说明
├── data/                    # 数据目录
│   ├── pdfs/               # 下载的PDF
│   └── cache/              # 缓存文件
├── examples/                # 示例数据和结果
├── README.md               # 项目文档
├── CHANGELOG.md            # 更新日志
├── pyproject.toml          # 项目配置
├── pytest.ini             # 测试配置
└── .pre-commit-config.yaml # 预提交钩子配置
```

#### 🧪 测试覆盖
- **46个测试用例**：模块化测试，100%通过率
  - searcher.py: 16个测试用例
  - pmcid.py: 14个测试用例（含批量处理测试）
  - downloader.py: 16个测试用例
- **Mock测试**：避免实际网络请求，测试覆盖率90%+
- **集成测试**：验证模块间协作

#### 📖 使用示例
```bash
# 搜索文献
pdfget -s "machine learning" -l 20

# 获取PMCID
pdfget -s "cancer immunotherapy" --pmcid

# 统计PMCID数量
pdfget -s "deep learning" --count

# 下载PDF（需要PMCID）
pdfget -s "quantum computing" -l 50 -d

# 指定数据源
pdfget -s "cancer" -S europe_pmc -l 30
```

#### 🔍 高级检索语法
```bash
# 布尔运算符
pdfget -s "cancer AND immunotherapy NOT review" -l 30

# 字段检索
pdfget -s 'title:"deep learning" AND author:hinton' -l 20

# 期刊和年份
pdfget -s 'journal:Nature AND year:2023' -l 25
```

#### 🏗️ 开发工具集成
- **black**：代码格式化工具
- **ruff**：快速的Python linter和格式化器
- **mypy**：静态类型检查
- **pytest**：单元测试框架
- **pytest-cov**：测试覆盖率
- **pytest-mock**：Mock测试支持
- **uv**：现代Python包管理器（推荐）
- **pre-commit**：Git预提交钩子

#### 📄 许可证
- MIT License - 允许自由使用和修改

---

## 版本说明

- **主版本**：不兼容的API修改
- **次版本**：向下兼容的功能性新增
- **修订版本**：向下兼容的问题修正

## 贡献指南

欢迎提交Issue和Pull Request来改进这个工具！

### 开发环境设置

```bash
# 克隆仓库
git clone https://github.com/gqy20/pdfget.git
cd pdfget

# 安装开发依赖（推荐使用uv）
uv sync --dev

# 安装预提交钩子
pre-commit install

# 运行测试
uv run pytest
```

## 联系方式

如有问题或建议，请通过以下方式联系：
- 提交GitHub Issue
- 发送邮件至 gqy (qingyu_ge@foxmail.com)
