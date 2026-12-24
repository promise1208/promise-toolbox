# reviewing-and-testing-code

嵌入式软件审查与测试 Skill，供支持 Skill 机制的 AI Agent（Codex / Claude Code / OpenCode / Antigravity 等）加载使用。

## 用途

当需要审查、审计或验证涉及以下内容的嵌入式改动时加载本 Skill：

- **系统与平台**：嵌入式 Linux、FreeRTOS、RT-Thread、其他 RTOS、裸机、BSP、HAL、驱动
- **底层机制与并发**：ISR、DMA、cache、信号量、互斥锁、原子操作、共享内存、内存边界、整数溢出、资源耗尽与恢复
- **通信与外设**：GPIO、UART/USART、I2C、SPI/QSPI、CAN/FDCAN、USB、SDIO/SDMMC、以太网/LwIP、MQTT/HTTP/TLS、Wi-Fi、BLE、ADC/DAC、PWM、RTC、看门狗、Flash/NVM、显示与 MIPI 等

## 目录结构

| 路径 | 说明 |
| --- | --- |
| `SKILL.md` | Skill 主入口（触发条件、跨领域检查项与有界验证修复流程） |
| `agents/openai.yaml` | OpenAI Agent 配置 |
| `references/` | 分主题审查参考（`embedded`、`embedded-linux`、`freertos`、`rt-thread`、`bare-metal`、`connectivity`、`gui`、`services`） |

## 安装

将整个仓库目录复制到对应 Agent 的 skills 目录即可：

```bash
# 通用 Agent skills 目录（如 Antigravity / 通用规范）
mkdir -p ~/.agents/skills && cp -r reviewing-and-testing-code ~/.agents/skills/

# Codex CLI
mkdir -p ~/.codex/skills && cp -r reviewing-and-testing-code ~/.codex/skills/

# Claude Code
mkdir -p ~/.claude/skills && cp -r reviewing-and-testing-code ~/.claude/skills/
```

## 使用示例

安装后，在嵌入式代码仓库中直接向 Agent 提出审查或验证请求即可触发，例如：

- “使用 `reviewing-and-testing-code` 对本次 UART DMA 接收驱动修改做只读缺陷审查，重点排查并发竞态和边界溢出。”
- “按 `reviewing-and-testing-code` 流程审计这次 RT-Thread 线程通信与看门狗恢复逻辑改动，并运行主机单元测试。”

## License

[MIT](LICENSE)
