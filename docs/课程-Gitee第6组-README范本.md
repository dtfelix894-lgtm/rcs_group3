# 第 6 组：智选美妆 · Beauty 个性化推荐系统

> **使用说明**：将本文件复制到课程仓库 Fork 中的 **`groups/group-06/README.md`**（覆盖或新建）。

## 组员

| 姓名 | 学号 | 分工 |
|------|------|------|
| 熊立锦 | 2416024237 | **组长**：进度与任务协调；总体架构对齐、答辩主讲与演示串场 |
| 秦宇浩 | 2416024228 | **数据工程**：`data/process_data.py`、`scripts/db_init_and_import.py` / `migrate_enhancements.py` / `enrich_products.py`、清洗与品牌/功效属性治理、PG 11 张表与索引策略 |
| 袁子祥 | 2416024240 | **离线推荐核心**：`scripts/build_recommender.py`（字段加权 TF-IDF+128d 语义 SVD、ItemCF-IUF+Swing+64d 潜在协同、变体去重与 Stage-2 精排训练） |
| 马启航 | 2416024224 | **离线评测**：`scripts/evaluate.py`、`scripts/eval_multibehavior.py`、Leave-Last-One-Out 零泄露协议、7 算法消融、ILS/PopBias 与多行为敏感性验证 |
| 孙明亮 | 2416024233 | **后端服务**：`app/main.py` / `app/recommender.py` / `app/auth.py`（v3.0 显式+隐式双轨实时精排、行为事件流解耦、同义词游标检索、GZip/缓存与云端交易接口） |
| 张恩泽 | 2416024242 | **前端与可视化**：`frontend/` + `static/`（Vite + Vue 3 Amazon 美妆 8 视图、详情停留埋点、一键不感兴趣、ECharts 3 大看板与实时行为漏斗调权实验室） |
| 陈佳雨 | 2416024204 | **文档与质量**：`docs/` 项目报告与数据预处理代码分析统稿排版、`tests/`（`verify_results.py` / `test_api.py`）集成测试与全链路 E2E 检查 |

## 问题定义

面向 Amazon 美妆垂直场景：106,293 件商品、412,268 位用户、469,486 条极度稀疏交互（人均约 1.14 条，90%+ 用户仅 1 条行为）。需在单机内存与无服务器运行时体积约束下完成离线多路召回与精排训练，实现毫秒级个性化、负反馈抑制、多样化重排、冷启动探索与完整电商交易闭环。

## 方法概要

- **数据工程与属性治理**：三层非美妆清洗 + 10 大子分类派生 + 全量中文标题 `title_zh` + 130+ 品牌词典抽取（67.17%）与 15 维功效标签回填（80.62%）+ PostgreSQL `pg_trgm` / GIN 索引与独立隐式行为流表 `user_behaviors`（共 11 张表）。
- **第一、二梯队离线建库与精排训练**：贝叶斯加权热门 `hot_score`；字段加权 TF-IDF + 128 维 Word/Char 语义 SVD；ItemCF-IUF + Swing + 64 维潜在协同 SVD；按度数 $\alpha_i$ 自适应融合 + 同款规格变体去重，覆盖 106,293 件商品 Top-20 邻居；训练 8 维 `LogisticRegression` 精排权重（AUC `0.8599`）至 `data/ranker_weights.json`。
- **v3.0 显式 + 隐式双轨实时引擎**：隐式多行为加权（`pv=1 / fav=2 / cart=3 / buy=4` + 对数频次阻尼 + 停留时长置信 + 30 分钟实时会话 1.35× 脉冲 + 未结算加购 1.25× 加成）融合显式口碑与双通道负反馈护栏（`rating<=2.5` 与一键 `dislike` 优先覆盖正向信号），衔接 Stage-2 8 维精排、Stage-3 MMR 打散（$\lambda=0.78$）与 Stage-4 Thompson Sampling 探索。

详细公式、数据治理与实验见 **[`docs/项目实践报告.md`](docs/项目实践报告.md)**、**[`docs/第6组项目实践报告.docx`](docs/第6组项目实践报告.docx)** 与 **[`docs/数据预处理代码分析.docx`](docs/数据预处理代码分析.docx)**。

## 运行方式

```bash
pip install -r requirements.txt
# 复制 config/config.example.py 为 config/config.py 并填写 PostgreSQL；或使用 Neon 环境变量 POSTGRES_URL
python scripts/db_init_and_import.py      # 初始化建库与清洗导入
python scripts/migrate_enhancements.py    # 启用 pg_trgm 与 GIN 索引，新增品牌/标签与交易表
python scripts/enrich_products.py         # 全量回填 brand 与 15 维功效 tags
python scripts/build_recommender.py       # 生成 item_similarity 与 data/ranker_weights.json
python 推荐系统演示.py                    # 或: python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
# 浏览器打开 http://127.0.0.1:8000/
```

离线评测与验证（可选）：

```bash
python scripts/evaluate.py
python scripts/eval_multibehavior.py
python tests/verify_results.py
python tests/test_api.py
```

## 实验结果

本组离线协议为 **Leave-Last-One-Out (LLOO, Zero Data Leakage)**，全商品池检索（106,293 件，`SEED=42`，2,000 抽样用户）。下表展示 `@10` 核心消融结果（完整 `@5/@10/@20` 对比表见 `docs/项目实践报告.md` 第七章）：

| 方法 | 说明 | HR@10 | NDCG@10 | Cov@10 | ILS@10 |
|------|------|------:|--------:|-------:|-------:|
| `Random` | 随机推荐理论下界 | 0.00% | 0.00% | 17.13% | 0.0087 |
| `Popular` | 贝叶斯加权热门基线 | 0.25% | 0.09% | 0.01% | 0.0450 |
| `ItemCF` | IUF 协同过滤 | 2.85% | 2.25% | 0.86% | 0.0426 |
| `SwingSVD` | Swing + 64d 潜在协同 SVD | 2.95% | 2.28% | 5.91% | 0.0296 |
| `Hybrid_v1` | 旧版 0.6/0.4 固定融合基线 | 4.90% | 3.66% | 13.77% | 0.3399 |
| `Content` | 字段加权 TF-IDF + 128d 语义 SVD | 6.05% | 4.22% | 14.02% | 0.4038 |
| **`Hybrid`** | **新版自适应多路 + 8 维精排 + MMR** | **6.60%** | **4.62%** | **11.19%** | **0.2710** |

> 相比旧版 `Hybrid_v1`：`HR@10` 提升 **+34.7%**、`NDCG@10` 提升 **+26.2%**，`HR_High@10` 从 `2.00%` 提升至 `2.67%`（+33.5%），同时 `ILS@10` 从 `0.3399` 降至 `0.2710`（为贝叶斯热门基线 `0.25%` 的 **26.4 倍**）。

## 复现信息

- **数据**：Amazon All Beauty 清洗子集（106,293 商品 / 412,268 用户 / 469,486 交互）
- **评测随机种子**：`SEED = 42`（见 `scripts/evaluate.py`）
- **Python / Node**：Python 3.12 / 前端内置最新 Vite 构建产物 `static/`
- **数据库**：PostgreSQL 17（`pg_trgm 1.6`）或兼容 Neon PostgreSQL

## 仓库说明

本目录为 **第 6 组** 完整工程副本。不含 `config/config.py`、`.env*` 与大型 `*.csv`（见 `.gitignore`）。
