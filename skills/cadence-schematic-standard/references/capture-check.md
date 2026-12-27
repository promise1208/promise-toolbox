# Capture 16.6 等价重绘检查

## 基线

1. 记录原理图、OLB、现有网表、PCB 的版本、路径和哈希。若工程有多个版本，先按位号、PCB Footprint、网络和板内缓存核实目标。OPJ 可能仍指向旧工程的输出路径，使用独立副本和明确的导出目录。
2. 从原 DSN 重新导出基线，将每个物理位号、数值、原理图符号、PCB Footprint、脚号、网络和 NC 状态列入表。不要用历史 PST 代替当前原理图，除非已比对。核对新设计使用的封装在目标 PSMPATH 可用。
3. 将分区、标签、标题栏及目录做成同一份页面清单，供 DSN 和 PDF 共用。工作脚本、日志和 CAD 临时文件留在隔离目录。基线不参与覆盖保存。

## 原生文件操作要点

- Capture 工程的电气连接依赖真正的导线、引脚热点、节点、电源符号和跨页端口。网名文字、箭头图形和注释框仅用于阅读。跨页信号用同名 Off-Page Connector，供电使用一致的 Global 符号。实测将某页的电源符号改为同名跨页端口会在 PST 中生成带后缀的另一条网络。
- 同一平面 schematic 可新建多张页面。使用 Dbo API 时先在副本复制实例，保留原始器件缓存和属性。可用 NewPlacedInst 的来源实例重载，旋转后按 GetOffsetHotSpot 对齐，避免把符号局部坐标当成实际脚位。核查位号和 Value 的显示属性。新图纸使用原设计的栅格，偏离栅格的原符号引脚单独处理。
- 在本机 16.6 中，A3 横向可由 SetPageSizeInfo 420000 297000 2540 1 获得，读回为 1653 × 1169 个图纸单位。图形文字 NewGraphicCommentTextInst 的矩形边界需使用目标坐标。显示位置要读回底层 DboCommentText 的位置和边界。新建中文文字时验证保存重开后的实际字符。
- 分页复制后分别保存各页面、schematic 和 DSN。退出并用新进程重开，读取全部页面、引脚和所属网络，再保存副本。在测试设计中，第一次直接生成 PST 可能只导出部分页面。仅凭实例数量或页面显示正常不能确定连接完整。
- 不要覆盖原位号、重置器件属性、合并地网、自动更换封装或把相同板上的同名元件视作一定等价。原图中未命名网络若有自动生成的名称，等价重绘时尽可能保留。若必须改名，要列出完整别名表并对照节点集合人工确认。

## 验证

用相同安装版本、相同 allegro.cfg、相同名称长度生成两套独立 PST。可通过 Tools → Create Netlist → PCB Editor，或在各自工作目录中使用已验证的 Capture 工具。下面的名称长度 31 来自示例项目，其他工程跟随基线。确保目标文件夹存在，脚本执行时检查退出码和日志。

```powershell
& "$captureDir/pstswp.exe" -pst -d "$project/FOC.DSN" -n "$project/allegro" -c "$project/allegro.cfg" -v 3 -l 31
py "$skill/scripts/compare_pst.py" "$baseline/allegro" "$project/allegro" --json "$work/comparison.json"
```

[比较脚本](../scripts/compare_pst.py) 对两套 pstchip.dat、pstxprt.dat、pstxnet.dat 做保守比较。适用范围为常见 Capture 16.6 平面单单元、显式编号、所有物理脚均列入 PST 的设计。按位号对照器件定义和逐脚网络，忽略生成时间、页面新对象 ID 和网络列举次序。输出 0 表示匹配，1 表示有差异，2 表示解析失败或输入不适用。报告路径必须是新文件。两次导出如果都遗漏同一页，比较仍可能相同。另从 DSN 直接读取所有页面、实例和物理脚，核对导出覆盖率。脚本不检查每个实例的所有自定义属性，也不替代板级 DRC。多单元、层次复用、引脚交换等情况需要使用原生工具另核。

在 PCB 副本中用 netrev 启用缺失封装报错，核查错误、警告、ECO、未布线、短路及放置 DRC。示例命令在独立工作目录运行，源板与输出板使用不同文件名。

```powershell
& "$pcbBin/netrev.exe" '-$' -e -i "$project/allegro" -y 1 "$work/base.brd" "$work/test.brd"
& "$pcbBin/dbdoctor.exe" -drc "$work/test.brd"
& "$pcbBin/report.exe" -v sum "$work/test.brd" "$work/summary.txt"
& "$pcbBin/report.exe" -v drc "$work/test.brd" "$work/drc.txt"
& "$pcbBin/report.exe" -v drc_shorts "$work/test.brd" "$work/shorts.txt"
```

对照原板的报错对象和类型，区分已有问题与新增问题。电路等价、可导入、布线完整、装配合格和上电正常分别给出结论。最后重新检查原工程哈希。

Dbo 方法可对照 [OrCAD Capture Tcl/Tk Extensions](https://www.ema-eda.com/wp-content/uploads/files/resources/files/OrCAD_Capture_TclTk_Extensions.pdf) 的 DboSchematic、DboPage、DboWire 章节。可用重载随版本变化，调用前在副本验证。
