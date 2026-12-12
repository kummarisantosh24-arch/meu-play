# Integrating the skills with Meu Tube Flask

## What this pack is—and is not

The ZIPs contain reusable agent instructions, not autonomous worker processes, model weights, media APIs, Flask routes, or credentials. Installing a skill in Claude Customize does **not** make it run inside Meu Tube. The current app's Creator Studio and AI endpoint are separate application features; use an explicit server-side integration to connect them.

The existing application already uses Flask sessions, CSRF tokens, an OpenAI-compatible text endpoint, account-scoped Creator Studio projects/assets, and a standard `requirements.txt`. Keep those trust boundaries. This skill pack does not modify the application or claim an Anthropic integration has been deployed.

## Integration options

### Option A — Claude app, no app code

Upload selected skill ZIPs in Claude **Customize → Skills** and invoke them in conversations. This is the quickest path for research and creator work. It does not expose a Skill to Flask or to Meu Tube users.

### Option B — Load one workflow as a server prompt

For a server-managed model API that accepts ordinary system/developer instructions, keep a fixed allowlist mapping an internal feature key to one skill directory. Read only that selected `SKILL.md`, validate its size and expected metadata at application startup, and include only the relevant instruction with the user's request.

Use this only after checking the chosen model provider's current terms and API requirements. A locally read Skill file is prompt text; it does not bring Claude's Skill runtime, shell, files, reference access, or tools with it. If the task requires browsing, analytics, media processing, or code execution, provide an explicitly authorized server tool, or return an unavailable state.

### Option C — Anthropic API Skills

Anthropic's current Skills documentation describes uploading custom Skills through its Skills API and using Skill IDs with the API's supported code-execution/container setup. Check current API documentation for the required beta/header, endpoint, account access, container, versioning, and retention conditions before implementation:

- [Agent Skills overview](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview)
- [Skills API reference](https://platform.claude.com/docs/en/api/skills)

This is a provider integration, not the same as uploading a ZIP to the Claude app. Do not assume a Chat Completions-compatible endpoint can accept Skill IDs or run Skills. For Anthropic's API, use its documented SDK/API and container workflow.

## Recommended Meu Tube architecture

1. **Keep the model key server-side.** Store provider keys in deployment secrets/environment settings, never templates, JavaScript, URLs, project JSON, or logs. Rotate leaked keys.
2. **Add an authenticated orchestration endpoint** (e.g. a future `/api/studio/agent`) that verifies the current session, per-user permissions, CSRF on mutations, JSON content type, request bounds, and a server-side allowlist of skill slugs.
3. **Choose the smallest skill set.** Route to one specialist first; add supporting workflows only when the task needs them. Do not load all 11 skill bodies on every request.
4. **Separate tool permissions from instructions.** Make browsing, analytics reads, project access, file conversion, external publishing, and MCP tools explicit capabilities with per-tool authorization. A skill saying “research trends” does not itself grant internet access.
5. **Minimize data shared with providers.** Send only the prompt/context required for the task. Avoid forwarding uploaded video/audio/image bytes, account identifiers, private comments, or sensitive analytics unless required, authorized, disclosed, and supported by the selected provider.
6. **Bound work.** Set provider timeouts, input/output token budgets, request/response byte caps, rate limits, per-user cost limits, and cancellation/progress handling. Map unavailable/timeout/provider errors to clear non-success responses.
7. **Return structured, inspectable results.** Store the selected feature, skill version, concise output, and user-owned project association where justified. Avoid retaining raw provider payloads by default. Label citations, hypotheses, generated content, and tool execution status separately.
8. **Require confirmation for consequential actions.** Generating text can be low risk; publishing, account mutations, spending, deletion, and external sharing require explicit approval.
9. **Test with fakes.** Verify auth/CSRF, per-account isolation, allowlist rejection, missing keys, provider timeouts/errors, response parsing, prompt-injection boundaries, and that keys never appear in the response/logs. Do not use production credentials in tests.
10. **Review policy and disclosure.** Before publishing generated or materially altered content, check the destination's current rules and the creator's rights/consent. Preserve a human approval step.

## Example feature routing map

| UI action | Skill key | Extra capability needed | Safe fallback |
|---|---|---|---|
| Video title/script suggestions | `ai-script-writer` | Text model; browsing only for current facts | Clear “AI provider unavailable” error |
| Current trends | `viral-trend-intelligence` | Live web search and dated source links | Clearly labeled hypotheses, or unavailable |
| Shorts plan | `ai-reels-shorts` | Text model; web for live policy verification | General editorial plan with policy caveat |
| Photo edit steps | `ai-photo-editing` | Text model; vision/image tools only if actually wired | Tool-neutral instructions, not a changed image |
| Thumbnail concept | `ai-thumbnail-designer` | Text model; image generator only if connected | Layout and prompt only |
| Project/code assistance | `ai-coding-development` | Explicit repo-scoped tools and tests | Advice only; no claim that code changed |
| Master request triage | `ai-master-orchestrator` | Skill-selection policy; tools only as separately allowed | One plan and an honest capability report |

## Deployment checklist

- [ ] Choose provider and confirm the account, model, API feature, data retention and pricing terms.
- [ ] Configure production-only secrets and HTTPS; do not check `.env` or keys into source control.
- [ ] Select which skill workflows may be exposed to end users and review their outputs.
- [ ] Define who may access uploaded assets, whether provider transfer is allowed, and a deletion/retention policy.
- [ ] Implement authentication, CSRF, per-user rate/cost limits, timeouts, bounded responses, and audit-safe error handling.
- [ ] Add tests for auth, privacy, unavailability, errors, safe tool boundaries, and non-leakage.
- [ ] Run a human-reviewed beta; document which actions actually work and which are not connected.
