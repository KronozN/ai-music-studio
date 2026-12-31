# ADR-0025: Audio files for tracks

- Status: Accepted
- Date: 2026-12-31

## Context
Audio checks and rendering need the music itself. Until now a track held only facts about it, and its length was typed in by hand.

## Decision
- A track's audio is uploaded through the API to a private bucket (`MEDIA_BUCKET`, default `media`), separate from evidence. MP3, WAV, FLAC and M4A are accepted, up to 50 MB.
- The type is read from the content. The length, sample rate and channels are measured from the file, and the measured length replaces a typed one. A small reader of our own does this: a general library guessed the length of some MP3 and WAV files, and could be kept busy for 20 seconds by a crafted file.
- `media_assets` is append-only. The newest row is the current audio; earlier files are kept, because an approval may refer to them.
- Rights are approved for a specific recording. New audio on an APPROVED track sends it back to PENDING_REVIEW, and on a REJECTED track reopens it. Uploading the same file again changes nothing.
- The status is read again under a lock after the upload, so an approval given meanwhile does not cover the new file.
- A decision names the audio that was reviewed, and is refused if the current audio is a different one.
- Whoever changes a track after it was submitted counts as its submitter, so they cannot approve it when the workspace has other members (extends ADR-0016).

## Consequences
- The API holds one file in memory while it is uploaded or played.
- The music itself is not decoded, so some damaged files can pass. The audio check (FFmpeg) must decode it fully before rendering.
- Replaced files take up storage until there is a retention rule.
- A track without audio can still be planned and approved. Rendering will have to require it.

## Alternatives considered
- Signed uploads straight to storage (ADR-0011): better for large files, but the file would have to be fetched back to be checked. Revisit for longer recordings.
- FFmpeg in the API: rejected because heavy media work belongs in the worker.

## Revisit when
Files over 50 MB are needed, or several people upload at once.
