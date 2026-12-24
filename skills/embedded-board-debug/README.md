# Embedded Board Debug · 嵌入式实板调试

第三方配套设备与软件 / Third-party hardware and software — **AIC Programmer** · **AIC Burn Tool V4 (4.0.9)**

| 目录 / Directory | 内容 / Contents |
|---|---|
| [中文版](中文版/README.md) | 中文调试 skill，含共享串口和实板调试规划表。 |
| [English](English/README.md) | English debugging skill with shared serial and a board test plan. |
| [共享串口 / Shared Serial](共享串口/README.zh-CN.md) | 可独立安装的 Windows 串口服务和终端。[English setup](共享串口/README.md) |

选择一种语言安装 skill 即可。两版都附带同一套共享串口工具，可以复用电脑上已安装的服务。

Install the skill in your preferred language. Both editions include the same Windows shared serial tools and can reuse an existing service.

## 从规划到实板验收 / From planning to board verification

两版都内置分阶段规划和可选的 Goal 持续调试。单次串口、截图或烧录可直接调用。多阶段任务先确定通过条件，再按问题编号记录复现、修复和复测证据。只有明确要求持久化且满足审批条件时才创建 Goal。

Both editions include staged planning and optional Goal support. Ask for a single operation or track a repair from reproduction through retesting on the board. A new Goal requires an explicit request and any necessary approvals.

- [中文示例与续做说明](中文版/README.md) · `$aic-burn-tool`
- [English examples and resumption](English/README.md) · `$embedded-board-debug`
