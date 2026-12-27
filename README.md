# promise-toolbox

> 个人实用工具箱：收录 AI Agent Skills、嵌入式实板/桌面调试工具与硬件 EDA 自动化脚本。
>
> A personal collection of AI Agent skills, embedded/remote debugging utilities, and hardware EDA automation scripts.

## 目录导航 · Contents

| 目录 | 原仓库 | 说明 | License |
| --- | --- | --- | --- |
| [`skills/reviewing-and-testing-code/`](skills/reviewing-and-testing-code/README.md) | [reviewing-and-testing-code](https://github.com/promise1208/reviewing-and-testing-code) | 面向嵌入式 Linux / FreeRTOS / RT-Thread / 裸机固件的软件缺陷审查与验证 Skill | [MIT](skills/reviewing-and-testing-code/LICENSE) |
| [`skills/embedded-board-debug/`](skills/embedded-board-debug/README.md) | [embedded-board-debug](https://github.com/promise1208/embedded-board-debug) | 嵌入式实板调试工作流 Skill（中文版 / English）及 Windows 共享串口服务与终端工具 | [MIT](skills/embedded-board-debug/LICENSE) |
| [`skills/novnc-desktop/`](skills/novnc-desktop/README.md) | [novnc-desktop](https://github.com/promise1208/novnc-desktop) | 面向 AI Agent 的远程 Linux 桌面共享工具，含中文 noVNC 首页补丁与 Agent Skill | [MPL-2.0](skills/novnc-desktop/LICENSE) |
| [`skills/hardware-circuit-design/`](skills/hardware-circuit-design/SKILL.md) | 本仓库 | 从芯片手册和工况出发，计算外围参数、选型、整理 BOM 并核对原理图，附 [ADC 与电流采样示例](skills/hardware-circuit-design/references/worked-example.md) | 未单独声明 |
| [`skills/cadence-166-cis-library/`](skills/cadence-166-cis-library/SKILL.md) | [Cadence_lib](https://github.com/promise1208/Cadence_lib) | Cadence 16.6 元件库、CIS 与 [STEP 模型导入](skills/cadence-166-cis-library/references/step.md) | 未单独声明 |
| [`skills/cadence-schematic-standard/`](skills/cadence-schematic-standard/SKILL.md) | 本仓库 | 多页原理图分区、供电与信号映射、[逐页示例](skills/cadence-schematic-standard/references/sheet-atlas.md)和 Capture PST 等价性检查 | 未单独声明 |
| [`skills/cadence-pcb-design/`](skills/cadence-pcb-design/SKILL.md) | 本仓库 | Allegro 16.6 建板、布局、布线、覆铜和报告核查，附[双层教学板流程](skills/cadence-pcb-design/references/native.md) | 未单独声明 |
| [`scripts/embedded-doc-search/`](scripts/embedded-doc-search/) | 本仓库 | SQLite 嵌入式文档检索与 OCR 工具，支持选择资料目录，文档、索引和工程数据由使用者在仓库外自行管理 | 未单独声明 |
| [`scripts/ad-cadence/`](scripts/ad-cadence/README.md) | [ad_cadence](https://github.com/promise1208/ad_cadence) | Windows 上 Altium Designer (`.PcbDoc`) 与 Cadence Allegro (`.brd`) PCB 双向一键互转脚本 | [MIT](scripts/ad-cadence/LICENSE) |

---

## 快速使用 · Quick Start

### 1. 安装 AI Agent Skills

根据使用的 Agent 客户端，复制对应 skill 目录到 skills 目录即可（以通用 `~/.agents/skills/` 为例）：

```bash
mkdir -p ~/.agents/skills

# 嵌入式软件审查与测试 Skill
cp -r skills/reviewing-and-testing-code ~/.agents/skills/

# 嵌入式实板调试 Skill（按需选择中文版或英文版）
cp -r skills/embedded-board-debug/中文版 ~/.agents/skills/embedded-board-debug
# 或英文版：
# cp -r skills/embedded-board-debug/English ~/.agents/skills/embedded-board-debug

# 硬件电路设计与外围选型
cp -r skills/hardware-circuit-design ~/.agents/skills/

# Cadence 16.6 CIS 库维护与 3D 导入
cp -r skills/cadence-166-cis-library ~/.agents/skills/

# 多页原理图绘制与等价性核对
cp -r skills/cadence-schematic-standard ~/.agents/skills/

# Allegro PCB 设计与验证
cp -r skills/cadence-pcb-design ~/.agents/skills/

# noVNC 桌面共享 Skill
cp -r skills/novnc-desktop/skills/novnc-desktop ~/.agents/skills/
```

Codex CLI 或 Claude Code 用户可将目标目录替换为 `~/.codex/skills/` 或 `~/.claude/skills/`；Windows 共享串口与 noVNC 网页补丁部署详见各自子目录的 `README.md`。

### 2. 使用 PCB 互转脚本（Windows）

进入 [`scripts/ad-cadence/`](scripts/ad-cadence/README.md)，首次使用先安装辅助脚本，再执行转换：

```powershell
cd scripts\ad-cadence
.\Install-Helpers.cmd
.\Convert-PCB.cmd "D:\PCB\main.brd"
```

---

## 许可证 · License

本仓库为多项目合集，各子项目分别遵循其所属目录下的 `LICENSE` 文件（含 `MIT` 与 `MPL-2.0`）。
