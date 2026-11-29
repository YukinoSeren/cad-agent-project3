# 偏置通孔板的 SCA 验证记录

参数化 notebook 在新进程中的改参、导出和回读证据另见 [notebook 交付验证](notebook/README.md)。

## STEP 截面探测验证

[verify_step_sections.py](verify_step_sections.py) 在临时目录导出一个矩形两臂的 L 形支架，再从 STEP 路径回读 `x=20` 和 `z=20` 截面。探测线使用当前宽度的中点。它验证回读路径和该直边夹具的探测线计算，应用层选择器、T3 圆角版及 T4 缺口边界匹配另行联调。

```powershell
.venv/Scripts/python.exe -B verify_step_sections.py
```

宽度 25 mm 时探测线 `Y=12.5 mm`，宽度 30 mm 时 `Y=15 mm`，两次回读的水平与竖直壁厚均为 4 mm。

2026-11-25，在 Windows 11 x64（build 26200）、CPython 3.12.13、uv 0.10.12 的独立环境中，使用 PyPI 的 SimpleCADAPI 2.3.0.post1 Windows wheel。完整依赖见 [requirements.txt](requirements.txt)。wheel 名为 `simplecadapi-2.3.0.post1-cp312-cp312-win_amd64.whl`，PyPI 登记的 SHA-256 为 `10fb6bb4a688f14db528f5055f82119f094b99343b0cf8909a41b07f61f27ae5`。源码参考发布标签 v2.3.0.post1，提交 `95cdd5fe5d2ea0b2524ad5dbf16d115c48313486`。[PyPI 发布记录](https://pypi.org/project/simplecadapi/2.3.0.post1/) · [版本源码](https://github.com/PhySpace/SimpleCADAPI/tree/95cdd5fe5d2ea0b2524ad5dbf16d115c48313486)

## 验收约定与建模方法

预先定义一块 80 × 50 × 8 mm 矩形板。底面左下角为 (0, 0, 0)，在 XY 面创建矩形，沿 +Z 拉伸，切除竖直圆柱。初始通孔直径 10 mm，轴线距左边 20 mm、距下边 15 mm。修改只把孔径增至 14 mm。每个尺寸的绝对容差均为 0.01 mm，恰好处在边界时通过。对照组在修改后的同一验收条件下，将建模输入的 X 距离改为 25 mm。[预设条件与输入](cases.json) · [建模与校验代码](plate.py)

每次导出 STEP 后，用 `inspect_step_rbrepinspection` 回读。检查单个有效实体，读取包围盒计算三轴尺寸，通过唯一圆柱面的半径和轴线位置测量孔径与两项边距。另检查轴线与 Z 平行、孔壁上的两条圆边分别在板顶面和底面。检查器在回读数据上计算带符号误差 `实测 − 目标`，逐项返回失败的字段。SDK 提供边、面、体等几何事实，选定目标、识别孔壁和比较容差由实验代码完成。[SCA 检查实现](https://github.com/PhySpace/SimpleCADAPI/blob/95cdd5fe5d2ea0b2524ad5dbf16d115c48313486/src/simplecadapi/inspect/brep/inspect.py)

## 本地实测 · 已核实

| 工况 | 实测板尺寸 mm | 实测孔径 mm | 实测孔边距 X / Y mm | 实测体积 mm³ | 验收、偏差 | 用时 s |
|---|---|---:|---|---:|---|---:|
| 初始 | 80 × 50 × 8 | 10 | 20 / 15 | 31371.6815 | 通过，六项尺寸偏差均为 0 | 0.1815 |
| 改孔径 | 80 × 50 × 8 | 14 | 20 / 15 | 30768.4957 | 通过，六项尺寸偏差均为 0 | 0.0698 |
| 偏位反例 | 80 × 50 × 8 | 14 | 25 / 15 | 30768.4957 | 拒绝，只有 X 边距偏差 +5 mm | 0.0683 |

三组均回读为一个有效实体，六个平面、一个圆柱面、两条圆边，贯穿检查通过。后两组的体积在表内精度下相同，区别在孔相对板边的位置，可作为“生成成功但需求不符”的演示例。用时为单次建模、导出、回读检查、保存 BRep 和渲染的实耗，未计解释器启动或安装；本次没有模型调用或自动修复，修复次数均为 0。

复现后可在输出目录查看 `before`、`after` 和 `off_target` 的 STEP、PNG、BRep JSON，以及汇总 `run.json`。PNG 以相同等轴视角渲染，可比较孔口大小和位置；精确距离以 STEP 回读为准。三份 STEP 使用 Open CASCADE 7.9、AUTOMOTIVE_DESIGN（AP214）。

## 复现

在本目录打开 PowerShell，使用 uv 准备环境并将产物写到本地 `runs/plate`。

```powershell
uv venv --python 3.12.13 .venv
uv pip install --index-url https://pypi.org/simple --python .venv/Scripts/python.exe -r requirements.txt
.venv/Scripts/python.exe -B plate.py --out runs/plate
```

运行后会打印 `before True []`、`after True []` 和 `off_target False ['hole_x']` 及各自的实测数据。三个判定均符合各自预期时脚本返回 0。可修改 [cases.json](cases.json) 中的尺寸并重建。第二次在独立进程和输出目录运行时，三份 BRep JSON 逐份一致，三张 PNG 字节一致。另用新建虚拟环境按 requirements.txt 安装全部 49 个固定版本后，三个验收判定也全部复现。STEP 带写出时间，运行时间也会波动。

## 独立核验 T1 STEP

[核验命令](verify_t1_step.py)只读取候选 STEP 和独立确认条件，不运行建模源，不读取候选参数或 `cases.json` 中的预期判定。使用本节的 `.venv`，每次选一个新的输出目录，保留同次导出的 STEP 和对应的报告；报告路径必须尚不存在。

```powershell
$out = 'runs/t1-check'
if (Test-Path -LiteralPath $out) { throw 'Choose a new output directory for this run.' }
.venv/Scripts/python.exe -B verify_notebook.py --out "$out"
.venv/Scripts/python.exe -B plate.py --blocked-step "$out/blocked.step"
.venv/Scripts/python.exe -B verify_t1_step.py --step "$out/after.step" --conditions t1-confirmed-14mm.json --report "$out/after-report.json"
.venv/Scripts/python.exe -B verify_t1_step.py --step "$out/off_target.step" --conditions t1-confirmed-14mm.json --report "$out/offset-report.json"
.venv/Scripts/python.exe -B verify_t1_step.py --step "$out/blocked.step" --conditions t1-confirmed-14mm.json --report "$out/blocked-report.json"
```

上面三份报告都用 [Ø14 mm 确认条件](t1-confirmed-14mm.json)。若要独立复测未改径的 `before.step`，另用 [Ø10 mm 确认条件](t1-confirmed-10mm.json)：

```powershell
.venv/Scripts/python.exe -B verify_t1_step.py --step "$out/before.step" --conditions t1-confirmed-10mm.json --report "$out/before-report.json"
```

退出码 `0` 为通过、`1` 为拒收（含无法回读 STEP）、`2` 为输入条件或报告写入错误。JSON 报告记录目标、STEP 实测、偏差、判定和失败项；读不出时不伪造实测。偏位和挡片命令都应退出 `1`：偏位仅 `hole_x` 失败（目标 20 mm、实测 25 mm、偏差 +5 mm）；挡片的尺寸与开口通过，仅 `bore_clearance` 失败。这里的报告以 STEP 路径关联实验产物，不含正式接入所需的尝试绑定。

独立核验命令还检查**全厚度净空**：按已确认的孔径减容差（Ø14 mm 时为 13.99 mm）构造探测圆柱，沿 STEP 实测孔轴贯穿两开口，与回读实体做 BRep 求交。仅边界接触不算遮挡；出现正体积材料交叠或求交不可判定均拒收。报告的 `bore_clearance` 记录探测尺寸、轴线和跨度、内核容差与交叠体积；原 `geometry_checks.through_hole` 只表示孔轴和两开口检查。

从本目录运行 `.venv/Scripts/python.exe -B -m unittest -v test_verify_t1_step`。测试会在临时目录生成真实 STEP，包括保留两开口和全部六项尺寸的斜挡片反例；旧开口判据仍通过，但独立核验以 `bore_clearance` 拒收。早期的 `plate.py` 和 notebook 实验结果不包含新增的净空检查。

## 执行边界试验（WSL）

[试验脚本](verify_execution_boundary_wsl.py)在 WSL Ubuntu 24.04 x64 下用用户、挂载、网络和 PID 命名空间运行自带的无害探针，测量边界而非运行建模源。从本目录的 PowerShell 执行：

```powershell
wsl.exe -d Ubuntu-24.04 --cd "$($PWD.Path)" --exec python3 -I -B verify_execution_boundary_wsl.py
```

探针能在尝试目录写入标记文件；同一进程读取目录外对照文件成功，但覆盖被内核以 `EROFS` 拒绝，对照内容不变。超时前观测到工作进程和持续写心跳的子进程，终止后活动进程为 0、心跳停止。非零退出及超时均会留下标记文件，但交接判定为拒绝。脚本报告 JSON 并清理临时样件；标记文件不是实际 STEP。

这只证明上述 WSL 探针，不等于正式受限执行已验。Windows 原生 Job Object、Windows 文件隔离、工具路径白名单及真实建模链路仍未验证。

## 能力边界

本地实测覆盖同一单孔板的参数化重建、查看、导出及尺寸验收。参数变更来自固定配置。自然语言澄清、会话状态更新、工具异常反馈、Agent 自动修复与重试上限，以及对生成代码的隔离和超时仍待端到端验证。单圆柱面选择依赖本例只有一个圆柱面的前提，多孔或带圆角零件需要额外的孔识别和测试。本例的三个工况只覆盖一种结构。
