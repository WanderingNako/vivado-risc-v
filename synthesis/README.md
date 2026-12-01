# BOOM v3 浮点综合

本目录保存 Genesys 2 默认 `Rocket64x1` 配置的独立综合脚本和数据。当前脚本把 BOOM 和 Rocket Chip 的结果写入 [upper-results.csv](upper-results.csv)。此前 IEEE 754 版本的完整结果保存在 [results.csv](results.csv) 和 [none_recoded_summary.md](none_recoded_summary.md)。

## 测量口径

- Vivado 2021.1，器件 `xc7k325tffg900-2`，各模块分别以 `synth_design -mode out_of_context` 为顶层综合，采用默认综合策略和 20 ns 时钟周期。
- 时序输入和输出的外部延迟均为 0 ns。时钟端口连接真实分析时钟，纯组合顶层使用同周期的虚拟时钟。关键路径为 Vivado 在综合网表中报告的最差 setup 路径，CSV 记录 `DATAPATH_DELAY`、`SLACK`、起点和终点。综合阶段采用估算布线延迟。多周期除法、开方的指令完成时间需要另行测量。
- 面积用器件资源数量表示。总 LUT 包含逻辑和存储 LUT，寄存器对应 Slice Registers，BRAM 以 Block RAM Tile 计数，DSP 以 DSP48E1 计数。不同顶层分别优化，因此各行资源数量不能直接相加。
- `boom_core` 对应 `BoomCore`。`boom_tile` 额外覆盖取指前端、LSU、L1 缓存和 tile 总线逻辑。BOOM 的 IFPU 为 `IntToFPUnit`，FPU 为 `FPU`。另列 `FPUExeUnit`（完整浮点执行单元）及 `FDivSqrtUnit`。
- Rocket Chip 的 FMA、FPToFP、FPToInt 和 IntToFP 来自 BOOM 实例的 RTL。FMA 外层为四级，内部两级乘加流水线自动匹配 IEEE 版 `MulAddFNPipe` 或原始版 `MulAddRecFNPipe`。Rocket 的除法/开方逻辑内联在 `tile.FPU`，当前 BOOM RTL 提供独立顶层 `FDivSqrtUnit`，因此单列 BOOM 的除法/开方模块。

## 复现

在仓库根目录使用支持该器件的 Vivado 环境运行。先用当前分支生成默认板卡 RTL，再运行综合脚本。如果 `make` 已成功，可以直接运行 Python 命令。

```sh
make
python3 synthesis/run.py
```

`run.py` 直接读取 `make` 生成的 `RocketSystem.v`。HardFloat 仍作为上层模块的 RTL 依赖参与综合。可用 `--rtl` 指定输入 RTL，`--vivado` 指定工具路径，`--work` 和 `--results` 指定输出位置。比较不同分支时，为每个分支使用独立的输出位置。工具并发通过 `--jobs`、`--threads` 和 `--core-threads` 控制。详细报告及日志保存在 `workspace/synthesis-upper/<module>/`。

可以只重跑选中的顶层，并在完成后重新汇总。

```sh
python3 synthesis/run.py --only '^(boom_ifpu|rocket_fp_to_int)$' \
  --results workspace/synthesis/retry.csv
python3 synthesis/run.py --collect
```

## 原始 RecFN 结果的数据来源

| 输入 | 版本 |
|---|---|
| BOOM | `ebf40f9ccff8bc3d010ba33e9909579f9267ebd9` |
| Rocket Chip | `7008956486a3fe53d5d5e82ba8c0629e17558e9a` |
| HardFloat | `13e4ba928530352e910122a9e47687ca133f6bcd` |
| 板级 RocketSystem.v SHA-256 | `9aa3f339703114629b4c8428fa85fd69d8b80df6bec10566ae5b22aac98abab2` |

## 此前 IEEE 754 结果的数据来源

| 输入 | 版本 |
|---|---|
| 顶层仓库 | `28eb153bc6599a72190ec23b9cfd9baf251cc1b0` |
| BOOM | `13fee2bee3e51c5c53e67d1e050186e8c6ec31a2` |
| Rocket Chip | `9415fc86606024e717764e40644bdb72a90c233f` |
| HardFloat | `0ab8251d6a3bcbda5382cf869197e7a7fd72480e` |
| Chisel / firtool | `6.5.0` / `1.62.0` |
| 板级 RocketSystem.v SHA-256 | `d01541a26de4b55c3f71e97591ac50bc36668d342063c4cf5b0644c41cfe520a` |
