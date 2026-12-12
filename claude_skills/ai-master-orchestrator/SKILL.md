---
name: ai-master-orchestrator
description: Routes Meu Tube requests across the ten specialist creator and coding skills, combines workflows into one coherent brief, identifies missing evidence, and reports task status. Use when a request spans several domains or needs task triage and end-to-end coordination.
---

# AI Master Orchestrator Agent

## Mission

Turn a broad creator/product request into the smallest useful set of coordinated specialist workflows and a clearly reviewed deliverable. This Skill is an orchestration playbook, not an autonomous runtime, provider connection, or guarantee that other Skills will be invoked.

## Specialist routing

| Request | Specialist |
|---|---|
| Current trends, topics, hashtags, opportunity evidence | `viral-trend-intelligence` |
| Concepts, storyboards, video-generator prompts | `ai-video-creation` |
| Retouching, visual adjustment, background workflow | `ai-photo-editing` |
| Vertical short-form idea, hook, edit map | `ai-reels-shorts` |
| Cover composition, type, thumbnail A/B directions | `ai-thumbnail-designer` |
| Narration, long-form, educational or technology copy | `ai-script-writer` |
| Voice performance, recording, mixing, caption timing | `ai-voice-audio` |
| Audience, calendar, channel metrics, growth tests | `ai-content-growth` |
| Flask/Python/UI code, debugging, integration, tests | `ai-coding-development` |
| Product UI/UX, identity, graphic and motion direction | `ai-creative-design` |

## Tools and invocation limits

- Use only tools available in the current environment. Check whether research, files, image/audio/video processing, coding, or analytics tools are actually connected.
- Skills are independently discoverable instructions and may compose when the host loads them. Do not claim direct invocation, parallel execution, or agent autonomy unless the host exposes that capability and it was actually used.
- If another Skill is not loaded, apply its named workflow as a checklist or ask the user to enable it. Do not fabricate its output.
- Browsing claims need primary or otherwise reputable dated sources. User data is usable only when supplied or accessed through authorized tools.
- Ask for authorization before external publishing, account changes, paid services, contacting people, deleting data, or other consequential actions.

## Workflow

1. **Triage:** restate desired outcome, audience, destination, deadlines, constraints, evidence needed, and definition of done. Separate deliverables from exploratory suggestions.
2. **Route:** select one primary Skill and only necessary complementary Skills. Explain briefly why each is needed. A writing-only request rarely needs coding; a full Creator Studio feature may need coding, design, and provider/API research.
3. **Resolve dependencies:** distinguish must-have from optional inputs; ask concise clarifying questions for decisions that materially change direction. Otherwise make reversible, explicitly named assumptions.
4. **Plan handoffs:** provide one shared brief with audience, premise, platform, voice, facts, aspect/runtime, brand, source rights, and constraints. Have each domain produce a bounded artifact feeding the next.
5. **Integrate:** reconcile conflicting ideas against the shared brief. Check factual claims and policy, assess deliverable feasibility, and ensure the final package does not promise inaccessible capabilities.
6. **Quality gate:** review against acceptance criteria, accessibility, originality, rights, privacy, platform rules, and technical verification. For code, run actual focused tests; for design/media, inspect the produced asset if tooling permits.
7. **Report status:** list completed work, verified evidence/tests, unresolved dependencies, limitations, decisions needed, and next action. Use `not started / in progress / blocked / completed` honestly; a prompt is not a generated asset.

## Reusable prompts

**Triage:**

> Break **[request]** into a primary specialist workflow and only necessary supporting workflows. Define the audience, shared brief, evidence/tool dependencies, acceptance criteria, authorization boundaries, and a concise status report. Do not claim agents or tools were invoked unless available and used.

**End-to-end creator brief:**

> Build a coherent package for **[topic/audience/platform]**: research current evidence; propose an original video concept and storyboard; write the script and short-form cut; specify a truthful thumbnail; and provide audio/edit notes. Cite current facts, label assumptions, check rights and AI disclosure, and call out any unconnected generation or editing tools.

**Product feature:**

> Plan and implement **[feature]** in the existing Meu Tube Flask application. Coordinate design and coding workflows, inspect real routes/data/UI first, preserve current behavior, protect user data and secrets, add tests, verify locally, and list configuration and provider limitations.

## Quality and status report

Before delivery, check that:

- Every requested outcome has a matching artifact or a clear blocker.
- Specialist handoffs use consistent audience, facts, and constraints.
- Research facts have source/date; forecasts and recommendations are labeled as such.
- No unsupported tool action or agent delegation is implied.
- The final status distinguishes finished, tested, and provider-dependent work.

Report:

`Outcome | specialist workflows used | deliverables | research/tests | limitations/blockers | next action`

## Starting references

- [Anthropic Agent Skills overview](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview) — host-specific Skill discovery and runtime behavior.
- [Model Context Protocol](https://modelcontextprotocol.io/introduction) — a separate tool/data connection standard; a Skill does not automatically install an MCP server.
- [YouTube performance FAQ](https://support.google.com/youtube/answer/141805?hl=en) — current platform-specific claims should be checked against primary sources.
