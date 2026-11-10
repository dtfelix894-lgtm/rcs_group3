# 第 6 组：智选电商 · 个性化推荐系统

> **使用说明**：将本文件复制到课程仓库 Fork 中的 **`groups/group-06/README.md`**（覆盖或新建）。

## 组员

| 姓名 | 学号 | 分工 |
|------|------|------|
| 熊立锦 | 2416024237 | **组长**：进度与任务协调；总体架构对齐、答辩主讲与演示串场 |
| 秦宇浩 | 2416024228 | **数据工程**：`scripts/db_init_and_import.py`、CSV 清洗规则、批量入库与外键/索引策略 |
| 袁子祥 | 2416024240 | **离线推荐核心**：`scripts/build_recommender.py`（贝叶斯热门、TF-IDF、Item-CF、分块混合、`item_similarity` 预计算） |
| 马启航 | 2416024224 | **离线评测**：`scripts/evaluate.py`、Leave-Last-One-Out 协议、消融基线与 `eval_results` 产出 |
| 孙明亮 | 2416024233 | **后端服务**：`app/main.py`（REST API、推荐/搜索逻辑、连接池）、Neon/Vercel 等与数据库联通相关配置排查 |
| 张恩泽 | 2416024242 | **前端与可视化**：`static/index.html`（Vue 交互、数据与评测看板、演示界面与体验优化） |
| 陈佳雨 | 2416024204 | **文档与质量**：`docs/项目实践报告.md` 统稿与排版、`tests/` 接口自测、需求对齐与提交检查 |

## 问题定义

面向 Amazon 美妆垂直场景：十万级商品、四十万级用户、极度稀疏交互（人均约 1.14 条）。需在单机内存约束下完成离线预计算与在线毫秒级个性化推荐，并处理冷启动。

## 方法概要

- **热门与冷启动**：贝叶斯加权评分（IMDB 式）写入 `hot_score`
- **相似度**：亚线性 TF-IDF 内容相似 + 隐式正反馈 Item-CF（收缩与最小共现），离线混合 `0.6·CF + 0.4·Content`，每件商品 Top-20 存入 `item_similarity`
- **在线推荐**：最近正向行为 + 时间衰减 γ=0.95、可解释 reason；多级热门兜底

详细公式、数据清洗与实验见 **`docs/项目实践报告.md`**。

## 运行方式

```bash
pip install -r requirements.txt
# 复制 config/config.example.py 为 config/config.py 并填写 PostgreSQL；或使用 Neon 等云数据库环境变量
python scripts/db_init_and_import.py    # 需准备 data/clean_products.csv、clean_ratings.csv
python scripts/build_recommender.py
python 推荐系统演示.py    # 或: uvicorn app.main:app --host 127.0.0.1 --port 8000
# 浏览器打开 http://127.0.0.1:8000/
```

离线评测（可选）：

```bash
python scripts/evaluate.py
```

## 实验结果

本组离线协议为 **Leave-Last-One-Out**，报告 **HitRate@K / NDCG@K** 等（与课程默认 Precision@10 命名不同；在 HR@K = Recall@K 下，Precision@K = HR@K / K）。**完整数据与消融对比表见 `docs/项目实践报告.md` 第七章**。

| 方法 | 说明 |
|------|------|
| 基线 Popular | 贝叶斯热门 |
| 改进 1 | Content / ItemCF 单通道 |
| 改进 2 | Hybrid + 在线时间衰减 |

## 复现信息

- **数据**：Amazon All Beauty 清洗子集（脚本见 `scripts/db_init_and_import.py`；大 CSV 未纳入本仓库时需自备）
- **评测随机种子**：`SEED = 42`（见 `scripts/evaluate.py`）
- **Python**：建议 3.12
- **数据库**：PostgreSQL 17（或兼容的 Neon）

## 仓库说明

本目录为 **第 6 组** 完整工程副本。不含 `config/config.py` 与大型 `*.csv`（见 `.gitignore`）。
