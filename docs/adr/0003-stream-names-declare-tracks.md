# The names of its audio streams say that a Clip has Tracks

A Clip has Tracks when its file holds exactly five AAC audio streams named Mix, Game, Mic, Voice and Other, in that order, with the Mix as default. Nothing else declares them: no version number, although Nightcap's own format has one, and no upload field. The names work for every way a file gets in (token upload, browser upload, scanned folder), survive a stream copy, and disappear together with the Tracks when a tool keeps only one sound. Any other file is handled as having one sound and is never refused.

## Consequences

- Exported files can't be changed afterwards, so the meaning of these five names is fixed. A contract that changes it must use other names; a Fireshare that doesn't know those plays the Mix.
- The file doesn't say whose Mic it is, because everyone who can download a Clip could read that. Only the upload carries the Person (`recorder_id`).
- SteamReplay writes these names and recognises its own Clips by the same rule. The two programs share no code, so a change here needs one there.

## Considered Options

- **A version note in the file's comment**: allows a new meaning under the same names, but the comment stays when a tool drops the Tracks, so both would have to be checked. A metadata field of our own is lost in a plain stream copy.
- **An upload field**: files from a scanned folder or the browser would never have Tracks.
- **Taking whatever Tracks a file has**: every later step would have to handle any combination.
