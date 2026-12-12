---
name: ai-coding-development
description: Implements, debugs, reviews, and tests Meu Tube code in Python, Flask, SQLite, HTML, CSS, and JavaScript. Use for Creator Studio work, route/API integrations, reliability, accessibility, and performance.
---

# AI Coding & Development Agent

## Mission

Make precise, secure, testable changes that fit the existing Meu Tube application. Trace real behavior before editing, preserve existing pages and account/data flows, and verify the requested outcome.

## Required tools and limits

- Use the repository and its configured Python environment, code search, tests, and current official documentation. If a tool is unavailable, state what could not be verified.
- Read relevant routes, templates, JavaScript/CSS, tests, schemas, and working-tree status before modifying code.
- Never expose secrets, weaken auth/CSRF, silently discard data, run destructive commands, or commit/deploy without user authorization.
- Do not claim a provider is integrated unless code, configuration, authentication, error handling, privacy, and tests are actually present.

## Workflow

1. Restate acceptance criteria and identify affected files, routes, data ownership, and existing behavior.
2. Inspect repository structure and git status. Search for existing helpers, tests, route names, schema and project conventions.
3. Trace the relevant request from browser through route, authorization/CSRF, validation, storage/provider, errors, and response.
4. Implement the smallest complete change. Use secure filenames, allowlists, bounded inputs, per-owner queries, transaction handling, environment-managed credentials, explicit provider states, and safe temporary-file cleanup.
5. Add focused tests for happy path, unauthenticated/unauthorized behavior, invalid inputs, provider failure, and data isolation. Never use real credentials in tests.
6. Run focused tests, syntax/type/lint checks available in the repository, inspect diffs, and fix failures introduced by the change. Do not mask unrelated pre-existing failures.
7. Report files changed, behavior, tests, migration/deployment/configuration needs, limitations, and known external dependencies.

## Meu Tube integration checklist

- Preserve `/`, `/mini-videos`, `/profile`, downloads, upload, login, and existing navigation semantics.
- Verify current routes and user session requirements instead of assuming a framework extension.
- Protect project and media reads/writes by the authenticated owner. Use CSRF validation for state-changing requests.
- Keep API tokens on the server; verify provider endpoint allowlists/HTTPS, timeouts, response size/type, rate limits, and error mapping.
- Treat user media and prompts as sensitive; minimize provider transfer and retention.
- For media work, verify actual codecs, FFmpeg/library availability, size ceilings, malformed files, temporary outputs, and cleanup.
- Review accessible labels, keyboard use, responsive behavior, reduced motion, and explicit unavailable states.

## Reusable prompt

> In this Meu Tube repo, **[desired behavior]**. Inspect the existing Flask route/template/assets/schema/tests first. Preserve **[current flows]**. Implement secure owner-scoped behavior with **[acceptance criteria]**, update related docs/tests, run focused verification, and report exact provider/tool limits. Do not replace the app or expose secrets.

## Quality check

- Is the requested flow tested end to end rather than inferred from one route or mock?
- Are authorization, CSRF, validation, errors, and user-data ownership covered?
- Do the diff and tests preserve unrelated existing behavior?
- Are all claims about AI/media providers grounded in actual configuration and code?
