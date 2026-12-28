# Playing four Tracks in sync with the clip, each with its own volume

Research for [issue #93](https://github.com/nicojeske/fireshare/issues/93), part of the map [#89](https://github.com/nicojeske/fireshare/issues/89). Written 2026-12-28.

## Recommendation

**Decode each Track into Web Audio and play the four buffers against the muted video.**

- **Server:** one AAC file per Track (`.m4a`), stream-copied (no re-encode) from the original with the same `-ss`/`-to` as the Clip's crop, `+faststart`, behind the same access check as the video, with the same `?v=` cache version as the crop. Transcodes and the crop stay as they are: one audio stream, the Mix.
- **Client:** nothing changes until a viewer touches a Track control. Then fetch and decode the four files, play them as four `AudioBufferSourceNode`s started at the same context time, each through its own `GainNode` into a master `GainNode`, and mute the video. The video is the clock: stop the sources on pause, waiting and seeking, start them again at `video.currentTime` on playing, and restart them if they run off.
- **Why:** it is the only way found that gives a volume per Track on iOS at all (element volume is read-only there) and keeps the four Tracks sample-aligned with each other. Clips are short enough to hold in memory.

**Fallback: the Mix.** Where the Tracks can't be fetched or decoded, the video keeps (or gets back) its own sound and the Track controls are disabled with a short note. That is also today's behaviour, so nothing gets worse. If Track volumes ever had to be *heard* everywhere (AirPlay, a downloaded file), the next step would be mixing on the server on demand; don't build it now.

**Not proven, and the prototype has to measure it:** how close the Web Audio sound stays to the picture on a real iPhone, in Safari and in Firefox, with speakers and Bluetooth. SteamReplay tried this shape in WebKitGTK and got 50 to 70 ms behind the picture, up to 160 ms off at other speeds (see below). No browser primary source promises any figure.

### What the volume control can promise

| Promise | Can it? |
|---|---|
| Each Track 0 to 100 %, changes heard at once, on desktop and phones | Yes |
| All at 100 % sounds like the Mix | Very nearly. Nightcap [adds the four Tracks as they are](#sources-in-local-repos), and until a control is touched the Mix itself plays |
| Tracks stay aligned with each other, also after seeks and quality switches | Yes, by construction |
| Lip sync with the picture | Intended, not guaranteed. Unmeasured |
| Normal pitch at speeds other than 1× | **No.** Buffer sources change pitch with speed |
| Sound with the iPhone's silent switch on | Only from iOS 16.4, by setting the audio session type |
| Volumes apply over AirPlay, or to the downloaded file | No |

## What the player does today

- `app/client/src/components/player/VideoJSPlayer.js` renders Video.js 10's `<Video>`: one `<video>` element with one MP4 `src`. No MSE, no Web Audio, no HLS. The Watch view autoplays it (`app/client/src/views/Watch.js`).
- A quality switch replaces `src` and restores the position (`CustomVideoSkin.js`, `VideoJSPlayer.js`); stalls switch quality automatically. The control bar has a speed button and a volume slider.
- nginx serves the files from disk with byte ranges (`app/nginx/prod.conf`); without nginx, Flask's `send_file` does (`app/server/fireshare/api/video.py`).
- The crop is a stream copy and the transcodes re-encode, both without `-map`, so both keep one audio stream (`app/server/fireshare/util.py`). An uncropped Clip's "Source" quality is the original, which already carries all five.

## The browser limits that decide it

- **iOS element volume does nothing.** `volume` can be written but stays 1 ([MDN compat data](https://github.com/mdn/browser-compat-data/blob/main/api/HTMLMediaElement.json); [Apple](https://developer.apple.com/library/archive/documentation/AudioVideo/Conceptual/Using_HTML5_Audio_Video/Device-SpecificConsiderations/Device-SpecificConsiderations.html)). Any per-Track volume on iOS has to go through Web Audio gain (or a server-side mix).
- **Two media elements don't stay in sync.** An Apple WebKit engineer says there is no requirement that they do, and recommends buffer sources for sample accuracy ([WebKit 301824](https://bugs.webkit.org/show_bug.cgi?id=301824), open). The reporter heard heavy slip in Safari on macOS and iPadOS, light slip in Firefox, none in Chrome, when routing two elements through Web Audio ([web-audio-api #2652](https://github.com/WebAudio/web-audio-api/issues/2652)). The reporter then switched to buffer sources and said they worked well on iOS with about 30 channels.
- **Safari and media elements routed into Web Audio have a long bug trail:** `currentTime` drifting from what is heard ([204228](https://bugs.webkit.org/show_bug.cgi?id=204228), open); `preservesPitch` not working through an `AudioContext` ([311000](https://bugs.webkit.org/show_bug.cgi?id=311000), reopened June 2026).
- **Only one audio track per file is decoded.** `decodeAudioData` decodes only the first audio track of a multi-track file ([Web Audio spec](https://webaudio.github.io/web-audio-api/#dom-baseaudiocontext-decodeaudiodata)). So each Track needs its own file.
- **The video must be muted, not merely turned down.** In current WebKit source an unmuted `<video>` counts as `VideoAudio`, which on iOS may not play concurrently: it pauses other playing audio ([`MediaSessionManagerIOS.mm`](https://github.com/WebKit/WebKit/blob/main/Source/WebCore/platform/audio/ios/MediaSessionManagerIOS.mm), [`HTMLMediaElement::presentationType`](https://github.com/WebKit/WebKit/blob/main/Source/WebCore/html/HTMLMediaElement.cpp), [`canPlayConcurrently`](https://github.com/WebKit/WebKit/blob/main/Source/WebCore/platform/audio/PlatformMediaSession.cpp)). A muted video does not. This is the main branch; shipped iOS versions were not checked.
- **Starting sound needs a gesture.** Web Audio follows autoplay rules ([MDN](https://developer.mozilla.org/en-US/docs/Web/Media/Guides/Autoplay)), and iOS pauses a video unmuted without one ([WebKit](https://webkit.org/blog/6784/new-video-policies-for-ios/)). Creating or resuming the context in the handler of the first slider touch or unmute covers both.
- **Ring/silent switch:** iOS mutes Web Audio by default. `navigator.audioSession.type = "playback"` fixes it ([WebKit 237322](https://bugs.webkit.org/show_bug.cgi?id=237322); [Safari 16.4+](https://github.com/mdn/browser-compat-data/blob/main/api/AudioSession.json)).

## The ways compared

All need the server to know which streams are Tracks. "iOS volume" means a volume per Track that works on iPhone.

| Way | iOS / Firefox | iOS volume | Sync and drift | Seek, speed | Quality switch, trim | Server stores or serves | Player changes |
|---|---|---|---|---|---|---|---|
| **A. Buffers in Web Audio** (recommended) | Yes / yes | Yes | Tracks exact to each other; only one clock pair (video, audio context) to watch | Seek: restart sources, instant. Speed: pitch changes | Independent of the video file; Track files cut like the crop | 4 small files | New audio engine beside the video; volume/mute UI drives a gain node |
| **B. Four `<audio>` elements, `volume`** | Plays / yes | **No** | Five clocks; needs a correction loop | Seek: five seeks that land differently. Speed: pitch kept | Same as A | Same 4 files | Sync loop like SteamReplay's |
| **C. Four `<audio>` elements through Web Audio gain** | Yes / yes | Yes | As B, plus the Safari bugs above | As B, but pitch preservation broken in Safari | Same as A | Same 4 files | As B plus gain graph |
| **D. MSE, one element per Track** | iPhone only via Managed Media Source, 17.1+ / yes | Only through Web Audio | As B or C | As B | Same | Fragmented MP4 per Track | SteamReplay's `MsePlayer`, much code, no gain over B/C for minute-long Clips |
| **E. HLS/DASH audio renditions** | HLS native on iOS; elsewhere a library | **Not possible** | Good | Good | Would replace the MP4 sources | Segments and playlists | Replace the source handling |
| **F. `audioTracks` API** | Safari only; [flag](https://github.com/mdn/browser-compat-data/blob/main/api/AudioTrackList.json) in Chrome and Firefox | **On/off only**, no volume | Perfect | Native | Every quality would need all Tracks | Multi-track MP4s | Small, Safari only |
| **G. Mix on the server per volume setting** | Everywhere | Yes (baked in) | Perfect | Native | A new file per setting and per quality, or a separate audio file that brings back B | ffmpeg run and cache per setting | Source switch after each change; no live slider |

Notes:

- **D.** MSE does not mix: a media element plays its enabled audio tracks, and without `audioTracks` Chrome and Firefox can't enable more than one, so each Track still needs its own element. On iPhone there is only [`ManagedMediaSource`](https://github.com/mdn/browser-compat-data/blob/main/api/ManagedMediaSource.json), which needs remote playback disabled or an AirPlay alternative ([WebKit](https://webkit.org/blog/14735/webkit-features-in-safari-17-1/)).
- **E.** Renditions of one group are alternatives of the same content ([RFC 8216 §4.3.4.1.1](https://www.rfc-editor.org/rfc/rfc8216#section-4.3.4.1.1)): a player picks one, it does not add them up.
- **F.** The HTML standard does mix all enabled tracks, but gives a track only `enabled`, no volume ([HTML](https://html.spec.whatwg.org/multipage/media.html#dom-audiotrack-enabled)).
- A variant of A would stream with WebCodecs `AudioDecoder` into an AudioWorklet and save memory. It needs [Safari 26, and Firefox for Android lacks it](https://github.com/mdn/browser-compat-data/blob/main/api/AudioDecoder.json). Not worth it for short Clips.

## Cost of the recommended way

**Download:** Nightcap's Tracks are AAC at 128 kbit/s, so 16 kB/s each: about 2.9 MB per Track and 11.5 MB for all four for a 3 minute Clip. Only viewers who touch a control pay it.

**Memory:** decoded audio is 32-bit float PCM ([spec](https://webaudio.github.io/web-audio-api/#audio-sample-format)) at the decoding context's sample rate. Arithmetic for four Tracks, 48 kHz:

| Clip length | Stereo | Mono |
|---|---|---|
| 15 s | 23 MB | 12 MB |
| 1 min | 92 MB | 46 MB |
| 3 min | 276 MB | 138 MB |
| 5 min | 461 MB | 230 MB |

The top end is a real risk on phones; no documented iOS limit was found. Ways down, cheapest first: skip Tracks that are all silence (Nightcap writes silence for an absent source); keep Mic and Voice mono; decode with an `OfflineAudioContext` at 24 kHz, which halves it again (`decodeAudioData` [resamples to the context's rate](https://webaudio.github.io/web-audio-api/#dom-baseaudiocontext-decodeaudiodata)). Above some length, fall back to the Mix.

## What changes in `app/client`

- A small engine (no React) that owns the `AudioContext`, the four buffers and gains, and follows the media element's `play`, `playing`, `pause`, `waiting`, `seeking`, `ratechange`, `ended` and `emptied` events. `emptied` covers quality switches.
- While it is active: `video.muted = true`, and the skin's volume slider and mute button must drive the master gain. Today they act on the video element, so this is the fiddliest part.
- Drift check: compare the position computed from the context clock with `video.currentTime` and restart the sources past a threshold. Allow for [`outputLatency`](https://github.com/mdn/browser-compat-data/blob/main/api/AudioContext.json) (Safari 18.4+) / `getOutputTimestamp()` (Safari 14.1+).
- Start restarts at a common future time (`start(when, offset)`), so all four stay together.
- `FrameStepKeys` calls `play()`/`pause()` to paint a frame; the engine must not blip on it.
- Fall back to the Mix while casting or AirPlaying (the muted video would be silent on the TV).
- Track controls: hidden for Clips without Tracks.

## What changes on the server

- Make the Track files when a Clip with Tracks is scanned, and again when its crop changes; delete them with the rest of `derived/`.
- Serve them with the video's permission check. In nginx the `derived/` location that matches non-`.mp4` files sends `immutable`, so they need the `?v=` version (or a `no-cache` rule), and the Flask path needs its own route.
- `create_video_crop` and the transcodes need no change for playback. (Whether the *crop* should keep all audio streams is the library API's question, not the player's.)

### Local experiment: cut Tracks line up with the crop

ffmpeg n9.1, a 10 s test video with keyframes every 2 s, a click at 5.000 s on two audio streams, crop with `-ss 2.9 -c copy`. In headless Chromium 159 and Firefox 162, `decodeAudioData` put the click at 5.0000 s for the full Track file and at 2.1000 s for a Track cut from the crop, for a Track cut directly from the original with the same `-ss`, and for the crop MP4 itself. `<video>` reported 7.1 s for the crop. So no AAC priming offset appeared and either way of cutting works. Firefox reported durations 5 ms longer. **WebKit was not tested**, and this says nothing about live playback sync. The throwaway files were not committed.

## What SteamReplay teaches

Its way is D: one `Audio` element per Track, each fed by its own `MediaSource`, volumes on the elements, following the video (`src/lib/trackSound.ts`, `msePlayer.ts`).

**Carries over** (ideas, not code):

- Leave the Mix playing until a control is touched; go silent on it only once the Tracks are ready; on any failure give the video its sound back and say so.
- One shared volume law: SteamReplay squares the percentage (`trackGain`), in preview and export. Use the same so 50 % sounds the same in both.
- The video is the clock; stop and start the sound with its events; a jump restarts everything from the video's time.

**Problems it hit** (commit messages and code comments, all WebKitGTK):

- Elements landed up to 80 ms early after a seek, about one time in three; a Track moved alone started up to 130 ms early (`9dc9b72`, `e3c32be`, `6bf4b2f`). Hence a correction loop with thresholds, retry limits and pauses.
- A Track was sometimes left at the old speed while reporting the new one (`f18b617`).
- A late report of an old volume left Tracks silent (`5b7c07c`).
- Pauses and plays not asked for (media keys, seeks) needed special handling (`trackSound.ts`, `mediaElement.ts`).
- Its two alternatives were worse **in that webview**: remixing into the video's `SourceBuffer` was heard 0.1 to 0.2 s late with dropouts; Web Audio ran 50 to 70 ms behind and up to 160 ms off at other speeds (header comment of `trackSound.ts`).

That last result argues against A, and is why A's sync is listed as unproven. It still wins on paper for Fireshare: the volume property SteamReplay relies on does not work on iOS, and the targets are WebKit on iPhone and Mac, Chromium and Firefox, not WebKitGTK. The comment does not say how that Web Audio trial scheduled buffers or compensated output latency.

## Could not confirm

- Lip sync of A on any real browser or device, including Bluetooth.
- Whether a muted video on iOS ever interrupts or is interrupted by a running `AudioContext`, and whether `audioSession.type = "playback"` has side effects on it.
- Whether the WebKit concurrency rule in current source matches shipped iOS versions. Apple's archived guide still says only one stream at a time, but it is years old.
- How much decoded audio an iPhone tab survives.
- Whether WebKit's `decodeAudioData` aligns these files as Chromium and Firefox do.
- Not tried: one file with all Tracks as separate channels (for example four mono channels) played by a single element and split with a `ChannelSplitterNode`. It would stream and keep pitch, but depends on browsers passing more than two channels through a media element source, for which no primary statement was found.

## Device test list for the prototype

iPhone Safari, Mac Safari, Android Chrome, desktop Firefox: lip sync (speakers and Bluetooth), seek, quality switch, stall, silent switch, lock screen and tab switch, a 5 minute Clip's memory, speed 1.5×.

## Sources in local repos

SteamReplay: `src/lib/trackSound.ts`, `msePlayer.ts`, `mediaElement.ts`, `tracks.ts`, `src-tauri/core/src/tracks.rs` ("Nightcap makes [the Mix] by adding up the four Tracks as they are"), commits mentioning #212. Nightcap: `docs/format.md`.
