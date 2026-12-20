#!/usr/bin/env python3
"""Build a provenance-preserving local RAG corpus for Pterodactyl Panel 2.0."""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import re
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = ROOT / "manifest" / "sources.json"
USER_AGENT = "pterodactyl-2-knowledge-corpus-builder/0.1"
TEXT_SUFFIXES = {
    ".php", ".ts", ".tsx", ".js", ".mjs", ".cjs", ".json", ".md", ".mdx",
    ".css", ".scss", ".yml", ".yaml", ".xml", ".stub", ".txt", ".html",
}
SKIP_FILENAMES = {"package-lock.json", "pnpm-lock.yaml", "yarn.lock"}
MAX_CHUNK_CHARS = 6500


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fetch_bytes(url: str, timeout: int = 45, attempts: int = 3) -> bytes:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/vnd.github+json, text/markdown, text/plain, */*",
        },
    )
    last_error: Exception | None = None
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = exc
            if attempt + 1 < attempts:
                time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Could not download {url}: {last_error}") from last_error


def fetch_text(url: str) -> str:
    return fetch_bytes(url).decode("utf-8-sig", errors="replace")


def fetch_json(url: str) -> dict[str, Any]:
    return json.loads(fetch_text(url))


def parse_v2_doc_links(index_text: str) -> list[str]:
    """Return unique official Markdown links under the v2 docs namespace only."""
    found: list[str] = []
    seen: set[str] = set()
    for match in re.finditer(r"\[[^\]]+\]\((https?://[^)\s]+)\)", index_text):
        raw_url = match.group(1)
        parsed = urllib.parse.urlparse(raw_url)
        if parsed.netloc.lower() != "docs.pterodactyl.io":
            continue
        if not (parsed.path.startswith("/v2/") or parsed.path == "/v2.md"):
            continue
        if not parsed.path.endswith(".md"):
            continue
        url = urllib.parse.urlunparse(
            (parsed.scheme, parsed.netloc, parsed.path, "", "", "")
        )
        if url not in seen:
            seen.add(url)
            found.append(url)
    return found


def is_text_source(path: str) -> bool:
    item = Path(path)
    return item.name not in SKIP_FILENAMES and item.suffix.lower() in TEXT_SUFFIXES


def select_panel_path(path: str) -> bool:
    prefixes = (
        "app/Actions/Extensions/",
        "app/Console/Commands/Extensions/",
        "app/Contracts/Extensions/",
        "app/Events/Extensions/",
        "app/Exceptions/Extensions/",
        "app/Extensions/",
        "app/Http/Controllers/Api/Admin/Extensions/",
        "app/Http/Requests/Api/Admin/Extensions/",
        "app/Services/Extensions/",
        "packages/sdk/",
        "packages/hello-world/",
    )
    exact = {
        "app/Models/Extension.php",
        "app/Models/ExtensionSetting.php",
        "app/Providers/ExtensionServiceProvider.php",
        "config/extensions.php",
    }
    if path in exact:
        return True
    if path.startswith(prefixes):
        return is_text_source(path)
    if path.startswith("database/migrations/") and "extension" in path.lower():
        return is_text_source(path)
    if path.startswith("tests/") and "extension" in path.lower():
        return is_text_source(path)
    return False


def select_example_path(path: str) -> bool:
    allowed = (
        "announcements/", "custom-buttons/", "dark-theme/", "redirect/",
    )
    if path == "README.md":
        return True
    return path.startswith(allowed) and is_text_source(path)


def safe_relative_path(value: str) -> Path:
    parts = [part for part in value.replace("\\", "/").split("/") if part not in ("", ".", "..")]
    return Path(*parts) if parts else Path("document.md")


def github_tree(repository: str, commit: str) -> list[dict[str, Any]]:
    url = f"https://api.github.com/repos/{repository}/git/trees/{commit}?recursive=1"
    result = fetch_json(url)
    if result.get("truncated"):
        raise RuntimeError(f"Git tree for {repository}@{commit} was truncated by GitHub.")
    return [entry for entry in result.get("tree", []) if entry.get("type") == "blob"]


def download_raw_github_file(
    repository: str, commit: str, path: str
) -> tuple[str, bytes]:
    encoded_path = urllib.parse.quote(path, safe="/")
    url = f"https://raw.githubusercontent.com/{repository}/{commit}/{encoded_path}"
    return url, fetch_bytes(url)


def chunk_lines(text: str, max_chars: int = MAX_CHUNK_CHARS) -> list[tuple[int, int, str]]:
    """Split text at line boundaries; return 1-based inclusive line ranges."""
    lines = text.splitlines()
    if not lines:
        return [(1, 1, "")]
    result: list[tuple[int, int, str]] = []
    start = 0
    while start < len(lines):
        end = start
        size = 0
        while end < len(lines):
            line_size = len(lines[end]) + 1
            if end > start and size + line_size > max_chars:
                break
            size += line_size
            end += 1
            if size >= max_chars:
                break
        if end == start:
            end += 1
        segment = "\n".join(lines[start:end])
        result.append((start + 1, end, segment))
        start = end
    return result


def last_heading(text: str) -> str | None:
    headings = re.findall(r"(?m)^#{1,6}\s+(.+?)\s*#*\s*$", text)
    return headings[-1].strip() if headings else None


def source_record(
    *,
    project: str,
    source_type: str,
    source_name: str,
    panel_version: str,
    sdk_version: str,
    path: str,
    url: str,
    upstream_commit: str | None,
    content: str,
    title: str,
    compatibility_note: str | None = None,
) -> list[dict[str, Any]]:
    payload = content.encode("utf-8")
    digest = sha256(payload)
    records: list[dict[str, Any]] = []
    for index, (line_start, line_end, segment) in enumerate(chunk_lines(content)):
        heading = last_heading(segment) or title
        prefix = (
            f"Project: {project}\n"
            f"Panel target: {panel_version}; SDK target: {sdk_version}\n"
            f"Source type: {source_type}\n"
            f"Source file: {path}\n"
            f"Section: {heading}\n"
            f"Upstream: {url}\n\n"
        )
        if compatibility_note:
            prefix += f"Compatibility note: {compatibility_note}\n\n"
        text = prefix + segment
        identity = f"{source_type}\n{url}\n{index}\n{segment}"
        records.append({
            "id": "sha256:" + hashlib.sha256(identity.encode("utf-8")).hexdigest(),
            "text": text,
            "metadata": {
                "project": project,
                "panel_version": panel_version,
                "sdk_version": sdk_version,
                "source_type": source_type,
                "source_name": source_name,
                "source_url": url,
                "upstream_commit": upstream_commit,
                "path": path,
                "heading": heading,
                "chunk_index": index,
                "line_start": line_start,
                "line_end": line_end,
                "sha256": digest,
                "compatibility_note": compatibility_note,
            },
        })
    return records


def write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def write_markdown_document(
    path: Path,
    *,
    title: str,
    source_type: str,
    source_url: str,
    panel_version: str,
    sdk_version: str,
    content: str,
    commit: str | None = None,
    compatibility_note: str | None = None,
    language: str | None = None,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    header = [
        f"# {title}",
        "",
        "- Project: Pterodactyl",
        f"- Target Panel: {panel_version}",
        f"- Target SDK: {sdk_version}",
        f"- Source type: {source_type}",
        f"- Source URL: {source_url}",
    ]
    if commit:
        header.append(f"- Upstream commit: {commit}")
    if compatibility_note:
        header.extend(["", f"> Compatibility note: {compatibility_note}"])
    header.extend(["", "---", ""])
    body = content
    if language:
        fence = chr(96) * 3
        body = f"{fence}{language}\n{content.rstrip()}\n{fence}\n"
    path.write_text("\n".join(header) + body, encoding="utf-8")


def language_for_path(path: str) -> str:
    suffix = Path(path).suffix.lower()
    return {
        ".php": "php", ".ts": "typescript", ".tsx": "tsx",
        ".js": "javascript", ".mjs": "javascript", ".json": "json",
        ".css": "css", ".scss": "scss", ".yml": "yaml",
        ".yaml": "yaml", ".xml": "xml", ".html": "html",
        ".md": "markdown", ".mdx": "mdx", ".sh": "bash",
    }.get(suffix, "text")


def prepare_output(path: Path) -> None:
    marker = path / ".pterodactyl-knowledge-build"
    if path.exists() and any(path.iterdir()) and not marker.exists():
        raise RuntimeError(
            f"Output directory {path} is not empty and has no builder marker. "
            "Choose a new directory to avoid deleting unrelated files."
        )
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)
    (path / ".pterodactyl-knowledge-build").write_text(
        "Generated by scripts/build_corpus.py\n", encoding="utf-8"
    )


def retrieve_docs(
    manifest: dict[str, Any], out: Path, workers: int
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    docs_cfg = manifest["documentation"]
    index_url = docs_cfg["index_url"]
    index_text = fetch_text(index_url)
    index_bytes = index_text.encode("utf-8")
    (out / "raw" / "docs").mkdir(parents=True, exist_ok=True)
    (out / "raw" / "docs" / "llms.txt").write_bytes(index_bytes)
    urls = parse_v2_doc_links(index_text)
    if not urls:
        raise RuntimeError("The official llms.txt index yielded no /v2/ Markdown pages.")

    def task(url: str) -> tuple[str, bytes]:
        return url, fetch_bytes(url)

    downloaded: list[tuple[str, bytes]] = []
    errors: list[str] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(task, url): url for url in urls}
        for future in concurrent.futures.as_completed(futures):
            url = futures[future]
            try:
                downloaded.append(future.result())
            except Exception as exc:
                errors.append(f"{url}: {exc}")

    records: list[dict[str, Any]] = []
    inventory: list[dict[str, Any]] = []
    docs_root = out / "raw" / "docs" / "v2"
    docs_root.mkdir(parents=True, exist_ok=True)
    openwebui_root = out / "openwebui" / "docs"

    for url, raw in sorted(downloaded, key=lambda item: item[0]):
        parsed = urllib.parse.urlparse(url)
        relative = parsed.path.removeprefix("/v2/")
        if parsed.path == "/v2.md":
            relative = "index.md"
        rel_path = safe_relative_path(relative)
        local_path = docs_root / rel_path
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_bytes(raw)
        text = raw.decode("utf-8-sig", errors="replace")
        title_match = re.search(r"(?m)^#\s+(.+?)\s*$", text)
        title = title_match.group(1).strip() if title_match else rel_path.stem.replace("-", " ").title()
        records.extend(source_record(
            project="pterodactyl",
            source_type="official_documentation",
            source_name="official-v2-docs",
            panel_version=manifest["target"]["panel_version"],
            sdk_version=manifest["target"]["sdk_version"],
            path=f"docs/v2/{rel_path.as_posix()}",
            url=url,
            upstream_commit=None,
            content=text,
            title=title,
        ))
        md_path = openwebui_root / rel_path
        write_markdown_document(
            md_path,
            title=title,
            source_type="official_documentation",
            source_url=url,
            panel_version=manifest["target"]["panel_version"],
            sdk_version=manifest["target"]["sdk_version"],
            content=text,
        )
        inventory.append({
            "source_type": "official_documentation",
            "source_url": url,
            "path": f"docs/v2/{rel_path.as_posix()}",
            "sha256": sha256(raw),
            "bytes": len(raw),
            "title": title,
        })
    return records, inventory, errors


def retrieve_code_source(
    repository: str,
    commit: str,
    source_name: str,
    output_root: Path,
    selector,
    manifest: dict[str, Any],
    workers: int,
    compatibility_note: str | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    entries = github_tree(repository, commit)
    selected = [
        entry for entry in entries
        if selector(entry["path"]) and is_text_source(entry["path"])
    ]
    if not selected:
        raise RuntimeError(f"No text files selected from {repository}@{commit}.")

    raw_root = output_root / "raw" / "code" / source_name
    md_root = output_root / "openwebui" / "code" / source_name
    raw_root.mkdir(parents=True, exist_ok=True)
    docs_records: list[dict[str, Any]] = []
    inventory: list[dict[str, Any]] = []
    errors: list[str] = []

    def task(entry: dict[str, Any]) -> tuple[str, str, bytes]:
        url, data = download_raw_github_file(repository, commit, entry["path"])
        return entry["path"], url, data

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(task, entry): entry for entry in selected}
        for future in concurrent.futures.as_completed(futures):
            entry = futures[future]
            try:
                path, url, raw = future.result()
                text = raw.decode("utf-8-sig", errors="replace")
                rel = safe_relative_path(path)
                raw_path = raw_root / rel
                raw_path.parent.mkdir(parents=True, exist_ok=True)
                raw_path.write_bytes(raw)

                source_type = "panel_source" if source_name == "panel" else "official_example"
                language = language_for_path(path)
                notes = compatibility_note
                if source_name == "panel" and path.startswith("packages/sdk/"):
                    source_type = "sdk_source"
                docs_records.extend(source_record(
                    project="pterodactyl",
                    source_type=source_type,
                    source_name=source_name,
                    panel_version=manifest["target"]["panel_version"],
                    sdk_version=manifest["target"]["sdk_version"],
                    path=path,
                    url=url,
                    upstream_commit=commit,
                    content=text,
                    title=path,
                    compatibility_note=notes,
                ))
                md_output = md_root / (rel.as_posix() + ".md")
                write_markdown_document(
                    md_output,
                    title=path,
                    source_type=source_type,
                    source_url=url,
                    panel_version=manifest["target"]["panel_version"],
                    sdk_version=manifest["target"]["sdk_version"],
                    content=text,
                    commit=commit,
                    compatibility_note=notes,
                    language=language,
                )
                inventory.append({
                    "source_type": source_type,
                    "source_name": source_name,
                    "source_url": url,
                    "upstream_commit": commit,
                    "path": path,
                    "sha256": sha256(raw),
                    "bytes": len(raw),
                })
            except Exception as exc:
                errors.append(f"{repository}/{entry['path']}: {exc}")

    return docs_records, inventory, errors


def load_manifest(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema_version") != 1:
        raise RuntimeError("Unsupported sources manifest schema_version.")
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--output", type=Path, default=ROOT / "build")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--skip-docs", action="store_true")
    parser.add_argument("--skip-code", action="store_true")
    args = parser.parse_args()

    if args.workers < 1 or args.workers > 16:
        parser.error("--workers must be between 1 and 16")

    manifest = load_manifest(args.manifest)
    out = args.output.expanduser().resolve()
    prepare_output(out)

    all_errors: list[str] = []
    docs_records: list[dict[str, Any]] = []
    code_records: list[dict[str, Any]] = []
    inventory: list[dict[str, Any]] = []
    started = utc_now()

    if not args.skip_docs:
        print("Downloading official Pterodactyl v2 Markdown pages...")
        records, items, errors = retrieve_docs(manifest, out, args.workers)
        docs_records.extend(records)
        inventory.extend(items)
        all_errors.extend(errors)
        print(f"  docs: {len(items)} pages, {len(records)} chunks, {len(errors)} errors")

    if not args.skip_code:
        print("Downloading Panel v2.0.0 extension and SDK source...")
        panel = next(x for x in manifest["repositories"] if x["id"] == "panel")
        records, items, errors = retrieve_code_source(
            panel["repository"], panel["commit"], "panel", out,
            select_panel_path, manifest, args.workers,
        )
        code_records.extend(records)
        inventory.extend(items)
        all_errors.extend(errors)
        print(f"  panel: {len(items)} files, {len(records)} chunks, {len(errors)} errors")

        print("Downloading official extension examples...")
        examples = next(x for x in manifest["repositories"] if x["id"] == "official-examples")
        warning = (
            "At the pinned upstream commit, example manifests include prerelease "
            "constraints (panel ^2.0.0-dev and SDK ^2.0.0-beta.4). Verify every "
            "manifest and SDK/API use against stable Panel/SDK 2.0.0 before reuse."
        )
        records, items, errors = retrieve_code_source(
            examples["repository"], examples["commit"], "official-examples", out,
            select_example_path, manifest, args.workers, warning,
        )
        code_records.extend(records)
        inventory.extend(items)
        all_errors.extend(errors)
        print(f"  examples: {len(items)} files, {len(records)} chunks, {len(errors)} errors")

    target = manifest["target"]
    docs_jsonl = out / f"pterodactyl-{target['panel_version']}-docs.jsonl"
    code_jsonl = out / f"pterodactyl-{target['panel_version']}-code.jsonl"
    write_jsonl(docs_jsonl, docs_records)
    write_jsonl(code_jsonl, code_records)

    skill = ROOT / "skills" / "PTERODACTYL_EXTENSION_DEVELOPER.md"
    if skill.exists():
        skill_dest = out / "openwebui" / "skills" / skill.name
        skill_dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(skill, skill_dest)

    result_manifest = {
        "schema_version": 1,
        "project": "Pterodactyl 2.0 Extension Knowledge Base",
        "target": target,
        "started_at": started,
        "completed_at": utc_now(),
        "documentation_index": manifest["documentation"]["index_url"],
        "panel_source_commit": next(x["commit"] for x in manifest["repositories"] if x["id"] == "panel"),
        "official_examples_commit": next(x["commit"] for x in manifest["repositories"] if x["id"] == "official-examples"),
        "counts": {
            "documentation_pages": sum(1 for x in inventory if x["source_type"] == "official_documentation"),
            "source_files": sum(1 for x in inventory if x["source_type"] != "official_documentation"),
            "documentation_chunks": len(docs_records),
            "code_chunks": len(code_records),
            "download_errors": len(all_errors),
        },
        "inventory": sorted(inventory, key=lambda x: (x["source_type"], x["path"])),
        "errors": all_errors,
    }
    manifest_path = out / "manifest.json"
    manifest_path.write_text(json.dumps(result_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    readme = out / "openwebui" / "README.txt"
    readme.parent.mkdir(parents=True, exist_ok=True)
    readme.write_text(
        "Pterodactyl 2.0.0 local knowledge corpus\n"
        f"Built: {result_manifest['completed_at']}\n"
        f"Documentation pages: {result_manifest['counts']['documentation_pages']}\n"
        f"Source files: {result_manifest['counts']['source_files']}\n"
        f"Documentation chunks: {len(docs_records)}\n"
        f"Code chunks: {len(code_records)}\n\n"
        "Import the Markdown files in docs/ and code/ into separate Open WebUI Knowledge collections.\n"
        "The JSONL files are for custom RAG/vector importers; do not assume native Knowledge preserves JSONL metadata.\n"
        "Review SOURCES.md in the Git repository for source precedence, compatibility caveats, and licence guidance.\n",
        encoding="utf-8",
    )

    zip_path = out / f"pterodactyl-{target['panel_version']}-knowledge.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for file in sorted((out / "openwebui").rglob("*")):
            if file.is_file():
                archive.write(file, file.relative_to(out))
        archive.write(docs_jsonl, docs_jsonl.name)
        archive.write(code_jsonl, code_jsonl.name)
        archive.write(manifest_path, manifest_path.name)

    print("")
    print(f"Output directory: {out}")
    print(f"Open WebUI Markdown collection: {out / 'openwebui'}")
    print(f"Docs JSONL: {docs_jsonl}")
    print(f"Code JSONL: {code_jsonl}")
    print(f"Bundle: {zip_path}")
    if all_errors:
        print(f"WARNING: {len(all_errors)} files/pages failed. See manifest.json.")
        return 2
    print("Build completed successfully.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        raise SystemExit(130)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
