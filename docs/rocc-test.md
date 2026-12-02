# 构建和运行 Gemmini RoCC 冒烟测试

`rocc-test` 是面向本仓库 4×4 Gemmini FPGA 配置的 RV64 Linux 用户态程序。它使用 Gemmini 的权重驻留（WS）模式做一次 INT8 矩阵乘法，并逐元素核对结果。使用仓库默认交叉工具链构建的程序为 1,280 字节，直接调用 Linux 系统调用。

## 1. 准备子模块和工具链

在仓库根目录运行以下命令，检出构建所需的 Gemmini 和 RoCC 测试头文件。第二条命令递归初始化 `gemmini-rocc-tests` 及其嵌套子模块，包括提供 `xcustom.h` 的 `rocc-software`。

```bash
git submodule update --init -- generators/gemmini
git -C generators/gemmini submodule update --init --recursive -- software/gemmini-rocc-tests
/opt/riscv-toolchain/bin/riscv64-unknown-linux-gnu-gcc -dumpmachine
```

默认编译器应输出 `riscv64-unknown-linux-gnu`。编译时需要工具链的 Linux 和标准 C 头文件。构建这个程序只需上述子模块、交叉工具链和 GNU Make。

根目录的 [gemmini_params.h](../gemmini_params.h) 提供与已验证板卡配置对应的参数，包括 `DIM=4`、INT8 元素类型和 RoCC 指令编号。构建前确认该头文件与板上比特流一致。生成其他 Gemmini 配置的 HDL 后，重新检查该文件，因为 Gemmini 生成器会写入同名头文件。

## 2. 使用 Makefile 构建

```bash
make rocc-test
```

输出路径为 `workspace/gemmini-rocc-tests-linux/rocc-test`。如需指定另一套 RV64 Linux 交叉工具链，传入带结尾连字符的工具前缀。切换工具链时用 `-B` 强制重建。

```bash
make -B rocc-test CROSS_COMPILE_LINUX=/path/to/bin/riscv64-linux-gnu-
```

### 等效的手动编译命令

在仓库根目录运行：

```bash
mkdir -p workspace/gemmini-rocc-tests-linux
/opt/riscv-toolchain/bin/riscv64-unknown-linux-gnu-gcc \
  -std=gnu11 -Os -march=rv64gc -mabi=lp64d \
  -msmall-data-limit=0 -ffreestanding -fno-stack-protector -fno-pie \
  -ffunction-sections -fdata-sections -nostdlib -static -no-pie \
  -Wl,--no-relax,--gc-sections,--build-id=none,-s \
  -Igenerators/gemmini/software/gemmini-rocc-tests \
  -include gemmini_params.h src/rocc-test.c \
  -o workspace/gemmini-rocc-tests-linux/rocc-test
```

- `-include gemmini_params.h` 预先载入板级参数。两个参数头文件使用相同的 include guard，因此 Gemmini 接口头文件会使用先载入的板级定义。
- `-nostdlib -static -no-pie` 生成静态 ELF，入口是 [src/rocc-test.c](../src/rocc-test.c) 中的 `_start`。程序通过 `ecall` 调用 `mlock`、`write` 和 `exit`。
- `-msmall-data-limit=0` 和 `--no-relax` 避免生成依赖 C 运行时初始化全局指针 `gp` 的访存指令。
- `-Os`、`--gc-sections` 和 `-s` 缩小可执行文件，分别优化代码大小、丢弃未使用的段和移除符号表。

## 3. 检查并在 FPGA 板上运行

```bash
bin=workspace/gemmini-rocc-tests-linux/rocc-test
file "$bin"
wc -c "$bin"
readelf -lW "$bin"
```

`file` 应显示 64 位 RISC-V、`statically linked` 和 `stripped`。程序头应没有 `INTERP` 或 `DYNAMIC` 段。其他版本的编译器可能生成不同大小的文件。

把生成的文件复制到正在运行 RV64 Linux 的目标板，然后在板上执行：

```bash
chmod +x rocc-test
./rocc-test
echo $?
```

| 输出 | 退出码 | 含义 |
| --- | --- | --- |
| `PASS: Gemmini 4x4 matmul` | 0 | 输入搬运、权重驻留矩阵乘法和结果回写完成，16 个输出均与预期一致 |
| `FAIL: Gemmini matmul` | 1 | 回写结果中至少有一个元素与预期不符 |
| `FAIL: mlock` | 2 | Linux 未能锁定 DMA 缓冲区，程序在发送 RoCC 指令前退出。可检查 `ulimit -l` 和进程权限 |

测试使用带正负值的输入矩阵和一个缩放后的置换矩阵。预期输出的每一行是输入对应行循环右移一列并乘以 2。板上出现 `Illegal instruction` 时，检查实际加载的比特流是否包含匹配的 Gemmini RoCC 单元。普通 QEMU 的 RISC-V 用户态模拟可检查 ELF 启动，但执行此程序的 RoCC 指令会触发非法指令。此前在 FPGA 板上已观察到此测试输出 `PASS: Gemmini 4x4 matmul`。
