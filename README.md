# ruleofclosing

个人 Mihomo (Clash.Meta) 分流规则集、Quantumult X (iOS) 分流/重写规则与路由器 `dnsmasq` 广告过滤规则仓库。本仓库保持公开，仅存放规则与自动化脚本，严禁提交任何主配置文件或凭据。

---

## 目录结构

```text
ruleofclosing/
├── .github/workflows/
│   └── update-rules.yml           # 每 2 周自动同步工作流（支持手动触发）
├── scripts/
│   └── update_all.py              # 上游拉取、自定义叠加/清洗与 MRS 编译脚本
├── adblock/
│   └── adblock-for-dnsmasq.conf   # 路由器 dnsmasq 广告过滤规则（同步自 privacy-protection-tools/anti-AD）
├── mihomo/
│   ├── yaml/                      # 20 套明文 YAML 规则集（18 套 domain/ipcidr + 2 套 classical: p2p_direct.yaml / vae.yaml）
│   ├── mrs/                       # 18 套编译后的 MRS 二进制规则集
│   └── custom/                    # 持久化自定义叠加清单（上游更新时自动保留）
│       ├── ai-extra.txt           # Meta AI / Muse 强制保底域名
│       ├── discord-to-ai.txt      # 移入 AI 策略组的 Discord 域名（同步从 proxy/gfw 剔除）
│       └── fakeip-extra.txt       # Tailscale & EasyTier 真实 IP 放行清单（并入 fakeip-filter）
└── ios/
    └── qx/
        ├── filter/                # Quantumult X 分流规则（含 Apple/ Guard/ Streaming/ 子目录）
        └── rewrite/               # Quantumult X 重写规则（Advertising.conf / General.conf）
```

---

## 订阅地址

- **路由器 `dnsmasq` 广告过滤规则**：
  - Raw：`https://raw.githubusercontent.com/closingheart/ruleofclosing/master/adblock/adblock-for-dnsmasq.conf`
  - jsDelivr：`https://cdn.jsdelivr.net/gh/closingheart/ruleofclosing@master/adblock/adblock-for-dnsmasq.conf`
- **Mihomo MRS 规则集（18 套）**：
  - `https://raw.githubusercontent.com/closingheart/ruleofclosing/master/mihomo/mrs/<name>.mrs`
- **Mihomo Classical YAML 规则集（2 套）**：
  - `https://raw.githubusercontent.com/closingheart/ruleofclosing/master/mihomo/yaml/p2p_direct.yaml`
  - `https://raw.githubusercontent.com/closingheart/ruleofclosing/master/mihomo/yaml/vae.yaml`
- **Quantumult X (iOS) 规则**：
  - 分流：`https://raw.githubusercontent.com/closingheart/ruleofclosing/master/ios/qx/filter/<path>`
  - 重写：`https://raw.githubusercontent.com/closingheart/ruleofclosing/master/ios/qx/rewrite/<name>.conf`

---

## 双周自动同步与自定义保留规则

工作流 `.github/workflows/update-rules.yml` 每 2 周（周一 03:00 CST，同时支持 `workflow_dispatch` 手动触发）自动执行：

1. **广告过滤**：拉取 `privacy-protection-tools/anti-AD` 的 `adblock-for-dnsmasq.conf`（失败回退 `anti-ad.net`），校验文件体积与规则条目数后更新至 `adblock/adblock-for-dnsmasq.conf`；设备专属白名单由路由器本地维护。
2. **Fake-IP 放行叠加**：拉取上游 `DustinWin/ruleset_geodata` 的 `fakeip-filter.list` 后，自动去重合并 `mihomo/custom/fakeip-extra.txt`（Tailscale 与 EasyTier 域名）并编译 `mihomo/mrs/fakeip-filter.mrs`。
3. **纯自定义规则集保底**：`ehgallery`、`lightnovel` 保持本地 YAML 不被覆盖并重新编译 `.mrs`；`p2p_direct`（Tailscale/EasyTier P2P 与 UDP STUN 直连规则）与 `vae`（自定义手动代理规则集）均为 `behavior: classical` YAML，仅做存在性校验并以 YAML 直接下发（不编译 `.mrs`）。
4. **AI 规则增强**：基于 `MetaCubeX/meta-rules-dat` 的 `category-ai-!cn.yaml`，自动保留仓库历史规则并强制并入 `mihomo/custom/ai-extra.txt` 与 `mihomo/custom/discord-to-ai.txt`。
5. **Discord 分流去重**：自动从上游 `proxy.yaml` 与 `gfw.yaml` 中剔除 `mihomo/custom/discord-to-ai.txt` 内域名。
6. **国内域名纯净化**：编译前自动剔除 `microsoft`、`games`、`paypal` 中的 `.cn` 与国内业务域名（`games` 保留 `cncrivals`），使其自然落入直连规则。
7. **MRS 编译**：使用最新版 `MetaCubeX/mihomo` 编译全部 18 套 `.mrs`，全部通过后才提交推送并刷新 jsDelivr 缓存。
