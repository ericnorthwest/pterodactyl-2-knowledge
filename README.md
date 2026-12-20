# Pterodactyl 2.0 Extension Knowledge Base

A reproducible, source-grounded corpus builder for developing, debugging, testing, and auditing **native Pterodactyl Panel 2.0 extensions**.

This repository is an independent knowledge-base project. It is not maintained by or affiliated with the Pterodactyl team.

## Target and source pins

- Panel: **2.0.0**, upstream tag `v2.0.0`, commit `21303c33a5202a54a65ca01fdd13bbae56174805`.
- SDK: **`@pterodactyl/sdk` 2.0.0**, from the Panel's `packages/sdk` directory at that same release commit.
- Official examples: `pterodactyl/extensions`, pinned to commit `2a1232df2f0a374e5f9efe492822d3e2b0999e12`.
- Documentation: the official Pterodactyl 2.0 documentation index at `https://docs.pterodactyl.io/llms.txt`. The builder selects only pages under `/v2/` and records the retrieval time because the online v2 docs can evolve after the Panel 2.0.0 tag.

The pins and compatibility notes are in [manifest/sources.json](manifest/sources.json) and [SOURCES.md](SOURCES.md).

## What the builder produces

The builder downloads sources locally (it does **not** copy upstream source files into this Git repository), then creates:

- `build/raw/` — downloaded official Markdown and selected source files, preserving upstream paths.
- `build/openwebui/` — individual Markdown documents suitable for importing into a Knowledge collection.
- `build/pterodactyl-2.0.0-docs.jsonl` — chunked documentation records with source metadata.
- `build/pterodactyl-2.0.0-code.jsonl` — chunked source-code records with file and line metadata.
- `build/manifest.json` — source pins, download timestamps, hashes, and item counts.
- `build/pterodactyl-2.0.0-knowledge.zip` — a portable bundle containing the Open WebUI Markdown collection, JSONL files, and build manifest.

The generated `build/` directory is ignored by Git. This keeps the repository small and avoids redistributing upstream material without checking each source's licence.

## Build

Requirements: Python 3.11+ and [uv](https://docs.astral.sh/uv/). The builder uses only the Python standard library.

```bash
git clone https://github.com/ericnorthwest/pterodactyl-2-knowledge.git
cd pterodactyl-2-knowledge
uv run python scripts/build_corpus.py
```

Optional flags:

```bash
uv run python scripts/build_corpus.py --output /path/to/output
uv run python scripts/build_corpus.py --skip-code
uv run python scripts/build_corpus.py --skip-docs
uv run python scripts/build_corpus.py --workers 8
```

Run the local tests:

```bash
uv run python -m unittest discover -s tests -v
```

## Important compatibility note

The pinned official examples repository currently contains manifests that declare prerelease constraints such as `^2.0.0-dev` and `^2.0.0-beta.4`. Its implementation code is useful as an official example, but those manifest constraints must **not** be copied blindly into a stable 2.0.0 extension. Check the stable Panel tag, SDK package version, and manifest schema before generating a package. The builder marks these examples as compatibility-review material.

## Model instructions

Use [skills/PTERODACTYL_EXTENSION_DEVELOPER.md](skills/PTERODACTYL_EXTENSION_DEVELOPER.md) as the system/developer instruction for the local model. It defines source precedence, version discipline, implementation workflow, and security rules.

## Safety and verification

Pterodactyl extensions execute inside the Panel process and should be treated as privileged code. Never install generated or third-party extensions directly into production without reviewing the code, validating permissions and migrations, backing up the Panel/database, and testing on a disposable development copy first. Never send `.env`, `APP_KEY`, API keys, node tokens, or database passwords to an AI model.

## Source and licence handling

Upstream documentation and code remain the property of their respective authors and are subject to their own licences and terms. The builder records canonical URLs, commit pins, and SHA-256 hashes. Review the upstream licence before redistributing any generated corpus. The Git repository contains the corpus tooling and original project-specific guidance, not a mirror of the upstream Panel or extension code.

## Status

Initial repository scaffold. The source manifest is pinned and the builder creates a local corpus; the generated corpus itself is not committed.
