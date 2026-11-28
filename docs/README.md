# CAD Agent 文档入口

课程 project 3：基于 SimpleCADAPI 的 CAD 建模 Agent。**架构骨架已确认；T1 最小交接与放行条件已列出，尚未放行。**

## 阅读顺序

1. [当前架构骨架](architecture/README.md) —— 责任边界、产物归属和接入顺序。
2. [T1 最小交接与放行表](architecture/t1-handoff-gates.md) —— 四项交接、G1–G3 的放行证据与未通过时阻断的动作。
3. [课程要求](../README-zh.md#任务目标)与[系统设计 v6](superpowers/specs/2026-11-27-cad-agent-design.md) —— 项目范围、预期行为与验收目标。v6 的旧架构、分工和排期不作为派工或接入依据。
4. [调研与实验](research/README.md) —— 背景、源码分析、可复现实验。
5. [设计审计](superpowers/specs/2026-11-27-cad-agent-design-audit.md) —— v5 复审记录与证据台账，不代表 v6 已复审。
6. [公共接口 v0.1](superpowers/specs/2026-11-27-cad-agent-public-interfaces-v0.1.md) —— **旧 T1 交接提案，未获批准；字段、角色和 JSON 样例仅供参考，不用于派工或联调。**

## 当前状态

| 材料 | 版本 / 状态 |
|---|---|
| 系统设计 | **v6**（2026-11-27）；用于范围、预期行为与验收目标，不用于派工或安排接入 |
| 设计审计 | 覆盖到 **v5**；v6 新增条款未复审 |
| T1 接入 | [最小交接与放行表](architecture/t1-handoff-gates.md)已列出规则；G1–G3 尚未放行。旧接口 v0.1 不作为基线 |
| 骨架 | **[当前骨架](architecture/README.md)已确认**，是责任边界、产物归属与接入顺序的依据 |
| 技术验证 | 手写 notebook 可复现；自动生成、受限执行及端到端流程未验 |

## 工具链（G0 基线）

- Python **3.12**（与已验证环境 `3.12.13` 一致）
- 包管理 **uv**
- 测试 **pytest**
- 格式化 / lint **ruff**

## 复现实验

在 `docs/research/experiment` 下准备环境并运行：

```powershell
# 首次：uv venv .venv; uv pip install -r requirements.txt
.venv/Scripts/python.exe -B verify_notebook.py --out notebook-reproduced
.venv/Scripts/python.exe -B verify_step_sections.py

# SCA 操作目录（审计引用的 ops_dump.json 由此导出，不入库）
.venv/Scripts/sca.exe ops --json > ops_dump.json
```

`.venv/`、STEP、PNG、`ops_dump.json` 不入库，见项目根 `.gitignore`。

## 目录

```
docs/
  architecture/README.md   当前架构骨架
  README.md                本文件
  superpowers/specs/       设计 v6、审计、公共接口
  research/                调研与实验（实验产物不入库）
```

## 不入库的东西

`.venv/`、`__pycache__/`、`runs/`、`*.step`、`*.png`、`*.log`、`ops_dump.json` 等生成物。仓库只保留源码、文档和小型 JSON 证据；产物用脚本复现。
