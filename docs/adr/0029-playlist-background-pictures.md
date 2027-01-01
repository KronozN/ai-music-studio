# ADR-0029: Background pictures for playlists

- Status: Accepted
- Date: 2027-01-01

## Context
Videos had a plain background. A picture can be protected by copyright just like music, so it needs the same care before it ends up in a video.

## Decision
- A playlist can have one current picture, stored in its own table, `playlist_backgrounds`, because `media_assets` only describes audio. A new upload replaces it. Without a picture, videos keep the plain background.
- Whoever adds a picture must state why it may be used, where it comes from, any credit line, and that commercial use and use on YouTube are allowed. This is one form, not the two licences and separate evidence files that a track has.
- Each picture waits for review. The page asks the reviewer to open it first. If a workspace has other members, whoever added it cannot approve it; if not, the approval is recorded as self-approved. An approval can be withdrawn. A refusal is final; upload the picture again to have it reviewed again. Every step is kept in an append-only table.
- A picture that is waiting or rejected blocks new videos, so nobody gets the plain background by surprise.
- Still PNG and JPEG pictures only, recognised by content, from 1280x720 up to 40 megapixels and 10 MB.
- A video records exactly which picture it shows. The worker gets a read link, checks the checksum, and checks the approval before it starts and again before it saves the video.
- The picture is cropped to fill the frame and shown at half brightness, with outlined text on top.
- Removing a picture erases its file and every video that shows it. Its rights record stays. Anyone who can edit or review may do this, also for a picture that was replaced. An earlier picture never comes back by itself. Withdrawing an approval hides the videos but does not erase them.
- The same recordings with another picture count as another video, but only in the same playlist. This narrows the rule of ADR-0028 against making the same video twice.

## Consequences
- The credit line is stored and shown in the app, but not yet in the video or its description. That must happen before anything is published.
- The same file in two playlists is two pictures. Removing one does not remove the other, and a removed picture can be uploaded again.

## Alternatives considered
- The full track rights workflow for pictures: rejected for now as too much work for one still picture.
- One shared picture library: useful later, but not needed for one picture per playlist.

## Revisit when
Final videos are built, pictures are made by AI, or the same picture is often used in several playlists.
