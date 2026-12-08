import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from emergence.config import GameConfig
from emergence.journal import Journal, checksum
from emergence.record import record
from emergence.replay import replay
from emergence.simulation import run_game


class TestReplay(TestCase):
    def setUp(self) -> None:
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "game"
        self.config = GameConfig.from_file(Path("configs/game.default.json"))
        self.report = record(self.config, 42, self.folder)

    def test_recording_preserves_report(self) -> None:
        self.assertEqual(self.report, run_game(self.config, 42))

    def test_offline_replay(self) -> None:
        with patch("emergence.simulation.build_game", side_effect=AssertionError):
            self.assertIn(self.report.result.value, replay(self.folder)[-1])

    def test_visibility(self) -> None:
        public = "\n".join(replay(self.folder))
        spectator = "\n".join(replay(self.folder, spectator=True))
        self.assertNotIn("Private |", public)
        self.assertIn("Private |", spectator)

    def test_playhead(self) -> None:
        first = replay(self.folder, spectator=True, through=1)
        self.assertEqual(len(first), 1)
        self.assertNotIn("GAME OVER", first[0])

    def test_no_overwrite(self) -> None:
        with self.assertRaises(FileExistsError):
            record(self.config, 42, self.folder)

    def test_incomplete(self) -> None:
        other = self.folder / "unfinished"
        Journal(other, self.config, 2)
        with self.assertRaises(ValueError):
            replay(other)

    def test_corruption(self) -> None:
        path = self.folder / "events.jsonl"
        path.write_bytes(path.read_bytes()[:-15])
        with self.assertRaises(ValueError):
            replay(self.folder)

    def test_sequence_checked_independently(self) -> None:
        path = self.folder / "events.jsonl"
        rows = path.read_text(encoding="utf-8").splitlines()
        event = json.loads(rows[0])
        event["seq"] = 9
        rows[0] = json.dumps(event)
        path.write_text("\n".join(rows) + "\n", encoding="utf-8")
        manifest = self.folder / "manifest.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["events_sha256"] = checksum(path)
        manifest.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(ValueError):
            replay(self.folder)

    def test_disabled_reveals(self) -> None:
        other = self.folder / "hidden"
        record(self.config.model_copy(update={"reveal_roles": False}), 42, other)
        for line in replay(other):
            if "Eliminated " in line:
                self.assertNotIn("(", line)
