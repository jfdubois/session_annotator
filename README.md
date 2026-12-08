# Session Annotator

Session Annotator is a private, self-hosted web application for manually reviewing tabletop role-playing game recordings alongside segmented, timestamped transcripts. It synchronizes transcript lines with audio playback and guides the reviewer through speaker attribution one segment at a time.

The application supports multiple sessions, persistent review progress, reusable speaker tags, session-specific speakers, and explicit **Unknown** and **Irrelevant** review states. It provides annotated JSON and readable text exports while preserving the uploaded source recording and transcript.

Session Annotator is designed for a single owner using a mobile or desktop browser. It provides human-led annotation only: it does not transcribe audio, identify speakers automatically, correct transcript text, generate chapters, or integrate with a campaign vault.

## Interface preview

**Workspace** — sessions, review progress, and available exports.

![Session Annotator workspace](screenshots/workspace.png)

**Guided player** — synchronized transcript context, playback controls, and speaker choices for an unreviewed line.

![Session Annotator guided player](screenshots/session-player.png)
