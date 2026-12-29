# API Tokens

API tokens let a script, a capture box, or any other tool push videos and
images into Clipdings without a password and without a browser session. They
also let such a tool, SteamReplay for one, read and correct the transcripts of
the clips its owner may review (see [Reading and correcting transcripts](#reading-and-correcting-transcripts)),
and the token of an admin's account sends and judges [Lore Suggestions](#lore-suggestions).

A token belongs to one user and carries nothing of its own: every request re-reads
that account, so the upload lands with the owner's name on it and obeys whatever
permissions they hold *at that moment*. Take away their `upload` permission,
disable the account, or delete it, and every token they made stops working on the
next call.

Tokens never expire. They end when you delete or regenerate them.

## Creating a token

Any account with the **Upload** permission (and every administrator) can make one:

**Settings → Security → API Tokens → Create token**

Name it after the machine or tool that will use it, so you know which one to
revoke later. The secret is shown **once**, on creation — Clipdings stores only a
sha256 of it and cannot show it again. If you lose it, regenerate the token to get
a new secret; the old one stops working immediately.

Each account may hold up to 20 tokens.

## Connecting an app instead

An app can get a token of its own without anybody copying a secret. This also
works for accounts that sign in with Discord and have no password. It is a
device-code flow, like signing in on a TV:

1. The app calls `POST /api/connect/start` with `{"client_name": "SteamReplay on DESKTOP-X"}`.
   The answer is `{device_code, user_code, verification_path, expires_in, interval}`.
   The request lives `expires_in` seconds (600). Each IP may start 20 requests per 5 minutes.
2. The app opens `<server><verification_path>` (`/connect?code=K7QM-2XPD`) in the
   browser and shows `user_code`. The page sends the user through the login if
   needed, names the app and shows the code, and asks them to **Allow** or **Deny**.
3. The app polls `POST /api/connect/token` with `{"device_code": "…"}` every
   `interval` seconds. The answer is `{"status": "pending"}`, `"denied"` or `"expired"`, or
   `{"status": "approved", "username": "…", "token": {…, "secret": "fsk_…"}}`.

The token is created on the poll that collects it, after re-checking the account.
It counts towards the 20 tokens and shows up in the list under the app's name. The
request can be collected once. Only the sha256 of the device code is stored, and
unknown device codes count towards the same per-IP throttle as bad tokens.

The session routes behind the page are `GET /api/connect/<user_code>`,
`POST /api/connect/<user_code>/approve` and `POST /api/connect/<user_code>/deny`.
They need the **Upload** permission.

An app disconnects with `DELETE /api/upload/token`, which deletes the token that
authenticates the request.

## Uploading

```
POST /api/upload/token
Authorization: Bearer <token>
Content-Type: multipart/form-data
```

One file per request. Whether it is filed as a video or an image is decided by its
extension — `mp4`, `m4v`, `mov`, `webm` for video; `jpg`, `jpeg`, `png`, `webp`,
`gif` for images. Anything else is rejected with a 400.

| Field | Required | Description |
| --- | --- | --- |
| `file` | yes | The media to upload. |
| `title` | no | Title for the item. Without it, Clipdings uses the filename. |
| `folder` | no | Destination folder under the media root. Defaults to the configured upload folder. |
| `game_id` | no | Clipdings game id to link the upload to. |
| `game` | no | Game *name*, matched case-insensitively against games already in the library. Ignored when `game_id` is given; a name that matches nothing is a 400. |
| `tag_ids` | no | Comma-separated tag ids. |
| `lastModified` | no | The file's original modified time, in milliseconds since the epoch. When the file carries no date in its metadata or its name, the item is dated by this instead of the moment the upload finished. Missing or future values are ignored. |
| `recordedAt` | no | When the clip was really recorded, as an ISO-8601 time with a UTC offset. Overrides every other date. Videos only. |
| `kind`, `reason`, `quote` | no | The Source Note: what the uploading tool says about the clip. Videos only. |
| `uses` | no | Comma-separated video ids of the clips a Highlight Compilation was cut from. Only read with `kind=highlight_compilation`; an unknown id is a 400. |
| `recorder_id` | no | Id of the Person whose microphone is on the clip's Mic Track; see [Who was recording](#who-was-recording). |

The token goes in a header, never a query string — a URL ends up in proxy access
logs and shell history. `X-Fireshare-Token: <token>` works as an alternative to
`Authorization: Bearer`.

```bash
curl -X POST https://fireshare.example.com/api/upload/token \
  -H "Authorization: Bearer fsk_your_token_here" \
  -F "file=@clip.mp4" \
  -F "title=Ace on Ascent" \
  -F "folder=uploads" \
  -F "game=VALORANT"
```

A successful upload returns `201` and describes where the file landed:

```json
{
  "status": "accepted",
  "media_type": "video",
  "filename": "clip.mp4",
  "folder": "uploads",
  "video_id": "9f2c..."
}
```

`video_id` is the id the new video will have in the library; an image upload
doesn't carry it.

`accepted` rather than `complete`: the file is on disk and Clipdings has started
scanning it in the background, exactly as it does for a browser upload. The item
appears in the library once that finishes.

### Who was recording

`recorder_id` says who is on the Mic of a clip that comes with separate Tracks
(Mix, Game, Mic, Voice, Other). That Person becomes the clip's Recorder, also
when the upload goes through a shared account. Get the ids from `persons` in the
[upload options](#persons).

| `recorder_id` | What happens |
| --- | --- |
| a Person's id | That Person is the Recorder. If they are deleted later, the Recorder is unknown. |
| missing or empty | The Recorder is the Person linked to the uploading account, also when that link is made later. Without a link it is unknown. |
| a number that is no Person's id | The upload is accepted and the field is treated as missing. |
| anything else | `400`, and nothing is stored. On a chunked upload the parts already sent are deleted too. |

The field is ignored for images and for clips without Tracks: there the Recorder
is always the Person linked to the uploading account. It adds no tag to the clip.
A Clipdings older than this field ignores it.

### Highlight Compilations

A video uploaded with `kind=highlight_compilation` is a Highlight Compilation: it
is never enriched and the library client's clip listing (`clips --from --to`)
leaves it out. Each clip named in `uses` shows it in its Clip Context:

```json
"used_in": [{ "video_id": "9f2c...", "title": "Friday reel", "uploaded_at": "2026-12-15T20:00:00+00:00" }]
```

Deleting the compilation removes those entries.

### Responses

| Status | Meaning |
| --- | --- |
| `201` | Stored; scanning has started. |
| `400` | No file, unsupported extension, an unknown game name, an unknown clip in `uses`, an invalid `recordedAt`, or a `recorder_id` that is no number. |
| `401` | Missing, unknown, or revoked token. |
| `409` | This video is already in the library; the body identifies the existing one. |
| `413` | The file is over the demo-mode upload limit (demo instances only). |
| `429` | Too many invalid tokens from this address. Retry after the `Retry-After` header. |
| `503` | An image was uploaded but `IMAGE_DIRECTORY` is not configured. |

## Uploading in chunks

Large videos can go up a piece at a time instead of in one request:

```
POST /api/upload/token/chunked
Authorization: Bearer <token>
Content-Type: multipart/form-data
```

Send each chunk as its own request, in any order, using the same `checkSum`
throughout. Every request but the last answers `202` with a count of the parts
held so far; whichever one completes the set reassembles the file and answers
`201` exactly as `/api/upload/token` does — including the `409` when the finished
video turns out to be a duplicate.

```json
{ "status": "partial", "received": 18, "total": 34 }
```

`received` is what is on the server right now, not what you have sent. If it is
lower than the number of chunks you have had accepted, the set is gone — see
*Losing a set*, below — and the upload must start again under a fresh `checkSum`.

| Field | Required | Description |
| --- | --- | --- |
| `blob` | yes | This chunk's bytes. |
| `chunkPart` | yes | 1-based index of this chunk. |
| `totalChunks` | yes | How many chunks make up the file (max 20000). |
| `checkSum` | yes | A caller-chosen id grouping the chunks. `A-Z a-z 0-9 _ -` only. |
| `fileName` | yes | The finished file's name; its extension picks video or image. |
| `fileSize` | yes | The finished file's size in bytes, verified after reassembly. |

**`folder` must be identical on every chunk.** It decides which directory the
parts are written into, so a chunk that names a different folder — or omits it,
and so lands in the default — leaves its part somewhere the completing request
will not look. The set then never completes and the upload sits at `202` forever.

`title`, `game_id`, `game`, `tag_ids`, `lastModified`, `recordedAt`, `kind`,
`reason`, `quote`, `uses` and `recorder_id` are read from whichever request completes
the set. Since you cannot know in advance which one that is, send them on every
chunk as well.

Pick a `checkSum` that is unique per upload; two files sharing one will have their
chunks mixed together. A content hash of the file is the obvious choice, and is
where the name comes from — though if the same file may be uploaded to two folders
at once, add something to tell the two apart.

Send one file's chunks one at a time. Two requests that both observe a complete
set will both try to reassemble it, and the one that loses finds the parts already
consumed and answers `500`. Uploading several *files* at once is fine.

### Losing a set

Parts live on disk until the upload completes. They survive a restart, and are
swept only once they are a day old — so an interrupted upload can usually be
resumed by sending the chunks that were never accepted.

Two things end a set early, and both look the same from outside: the daily sweep
catching an upload that took longer than that, and anything that clears the media
directory underneath Clipdings. Either way the `received` count in the `202` drops
below what you have sent, which is the signal to discard the `checkSum` and start
the file again.

A `500` reading `File size mismatch after reassembly` is also a start-over rather
than something to retry a chunk against: reassembly consumes the parts as it goes,
so there is nothing left to resume from.

```bash
# 8 MiB chunks, in order
split -b 8388608 -d -a 4 big.mp4 chunk_
total=$(ls chunk_* | wc -l | tr -d ' ')
size=$(wc -c < big.mp4 | tr -d ' ')
id=$(shasum -a 256 big.mp4 | cut -c1-32)

i=1
for c in chunk_*; do
  curl -X POST https://fireshare.example.com/api/upload/token/chunked \
    -H "Authorization: Bearer fsk_your_token_here" \
    -F "blob=@$c" \
    -F "chunkPart=$i" \
    -F "totalChunks=$total" \
    -F "checkSum=$id" \
    -F "fileName=big.mp4" \
    -F "fileSize=$size" \
    -F "title=A long clip"
  i=$((i + 1))
done
```

## Listing folders, games, tags and Persons

To offer real choices rather than making a user type a folder name from memory:

```bash
curl https://fireshare.example.com/api/upload/token/options \
  -H "Authorization: Bearer fsk_your_token_here"
```

```json
{
  "default_folder": "uploads",
  "folders": {
    "video": ["uploads", "clips"],
    "image": ["uploads", "screenshots"]
  },
  "games": [
    { "id": 3, "name": "VALORANT", "steamgriddb_id": 12345 }
  ],
  "tags": [
    { "id": 7, "name": "Clutch", "color": "#FF5733" }
  ],
  "persons": [
    { "id": 2, "name": "Alice" }
  ]
}
```

Every game in the library is listed, including ones with nothing linked to them
yet — `/api/games` hides those, but they are exactly the games an upload might be
the first to use, and the `game` field already accepts them.

### Tags

`tags` lists the tags an upload may name, sorted by name. Send the ids you want
as the upload's comma-separated `tag_ids`. `color` is the tag's hex colour, or
`null` if it has none.

Which tags appear follows the rule the tag listings in the browser use:

* A token whose account can **view private media** sees every tag.
* Any other token sees the tags that are on at least one public item, plus the
  tags that are on nothing at all yet.

The only tags left out are ones that appear solely on private media, which
`/api/tags` hides from the same accounts. Unused tags are included on purpose.
`/api/tags` doesn't recognise API tokens and would leave them out, but a tag
created a moment ago is exactly the one somebody setting up an upload has come to
choose.

`tag_ids` is not checked against this list, so an id for a tag that has since
been deleted is accepted. Read the list again before relying on an id you stored
earlier.

An instance older than this field doesn't send `tags` at all, which is not the
same as having no tags. Treat a missing key as "this Clipdings can't list tags".

### Persons

`persons` lists the Persons of the library, sorted by name. Send the id of the one
who was recording as the upload's `recorder_id`. Every token that may upload sees
all of them.

An instance older than this field doesn't send `persons` at all. Treat a missing
key as "this Clipdings can't be told who was recording".

### Folder rules

`folder_rules` is the folder-to-game mapping Clipdings uses when scanning: media
found in a listed folder is tagged with that folder's game.

```json
{
  "folder_rules": {
    "video": [{ "folder": "valorant", "game_id": 3, "game": "VALORANT" }],
    "image": [{ "folder": "screenshots", "game_id": 3, "game": "VALORANT" }]
  }
}
```

A tool deciding where to put an upload can read it the other way round: send a
clip to the folder its game already owns and Clipdings tags it on the way in,
without the upload having to name a game at all. Rules pointing at a game that
no longer exists are left out, since there is nothing a caller could do with
them.

## Asking before you upload

A tool that can hash its own file first can skip the transfer entirely:

```
GET /api/upload/token/exists?video_id=<hex>
GET /api/upload/token/exists?image_id=<hex>
```

Pass exactly one of the two; passing both or neither is a `400`. Either id is the
identity Clipdings uses everywhere else: an **xxh3_128 hexdigest of the first
16 MB** of the file, 32 hex characters, exactly as `util.video_id` and
`util.image_id` compute it. Anything else is a `400`.

This is worth more than it looks, and for different reasons per media type:

* **Videos** are rejected on upload, but only once the file is on disk — which
  for a chunked upload means the whole thing has crossed the network before the
  `409` comes back.
* **Images** are never rejected. The upload is accepted and the scan folds it
  into the existing row, so a caller that does not ask first pays for the
  transfer and is told it succeeded. Asking is the only way to know.

```bash
curl "https://fireshare.example.com/api/upload/token/exists?video_id=$ID" \
  -H "Authorization: Bearer fsk_your_token_here"
```

```json
{
  "exists": true,
  "video_id": "9f2c...",
  "title": "Ace on Ascent",
  "url": "/w/9f2c..."
}
```

An image answers the same shape with `image_id` and an `/i/` url. Either kind
answers `{"exists": false}` when nothing matches, and also when the row exists but
its file is missing from disk: that upload is a restore, and Clipdings wants it.
Asking for an `image_id` on an instance with images turned off is a `503`.

Worth doing before every upload, not just a large one, and especially before
re-scanning a folder you may have sent already.

## Checking a token

`GET /api/upload/token` with the same header validates a token without uploading
anything, which is useful when setting a tool up:

```bash
curl https://fireshare.example.com/api/upload/token \
  -H "Authorization: Bearer fsk_your_token_here"
```

```json
{
  "ok": true,
  "username": "shane",
  "default_folder": "uploads",
  "images_enabled": true,
  "supported_video_types": ["m4v", "mov", "mp4", "webm"],
  "supported_image_types": ["gif", "jpeg", "jpg", "png", "webp"]
}
```

## Reading and correcting transcripts

Besides the upload routes and those for [Lore Suggestions](#lore-suggestions), the token is
accepted on this list of routes, and on no other. Send it the same way (`Authorization: Bearer fsk_...`).

| Route | Does |
| --- | --- |
| `GET /api/clips/<id>/context` | the clip's Clip Context; `lore`, the Lore Entries that list the clip, is only in it when the token's owner is an admin |
| `GET /api/clips/<id>/speakers` | `{speakers, persons}`: the speakers with Person suggestions, and the Persons to pick from |
| `PUT /api/clips/<id>/speakers/<label>` | set a speaker's Person: `{"person_id": int \| null}`; the answer's `correction` is the correction it wrote into, or `null`; `previous_saved_by` is who had saved that one last, if not the token's owner, else `null` |
| `PUT /api/clips/<id>/correction` | save a correction: `{"extends": id \| null, "revision": int \| null, "transcription": string \| null, "words": [...], "persons": {...}}`, see below |
| `DELETE /api/clips/<id>/correction` | revert to the automatic transcript (204), see below |
| `PUT /api/clips/<id>/reviewed` | mark reviewed |
| `DELETE /api/clips/<id>/reviewed` | unmark reviewed |
| `PUT /api/clips/<id>/reviewing` | say that you have the clip open for review, see below |
| `DELETE /api/clips/<id>/reviewing` | say that you left it (204) |
| `POST /api/clips/review-states` | review state of many clips, see below |
| `GET /api/clips/awaiting-review` | the queue of clips awaiting review, see below |
| `GET /api/clips/<id>/review-video` | the video to review a clip with, see below |
| `POST /api/voices/identify` | which Person speaks in each audio excerpt, see below |

On the clip routes the token needs its owner's right to review the clip, checked on
every call, reads included: the owner may edit the clip (`edit_own` for their own
uploads, `edit_any` for all), or holds `upload` and either uploaded the clip, the clip
isn't private, or they hold `view_private` (see [Reviewing clips](./Users.md#reviewing-clips)).
Without it the call is `403`
`{"error": "Your account may not review this clip."}`; an unknown clip is `404`
`{"error": "Clip not found."}`. A missing or wrong token is `401`
`{"error": "Invalid API token."}`, and too many wrong ones `429` with a
`Retry-After` header.

A forced re-run and Skip review stay web-only: a token is refused there. The
read-only library tokens (`fsr_`) gain no write route.

### Saving a correction

A correction has a `revision`. It starts at 1 and goes up with every save and with every
speaker naming that writes into it. The Clip Context (`transcript.correction`, `null` for
none), the answer to a save and the answer to a naming (`correction`) all carry it:

```json
{"id": "5f0c...", "revision": 4, "created_at": "2026-12-01T19:02:11+00:00",
 "saved_by": {"username": "tim", "display_name": "Tim", "name": "Tim", "avatar_url": null},
 "saved_at": "2026-12-01T19:20:45+00:00"}
```

State the version your words are based on, so that a save can't erase what somebody else
stored in the meantime:

| Based on | Send |
| --- | --- |
| a correction | `"extends": "<its id>", "revision": <its revision>` |
| the automatic transcript, no correction yet | `"extends": null, "revision": null, "transcription": "<transcript.transcription>"` |

A word is `{"text", "start", "end", "speaker"}`. Send back `logprob` and `unsure` as the Clip
Context gave them, but only on words nobody has touched.

Any other pairing of `extends` and `revision` is a `400`. `transcription` names the automatic
transcript your words are from. Take it from the Clip Context, and send `null` when that had no
transcript. It is only read with `"extends": null`.

A save can be refused with `409`, and then stores nothing:

* `"code": "correction_outdated"`: somebody saved, named a speaker or started a
  correction since. The body also has the fields above for the correction as it is now, so
  `saved_by` (`null` if that account is gone) and `saved_at` say who and when. Read the Clip
  Context again and go on from there. `by_you` is `true` when the token's owner saved it
  last (from another PC, say): don't tell them that they changed it themselves.
* `"code": "transcript_outdated"`: the clip was transcribed again since you loaded it, and its
  words and speaker labels are others now. Read the Clip Context again.
* `"code": "correction_reset"`: the correction in `extends` no longer exists. It was
  reverted, or replaced by another one.

A save without the `revision` key is never refused as outdated; the last one wins. One without the
`transcription` key is never refused as `transcript_outdated`: when the clip was transcribed again
meanwhile, your words replace the new transcript. Clipdings then has to tell by the labels whether
they are from the Tracks or from the Mix (`made_from`), and takes them for the Mix's in doubt, for
example when nobody is `mic` any more. So send it.

The save that starts a correction (`"extends": null`) doesn't erase names by leaving them
out: a speaker with words that `persons` says nothing about keeps the Person it has by then,
also one somebody gave after you loaded the clip. Send `null` for a name your user cleared.
When the server took names over, the answer has `"kept_persons": {"speaker_0": 3}`. Add them to
what you send from then on: later saves are whole, so a label left out there is unnamed.

In a transcript with `"made_from": "tracks"` the speaker `mic` is everything on the Recorder's
microphone. Its Person is the clip's Recorder, so naming it, by a save or by the speaker route,
corrects the Recorder, and `null` makes the Recorder unknown. A revert undoes that, also when there
is no correction; `chosen` in the speaker `mic` says whether there is such a naming to undo. Therefore:

* Send `mic` in `persons` only when your user changed it, and `null` when they cleared it. Left
  out, it keeps its Person in every save, also a later one.
* Sending the Person it already has changes nothing.
* Don't give the label `mic` to a speaker of your own.

A revert can say what it is based on, so that it can't delete what somebody else stored in the
meantime: `DELETE /api/clips/<id>/correction?extends=<id>&revision=<n>` (`revision=null` for
"I saw no correction"; `extends` is optional). If the correction there is now is another one or
has another revision, the answer is the same `409` `correction_outdated` as for a save, and
nothing is deleted. If there is no correction any more, it is `204`. Without `revision` a
revert always deletes.

Naming a speaker sets one label and is never refused as outdated. Take over the revision
from its answer only if the `id` is yours and the `revision` is exactly one above yours.
Otherwise somebody else has saved in between: keep your old one, and the next save is
refused as it should be.

### Review states of many clips

```bash
curl -X POST https://fireshare.example.com/api/clips/review-states \
  -H "Authorization: Bearer fsk_your_token_here" \
  -H "Content-Type: application/json" \
  -d '{"video_ids": ["0a1b2c3d4e5f", "ffffffffffff"]}'
```

```json
{"token_queue": true, "clips": [
  {"video_id": "0a1b2c3d4e5f", "scribe_status": "done",
   "review_state": "awaiting_review", "has_correction": false}
]}
```

Up to 500 ids (`400` otherwise). Only clips the token's owner may review come back, in
request order; unknown ids and clips the owner may not review are left out.
`scribe_status` is `pending`, `running`, `done` or `failed`, or `null` for a clip
with no scribe step. `review_state` is `awaiting_review`, `reviewed` or `skipped`,
or `null` for a clip with no review state yet. A browser session may call it too.

`token_queue` says that this server has the queue and the review video below for API
tokens. It is there whatever the ids, also for `{"video_ids": []}`. A Clipdings without it
has neither (and answers `401` to a token on the queue), so ask before calling them.

### The queue of clips awaiting review

```bash
curl https://fireshare.example.com/api/clips/awaiting-review \
  -H "Authorization: Bearer fsk_your_token_here"
```

```json
[
  {"video_id": "0a1b2c3d4e5f", "title": "Back door ambush", "game": "Hunt: Showdown",
   "duration": 42.5, "uploader": {"username": "lukas", "display_name": null, "name": "lukas", "avatar_url": null},
   "own": false, "held_at": "2026-12-20T19:00:00+00:00", "saved_by": null, "saved_at": null,
   "reviewing": []}
]
```

The clips awaiting review that the token's owner may review, longest waiting first.
Clips without a review state are not in it. `own` says that the owner uploaded the clip.
`duration` is the length of the whole recording in seconds, also of a trimmed clip.
`saved_by` and `saved_at` are the last save of a correction, `null` without one.
`reviewing` names who else is reviewing the clip now (see below), empty when nobody is.

### The review video

Unlike the other routes here, this one takes an API token only: a browser session without
one is `401`. In the browser, the uncut original of a clip takes edit rights.

```bash
curl -OJ https://fireshare.example.com/api/clips/0a1b2c3d4e5f/review-video \
  -H "Authorization: Bearer fsk_your_token_here"
```

Clipdings chooses the file, so that its second 0 is always second 0 of the transcript:

* an untrimmed clip: the 720p copy, else the 1080p copy, else the 480p copy, else the original;
* a trimmed clip: always the uncut original, because the copies are cut from the trim.

The original comes in whatever format it was uploaded in; `Content-Type` says which. A clip
with no such file is `404` `{"error": "There is no video file for this clip."}`.

The answer has an `ETag`, which changes when the served file does: a new copy, a new trim.
An interrupted download goes on with `Range: bytes=<have>-` and `If-Range: <etag>`: `206`
with the rest, or `200` with the whole new file if the served one is another by now.
`If-None-Match: <etag>` is answered `304` while a cached file is still current.

### Who is reviewing a clip

While a tool has a clip open for review, it says so, and others see the owner's name on
the clip. It is information, not a lock: nothing is refused because of it, and the
review state doesn't change.

```bash
curl -X PUT https://fireshare.example.com/api/clips/0a1b2c3d4e5f/reviewing \
  -H "Authorization: Bearer fsk_your_token_here" \
  -H "Content-Type: application/json" \
  -d '{"only_if_free": true}'
```

```json
{"reported": false, "reviewing": [
  {"username": "tim", "display_name": "Tim", "name": "Tim", "avatar_url": null}
]}
```

`reviewing` names the others who are reviewing the clip now, never the token's own
account, also when that account has the clip open twice. The body is optional. With
`only_if_free`, the report isn't made (`reported` is `false`) if someone else is
reviewing the clip, so a tool can ask its user first and then report without it.

A report counts for 2 minutes. Repeat it every 30 seconds without `only_if_free` while
the clip is open, and send the `DELETE` when it closes. There is one report per clip and
account: leaving on one computer withdraws it for the other until that one renews.

The queue has the same `reviewing` list on every entry. A Clipdings that sends
`token_queue` has these routes too.

### Identifying voices

```bash
curl -X POST https://fireshare.example.com/api/voices/identify \
  -H "Authorization: Bearer fsk_your_token_here" \
  -F "audio=@excerpts.wav" \
  -F 'excerpts=[{"id": "l1", "startS": 0.0, "endS": 2.4}, {"id": "l2", "startS": 2.4, "endS": 5.0}]'
```

```json
{"excerpts": [
  {"id": "l1", "match": {"personId": 3, "tagId": 12, "name": "Lukas", "score": 0.61}},
  {"id": "l2", "match": null}
]}
```

`audio` is one 16 kHz mono 16-bit PCM WAV of at most 5 minutes; `excerpts` is a JSON
list of `{id, startS, endS}` in that file's timeline. The answer has one entry per
excerpt, in request order. A `match` is the Person with the most similar Voice
Profile, if the cosine similarity is at least 0.35, else `null` (also `null` for
everybody when no Person has a Voice Profile yet). It needs no clip and no `upload`
or edit permission: any valid token, or a browser session, will do. The server keeps
nothing: no audio, no Speaker, no voice sample, and Voice Profiles learn nothing from
it. `400` for malformed input or an excerpt outside the audio, `413` for audio over
5 minutes, `503` when the voice embedder is not installed (`requirements-enrichment.txt`).

## Lore Suggestions

An agent that looks for lore in the clips proposes Lore Entries here, and an admin judges them.
Group Lore itself (the entries, the note, the Lore Terms) is read with a library token, from
`GET /api/library/group-lore`, and edited by hand only in the browser.

| Route | Does | Token of an admin | Admin in the browser |
| --- | --- | --- | --- |
| `GET /api/lore` | everything an agent reads before it looks | yes | yes |
| `POST /api/lore/runs` | send what a run found, as a trial or for real | yes | no (`401`) |
| `GET /api/lore/suggestions` | `persons`, `suggestions` and `deleted_entries` of the read above | yes | yes |
| `GET /api/lore/suggestions/count` | `{"waiting": 3}` | yes | yes |
| `POST /api/lore/judgements` | accept, dismiss, take back, undo | yes | yes |

The token's account must be an admin, checked on every call. All errors are
`{"error": "<in words>"}`:

| Status | Meaning |
| --- | --- |
| `400` | the body as a whole is malformed; nothing was stored |
| `401` | no token, or an unknown one |
| `403` | a library token (`fsr_`), or an account that is no admin; the text says which |
| `409` | the run number was used for another send, see below |
| `429` | too many unknown tokens from this address |

A single item or judgement that is refused never changes the status: the answer is `200`, and says
so at that item.

### Reading

`GET /api/lore` is all of one moment:

```json
{
  "as_of": "2026-12-27T10:00:00+00:00",
  "persons": [{"id": 3, "name": "Ana"}],
  "entries": [],
  "deleted_entries": [],
  "suggestions": [],
  "corrected_words": [{"video_id": "0a1b2c", "time": 12.4, "heard": "the funk", "corrected": "the flunk"}]
}
```

* `persons`: whom `person_ids` may name.
* `entries`: Group Lore as it is now.
* `deleted_entries`: the entries an admin deleted by hand, in the same shape plus
  `"deleted": {"at", "by"}`. They count as "never".
* `suggestions`: all of them, in every state, the oldest first. One that disappeared is not in it.
* `corrected_words`: where a human corrected a transcript, what speech recognition had heard and
  what it was. Only replaced words; differences in case and punctuation are no corrections. `time`
  is the second in the clip.

An **entry**:

```json
{
  "id": "5f0c...", "version": "9b1d...", "kind": "gag", "name": "The lamp",
  "explanation": "Somebody always walks into the lamp.", "spellings": ["the lamp again"], "misheard": ["the lamb again"],
  "persons": [{"id": 3, "name": "Ana"}],
  "clips": [{"video_id": "0a1b2c", "title": "Lights out", "recorded_at": "2026-05-01T19:00:00+00:00",
             "uploaded_at": "2026-05-02T08:00:00+00:00", "night": "2026-05-01", "trim": null,
             "added_at": null, "new": false,
             "citations": [{"time": 4.0, "quote": "the lamp again", "source": "speech"}]}],
  "words": [{"text": "The lamp is a running gag.", "origin": "brief", "compilation": "May reel",
             "written_at": "2026-05-09T18:00:00+00:00", "video_id": null, "clip": null}],
  "began": "suggestion", "last_change": {"at": "2026-05-10T18:00:00+00:00", "by": null},
  "removed_clips": [{"video_id": "3d4e5f", "title": "Quiet round", "removed_at": "2026-05-11T18:00:00+00:00", "removed_by": null}]
}
```

* `kind` is `person`, `fact`, `gag` or `word`. `version` changes with every edit of the parts; a
  suggested change or removal names it.
* `night` is the date of the clip's Gaming night: by its recording time, else its upload time, in
  Europe/Berlin, where a night lasts until 6 am.
* `added_at` is `null` for a clip that was there when the entry was accepted, else when the agent
  added it. `new`: no admin has looked at it yet. `trim` is `{"start", "end"}` for a trimmed clip;
  citations keep the seconds of the whole clip.
* `clip` of a human's words is the clip they are about (`video_id`), with `title`, `recorded_at`,
  `uploaded_at`, `night` and `trim`, or `null`.
* `removed_clips`: an admin said that these don't show the gag. They can't be cited for it again.
* `by`, `removed_by` and `dismissed_by` are always
  `{"username", "display_name", "name", "avatar_url"}`, or `null` once the account is gone.

A **suggestion**:

```json
{
  "id": "c41a...", "version": "2f9e...", "type": "change", "state": "waiting",
  "entry": {"id": "5f0c...", "kind": "gag", "name": "The lamp", "deleted": false}, "same_as": null,
  "parts": {"explanation": "Somebody always walks into the lamp, mostly Bo."},
  "old": {"explanation": "Somebody always walks into the lamp."}, "now": {"explanation": "Somebody always walks into the lamp."},
  "choose": [], "reason": "It was Bo in three clips.",
  "differs_from": [{"of": "entry", "id": "77aa...", "kind": "gag", "name": "The ladder", "why": "Another thing to walk into."}],
  "clips": [{"video_id": "6a7b8c", "title": "Dark corner", "recorded_at": "2026-06-01T19:00:00+00:00",
             "uploaded_at": "2026-06-02T08:00:00+00:00", "night": "2026-06-01", "trim": null, "new": false, "struck": false,
             "citations": [{"time": 9.5, "quote": "Bo, the lamp!", "source": "speech"}]}],
  "nights": 1,
  "words": [], "sent_at": "2026-06-03T09:00:00+00:00", "came_back": null, "judged": null
}
```

* `type` is `new`, `change` or `removal`.
* `state` is `waiting`, `accepted`, `not_yet` or `never`.
* `parts` is what the agent proposed, also after an accept with edits: all parts of a new entry,
  only the changed ones of a change, `{}` for a removal. `old` is the entry's text when the change
  was suggested; of an accepted change or removal it has all parts from before.
* `now` has the parts of a change as the entry has them now. `choose` names those an admin edited
  since, so that accepting needs a choice.
* `entry` is the entry to change or remove, or the one a `new` suggestion became. `same_as` is the
  entry that says the same, for a removal.
* `new` on clips and words marks the later evidence with which a "not yet" came back; `came_back`
  is then `{"dismissed_at", "dismissed_by"}`. `struck`: the admin accepted without this clip.
* `judged` is `{"at", "by", "edited"}` once it isn't waiting. `edited`: accepted, but not just as
  proposed.

A suggestion disappears by itself when nothing is left to judge: its entry was deleted, an edit by
hand already says all of it, or its last clip was deleted and it has no words. An entry's
suggestions are there again when its deletion is taken back.

### Sending

One send holds everything a run found:

```bash
curl -X POST https://fireshare.example.com/api/lore/runs \
  -H "Authorization: Bearer fsk_your_token_here" \
  -H "Content-Type: application/json" \
  -d '{"trial": true, "items": [ ... ]}'
```

1. Send with `"trial": true`: everything is checked and nothing is stored. No `run` is needed.
2. Correct what was refused.
3. Send with a `run`, a text of up to 64 characters that no other send has (a UUID, say). The same
   checks run again. If something changed in between, that item is refused; leave it to a later
   run.

If the connection breaks, send the same body with the same `run` again: what was stored is not
stored twice, and the answer is the one from the first time, with `"repeated": true`. The same
`run` with other items is a `409` with `"code": "run_used"`.

A send has at most 500 items. They are checked in order, each against the library and the items
before it. The answer has one entry per item, in the same order:

```json
{"run": "0b6e...", "trial": false, "repeated": false, "items": [
  {"ok": true, "type": "new", "ref": "a", "suggestion_id": "c41a...", "dropped": []},
  {"ok": false, "code": "nights", "error": "A gag needs clips from 3 Gaming nights ...", "nights": 2, "dropped": []}
]}
```

In a trial the id of a suggestion that would be new is `null`.

#### The items

**A new entry:**

```json
{"type": "new", "ref": "a", "reason": "It comes up every other night.",
 "parts": {"kind": "gag", "name": "The lamp", "explanation": "Somebody always walks into the lamp.",
           "spellings": ["the lamp again"], "misheard": ["the lamb again"], "person_ids": [3]},
 "clips": [{"video_id": "0a1b2c", "citations": [{"quote": "the lamp again", "source": "speech", "time": 4}]}],
 "words": [{"text": "The lamp is a running gag.", "origin": "brief", "compilation": "May reel",
            "written_at": "2026-05-09T18:00:00+00:00", "video_id": null}],
 "differs_from": {"77aa...": "Another thing to walk into."}}
```

**A change** has only the parts it changes, and `entry_version` is the entry's `version` as it was
read:

```json
{"type": "change", "entry_id": "5f0c...", "entry_version": "9b1d...", "reason": "...", "parts": {"spellings": ["the lamp again", "lamp!"]},
 "clips": [], "words": [], "differs_from": {}}
```

**A removal**, for an entry that is contradicted (cite what contradicts it) or double (name the
entry that says the same in `same_as`; what only the double one has goes there as a change):

```json
{"type": "removal", "entry_id": "5f0c...", "entry_version": "9b1d...", "reason": "...", "same_as": "77aa...", "clips": [], "words": []}
```

**More for a waiting suggestion** (`extend`), or **a "not yet" that returns** (`return`).
`version` is the suggestion's as it was read. Clips, quotes and words join the ones that are
there; `parts` and `reason` replace what they name. Everything but the first three keys may be
left out:

```json
{"type": "extend", "suggestion_id": "c41a...", "version": "2f9e...", "parts": {"name": "The lamps"}, "reason": "...",
 "clips": [], "words": [], "differs_from": {}}
```

**Clips for an accepted gag.** They join it at once, nobody has to accept them:

```json
{"type": "clips", "entry_id": "5f0c...", "clips": [{"video_id": "9d0e1f", "citations": [{"quote": "not the lamp", "source": "speech"}]}]}
```

The answer is `{"ok": true, "type": "clips", "entry_id", "added": ["9d0e1f"], "dropped": []}`.
`added` are the clips the gag didn't list yet; a further quote of a listed one is taken without
being named there.

The keys of an item:

* `parts`: `kind`, `name` (at most 200 characters), `explanation` (required, except for a `word`),
  `spellings`, `misheard`, `person_ids`. No misheard spelling may also be a spelling. A list is
  always the whole new list.
* `clips`: `source` is `speech`, `title` or `summary`. `time` may be left out: Clipdings finds the
  second of a speech quote itself, and with several it takes the one nearest to `time`.
* `words`: a human's own words. `origin` is `brief`, `review_note` or `caption`. `written_at` is
  an ISO time with a UTC offset. `compilation`, `written_at` and `video_id` may be left out or
  `null`. That a human wrote them is for the sender to check.
* `differs_from`: `{"<id>": "<why>"}`, see the overlaps below.
* `ref`: a name for this item, so that `differs_from` of another item of the same send can use it
  in place of an id. It comes back in the answer.

#### What is checked

**Evidence.** Each quote must be in its clip: word for word, but case, punctuation and line breaks
don't matter. A speech quote is looked for in the corrected transcript. Evidence that doesn't hold
is left out, and the item is taken if the rest still holds. `dropped` names it as
`{"video_id", "quote", "source", "why"}`, also in a refusal that has to do with the evidence.

| `why` | |
| --- | --- |
| `not_in_clip` | the clip doesn't have this quote in this source |
| `unknown_clip` | there is no such clip |
| `compilation` | a Highlight Compilation is no evidence |
| `summary` | a summary doesn't show a gag, only speech and titles do |
| `removed` | an admin removed this clip from this gag |

A human's words whose `video_id` doesn't hold are taken without the link; it is named with
`"quote": null`. A clip that nobody reviewed yet is not refused, but it is no later evidence
either (see `no_new_evidence`).

**Overlap.** If a find shares a spelling, or at least half of the clips it cites, with an entry
(also one deleted by hand) or a waiting or dismissed suggestion, it is refused until the sender
decides: join the two, or say in `differs_from` why they are two. The admin reads that answer. For
a change only the spellings it adds count, and its own entry is no overlap.

**Repeats.** What was sent before doesn't come back as another suggestion, whatever `differs_from`
says:

* A new entry with the very same `parts` as a suggestion that waits or was dismissed, or that was
  accepted and whose entry still stands or was deleted by hand.
* A change with the very same `parts` as a dismissed one of the same entry.
* A removal for the same reason as a dismissed one of the same entry. There are two kinds of reason:
  the entry that says the same (`same_as`; each other entry is another reason), and, without
  `same_as`, that the entry is contradicted, whatever is cited for it.

An `extend` or `return` can't turn a suggestion into such a repeat either. After "not yet" the way
is `return`, with later evidence.

The codes of a refused item. Each has an `error` in words beside it:

| `code` | Meaning | What to do |
| --- | --- | --- |
| `form` | A key or value is wrong; `error` says which. | Correct it. |
| `no_evidence` | Nothing it cites holds. | See `dropped`. |
| `nights` | A new gag needs clips from 3 Gaming nights by speech or title, or a human's words. `nights` is how many it has. | Leave it until there are more. |
| `overlap` | `overlaps`: `[{"of": "entry" \| "suggestion", "id", "kind", "name", "state", "spellings", "clips"}]`: what they share. `state` is `entry`, `waiting`, `not_yet` or `never` (an entry deleted by hand is `never`). For another item of this send there is its `ref`; in a trial its `id` is `null`. | Join it, or explain it in `differs_from`. |
| `waiting` | A suggestion waits for this entry already, or one for a new entry with the same parts (`suggestion_id`), or the "not yet" to return waits again. | Extend that one. |
| `not_yet` | This was dismissed as "not yet"; `suggestion_id` is that suggestion when it was sent anew. | Return it when there is later evidence. |
| `never` | This was dismissed as "never" (`suggestion_id`, as above), or its entry was deleted by hand (`entry_id`, when it was sent as a new one). | Drop it. |
| `accepted` | The suggestion to extend or return was accepted, or a new one repeats one that is an entry by now (`suggestion_id`, `entry_id`). | Change its entry, or add clips to it. |
| `no_new_evidence` | A "not yet" returns only with a clip that was reviewed or skipped after the dismissal, or with words written after it. | Wait. |
| `outdated` | The entry or suggestion changed since it was read. | Read again. |
| `no_change` | The entry, suggestion or gag has all of this already. | Drop it. |
| `gone` | The entry was removed by an accepted suggestion, or the suggestion disappeared. | Drop it. |
| `no_gag` | Only a gag collects clips. | Suggest a change. |
| `unknown` | There is no entry or suggestion with this id. | Read again. |

### Judging

```bash
curl -X POST https://fireshare.example.com/api/lore/judgements \
  -H "Authorization: Bearer fsk_your_token_here" \
  -H "Content-Type: application/json" \
  -d '{"judgements": [{"id": "c41a...", "version": "2f9e...", "verdict": "accept"}]}'
```

`id` and `version` are those of the suggestion the admin saw. Up to 500 judgements go in one call,
each on its own.

| `verdict` | Does |
| --- | --- |
| `accept` | The entry is made, changed or removed. Also for a dismissed suggestion. |
| `not_yet`, `never` | Dismisses it. Also changes one kind of dismissal to the other. |
| `take_back` | A dismissed suggestion waits again. |
| `undo` | Takes the last judgement away again, with all it did. |

`accept` can have edits. Only the form of an entry is checked then, not the 3 nights:

* `"parts": {...}`: the parts as the admin wants them, for a new entry or a change. The suggestion
  keeps what was proposed.
* `"without_clips": ["0a1b2c"]`: cited clips that don't belong there. A gag remembers them as
  removed.
* `"choose": {"explanation": "now"}`: for each part in the change's `choose`, `"now"` (the text
  there is) or `"suggested"`. A part in `parts` needs no choice.

The answer has a result per judgement, in order, and how many wait now:

```json
{"waiting": 2, "results": [
  {"id": "c41a...", "ok": true, "suggestion": {}, "entry": {}},
  {"id": "d52b...", "ok": false, "code": "judged", "error": "Tim dismissed it as \"never\" at 2026-06-04T18:00:00+00:00.", "suggestion": {}}
]}
```

`suggestion` is the suggestion as it is now, also after a refusal; `null` when it disappeared.
`entry` is the entry as it is now, `null` when there is none. **The first judgement counts**, and
a refused one changes nothing:

| `code` | Meaning |
| --- | --- |
| `judged` | Somebody was faster: `error` says who did what and when. |
| `outdated` | The suggestion or its entry changed since, also of a dismissed one. `suggestion` is the newer version: show it, then judge that `version`. |
| `waiting` | `take_back` of a suggestion that waits already. |
| `choice_needed` | `parts` names the parts that were edited meanwhile: send `choose`. |
| `gone` | The entry was deleted, or the entry says all of it by now: nothing is left to judge. Also for `take_back` and `undo` when it can't wait again, because its clips were deleted and it cites no words. |
| `other_waits` | It can't wait again, because another suggestion (`waiting_id`) waits for the same entry. Also for an `undo` that would bring back a third one, which the accept had made disappear. |
| `entry_changed` | `undo`: somebody edited or deleted the entry since, and undoing would overwrite that. |
| `nothing_to_undo` | Nobody judged it since the agent sent or returned it. |
| `form`, `unknown` | As for a send. |

**Undo** takes the `version` that came back with the judgement. It works as long as nobody judged
the suggestion since; new clips in the gag or a changed text elsewhere don't matter. An accepted
new entry is gone again without counting as "never", an accepted change or removal gets the old
text back, and the suggestion is what it was before: waiting or dismissed. Accepted again, a new
entry has the same id, the clips that had joined it and the ones an admin had removed from it. Undoing again goes one
judgement further back.

**An entry deleted by hand** comes back with `{"entry_id": "5f0c...", "verdict": "take_back"}`.
The result is `{"entry_id", "ok": true, "entry": {}}`, or a refusal with `unknown` or
`not_deleted`.

## How this differs from public uploads

`allow_public_upload` opens `/api/upload/public` to anyone who can reach the
instance, drops everything into the public upload folder, and attributes nothing.
API tokens are the opposite: the caller is a known account, the upload is
attributed, folder and metadata are theirs to choose, and access is revoked by
deleting one token rather than by turning a feature off for everybody.

Leaving public uploads disabled and handing out tokens is the safer arrangement
for anything automated.

## Keeping tokens safe

* Treat a token like a password. Anyone holding it can upload as you.
* Give each tool its own token, so revoking one does not break the others.
* Clipdings never logs the secret. It logs the visible prefix (`fsk_xxxxxxxx`)
  when a token is created, regenerated, or deleted.
* Serve Clipdings over HTTPS if tokens cross a network you do not control — a
  bearer token in a plain HTTP request is readable in transit.
* Regenerate immediately if a token may have leaked; the old secret dies the
  moment the new one is issued.
