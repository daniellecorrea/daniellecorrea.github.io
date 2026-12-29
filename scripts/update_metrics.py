#!/usr/bin/env python3
"""Mede todos os projetos pelo mesmo método, a partir dos objetos Git, e atualiza as tabelas."""

import argparse
import ast
import json
import re
import subprocess
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "metrics.json"
OWNER = "https://github.com/daniellecorrea"

# (repositório, nome exibido, ref)
PRIVATE = [
    ("vitrine-smart", "Vitrine Smart", "origin/deploy/render-wa-bundle"),
    ("vitrine-smart-bridge", "Ponte da Vitrine Smart", "origin/HEAD"),
    ("movij-football-tracker", "MOVIJ Football Tracker", "origin/HEAD"),
    ("avenca-gestaodecontrato", "Avença", "origin/HEAD"),
    ("taskcon", "taskCon", "origin/HEAD"),
    ("aprendizado-continuo", "Aprendizado contínuo", "origin/HEAD"),
]
# Públicos não vazios, sem forks. O site e o README de perfil ficam fora para não medirem a si mesmos.
PUBLIC = [
    "agendaApi", "api-assinaturas", "api-clientes", "apiClientes", "bd_sistemacontas",
    "CypressExercicios", "cypress-test", "faturamentos-api", "pedidos-api", "productsApi",
    "produtosApi", "robot-framework", "usuarios-api", "usuariosApi_ij",
]
FORKS = ["capybara_for_beginners", "cypress-basico-v2", "cypress-do-zero-a-nuvem"]
PORTFOLIO_REPOS = 2
# Informado pela autora; sem nomes.
MENTORING = {"Muxi": 1, "Dock": 3, "SouJunior": 2}
CHANNELS = {"telegram": "Telegram", "whatsapp": "WhatsApp", "instagram": "Instagram",
            "facebook": "Facebook", "pinterest": "Pinterest"}

# dependências e ferramentas de terceiros versionadas junto do código
SKIP = re.compile(r"(^|/)(node_modules|vendor|target|build|dist|\.metadata|apache-tomcat-[^/]+)/")
GHERKIN = re.compile(r"^\s*(Scenario|Scenario Outline|Cenário|Cenario|Esquema do Cenário)\s*:", re.M)
JS_TEST = re.compile(r"^[ \t]*(?:test|it)(?:\.(?:only|skip|concurrent))?[ \t]*\(", re.M)
JAVA_TEST = re.compile(r"^\s*@(?:Test|ParameterizedTest)\b", re.M)
RUNS_TESTS = re.compile(
    r"\bpytest\b|\bnpm (?:run )?test\b|\bvitest\b|\bnode --test\b|cypress-io/github-action|"
    r"\bcypress run\b|\bplaywright test\b|\bmvnw?\b[^\n]*\b(?:test|package|verify|install)\b")


SKIPS_TESTS = re.compile(r"-D(?:skipTests|maven\.test\.skip)(?!=false)\b")


def runs_tests(workflow):
    commands = re.sub(r"\\\r?\n", " ", workflow).splitlines()
    return any(RUNS_TESTS.search(line) and not SKIPS_TESTS.search(line) for line in commands)


def robot_cases(text):
    inside, total = False, 0
    for line in text.splitlines():
        if line.startswith("***"):
            inside = bool(re.match(r"\*+\s*(Test Cases|Casos de Teste)", line, re.I))
        elif inside and line.strip() and not line[0].isspace() and not line.startswith("#"):
            total += 1
    return total


def count_definitions(path, text):
    """Retorna o total de definições de teste, ou None se o arquivo não é de teste."""
    name = path.rsplit("/", 1)[-1]
    if re.fullmatch(r"test_.*\.py|.*_test\.py", name):
        return sum(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                   and node.name.startswith("test_") for node in ast.walk(ast.parse(text)))
    if re.search(r"\.(test|spec|cy)\.[cm]?[jt]sx?$", name):
        return len(JS_TEST.findall(text))
    # android/ guarda os exemplos gerados pelo Capacitor
    if path.endswith(".java") and "src/test/" in path and not path.startswith("android/"):
        return len(JAVA_TEST.findall(text))
    if path.endswith(".feature"):
        return len(GHERKIN.findall(text))
    if path.endswith(".robot"):
        return robot_cases(text)
    return None


class Revision:
    def __init__(self, path, ref):
        self.path = path
        if self.git("rev-parse", "--is-shallow-repository").strip() != "false":
            raise ValueError(f"{path.name}: o clone precisa ter o histórico completo")
        self.sha = self.git("rev-parse", "--verify", f"{ref}^{{commit}}").strip()
        self.files = [p for p in self.git("ls-tree", "-r", "-z", "--name-only", self.sha).split("\0")
                      if p and not SKIP.search(p)]

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.path), *args], check=True,
                              capture_output=True).stdout.decode("utf-8", errors="replace")

    def read(self, path):
        return self.git("show", f"{self.sha}:{path}")


def measure(revision):
    tests = files = 0
    for path in revision.files:
        if re.search(r"\.(py|[cm]?[jt]sx?|java|feature|robot)$", path):
            found = count_definitions(path, revision.read(path))
            if found:
                tests += found
                files += 1
    markdown = [p for p in revision.files
                if p.lower().endswith(".md") and not p.startswith("monitoring/")]
    workflows = [p for p in revision.files if re.fullmatch(r"\.github/workflows/[^/]+\.ya?ml", p)]
    return {
        "sha": revision.sha[:7],
        "tests": tests,
        "test_files": files,
        "markdown": len(markdown),
        "markdown_docs": sum(p.startswith("docs/") for p in markdown),
        "workflows": len(workflows),
        "test_workflows": sum(runs_tests(revision.read(p)) for p in workflows),
        "commits": int(revision.git("rev-list", "--count", revision.sha)),
    }


def operation(revision):
    """Agrega os registros dos snapshots diários da Vitrine Smart."""
    days, items, channels, status = [], set(), Counter(), Counter()
    without_id = 0
    for path in revision.files:
        if not re.fullmatch(r"monitoring/data/[^/]+\.json", path):
            continue
        snapshot = json.loads(revision.read(path))
        days.append(date.fromisoformat(snapshot["date"]))
        for post in snapshot["posts"]:
            status[post["status"]] += 1
            if post["status"] == "sent":
                channels[post["channel"]] += 1
                if post["item_id"]:
                    items.add(post["item_id"])
                else:
                    without_id += 1
    return {
        "snapshots": len(days), "first": min(days).isoformat(), "last": max(days).isoformat(),
        "sent": status["sent"], "failed": status["failed"], "channels": dict(channels.most_common()),
        "items": len(items), "without_id": without_id,
    }


def collect(repos):
    def revision(name, ref="origin/HEAD"):
        return Revision(repos / name, ref)

    vitrine = revision(PRIVATE[0][0], PRIVATE[0][2])
    return {
        "measured": date.today().isoformat(),
        "private": {name: measure(revision(name, ref)) for name, _, ref in PRIVATE},
        "public": {name: measure(revision(name)) for name in PUBLIC},
        "forks": {name: measure(revision(name)) for name in FORKS},
        "operation": operation(vitrine),
        "swagger_classes": sum(
            bool(re.search(r"(?i)(swagger|openapi)[a-z]*\.java$", p))
            for name in PUBLIC for p in revision(name).files),
        "mentoring": MENTORING,
        "portfolio_repos": PORTFOLIO_REPOS,
    }


def number(value):
    return f"{value:,}".replace(",", ".")


def br_date(value):
    return date.fromisoformat(value).strftime("%d/%m/%Y")


def total(rows, key):
    return sum(row[key] for row in rows.values())


def cells(row):
    return [f"{row['tests']} ({row['test_files']})", f"{row['markdown']} ({row['markdown_docs']})",
            f"{row['workflows']} ({row['test_workflows']})", number(row["commits"])]


COLUMNS = ["Testes definidos (arquivos)", "Markdown (em docs/)", "Workflows (com teste)", "Commits"]
COLUMN_METRICS = ("tests", "markdown", "workflows", "commits")


def total_row(rows):
    return cells({key: total(rows, key) for key in
                  ("tests", "test_files", "markdown", "markdown_docs", "workflows",
                   "test_workflows", "commits")})


def html_project_table(data):
    def row(label, values, highlights=()):
        data_cells = []
        for i, (column, value) in enumerate(zip(COLUMNS, values)):
            attrs = ' class="metric-max"' if i in highlights else ''
            data_cells.append(f'<td{attrs} data-label="{column}">{value}</td>')
        return f'<tr><th scope="row">{label}</th>{"".join(data_cells)}</tr>'

    head = "".join(f'<th scope="col">{c}</th>' for c in COLUMNS)
    lines = [
        '<table class="metrics-table">',
        f"<caption>Mesmo método de medição · {br_date(data['measured'])}</caption>",
        f'<thead><tr><th scope="col">Projeto / revisão pública</th>{head}</tr></thead>',
    ]
    groups = [
        ("Código privado", "private", [(name, "Código privado") for name in data["private"]]),
        ("Repositórios públicos", "public",
         [(name, f'<a href="{OWNER}/{name}/tree/{record["sha"]}">{name}</a>')
          for name, record in data["public"].items()]),
    ]
    for title, key, entries in groups:
        lines.append(f'<tbody data-scope="{key}">')
        lines.append(f'<tr class="group"><th scope="colgroup" colspan="5">{title}</th></tr>')
        records = data[key]
        maxima = [max((record[metric] for record in records.values()), default=0)
                  for metric in COLUMN_METRICS]
        for name, label in entries:
            record = records[name]
            highlights = {i for i, (metric, maximum) in enumerate(zip(COLUMN_METRICS, maxima))
                          if maximum > 0 and record[metric] == maximum}
            lines.append(row(label, cells(record), highlights))
        lines.append(row(f"Subtotal: {title.lower()}", total_row(records)))
        lines.append("</tbody>")
    lines.append("</table>")
    return "\n".join(lines)


def combined(data, key):
    return sum(total(data[scope], key) for scope in ("private", "public"))


def scope_split(data, key, detail):
    private, public = (number(total(data[scope], key)) for scope in ("private", "public"))
    return f"{private} privados · {public} públicos · {detail}"


def html_kpis(data):
    op = data["operation"]
    attempts = op["sent"] + op["failed"]
    rate = f"{100 * op['sent'] / attempts:.2f}".replace(".", ",") + "%" if attempts else "—"
    orgs = " · ".join(f"{count} {org}" for org, count in
                      sorted(data["mentoring"].items(), key=lambda item: -item[1]))
    items = [
        ("Testes definidos", combined(data, "tests"),
         scope_split(data, "tests", f"{combined(data, 'test_files')} arquivos")),
        ("Documentação Markdown", combined(data, "markdown"),
         scope_split(data, "markdown", f"{combined(data, 'markdown_docs')} em <code>docs/</code>")),
        ("Commits auditados", combined(data, "commits"),
         scope_split(data, "commits", f"{len(data['private']) + len(data['public'])} repositórios")),
        ("Operação Vitrine Smart", op["sent"],
         f"Envios · {rate} de sucesso · {op['snapshots']} dias de histórico (snapshots)"),
        ("Mentoria", sum(data["mentoring"].values()), f"Pessoas · {orgs}"),
    ]
    body = "\n".join(f"<div><dt>{t}</dt><dd><strong>{number(v)}</strong><span>{d}</span></dd></div>"
                     for t, v, d in items)
    return f'<dl class="metrics-kpis">\n{body}\n</dl>'


def html_teaser(data):
    items = [("testes definidos", combined(data, "tests")),
             ("arquivos Markdown", combined(data, "markdown")),
             ("commits auditados", combined(data, "commits"))]
    body = "\n".join(f"<div><dt>{label}</dt><dd>{number(value)}</dd></div>" for label, value in items)
    return f'<dl class="teaser-totals">\n{body}\n</dl>'


def html_table(data):
    public, private = data["public"], data["private"]
    rows = [
        ("Arquivos de teste", "test_files"),
        ("Arquivos Markdown em docs/", "markdown_docs"),
        ("Workflows com teste configurado", "test_workflows"),
    ]
    lines = [
        '<table class="inventory-table">',
        '<caption>Detalhamento das contagens</caption>',
        '<thead><tr><th scope="col">Indicador</th><th scope="col">Público</th>'
        '<th scope="col">Privado</th><th scope="col">Total</th></tr></thead>',
        '<tbody>',
    ]
    for label, key in rows:
        a, b = total(public, key), total(private, key)
        lines.append(f'<tr><th scope="row">{label}</th><td>{number(a)}</td>'
                     f'<td>{number(b)}</td><td>{number(a + b)}</td></tr>')
    lines += ['</tbody>', '</table>']
    if public:
        lines += ['<details class="spotlight-details metrics-sources">',
                  '<summary>Commits de referência dos repositórios públicos</summary>',
                  '<ul>']
        lines += [f'<li><a href="{OWNER}/{name}/tree/{row["sha"]}">{name}</a></li>'
                  for name, row in public.items()]
        lines += ['</ul>', '</details>']
    return "\n".join(lines)


def html_summary(data):
    public, private = data["public"], data["private"]
    items = [
        ("Repositórios", len(public) + PORTFOLIO_REPOS, len(private)),
        ("Testes definidos", total(public, "tests"), total(private, "tests")),
        ("Arquivos Markdown", total(public, "markdown"), total(private, "markdown")),
        ("Workflows de CI/CD", total(public, "workflows"), total(private, "workflows")),
        ("Commits", total(public, "commits"), total(private, "commits")),
    ]
    measured = data["measured"]
    lines = [
        '<p class="metrics-date">Medição dos repositórios · '
        f'<time datetime="{measured}">{br_date(measured)}</time></p>',
        '<dl class="inventory-metrics">',
    ]
    for i, (label, a, b) in enumerate(items):
        classes = ["metric"]
        if i < 2:
            classes.append("metric-lead")
        if i == 1:
            classes.append("metric-tests")
        lines += [
            f'<div class="{" ".join(classes)}"><dt>{label}</dt>',
            f'<dd><strong class="metric-total">{number(a + b)}</strong>',
            f'<span class="metric-bar" aria-hidden="true"><span style="flex-grow: {a}"></span>'
            f'<span style="flex-grow: {b}"></span></span>',
            f'<span class="metric-split"><span>Público <b>{number(a)}</b></span>'
            f'<span>Privado <b>{number(b)}</b></span></span></dd></div>',
        ]
    people = number(sum(data["mentoring"].values()))
    lines += [
        '<div class="metric metric-mentoring"><dt>Pessoas mentoradas</dt>',
        f'<dd><strong class="metric-total">{people}</strong>'
        '<span class="metric-standalone">Fora do recorte de código</span></dd></div>',
        '</dl>',
    ]
    return "\n".join(lines)


def channel_text(op):
    return ", ".join(f"{CHANNELS[c]} ({number(n)})" for c, n in op["channels"].items())


def operation_text(data):
    op = data["operation"]
    share = f"{100 * op['failed'] / (op['sent'] + op['failed']):.2f}".replace(".", ",")
    return (f"{number(op['sent'])} envios e {number(op['failed'])} falhas registrados "
            f"({share}% de falha) em {op['snapshots']} dias de histórico (snapshots diários), de {br_date(op['first'])} "
            f"a {br_date(op['last'])}. Canais: {channel_text(op)}. "
            f"{number(op['items'])} produtos distintos identificados; "
            f"{number(op['without_id'])} envios sem identificador.")


def html_operation(data):
    return f"<p>{operation_text(data)}</p>"


def html_swagger(data):
    count = number(data["swagger_classes"])
    return f"<p><strong>{count}</strong> classes Java de configuração Swagger em código público, não documentos OpenAPI.</p>"


def mentoring_text(data):
    groups = data["mentoring"]
    return (f"{sum(groups.values())} pessoas mentoradas: " +
            ", ".join(f"{n} na {org}" for org, n in groups.items()) + ".")


def html_mentoring(data):
    return f"<p><strong>{mentoring_text(data)}</strong></p>"


def html_forks(data):
    rows = "\n".join(
        f'<tr><th scope="row"><a href="{OWNER}/{name}/tree/{row["sha"]}">{name}</a></th>'
        f'<td>{row["tests"]}</td><td>{row["markdown"]}</td></tr>'
        for name, row in data["forks"].items())
    return ('<table class="inventory-table">\n<caption>Forks de estudo (não somados)</caption>\n'
            '<thead><tr><th scope="col">Repositório</th><th scope="col">Testes</th>'
            f'<th scope="col">Markdown</th></tr></thead>\n<tbody>\n{rows}\n</tbody>\n</table>')


def markdown_table(data):
    lines = ["| Projeto / commit | " + " | ".join(COLUMNS).replace("docs/", "`docs/`") + " |",
             "| --- | ---: | ---: | ---: | ---: |"]
    for name, title, _ in PRIVATE:
        row = data["private"][name]
        lines.append(f"| {title} · `{row['sha']}` | " + " | ".join(cells(row)) + " |")
    for name in PUBLIC:
        row = data["public"][name]
        lines.append(f"| [{name}]({OWNER}/{name}/tree/{row['sha']}) | " + " | ".join(cells(row)) + " |")
    return "\n".join(lines)


HOME_BLOCKS = {"mentoring": html_mentoring, "teaser": html_teaser}
METRICS_BLOCKS = {"summary": html_kpis, "table": html_project_table, "operation": html_operation,
                  "forks": html_forks, "overview": html_summary, "breakdown": html_table,
                  "swagger": html_swagger}
PROFILE_BLOCKS = {"table": markdown_table, "operation": operation_text, "mentoring": mentoring_text}


def render(text, blocks, data):
    for name, build in blocks.items():
        opening = f"<!-- metrics:{name} -->"
        closing = f"<!-- /metrics:{name} -->"
        if text.count(opening) != 1 or text.count(closing) != 1:
            raise ValueError(f"marcador metrics:{name} ausente ou repetido")
        pattern = re.compile(rf"({re.escape(opening)}\n)(?:.*?\n)??([ \t]*{re.escape(closing)})", re.S)
        text, found = pattern.subn(lambda m: m[1] + build(data) + "\n" + m[2], text)
        if found != 1:
            raise ValueError(f"marcador metrics:{name} ausente ou repetido")
    return text


def targets(profile):
    yield ROOT / "index.html", HOME_BLOCKS
    yield ROOT / "metricas.html", METRICS_BLOCKS
    if profile:
        yield profile / "README.md", PROFILE_BLOCKS


def outdated(data, files):
    """Renderiza todos os arquivos antes de qualquer escrita; devolve os que mudam."""
    changed = {}
    for path, blocks in files:
        text = path.read_text(encoding="utf-8")
        try:
            updated = render(text, blocks, data)
        except ValueError as error:
            raise ValueError(f"{path}: {error}") from error
        if updated != text:
            changed[path] = updated
    return changed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repos", type=Path, default=ROOT.parent,
                        help="diretório com os clones, um por nome de repositório")
    parser.add_argument("--profile", type=Path, help="clone do README de perfil a sincronizar")
    parser.add_argument("--check", action="store_true",
                        help="confere se as tabelas batem com data/metrics.json, sem acessar os clones")
    args = parser.parse_args()
    data = json.loads(DATA.read_text(encoding="utf-8")) if args.check else collect(args.repos)
    try:
        changed = outdated(data, targets(args.profile))
    except ValueError as error:
        parser.exit(1, f"{error}. Nenhum arquivo foi alterado.\n")
    if args.check:
        if changed:
            parser.exit(1, f"Métricas divergentes em: {', '.join(map(str, changed))}\n")
        print("Métricas conferidas.")
        return
    DATA.parent.mkdir(exist_ok=True)
    DATA.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for path, text in changed.items():
        path.write_text(text, encoding="utf-8")
    print("Métricas atualizadas.")


if __name__ == "__main__":
    main()
