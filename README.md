# SafeToCall status

External uptime checks of https://safetocall.xyz from GitHub Actions, about every 10 minutes: `/v1/health`, MCP
`initialize`, the x402 402 quote of a bare `/v1/check` (never charged, no payment sent) and `/.well-known/x402`.
The first scheduled run replaces this text with the live table. Raw data goes to [`history/`](history/), the summary
to `status.json`, badges to `badge-status.svg` and `badge-uptime-30d.svg`.
