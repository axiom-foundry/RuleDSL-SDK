"""Follow-up checks after running examples/mcp_usd/demo.py in a fresh venv."""

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "examples" / "mcp_usd"))
import demo  # noqa: E402


class DemoTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.log = self.folder / "decisions.jsonl"
        directory = Path(sys.prefix) / "ruledsl-usd"
        config = json.loads((directory / "client.json").read_text(encoding="utf-8"))
        server = config["mcpServers"]["ruledsl_usd"]
        self.command = [server["command"], *server["args"]]
        # Use the generated command without writing to a user's actual log.
        self.assertEqual(self.command[-2:], ["--decision-log", str(directory / "decisions.jsonl")])
        self.command[-1] = str(self.log)

    def test_generated_settings(self):
        demo.replay(self.command, self.log)

    def test_changed_record_fails_even_if_action_matches(self):
        records = json.loads(demo.PREVIEW.read_text(encoding="utf-8"))
        records["cent"]["fields"]["amount_minor"] += 1
        edited = self.folder / "records.json"
        edited.write_text(json.dumps(records), encoding="utf-8")
        with mock.patch.object(demo, "PREVIEW", edited):
            with self.assertRaisesRegex(demo.SmokeFailure, "differs from the preview"):
                demo.replay(self.command, self.log)

    def test_wrong_release_stops_before_extraction(self):
        with mock.patch.object(demo.urllib.request, "urlopen") as download:
            download.return_value.__enter__.return_value.read.return_value = b"wrong file"
            with self.assertRaisesRegex(demo.SmokeFailure, "SHA-256 mismatch"):
                demo.engine(self.folder)
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_existing_settings_are_preserved(self):
        path = self.folder / "client.json"
        demo.save_once(path, b"existing")
        with self.assertRaises(demo.SmokeFailure):
            demo.save_once(path, b"different")
        self.assertEqual(path.read_bytes(), b"existing")

    def test_quickstart_commands_match_ci(self):
        guide = (ROOT / "docs/mcp_quickstart.md").read_text(encoding="utf-8")
        workflow = (ROOT / ".github/workflows/mcp-verify.yml").read_text(encoding="utf-8")
        lines = [line.strip() for line in workflow.splitlines()]
        for shell in ("powershell", "bash"):
            block = guide.split("```" + shell + "\n", 1)[1].split("\n```", 1)[0]
            self.assertEqual(len(block.splitlines()), 3)
            for command in block.splitlines():
                self.assertIn(command, lines)


if __name__ == "__main__":
    unittest.main()
