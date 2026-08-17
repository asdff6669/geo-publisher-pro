# Tongwei Link Relay

这是 GEO 发布系统使用的 Cloudflare Worker 短链接中继服务。发布前请准备 Cloudflare 账号；本目录不包含任何真实令牌，也不会自动部署。

## 五步部署

1. **注册 Cloudflare**：访问 <https://dash.cloudflare.com/sign-up> 创建账号并完成邮箱验证。
2. **登录 Wrangler**：在本目录执行 `npx wrangler login`，浏览器中授权 Cloudflare 账号。
3. **创建 KV namespace**：执行 `npx wrangler kv namespace create LINKS`，保存命令输出的 namespace ID。
4. **填写配置和密钥**：把 namespace ID 填入 `wrangler.toml` 的 `id`；执行 `npx wrangler secret put CF_WORKERS_TOKEN` 写入与项目 `.env` 相同的令牌。若使用自定义域名，可同时设置 `PUBLIC_URL` 环境变量。
5. **部署 Worker**：执行 `npx wrangler deploy`，记下输出的 `workers.dev` 地址，并将它写入项目根目录 `.env` 的 `CF_WORKERS_BASE`。

部署后可向 `/api/create` 发送 JSON，请求头必须包含 `X-Tongwei-Token`。访问返回的 `/{short_id}` 会记录命中信息并返回 302 跳转。

> 本仓库仅提供部署说明。请勿提交真实 KV namespace ID 或 `CF_WORKERS_TOKEN`。
