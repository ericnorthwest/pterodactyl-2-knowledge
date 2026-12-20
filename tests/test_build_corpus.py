from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "build_corpus.py"
SPEC = importlib.util.spec_from_file_location("build_corpus", SCRIPT)
assert SPEC and SPEC.loader
build_corpus = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(build_corpus)


class DocumentationIndexTests(unittest.TestCase):
    def test_only_v2_markdown_pages_are_selected(self) -> None:
        index = """
        - [Extensions](https://docs.pterodactyl.io/v2/extensions.md)
        - [API](https://docs.pterodactyl.io/v2/api/admin-api/adminListExtensions.md)
        - [Old guide](https://docs.pterodactyl.io/v1/extensions.md)
        - [External](https://example.com/v2/anything.md)
        - [Duplicate](https://docs.pterodactyl.io/v2/extensions.md)
        """
        self.assertEqual(
            build_corpus.parse_v2_doc_links(index),
            [
                "https://docs.pterodactyl.io/v2/extensions.md",
                "https://docs.pterodactyl.io/v2/api/admin-api/adminListExtensions.md",
            ],
        )

    def test_v2_root_markdown_page_is_kept(self) -> None:
        index = "[Overview](https://docs.pterodactyl.io/v2.md)"
        self.assertEqual(
            build_corpus.parse_v2_doc_links(index),
            ["https://docs.pterodactyl.io/v2.md"],
        )


class SourceSelectionTests(unittest.TestCase):
    def test_panel_sdk_and_extension_runtime_are_selected(self) -> None:
        self.assertTrue(build_corpus.select_panel_path("packages/sdk/types/index.d.ts"))
        self.assertTrue(build_corpus.select_panel_path("app/Services/Extensions/ExtensionManifest.php"))
        self.assertTrue(build_corpus.select_panel_path("app/Models/Extension.php"))
        self.assertFalse(build_corpus.select_panel_path("app/Models/Server.php"))
        self.assertFalse(build_corpus.select_panel_path("packages/sdk/package-lock.json"))

    def test_only_official_example_directories_are_selected(self) -> None:
        self.assertTrue(build_corpus.select_example_path("announcements/extension.json"))
        self.assertTrue(build_corpus.select_example_path("custom-buttons/src/client/index.tsx"))
        self.assertFalse(build_corpus.select_example_path("unrelated-extension/extension.json"))


class ChunkingTests(unittest.TestCase):
    def test_chunks_cover_all_lines_without_gaps(self) -> None:
        source = "\n".join(f"line {number}" for number in range(1, 100))
        chunks = build_corpus.chunk_lines(source, max_chars=90)
        reconstructed = "\n".join(chunk[2] for chunk in chunks)
        self.assertEqual(reconstructed, source)
        self.assertEqual(chunks[0][0], 1)
        self.assertEqual(chunks[-1][1], 99)
        for previous, current in zip(chunks, chunks[1:]):
            self.assertEqual(previous[1] + 1, current[0])

    def test_long_lines_are_not_dropped(self) -> None:
        source = "x" * 8000 + "\nend"
        chunks = build_corpus.chunk_lines(source, max_chars=6500)
        self.assertEqual("\n".join(item[2] for item in chunks), source)
        self.assertEqual(chunks[0][0], 1)
        self.assertEqual(chunks[-1][1], 2)


if __name__ == "__main__":
    unittest.main()
