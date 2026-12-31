# ADR-0027: Checking audio files with FFmpeg

- Status: Accepted
- Date: 2026-12-31

## Context
At upload the API reads an audio file's structure but does not decode the sound (ADR-0025), so a damaged, cut-off, silent or distorted file can be approved. Decoding is slow and runs complex code on a file from a user, so it does not belong in a web request.

## Decision
- An `AUDIO_CHECK` job in the worker decodes the whole file with FFmpeg and measures length, decoding errors, loudness (LUFS), true peak, clipping and silences of five seconds or more. It uses no AI, costs nothing and never changes the file.
- It starts by itself after an upload. An editor can also start it by hand.
- The rules are in `ams_core.audio_quality`. FAILED: nothing playable, more than 1% (at least one second) missing, or silence throughout. WARNINGS: any decoding error in the music, below -24 or above -7 LUFS, clipping, or a long silence. Anything else is PASSED.
- The result informs people. It does not change rights and blocks nothing yet.
- The job belongs to one `media_assets` row instead of a playlist, so a new file always needs a new check.
- The worker holds no storage key. The API gives each job a signed link to that one file, valid for six hours, and the worker verifies the checksum. The link is never logged or returned by the API.
- The API reports a check for the file that was asked about, never for a newer one.
- The downloaded copy has no name on the worker's disk, so it disappears even if the worker is killed.
- A problem with FFmpeg itself fails the job and is not reported as a damaged file.
- FFmpeg runs without the worker's environment variables or network protocols, with the format fixed from the upload, and with a time limit.

## Consequences
- FFmpeg must be installed wherever the worker runs, and in CI.
- If the worker is stopped for more than six hours, a waiting check fails and must be started again.
- An MP3 that was cut off before upload is noticed only if its header states the original length.
- The limits are starting points, not standards, and may need tuning on real music.

## Alternatives considered
- Giving the worker the service-role key: rejected because it opens every file of every workspace.
- Measuring in the API: rejected because decoding would block web requests.
- Failing tracks automatically: rejected because an unusual recording can be intended.

## Revisit when
Rendering exists and must decide whether a FAILED file blocks a video, or the worker has to store files of its own.
