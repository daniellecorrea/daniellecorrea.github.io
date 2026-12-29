import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import update_metrics as um


class CountDefinitionsTest(unittest.TestCase):
    def test_counts_each_framework_with_one_rule(self):
        cases = {
            "tests/test_a.py": ("def test_a(): pass\nasync def test_b(): pass\ndef helper(): pass", 2),
            "tests/a.test.ts": ("it('a', f)\n  test.skip('b', f)\n// it('c')\nsubmit('d')", 2),
            "src/test/java/A.java": ("  @Test\n  void a() {}\n  @TestMethodOrder\n", 1),
            "e2e/a.feature": ("Cenário: a\n  Scenario Outline: b\n", 2),
            "a.robot": ("*** Test Cases ***\nCaso um\n    Log  a\n*** Keywords ***\nX\n", 1),
        }
        for path, (text, expected) in cases.items():
            with self.subTest(path=path):
                self.assertEqual(um.count_definitions(path, text), expected)

    def test_ignores_generated_android_examples_and_other_files(self):
        self.assertIsNone(um.count_definitions("android/app/src/test/java/A.java", "@Test"))
        self.assertIsNone(um.count_definitions("app/main.py", "def test_a(): pass"))


class RunsTestsTest(unittest.TestCase):
    def test_maven_build_that_skips_tests_does_not_count(self):
        for command in ("mvn clean package -DskipTests", "mvn package -DskipTests=true",
                        "mvn install -Dmaven.test.skip=true", "mvn package \\\n  -DskipTests"):
            with self.subTest(command=command):
                self.assertFalse(um.runs_tests(f"run: {command}"))

    def test_real_test_step_still_counts(self):
        self.assertTrue(um.runs_tests("run: mvn package -DskipTests\nrun: mvn test"))
        self.assertTrue(um.runs_tests("run: mvn install -DskipTests=false"))


class PublishedDataTest(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(um.DATA.read_text(encoding="utf-8"))

    def test_covers_every_project(self):
        self.assertEqual(set(self.data["private"]), {name for name, _, _ in um.PRIVATE})
        self.assertEqual(set(self.data["public"]), set(um.PUBLIC))

    def test_mentoring_is_the_confirmed_count(self):
        self.assertEqual(self.data["mentoring"], {"Muxi": 1, "Dock": 3, "SouJunior": 2})

    def test_channels_add_up_to_sent(self):
        op = self.data["operation"]
        self.assertEqual(sum(op["channels"].values()), op["sent"])

    def test_missing_marker_names_the_file(self):
        with tempfile.TemporaryDirectory() as directory:
            profile = Path(directory) / "README.md"
            profile.write_text("# Perfil\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "README.md: marcador metrics:table"):
                um.outdated(self.data, [(profile, um.PROFILE_BLOCKS)])

    def test_rejects_duplicate_opening_marker_with_one_closing_marker(self):
        text = ("<!-- metrics:mentoring -->\n"
                "<p>Conteúdo que não deve ser apagado.</p>\n"
                "<!-- metrics:mentoring -->\n"
                "<!-- /metrics:mentoring -->\n")
        with self.assertRaisesRegex(ValueError, "marcador metrics:mentoring ausente ou repetido"):
            um.render(text, {"mentoring": um.html_mentoring}, self.data)

    def test_update_writes_nothing_when_a_later_target_has_no_markers(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            data = root / "metrics.json"
            page = root / "index.html"
            profile = root / "README.md"
            originals = {data: "{}\n", page: "<!-- metrics:mentoring -->\n<!-- /metrics:mentoring -->\n",
                         profile: "# Perfil\n"}
            for path, text in originals.items():
                path.write_text(text, encoding="utf-8")
            targets = [(page, {"mentoring": um.html_mentoring}), (profile, um.PROFILE_BLOCKS)]
            with (patch.object(um, "DATA", data), patch.object(um, "collect", return_value=self.data),
                  patch.object(um, "targets", return_value=targets), patch("sys.argv", ["update_metrics.py"]),
                  patch("sys.stderr") as stderr, self.assertRaises(SystemExit) as error):
                um.main()
            self.assertEqual(error.exception.code, 1)
            self.assertIn("README.md: marcador metrics:table", stderr.write.call_args.args[0])
            for path, original in originals.items():
                self.assertEqual(path.read_text(encoding="utf-8"), original)

    def test_every_listed_project_can_be_filtered(self):
        text = (um.ROOT / "index.html").read_text(encoding="utf-8")
        filters = set(re.findall(r'data-filter="([^"]+)"', text)) - {"all"}
        listed = text.split('<div class="other-projects">')[1].split("</ul>")[0]
        items = re.findall(r"<li[^>]*>", listed)
        self.assertTrue(items)
        for item in items:
            categories = re.search(r'data-categories="([^"]+)"', item)
            self.assertTrue(categories and set(categories[1].split()) <= filters, item)

    def test_page_matches_data(self):
        targets = list(um.targets(None))
        self.assertEqual([path.name for path, _ in targets], ["index.html", "metricas.html"])
        self.assertEqual(um.outdated(self.data, targets), {})


if __name__ == "__main__":
    unittest.main()
