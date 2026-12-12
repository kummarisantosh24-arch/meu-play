# MEU TUBE creator and agent research notes

**Checked:** 4 November 2026

**Scope:** Public primary-source documentation and product/help pages relevant to portable Claude Skills, video creation/editing, YouTube Shorts, recommendation guidance, synthetic media, and tool-connected agents.

This is a source-grounded design brief, not a claim that particular hashtags or formats are currently viral. Publicly available trend pages and platform rules do not provide this project with a live, representative dataset of audience behavior. The Trend Intelligence skill therefore requires live dated evidence for current-trend claims and labels unverified ideas as hypotheses.

## Verified observations and design implications

### Creator discovery and packaging

YouTube's performance FAQ says recommendations consider signals including what people watch, skip, search for, like/dislike, and mark “not interested.” It says videos are ranked by performance and relevance to their audience, and advises accurate, compelling titles and thumbnails rather than misleading clickbait. The FAQ also cautions that tags are not important beyond spelling variants.

**Design implication:** Content Growth and Trend Intelligence skills require first-party audience evidence, comparable cohorts, transparent experiments, and no “algorithm hack” guarantees. Thumbnail and script skills require a truthful promise and payoff.

Source: [YouTube performance FAQ & Troubleshooting](https://support.google.com/youtube/answer/141805?hl=en)

### Shorts format

YouTube's help page states that standard-channel videos uploaded on or after 15 October 2024 with a square or vertical aspect ratio and a duration up to three minutes are categorized as Shorts. It also warns that an active copyright claim can block a Short longer than one minute globally, and documents music-use limits that vary by track.

**Design implication:** Short-form plans should verify the account, upload date, region, aspect ratio, duration, and music rights. The skill offers timing as a creative choice, not a mandated retention formula. Check the linked live page again before publishing.

Source: [Understand three-minute YouTube Shorts](https://support.google.com/youtube/answer/15424877)

### AI-generated and altered media

YouTube's disclosure help distinguishes minor edits or production assistance (examples include idea/script help, captions, color correction, and certain repairs) from realistic synthetic or meaningfully altered scenes that viewers might mistake for real. It describes disclosure requirements for realistic altered/generated material and states that community rules still apply. The linked spam policy also prohibits misleading metadata, engagement manipulation, and repetitive mass-produced uploads.

**Design implication:** All creative skills include provenance, originality, policy, rights, and disclosure checks where applicable. AI assistance is not treated as permission to mislead or flood a platform.

Sources:
- [Disclosing use of GenAI content](https://support.google.com/youtube/answer/14328491?hl=en)
- [YouTube Spam Policy](https://support.google.com/youtube/answer/2801973?hl=en)

### Generative video and timeline editing

Google DeepMind's Veo page describes Veo 3 with native generated audio, including sound effects, ambience, and dialogue, and highlights prompt adherence and audiovisual alignment. Its product information describes capabilities of a particular product; it is not evidence that every user has access or that a third-party app can call it.

Adobe's Premiere help page (marked last updated 19 November 2025 when checked) describes Generative Extend as a cloud feature for adding up to two seconds of video and up to ten seconds of audio under stated input-length requirements.

**Design implication:** The Video Creation and Voice/Audio skills separate the creative prompt from current tool-specific parameters and require checking access, duration limits, generated-audio sync, labels, and reversibility in the chosen editor. Do not copy product capabilities into Meu Tube as though its own provider were connected.

Sources:
- [Google DeepMind Veo](https://deepmind.google/models/veo/)
- [Adobe Premiere: Add frames using Generative Extend](https://helpx.adobe.com/premiere/desktop/edit-projects/edit-with-generative-ai/add-frames-using-generative-extend.html)

### Skills and agent integrations

Anthropic describes Skills as directories with required YAML `name` and `description`, procedural `SKILL.md` content, and optional resources/scripts. Its documentation describes progressive disclosure and product-specific support; Claude API usage differs from manual upload to claude.ai. The open Agent Skills specification defines naming and directory requirements.

The Model Context Protocol is an open standard through which AI applications can connect to external data, tools, and workflows. A Skill's instructions alone do not install an MCP server, grant app permissions, invoke other agents, or provision a model.

**Design implication:** The Orchestrator skill is explicit that it is a routing playbook, not an autonomous runtime. The Flask integration guide separates manual prompt loading, Claude Skills API support, and actual tool authorization.

Sources:
- [Anthropic Agent Skills overview](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview)
- [Anthropic: How to create custom Skills](https://support.claude.com/en/articles/12512198-how-to-create-custom-skills)
- [Agent Skills specification](https://agentskills.io/specification)
- [Model Context Protocol introduction](https://modelcontextprotocol.io/introduction)

## Popular creator workflows used as hypotheses—not measured trend claims

The skills package actionable, widely reusable editorial patterns as creative starting points: a clear tutorial/demo, a before/after with genuine source material, a process or behind-the-scenes story, a focused answer to a real audience question, and a short narrative with a visible setup and payoff. These are **formats to test**, not claims that one is globally trending or more likely to go viral.

To turn them into evidence for a specific creator, sample recent public content in the target niche and region, consult official platform trend products where available, review first-party audience questions/analytics supplied by the creator, record dates and links, and test a small number of original executions. Do not infer demand from a single viral post.

## Research limitations

- No private channel analytics, paid trend dashboard, API credentials, or live platform account was connected during research.
- Search results and public trend pages are incomplete, change over time, and may be personalized or region-limited.
- Product capabilities, policies, upload menus, and Claude plan availability change. Skills explicitly instruct users to verify live documentation at execution time.
- No benchmark or virality probability is claimed.
