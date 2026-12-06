# 将本地项目提交到 Gitee 课程仓库（第 6 组）

**前置**：在浏览器打开 <https://gitee.com/ai-chenshuo/recommendation-system-course> → **Fork** 到你的 Gitee 账号。

以下命令在 **PowerShell** 中执行；把 **`YOUR_GITEE_USER`** 换成你的 Gitee 用户名。

---

## 1.（可选）先在本地 `rcs_group3` 提交未保存的修改

```powershell
cd D:\PycharmProjects\rcs_group3
git add docs/项目实践报告.md
git status
git commit -m "docs: update project report for course submission"
# 如需同步 GitHub：git push origin master
```

---

## 2. 克隆你 Fork 的课程仓库并建分支

```powershell
cd D:\PycharmProjects
git clone https://gitee.com/YOUR_GITEE_USER/recommendation-system-course.git
cd recommendation-system-course
git switch -c group/group-06
```

---

## 3. 把本地工程拷到 `groups/group-06/`（排除敏感、冗余与本机 `docs`）

整仓拷贝时**不传**本机 `docs/` 下其它说明文档（如 Gitee 教程、知识点剖析等），只保留 **一份** `docs/项目实践报告.md`；小组说明用下一步的 **README 范本** 单独生成 `README.md`。

```powershell
$src = "D:\PycharmProjects\rcs_group3"
$dst = "D:\PycharmProjects\recommendation-system-course\groups\group-06"
New-Item -ItemType Directory -Force -Path $dst | Out-Null

robocopy $src $dst /E `
  /XD .git .venv venv .idea __pycache__ .vercel node_modules docs `
  /XF config.py .env .env.local .env.* `
  /NFL /NDL /NJH /NJS /nc /ns /np

# 从本机拷贝核心项目报告与数据预处理代码分析文档（不拷贝 docs 下其余草稿/指南文件）
New-Item -ItemType Directory -Force -Path "$dst\docs" | Out-Null
Copy-Item "$src\docs\项目实践报告.md", "$src\docs\第6组项目实践报告.docx", "$src\docs\数据预处理代码分析.docx" "$dst\docs\" -Force

# 保留 data\eval_results.json、data\ranker_weights.json 与 static\；删掉大体积 CSV 与原始压缩包：
Remove-Item "$dst\data\cleaned\*.csv", "$dst\data\raw\*.gz" -ErrorAction SilentlyContinue
```

确认 **`groups/group-06/config/config.py` 不存在**（仅保留 `config.example.py`）。

---

## 4. 放入小组 `README.md`

将本仓库中的 **`docs/课程-Gitee第6组-README范本.md`** 复制为：

`recommendation-system-course/groups/group-06/README.md`

（该文件**不会**被上一步的 `robocopy` 拷入，务必手动复制这一步。）在记事本中打开，**填写组员姓名、学号、分工**（若范本已填好可直接保存）。

---

## 5. 提交并推送到你的 Fork

```powershell
cd D:\PycharmProjects\recommendation-system-course
git status
git add groups/group-06
git commit -m "feat: add group 06 recommendation system project"
git push -u origin group/group-06
```

---

## 6. 创建 Pull Request

1. 浏览器打开 **你的** Fork：`https://gitee.com/YOUR_GITEE_USER/recommendation-system-course`
2. **Pull Requests** → **创建 Pull Request**
3. **源**：你的仓库 + 分支 `group/group-06`
4. **目标**：`ai-chenshuo/recommendation-system-course` + 分支 **`main`**
5. 标题示例：`第6组：提交智选美妆个性化推荐系统`
6. 正文说明：已完成工程目录、`README`、第一/二梯队算法升级与全栈交互闭环，详细文档见 `groups/group-06/docs/项目实践报告.md`

---

## 检查清单（课程 CONTRIBUTING）

- [ ] 未提交 `config/config.py`、`.env*`、`*.csv`、`*.gz`、`frontend/node_modules/`
- [ ] 已保留 `static/`、`data/eval_results.json`、`data/ranker_weights.json`
- [ ] `groups/group-06/README.md` 已核对组员分工与最新评测结果
- [ ] `requirements.txt` 已在 `group-06` 根目录
- [ ] PR 目标为教师仓库 **main**

若教师**只要报告**、不要整仓代码，步骤见 `docs/Gitee小组6提交指南.md` 的「§〇」（同样只提交该报告，不附带其它 `docs` 文件）。
