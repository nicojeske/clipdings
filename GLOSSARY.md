# Fireshare (fork)

A self-hosted library of gaming clips shared within a friend group, extended in this fork toward LLM-assisted highlight compilations.

## Language

### Library

**Clip**:
A single recorded gameplay video in the library, with its trim, crop, game and tags.
_Avoid_: Video (except when naming the code model), recording

**Uploader**:
The account a clip was uploaded through. Often a shared account, so it says nothing about whose recording the clip is.
_Avoid_: Owner, author

**API token**:
A secret that lets a tool such as SteamReplay act as one account: upload clips, read their Clip Context and review them, and for an admin's account send and judge Lore Suggestions, always within that account's rights.
_Avoid_: Upload token

**Library token**:
A read-only secret (`fsr_`) that lets a tool read the library API (Clip Context, video downloads). It acts as no account and cannot write; an API token is the one that can.
_Avoid_: API token (that is the account-bound `fsk_` one), read token

**Person**:
A member of the friend group, known in the library by their person tag. A person can be a Recorder, a named Speaker, and the owner of a Fireshare account.
_Avoid_: User (an account, not a human), player, member

**Recorder**:
The person whose screen and point of view a clip shows: on a clip with Tracks whoever the Mic's Speaker is, otherwise the Uploader when the Uploader is a person's own account, and unknown when neither says. Two clips of the same moment from different Recorders are duplicate POVs.
_Avoid_: Uploader (a different thing), POV owner

**Track**:
One sound of a clip kept apart from the others, as Nightcap records it: the Game, the Mic (the Recorder's own microphone), the Voice (the friends in the voice chat) or Other (music, browser, notifications). Most clips have none, only their Mix.
_Avoid_: Channel, stream, audio track (a file can hold one that is no Track)

**Mix**:
The sound of a clip as one, which is what plays by default: all of its Tracks together, each as it was recorded, or the only sound a clip has.
_Avoid_: Master, main track

**Gaming night**:
One evening of the group playing together, counted from midday to 6 am the next morning by when its clips were recorded (or uploaded, when that's all that is known). Worked out when needed, never kept as a thing of its own.
_Avoid_: Session (Steam's word for a recording), event, batch

**Group Lore**:
What the friend group knows about itself and an outsider would miss: who's who, facts about its people, running gags and its own words, so that an LLM can understand in-jokes and names. It is all Lore Entries together and nothing beside them.
_Avoid_: Context (overloaded), prompt, note (only a form that readers get it in)

**Lore Entry**:
One piece of Group Lore: a name as its heading, an explanation, the spellings of what is really said, the spellings it is often misheard as, the Persons it is about, and what it rests on: moments in clips, or a human's own words. Of one of four kinds:
- **Person**: who someone is, by name or nickname, whether or not the library knows them as a Person. Pets count too.
- **Fact**: something lasting that is true of someone.
- **Gag**: something the group keeps joking about or repeating as a saying. A fact the group makes a joke of is a gag. It lists every clip known to show it, not only those that first proved it.
- **Word**: a word of the group's own, with its meaning or only its spelling.

_Avoid_: Lore item, note, profile (a Person's entries shown together, not a thing of its own)

**Lore Suggestion**:
A proposal by an agent to add, change or remove one Lore Entry, with its reason and what it rests on. It waits until an admin accepts it, with or without edits, or dismisses it: as "not yet", so that later evidence may bring it back, or as "never". The same find in other words is the same suggestion.
_Avoid_: Candidate, draft entry, recommendation, proposal

**Lore Terms**:
The spellings of all persons, facts and words in Group Lore, written the way the group spells them: what speech recognition is told to expect. A gag's spellings are not among them, so that a gag can't make itself heard and so prove itself; nor are an entry's name and its misheard spellings.
_Avoid_: Keyterms (the provider's word), vocabulary

### Clip context

**Source Note**:
What the tool a clip came from said about it at upload (its highlight kind, the reason it was picked, a quote), kept as a hint for the LLM, never as fact.
_Avoid_: Seed context, highlight data

**Clip Context**:
Everything known about what happens inside a clip, gathered so an LLM can judge it without watching it.
_Avoid_: Metadata (too broad), clip info

**Key Moment**:
The span inside a clip that carries its point: from the setup, through the payoff, to the end of the reaction.
_Avoid_: Highlight (the whole clip already is one), segment

**Enrichment**:
Deriving clip context from a clip's audio and frames.
_Avoid_: Analysis, processing, tagging

**Transcript**:
The time-coded speech in a clip, split into turns by speaker. On a clip with Tracks it holds only what is heard on the Mic and the Voice, and nothing said in the Game or on Other.
_Avoid_: Subtitles, captions (captions are what a compilation shows on screen)

**Unsure word**:
A word of a Transcript that was probably misheard: the second speech model heard nothing there, or surely heard another word. It stops being unsure once a person touches or confirms it.
_Avoid_: Low confidence, doubtful

**Turn**:
A stretch of a Transcript one Speaker says without a long pause. Another Speaker ends it only by speaking in one of its pauses; Crosstalk over it does not. Turns follow from the words and their Speakers and are never kept on their own: a word added between two turns of the same Speaker joins them into one. Shown as a line in the editor's Transcript panel.
_Avoid_: Line (only the panel's look), utterance, segment

**Crosstalk**:
Two Speakers talking at once: words of different Speakers that overlap in time. One Speaker's own words never overlap. A Transcript has it where one Speaker talks into another's sentence; a Correction can add more.
_Avoid_: Overlap (too generic), interruption

**Speaker**:
A distinct voice in one clip's transcript, named as a person once a human confirms who it is, and anonymous otherwise. Everything on the Mic is one Speaker, named from the start as the person the upload says was recording. The same person in two clips is two Speakers.
_Avoid_: Player, participant

**Correction**:
A person's edited version of a clip's Transcript and its Speakers, which every reader uses in place of the machine's, kept next to the unchanged original.
_Avoid_: Override, edit, fix

**Review state**:
Whether a person has checked a clip's Transcript: awaiting review, reviewed or skipped.
_Avoid_: Status, approval

**Reviewer**:
An account that may review a clip (correct its words, name its Speakers, set its Review state, revert to the automatic Transcript): every account that may edit the clip, and every account that may upload if the clip is its own, isn't private, or it may see private clips. Reviewing gives no other right over the clip.
_Avoid_: Editor (may also change title, trim and privacy), approver

**Reviewing now**:
An account has the clip open for review, as its client last reported within two minutes. Shown to other Reviewers so they pick another clip; it is information, never a lock, and not a Review state.
_Avoid_: Lock, claim, presence

**Voice Profile**:
How a person's voice sounds, learned only from the Speakers of reviewed clips that are named as that person. It suggests names for new Speakers and never names anyone on its own. It also answers SteamReplay's lookups (`POST /api/voices/identify`: who speaks in each excerpt of an audio file), and learns nothing from them.
_Avoid_: Voiceprint, speaker model

### Compilation

Highlight Compilations (Edit Plan, Review Round, Drafting Rules, Caption, Effect, Effect Recipe) are built by a separate project, fireshare-highlights (`~/projects/fireshare-highlights`), and its `GLOSSARY.md` defines those terms. This glossary covers only what the library and Enrichment need.

**Highlight Compilation**:
A single video cut together from moments of several clips, such as a recap of one or more gaming nights or a funny-moments reel. Built outside Fireshare from the library's Clip Context.
_Avoid_: Montage (a style, not the thing), highlight video, reel
