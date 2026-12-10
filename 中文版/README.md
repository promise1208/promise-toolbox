# 嵌入式实板调试 · 中文版

第三方配套设备为 **AIC Programmer**（USB 设备报告名），配套软件为 **AIC Burn Tool V4（4.0.9）**。

将本目录中的 `aic-burn-tool` 文件夹复制到 `~/.agents/skills/`。在固件项目中新建 Codex 会话，输入 `$aic-burn-tool` 即可使用。

例如：“用共享串口验证参数页的加号。先记录初始值，模拟点击一次，核对界面数值和下位板应答，把截图和日志放进本轮目录，并更新规划表。”

- [实板调试流程和规划表](aic-burn-tool/SKILL.md)
- [Windows 共享串口安装和使用](aic-burn-tool/scripts/shared-serial/README.zh-CN.md)
- [给新项目增加截图、触摸和复位入口](aic-burn-tool/references/board-porting.md)
- [AIC 开发板烧录](aic-burn-tool/references/aic-flash.md)
