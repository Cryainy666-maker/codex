# Names, turns and breath pauses

Priority: actual spoken wording/time, current-script name spelling and speaker context, acoustic pause/complete thought, then reading width. Do not substitute an older script or copy unspoken lines into the film.

## Name checks

Record the script path and SHA-256. A changed file requires a reference update. Build this project's glossary from speakers, family/location contexts and user-confirmed additions. Keep it with the project and export QC. Check full names, surnames, vocatives, titles and family/location names. An unfamiliar capitalized spelling before `family` deserves comparison with the current glossary.

Automatic corrections need a unique script target, surrounding matching dialogue and a close proper-name spelling. Ordinary words and ambiguous multiword homophones become review proposals. Names are not a global replacement dictionary. Do not silently drop extra syllables or words: verify a false name, actual speech or interruption.

## Boundary checks

Check both sides of every script-supported turn change. A one-word address belongs to its speaker even when attaching it to the previous speaker makes a fuller caption.

Regression example: speaker A says `I'd never forget that crescent scar`; speaker B says `My brother`. They must be separate captions. If the next word's timestamp includes leading silence, start it at the waveform-supported onset. Two visual lines in the same caption do not separate turns.

A cue ending `...knockout thanks` with a later cue starting `for the gift` may have the next speaker's first word too early. Move it to that utterance at its true time, keeping all words. This applies to pronouns, articles, conjunctions, vocatives and contractions without an episode-specific replacement list.

Protect verb/object, auxiliary/verb, possessive/noun, names and idioms. A small pause within a phrase need not create a split. Short-display flags never authorize rejoining speakers. When width does not fit, choose another verified word boundary and preserve the whole utterance.

## Review and editor handoff

Retain original/aligned timing, probabilities, script version, before/after edit logs, SRT versions and QC. Imported SRTs without these details are evidence-incomplete, not confidence-perfect. Resolve high-risk boundary flags before export. Report unresolved low confidence, name proposals, short/fast display and awkward lines honestly.

If editor import is in scope, hand off the current exported SRT and selected style preset. Back up the current draft; preserve other tracks/assets; verify counts, times, style and file readback. File checks and playback checks are distinct. Neither proves full listening or visual acceptance.

These rules add no approval flow. Proceed within existing user authorization. Do not overwrite manual work or repeat a full ASR pass merely for a formatting adjustment.
