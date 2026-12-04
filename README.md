# AI Music Studio

An AI-assisted music production and YouTube publishing platform for
planning playlists, sourcing music, managing usage rights, producing
long-form videos, and preparing approved content for YouTube.

The platform is designed around a **semi-autonomous workflow**: AI
agents handle planning and production tasks, while a human reviews music
rights, video quality, and publication decisions.

> **Important:** AI-generated, public-domain, and licensed music are not
> automatically interchangeable from a rights perspective. Every track
> must have documented provenance and permissions for the intended use.
> The system is designed to record and support rights review; it does
> not provide legal advice or guarantee that a track will never receive
> a copyright claim.

------------------------------------------------------------------------

## Contents

-   [Project goals](#project-goals)
-   [Core capabilities](#core-capabilities)
-   [Architecture](#architecture)
-   [Technology stack](#technology-stack)
-   [Agent responsibilities](#agent-responsibilities)
-   [Production workflow](#production-workflow)
-   [Repository structure](#repository-structure)
-   [Prerequisites](#prerequisites)
-   [Getting started](#getting-started)
-   [Environment configuration](#environment-configuration)
-   [Local development](#local-development)
-   [Database design](#database-design)
-   [API overview](#api-overview)
-   [Media production](#media-production)
-   [Rights and compliance controls](#rights-and-compliance-controls)
-   [YouTube integration](#youtube-integration)
-   [Security](#security)
-   [Testing and quality assurance](#testing-and-quality-assurance)
-   [Deployment approach](#deployment-approach)
-   [Development roadmap](#development-roadmap)
-   [Cost considerations](#cost-considerations)
-   [Contribution guidelines](#contribution-guidelines)
-   [Disclaimer](#disclaimer)

------------------------------------------------------------------------

## Project goals

AI Music Studio aims to provide a repeatable production workflow for
music playlists and long-form YouTube videos.

Initial product objectives:

1.  Create playlists across multiple genres and moods.
2.  Support three music source categories:
    -   Original AI-generated music.
    -   Public-domain compositions and recordings that have been
        separately verified.
    -   Music used under an appropriate licence.
3.  Maintain track-level provenance and licence evidence.
4.  Coordinate specialised AI agents through a controlled workflow.
5.  Perform audio quality checks and assemble tracks into a video.
6.  Generate visual assets, thumbnails, titles, descriptions, and track
    chapters.
7.  Require human approval before publication.
8.  Keep production history and audit records.

The initial target is a **30--60 minute video**. The MVP should first
prove the complete workflow with a shorter test playlist before scaling
to the target duration.

## Core capabilities

  -----------------------------------------------------------------------
  Area                                Capability
  ----------------------------------- -----------------------------------
  Playlist planning                   Genre, mood, duration, track count,
                                      and sequence planning

  Music sourcing                      AI-generated, public-domain, and
                                      licensed source categories

  Rights management                   Licence records, evidence files,
                                      restrictions, and review status

  Agent orchestration                 Stateful workflow, task assignment,
                                      retries, and approval pauses

  Audio quality                       File validation, loudness analysis,
                                      clipping checks, and transitions

  Visual production                   Background artwork, title cards,
                                      and thumbnails

  Video production                    Audio assembly, visual composition,
                                      chapter timestamps, and MP4 export

  YouTube preparation                 Metadata, thumbnail, upload
                                      workflow, and publication status

  Operations                          Job history, agent logs, errors,
                                      and usage tracking
  -----------------------------------------------------------------------

## Architecture

The platform uses a modular architecture. The web application, API,
agent orchestration, and media workers are separate logical components.

``` text
                         USER
                          |
                          v
              NEXT.JS WEB APPLICATION
       Dashboard | Playlists | Music | Rights
              Approvals | Video | YouTube
                          |
                          v
                    FASTAPI BACKEND
              Authentication / API / Jobs
                          |
                          v
                  LANGGRAPH WORKFLOW
                          |
       +------------------+-------------------+
       |                  |                   |
       v                  v                   v
  LLM PROVIDER       MUSIC PROVIDERS      RIGHTS CHECKS
       |                  |                   |
       +------------------+-------------------+
                          |
                          v
                 BACKGROUND JOB QUEUE
                    Redis / Celery
                          |
             +------------+------------+
             |                         |
             v                         v
       AUDIO PROCESSING           VIDEO RENDERING
       FFmpeg / librosa              FFmpeg
             |                         |
             +------------+------------+
                          |
                          v
                SUPABASE / OBJECT STORAGE
             PostgreSQL | Auth | Media Files
                          |
                          v
                 HUMAN APPROVAL GATES
                          |
                          v
                  YOUTUBE DATA API
                 Private upload first
```

### Architectural principles

-   **Provider independence:** External LLM and music-generation
    services should be accessed through adapters so providers can be
    changed without rewriting the workflow.
-   **Asynchronous processing:** Music generation and video rendering
    must run in background workers, not in short-lived web request
    handlers.
-   **Rights-first production:** A track must not enter an approved
    playlist unless its provenance and intended-use permissions have
    been reviewed.
-   **Human-controlled publication:** Agents may prepare an upload, but
    publishing requires explicit approval.
-   **Traceability:** Store job IDs, agent outputs, evidence references,
    decisions, and asset checksums.

## Technology stack

  -----------------------------------------------------------------------
  Layer                   Technology              Responsibility
  ----------------------- ----------------------- -----------------------
  Frontend                Next.js App Router      Web dashboard and user
                                                  workflows

  Package manager         pnpm                    JavaScript/TypeScript
                                                  workspace management

  Frontend language       TypeScript              Typed UI and API
                                                  contracts

  UI styling              Tailwind CSS            Styling and responsive
                                                  layout

  UI components           shadcn/ui               Accessible interface
                                                  components

  Backend                 Python + FastAPI        REST API and
                                                  application services

  Validation              Pydantic / Zod          Backend and frontend
                                                  schema validation

  Agent orchestration     LangGraph               Stateful agent
                                                  workflows and human
                                                  interrupts

  Workflow automation     n8n (later phase)       Scheduled and external
                                                  business workflows

  Database                Supabase PostgreSQL     Relational application
                                                  data

  Authentication          Supabase Auth           User identity and
                                                  sessions

  Object storage          Supabase Storage or     Audio, images, licence
                          S3-compatible storage   evidence, and video
                                                  files

  Background jobs         Celery + Redis          Long-running production
                                                  tasks

  Media processing        FFmpeg                  Audio and video
                                                  assembly

  Audio analysis          librosa, pyloudnorm,    Audio inspection and
                          soundfile               measurement

  YouTube                 YouTube Data API v3     Upload and metadata
                                                  management

  Monitoring              Sentry and structured   Error tracking and
                          logs                    observability

  Frontend hosting        Vercel or equivalent    Next.js deployment

  API/worker hosting      Container platform      Persistent API and
                                                  worker processes
  -----------------------------------------------------------------------

The exact versions of dependencies should be pinned and reviewed during
implementation. Python dependencies should be managed independently, for
example with `uv`.

## Agent responsibilities

The initial design uses one orchestrator and eight specialised agents.

  -----------------------------------------------------------------------
  Agent                   Responsibility          Typical output
  ----------------------- ----------------------- -----------------------
  Master Orchestrator     Controls state, assigns Workflow state
                          tasks, handles retries  
                          and approval pauses     

  Research Agent          Identifies candidate    Source records
                          music sources and       
                          provider options        

  Playlist Planner        Plans genre, mood,      Structured playlist
                          sequence, and target    
                          duration                

  Music Producer          Requests or imports     Track asset and
                          audio assets through    provenance
                          approved providers      

  Rights Compliance Agent Extracts licence        Rights assessment
                          conditions and checks   
                          required evidence       

  Visual Designer         Creates or sources      Artwork and thumbnail
                          approved visual assets  

  Audio Engineer          Checks technical audio  Audio QC report
                          quality and transitions 

  Video Producer          Combines approved       Rendered video and
                          tracks and visuals      chapters

  YouTube Manager         Prepares metadata and   Upload record
                          manages authorised      
                          uploads                 
  -----------------------------------------------------------------------

Agents should return validated structured data rather than relying on
free-form messages. The rights decision must also be enforced by
deterministic application rules and human review, not solely by an LLM.

## Production workflow

1.  A user creates a playlist brief in the dashboard.
2.  The Playlist Planner creates a proposed track sequence and target
    durations.
3.  The Research Agent identifies suitable source options where needed.
4.  The Music Producer generates or imports candidate audio.
5.  The Rights Compliance Agent checks source provenance, licence terms,
    and evidence.
6.  A human reviews unresolved or restricted rights cases.
7.  The Audio Engineer validates approved audio files.
8.  The Visual Designer creates or selects suitable visual assets.
9.  The Video Producer renders the playlist into an MP4.
10. Automated quality checks validate the rendered output.
11. A human reviews and approves the final video and metadata.
12. The YouTube Manager uploads the video as private or unlisted.
13. A final authorised user confirms whether the video can be published.

### Workflow states

Use a controlled status vocabulary. Suggested values:

-   `PENDING`
-   `PROCESSING`
-   `COMPLETED`
-   `FAILED`
-   `PENDING_REVIEW`
-   `APPROVED`
-   `REJECTED`
-   `CANCELLED`

Transitions should be validated by the backend. For example, a video
must not move to an upload-ready state if any included track lacks an
approved rights record.

## Repository structure

The proposed repository is a pnpm workspace for the TypeScript
application and shared packages, with Python services managed
separately.

``` text
ai-music-studio/
├── apps/
│   └── web/
│       ├── src/
│       │   ├── app/
│       │   │   ├── dashboard/
│       │   │   ├── playlists/
│       │   │   ├── music-library/
│       │   │   ├── rights-management/
│       │   │   ├── production/
│       │   │   ├── approvals/
│       │   │   ├── videos/
│       │   │   ├── youtube/
│       │   │   └── settings/
│       │   ├── components/
│       │   ├── hooks/
│       │   ├── lib/
│       │   └── types/
│       └── package.json
├── services/
│   ├── api/
│   │   ├── app/
│   │   │   ├── api/
│   │   │   ├── agents/
│   │   │   ├── workflows/
│   │   │   ├── services/
│   │   │   ├── models/
│   │   │   ├── schemas/
│   │   │   └── main.py
│   │   └── pyproject.toml
│   └── worker/
│       ├── tasks/
│       ├── audio/
│       ├── video/
│       └── Dockerfile
├── packages/
│   ├── shared-types/
│   └── config/
├── infrastructure/
│   ├── docker/
│   └── migrations/
├── pnpm-workspace.yaml
├── package.json
├── .env.example
└── README.md
```

The exact structure can evolve. Avoid splitting the initial application
into many independently deployed microservices before there is a
demonstrated need.

## Prerequisites

Install the following tools before starting development:

-   Node.js 22 LTS or a currently supported LTS release.
-   pnpm.
-   Python 3.11 or a version supported by the selected AI/media
    dependencies.
-   `uv` for Python environment and dependency management (recommended).
-   FFmpeg.
-   Git.
-   Docker and Docker Compose (recommended for local infrastructure).
-   A Supabase project or local Supabase development environment.
-   API credentials for the LLM and selected music/visual providers.
-   A Google Cloud project for YouTube Data API access when YouTube
    integration is implemented.

Check installations:

``` bash
node --version
pnpm --version
python --version
uv --version
ffmpeg -version
git --version
```

## Getting started

### 1. Create the Next.js application

If the repository has not yet been created:

``` bash
pnpm create next-app@latest ai-music-studio
cd ai-music-studio
```

Select:

-   TypeScript: Yes
-   ESLint: Yes
-   Tailwind CSS: Yes
-   App Router: Yes
-   `src/` directory: Yes
-   Import alias: `@/*`

### 2. Initialise pnpm workspace

At the repository root, create `pnpm-workspace.yaml`:

``` yaml
packages:
  - "apps/*"
  - "packages/*"
```

For a workspace setup, place the Next.js application in `apps/web` and
define root scripts in the root `package.json`.

Example root `package.json`:

``` json
{
  "name": "ai-music-studio",
  "private": true,
  "packageManager": "pnpm@10",
  "scripts": {
    "dev": "pnpm --filter web dev",
    "build": "pnpm --filter web build",
    "lint": "pnpm --filter web lint",
    "typecheck": "pnpm --filter web typecheck"
  }
}
```

Replace the illustrative pnpm version with the version pinned by the
project team. Keep the actual lockfile committed.

### 3. Install frontend dependencies

Run from the repository root or the web workspace as appropriate:

``` bash
pnpm add @supabase/supabase-js @supabase/ssr
pnpm add zod lucide-react recharts
pnpm add react-hook-form @tanstack/react-query
```

Initialise shadcn/ui using its current Next.js instructions, then add
only the components needed by the application.

### 4. Set up the Python API

``` bash
mkdir -p services/api
cd services/api

uv init
uv add fastapi "uvicorn[standard]" pydantic pydantic-settings
uv add langgraph langchain
uv add supabase httpx python-multipart
```

Add worker, Redis, and media dependencies when implementing background
processing. Install FFmpeg separately using the operating system's
package manager or an approved container image.

### 5. Configure the database

Create a Supabase project, configure authentication and storage, and
apply version-controlled SQL migrations from
`infrastructure/migrations/`.

Do not use the Supabase service-role key in browser code.

### 6. Start local development

The exact commands depend on the workspace scripts and Python
application entry point. A typical local setup uses separate terminals:

``` bash
# Terminal 1: Next.js
pnpm dev

# Terminal 2: FastAPI
cd services/api
uv run uvicorn app.main:app --reload --port 8000
```

Run the worker and Redis service separately once the background-job
implementation is in place.

## Environment configuration

Create a local `.env.local` for the Next.js application and an
appropriate environment file for the Python API and worker. Never commit
real credentials.

Example `.env.example`:

``` dotenv
# Frontend
NEXT_PUBLIC_APP_URL=http://localhost:3000
NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1

# Supabase: public browser-safe values
NEXT_PUBLIC_SUPABASE_URL=
NEXT_PUBLIC_SUPABASE_ANON_KEY=

# Backend only: never expose these to the browser
SUPABASE_URL=
SUPABASE_SERVICE_ROLE_KEY=
DATABASE_URL=

# LLM provider
LLM_PROVIDER=
LLM_API_KEY=
LLM_MODEL=

# Music generation provider
MUSIC_PROVIDER=
MUSIC_PROVIDER_API_KEY=

# Image generation provider
IMAGE_PROVIDER=
IMAGE_PROVIDER_API_KEY=

# Background jobs
REDIS_URL=redis://localhost:6379/0

# YouTube OAuth
YOUTUBE_CLIENT_ID=
YOUTUBE_CLIENT_SECRET=
YOUTUBE_REDIRECT_URI=

# Application
APP_ENV=development
LOG_LEVEL=INFO
```

Provider-specific configuration should be added only when that provider
is selected. Use a secret manager in deployed environments. The
`.env.example` file must contain placeholders only.


## Local development

Recommended development conventions:

-   Use TypeScript strict mode.
-   Validate all external input at API boundaries.
-   Use Pydantic for Python request and response models.
-   Use Zod for frontend forms and shared validation where appropriate.
-   Keep API routes thin; put business logic in service modules.
-   Use database migrations rather than manually changing production
    schemas.
-   Make background tasks idempotent.
-   Record external provider request IDs and errors.
-   Use structured logs with a production job ID.
-   Keep media files out of Git.

# Package management

    pnpm infra:up      # Postgres (localhost:5433) and Redis (localhost:6379)
    pnpm dev:all       # infrastructure, web (3000) and API (8000) together
    pnpm infra:down    # stop containers, keep data
    pnpm infra:reset   # stop containers and DELETE local data

-   Copy variables from `.env.example` into `apps/web/.env.local` and `services/api/.env`.

## Database design

The initial relational model should include:

  -----------------------------------------------------------------------
  Table                               Purpose
  ----------------------------------- -----------------------------------
  `profiles`                          User profile and application role

  `playlists`                         Playlist metadata, genre, mood,
                                      duration, and status

  `tracks`                            Track metadata, source category,
                                      provider, duration, and checksum

  `playlist_tracks`                   Track-to-playlist relationship and
                                      sequence

  `music_licenses`                    Licence terms and track-level
                                      rights assessment

  `license_evidence`                  Licence documents, receipts, source
                                      records, and evidence references

  `media_assets`                      Audio, artwork, thumbnails, and
                                      other asset references

  `production_jobs`                   End-to-end production job state

  `agent_runs`                        Agent inputs, outputs, execution
                                      status, and errors

  `approvals`                         Human decisions and reviewer
                                      comments

  `video_outputs`                     Rendered video location, duration,
                                      and QC state

  `youtube_uploads`                   YouTube video ID, privacy state,
                                      upload state, and publication time
  -----------------------------------------------------------------------

Store large files in object storage, not PostgreSQL. Store storage keys,
checksums, metadata, and relationships in the database.

### Track provenance

Every track should record, where applicable:

-   Source category.
-   Rights holder or provider.
-   Original source URL or provider asset ID.
-   Date acquired or generated.
-   Applicable licence or terms version.
-   Commercial-use permission.
-   YouTube-use permission.
-   Attribution requirements.
-   Modification and redistribution restrictions.
-   Territory and validity period.
-   Content ID conditions.
-   Evidence document references.
-   Reviewer and review date.

A public-domain composition does not automatically make a modern
recording public domain. Store composition and sound-recording
provenance separately where relevant.

## API overview

The backend API should be versioned under `/api/v1`.

  Method   Endpoint                       Purpose
  -------- ------------------------------ ---------------------------
  `POST`   `/playlists`                   Create playlist
  `GET`    `/playlists`                   List playlists
  `GET`    `/playlists/{id}`              Get playlist details
  `POST`   `/playlists/{id}/plan`         Generate playlist plan
  `POST`   `/tracks/generate`             Request music generation
  `GET`    `/tracks`                      List tracks
  `POST`   `/tracks/{id}/verify-rights`   Start rights assessment
  `POST`   `/jobs`                        Start production workflow
  `GET`    `/jobs/{id}`                   Get job status
  `GET`    `/jobs/{id}/agents`            Get agent run history
  `POST`   `/jobs/{id}/approve`           Approve a review stage
  `POST`   `/jobs/{id}/reject`            Reject a review stage
  `POST`   `/videos/render`               Start video rendering
  `GET`    `/videos/{id}`                 Get video details
  `POST`   `/youtube/connect`             Start YouTube OAuth
  `POST`   `/youtube/upload`              Upload an approved video
  `GET`    `/youtube/uploads`             List upload records

Long-running operations should return a job identifier promptly. The
frontend can retrieve status through polling or a real-time update
mechanism.

## Media production

### Audio processing

The audio worker should:

1.  Validate the input file and format.
2.  Record duration, sample rate, channel count, and checksum.
3.  Detect clipping and technical anomalies.
4.  Measure loudness and dynamic range.
5.  Apply approved processing without unnecessarily damaging dynamics.
6.  Arrange tracks and transitions.
7.  Export the final audio mix.
8.  Validate the exported file.

Suggested tools:

-   FFmpeg for conversion, mixing, and encoding.
-   librosa for analysis.
-   pyloudnorm for loudness measurement.
-   soundfile for audio file handling.

### Video rendering

The video worker should:

1.  Retrieve only approved audio and visual assets.
2.  Build the track sequence.
3.  Calculate track chapter timestamps.
4.  Compose the visual background and title overlays.
5.  Render a preview.
6.  Render the final MP4 after approval of the preview.
7.  Validate duration, codecs, dimensions, and audio/video
    synchronisation.
8.  Store the final asset and checksum.

Suggested initial export profile:

  Setting             Starting value
  ------------------- ----------------
  Resolution          1920 × 1080
  Aspect ratio        16:9
  Video codec         H.264
  Audio codec         AAC
  Audio sample rate   48 kHz
  Frame rate          30 FPS
  Container           MP4

These are configurable defaults, not a substitute for checking current
platform recommendations.

## Rights and compliance controls

Copyright and monetisation compliance are core product requirements.

### Source categories

**AI-generated music**

Record the provider, generation date, model or service reference,
applicable terms, account entitlement, and commercial-use conditions. Do
not assume every AI music service grants the same rights.

**Public-domain music**

Verify the legal status of the underlying composition and the particular
recording. Record the jurisdiction and basis for the public-domain
assessment.

**Licensed music**

Retain the licence agreement, receipt, attribution instructions,
permitted platforms, commercial-use scope, territory, duration, and
restrictions.

### Mandatory controls

-   No track should be marked approved without evidence appropriate to
    its source.
-   No playlist should be marked ready if it contains an unapproved
    track.
-   The rights agent must not invent missing permissions.
-   Ambiguous licence terms must be escalated to a human reviewer.
-   Content ID conditions must be recorded and checked.
-   Licence documents must be retained securely.
-   The final video must retain a manifest of all included tracks and
    assets.
-   Publication must require explicit human authorisation.

A rights assessment is an operational control, not a legal opinion or a
guarantee against claims.

## YouTube integration

Use YouTube Data API v3 and OAuth 2.0.

Expected integration operations:

-   `videos.insert` --- upload video.
-   `videos.update` --- update metadata.
-   `thumbnails.set` --- upload thumbnail.
-   `videos.list` --- retrieve video information.
-   `channels.list` --- retrieve channel information.

Use resumable uploads for large video files. Start with private or
unlisted uploads and require a final review before public publication.

The application should:

-   Store OAuth tokens securely.
-   Request only the required scopes.
-   Handle token expiry and revocation.
-   Track upload progress and failures.
-   Avoid duplicate uploads after retries.
-   Store the returned YouTube video ID.
-   Preserve the approved title, description, thumbnail, and track
    chapters.
-   Record the user who authorised publication.

Check current YouTube API quota rules and project verification
requirements before production deployment.

## Security

Minimum security requirements:

-   Supabase Auth for user identity.
-   Row Level Security for exposed database tables.
-   Server-side validation of user identity and permissions.
-   No service-role keys in client-side code.
-   Encrypted storage for OAuth refresh tokens and provider credentials.
-   Private object-storage buckets for source media and licence
    evidence.
-   Signed URLs with limited validity for file access.
-   Role-based access to approvals and publishing.
-   Audit records for agent actions and human decisions.
-   File type, size, and content validation.
-   Rate limits and retry limits for external services.
-   Restricted agent tools and scoped credentials.
-   No unrestricted shell or filesystem access for LLM agents.

Treat uploaded licence documents and third-party metadata as untrusted
input. They must not be allowed to override system instructions or
application policy.

## Testing and quality assurance

Testing should cover the application, agents, rights controls, and media
pipeline.

### Frontend

-   Authentication and session handling.
-   Playlist form validation.
-   Rights-register display.
-   Approval actions.
-   Job status updates.
-   Error and empty states.

### Backend

-   API request and response validation.
-   Authentication and authorisation.
-   Database constraints.
-   Job creation and idempotency.
-   Provider timeout and retry handling.
-   Approval state transitions.

### Agent workflows

-   Invalid playlist output is rejected.
-   Missing source evidence is escalated.
-   Restricted licences cannot pass the rules engine.
-   Agent failures do not silently mark jobs complete.
-   Human interrupts resume the correct workflow.
-   Duplicate tasks do not create duplicate assets or uploads.

### Media pipeline

-   Supported input formats.
-   Corrupt and truncated audio.
-   Clipping and silence detection.
-   Correct track ordering.
-   Chapter timestamp accuracy.
-   Final video duration.
-   Audio/video synchronisation.
-   Output codec and resolution validation.

### MVP acceptance criteria

-   A user can create a playlist containing multiple genres.
-   The planner returns a valid structured plan.
-   The system can import or generate assets from all three source
    categories.
-   Every track has provenance and a rights record.
-   Unverified tracks cannot enter an approved render.
-   The system can render a valid MP4.
-   Track chapters are generated.
-   A human can approve or reject the video.
-   Upload metadata can be prepared.
-   No video can be published without explicit authorisation.

## Deployment approach

A practical initial deployment:

  Component    Deployment approach
  ------------ --------------------------------------------------
  Next.js      Vercel or equivalent
  FastAPI      Docker container on a managed container platform
  Worker       Separate Docker worker process
  Redis        Managed Redis or private container
  PostgreSQL   Supabase
  Storage      Supabase Storage or S3-compatible object storage
  Monitoring   Sentry and centralised logs

Keep the API and worker in a region appropriate for the user base and
provider availability. Large media jobs should use persistent worker
infrastructure rather than serverless request execution.

Use separate development, staging, and production environments. Apply
database migrations through a controlled deployment process.

## Development roadmap

The initial delivery target is 10--12 weeks, depending on developer
availability, provider access, and the complexity of music-generation
integration.

  -----------------------------------------------------------------------
  Phase                   Indicative period       Deliverable
  ----------------------- ----------------------- -----------------------
  Foundation              Weeks 1--2              Next.js, FastAPI,
                                                  Supabase,
                                                  authentication,
                                                  dashboard

  Planning agents         Weeks 3--4              LangGraph workflow and
                                                  playlist planner

  Music and rights        Weeks 5--6              Music provider adapter,
                                                  imports, rights
                                                  register, approvals

  Media production        Weeks 7--8              Audio QC, visuals,
                                                  FFmpeg rendering

  YouTube integration     Weeks 9--10             OAuth, metadata,
                                                  private upload

  Testing and release     Weeks 11--12            End-to-end testing,
                                                  security review,
                                                  deployment
  -----------------------------------------------------------------------

### MVP: first 30 days

The first milestone should be a reviewable end-to-end video, not a fully
autonomous platform.

  Period        Focus
  ------------- --------------------------------------------------------
  Days 1--3     Repository, Next.js, FastAPI, and local development
  Days 4--7     Supabase schema, authentication, and playlist creation
  Days 8--11    Playlist planning agent
  Days 12--16   Music import/generation and rights records
  Days 17--20   Rights review and approval workflow
  Days 21--24   Audio processing and video rendering
  Days 25--27   Final review interface and metadata
  Days 28--30   End-to-end test and MVP demonstration

Start with a small test playlist. Scale to a 30--60 minute production
after the complete workflow is reliable.

## Cost considerations

Operating costs depend on generation volume, track duration, provider
pricing, storage, and rendering frequency.

Illustrative early-stage planning allowance (AUD):

  Component                  Monthly estimate
  ------------------------ ------------------
  Frontend hosting                    \$0--30
  Database and storage                \$0--65
  API and worker hosting             \$15--50
  Redis/job queue                     \$0--20
  LLM usage                           \$5--40
  Music generation                   \$15--70
  Visual generation                   \$0--25
  Rendering                           \$5--35
  Monitoring                          \$0--15

These are planning estimates, not live quotations. Licensed music
acquisition, taxes, and higher-volume storage or rendering may add
substantial costs.

Cost controls should include:

-   Generation limits per playlist and track.
-   Preview rendering before final rendering.
-   Caching of reusable LLM results.
-   Temporary-file cleanup.
-   Usage tracking by provider and production job.
-   Maximum retry counts.
-   Budget alerts and manual approval for expensive operations.

## Contribution guidelines

Until the project establishes a formal contribution process:

1.  Create a feature branch for each change.
2.  Keep changes focused and document architectural decisions.
3.  Add or update tests for changed behaviour.
4.  Run linting, type checks, and relevant tests before opening a pull
    request.
5.  Never commit API keys, OAuth tokens, licence documents, or private
    media.
6.  Update database migrations and `.env.example` when configuration
    changes.
7.  Document new external providers and their usage restrictions.

Suggested branch names:

``` text
feature/playlist-builder
feature/rights-register
feature/music-provider-adapter
feature/audio-quality-checks
feature/video-renderer
feature/youtube-upload
fix/job-retry-handling
```

## Disclaimer

AI Music Studio is a software project for music production workflow
management. It does not provide legal advice, guarantee copyright
ownership, guarantee that a track is free from claims, or guarantee
YouTube Partner Program acceptance or monetisation.

Users are responsible for obtaining and retaining appropriate rights for
all music, recordings, artwork, fonts, and other assets they publish.
Provider terms, copyright rules, YouTube policies, API quotas, and
commercial-use permissions can change. Verify the applicable terms
before each production and publication.

------------------------------------------------------------------------

## Project status

**Status:** Foundation complete (Phases 0 and 1); rights register to the README standard in design
**Current milestone:** Phase 2, rights register
**Initial target:** One reviewable 30-minute music video with
track-level provenance and rights records

The project should prioritise reliable rights management, reproducible
media production, and human-controlled publishing before expanding to
multiple channels or fully automated operation.

## API types

The frontend's types are generated from the API. After changing a schema in `services/api/app/schemas`, run:

    pnpm types:generate

and commit `packages/shared-types`. CI fails if they are out of date.

## Frontend patterns

Fetch data with the hooks in `apps/web/src/lib/query/hooks.ts`. Build forms with React Hook Form and a Zod schema in `apps/web/src/features/`. Run the frontend tests with `pnpm test:web`.
