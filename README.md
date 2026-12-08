# Session Annotator

Private, mobile-first playback and manual annotation for segmented TTRPG transcripts. Import a matching transcript JSON and FLAC recording, review synchronized subtitles, and assign speakers. The app does not transcribe audio, use AI attribution/correction, generate chapters, or integrate with a vault.

## Run the self-hosted app

1. Install Docker Compose.
2. Copy `.env.example` to `.env`; set a unique `APP_PASSWORD` and a random `APP_SECRET` of at least 32 characters.
3. Run `docker compose up --build -d`.
4. Open `http://127.0.0.1:8080` and sign in.
5. Import the matching segmented `.json` and `.flac` files from the Sessions library.

The default bind is loopback. To view the app on a phone connected to the same trusted home Wi-Fi, set `APP_BIND_IP` in `.env` to the server's private LAN address, restart Compose, and open `http://<that-address>:8080` on the phone. Do not configure router port forwarding or expose the app to the public internet. Use an authenticated private network such as a VPN for access away from home.

## Portainer deployment and recovery

For a Portainer Git-backed Stack, select **Stacks → Add stack → Git repository**, use `https://github.com/jfdubois/session_annotator.git`, choose the branch being reviewed (`dev` for prerelease checks; `main` after release), and set the Compose path to `docker-compose.yml`. Supply these stack environment variables in Portainer; never put real values in the repository:

- `APP_PASSWORD`: unique owner password with at least 12 characters.
- `APP_SECRET`: randomly generated secret with at least 32 characters.
- `APP_BIND_IP`: keep `127.0.0.1` for local-only use, or use the VM's private LAN address for trusted Wi-Fi access. Do not use router port forwarding.
- `APP_PORT`: host port, normally `8080`.
- `DATA_PATH`: an absolute, persistent directory on the VM, such as `/opt/session-annotator/data`. Ensure the container can write to it before deployment.
- `PUBLIC_BASE_URL`: leave empty for private HTTP; set the exact HTTPS origin only after a trusted private HTTPS endpoint is configured.

The Compose file keeps media and database storage separate:

- `DATA_PATH` is mounted at `/data` and stores uploaded recordings, source transcripts, and session media files. Point it at a persistent host directory; it can be on a remote CIFS/SMB mount.
- The explicitly named Docker volume `annotator_db` is mounted at `/database`; SQLite stores its database at `/database/annotator.sqlite3`. Keep this volume when updating or removing/recreating the Stack. It is local Docker storage and should not be placed on the CIFS/SMB share.

When moving an existing deployment from the old layout, stop the old Stack first and back up both its data directory and database. If `annotator.sqlite3` exists in the configured `DATA_PATH`, copy it into the new named volume before starting the updated Stack. Substitute the same absolute host path configured as `DATA_PATH`; this helper does not change the host mount:

```sh
docker volume create annotator_db
docker run --rm \
  -v annotator_db:/database \
  -v "/absolute/path/to/DATA_PATH:/source:ro" \
  alpine:3.22 sh -eu -c 'if [ -f /source/annotator.sqlite3 ]; then test ! -e /database/annotator.sqlite3; cp -p /source/annotator.sqlite3 /database/annotator.sqlite3; fi'
```

The copy is intentionally refused if the target database already exists. If there was no database in `DATA_PATH`, the application will initialize an empty database in the volume. Then redeploy the updated Compose stack with the same `DATA_PATH`.

For a consistent backup, stop the Stack and back up **both** the complete `DATA_PATH` contents and the `annotator_db` volume before starting it again. For example, back up media files from the host's configured data directory and archive the database volume:

```sh
mkdir -p ./backups
tar -C "/absolute/path/to/DATA_PATH" -czf ./backups/session-media.tar.gz .
docker run --rm -v annotator_db:/database:ro -v "$PWD/backups:/backup" alpine:3.22 \
  tar -C /database -czf /backup/annotator-db.tar.gz .
```

Keep both archives from the same stopped-stack backup together in protected storage. To recover, stop the Stack and restore into the configured media directory and an empty `annotator_db` volume. The database restore command below clears the existing volume contents, so use it only after confirming the backup pair and stopping the application:

```sh
tar -C "/absolute/path/to/DATA_PATH" -xzf ./backups/session-media.tar.gz
docker run --rm -v annotator_db:/database -v "$PWD/backups:/backup:ro" alpine:3.22 sh -eu -c \
  'find /database -mindepth 1 -maxdepth 1 -exec rm -rf {} +; tar -C /database -xzf /backup/annotator-db.tar.gz'
```

Confirm media directory ownership/permissions, then start the Stack. Do not remove the named volume during routine Stack updates. Do not commit backups; they contain private recordings, transcripts, and annotations. Confirm the session list and a downloaded JSON export after recovery.

## Review workflow

- Reusable speaker tags are created and described in **Settings**. Speaker tags can also be added for the current audio session from the player.
- Speakers created in the player belong only to that audio session. At an unassigned gate, **Create and assign** creates and assigns the new speaker in one action.
- Assign every segment explicitly. **Unknown** and **Irrelevant** are distinct review choices and both count as reviewed.
- Speaker annotations and playback position are stored on the server. Refresh or sign in on another device to continue; restored playback stays paused.
- **Next unreviewed** searches from the current playback position, wraps to earlier pending lines if needed, and never marks anything reviewed merely by seeking.
- The playback preference for skipping to the next sentence after a speaker assignment is off by default. An automatic gate resumes from the sentence boundary; manual pause remains paused.
- The Sessions library lists progress, downloads the annotated JSON or readable timestamped text, and can delete a project and its uploaded files from the server while preserving reusable workspace tags.

The JSON export is a derived file with three top-level fields: `speaker_tags`, `system_tags`, and `segments`. It includes speaker names and descriptions, definitions for **Irrelevant** and **Unknown**, and every transcript segment with its text and timing. Reviewed speaker values replace the unreliable source diarization; unreviewed segments have no `speaker` field. The text export contains every segment as `[HH:MM:SS] Speaker: text`, using **Unreviewed**, **Irrelevant**, and **Unknown** as explicit statuses. The uploaded source JSON and FLAC are not overwritten.

## Storage and privacy

The Docker Compose `${DATA_PATH:-./data}:/data` mount stores uploaded recordings, immutable source transcripts, and session media files. The persistent `annotator_db:/database` named volume stores SQLite annotations, progress, and catalogs. `./data`, `samples/`, `.env`, and source media/transcripts are ignored by Git. Uploaded files are assigned generated IDs; the app does not derive storage paths from session names.

The app uses one owner password and a signed HTTP-only session cookie. Cookie security is enabled when `PUBLIC_BASE_URL` uses HTTPS. Keep access on a trusted private network and update dependencies before any long-running deployment. Back up both `DATA_PATH` and the `annotator_db` named volume together while the Stack is stopped.

## Version 1 release process

This is the release checklist, not the full user guide. Detailed installation and view-by-view documentation will be written when requested.

1. Complete owner acceptance of the speaker palette, persistent assignment, and readable text export.
2. Deploy the app on the Portainer VM using a fixed persistent data path, authentication, and a private access boundary. Android PWA installation stays deferred until a trusted HTTPS origin is available.
3. Validate import, tagging, resume across devices, export contents, project deletion, and backup/restore on the deployed service.
4. Get owner approval, set the `v1.0.0` release version, and publish the release on `main`. Write the expanded user documentation and screenshots after the deployed workflows are stable.

## Local development

Install Python 3.12+, Node 22+, and FFmpeg/FFprobe. Backend: `cd backend && python -m pip install -e '.[test]' && APP_PASSWORD='a-private-password' APP_SECRET='a-random-secret-with-at-least-32-characters' uvicorn app.main:app --reload --port 8000`.

Frontend in another terminal: `cd frontend && npm install && npm run dev`. Open the URL printed by Vite; it proxies `/api` to port 8000.
