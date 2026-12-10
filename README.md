# Session Annotator

Session Annotator **v1.1.0** is a private, self-hosted web application for reviewing tabletop role-playing game recordings alongside segmented, timestamped transcripts. It synchronizes transcript lines with audio playback and guides the reviewer through speaker attribution one segment at a time.

The application supports multiple sessions, persistent review progress, reusable speaker tags, session-specific speakers, and explicit **Unknown** and **Irrelevant** review states. It provides annotated JSON and readable text exports while preserving the uploaded source recording and transcript.

Session Annotator is designed for a single owner using a mobile or desktop browser. Reviewers can optionally dictate a replacement for a transcript line using browser speech recognition or the optional, separately containerized Speaches service. Speech recognition produces a draft; the reviewer reviews and accepts it, then assigns a speaker. An edited badge marks corrected lines when revisiting them. The interface is available in English and French (international). Self-hosted recognition uses a multilingual Whisper model that is downloaded on demand; the app reports when it is ready. The app does not identify speakers automatically, generate chapters, or integrate with a campaign vault. Corrections are stored as annotation data; uploaded source transcripts and recordings remain unchanged.

## Deployment

The default Docker Compose stack starts the web app and the separate Speaches speech service. To run without speech recognition services, start only the app:

```sh
docker compose up --build -d annotator
```

For speech-assisted correction, start both containers with `docker compose up --build -d`. In either mode, sign-in is required. Keep the service on loopback or a trusted private network; do not expose it through public port forwarding. Browser microphone recording requires a browser secure context (HTTPS or localhost); the exact behavior of browser speech recognition depends on the browser and its configured recognition service.

### Portainer with Traefik

For a Git-based Portainer stack, use `docker-compose.yml` as the **Compose path** and `deploy/portainer/compose.traefik.yml` as an **Additional path**. Portainer merges the override with the main file, which continues to build the app from the checked-out source and deploys the Speaches service and existing data volumes.

Set these values in the stack's **Environment variables** section in Portainer. Keep passwords and private host/network values out of the public repository:

| Variable | Value |
| --- | --- |
| `APP_PASSWORD` | A unique owner password of at least 12 characters |
| `APP_SECRET` | A random signing secret of at least 32 characters |
| `PUBLIC_BASE_URL` | The full HTTPS origin, such as `https://annotator.example.net` |
| `TRAEFIK_HOST` | The hostname only, such as `annotator.example.net` |
| `APP_PORT` | Optional host-published port for direct access; defaults to `8080` |
| `APP_CONTAINER_PORT` | App's internal listen port used by Docker and the Traefik service label; defaults to `8000` |

The override creates `annotator-nw` for the app and Speaches and joins the existing external Docker network `traefik-nw`; attach Traefik to that same network. `traefik-nw` must already exist on the Docker endpoint where the stack is deployed, and Traefik must have a certificate resolver named `letsencrypt`. Keep Traefik's access boundary private. The existing `APP_BIND_IP` port mapping remains loopback-bound by default; Traefik reaches the app over `traefik-nw` and uses `APP_CONTAINER_PORT`, not the host-published `APP_PORT`. For example, `APP_PORT=5000` and `APP_CONTAINER_PORT=3579` publish `5000:3579` on the host while Traefik routes to port `3579` on the app container.

See the [GitHub Wiki](https://github.com/jfdubois/session_annotator/wiki) for setup, upgrade, privacy, and user instructions.

## Interface preview

**Workspace** — sessions, review progress, and available exports.

![Session Annotator workspace](screenshots/workspace.png)

**Guided player** — synchronized transcript context, playback controls, and speaker choices for an unreviewed line.

![Session Annotator guided player](screenshots/session-player.png)

**Speech recognition settings** — choose text-only editing, browser recognition, or the optional self-hosted service and select a recognition language.

![Session Annotator speech recognition settings](screenshots/speech-settings.png)

**Interface language** — switch between English and French (international).

![Session Annotator interface language settings](screenshots/language-settings.png)
