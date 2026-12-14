# 嵌入式实板调试 · 中文版

第三方配套设备为 **AIC Programmer**（USB 设备报告名），配套软件为 **AIC Burn Tool V4（4.0.9）**。

将本目录中的 `aic-burn-tool` 文件夹复制到 `~/.agents/skills/`。在固件项目中新建 Codex 会话，输入 `$aic-burn-tool` 即可使用。

例如：“用共享串口验证参数页的加号。先记录初始值，模拟点击一次，核对界面数值和下位板应答，把截图和日志放进本轮目录，并更新规划表。”

## 分阶段调试与续做

> 用 $aic-burn-tool 排查参数页单击加号偶尔增加两次的问题。先用 Plan 提交方案。我批准后启用 Goal，复现、修复并在实板上复测。连续单击 20 次，每次间隔一秒，每次显示值和下位板应答都应只增加 1。发现目标板不符时停止操作。

调用 Skill 或批准方案本身不会创建 Goal。若无法切换原生 Plan，会说明限制并在当前模式下只读规划。若缺少 Goal 工具，只能在当前轮推进。仅需诊断时可明确要求“只定位原因，不改固件”。

中断后在原会话中提供问题编号或归档位置，例如“接续原 Goal，先核对在板版本和上次烧录结果，从调试规划表的首个未验收项继续”。同一轮复用 `调试规划表.md`，按编号保留失败和复测证据。验收以最终固件上的实测结果为准。

## 操作指南

- [实板调试流程和规划表](aic-burn-tool/SKILL.md)
- [Windows 共享串口安装和使用](aic-burn-tool/scripts/shared-serial/README.zh-CN.md)
- [给新项目增加截图、触摸和复位入口](aic-burn-tool/references/board-porting.md)
- [AIC 开发板烧录](aic-burn-tool/references/aic-flash.md)
