# Source policy

This corpus targets **Pterodactyl Panel 2.0.0** and the **stable `@pterodactyl/sdk` 2.0.0** package. It separates normative documentation, version-pinned implementation, and examples.

## Source precedence

1. **Pinned Panel v2.0.0 source** — exact behavior, PHP classes, manifest validation, SDK types/exports, command implementations, and shipped scaffolds.
2. **Official Pterodactyl 2.0 documentation** — intended public contract and usage guidance. The live v2 docs can evolve; every build stores retrieval timestamps and hashes.
3. **Official extension examples** — implementation patterns only. They are not the authority for compatibility when their manifests declare prerelease constraints.
4. **Community extensions and guides** — optional future sources, always marked as community/unverified and never allowed to override official sources.

## Canonical sources

| Source | Revision | Intended use |
|---|---|---|
| [Official v2 LLM index](https://docs.pterodactyl.io/llms.txt) | Retrieved at build time | Enumerates the official v2 Markdown pages and API reference. |
| [Full v2 guide bundle](https://docs.pterodactyl.io/v2/llms-full.txt) | Rolling v2 docs | Useful overview bundle, but it explicitly leaves out the API reference. |
| [Panel repository](https://github.com/pterodactyl/panel/tree/v2.0.0) | `v2.0.0` / `21303c33a5202a54a65ca01fdd13bbae56174805` | Stable implementation and SDK source. |
| [Official extensions](https://github.com/pterodactyl/extensions/tree/main) | `2a1232df2f0a374e5f9efe492822d3e2b0999e12` | Maintained extension examples. |
| [SDK README at v2.0.0](https://github.com/pterodactyl/panel/blob/v2.0.0/packages/sdk/README.md) | Panel tag `v2.0.0` | SDK overview and quick start. |
| [SDK manifest schema at v2.0.0](https://github.com/pterodactyl/panel/blob/v2.0.0/packages/sdk/manifest.schema.json) | Panel tag `v2.0.0` | Valid manifest shape. |

## Important example compatibility warning

The official examples repository was inspected at the pinned commit. Its `announcements`, `custom-buttons`, and `dark-theme` manifests declare constraints including:

- `panel: ^2.0.0-dev`
- `sdk: ^2.0.0-beta.4`

Those declarations predate the stable Panel and SDK 2.0.0 constraints. Do **not** copy them into a new stable extension unchanged. Before reuse, verify the release manifest schema, compatibility resolver, package versions, and all referenced SDK exports against the pinned stable Panel source. The build tool writes this warning into example-source metadata so retrieval results retain the caveat.

## Why the old documentation repository is not a v2 authority

The public `pterodactyl/documentation` repository has a legacy default branch. The current official 2.0 documentation and its LLM index are hosted at [docs.pterodactyl.io](https://docs.pterodactyl.io/). The builder therefore selects v2 pages from the live official LLM index rather than blending old 1.x pages into the stable 2.0 corpus.

## Licensing and redistribution

The corpus builder downloads source material locally and records provenance. It does not commit mirrored upstream files into this repository. Review the licence and terms for every upstream source before redistributing generated raw or processed content. Never remove upstream copyright notices.
