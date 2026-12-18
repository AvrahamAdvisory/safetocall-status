# <img src="https://safetocall.xyz/logo.png" alt="SafeToCall logo" width="32" height="32"> SafeToCall status

Uptime of [SafeToCall](https://safetocall.xyz): check the contract before your agent sends.

![status](badge-status.svg) ![uptime 30d](badge-uptime-30d.svg)

External checks of https://safetocall.xyz from GitHub Actions, about every 10 minutes. Raw data: [`history/`](history/), machine-readable: [`status.json`](status.json).

Last run: **2026-12-18T08:30:19Z** - all checks passed

| check | last run | ms | 30-day pass rate |
|---|---|---|---|
| GET /v1/health | pass (HTTP 200) | 870 | 100.00% (19/19 runs) |
| MCP initialize (POST /mcp) | pass (HTTP 200 server=safetocall) | 750 | 100.00% (19/19 runs) |
| 402 quote (GET /v1/check, never charged) | pass (HTTP 402 amount=50000) | 222 | 100.00% (19/19 runs) |
| GET /.well-known/x402 | pass (HTTP 200) | 215 | 100.00% (19/19 runs) |

| window | availability (all four pass) |
|---|---|
| 24h | 100.00% (5/5 runs) |
| 7d | 100.00% (16/16 runs) |
| 30d | 100.00% (19/19 runs) |

History starts 2026-12-10T11:51:29Z. Until 30 days of runs exist, the 30-day number covers the runs so far.

## Method

GitHub Actions cron every ~10 min (GitHub may delay or skip scheduled runs; availability = passing runs / runs that happened). A run is up only if health, MCP initialize, the 402 quote of the bare /v1/check and /.well-known/x402 all pass, each with one retry after 5 s. No payment is ever sent.

The probe User-Agent contains `stc-selftest`, so SafeToCall's own usage statistics leave these requests out. The service: https://safetocall.xyz - accuracy: https://safetocall.xyz/accuracy
