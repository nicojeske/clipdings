# How do MAI-Transcribe-2.5 and Scribe v3 handle one Track at a time?

Research for [#92](https://github.com/nicojeske/fireshare/issues/92), read 2026-12-28. Documentation and public OpenRouter metadata only: no transcription request was sent, no audio uploaded.

## Short answer

- **Send one request per Track per model** (Mic and Voice, each to MAI and to Scribe: four requests instead of two).
- **Multi-channel is not an option as we call the models today.** OpenRouter documents no channel parameter, and neither model's endpoint lists one. MAI has no channel mode (documented for MAI-Transcribe-2). Scribe has one only on ElevenLabs' own API, where it forbids diarization and assumes one speaker per channel, which the Voice Track breaks.
- **Cost doubles**: about $0.005 per Clip minute today, about $0.01 with two Tracks. ElevenLabs bills silence; Microsoft's docs do not say.
- **Diarization can be turned off for the Mic Track** on both (`diarize` false). A speaker count can be set for Scribe (`num_speakers`, a maximum); for MAI it is not documented.
- **Behaviour on mostly silent audio is undocumented** for both: nothing on invented words, timestamp drift, or a recommendation to run voice activity detection (VAD) or trim first.
- **Zero data retention holds** for both per-Track requests through OpenRouter. It would not simply carry over to calling ElevenLabs directly.

## 1. Multi-channel input

### Through OpenRouter

- OpenRouter's [speech-to-text guide](https://openrouter.ai/docs/guides/overview/multimodal/stt) lists `language`, `prompt`, `temperature`, `response_format`, `timestamp_granularities`, `provider`, `diarize`, `keyterms` and a few logging fields. No channel parameter.
- Provider options go in `provider.options`; each endpoint lists what it accepts in `allowed_passthrough_parameters` ([guide](https://openrouter.ai/docs/guides/overview/multimodal/stt)).
  - [Scribe v3](https://openrouter.ai/api/v1/models/elevenlabs/scribe-v3/endpoints): `tag_audio_events`, `no_verbatim`, `seed`, `diarize`, `num_speakers`, `diarization_threshold`, `numbers_format`, `secondary_language_codes`. **No `use_multi_channel`, no `multichannel_output_style`.**
  - [MAI-Transcribe-2.5](https://openrouter.ai/api/v1/models/microsoft/mai-transcribe-2.5/endpoints): `locales`, `diarization`, `phraseList`, `enhancedMode`. **No `channels`.**
- The guide says some providers drop unlisted options silently and Azure forwards most fields as they are; it says to use the listed ones "or test any other option before relying on it". So an unlisted channel option is not proven impossible, only unsupported by anything written. We did not test.

### From the providers directly

**MAI (Azure).** The [fast transcription feature table](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/fast-transcription-create) marks "Channel (stereo)" as **not supported** for MAI-Transcribe-2 (it has no 2.5 column). The [MAI-Transcribe page](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/mai-transcribe), which covers 2.5, mentions no channel option. For other Azure models, `channels` takes at most two and [cannot be combined with diarization](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/fast-transcription-create).

**Scribe (ElevenLabs).** `use_multi_channel` exists ([multichannel guide](https://elevenlabs.io/docs/eleven-api/guides/how-to/speech-to-text/batch/multichannel-transcription), [API reference](https://elevenlabs.io/docs/api-reference/speech-to-text/convert)):

- At most 5 channels, each transcribed independently, `speaker_id` taken from the channel number. `multichannel_output_style=combined` returns one time-sorted word list with `channel_index`.
- **No diarization**: `diarize` must be false and `num_speakers` cannot be used. "If there are more [than one speaker per channel], it will assign the same speaker id to all speakers in the channel." The Voice Track's 2 to 5 friends would become one Speaker.
- Billing: "Each channel is billed independently at the full audio duration" ([API reference](https://elevenlabs.io/docs/api-reference/speech-to-text/convert)). No saving over two requests.

## 2. One request per Track: cost and silence

| Per audio minute, per Track | List price |
| --- | --- |
| MAI-Transcribe-2.5 | $0.10/hour = $0.00167 ([Microsoft](https://techcommunity.microsoft.com/blog/azure-ai-foundry-blog/mai-transcribe-2-5-1-on-multilingual-accuracy-and-speed-at-0-10-per-hour-of-audi/4578746); [OpenRouter endpoint](https://openrouter.ai/api/v1/models/microsoft/mai-transcribe-2.5/endpoints) gives `0.1`, unit not stated there) |
| Scribe v3 | $0.0000555.../second = $0.20/hour = $0.00333 ([OpenRouter endpoint](https://openrouter.ai/api/v1/models/elevenlabs/scribe-v3/endpoints), [ElevenLabs pricing](https://elevenlabs.io/pricing/api)) |

One Track through both models: about $0.005 per minute. Two Tracks: about $0.01 per minute.

- **Keyterms** (we send them): ElevenLabs charges extra on its own API. The [pricing page](https://elevenlabs.io/pricing/api) says $0.05/hour, the [API reference](https://elevenlabs.io/docs/api-reference/speech-to-text/convert) says a 20% surcharge, plus a 20 s minimum billable duration per request above 100 keyterms. **OpenRouter's docs do not say** whether this is passed on. `usage.cost` in the stored raw replies shows what was actually charged ([guide](https://openrouter.ai/docs/guides/overview/multimodal/stt)).
- **Silence, ElevenLabs**: billed. "Silence counts toward the billed duration ... there is no discount for silence" ([capability page FAQ](https://elevenlabs.io/docs/overview/capabilities/speech-to-text)).
- **Silence, MAI**: neither Microsoft nor OpenRouter says. The price is per hour of audio and OpenRouter reports `usage.seconds` as the input audio's duration ([guide](https://openrouter.ai/docs/guides/overview/multimodal/stt)), so assume it is billed.

## 3. Mostly silent audio

Not documented, for either model. The [MAI-Transcribe page](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/mai-transcribe), the [2.5 model card](https://microsoft.ai/pdf/MAI-Transcribe-2.5-Model-Card-Memo.pdf), Scribe's [capability page](https://elevenlabs.io/docs/overview/capabilities/speech-to-text), [API reference](https://elevenlabs.io/docs/api-reference/speech-to-text/convert) and [OpenRouter's guide](https://openrouter.ai/docs/guides/overview/multimodal/stt) say nothing, in what was read and searched, about:

- invented words on silent stretches,
- timestamps drifting after long silences,
- VAD or trimming as a recommended preparation for batch transcription.

The closest statement is about channels, not silence: ElevenLabs advises to "remove silent or unused channels before processing" ([multichannel guide](https://elevenlabs.io/docs/eleven-api/guides/how-to/speech-to-text/batch/multichannel-transcription)). Only a test with real audio can answer this.

## 4. Diarization on a one-speaker Track

| | Turn off | Set the speaker count |
| --- | --- | --- |
| MAI-2.5 | Yes: `diarization.enabled` defaults to false ([Microsoft](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/mai-transcribe)); OpenRouter's `diarize` is optional ([guide](https://openrouter.ai/docs/guides/overview/multimodal/stt)) | Not documented. Azure fast transcription has [`diarization.maxSpeakers`](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/fast-transcription-create), and OpenRouter passes `diarization` through, but the MAI page lists only `diarization.enabled` |
| Scribe v3 | Yes: `diarize` is optional ([API reference](https://elevenlabs.io/docs/api-reference/speech-to-text/convert)) | Yes, as a maximum: `num_speakers` up to 32, on OpenRouter's [allowed list](https://openrouter.ai/api/v1/models/elevenlabs/scribe-v3/endpoints). `diarization_threshold` only when `num_speakers` is unset |

For the Voice Track, `num_speakers` is a maximum, not an exact count ([API reference](https://elevenlabs.io/docs/api-reference/speech-to-text/convert)). Our Speakers come from MAI, so it would not change who said what there.

## 5. Zero data retention

- **Through OpenRouter: holds.** `elevenlabs/scribe-v3` (ElevenLabs) and `microsoft/mai-transcribe-2.5` (Azure) are both on the [ZDR endpoint list](https://openrouter.ai/api/v1/endpoints/zdr), neither marked as needing Safety Retention. `provider.zdr: true` with `provider.only` as we send it keeps working per request ([ZDR docs](https://openrouter.ai/docs/guides/features/zdr)). The same page announces CSAM screening that also applies to ZDR traffic, where flagged content may be retained.
- **ElevenLabs direct (needed for multi-channel): not by default.** Zero Retention Mode (`enable_logging=false`) is [for enterprise customers only](https://elevenlabs.io/docs/eleven-api/resources/zero-retention-mode).
- **Azure direct**: fast transcription, MAI models included, [stores neither audio nor output](https://learn.microsoft.com/en-us/azure/ai-foundry/responsible-ai/speech-service/speech-to-text/data-privacy-security). It has no channel mode for MAI anyway.

## What this means for merging into one Transcript

Our own reading of `app/server/fireshare/enrichment/steps/scribe.py`, not provider facts:

- Both Tracks share the Clip's timeline, so the word lists can be merged by `start`.
- **Speaker labels collide**: each reply numbers its Speakers from 0. Labels need a per-Track namespace. With diarization off, MAI words carry no speaker and fall to `speaker_unknown`; the Mic Track's words should get the Mic's Person instead.
- **`mark_unsure` must compare MAI and Scribe of the same Track**, before merging.
- **`join_sentences` repairs MAI's word-by-word alternation inside one reply**, so it belongs per Track, before merging. Overlap between Tracks is then real Crosstalk, which `group_turns` already allows.
- **Laughter** would come once per Track, and the Track it came from says whether it was the Mic's Person.
- **Friends' voices leaking into the Mic** would appear twice. No material to measure it, and neither provider offers cross-request de-duplication.
- **An entirely silent Track** could be skipped by our own level check before any request: it saves money and removes the undocumented risk of invented words. Trimming silence inside a Track would mean mapping timestamps back, so it should wait for evidence.
