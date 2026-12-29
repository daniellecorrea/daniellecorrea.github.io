import json
import re
import tempfile
import unittest
from pathlib import Path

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

    def test_every_listed_project_can_be_filtered(self):
        text = (um.ROOT / "index.html").read_text(encoding="utf-8")
        filters = set(re.findall(r'data-filter="([^"]+)"', text)) - {"all"}
        listed = text.split('<div class="other-projects">')[1].split("</ul>")[0]
        items = re.findall(r"<li[^>]*>", listed)
        self.assertTrue(items)
        for item in items:
            categories = re.search(r'data-categories="([^"]+)"', item)
            self.assertTrue(categories and set(categories[1].split()) <= filters, item)

    def test_page_states_the_counting_criterion_up_front(self):
        text = (um.ROOT / "index.html").read_text(encoding="utf-8")
        visible = text.split('id="metricas"')[1].split("<details")[0]
        self.assertIn("Critério de contagem de testes:", visible)
        self.assertIn("contagem estática", visible)

    def test_page_matches_data(self):
        text = (um.ROOT / "index.html").read_text(encoding="utf-8")
        self.assertEqual(um.render(text, um.SITE_BLOCKS, self.data), text)

    def test_summary_shows_totals_and_visibility(self):
        data = {
            "measured": "2026-12-28",
            "public": {"alpha": {"tests": 5, "markdown": 3, "workflows": 2, "commits": 35}},
            "private": {"beta": {"tests": 18, "markdown": 14, "workflows": 3, "commits": 51}},
            "mentoring": {"example": 4},
        }
        summary = um.html_summary(data)
        for label, public, private, combined in [
            ("Repositórios", 3, 1, 4),
            ("Testes definidos", 5, 18, 23),
            ("Arquivos Markdown", 3, 14, 17),
            ("Workflows de CI/CD", 2, 3, 5),
            ("Commits", 35, 51, 86),
        ]:
            with self.subTest(label=label):
                card = summary.split(f"<dt>{label}</dt>", 1)[1].split("</dd>", 1)[0]
                self.assertIn(f'class="metric-total">{combined}</strong>', card)
                self.assertIn(f"flex-grow: {public}", card)
                self.assertIn(f"flex-grow: {private}", card)
                self.assertIn(f"Público <b>{public}</b>", card)
                self.assertIn(f"Privado <b>{private}</b>", card)
        self.assertIn('<dt>Pessoas mentoradas</dt>\n<dd><strong class="metric-total">4</strong>', summary)
        self.assertNotIn("example", summary)

    def test_breakdown_only_identifies_public_repositories(self):
        table = um.html_table(self.data)
        a, b = (sum(row["test_files"] for row in self.data[visibility].values())
                for visibility in ("public", "private"))
        self.assertIn(f"<td>{um.number(a)}</td><td>{um.number(b)}</td><td>{um.number(a + b)}</td>", table)
        for name, row in self.data["public"].items():
            self.assertIn(f"/{name}/tree/{row['sha']}", table)
        for name, title, ref in um.PRIVATE:
            self.assertNotIn(title, table)
            self.assertNotIn(ref, um.html_operation(self.data))
            self.assertNotIn(self.data["private"][name]["sha"], table)

    def test_empty_project_groups_keep_zero_counts(self):
        data = {**self.data, "public": {}, "private": {}, "mentoring": {}}
        self.assertIn("Privado <b>0</b>", um.html_summary(data))
        self.assertIn("<td>0</td><td>0</td><td>0</td>", um.html_table(data))
        self.assertNotIn('class="spotlight-details metrics-sources"', um.html_table(data))

    def test_missing_generated_section_raises(self):
        with self.assertRaisesRegex(ValueError, "marcador metrics:summary ausente"):
            um.render("<main></main>", {"summary": um.html_summary}, self.data)


if __name__ == "__main__":
    unittest.main()
