# 赛博云（Saiboyun）机场 Sing-box 双协议路由配置实验仓库

一个面向 **Sing-box** 用户的多协议路由配置实验仓库：把 **VLESS (TLS + WebSocket + uTLS)** 与 **Shadowsocks (AEAD)** 两条异构出站整合进同一份可审计配置，并附带纯 Python 标准库静态校验器，在导入客户端前完成 JSON 语法、端口冲突、策略组环路与规则集引用闭包检查。配合 **赛博云（Saiboyun）** 机场的多梯度周期档与按量不限时档，可以低成本搭建个人协议对比与分流实验环境。

- 节点与套餐入口：[前往赛博云官网获取订阅](https://saiboyun.org/#/register?code=9WP6QnLZ)
- 适用对象：习惯手动管理 Sing-box JSON 配置、希望把开发流量与常规网页流量按协议分流的技术用户

---

## 实验拓扑与协议分工

本仓库提供的 `configs/singbox_saiboyun_lab.json` 设计了双入站 + 双协议出站结构，方便在同一台本机上做分流验证：

- **双本地入站**：`127.0.0.1:10808`（HTTP/SOCKS5 混合入站，面向日常系统代理）与 `127.0.0.1:10809`（独立 SOCKS5 入站，面向命令行或独立浏览器调试）。
- **VLESS + WS + uTLS 出站（`proto-vless-edge`）**：开启 Chrome 指纹模拟与 `xudp`，默认承接 GitHub / npm / PyPI 等代码与依赖拉取域名。
- **Shadowsocks 出站（`proto-ss-relay`）**：采用 `aes-256-gcm` 轻量加密，作为中转对照与 `auto-fastest` 自动测速组的并行候选。
- **国内外分流与 DoH**：通过 `cn-domains` 与 `cn-ips` 规则集将国内流量与私有局域网直连，DNS 分别走 `223.5.5.5` DoH 与 `1.1.1.1` DoH，避免解析串台。

---

## 静态校验工具用法

在把修改后的配置喂给 `sing-box run` 之前，先运行仓库自带的静态校验脚本（仅依赖 Python 3 标准库）：

```bash
# 校验默认实验配置（检查 JSON 语法、端口唯一性、outbound 引用闭包、环路与 DNS/Route 依赖）
python3 scripts/validate_config.py

# 校验自定义路径的 Sing-box 配置文件
python3 scripts/validate_config.py --config ./my_custom_singbox.json

# 输出 JSON 报告以便接入本地 pre-commit 或 CI 检查
python3 scripts/validate_config.py --json
```

校验通过后，再将 `proto-vless-edge` 与 `proto-ss-relay` 中的占位域名、端口、UUID/密码替换成你在面板获取的真实节点参数，即可通过 `sing-box check -c configs/singbox_saiboyun_lab.json` 进行内核级二次核验并启动。

---

## 赛博云档位如何匹配不同实验负载

按实测与配置调试的常见带宽需求，赛博云公开在售档位可分为三类（以下价格与限速整理自 2026-12 公开参数，具体以结算页为准）：

### 1. 入门调试与轻量日常（低月费试错）

- **轻量套餐**：120G/月，5 设备，限速 60Mbps — 月付 ¥3.00 / 季付 ¥8.65 / 半年 ¥16.50 / 年付 ¥30.00（两年 ¥57.00 / 三年 ¥81.00）。
- **入门套餐**：320G/月，6 设备，限速 150Mbps — 月付 ¥6.00 / 季付 ¥17.50 / 半年 ¥33.00 / 年付 ¥60.00（两年 ¥114.00 / 三年 ¥162.00）。
- **基础套餐**：520G/月，7 设备，限速 200Mbps — 月付 ¥9.00 / 季付 ¥25.90 / 半年 ¥49.50 / 年付 ¥90.00（两年 ¥171.00 / 三年 ¥243.00）。

### 2. 中高带宽开发与不限速高配

- **进阶 / 高级 / 豪华套餐**：流量依次为 750G（9 设备 / 300Mbps / ¥12/月）、1066G（11 设备 / 400Mbps / ¥16/月）、2077G（16 设备 / 500Mbps / ¥28/月），均支持季付至三年付多周期。
- **超级 / 究极套餐（不限速）**：3088G/月（22 设备，¥42/月，年付 ¥420）与 5099G/月（27 设备，¥69/月，年付 ¥690），适合高频镜像同步或多人多终端环境。

### 3. 不限时按量包与流媒体合租组合

- **按量付费不限时（不限设备数）**：100G（150Mbps，¥8）、500G（200Mbps，¥38）、1000G（300Mbps，¥68）、2000G（400Mbps，¥128）、5000G（不限速，¥298），适合只在特定月份跑测试脚本的备用场景。
- **Netflix 五人车组合（不限速，仅季付/半年付）**：含 320G（14 设备，¥104/季 · ¥206/半年）、520G（16 设备，¥112/季 · ¥222/半年）、1066G（18 设备，¥131/季 · ¥260/半年）。

---

## 仓库组成

```text
saiboyun-protocol-config-lab/
├── configs/
│   └── singbox_saiboyun_lab.json   # VLESS + Shadowsocks 双协议分流实验模板
├── scripts/
│   └── validate_config.py          # 离线静态校验器（语法/端口/引用/环路）
├── README.md
└── LICENSE                         # MIT
```

---

## 开始实验

若只需要验证 Sing-box 多协议分流与本机代理链路，建议先选月付 ¥3.00 的轻量套餐或 ¥8.00 的 100G 按量不限时包起步，确认本地网络与协议兼容性后再决定是否升级更高带宽档位：

- 注册与选档入口：[打开赛博云官网](https://saiboyun.org/#/register?code=9WP6QnLZ)