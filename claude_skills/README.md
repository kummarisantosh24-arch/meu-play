# MEU TUBE Claude Agent Skills

Eleven focused, reusable Claude Agent Skills for creator workflows and the Meu Tube Flask application. Each skill lives in its own folder and is packaged as its own ZIP. The master archive bundles all eleven skills with this documentation.

## Package contents

- `viral-trend-intelligence`
- `ai-video-creation`
- `ai-photo-editing`
- `ai-reels-shorts`
- `ai-thumbnail-designer`
- `ai-script-writer`
- `ai-voice-audio`
- `ai-content-growth`
- `ai-coding-development`
- `ai-creative-design`
- `ai-master-orchestrator`

See [RESEARCH.md](RESEARCH.md) for the public sources checked and how their findings were applied. See [FLASK-INTEGRATION.md](FLASK-INTEGRATION.md) for integration approaches and security boundaries.

## Install a skill in Claude

1. In `dist/`, choose the ZIP for the one skill you want to install. **Do not unzip it first.**
2. Open Claude and go to **Customize → Skills** (the exact menu label can vary by Claude product/account version).
3. Choose **Upload skill** / **Add skill**, then select that skill's ZIP.
4. Enable the skill if the interface asks.
5. Start with one of its example-style requests below and confirm Claude applies the intended workflow.
6. Repeat for other skills you want available. Claude may combine relevant skills; the orchestration skill is an instruction set, not a guarantee of tool or agent dispatch.

| Upload this ZIP | Skill |
|---|---|
| `ai-coding-development.zip` | Flask, Python, UI and integration work |
| `ai-content-growth.zip` | Audience research, calendars and analytics |
| `ai-creative-design.zip` | UI/UX, brand and visual direction |
| `ai-master-orchestrator.zip` | Request triage and cross-skill planning |
| `ai-photo-editing.zip` | Photo editing workflows |
| `ai-reels-shorts.zip` | Shorts, Reels and vertical video plans |
| `ai-script-writer.zip` | Scripts, narration copy and storytelling |
| `ai-thumbnail-designer.zip` | Thumbnail concepts and layout |
| `ai-video-creation.zip` | Video concepts, storyboards and prompts |
| `ai-voice-audio.zip` | Voice-over, audio and captions |
| `viral-trend-intelligence.zip` | Dated trend research and opportunity analysis |

Each individual ZIP contains a top-level skill directory, for example:

```text
viral-trend-intelligence.zip
└── viral-trend-intelligence/
    └── SKILL.md
```

The `.claude/skills/<skill-name>/` folders can also be used in a Claude Code project context where project skills are supported. Claude product features, plan access, and organization settings can change; consult Anthropic's current [Custom Skills help](https://support.claude.com/en/articles/12512198-how-to-create-custom-skills) if the upload control differs.

## Example requests

- **Trends:** “Research current, sourced video opportunities for beginner home cooks in India. Separate live evidence from hypotheses.”
- **Video:** “Plan a 45-second visual story about how I restore a vintage radio, with a beat-by-beat shot list.”
- **Shorts:** “Turn my supplied outline into three original Shorts hooks, a concise beat map, and captions.”
- **Thumbnail:** “Give me three accurate thumbnail layouts for this video premise and a test that changes one variable.”
- **Growth:** “Use these last 90 days of exported channel metrics to propose two audience-first experiments.”
- **Code:** “Inspect the existing Flask routes and tests before adding this feature; preserve authentication and downloads.”
- **Orchestration:** “Route this end-to-end creator campaign into the minimum useful research, script, short-form, thumbnail, and audio workflows.”

## Files and archives

- Individual skill source: `claude_skills/<skill-name>/SKILL.md`
- Individual skill ZIPs: `claude_skills/dist/<skill-name>.zip`
- Master ZIP: `claude_skills/dist/meu-tube-claude-agent-skills.zip`
- Research and install/integration documentation: this directory and the master ZIP

All skills follow the Agent Skills `name`/`description` YAML frontmatter convention. They provide workflows and prompts, not bundled AI models, external API credentials, automatic access to analytics, or a guarantee of generated media.
