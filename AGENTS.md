<!-- GSD:project-start source:PROJECT.md -->
## Project

**Session Annotator**

A private, self-hosted, mobile-first web app for reviewing long tabletop RPG recordings alongside their original timestamped transcripts. The owner assigns character/speaker tags with one tap; guided playback stops at segments that have not been reviewed and resumes after an assignment or an explicit Irrelevant/Unknown flag.

The app preserves the original transcript and recording, stores annotation progress durably, and exports a compact annotated segments array plus speaker-tag definitions for a separate writing workflow. It does not produce or correct transcripts.

**Core Value:** The owner can review and label transcript segments on a phone in short sessions without losing their place or silently passing an unreviewed segment.

### Constraints

- **Privacy**: Keep original recordings and transcript datasets out of Git. The entire `samples/` directory is ignored.
- **Deployment**: Private, self-hosted, single-owner service targeted to the owner's dedicated Portainer VM on a trusted private LAN. Do not expose unauthenticated media/API access to the public internet. Never commit private hostnames, addresses, credentials, or reference media/transcripts.
- **Mobile**: First milestone must be exercised on an actual phone over the intended access path.
- **Integrity**: Never mutate source text/times or overwrite the source file. The exported segment speaker value reflects the human/system review; omit it when unreviewed. Keep the original source on the server unchanged.
- **Playback**: Use media time as the source of truth; retain untranscribed gaps and never cross an unreviewed segment end unnoticed.
- **Scope**: No transcription, AI correction, vault integration, or chapter generation.
<!-- GSD:project-end -->

<!-- GSD:stack-start source:STACK.md -->
## Technology Stack

Proposed initial stack (to confirm during Phase 1): Vue 3 + TypeScript, FastAPI, SQLite, and Docker Compose. See `.planning/research/TECHNICAL-VALIDATION.md`; retain the option to simplify after the playback proof of concept.
<!-- GSD:stack-end -->

<!-- GSD:conventions-start source:CONVENTIONS.md -->
## Conventions

Conventions not yet established. Will populate as patterns emerge during development.
<!-- GSD:conventions-end -->

<!-- GSD:architecture-start source:ARCHITECTURE.md -->
## Architecture

Recommended shape: one same-origin private web application; SQLite for annotations/progress and host filesystem storage for immutable source media/transcripts. Serve FLAC with HTTP byte ranges. See `.planning/research/TECHNICAL-VALIDATION.md` and `.planning/ROADMAP.md`.
<!-- GSD:architecture-end -->

<!-- GSD:skills-start source:skills/ -->
## Project Skills

No project skills found. Add skills to any of: `.claude/skills/`, `.agents/skills/`, `.cursor/skills/`, `.github/skills/`, or `.codex/skills/` with a `SKILL.md` index file.
<!-- GSD:skills-end -->

<!-- GSD:workflow-start source:GSD defaults -->
## GSD Workflow Enforcement

Before using Edit, Write, or other file-changing tools, start work through a GSD command so planning artifacts and execution context stay in sync.

Use these entry points:
- `/gsd-quick` for small fixes, doc updates, and ad-hoc tasks
- `/gsd-debug` for investigation and bug fixing
- `/gsd-execute-phase` for planned phase work

Do not make direct repo edits outside a GSD workflow unless the user explicitly asks to bypass it.
<!-- GSD:workflow-end -->



<!-- GSD:profile-start -->
## Developer Profile

> Profile not yet configured. Run `/gsd-profile-user` to generate your developer profile.
> This section is managed by `generate-claude-profile` -- do not edit manually.
<!-- GSD:profile-end -->
