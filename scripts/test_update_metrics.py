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

    def test_summary_shows_totals_and_visibility(self):
        data = {
            "measured": "2026-12-28",
            "public": {"alpha": {"tests": 5, "markdown": 3, "workflows": 2, "commits": 35,
                                 "test_files": 2, "markdown_docs": 1, "test_workflows": 1}},
            "private": {"beta": {"tests": 18, "markdown": 14, "workflows": 3, "commits": 51,
                                 "test_files": 6, "markdown_docs": 9, "test_workflows": 2}},
            "mentoring": {"example": 4},
        }
        summary = um.html_summary(data)
        for label, public, private, combined in [
            ("Repositórios", 3, 1, 4),
            ("Testes automatizados", 5, 18, 23),
            ("Documentação técnica", 3, 14, 17),
            ("Pipelines de CI/CD", 2, 3, 5),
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
        self.assertIn('<time datetime="2026-12-28">28/12/2026</time>', summary)
        for label, detail in [
            ("Testes automatizados", "8 arquivos de teste"),
            ("Documentação técnica", "Arquivos Markdown · 10 em <code>docs/</code>"),
            ("Pipelines de CI/CD", "3 com testes configurados"),
        ]:
            with self.subTest(label=label):
                card = summary.split(f"<dt>{label}</dt>", 1)[1].split("</dd>", 1)[0]
                self.assertIn(f'<span class="metric-note">{detail}</span>', card)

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
        summary = um.html_summary(data)
        self.assertIn("Privado <b>0</b>", summary)
        self.assertIn("0 arquivos de teste", summary)
        self.assertIn("<td>0</td><td>0</td><td>0</td>", um.html_table(data))
        self.assertNotIn('class="spotlight-details metrics-sources"', um.html_table(data))

    def test_project_table_keeps_private_rows_anonymous(self):
        table = um.html_project_table(self.data)
        self.assertEqual(table.count('<th scope="row">Código privado</th>'), len(self.data["private"]))
        self.assertNotIn("Projeto privado", table)
        for name, title, _ in um.PRIVATE:
            self.assertNotIn(title, table)
            self.assertNotIn(self.data["private"][name]["sha"], table)

    def test_operation_explains_period_and_denominator(self):
        text = um.html_operation(self.data)
        op = self.data["operation"]
        self.assertIn(f"De {um.br_date(op['first'])} a {um.br_date(op['last'])}", text)
        self.assertIn(f"{um.number(op['sent'])} envios bem-sucedidos", text)
        self.assertIn("% das tentativas", text)
        self.assertIn(um.channel_text(op), text)

    def test_operation_without_attempts(self):
        op = {**self.data["operation"], "sent": 0, "failed": 0, "channels": {}}
        text = um.html_operation({**self.data, "operation": op})
        self.assertIn("nenhuma tentativa de envio", text)
        self.assertIn("Envios por canal: nenhum envio.", text)

    def test_project_table_highlights_positive_group_maxima_without_subtotals(self):
        def record(tests, test_files, markdown, sha):
            return dict(tests=tests, test_files=test_files, markdown=markdown, markdown_docs=0,
                        workflows=0, test_workflows=0, commits=0, sha=sha)

        data = {**self.data,
                "private": {"one": record(9, 1, 3, "abc"), "two": record(2, 8, 3, "def")},
                "public": {"three": record(4, 1, 0, "123")}}
        table = um.html_project_table(data)
        self.assertEqual(re.findall(r'<td class="metric-max"[^>]*>([^<]+)', table),
                         ["9 (1)", "3 (0)", "3 (0)", "4 (1)"])

    def test_project_table_no_highlights_when_groups_are_empty(self):
        data = {**self.data, "private": {}, "public": {}}
        self.assertNotIn("metric-max", um.html_project_table(data))
    def test_missing_generated_section_raises(self):
        with self.assertRaisesRegex(ValueError, "marcador metrics:summary ausente"):
            um.render("<main></main>", {"summary": um.html_summary}, self.data)


if __name__ == "__main__":
    unittest.main()
