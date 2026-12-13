"""Check the launcher menu without running a search or opening a browser."""
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest


PROJECT = Path(__file__).resolve().parents[1]


class LauncherTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        shutil.copyfile(PROJECT / "run-search.sh", self.root / "run-search.sh")
        (self.root / "scripts").mkdir()
        (self.root / "scripts/run_search.sh").write_text("printf '%s\\n' \"$@\" > selected.txt\n")
        self.selected = self.root / "selected.txt"

    def launch(self, answers, *args):
        command = ["bash", str(self.root / "run-search.sh"), *args]
        return subprocess.run(command, cwd=self.root, input=answers, capture_output=True, text=True, check=True).stdout

    def test_menu_selects_one_file(self):
        files = ["examples/physics.json", "examples/hawaii-corals.json", "search.json", "search.local.json", "local/field project.json"]
        for number, name in enumerate(files, 1):
            with self.subTest(name=name):
                path = "search_config/" + name
                (self.root / path).parent.mkdir(parents=True, exist_ok=True)
                (self.root / path).touch()
                answers = f"{number}\r\n"
                if number == 5:
                    answers += f'"{path}"\r\n'
                self.launch(answers)
                self.assertEqual(self.selected.read_text().splitlines(), ["--config=" + path])

    def test_missing_personal_file_and_exit_do_not_start_a_search(self):
        output = self.launch("4\n0\n")
        self.assertIn("Cannot find search_config/search.local.json", output)
        self.assertFalse(self.selected.exists())

    def test_options_skip_the_menu(self):
        args = ["--config", "search_config/local/field project.json", "--check-config"]
        self.assertNotIn("Enter your choice", self.launch("", *args))
        self.assertEqual(self.selected.read_text().splitlines(), args)


if __name__ == "__main__":
    unittest.main()
