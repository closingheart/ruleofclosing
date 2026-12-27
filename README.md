# ruleofclosing

个人 Mihomo (Clash.Meta) 分流规则集与路由器 `dnsmasq` 广告过滤规则仓库，配合本地三端配置（Windows / 路由器 OpenClash / Android Box）使用。

---

## 目录结构

```text
ruleofclosing/
├── adblock/
│   └── adblock-for-dnsmasq.conf   # 路由器 dnsmasq 广告过滤规则（同步自 privacy-protection-tools/anti-AD）
├── rule-set/                      # 20 套明文 YAML 规则集
├── rule-set-mrs/                  # 20 套编译后的 MRS 二进制规则集
├── custom/                        # 持久化自定义叠加清单（上游更新时自动保留）
│   ├── ai-extra.txt               # Meta AI / Muse 强制保底域名
│   └── discord-to-ai.txt          # 移入 AI 策略组的 Discord 域名（同步从 proxy/gfw 剔除）
├── scripts/
│   └── update_all.py              # 上游拉取、自定义叠加/清洗与 MRS 编译脚本
└── .github/workflows/
    └── update-rules.yml           # 每 2 周自动同步工作流（支持手动触发）
```

---

## 订阅地址

- **路由器 `dnsmasq` 广告过滤规则**：
  - Raw：`https://raw.githubusercontent.com/closingheart/ruleofclosing/master/adblock/adblock-for-dnsmasq.conf`
  - jsDelivr：`https://cdn.jsdelivr.net/gh/closingheart/ruleofclosing@master/adblock/adblock-for-dnsmasq.conf`
- **MRS 规则集**：
  - `https://raw.githubusercontent.com/closingheart/ruleofclosing/master/rule-set-mrs/<name>.mrs`

---

## 双周自动同步与自定义保留规则

工作流 `.github/workflows/update-rules.yml` 每 2 周（周一 03:00 CST，同时支持 `workflow_dispatch` 手动触发）自动执行：

1. **广告过滤**：拉取 `privacy-protection-tools/anti-AD` 的 `adblock-for-dnsmasq.conf`（失败回退 `anti-ad.net`），校验文件体积与规则条目数后更新至 `adblock/adblock-for-dnsmasq.conf`；设备专属白名单由路由器本地维护。
2. **自定义规则集保底**：`bilibili_ip`、`ehgallery`、`summonerswar` 保持本地 YAML 不被覆盖，并每次重新编译 `.mrs`。
3. **AI 规则增强**：基于 `MetaCubeX/meta-rules-dat` 的 `category-ai-!cn.yaml`，自动保留仓库历史规则并强制并入 `custom/ai-extra.txt` 与 `custom/discord-to-ai.txt`。
4. **Discord 分流去重**：自动从上游 `proxy.yaml` 与 `gfw.yaml` 中剔除 `custom/discord-to-ai.txt` 内域名。
5. **国内域名纯净化**：编译前自动剔除 `microsoft`、`games`、`paypal` 中的 `.cn` 与国内业务域名（`games` 保留 `cncrivals`），使其自然落入直连规则。
6. **MRS 编译**：使用最新版 `MetaCubeX/mihomo` 编译全部 20 套 `.mrs`，全部通过后才提交推送。
