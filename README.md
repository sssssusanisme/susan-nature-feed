# Susan 的角落｜两日自然科普自动更新

这是 Susan 本地工作台的自然科普内容源。GitHub Actions 每天检查一次；距最近一期满 48 小时才会生成新一期。

## 自动化内容

- `scripts/update_nature.py`：调用 OpenAI Responses API 的 web search 工具核实自然知识，并调用 GPT Image API 生成透明背景单体贴纸。
- `.github/workflows/nature-refresh.yml`：每日新加坡时间约 09:17 检查；脚本按 48 小时间隔发布。
- `feed/latest.json`：本地工作台读取的最新自然知识。
- `feed/sticker_*.png`：对应手绘贴纸。
- `feed/history.json` 与 `feed/archive/`：避免短期重复选题并保存往期内容。

## 一次性设置

1. 在仓库 **Settings → Secrets and variables → Actions → New repository secret** 中创建 `OPENAI_API_KEY`。
2. 值填写你在 OpenAI API Platform 创建的 API Key。**不要把密钥放进网页或任何公开文件，也不要发给别人。**
3. 在 Actions 页面启用工作流 **Refresh Susan's Nature Corner**。
4. 第一次可选 Run workflow 并勾选 `force=true` 做测试；以后无需手动触发。

## 本地工作台

使用我提供的 `建筑设计师工作台_Susan的角落_自动更新版.html`。它已预设内容源地址：

`https://cdn.jsdelivr.net/gh/sssssusanisme/susan-nature-feed@main/feed/latest.json`

首次打开会自动尝试读取在线内容。进入 Susan 的角落 → 自动更新设置，可查看或重新测试内容源。个人收藏仍保存在本地浏览器，不会上传；每期自动科普不加入个人收藏。

## 费用与隐私

ChatGPT 订阅和 OpenAI API Platform 分开计费。文字检索与图片生成可能产生 API 费用；建议先在 API Platform 设置预算/使用提醒。仓库为公开仓库，仅放科普内容、来源和贴纸。API Key 只保存在 GitHub Actions Secrets。

## 手动运行

仓库 → Actions → Refresh Susan's Nature Corner → Run workflow。仅用于立即测试；常规更新由 schedule 触发。
