---
name: cadence-166-cis-library
description: Maintain the personal Cadence SPB 16.6 OrCAD Capture CIS and Allegro PCB library (build native 16.6 padstacks, footprints, schematic symbols from PDF datasheets, import and align STEP 3D models from KiCad or EasyEDA / 嘉立创, rename and recompile via Allegro SKILL, sync 06_released and 32-bit Access MDB/DBC/ODBC, and run full health checks).
---

# Cadence 16.6 CIS Library Maintenance Skill

适用于 [Cadence_lib](https://github.com/promise1208/Cadence_lib) 的 OrCAD Capture CIS 和 Allegro 16.6 库。先确认目标库根目录，读取其中的 `AGENTS.md`。下文的 `01_rules`、`05_cis_database`、`06_released` 等路径均相对目标库。安装在工具箱或全局技能目录时也使用目标库中的规则和脚本。

- 只补 3D 时直接阅读[STEP 导入与对位](references/step.md)，不改 MDB 或新增器件。新建封装时也检查现有模型和缺失清单，按用户要求决定是否绑定。
- 路径表是已验证的 Windows 实例。迁移到其他电脑时先核对 SPB、数据目录和 DSN。技能自身的脚本以 `SKILL.md` 所在目录为起点。

## 一、环境与关键路径

| 组件 | 路径 / 值 |
|---|---|
| Cadence 根目录 | `D:\Cadence\SPB_16.6` |
| Allegro 授权调用参数 | `allegro.exe -product Allegro_PCB_Design_GXL -nographic -s <scr>` |
| 版本检查工具 | `D:\Cadence\SPB_16.6\tools\pcb\bin\dbstat.exe` |
| 完整性检查工具 | `D:\Cadence\SPB_16.6\tools\pcb\bin\dbdoctor.exe -check_only` |
| 几何读取工具（免 License） | `D:\Cadence\SPB_16.6\tools\pcb\bin\extracta.exe` |
| 焊盘依赖提取工具 | `D:\Cadence\SPB_16.6\tools\pcb\bin\dump_libraries.exe -p` |
| 32 位 PowerShell（ODBC） | `C:\Windows\SysWOW64\WindowsPowerShell\v1.0\powershell.exe` |
| 32 位 ODBC DSN | `CadenceParts1660`（指向 `05_cis_database\generated\cadence_parts.mdb`） |
| Capture 配置文件 | `D:\Cadence\SPB_Data\cdssetup\OrCAD_Capture\16.6.0\Capture.ini` |
| Allegro 环境文件 | `D:\Cadence\SPB_Data\pcbenv\env` |

## 二、根据 PDF 数据手册新建器件全流程

### Step 1：提取数据手册关键参数
从 PDF 手册中准确读取并核对（缺关键尺寸时向用户追问，**禁止猜测尺寸**）：
1. **Pinout 表**：Pin Number、Pin Name、电气类型（Input/Output/IO/Power/Passive/NC）、是否分 Part（Multi-section）。
2. **Mechanical Drawing & Recommended Land Pattern**：
   - 单位（统一换算为 `mm`）；
   - 每个引脚焊盘的形状（矩形/圆形/椭圆/圆角矩形）、宽×高、阻焊（Soldermask）与钢网（Pastemask）开窗；
   - 是否含中心散热焊盘（EPAD）及钢网分窗建议；
   - 引脚坐标 `(x, y)`、间距 `pitch`、本体尺寸 `BodyW × BodyH` 及 Pin 1 标识位置。

### Step 2：建立原生 16.6 焊盘（`.pad`）
- 按 `01_rules/Cadence_Library_Rules.md` 命名：
  - 贴片：`smd_{W}x{H}`（单位 0.01 mm，如 `1.00×0.50 mm` -> `smd_100x50`）；
  - 插件：`th_{OD}d{ID}`；过孔：`via_{OD}d{ID}`；机械孔：`npth_{D}` / `mh_{D}`。
- 先查 `06_released/pad/` 是否已有尺寸完全一致的 `.pad`；复用优先。
- 需新建时，通过 Allegro 16.6 SKILL `axlDBCreatePadStack`（在 `allegro.exe -product Allegro_PCB_Design_GXL -nographic` 中运行）创建并保存至 `02_padstack/<smd|through_hole|via|mechanical>/`，同时复制一份到 `06_released/pad/`。
- 验证：`dbstat.exe <pad>` 确认 `<= 16.6`。

### Step 3：建立并编译原生 16.6 PCB 封装（`.dra` + `.psm`）
- 复制并参数化修改模板 `05_cis_database/tools/New-FootprintTemplate.il`：
  - 使用 `axlDBCreatePin` 按手册坐标放置全部引脚（确保 Pin Number 与 Pinout 100% 一致）；
  - 在 `PACKAGE GEOMETRY/SILKSCREEN_TOP` 绘制丝印框（**不压焊盘**）和 Pin 1 圆点/倒角；
  - 在 `PACKAGE GEOMETRY/ASSEMBLY_TOP` 绘制装配框；
  - 在 `PACKAGE GEOMETRY/PLACE_BOUND_TOP` 绘制占位框；
  - 在 `REF DES/SILKSCREEN_TOP` 与 `REF DES/ASSEMBLY_TOP` 放置 `REF*` 占位文本；
  - 执行 `axlCompileSymbol(?symbol "<abs_path_to_psm>" ?type "package" ?silent t)` 编译 `.psm`，并 `axlSaveDesign(?design "<abs_path_to_dra>" ?noConfirm t)` 保存 `.dra`。
- **Allegro 16.6 坑点**：
  - `axlOpenDesign` 不支持 `?noShow t`；
  - `axlCompileSymbol` 必须显式传 `?type "package"`；
  - 工作目录放到临时目录（如 `%LOCALAPPDATA%\Temp\dsh\`），防止 `.log`/`.jrl` 污染库目录。
- 验收：
  1. `dbstat.exe` 确认 `.dra` / `.psm` 均 `<= 16.6`；
  2. `dbdoctor.exe -check_only <psm>` 确认 `0 warnings, 0 errors detected`；
  3. `dump_libraries.exe -p <dra>` 确认所有引用焊盘均存在于 `06_released/pad/`；
  4. 复制 `.psm` 到 `06_released/psm/`，并运行 `01_rules/Update-CadenceLibraryPath.ps1`。

### Step 4：创建/更新 OrCAD Capture 原理图符号（`.olb`）
- 按类别放入对应库（`04_capture_symbol/`）：
  - `passive.olb` / `discrete.olb` / `connector.olb` / `ic_power.olb` / `memory.olb` / `module.olb` / `soc.olb`
- 必要属性：
  - `Part Reference`（如 `U?`、`J?`、`R?`、`C?`）
  - `Value`
  - `PCB Footprint`（填写小写 `.psm` 基名，**不带扩展名**）
- 同步复制到 `06_released/olb/`；可用 `05_cis_database/tools/enumerate_olb.tcl` 枚举核对符号名、引脚数与 `PCB Footprint`。

### Step 5：同步 CIS 数据库与全库体检
1. 编辑 `05_cis_database/generated/cis_parts.csv` 新增或更新记录（确保 `(Category, logical PartName)` 唯一，阻容感不入库具体数值细分项；`Status=Verified` 必须对应 `06_released/psm/` 中真实存在的封装名）。
2. **确认 `Capture.exe` 未打开数据库**（无 `cadence_parts.ldb`）。
3. 重建 `.mdb` / `.dbc` 并校验 32 位 ODBC DSN：
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File ".\05_cis_database\scripts\New-CisDatabase.ps1" `
     -ManifestPath ".\05_cis_database\generated\cis_parts.csv" `
     -OutputDirectory ".\05_cis_database\generated" -RegisterDsn
   ```
4. 执行全库体检脚本：
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File ".\05_cis_database\scripts\Test-LibraryHealth.ps1"
   ```

### Step 6　同步 3D 清单并复测

对照 [STEP 导入与对位](references/step.md) 更新已绑定和未绑定清单。保留每个封装的唯一分类。核对 PSM 副本、受影响的 CIS 报表、三维模型来源和校验值。在目标库根目录运行 `01_rules/Test-CisFootprints.ps1 -Strict` 及 `05_cis_database/scripts/Test-LibraryHealth.ps1`，检查装载数、断链、STEP 回读和活动封装层检查结果。

## 三、批量重命名封装标准流程
1. 用 `extracta.exe`（免 License）提取封装真实引脚数、间距、尺寸、安装方式与焊盘形状（注意 `J!` 行单位字段索引为 8，0-based：`mils` × `0.0254`、`inches` × `25.4`、`microns` × `0.001`）。
2. 按 `AGENTS.md` 命名规则生成包含 `OldName,StandardName,Category,RenameStatus,HasDra,PinCount,MountType,MinPitch_mm,DraPath,PsmPath` 的 CSV。
3. 先 `-DryRun` 预览，再 `-Execute` 重编译：
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File ".\05_cis_database\scripts\Invoke-FootprintStandardRename.ps1" -MappingCsv "<csv>" -DryRun
   powershell -NoProfile -ExecutionPolicy Bypass -File ".\05_cis_database\scripts\Invoke-FootprintStandardRename.ps1" -MappingCsv "<csv>" -Execute
   ```

## 四、常见排障速查
- **`allegro.exe` 报 `No licenses available`**：加上 `-product Allegro_PCB_Design_GXL` 参数重试。
- **`New-CisDatabase.ps1` 报文件被占用**：关闭 `Capture.exe`，确认没有其他程序在使用库，等待 `cadence_parts.ldb` 消失。
- **ODBC 查询报 `IM002`**：确认使用 32 位 PowerShell（`SysWOW64\WindowsPowerShell\v1.0\powershell.exe`）且未在受限沙箱中运行。
- **需要回滚误删文件**：按目标库规则使用 Windows 回收站。需要从 Git 恢复时先将指定版本提取到隔离目录比对，保护未提交改动。
