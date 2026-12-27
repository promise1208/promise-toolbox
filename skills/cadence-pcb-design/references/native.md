# Allegro 16.6 原生建板与复核

在独立工作目录执行命令，路径按当前机器设置。先用已安装版本的命令帮助和 SKILL 文档核对参数。示例要求已配置可用的 16.6 PCB Editor，所有路径与下面的临时文件名使用无空格 ASCII。不要从工作目录外载入未知的脚本。

## 对照现有板

1. 复制源板为 `base.brd`，只读记录原件文件散列。对基线和新板分别保存报告，避免后续覆盖 `dangling_lines.rpt`。
2. 准备同一批导出的 `pstchip.dat`、`pstxprt.dat` 和 `pstxnet.dat`。核实 PSMPATH 和 PADPATH 能解析目标版本的封装和焊盘，必要时放入独立工作目录。
3. 按项目环境设置 `$bin` 为安装目录下的 `tools/pcb/bin`，`$pst` 为网表目录的完整路径。每条命令都检查返回码及日志。对照 `netrev.lst` 和 `eco.txt` 的差异，等价验证时检查 ECO 是否为零。

```powershell
& "$bin/netrev.exe" '-$' -e -i $pst -y 1 base.brd checked.brd
& "$bin/dbdoctor.exe" -drc checked.brd
& "$bin/report.exe" -v sum checked.brd summary.txt
& "$bin/report.exe" -v drc checked.brd drc.txt
& "$bin/report.exe" -v drc_shorts checked.brd shorts.txt
py -B -X utf8 "$skill/scripts/check_board.py" summary.txt
```

[检查器](../scripts/check_board.py)适配英文 16.6 汇总。退出码 0 表示所查字段合格，1 表示检查项未过，2 表示输入格式不适用或读取失败。检查 DRC 状态、短路、豁免、悬空、缺失连接、动态铜与放置统计，空板不通过。定位具体问题需打开明细和板图。仅传报告时，pin_check 为 skipped。Unused 单列，须与 NC、未用管脚及机械焊盘逐项核对。示例的端点比对要求无未用脚，复杂项目请用原生工具核对全套网表。

## 双层分压与 RC 教学板

[生成示例网表](../scripts/rc/make_pst.py)按 Capture 格式生成 6 件、12 脚、4 网的教学数据。网表中的来源字段用于选择 16.6 导入方式，未生成 DSN。电路有两个相等的 10 kΩ 分压电阻，后接 100 Ω 串阻与 100 nF 电容。假设输入为低压共地、信号源近似理想、输出空载。实际应用需重核信号源、ADC 建立时间、带宽、容差与保护。

只在空的临时目录运行。以下步骤与[放置和布线脚本](../scripts/rc/place_route.il)配套。`$skill` 为技能根，`$cad` 为 SPB 16.6 安装根，`$library` 指向具有 `06_released` 的库。将 `$env:RC_PSM`、`$env:RC_PAD` 分别设为库中 `06_released/psm` 和 `06_released/pad` 的绝对正斜杠路径。

1. 从 `$cad/share/pcb/translators/altium_proj_template/worklib/top/physical/Altium_Template1.brd` 复制干净模板为 `start.brd`。要求没有置件和预存走线，模板允许无过孔或仅在原点有一个无网过孔。脚本仅针对这个副本移除该过孔。不得在其他板上套用。
2. 从库中复制 `r0603.psm`、`c0603.psm`、`conn_2p_p254_th_v3.psm` 至当前目录。确认坐标均为 mil。电阻两脚相对中心为 ±33，电容为 ±27.598，两脚连接器以 1 脚为原点且 2 脚在 X 正向 100。不同库不能只按文件名替代。
3. 生成网表并执行以下导入与叠层导出。

```powershell
py -B -X utf8 "$skill/scripts/rc/make_pst.py"
& "$bin/netrev.exe" '-$' -e -i "$PWD/netlist" -y 1 start.brd loaded.brd
& "$bin/techfile.exe" -w -i x loaded.brd layers.tcf
```

4. 确认两层铜各 1.2 mil，中间介质为 8 mil。复制 `layers.tcf` 为 `proto.tcf`，只将介质的 `CDS_LAYER_THICKNESS` 数值改为 60.6 mil。技术文件读回后检查总厚 63 mil，即 1.6002 mm。该叠层为演示假设。
5. 拷贝脚本到当前目录。命令行的产品名按实际安装选择。在日志中检查 SKILL 执行错误与保存结果，即使程序返回 0 也要确认输出文件是本次生成的。

```powershell
& "$bin/techfile.exe" -r -i x proto.tcf loaded.brd layout_base.brd
Copy-Item -LiteralPath "$skill/scripts/rc/place_route.il" -Destination .
@('skill load("place_route.il")','exit','fillin no') | Set-Content run.scr -Encoding ascii
& "$bin/allegro.exe" -product Allegro_PCB_Design_GXL -nographic -s run.scr
& "$bin/dbdoctor.exe" -drc ADC_RC_DEMO.brd
& "$bin/report.exe" -v sum ADC_RC_DEMO.brd summary.txt
& "$bin/report.exe" -v drc ADC_RC_DEMO.brd drc.txt
& "$bin/report.exe" -v drc_shorts ADC_RC_DEMO.brd shorts.txt
& "$bin/ipc356_out.exe" -A ADC_RC_DEMO.brd check.ipc
py -B -X utf8 "$skill/scripts/check_board.py" summary.txt --ipc check.ipc --pst netlist/pstxnet.dat
```

6. 确认板框 30.48 × 15.24 mm，顶层信号和地返回，底层一块动态 GND 铜，4 个镀通孔，无独立过孔，6 件 8 条连接全部完成。IPC 与 PST 应有 12 个端点且差异为 0。独立读取报告、板框和网络，不由脚本成功与否推定结果。

可选 IPC 核对仅支持本例的 IPC-D-356A 317/327 记录、短网名、单层级单单元和数字脚号的 PST 子集。遇到长网名别名、特殊脚号、层次设计或不同输出格式，按工程实况使用原生网表及报告复核，不能据此宣称电气等价。
