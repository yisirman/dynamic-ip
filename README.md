# Dynamic IP Monitor

Monitor the machine's public IP address and send alerts to DingTalk, Feishu,
or WeCom when the IP changes.

## Features

- Poll public IP providers at a configurable interval
- Persist the last known IP in a local state file
- Send change alerts to DingTalk, Feishu, and/or WeCom group bots
- Support both one-shot mode and long-running monitor mode
- Support a dedicated webhook connectivity test mode
- Use only Python standard library, no extra dependency required

## Files

- `dynamic_ip_monitor.py`: main program
- `config.example.json`: example configuration
- `.ip_state.json`: runtime state file generated automatically

## Quick Start

1. Copy the example config:

   ```bash
   cp config.example.json config.json
   ```

2. Edit `config.json` and fill in at least one webhook:

   - `dingtalk.webhook`
   - `dingtalk.secret` if your DingTalk bot enabled signing
   - `feishu.webhook`
   - `feishu.secret` if your Feishu bot enabled signing
   - `wecom.webhook`

3. Run one check:

   ```bash
   python3 dynamic_ip_monitor.py --config config.json --once
   ```

4. Run continuously:

   ```bash
   python3 dynamic_ip_monitor.py --config config.json
   ```

   Stop the foreground process with:

   ```bash
   Ctrl + C
   ```

5. Send a test notification without waiting for IP changes:

   ```bash
   python3 dynamic_ip_monitor.py --config config.json --test-notify
   ```

## Config Reference

```json
{
  "interval_seconds": 60,
  "request_timeout_seconds": 8,
  "state_file": ".ip_state.json",
  "notify_on_bootstrap": false,
  "notify_on_error": false,
  "ip_providers": [
    "https://api.ipify.org",
    "https://ifconfig.me/ip",
    "https://ipv4.icanhazip.com",
    "https://4.ipw.cn",
    "https://myip.ipip.net",
    "http://4.ipw.cn"
  ],
  "dingtalk": {
    "enabled": true,
    "webhook": "https://oapi.dingtalk.com/robot/send?access_token=xxx",
    "secret": "SECxxx"
  },
  "feishu": {
    "enabled": true,
    "webhook": "https://open.feishu.cn/open-apis/bot/v2/hook/xxx",
    "secret": ""
  },
  "wecom": {
    "enabled": true,
    "webhook": "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=xxx"
  }
}
```

## Behavior Notes

- On the first run, the current IP is written into the state file.
- No alert is sent on the first run unless `notify_on_bootstrap` is `true`.
- On later runs, alerts are sent only when the public IP actually changes.
- If `notify_on_error` is `true`, the program also sends an alert when a monitor
  cycle fails.
- `--test-notify` sends a test message with the current public IP to verify webhook connectivity.

## Recommended Deployment

For simple deployment, you can:

- Run it in a terminal session with `tmux` / `screen`
- Configure `launchd`, `systemd`, or cron to run `--once` periodically
- Run it as a Docker container with a mounted config and state file

If you prefer a stateless scheduled mode, run:

```bash
python3 dynamic_ip_monitor.py --config /absolute/path/config.json --once
```

## Docker

Build the image:

```bash
docker build -t dynamic-ip-monitor .
```

Run it:

```bash
mkdir -p data
cp config.example.json data/config.json
docker run -d \
  --name dynamic-ip-monitor \
  --restart unless-stopped \
  -v $(pwd)/data:/data \
  dynamic-ip-monitor
```

Stop the container:

```bash
docker stop dynamic-ip-monitor
```

Or use the example compose file:

```bash
cp docker-compose.example.yml docker-compose.yml
mkdir -p data
cp config.example.json data/config.json
docker compose up -d --build
```

## launchd

An example plist is provided in `com.example.dynamic-ip-monitor.plist`.

Suggested steps on macOS:

1. Replace all `/ABSOLUTE/PATH/TO/...` placeholders.
2. Create the log directory, for example `mkdir -p ./logs`.
3. Copy the plist into `~/Library/LaunchAgents/`.
4. Load it with:

   ```bash
   launchctl load ~/Library/LaunchAgents/com.example.dynamic-ip-monitor.plist
   ```

5. Start or restart it with:

   ```bash
   launchctl kickstart -k gui/$(id -u)/com.example.dynamic-ip-monitor
   ```

6. Stop it with:

   ```bash
   launchctl unload ~/Library/LaunchAgents/com.example.dynamic-ip-monitor.plist
   ```

## Webhook Signing

- DingTalk signing is implemented by appending `timestamp` and `sign` to the
  webhook URL when `secret` is configured.
- Feishu signing is implemented by adding `timestamp` and `sign` fields into
  the JSON body when `secret` is configured.
- WeCom uses the group robot webhook directly through the configured `key`
  embedded in the webhook URL.

These implementations were aligned with the official DingTalk and Feishu custom
bot signing docs as verified on 2026-05-27.

---

## 中文说明

这是一个用于监听本机公网 IP 变化并发送群消息告警的小工具，支持：

- 钉钉群机器人
- 飞书群机器人
- 企业微信机器人

当程序检测到公网 IP 与上一次记录不一致时，会自动发送告警消息。

## 功能特性

- 支持按固定时间间隔轮询公网 IP
- 支持多公网 IP 查询服务自动兜底
- 本地保存最近一次 IP 状态，避免重复告警
- 支持单次执行和常驻运行两种模式
- 支持发送测试消息验证 webhook 是否可用
- 仅使用 Python 标准库，无需安装第三方依赖

## 项目文件

- `dynamic_ip_monitor.py`：主程序
- `config.example.json`：配置示例
- `docker-compose.example.yml`：Docker Compose 示例
- `com.example.dynamic-ip-monitor.plist`：macOS `launchd` 示例
- `.ip_state.json`：运行时状态文件，程序首次运行后自动生成

## 快速开始

1. 复制配置文件：

   ```bash
   cp config.example.json config.json
   ```

2. 修改 `config.json`，至少配置一种通知渠道：

   - `dingtalk.webhook`
   - `dingtalk.secret`
     如果钉钉机器人开启了加签校验，就填写对应密钥
   - `feishu.webhook`
   - `feishu.secret`
     如果飞书机器人开启了签名校验，就填写对应密钥
   - `wecom.webhook`

3. 单次执行检查：

   ```bash
   python3 dynamic_ip_monitor.py --config config.json --once
   ```

4. 常驻运行监听：

   ```bash
   python3 dynamic_ip_monitor.py --config config.json
   ```

   停止前台常驻进程：

   ```bash
   Ctrl + C
   ```

5. 发送一条测试通知，验证 webhook 是否能正常收到消息：

   ```bash
   python3 dynamic_ip_monitor.py --config config.json --test-notify
   ```

## 配置说明

配置示例：

```json
{
  "interval_seconds": 60,
  "request_timeout_seconds": 8,
  "state_file": ".ip_state.json",
  "notify_on_bootstrap": false,
  "notify_on_error": false,
  "ip_providers": [
    "https://api.ipify.org",
    "https://ifconfig.me/ip",
    "https://ipv4.icanhazip.com",
    "https://4.ipw.cn",
    "https://myip.ipip.net",
    "http://4.ipw.cn"
  ],
  "dingtalk": {
    "enabled": true,
    "webhook": "https://oapi.dingtalk.com/robot/send?access_token=xxx",
    "secret": "SECxxx"
  },
  "feishu": {
    "enabled": true,
    "webhook": "https://open.feishu.cn/open-apis/bot/v2/hook/xxx",
    "secret": ""
  },
  "wecom": {
    "enabled": true,
    "webhook": "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=xxx"
  }
}
```

字段说明：

- `interval_seconds`
  轮询间隔，单位秒，最小会按 5 秒处理
- `request_timeout_seconds`
  HTTP 请求超时时间，单位秒
- `state_file`
  本地状态文件路径，用于保存最近一次公网 IP
- `notify_on_bootstrap`
  首次初始化状态文件时是否发送通知
- `notify_on_error`
  检测公网 IP 或发送通知失败时，是否额外推送错误告警
- `ip_providers`
  公网 IP 查询地址列表，程序会按顺序尝试
  如果你的网络访问国外站点不稳定，建议把国内可访问的查询源放前面

## 运行行为

- 第一次运行时，程序会把当前公网 IP 写入状态文件
- 默认第一次不会发告警，除非把 `notify_on_bootstrap` 设为 `true`
- 后续只有在公网 IP 真正发生变化时才会发送告警
- 如果开启 `notify_on_error`，每次检测异常时也会推送错误消息
- `--test-notify` 不依赖真实 IP 变化，但会实时查询当前公网 IP 并发送测试消息

## 推荐部署方式

你可以根据使用场景选择：

- 终端里直接常驻运行，适合临时使用
- 用 `cron`、`systemd`、`launchd` 定时执行 `--once`
- 用 Docker 持续运行，适合 NAS、服务器、家庭网关场景

如果你更偏向“定时任务”模式，可以这样执行：

```bash
python3 dynamic_ip_monitor.py --config /absolute/path/config.json --once
```

## Docker 部署

构建镜像：

```bash
docker build -t dynamic-ip-monitor .
```

运行容器：

```bash
mkdir -p data
cp config.example.json data/config.json
docker run -d \
  --name dynamic-ip-monitor \
  --restart unless-stopped \
  -v $(pwd)/data:/data \
  dynamic-ip-monitor
```

停止容器：

```bash
docker stop dynamic-ip-monitor
```

或者使用 Compose：

```bash
cp docker-compose.example.yml docker-compose.yml
mkdir -p data
cp config.example.json data/config.json
docker compose up -d --build
```

说明：

- `data/config.json` 是容器内读取的配置文件
- `data/.ip_state.json` 会在运行后自动生成
- 如果你修改了配置，重启容器即可生效

## macOS launchd 部署

项目里提供了示例文件 `com.example.dynamic-ip-monitor.plist`。

建议步骤：

1. 把示例文件中的 `/ABSOLUTE/PATH/TO/...` 全部替换成你本机的真实绝对路径
2. 创建日志目录：

   ```bash
   mkdir -p ./logs
   ```

3. 把 plist 放到 `~/Library/LaunchAgents/`
4. 加载服务：

   ```bash
   launchctl load ~/Library/LaunchAgents/com.example.dynamic-ip-monitor.plist
   ```

5. 启动或重启服务：

   ```bash
   launchctl kickstart -k gui/$(id -u)/com.example.dynamic-ip-monitor
   ```

6. 卸载服务：

   ```bash
   launchctl unload ~/Library/LaunchAgents/com.example.dynamic-ip-monitor.plist
   ```

## 签名与通知说明

- 钉钉机器人：
  如果配置了 `secret`，程序会自动在 webhook 上追加 `timestamp` 和 `sign`
- 飞书机器人：
  如果配置了 `secret`，程序会自动在请求体中附加 `timestamp` 和 `sign`
- 企业微信机器人：
  直接使用 webhook 地址发送文本消息

## 常用命令

单次检查：

```bash
python3 dynamic_ip_monitor.py --config config.json --once
```

常驻监听：

```bash
python3 dynamic_ip_monitor.py --config config.json
```

发送测试消息：

```bash
python3 dynamic_ip_monitor.py --config config.json --test-notify
```

开启详细日志：

```bash
python3 dynamic_ip_monitor.py --config config.json --verbose
```

## 常见问题

飞书返回下面这类错误：

```text
sign match fail or timestamp is not within one hour from current time
```

通常有两个原因：

- `feishu.secret` 复制时带了前后空格或换行
- 本机系统时间不准确，和飞书服务器时间相差超过 1 小时

排查建议：

1. 重新检查 `config.json` 里的 `feishu.secret` 是否完整且无多余空白
2. 确认本机当前系统时间是否正确
3. 保存配置后重新执行：

   ```bash
   python3 dynamic_ip_monitor.py --config config.json --test-notify --verbose
   ```

公网 IP 查询如果出现下面这类错误：

```text
all providers failed
```

通常说明当前网络环境访问默认查询源超时了，常见原因包括：

- 本机到外部 `HTTPS` 站点握手超时
- 当前网络或代理限制了部分公网 IP 查询服务
- 配置里的 `request_timeout_seconds` 太小

排查建议：

1. 先把 `request_timeout_seconds` 调大到 `15` 或 `20`
2. 把 `ip_providers` 里国内更稳定的源放前面
3. 如果你本机有代理，确认 Python 运行环境是否能正确走代理
