# OpenClaw deployment assessment

**Keep the hackathon demo local.** The viewer already runs on this Mac without an agent. OpenClaw would add value if a trusted operator wants to ask “How open is the gripper?” or “When was the last fresh reading?” over chat. It adds another service and a permissions boundary. It cannot validate a physical trajectory.

## Smallest useful deployment

1. Keep the read-only twin running on `127.0.0.1:8815`. Only the twin needs RUA CLI authentication.
2. If chat becomes useful, use the [macOS Gateway](https://docs.openclaw.ai/platforms/macos) in a separate, restricted account. Give a dedicated agent one read-only tool, `scout_status()`. A local [stdio MCP adapter](https://docs.openclaw.ai/tools/mcp) would need to translate the twin’s ordinary HTTP JSON. The existing endpoint does not speak MCP.
3. The adapter should use only the fixed `GET /api/state` location. Accept no URL, paths, prompts or shell arguments. Return mode, fault flag, normalized opening × 100, XYZ in mm and sample age. Verify the timestamp against the current clock and reject stale, malformed, missing or replay-only responses. Fail closed with “live status unavailable.” Never treat a lack of reported faults as physical clearance.
4. Keep raw images, hand landmarks, credentials, station files and every motion capability out of the agent. Restrict the tools and the gateway account itself. OpenClaw describes [one trusted group per gateway](https://docs.openclaw.ai/gateway/security). Only share telemetry with approved users and a suitable model provider.
5. Test fresh feedback, a stopped viewer, stale feedback and a denied tool request. If configured, `openclaw mcp doctor scout --probe` tests MCP reachability. Verify the exposed tool list independently before inviting users.

[Private remote access](https://docs.openclaw.ai/gateway/remote) can use an SSH tunnel or Tailscale Serve to the gateway. The 3D viewer remains a separate service. For a second screen alone, an authorized private port forward to the viewer is simpler. Keep public ingress disabled.

This is a design review. No gateway, account change, remote exposure or MCP integration was deployed.
