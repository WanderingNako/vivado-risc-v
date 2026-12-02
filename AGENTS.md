# vivado-risc-v 仓库指南

顶层 Makefile 将 Chisel SoC 设计转换为 Vivado 工程、FPGA 比特流和 Flash 镜像，也提供板级 Linux、U-Boot、OpenSBI 和 JTAG 启动入口。修改构建流程时，从顶层 Makefile 和相应的板卡配置入手。根目录的 `vivado.tcl` 配置工程，`board/` 存放板级配置及上板脚本，`bootrom/` 构建板级 Boot ROM。

## 构建配置

Makefile 先读取存在的 `workspace/config`，再载入 `board/<BOARD>/Makefile.inc`。默认值为 `BOARD=genesys2`、`CONFIG=Rocket64x1`、`CFG_FORMAT=mcs`、`HW_SERVER_ADDR=localhost:3121`。下文的 `<CONFIG>` 和 `<BOARD>` 表示实际参数值。

## 默认入口、环境和清理

| 目标 | 执行效果 |
| --- | --- |
| `all` | 默认目标，依赖 `clean-boom` 和 `bitstream`。普通串行构建先清理再生成比特流。使用 `-j` 时，两项依赖之间没有顺序约束。 |
| `docker-image` | 从 `docker/` 构建工具镜像，传入当前用户的 UID、GID 和 Vivado 版本。默认标签为 `vivado-risc-v-tools:2023.2`。 |
| `docker-shell` | 把仓库挂载到容器的 `/src`，以当前 UID/GID 启动交互式 Bash，退出时移除容器。`DOCKER_ARGS` 可追加参数，命令末尾的 `|| true` 会掩盖失败退出码。 |
| `apt-install` | 运行 `sudo apt update` 和 `sudo apt upgrade`，安装 JDK、设备树编译器、RISC-V 交叉编译器等依赖。Ubuntu Jammy 安装 `python-is-python3`，其他情况安装 `python`。 |
| `apt-install-qemi` | 安装 QEMU、OpenSBI、QEMU 版 U-Boot 和 QEMU 工具。目标名实际拼作 `qemi`。 |
| `update` | 拉取主仓库更新，删除补丁标记，同步并递归初始化、强制更新子模块。 |
| `update-submodules` | 删除补丁标记，同步并递归初始化、强制更新子模块。 |
| `clean-submodules` | 递归对子模块运行 `git clean -xfdq`，删除未跟踪及被忽略的文件和目录，再删除补丁标记。 |
| `clean-sbt` | 删除当前用户的 `~/.cache`、`~/.config/jgit`、`~/.ivy2` 和 `~/.sbt`，其中 `~/.cache` 是整个用户缓存目录。 |
| `clean-boom` | 删除 `workspace/patch-*-done` 和固定的 `workspace/Rocket64x1`，后者与传入的 `CONFIG` 无关。 |
| `clean` | 删除补丁标记，清理子模块中的未跟踪及忽略文件，再删除 `debian-riscv64`、SBT 构建输出和 `vhdl-wrapper/bin`。 |

`update` 和 `update-submodules` 支持 `SKIP_SOFT=1`、`yes` 或 `true`，用于跳过 `u-boot`、`linux-stable` 和 `opensbi` 的子模块更新。

## 下载资源

| 目标 | 执行效果 |
| --- | --- |
| `workspace/gcc/tools.tar.gz` | 从项目的 GitHub Release 下载裸机 RISC-V 工具链压缩包。 |
| `workspace/gcc/riscv` | 把工具链解压到 `workspace/gcc` 并更新时间戳，供 Boot ROM 构建使用。 |
| `debian-riscv64/initrd` | 下载预制的 Debian RISC-V initrd。 |
| `debian-riscv64/rootfs.tar.gz` | 下载预制的 Debian RISC-V 根文件系统压缩包。 |

## Linux、U-Boot 和 OpenSBI

板级 Linux、U-Boot 和 OpenSBI 默认使用 `/opt/riscv-toolchain/bin/riscv64-unknown-linux-gnu-` 交叉编译工具链。

| 目标 | 执行效果 |
| --- | --- |
| `linux` | 构建板上使用的 RISC-V Linux 内核 `Image`。 |
| `workspace/patch-linux-done` | 检查并应用 Linux 补丁，复制 FPGA 网卡、SD 控制器和串口驱动，写入内核 `.config`，创建完成标记。 |
| `linux-stable/arch/riscv/boot/Image` | 在 `linux-stable` 中执行 `oldconfig` 和 `all`，交叉编译 RISC-V 内核。 |
| `u-boot` | 构建板级 `u-boot/u-boot-nodtb.bin`。 |
| `u-boot/configs/vivado_riscv64_defconfig` | 复制板级默认配置。`ROOTFS=NFS` 时根据 `ROOTFS_URL` 追加 NFS 启动参数，否则在 `JTAG_BOOT=1` 时追加使用 ramdisk 的启动参数。 |
| `workspace/patch-u-boot-done` | 检查并应用 U-Boot 补丁，复制板级源码和配置头文件，创建完成标记。 |
| `u-boot/u-boot-nodtb.bin` | 配置并交叉编译 `vivado_riscv64` 版 U-Boot，输出不含内嵌设备树的二进制。 |
| `u-boot-qemu` | 在 `qemu/u-boot` 准备 U-Boot `v2022.01`，使用 `qemu-riscv64_smode_defconfig` 编译。 |
| `bootloader` | 生成板上使用的 `workspace/boot.elf`。 |
| `opensbi/build/platform/vivado-risc-v/firmware/fw_payload.elf` | 复制 OpenSBI 板级平台文件，把板级 U-Boot 二进制作为 payload 编入固件。 |
| `workspace/boot.elf` | 复制生成的 OpenSBI `fw_payload.elf`，作为板级启动文件。 |
| `opensbi-qemu` | 在 `qemu/opensbi` 准备并清理源码，按 `generic` 平台编译，以 `qemu/u-boot/u-boot.bin` 作为 payload。规则未声明对 `u-boot-qemu` 的依赖。 |

## Chisel、设备树和 HDL

| 目标 | 执行效果 |
| --- | --- |
| `workspace/patch-hdl-done` | 检查并应用 Ethernet、Rocket Chip、BOOM 和 SiFive Cache 补丁，创建完成标记。 |
| `workspace/<CONFIG>/system.dts` | 用 SBT 运行 Chisel 生成器，提取当前 SoC 配置的基础设备树。 |
| `workspace/<CONFIG>/system-<BOARD>/RocketSystem.fir` | 合入板级设备树片段，调整内存、时钟和可选网络参数，编译 Boot ROM，再运行 Chisel 生成器产出板级 FIRRTL 并执行 `sbt assembly`。板级设备树另存为 `system-<BOARD>.dts`。 |
| `workspace/<CONFIG>/system-<BOARD>.v` | 用 `firtool` 将 FIRRTL 和注解转换为 Verilog。当前 `firtool` 路径写死在 Makefile 的 `FIRRTL` 变量中。 |
| `workspace/<CONFIG>/rocket.vhdl` | 编译 Java 封装生成器，读取 SoC 的 Verilog 并生成 Vivado 使用的 VHDL 封装。 |
| `sbt` | 在仓库根目录启动 SBT。 |
| `rocket-sbt` | 在 `rocket-chip/` 启动 SBT。 |

## Vivado 工程、比特流和上板

| 目标 | 执行效果 |
| --- | --- |
| `workspace/<CONFIG>/system-<BOARD>.tcl` | 将生成的 `.v` 复制为 `.sv`，把板卡、FPGA 器件、SoC 配置、时钟和内存参数写入 Tcl，并引用根目录的 `vivado.tcl`。 |
| `vivado-tcl` | 生成上述 Tcl 脚本及其 HDL 前置产物。 |
| `$(proj_time)` | 对应 Vivado 工程目录的 `timestamp.txt`。目录不存在时，运行批处理 Tcl 创建工程。目录已存在时，只更新时间戳。 |
| `vivado-project` | 通过 `$(proj_time)` 准备 Vivado 工程。 |
| `$(synthesis)` | 打开工程，更新源码编译顺序，重跑 `synth_1`，生成 `riscv_wrapper.dcp` 并检查日志中的 `ERROR:`。 |
| `$(bitstream)` | 重跑 `impl_1` 至 `write_bitstream`，生成默认名为 `riscv_wrapper.bit` 的比特流并检查日志中的 `ERROR:`。 |
| `$(cfgmem_file)`、`$(prm_file)` | 用 `write_cfgmem` 生成 Flash 镜像和配套的 `.prm`。默认镜像格式为 `.mcs`。板卡设置 `CFG_BOOT` 时，规则还依赖并打包 `workspace/boot.elf`。 |
| `bitstream` | 构建 FPGA `.bit` 和 Flash 配置镜像。 |
| `flash` | 准备 Flash 镜像及 `.prm`，通过 XSDB 设置 JTAG 频率，再通过 Vivado 硬件服务器烧写板载配置 Flash。 |
| `debian-riscv64/ramdisk` | 先准备 initrd。`ROOTFS=NFS` 时创建 32 字节的全零占位文件，否则在 `JTAG_BOOT=1` 时用 `mkimage` 封装 initrd。两项条件均不满足时，规则报错退出。 |
| `jtag-boot` | 准备 `.bit`、Linux `Image`、ramdisk 和 `boot.elf`，通过 XSDB 配置 FPGA、下载启动文件并继续运行处理器。 |
| `vivado-gui` | 准备 Vivado 工程，再用图形界面打开 `.xpr`。 |

`.PHONY` 将 `linux`、`u-boot`、`sbt`、`rocket-sbt`、`vivado-tcl`、`vivado-project`、`vivado-gui` 和 `bitstream` 声明为命令入口，避免同名文件或目录影响目标判断。
