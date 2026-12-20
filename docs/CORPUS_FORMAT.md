# Corpus format and Open WebUI use

The builder emits two complementary retrieval formats.

## Markdown collection

`build/openwebui/docs/` contains one Markdown file per official v2 page. `build/openwebui/code/` contains source-file documents with the source path and line range in the header. Each file includes provenance metadata and the upstream URL.

Use this collection when importing separate source documents into an Open WebUI Knowledge collection. Keep the docs and code collections separate where practical so retrieval can be filtered by source type.

## JSONL

Two JSON Lines files are produced:

- `pterodactyl-2.0.0-docs.jsonl`
- `pterodactyl-2.0.0-code.jsonl`

Each line is one record:

```json
{
  "id": "sha256:...",
  "text": "The text supplied to the retriever...",
  "metadata": {
    "project": "pterodactyl",
    "panel_version": "2.0.0",
    "sdk_version": "2.0.0",
    "source_type": "official_documentation",
    "source_name": "official-v2-docs",
    "source_url": "https://docs.pterodactyl.io/v2/extensions/building.md",
    "upstream_commit": null,
    "path": "extensions/building.md",
    "heading": "Creating an Extension",
    "chunk_index": 0,
    "line_start": 1,
    "line_end": 80,
    "sha256": "..."
  }
}
```

Fields that do not apply to a record are null. Code records identify the exact upstream repository and immutable commit SHA. Documentation records identify the URL and retrieval timestamp in the build manifest.

## Retrieval guidance

- Use metadata filters to prefer `source_type=official_documentation` for normative how-to questions and `source_type=panel_source` or `sdk_source` for exact implementation questions.
- Use `source_type=official_example` only for examples. The official example repository's prerelease manifest constraints must be visible to the model.
- Keep Panel v1/Blueprint content out of the default collection.
- Do not remove provenance fields when converting JSONL to another vector-store format.
- For generated answers, require source URLs or file paths for SDK and API claims.

## Important distinction

Open WebUI's native Knowledge ingestion and a custom JSONL/vector pipeline are different paths. The Markdown directory is intended for native document ingestion; JSONL is for custom importers or preprocessing pipelines. Do not assume that uploading a JSONL file to native Knowledge will preserve every metadata field.
