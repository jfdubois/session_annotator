# Session Annotator

Private, mobile-first playback and manual annotation for segmented TTRPG transcripts. Import a matching transcript JSON and FLAC recording, review synchronized subtitles, and assign speakers. The app does not transcribe audio, use AI attribution/correction, generate chapters, or integrate with a vault.

## Run the self-hosted app

1. Install Docker Compose.
2. Copy `.env.example` to `.env`; set a unique `APP_PASSWORD` and a random `APP_SECRET` of at least 32 characters.
3. Run `docker compose up --build -d`.
4. Open `http://127.0.0.1:8080` and sign in.
5. Import the matching segmented `.json` and `.flac` files from the Sessions library.

The default bind is loopback. To view the app on a phone connected to the same trusted home Wi-Fi, set `APP_BIND_IP` in `.env` to the server's private LAN address, restart Compose, and open `http://<that-address>:8080` on the phone. Do not configure router port forwarding or expose the app to the public internet. Use an authenticated private network such as a VPN for access away from home.

## Review workflow

- Reusable speaker tags are created and described in **Settings**. Speaker tags can also be added for the current audio session from the player.
- Speakers created in the player belong only to that audio session. At an unassigned gate, **Create and assign** creates and assigns the new speaker in one action.
- Assign every segment explicitly. **Unknown** and **Irrelevant** are distinct review choices and both count as reviewed.
- Speaker annotations and playback position are stored on the server. Refresh or sign in on another device to continue; restored playback stays paused.
- **Next unreviewed** searches from the current playback position, wraps to earlier pending lines if needed, and never marks anything reviewed merely by seeking.
- The playback preference for skipping to the next sentence after a speaker assignment is off by default. An automatic gate resumes from the sentence boundary; manual pause remains paused.
- The Sessions library lists progress, downloads the annotated JSON, and can delete a project and its uploaded files from the server while preserving reusable workspace tags.

The export is a derived JSON file with three top-level fields: `speaker_tags`, `system_tags`, and `segments`. It includes speaker names and descriptions, definitions for **Irrelevant** and **Unknown**, and every transcript segment with its text and timing. Reviewed speaker values replace the unreliable source diarization; unreviewed segments have no `speaker` field. The uploaded source JSON and FLAC are not overwritten.

## Storage and privacy

The Docker Compose `./data:/data` volume stores uploaded recordings, immutable source transcripts, annotation state, and catalogs across container rebuilds/restarts. `./data`, `samples/`, `.env`, and source media/transcripts are ignored by Git. Uploaded files are assigned generated IDs; the app does not derive storage paths from session names.

The app uses one owner password and a signed HTTP-only session cookie. Cookie security is enabled when `PUBLIC_BASE_URL` uses HTTPS. Keep access on a trusted private network and update dependencies before any long-running deployment. Back up `./data` while the container is stopped or using a consistent SQLite backup method.

## Version 1 release process

This is the release checklist, not the full user guide. Detailed installation and view-by-view documentation will be written when requested.

1. Finish the remaining Version 1 features and confirm the requirements and export format.
2. Deploy the app on the Portainer VM with persistent storage, authentication, and a private access boundary. Choose the HTTPS approach for the private service; Android PWA installation stays deferred until a trusted HTTPS origin is available.
3. Validate import, tagging, resume across devices, export contents, project deletion, and backup/restore on the deployed service. Repeat Android install and standalone-mode checks only if HTTPS is enabled.
4. Prepare release documentation and screenshots after the deployed workflows are stable.
5. Get owner approval, set the `v1.0.0` release version, and publish the container and repository documentation.

## Local development

Install Python 3.12+, Node 22+, and FFmpeg/FFprobe. Backend: `cd backend && python -m pip install -e '.[test]' && APP_PASSWORD='a-private-password' APP_SECRET='a-random-secret-with-at-least-32-characters' uvicorn app.main:app --reload --port 8000`.

Frontend in another terminal: `cd frontend && npm install && npm run dev`. Open the URL printed by Vite; it proxies `/api` to port 8000.
