<p align="center">
  <img src="app/client/src/assets/logo.svg" alt="Clipdings logo" width="128" height="128">
</p>

<h1 align="center">Clipdings</h1>

<p align="center">
  A self-hosted home for your friend group's game clips:<br>
  share them, find out who said what, and remember the running gags.
</p>

<p align="center">
  <a href="https://github.com/nicojeske/clipdings/releases"><img alt="Release" src="https://img.shields.io/github/v/release/nicojeske/clipdings"></a>
  <a href="LICENSE"><img alt="License: GPL-3.0" src="https://img.shields.io/badge/license-GPL--3.0-blue"></a>
</p>

> Clipdings started as a fork of [Fireshare](https://github.com/fireshare-app/fireshare) by Shane Israel and contributors. It has been modified since September 2026 and has been developed independently since December 2026. It is not affiliated with or supported by the Fireshare project: please report Clipdings problems [here](https://github.com/nicojeske/clipdings/issues).

![The clip library](.github/images/clipdings/library.png)

## What it does

### Knows what happens in a clip

Optional, and on only when you set an [OpenRouter](https://openrouter.ai) API key. It sends clip audio and frames to third-party models, and you pay for that usage.

- **Transcripts** with time-coded words, split by speaker, with probably misheard words marked
- **Speaker names**: confirm who is talking once, and later clips get suggestions from that voice
- **Key moments and summaries**, so a clip can be judged without watching it
- **Review editor** to correct words and speakers, including people talking over each other

![A clip with its key moment and summary](.github/images/clipdings/clip.png)

![The review editor](.github/images/clipdings/review.png)

### Remembers your group

- **Persons**: the people in your group, apart from the accounts they upload with
- **Group Lore**: nicknames, facts, running gags and the group's own words, which agents suggest and an admin accepts
- **Tracks**: keep game, microphone, voice chat and other sound apart, and mix them per clip

![Group Lore](.github/images/clipdings/lore.png)

### Feeds your tools

- A read-only **library API** and the [`fireshare-lib`](clients/library) Python client
- [API tokens](docs/ApiTokens.md) to upload and review from scripts and apps
- Marking clips that went into a published highlight compilation

### Shares clips

- Unique links with rich previews, public and private feeds, password protection
- Organisation by game, folder and tag, with view counts and trimming
- Uploads, images as well as videos, RSS, [Discord and webhook notifications](docs/Notifications.md)
- [Users and permissions](docs/Users.md), Discord sign-in, [two-factor authentication and IP whitelist](docs/Security.md)
- [Transcoding and HDR tone mapping](docs/Transcoding.md)

Supported files: `.mp4`, `.m4v`, `.mov` and `.webm` with H.264, H.265, AV1 or VP9. The original file is served as it is and never modified.

<sub>Screenshots show made-up people and games. Footage: <a href="https://mango.blender.org">Tears of Steel</a>, © Blender Foundation, CC BY 3.0.</sub>

## Installation

Clipdings runs in Docker. The published image is `ghcr.io/nicojeske/clipdings:latest-lite` (amd64 and arm64, CPU transcoding). For NVIDIA GPU transcoding, [build the full image yourself](docs/Transcoding.md).

```yaml
services:
  clipdings:
    container_name: clipdings
    image: ghcr.io/nicojeske/clipdings:latest-lite
    ports:
      - "8080:80"
    volumes:
      - /path/to/data:/data            # database
      - /path/to/processed:/processed  # posters and other generated files
      - /path/to/videos:/videos        # your clips
      - /path/to/images:/images        # your images
    environment:
      - ADMIN_USERNAME=your-admin-username
      - ADMIN_PASSWORD=your-admin-password
      - DOMAIN=                        # public domain, needed for link previews
      - PUID=1000                      # owner of the mounted folders (run `id`)
      - PGID=1000
      # - OPENROUTER_API_KEY=          # turns on transcripts and summaries
```

```sh
docker compose up -d
```

Then open `http://localhost:8080`. All settings are listed in [EnvironmentVariables.md](docs/EnvironmentVariables.md), and common problems in [TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

### Coming from Fireshare

The internals keep the `fireshare` name: environment variables, volume paths and the database are unchanged. Clipdings has its own database migrations on top of Fireshare's, so **back up `/data` first**, and don't expect to switch back.

## Development

Needs Python 3, Node.js and ffmpeg.

```sh
git clone https://github.com/nicojeske/clipdings.git
cd clipdings
./run_local.sh                  # backend, reads .env.dev
cd app/client && npm install && npm start
```

Open `http://localhost:3000`. The words this project uses are defined in [GLOSSARY.md](GLOSSARY.md).

## Contributing

This is a personal project. Issues are welcome; please open one before writing a pull request. There is no promise of a reply or a merge.

## Support

- Clipdings: [ko-fi.com/nicojeske](https://ko-fi.com/nicojeske)
- Fireshare, which Clipdings is built on: [GitHub Sponsors](https://github.com/sponsors/ShaneIsrael) or [ko-fi.com/fireshare](https://ko-fi.com/fireshare)

## License

[GNU General Public License v3.0](LICENSE).

- Fireshare: copyright Shane Israel and the Fireshare contributors
- Changes in Clipdings: copyright Nico Jeske, 2026
