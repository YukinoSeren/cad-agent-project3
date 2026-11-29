# CAD Agent 文档入口

课程 project 3：基于 SimpleCADAPI 的 CAD 建模 Agent。**架构骨架已确认；T1 最小交接与放行条件已列出，尚未放行。**

## 按阶段查找

| 阶段 | 入口 | 用来做什么 |
|---|---|---|
| **开工** | [首批派工表](project/project3-first-assignments.md) · [启动与测试](../README-zh.md#项目现状) | 认领任务，查固定输入、首批交付物和复核安排 |
| **开发** | [架构骨架](architecture/README.md) · [实验复现](research/experiment/README.md) | 查模块职责、逐模块依赖，以及实验样件和复现证据 |
| **联调** | [T1 最小交接与放行表](architecture/t1-handoff-gates.md) · [G1 评审记录](architecture/t1-g1-review.md) | 查交接产物、放行证据和阻断条件；当前 G1–G3 尚未放行 |
| **验收** | [项目级验收清单](project/project3-acceptance-checklist.md) | 查 T1–T3 与 Web 的测法、通过条件和证据 |

手写 notebook 可复现；自动生成、受限执行和端到端流程尚未验证。

## 设计依据

[课程要求](../README-zh.md#任务目标)和[系统设计 v6](superpowers/specs/2026-11-27-cad-agent-design.md)定义范围、预期行为和验收目标；模块边界、接入顺序和分工以[架构骨架](architecture/README.md)和[首批派工表](project/project3-first-assignments.md)为准。

## 工具链（G0 基线）

- Python **3.12**（与已验证环境 `3.12.13` 一致）
- 包管理 **uv**
- 测试 **pytest**
- 格式化 / lint **ruff**

## 复现实验

在 `docs/research/experiment` 下按[实验环境说明](research/experiment/README.md#复现)准备 `.venv`（Windows x64、Python 3.12.13），然后运行：

```powershell
.venv/Scripts/python.exe -B verify_notebook.py --out runs/notebook
.venv/Scripts/python.exe -B verify_step_sections.py

# 导出本地 SCA 操作目录（不入库）
.venv/Scripts/sca.exe ops --json > ops_dump.json
```

实验输出写在 `runs/`，不入库。

## 目录

```
docs/
  README.md                文档总入口
  project/                 首批派工表、项目级验收清单
  architecture/            架构、开发依赖、T1 放行表与评审记录
  research/experiment/     技术验证脚本、固定样件参数和复现说明
  superpowers/specs/       系统设计 v6
```

## 不入库的东西

保留正式开发文档、源码、固定输入和题面配图。不跟踪 `.venv/`、`__pycache__/`、`runs/`、实验生成的 STEP、图片、报告、日志和 `ops_dump.json`。课程要求的交付材料另行整理。
