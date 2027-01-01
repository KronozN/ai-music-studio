# ADR-0028: Preview videos

- Status: Accepted
- Date: 2026-12-31

## Context
A render request was only recorded; nothing made a video. The first video should be cheap and quick, so that a person can check the order, the sound and the titles before a final video exists.

## Decision
- A `RENDER_PREVIEW` job makes one small MP4 (640x360) of a playlist with FFmpeg, then waits for a person to approve or reject it. It uses no AI, costs nothing and publishes nothing.
- Every track must be rights-approved and have an audio file whose check did not fail. A missing, unchecked or FAILED file now blocks rendering (this settles the open question in ADR-0027).
- The request stores exactly what goes in: the audio files, their order, length and gain. The worker checks rights and files against it before it starts and again before it saves the video, and stops if anything has changed.
- Tracks are brought to -14 LUFS from the measurements of the audio check, but never above a -1 dBTP peak. Each fades in and out.
- Each track is decoded in its own FFmpeg run, because some files change format half-way. The audio check measures loudness after mixing down to stereo, as the video does.
- The picture is a plain background with the playlist, title and artist, drawn with Pillow because many FFmpeg builds cannot draw text. The DejaVu Sans font is included.
- The worker still holds no storage key. The API gives it a read link for each file and an upload link for the one video, all valid for two hours. They are never logged or returned.
- The video is stored in the private media bucket and is only served through the API to members of the workspace.
- Removing a track erases every video that contains it. After a copyright removal that covers every video with the same recording. A video cannot be watched once one of its tracks was removed, or refused after the approval it relied on, even if that track is opened for review again.
- The same video is not made twice: a preview with the same recordings in the same order is refused anywhere in the workspace, unless the earlier one failed, was cancelled or rejected, or can no longer be watched. One recording cannot be in a video twice, even through two tracks. It may be used with other tracks as often as wanted.
- Up to 50 tracks and 120 minutes, one preview per playlist at a time, and 50 MB per video. Long playlists get a lower sound quality to fit.

## Consequences
- A failed preview is not retried by hand; a new one is requested, with new links.
- If the worker is stopped for more than two hours, a waiting preview fails.
- Old previews stay in storage until one of their tracks is removed.
- Titles in scripts that DejaVu Sans lacks, such as Chinese or Devanagari, show as boxes.
- Final videos cannot be requested yet.

## Alternatives considered
- Giving the worker the service-role key: rejected, as in ADR-0027.
- Measuring loudness again while rendering: rejected because the audio check already has it.

## Revisit when
Final videos are built, a background can be chosen, or previews use too much storage.
