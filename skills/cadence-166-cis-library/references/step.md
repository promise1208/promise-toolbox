# STEP 模型导入与核对

## 1. 确定对象和来源

先定位用户指定的 Cadence 库根目录。用 `05_cis_database/generated/cis_parts.csv` 的 Allegro PCB Footprint 关联 `05_3d_step/mapping.csv`、`05_3d_step/unmatched.csv` 和 `06_released/psm`。一个通用封装可能影响多个料号。先查有无同名模型、已有 STEP 属性或相同 SHA256，保护已有绑定。不要把板卡工程、客户资料、临时输出或依赖复制到技能目录。

按下列顺序选择有来源的模型。

1. 查共享库、用户工程或获准的本地模型库。已有文件按 SHA256 复用。同名不同内容时换唯一名称，保留原文件。
2. KiCad 同时核对 `footprints/*.pretty/*.kicad_mod` 和 `3dmodels/*.3dshapes/*.step`。确认实际引用的 model、offset、scale、rotate 和针脚标号。没有旋转或偏移的顶视参考，通常需要把二维 Y 坐标反号再与 Allegro 比较。
3. 嘉立创或 EasyEDA 先核清厂家全型号、订货后缀及立创 C 编号。可从 EDA 导出 STEP，或通过公开产品数据和 easyeda2kicad 获取。公开组件数据示例为 `https://www.lceda.cn/api/products/C136497/components`。标准版数据一般在 `result.packageDetail.dataStr.shape`，其中 PAD、HOLE、SVGNODE 分别提供焊盘、孔和模型参考。检查有无多个模型、单位或特殊偏移。记录公开料号、模型标题及来源。服务拒绝时停止该途径，使用授权来源。保留作者及许可声明，不把链接能下载当作已获再发布授权。
4. 嘉立创同一商品可能绑定其他型号的通用外形。对照原厂封装图和 STEP 实体实测高度。找不到对应件时保留未绑定并记录原因。仅用于占位的近似模型需显式说明差异和使用范围。

## 2. 用真实几何计算变换

- 用 16.6 的 `axlLoadSymbol("PACKAGE" name)` 从隔离发布路径读取 PSM。保存全部引脚编号、坐标、旋转、焊盘名、孔径、层和图形作为基线。换算 mm 时，mils 乘 0.0254，inches 乘 25.4。EasyEDA 标准版若确认为 10 mil 网格，每单位为 0.254 mm。以已知脚距交叉验证。
- 先将模型引脚按物理功能配对。两端器件看阴极条或正极，IC 看 1 脚和裸露焊盘，插座看卡口和插拔方向，插件看孔数、孔径、定位柱和固定脚。不能只按最近距离匹配对称引脚。检查被动件系列、实际高度和接口方向。需要镜像或缩放才能对上的模型暂停使用。
- 顶装通常枚举 0、90、180、270 度，按 `目标点 = R × 模型点 + 平移` 求平移，并检查各脚偏差和接触面与铜面重叠。原点以 STEP 实体为准。EasyEDA 的 c_origin 和源旋转仅作参考，不能重复施加。记录参考焊盘中心的最大偏差，不能把它当成焊接公差。
- Z 方向使贴片接触面位于板面。通孔以外壳支承面为零，焊针向板下伸出。不能把最底端焊针抬到板面。记录原模型变换前的包围框和变换后高度。
- 例如 MX127 三位端子的模型脚心在 X 为 2.5、7.5、12.5，Y 为 4.1 mm。对齐目标 X 为 −5、0、5，Y 为 0，平移为 −7.5、−4.1、0 mm。不要把向下伸出的 3.5 mm 引脚计入 Z 偏移。TS-1185E 若源定位孔距 1.70、目标 1.80 mm，先核实定位柱尺寸和公差。JPH 三针立贴还要核对两个固定片间距和 1 脚方向。

## 3. 在副本上编译

[stage_step.py](../scripts/stage_step.py) 仅处理当前未绑定的已有封装。运行环境为 Windows、Python 3.10+、Open CASCADE 的 OCP Python 模块（如 cadquery-ocp-novtk）。编译还需要 Cadence SPB 16.6。目标库需有 mapping.csv 表头和 unmatched.csv 分类。16.6 批处理使用无空格的 ASCII 库路径及暂存路径。手工核对完成后，将原始 STEP 以小写唯一文件名放入输入目录，扩展名为 .stp。编写 UTF-8 CSV，每个封装一行，示例如下。示例仅说明格式，实际几何和路径须在目标库复核。

```csv
Footprint,StepFile,Transform,Source,Model,Pins,MaxPadCenterDelta_mm
conn_3p_p500_th,lc_c5188441.stp,"MM,-7.500000,-4.100000,0.000000,0.000,0.000,0.000",EasyEDA,C5188441/CONN-TH_MX127-5.0-03P-GN01-CU-Y-A,3,0
```

Transform 是 MM、XYZ 平移、XYZ 旋转角度。Pins 是原生回读的全部引脚数，含机械脚。无法测量的偏差留空。脚本在独立的新目录中工作，拒绝覆盖已有工作目录或已绑定的封装。下例在技能目录运行，变量请替换为实际位置。

```powershell
$root = 'D:\cadence\lib'
$inputDir = 'D:\cadence\step-input'
$work = Join-Path $env:LOCALAPPDATA ('Temp\dsh\step_' + [guid]::NewGuid().ToString('N'))
py .\scripts\stage_step.py --root $root --plan "$inputDir\plan.csv" --models "$inputDir\models" --work $work --cadence 'D:\Cadence\SPB_16.6'
```

省略 `--work` 时在用户临时目录下的 `dsh` 中生成唯一子目录。指定时使用目标环境允许的独立临时目录。本库固定采用 GXL 产品参数，其他安装按授权使用 `--product`。默认使用 SPB 自带的 Altium_Template1.brd，缺失时用 `--template` 指定空白的 16.6 BRD。脚本在暂存目录复制依赖的 FSM 和 SSM。

省略 `--cadence` 仅检查模型和清单，输出 `preview_rows.csv`。实际编译使用副本的 DRA，设置设计级 `PKGDEF_STEP_FILE` 与 `PKGDEF_STEP_TRANSFORMATION`，运行 `axlCompileSymbol` 和 `axlSaveDesign`，检查 DRC、dbstat、dbdoctor 和属性字符串。全部通过才生成 `verified_rows.csv`。脚本用[原生回读脚本](../scripts/read_step.il)分别启动两个新的 Allegro 进程，隔离装载原版和复编版。核对 STEP 属性、引脚、孔径、常规焊盘层外框和图形段；原 PSM 已有 STEP 属性时停止。该文件只含增量，不能覆盖完整 mapping.csv。脚本不联网、不改目标库、不代替几何判断。

## 4. 回读和发布

1. 若使用暂存脚本，先检查 before、after 中的 pins.txt 和 step.txt。手工操作时，在独立 Allegro 进程从暂存目录重新装载 PSM，PADPATH 使用目标库的 `06_released/pad`，按需带入依赖的 FSM、SSM。核对 `s->prop->PKGDEF_STEP_FILE`、`s->prop->PKGDEF_STEP_TRANSFORMATION`、引脚、孔、铜、开窗及图形与基线。只绑定模型时不应改变二维数据。抽查实体与焊盘叠图，特别检查底部接触面、正负极及开口。
2. 将通过的 .stp 放入 `05_3d_step`，DRA 和 PSM 回到原来的 `03_footprint` 分类目录，PSM 同步至 `06_released/psm`。先保留可回滚基线。按 Footprint 追加到 mapping.csv 并从 unmatched.csv 精确移出同一批；保持未涉及的行。按实际来源核对 RecoveredSource，不能只凭暂存默认值判断历史。同步 `05_cis_database/reports/cis_audit.csv` 的 Model、适用批次表的 StepFile、说明和计数。
3. 在目标库根目录执行下列检查。仅运行 Test-StepLibrary.ps1 不会重新启动 Allegro，须同时做严格实载。

```powershell
Set-Location -LiteralPath $root
& .\01_rules\Test-StepLibrary.ps1
& .\01_rules\Test-CisFootprints.ps1 -Strict
& .\05_cis_database\scripts\Test-LibraryHealth.ps1
```

确认发布数等于绑定数与未绑定数之和、无重复、STEP 哈希正确、原生回读一致、断链为零。汇报封装覆盖和器件覆盖两组数字、暂缓项和近似模型限制。按用户授权提交或推送。清理时仅将本轮确认过的临时目录送入回收站。
