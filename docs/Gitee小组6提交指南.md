# Gitee 课程仓库提交指南（第 6 组）

对应课程仓库：<https://gitee.com/ai-chenshuo/recommendation-system-course>  
本文依据该仓库 `README.md`、`CONTRIBUTING.md`、`docs/student-git-gitee-guide.md` 整理。

---

## 〇、仅提交《项目实践报告》（推荐）

若课程**只要求提交** `docs/项目实践报告.md`，不必拷贝整仓代码，在 Fork 后的课程仓库里建目录并只放这一份即可，例如：

```powershell
cd D:\PycharmProjects\recommendation-system-course   # 你的 Fork 克隆目录
git switch -c group/group-06
New-Item -ItemType Directory -Force -Path "groups\group-06\docs" | Out-Null
Copy-Item "D:\PycharmProjects\rcs_group3\docs\项目实践报告.md" "groups\group-06\docs\"
git add groups/group-06/docs/项目实践报告.md
git commit -m "docs: submit group 06 project report"
git push -u origin group/group-06
```

然后照旧向教师仓库发 PR。**不要提交** `docs/系统演示手册.md`、`docs/系统知识点剖析.md` 等其它文档（除非你主动需要）。`项目实践报告.md` 内已不依赖那些文件的链接。

---

## 一、课程要求摘要

1. **代码位置**：小组项目放在 **`groups/<group-id>/`**（第 6 组建议目录名 **`group-06`**，与指南里 `group/group-01` 编号对应）。
2. **必备文件**：
   - 可运行源码
   - **`README.md`**：问题定义、方法、运行方式、实验结果（可参考 `groups/_template/README.md`）
   - **`requirements.txt`** 或 `environment.yml`
   - **实验记录**：至少 1 个基线 + 2 次改进
3. **协作方式（推荐）**：先在 Gitee **Fork** 教师仓库到自己账号，在**自己 Fork** 里建分支开发，再通过 **Pull Request** 合并到教师仓库的 **`main`**。
4. **分支命名**（见 `CONTRIBUTING.md`）：`group/<小组编号>-<主题>`，例如：`group/group-06-recsys` 或按学生指南使用 `group/group-06`。
5. **不要提交**：数据集大文件、密钥、`.env`、`config/config.py`、个人隐私等（与 `.gitignore` 一致）。

**关于 `docs/`**：若提交**完整工程**，建议**不要**把本机 `docs` 里除 **`项目实践报告.md`** 以外的说明、教程一并拷入（例如 Gitee 步骤、知识点剖析等）；拷贝时排除整个 `docs` 目录后再**单独复制** `docs/项目实践报告.md`，并用 **`docs/课程-Gitee第6组-README范本.md`** 生成根目录 **`README.md`**（见上文「§二」命令）。

**评测约定说明**：课程 README 默认提到 `Precision@10`、`Recall@10`、`HitRate@10`；本仓库离线脚本使用 **Leave-Last-One-Out** 与 **HitRate@K、NDCG@K** 等。在 `groups/group-06/README.md` 中写明采用的协议与指标即可，必要时单列一节对照课程约定。

---

## 二、推荐提交流程（Fork → 分支 → 拷贝 → PR）

在浏览器完成 **Fork**：打开  
<https://gitee.com/ai-chenshuo/recommendation-system-course> → **Fork** 到你自己的 Gitee 账号。

在本地 PowerShell 中（**不要**把含密码的 `config/config.py` 拷过去）：

```powershell
# 1. 克隆你 Fork 后的仓库（把 YOUR_USER 换成你的 Gitee 用户名）
cd D:\PycharmProjects
git clone https://gitee.com/YOUR_USER/recommendation-system-course.git
cd recommendation-system-course

# 2. 创建小组分支（名称与 CONTRIBUTING / 教师要求一致即可）
git switch -c group/group-06

# 3. 将本地项目拷入课程要求的目录（排除不必提交的内容；不拷贝本机 docs 下除报告外的文档）
$src = "D:\PycharmProjects\rcs_group3"
$dst = "groups\group-06"
New-Item -ItemType Directory -Force -Path $dst | Out-Null
robocopy $src $dst /E /XD .git .venv venv .idea __pycache__ .vercel node_modules docs /XF config.py .env .env.local .env.* `
  /NFL /NDL /NJH /NJS /nc /ns /np
New-Item -ItemType Directory -Force -Path "$dst\docs" | Out-Null
Copy-Item "$src\docs\项目实践报告.md", "$src\docs\第6组项目实践报告.docx", "$src\docs\数据预处理代码分析.docx" "$dst\docs\" -Force
# 注意保留 data\eval_results.json、data\ranker_weights.json 与 static\ 构建产物；大体积 CSV 与 gz 压缩包不要提交：
Remove-Item "$dst\data\cleaned\*.csv", "$dst\data\raw\*.gz" -ErrorAction SilentlyContinue

# 4. 将 README 范本复制为 groups/group-06/README.md（见 docs/课程-Gitee第6组-提交步骤.md），检查 .gitignore

git status
git add groups/group-06
git commit -m "feat: add group 06 recommendation system (智选美妆)"
git push -u origin group/group-06
```

然后在 **你的 Gitee Fork** 上：**Pull Request** → 源分支 `group/group-06` → 目标 **`ai-chenshuo/recommendation-system-course` 的 `main`**。标题示例：**「第 6 组提交推荐系统」**。

---

## 三、`groups/group-06/README.md` 建议结构

可复制课程 `groups/_template/README.md` 后改成例如：

| 小节 | 本仓库可写内容 |
|------|----------------|
| 第 X 组 → **第 6 组** | 项目名称：**智选美妆 · 个性化推荐系统** |
| 组员 | 姓名 / 学号 / 分工（自行填写） |
| 问题定义 | 美妆电商、10万+商品、极度稀疏交互、冷启动（摘自《项目实践报告》） |
| 方法 | 贝叶斯热门、字段加权TF-IDF+128d语义SVD、ItemCF-IUF+Swing+64d潜在SVD、8维精排与MMR（点到为止） |
| 运行方式 | `pip install -r requirements.txt`、配置 Neon/本地 PG、增量迁移与回填、`推荐系统演示.bat` 或 `uvicorn app.main:app` |
| 实验结果 | 粘贴 `/api/metrics` 或 `data/eval_results.json` 中 Hybrid vs 基线；注明 LLOO 与 K |
| 复现信息 | Python 版本、随机种子 42（评测脚本）、数据版本说明 |

若教师要求完整小组目录，可将整仓拷入 `groups/group-06/` 并写好 `README.md`；若**只需报告**，见上文 **§〇**。

---

## 四、与当前 GitHub 仓库的关系

你本地 **`d:\PycharmProjects\rcs_group3`** 当前 **`origin`** 指向 **GitHub**。提交到 Gitee 课程仓库时：

- **不必**改 GitHub 的 `origin`；课程提交使用**上面新建的克隆目录**即可。
- 若希望**一个工作区同时推 GitHub 与 Gitee**，可在此项目里 `git remote add gitee <你的Fork地址>`，但课程目录结构是「大仓库下的 `groups/group-06/`」，与当前「单项目根目录」不一致，**维护两套目录容易乱**，仍建议用 **独立克隆 course 仓库 + 拷贝** 的方式。

---

## 五、提交前自检清单（来自 CONTRIBUTING）

- [ ] 干净环境可按 README 运行
- [ ] 未提交 `config/config.py`、`.env*`、`*.csv`、`*.gz`、`frontend/node_modules/`
- [ ] 已保留 `static/` 构建产物、`data/eval_results.json` 与 `data/ranker_weights.json`
- [ ] `README.md` 含运行方式与最新实验结果（含 LLOO / HitRate@K / NDCG@K / ILS@K 等）

---

## 六、可选：在课程仓库根 README 中登记

若教师要求小组在课程主 `README.md` 里链到各组，按教师通知操作即可；默认只需 **PR 合并 `groups/group-06/`**。
