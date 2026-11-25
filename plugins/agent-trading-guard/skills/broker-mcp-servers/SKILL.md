---
name: broker-mcp-servers
description: Build or connect broker and exchange MCP servers for Claude and other AI clients safely - separate read-only and trading servers, tool design (proposal tools instead of raw place_order), input validation and the order gate inside the server, MCP tool annotations as untrusted hints, structured output with outputSchema, elicitation for confirmations, OAuth for remote servers (no token passthrough), credentials kept out of the model, Claude Code permission rules (deny/ask/allow for mcp__server__tool), PreToolUse hooks that block calls (exit code 2), paper endpoints (Alpaca, IBKR ports, Binance testnet, Kalshi demo) and audit logs. Use when writing an MCP server for a broker, wiring a broker MCP into Claude Code or Claude Desktop, or reviewing one.
---

# Broker MCP servers

The Model Context Protocol lets an AI client call tools on your server. For a
broker that means the model can see positions and, if you let it, trade. The
spec itself says to keep a human able to deny tool calls, to validate inputs,
apply access controls and rate limits on the server, and to treat tool
annotations as untrusted. Facts checked November 2026 (MCP spec 2026-07-28);
sources in `reference.md`.

## Server design

- **Two servers**: `broker-read` (quotes, positions, orders, P&L) and
  `broker-trade` (proposals). Most sessions need only the first.
- **No raw `place_order` tool.** Expose `propose_order` with a strict input
  schema; the server runs the deterministic gate (`order-gate`) and either
  rejects with reasons, queues for human approval, or submits.
- **No tools for withdrawals, transfers, API keys or account settings**, ever.
- **Validate every input** on the server (types, ranges, allow-lists);
  reject unknown fields.
- **Structured results**: return `structuredContent` and declare an
  `outputSchema`; also return the JSON as text for older clients.
- **Annotations are hints**: set `readOnlyHint: true` on read tools and
  `destructiveHint`/`idempotentHint` honestly, but remember that clients must
  not trust annotations from untrusted servers, and you must not rely on a
  client honouring them. Defaults are pessimistic (`destructiveHint` true,
  `readOnlyHint` false).
- **Confirmation**: use elicitation (form mode) to ask the user to confirm a
  proposal with its details shown. Never ask for passwords, API keys or tokens
  in form mode; the spec requires URL mode for credentials.
- **Rate limits and timeouts** per tool; a looping model must not hammer the
  broker.
- **Audit log** of every call, input, gate decision and broker response
  (`agent-ops-audit`).

## Credentials and auth

- Local (stdio) servers read broker keys from the environment or a secret
  store; keys never appear in tool inputs or outputs.
- Remote (HTTP) servers follow the MCP authorization spec (OAuth 2.1 with
  PKCE, protected resource metadata, audience-bound tokens) and **must not
  pass the client's token through** to the broker. The server holds its own
  broker credentials and enforces per-user consent and scopes.
- Use broker keys with trade permission only, IP-restricted to the server.

## Client side: Claude Code settings

```json
{
  "permissions": {
    "deny":  ["mcp__broker-trade__cancel_all", "mcp__broker-trade__withdraw"],
    "ask":   ["mcp__broker-trade__propose_order"],
    "allow": ["mcp__broker-read"]
  }
}
```

- Rules are checked deny, then ask, then allow; a deny anywhere (including
  managed settings) cannot be overridden by an allow.
- `mcp__server` or `mcp__server__*` covers every tool of a server;
  `mcp__server__tool` one tool. A bare `mcp__*` allow is ignored.
- A **PreToolUse hook** can enforce extra policy: exit code 2 blocks the call
  and returns stderr to Claude; JSON output can return `permissionDecision`
  (`allow`, `deny`, `ask`, or `defer` in non-interactive `-p` mode). A hook's allow does not override deny or ask
  rules. Hook matchers are regular expressions: anchor them
  (`^mcp__broker-trade__.*$`).
- Organisations can enforce these through managed settings so a user cannot
  relax them.
- Anthropic does not audit third-party MCP servers: read the code of any
  broker MCP server before giving it keys.

## Paper first

| Venue | Paper / demo |
|---|---|
| Alpaca | `https://paper-api.alpaca.markets` with separate paper keys (simulated fills: no market impact, queue position or fees) |
| Interactive Brokers | paper account; default API ports TWS 7497 paper / 7496 live, Gateway 4002 / 4001 (ports are configurable, so also check the account) |
| Binance Spot | testnet REST `https://testnet.binance.vision/api`, separate keys |
| Kalshi | demo `https://demo.kalshi.co/`, API `https://external-api.demo.kalshi.co/trade-api/v2`, separate credentials |

Make "paper vs. live" a server configuration value the model cannot change,
and print it in every tool result.
