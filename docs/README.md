# CAD Agent 文档入口

课程 project 3：基于 SimpleCADAPI 的 CAD 建模 Agent。**架构骨架已确认；T1 最小交接与放行条件已列出，尚未放行。**

## 按阶段查找

| 阶段 | 入口 | 用来做什么 |
|---|---|---|
| **开工** | [首批派工表](project/project3-first-assignments.md) · [启动与测试](../README-zh.md#项目现状) | 认领任务，查固定输入、首批交付物和复核安排 |
| **开发** | [架构骨架](architecture/README.md) · [调研与实验](research/README.md) | 查模块职责、逐模块依赖，以及实验样件和复现证据 |
| **联调** | [T1 最小交接与放行表](architecture/t1-handoff-gates.md) · [G1 评审记录](architecture/t1-g1-review.md) | 查交接产物、放行证据和阻断条件；当前 G1–G3 尚未放行 |
| **验收** | [项目级验收清单](project/project3-acceptance-checklist.md) | 查 T1–T3 与 Web 的测法、通过条件和证据 |

手写 notebook 可复现；自动生成、受限执行和端到端流程尚未验证。

## 设计依据与历史记录

- **当前依据：** [课程要求](../README-zh.md#任务目标)和[系统设计 v6](superpowers/specs/2026-11-27-cad-agent-design.md)定义范围、预期行为和验收目标；模块边界与接入顺序以[架构骨架](architecture/README.md)为准，不沿用 v6 的旧架构、分工和排期。
- **历史参考：** [设计审计](superpowers/specs/2026-11-27-cad-agent-design-audit.md)覆盖到 v5，不代表 v6 已复审。[公共接口 v0.1](superpowers/specs/2026-11-27-cad-agent-public-interfaces-v0.1.md)是未获批准的旧 T1 提案，字段、角色和 JSON 样例不用于派工或联调。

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
  README.md                文档总入口
  project/                 首批派工表、项目级验收清单
  architecture/            架构、开发依赖、T1 放行表与评审记录
  research/                调研、实验与复现证据
  superpowers/specs/       系统设计 v6 与历史设计材料
```

## 不入库的东西

不新增跟踪 `.venv/`、`__pycache__/`、`runs/`、`*.step`、`*.png`、`*.log`、`ops_dump.json` 等生成物。新提交保留源码、文档和必要的小型 JSON 证据；实验产物用脚本复现，存量生成物的清理见[待解决问题清单](project3-open-items.md)。
