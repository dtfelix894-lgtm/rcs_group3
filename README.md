# 智选美妆 · Beauty 个性化推荐系统 (PostgreSQL + FastAPI + Vue 3 + ECharts)

基于 PostgreSQL 17（`pg_trgm` + GIN 索引）、Scikit-Learn / SciPy 稀疏矩阵与 SVD 多路离线预计算、FastAPI 四阶段在线精排引擎以及 Vite 6 + Vue 3 + Tailwind CSS + ECharts 响应式前端构建的 Amazon 风格美妆垂直电商个性化推荐系统。

---

## 目录结构

```text
rcs_group3/
├── app/                            # 【阶段三】在线推荐与全栈业务后端 (FastAPI)
│   ├── __init__.py
│   ├── auth.py                     # PBKDF2-SHA256 密码哈希、无状态签名令牌、账号管理与限流
│   ├── recommender.py              # 在线四阶段精排引擎（负反馈抑制/长短期衰减/Stage-2精排/MMR/Thompson Sampling）
│   └── main.py                     # RESTful API（GZip/TTL缓存、同义词游标检索、云端购物车/地址/订单、看板聚合）
├── config/                         # 【配置中心】数据库与路径统一配置
│   ├── __init__.py                 # 导出配置项，支持 `import config`
│   ├── config.example.py           # 配置文件模板（纳入 Git 版本控制）
│   └── config.py                   # 本地真实配置（已被 .gitignore 忽略）
├── data/                           # 【数据集与模型产物目录】
│   ├── raw/                        # 原始 Amazon All_Beauty .jsonl.gz 压缩包
│   ├── cleaned/                    # 清洗后的美妆电商 CSV 数据集
│   │   ├── clean_products.csv      # 商品主数据（106,293 条有效美妆商品，含中英文标题 title / title_zh）
│   │   └── clean_ratings.csv       # 用户评分交互数据（469,486 条记录）
│   ├── eval_results.json           # LLOO 零泄露离线消融评测缓存（含 11 组超参网格搜索与 ILS/PopBias）
│   ├── ranker_weights.json         # Stage-2 精排 LogisticRegression 8 维特征权重与超参数配置
│   └── process_data.py             # 原始 .jsonl.gz 流式解压与初筛脚本
├── docs/                           # 【项目文档目录】
│   ├── 项目实践报告.md             # 完整项目实践报告（架构、算法数学原理、16 项工程升级与消融实验）
│   ├── 数据处理与数据库交互全流程说明.md # 数据转换、10 张表 DDL、属性回填与后端 SQL 全链路详解
│   ├── 系统演示手册.md             # 8 大视图交互指南、接口映射与 10 分钟答辩演示路线
│   ├── 系统知识点剖析.md             # 一问一答式核心算法与全栈工程知识点速查
│   ├── 课程-Gitee第6组-README范本.md # 课程提交专用 README 范本
│   ├── 课程-Gitee第6组-提交步骤.md  # Gitee 课程仓库提交步骤
│   └── Gitee小组6提交指南.md       # Gitee 课程规范自检指南
├── frontend/                       # 【阶段四源码】Vite 6 + Vue 3 + Tailwind CSS + ECharts 前端工程
│   ├── src/
│   │   ├── api/client.js           # 统一请求封装、Token 自动注入与全量新增 API 对接
│   │   ├── stores/appStore.js      # 全局响应式状态、云端购物车/地址同步、最近浏览足迹、预加载缓存、4层弹窗栈
│   │   ├── components/             # Header(联想/历史)/CompareDrawer/LabDashboardModal(ECharts)/LocationModal 等
│   │   └── views/                  # 8 大视图（首页/检索/详情/购物车/心愿单/登录注册/我的订单/个人中心）
│   ├── package.json
│   └── vite.config.js              # 打包输出至 ../static/（base: '/static/'）
├── scripts/                        # 【阶段一 & 阶段二】离线数据治理与推荐算法预计算脚本
│   ├── __init__.py
│   ├── db_init_and_import.py       # 自动建库建表、三层美妆清洗、派生子分类、execute_values 高速导入
│   ├── migrate_auth.py             # 增量创建 user_accounts 认证表
│   ├── migrate_enhancements.py     # 启用 pg_trgm/GIN/局部报价索引，扩展 brand/tags/image_ok 与 4 张交易闭环表
│   ├── translate_titles.py         # 美妆领域词典+语法规则全量生成中文标题 title_zh
│   ├── enrich_products.py          # 60+ 品牌正则与 15 维功效标签全库高速回填
│   ├── check_images.py             # 并发 HTTP 图片可达性抽样检测与 image_ok 更新
│   ├── build_recommender.py        # 字段加权 TF-IDF+128d语义SVD + ItemCF-IUF+Swing+64d潜在SVD + 变体去重 + 精排训练
│   └── evaluate.py                 # Leave-Last-One-Out 零泄露评测、7 算法消融、ILS/PopBias 与网格搜索
├── static/                         # 【阶段四产物】Vite 构建输出目录（由 FastAPI 直接托管）
│   ├── index.html
│   └── assets/
├── tests/                          # 【验证与测试】全库指标验证与 API 端到端集成测试
│   ├── __init__.py
│   ├── verify_results.py           # 检查 10 张表数据量、pg_trgm、品牌/标签覆盖率、ranker_weights 与 K=10 指标
│   └── test_api.py                 # 验证全套推荐/检索/认证/购物车/地址簿/订单 API 与 GZip 缓存
├── .gitignore                      # Git 忽略规则（忽略本地密码配置与大体积 CSV）
├── requirements.txt                # Python 依赖包清单（保持轻量无重型深度学习依赖）
├── vercel.json                     # Vercel Serverless 部署配置
├── README.md                       # 项目架构与使用说明文档
├── 推荐系统演示.bat                # Windows 双击一键启动脚本
└── 推荐系统演示.py                 # Python 一键启动脚本（自动清端口、启服务、开浏览器）
```

---

## 快速开始

### 1. 安装依赖
```bash
pip install -r requirements.txt
```

如需修改并重新构建前端界面（仓库已内置打包好的 `static/`，直接运行可跳过此步）：
```bash
cd frontend
npm install
npm run build
```

### 2. 配置数据库连接
复制 `config/config.example.py` 为 `config/config.py`，填写本地 PostgreSQL 连接信息（或通过环境变量 `DB_HOST`、`DB_PORT`、`DB_USER`、`DB_PASSWORD`、`DB_NAME`、`POSTGRES_URL` 覆盖）。

### 3. 阶段一：建库、增量扩展与商品属性治理
```bash
python scripts/db_init_and_import.py      # 初始化建库建表与清洗导入
python scripts/migrate_enhancements.py    # 启用 pg_trgm 与 GIN 索引，新增 brand/tags/image_ok 及交易表
python scripts/enrich_products.py         # 全量 106,293 件商品品牌(67.17%)与 15 维功效标签(80.62%)回填
python scripts/check_images.py --sample 200  # 可选：抽样校验商品主图可用性
```

### 4. 阶段二：第一/二梯队离线算法训练与 LLOO 评测
```bash
python scripts/build_recommender.py       # 生成全库 106,293 件商品 Top-20 混合相似邻居与 data/ranker_weights.json
python scripts/evaluate.py                # 运行 2,000 用户 LLOO 零泄露消融评测，写入 eval_results 与 eval_results.json
```

### 5. 阶段三 & 四：一键启动服务并打开浏览器
直接双击 `推荐系统演示.bat`，或在终端执行：
```bash
python 推荐系统演示.py
# 或直接启动：python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```
就绪后访问 http://127.0.0.1:8000/ （API 文档见 http://127.0.0.1:8000/docs ）。

### 6. 运行验证与全栈集成测试
```bash
python tests/verify_results.py
python tests/test_api.py
```

---

## 推荐算法第一、二梯队升级与离线评测结果

### 离线与在线四阶段协同架构
1. **多路相似度离线建库（[`scripts/build_recommender.py`](scripts/build_recommender.py)）**：
   - **字段加权 TF-IDF + 128 维语义 SVD**：高权重融合标题、品牌、子分类与功效标签，并在 Word + Char-ngram 上通过 `TruncatedSVD(128)` 捕捉语义近义词；
   - **ItemCF-IUF + Swing + 64 维潜在协同 SVD**：以 $1/\log(1+|N(u)|)$ 抑制异常高频水军，结合 Swing 惩罚刷单公共用户对并引入多跳潜在因子，覆盖 `13,165` 件协同商品；
   - **置信度自适应动态融合 + 变体去重**：按物品正反馈度数动态平滑融合权重 $\alpha_i$，写库前剥离规格单位对同款多包装变体去重（累计过滤 `231,128` 次同款冗余），106,293 件商品 `100%` 满额拥有 20 个高质量邻居；
   - **Stage-2 离线精排训练**：使用 8 维特征（召回分、归一化热度、评分置信度、价格带亲和、分类/品牌偏好、近期匹配、CF 支撑标记）训练 `LogisticRegression`（Train AUC `0.8599`）并导出至 [`data/ranker_weights.json`](data/ranker_weights.json)。
2. **在线四阶段实时引擎（[`app/recommender.py`](app/recommender.py)）**：
   - **Stage-1 多路召回（Top-80）**：结合**负反馈抑制**（`rating <= 2.5` 剔除与惩罚）、**ms/s 真实时间差长短期衰减**（半衰期 14 天 * 0.65 + 180 天 * 0.35）与**价格带偏好**；
   - **Stage-2 特征精排**：实时计算 8 维特征并通过 `ranker_weights.json` 重打分；
   - **Stage-3 MMR 多样性重排（$\lambda=0.78$）**：贪心平衡相关性与列表多样性，按品牌/子分类/规格打散；
   - **Stage-4 Thompson Sampling 探索**：基于 Beta 后验采样动态混入约 `15%` 高潜力探索好物，并为每张推荐卡片生成 `reason_tags` 与 `rank_stage` 可解释标记。

### LLOO 零泄露离线消融对比（`@10`, 2,000 用户, SEED=42）

| 算法 | HR@10 | NDCG@10 | MRR@10 | HR_High@10 | Cov@10 | Novelty | ILS@10 | PopBias |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `Random`（随机基线） | 0.00% | 0.00% | 0.00% | 0.00% | 17.13% | 17.07b | 0.0087 | 4.28 |
| `Popular`（贝叶斯热门基线） | 0.25% | 0.09% | 0.04% | 0.33% | 0.01% | 12.02b | 0.0450 | 205.59 |
| `ItemCF`（IUF 协同过滤） | 2.85% | 2.25% | 2.06% | 1.67% | 0.86% | 12.36b | 0.0426 | 184.49 |
| `SwingSVD`（Swing + 潜在协同） | 2.95% | 2.28% | 2.06% | 1.33% | 5.91% | 14.05b | 0.0296 | 80.68 |
| `Hybrid_v1`（旧版 0.6/0.4 固定融合） | 4.90% | 3.66% | 3.27% | 2.00% | 13.77% | 16.79b | 0.3399 | 6.69 |
| `Content`（字段加权 + 128d SVD） | 6.05% | 4.22% | 3.65% | 2.67% | 14.02% | 16.73b | 0.4038 | 7.53 |
| **`Hybrid`（新版自适应+精排+MMR）** | **6.60%** | **4.62%** | **4.01%** | **2.67%** | **11.19%** | **15.41b** | **0.2710** | **16.83** |

> 相比旧版 `Hybrid_v1`：新版主算法 `Hybrid` 的 `HR@10` 提升 **+34.7%**（`4.90% → 6.60%`）、`NDCG@10` 提升 **+26.2%**（`3.66% → 4.62%`）、高活跃命中率提升 **+33.5%**，同时列表内冗余相似度 `ILS@10` 从 `0.3399` 降至 `0.2710`（列表多样性明显提高）。

---

## 全栈工程扩展与核心功能一览

- **检索与性能工程**：
  - `GZipMiddleware(minimum_size=500)` + 热门/分类/分面/指标接口 5 分钟内存 TTL 缓存与 `Cache-Control`；
  - `GET /api/products/search` 支持 35 组中英文美妆同义词扩展、`pg_trgm` 加速、`brand`/`tag`/`has_price` 多维分面过滤与 `cursor` + `skip_count` Keyset 游标懒加载；
  - `GET /api/products/suggest` 200ms 防抖实时搜索联想与本地搜索历史；`GET /api/products/facets` 热门品牌与功效分面；`GET /api/products/batch` 批量查询；
  - 前端 `<KeepAlive>` 缓存首页与检索页状态、商品卡片悬停预加载、图片淡入与 SVG 兜底、加购成功微反馈、4 层 `inert` 弹窗防穿透锁与全表单实时校验。
- **数据洞察与 ECharts 可视化**：
  - 商品详情页接入 `GET /api/products/{item_id}/rating-stats`，渲染真实 **1–5 星评分百分比直方图** 与 **月度评分趋势**；
  - 全局「最近浏览足迹（12 条）」与悬浮「同类商品横向对比抽屉（最多 4 件）」；
  - 算法实验室按需加载 `echarts`，提供 **品类均价×评分×规模气泡图**、**Top-20 离线相似度力导向网络图** 与 **5 维算法综合能力雷达图**。
- **注册登录、云端交易闭环与移动端适配**：
  - 保留 41.2 万历史用户免密切换对比的同时，支持 PBKDF2 + HMAC-SHA256 无状态登录认证、偏好冷启动（`/api/auth/register|login|me|preferences|check-username`）；
  - 新增个人中心 `#/account`（`PUT /api/auth/profile` 改昵称、`PUT /api/auth/password` 改密码、`/api/addresses*` 云端收货地址簿 CRUD、注销账号）；
  - 新增云端购物车同步（`/api/cart*`、`/api/cart/sync`）与模拟订单闭环 `#/orders`（`POST/GET /api/orders`，下单自动回写 `purchase` 交互反馈并清空购物车）；
  - 移动端 `<768px` 自动启用底部固定导航栏（首页 / 分类 / 购物车 / 订单 / 我的）。

---

## 项目文档导航

| 文档 | 内容说明 |
|---|---|
| [项目实践报告](docs/项目实践报告.md) | 总体架构、第一/二梯队推荐算法数学推导、16 项工程升级、关键问题排查与 LLOO 消融实验 |
| [数据处理与数据库交互全流程说明](docs/数据处理与数据库交互全流程说明.md) | `.jsonl.gz` 清洗、品牌/功效治理、PostgreSQL 17（10 表 + `pg_trgm`）及后端 SQL 全链路拆解 |
| [系统演示手册](docs/系统演示手册.md) | 8 大视图操作指南、ECharts 算法实验室交互与 10 分钟答辩演示路线 |
| [系统知识点剖析](docs/系统知识点剖析.md) | 问答式数据工程、第一/二梯队算法、性能优化与前端架构速查 |
| [Gitee 提交指南](docs/Gitee小组6提交指南.md) / [提交步骤](docs/课程-Gitee第6组-提交步骤.md) | Gitee 课程仓库目录打包、敏感信息过滤与 PR 提交流程 |
| [课程 README 范本](docs/课程-Gitee第6组-README范本.md) | 复制到 `groups/group-06/README.md` 的小组交付模板 |
