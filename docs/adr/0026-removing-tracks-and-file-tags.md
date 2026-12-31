# ADR-0026: Removing tracks, and file tags as suggestions

- Status: Accepted
- Date: 2026-12-31

## Context
A track with a copyright problem must leave the app quickly and completely, but the rights history is append-only, and it is also the proof of how the problem was handled. Separately, typing a track's details by hand is slow when the file already holds them.

## Decision
- Removing a track takes it out of the library, every playlist, planning and rendering, and permanently erases all its audio files, including replaced ones. It cannot be undone.
- The database row stays, with who removed it, when and why, its licences, evidence and audit trail. The reasons are COPYRIGHT, DUPLICATE, MISTAKE and OTHER. COPYRIGHT and OTHER need a note.
- Anyone who can edit content or review rights may remove a track: it is the safe direction.
- The track becomes unreachable first and its files are erased next. If erasing fails, the app says so and it can be repeated.
- A claim is about the recording. When a track is removed over COPYRIGHT, every other track in the workspace whose current audio is the same file is rejected, and cannot be submitted or approved until its audio is replaced. The recording cannot be uploaded again. It is recognised by its checksum. Files that the removed track had replaced earlier are erased but not blocked.
- Locks are always taken in this order: recording, playlists, tracks by id.
- The title, artist, length, copyright and licence texts in a file are read and offered as suggestions. A person must save them: tags are often missing, wrong or copied. The app never saves them by itself, and they never set permission to use a track.

## Consequences
- A re-encoded copy of a removed recording has another checksum and is not recognised.
- Videos that were already rendered or published are not changed. Rendering and publishing must handle that when they exist.
- Evidence files are kept, because they document the case.

## Alternatives considered
- Deleting the database rows: rejected because it would erase the proof and break the append-only history.
- Hiding the track but keeping its audio: rejected because a copyright complaint needs the copy gone.
- Looking rights up in an online music database: useful later, but still not proof of a licence.

## Revisit when
Rendered videos exist, or a law or contract asks for a full erasure of records.
