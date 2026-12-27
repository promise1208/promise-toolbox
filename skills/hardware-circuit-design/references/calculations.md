# 外围参数一阶复算

在本技能目录运行 Python 3 标准库脚本。先复制[示例输入](cases.json)到项目计算目录，按本项目数据修改，将来源、温度、测试条件和假设另记入设计依据表。

```powershell
py -X utf8 scripts/peripheral_checks.py references/cases.json
```

输入为非空 JSON 数组，每项只含唯一的 `name`、模型 `kind` 和完整的 `params`。各模型字段见示例，不能漏填。用 V、A、Ω、F、H、Hz、s、W、°C、C（电荷）表示实际数值。1% 写作 `0.01`，10 mΩ 写作 `0.01`，8 pF 写作 `8e-12`。脚本不能识别数值本身的量级误填，代入前做单位检查。每个算例单独运行公式，跨算例传值要手动更新。

输出 `result` 和 `flags`。退出码 0 表示计算完成且指定窗口内没有负裕量，1 表示至少一项负裕量，2 表示输入或模型条件有误、整批无效。零裕量也要复核，浮点边界以未舍入的实际参数核实。空列表只反映已计算的限制项。以下为互相独立的教学工况，前两项展示如何传递源阻抗。

## 分压与 ADC

- `divider` 令 A 为上臂，B 为下臂。以流出节点为正，`V = (Vin − I·A)·B/(A+B)`。输入端点、独立电阻容差与 ±泄漏电流取所有组合。`rth_max_ohm` 为两臂各取最大值时的并联阻抗。`limit_min_v` 和 `limit_max_v` 填目标允许窗口。只适用于直流、高阻负载和有界泄漏，另核固定负载、输入浪涌、单阻耐压与耗散。
- `adc` 假设满量程阶跃、单极点建立到 ½ LSB，`t = (bits+1)·ln(2)·(Rsource+Rseries+Rswitch)·Csample`。`available_s` 填实际采集时间。示例分压为 18–30 V、100 kΩ/10 kΩ、各 1%、±1 µA，算得 1.598–2.786 V。将最大等效源阻抗向上取整为 9182 Ω，另串 100 Ω，开关 1 kΩ、采样电容 8 pF、12 位，至少需要约 0.741 µs。外接储能电容、多路切换、驱动放大器和实际转换器约束需另核。参阅 [ST AN2834](https://www.st.com/resource/en/application_note/an2834-how-to-optimize-the-adc-accuracy-in-the-stm32-mcus-stmicroelectronics.pdf#page=44) 和 [TI SPRACT6A](https://www.ti.com/lit/an/spract6a/spract6a.pdf)。

## 电流采样

`shunt` 使用 `Vout = Vbias + (I·R ± Vos)·G` 取端点，`Pmax = Irms²·Rmax`。`offset_v` 是输入端失调绝对值上界，`bias_v` 是输出端固定偏置，偏置若有误差需分两组复算。`i_min_a` 和 `i_max_a` 是带符号的量程边界，`rms_a` 是该范围内需校核的最坏持续有效值。窗口取放大器实际输出与后级有效范围的交集，另核共模、带宽、输入极限和热降额。参考 [TI SLYT810A](https://www.ti.com/lit/an/slyt810a/slyt810a.pdf#page=3) 和 [TI SBAA460](https://www.ti.com/lit/ab/sbaa460/sbaa460.pdf)。

示例借用 [INA180A1 数据手册](https://www.ti.com/lit/ds/symlink/ina180.pdf#page=1) 的 20 V/V 档，作低侧单向计算演示。假设 1–10 A、10 mΩ ±1%、增益误差 ±1%、输入失调 ±150 µV、偏置 0 V，得到 0.19305–2.04323 V。按连续 10 A 校核分流器耗散上界 1.01 W。此处 0–3.3 V 仅代表理想 ADC 窗口。需按实际温度与共模核对失调、增益、线性输出摆幅和电阻端温，不能据此直接定料。

## 稳压与驱动

- `buck` 理想稳态 CCM，`ΔIpp = Vo·(1−Vo/Vin,max)/(Lmin·fmin)`，`Ipk = Iload + ΔIpp/2`。电感取偏置和温度下的下限。`peak_limit_a` 填同一峰值定义下电感允许值与芯片限值的保守下界。示例约 0.360 A 峰峰值、2.180 A 峰值。另核低输入、限流方式、瞬态、启动与环路。参阅 [TI SLVA477C](https://www.ti.com/lit/an/slva477c/slva477c.pdf)。
- `ldo` 最小压差裕量 `Vin,min−Vout,max−Vdrop,max`。稳压状态下 `P = (Vin,max−Vout,min)·Iload + Vin,max·Ignd`，`Tj ≈ Ta + P·θJA`。采用相同工况下地脚电流上界，`junction_limit_c` 填设计温度上限。示例 0.30525 W、约 90.5 °C。板级热阻不匹配时只能做情景比较。参阅 [TI SSZT950](https://www.ti.com/lit/ta/sszt950/sszt950.pdf)。
- `bootstrap` 在高侧最长连续导通期间，`Q = Qgate + Qextra + Idrain·ton`，`Cmin = Q/ΔV`。`extra_coulomb` 包括额外单次消耗，`drain_a` 包括高侧静态电流和泄漏，避免重复计入。`droop_v` 从最低初始电压扣除驱动、UVLO 和必要余量后确定。`effective_f` 填偏压、温度和容差后的下限。示例 52 nC、至少 104 nF。另核最短刷新窗口与充电路径。参阅 [TI SLUA887A](https://www.ti.com/lit/an/slua887a/slua887a.pdf)。

## 晶体

`crystal` 仅用于两端等值外接电容的 Pierce 无源晶体，`C1 = C2 ≈ 2·(CL − Cs)`。`stray_f` 为折算到负载模型中的等效寄生，不能把两脚电容直接相加。示例 12 pF 负载和 3 pF 等效寄生，初选各 18 pF，仍需验证频偏、起振和驱动电平。参阅 [ST AN2867 第 3.3 节](https://www.st.com/resource/en/application_note/an2867-oscillator-design-guide-for-stm8afals-stm32-mcus-and-mpus-stmicroelectronics.pdf#page=12)。
