"""Publica somente agregados verificáveis; nunca executa código dos projetos."""

import argparse
import ast
from collections import Counter
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import re
import subprocess


ROOT = Path(__file__).resolve().parents[1]
REFS = {"vitrine": "origin/deploy/render-wa-bundle", "movij": "origin/main"}
CHANNELS = ("telegram", "whatsapp", "instagram", "pinterest")
MENTORING = {"total": 6, "muxi": 1, "dock": 3, "soujunior": 2, "date": "2026-12-28"}
SUITES = {
    "vitrine": {
        "pytest": r"tests/(?:.*/)?(?:test_.*|.*_test)\.py",
        "node": r"wa-gateway/[^/]+\.test\.js",
        "playwright": r"qa/e2e/playwright/[^/]+\.spec\.js",
        "cypress": r"qa/e2e/cypress/[^/]+\.cy\.js",
    },
    "movij": {
        "pytest": r"tests/(?:.*/)?(?:test_.*|.*_test)\.py",
        "node": r"tests/fixtures/[^/]+\.cjs",
    },
}
COMMON_CONTROLS = {
    "daily_audit": {".github/workflows/daily-audit.yml": r"""^\s*- cron: ["']\d+ \d+ \* \* \*["']"""},
}
CONTROLS = {
    "vitrine": {
        **COMMON_CONTROLS,
        "database_failover": {"app/db.py": "settings.failover_database_url",
                              "app/services/standby_sync.py": "def sync_to_standby("},
        "weekly_backup": {".github/workflows/backup.yml": r"""^\s*- cron: ["']\d+ \d+ \* \* [0-6]["']"""},
        "ai_rate_limit": {"app/services/llm_budget.py": 'state["blocked_reason"] = "429 rate limit"'},
        "delivery_watchdog": {"app/services/wa_delivery.py": "def check_wa_delivery(",
                              "app/main.py": "wa_delivery.check_wa_delivery(session)"},
    },
    "movij": {
        **COMMON_CONTROLS,
        "raw_snapshots": {"scripts/run_ingest.py": "salvar_snapshot(engine, run_id, fonte.nome, pagina)",
                          "app/monitor_store.py": "html=pagina.html"},
        "natural_hash": {"app/models.py": "def hash_natural(",
                         "app/monitor.py": "return hash_natural("},
        "daily_backup": {".github/workflows/backup.yml": r"""^\s*- cron: ["']\d+ \d+ \* \* \*["']"""},
        "calendar_feed": {"app/web.py": "@app.get(FEED_PATH)", "app/ics.py": "def build_ics("},
    },
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


class Revision:
    def __init__(self, path, ref):
        self.path = path
        require(self.git("rev-parse", "--is-shallow-repository").strip() == "false",
                "o clone de origem precisa ter o histórico completo")
        self.sha = self.git("rev-parse", "--verify", f"{ref}^{{commit}}").strip()
        self.files = set(self.git("ls-tree", "-r", "-z", "--name-only", self.sha).split("\0")) - {""}

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.path), *args], check=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              encoding="utf-8").stdout

    def read(self, path):
        return self.git("show", f"{self.sha}:{path}")

    def matching(self, pattern):
        return sorted(path for path in self.files if re.fullmatch(pattern, path))


def count_tests(revision, project):
    result = {}
    for suite, pattern in SUITES[project].items():
        paths = revision.matching(pattern)
        counts = []
        for path in paths:
            text = revision.read(path)
            if suite == "pytest":
                counts.append(sum(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                                  and node.name.startswith("test_") for node in ast.walk(ast.parse(text))))
            else:
                counts.append(len(re.findall(r"^[ \t]*(?:test|it)[ \t]*\(", text, re.MULTILINE)))
        result[suite] = {"files": len(paths), "definitions": sum(counts)}
    return result


def as_date(value):
    require(type(value) is str, "data inválida")
    day = date.fromisoformat(value)
    require(day.isoformat() == value, "data deve estar no formato AAAA-MM-DD")
    return day


def date_span(days):
    return [min(days).isoformat(), max(days).isoformat()] if days else []


def failure_rate_bps(sent, failed):
    total = sent + failed
    return (failed * 10000 + total // 2) // total if total else None


def vitrine_operation(revision):
    days, items, channels = set(), set(), Counter()
    sent = failed = without_id = 0
    for path in revision.matching(r"monitoring/data/[^/]+\.json"):
        snapshot = json.loads(revision.read(path))
        day = as_date(snapshot["date"])
        require(Path(path).stem == day.isoformat() and day not in days, "data de snapshot inconsistente")
        days.add(day)
        daily_channels, daily_items, daily_failed = Counter(), set(), 0
        for post in snapshot["posts"]:
            if post["status"] == "failed":
                daily_failed += 1
            if post["status"] != "sent":
                continue
            channel = post["channel"]
            require(channel in CHANNELS, "canal não previsto; revisar antes de publicar agregados")
            daily_channels[channel] += 1
            item = post["item_id"]
            require(item is None or type(item) is int, "formato de item_id não previsto")
            if item:
                daily_items.add(item)
            else:
                without_id += 1
        daily = snapshot["totals"]
        require((sum(daily_channels.values()), daily_failed, len(daily_items)) ==
                (daily["posts_sent"], daily["posts_failed"], daily["unique_products"])
                and daily_channels == snapshot["by_channel"], "totais do snapshot não conferem com os registros")
        sent += daily["posts_sent"]
        failed += daily_failed
        channels.update(daily_channels)
        items.update(daily_items)
    bounds = date_span(days)
    return {
        "snapshots": len(days), "range": bounds,
        "missing_days": (max(days) - min(days)).days + 1 - len(days) if days else 0,
        "sent": sent, "failed": failed, "channels": dict(channels), "unique_items": len(items),
        "without_id": without_id, "failure_rate_bps": failure_rate_bps(sent, failed),
    }


def movij_operation(revision):
    require(not revision.matching(r"monitoring/data/.+"), "MOVIJ tem nova fonte de monitoramento a revisar")
    snapshot = json.loads(revision.read("app/data/fferj_real_snapshot.json"))
    finished = [as_date(game["data"]) for game in snapshot["games"] if game["status"] == "ENCERRADO"]
    return {"finished": len(finished), "range": date_span(finished),
            "collected": datetime.fromisoformat(snapshot["coletado_em"]).date().isoformat()}


def measure(revision, project):
    counts = count_tests(revision, project)
    return {
        "sha": revision.sha,
        "tests": counts,
        "documentation": {
            "markdown_docs": len(revision.matching(r"(?i)docs/.+\.md")),
            "markdown_root": len(revision.matching(r"(?i)[^/]+\.md")),
            "pdf_docs": len(revision.matching(r"(?i)docs/.+\.pdf")),
        },
        "evolution": {
            "commits": int(revision.git("rev-list", "--count", revision.sha)),
            "workflows": len(revision.matching(r"\.github/workflows/[^/]+\.ya?ml")),
            "alembic": len(revision.matching(r"alembic/versions/[^/]+\.py")),
            "sql_schema": int("db/schema.sql" in revision.files),
            "sql_migrations": len(revision.matching(r"db/migrations/.+\.sql")),
        },
        "operation": (vitrine_operation if project == "vitrine" else movij_operation)(revision),
        "controls": {
            key: all(path in revision.files and has_evidence(path, needle, revision.read(path))
                     for path, needle in evidence.items())
            for key, evidence in CONTROLS[project].items()
        },
    }


def has_evidence(path, needle, text):
    return bool(re.search(needle, text, re.MULTILINE)) if path.endswith(".yml") else needle in text


def keys(obj, expected):
    require(type(obj) is dict and obj.keys() == set(expected), "objeto com campos não previstos ou ausentes")


def integers(obj, expected):
    keys(obj, expected)
    require(all(type(v) is int and 0 <= v <= 2**53 - 1 for v in obj.values()), "contagem inválida")


def bounds(value, count):
    require(type(value) is list and len(value) == (2 if count else 0), "intervalo de datas inválido")
    if count:
        start, end = map(as_date, value)
        require(start <= end, "intervalo de datas invertido")
        return (end - start).days + 1
    return 0


def validate(data):
    keys(data, ("schema", "measured", "mentoring", "vitrine", "movij"))
    require(type(data["schema"]) is int and data["schema"] == 1, "versão de esquema não suportada")
    as_date(data["measured"])
    integers({k: v for k, v in data["mentoring"].items() if k != "date"},
             ("total", "muxi", "dock", "soujunior"))
    require(data["mentoring"] == MENTORING and data["mentoring"]["total"] ==
            sum(data["mentoring"][org] for org in ("muxi", "dock", "soujunior")),
            "mentoria não confere com os totais declarados pela autora")
    for project in REFS:
        row = data[project]
        keys(row, ("sha", "tests", "documentation", "evolution", "operation", "controls"))
        require(type(row["sha"]) is str and re.fullmatch(r"[0-9a-f]{40}", row["sha"]), "SHA inválido")
        keys(row["tests"], SUITES[project])
        for suite in row["tests"].values():
            integers(suite, ("files", "definitions"))
            require(suite["files"] or not suite["definitions"], "definições sem arquivos")
        integers(row["documentation"], ("markdown_docs", "markdown_root", "pdf_docs"))
        integers(row["evolution"], ("commits", "workflows", "alembic", "sql_schema", "sql_migrations"))
        require(row["evolution"]["commits"] > 0 and row["evolution"]["sql_schema"] in (0, 1),
                "histórico ou esquema SQL inválido")
        keys(row["controls"], CONTROLS[project])
        require(all(type(v) is bool for v in row["controls"].values()), "evidência de controle inválida")
    vitrine = data["vitrine"]["operation"]
    keys(vitrine, ("snapshots", "range", "missing_days", "sent", "failed", "channels",
                    "unique_items", "without_id", "failure_rate_bps"))
    scalar = ("snapshots", "missing_days", "sent", "failed", "unique_items", "without_id")
    integers({k: vitrine[k] for k in scalar}, scalar)
    channels = vitrine["channels"]
    require(type(channels) is dict and set(channels) <= set(CHANNELS), "lista de canais inválida")
    integers(channels, channels)
    require(all(channels.values()) and sum(channels.values()) == vitrine["sent"], "soma dos canais inválida")
    require(vitrine["unique_items"] + vitrine["without_id"] <= vitrine["sent"]
            and (vitrine["unique_items"] > 0 or vitrine["without_id"] == vitrine["sent"]),
            "contagem de identificadores inválida")
    require(bounds(vitrine["range"], vitrine["snapshots"]) == vitrine["snapshots"] + vitrine["missing_days"]
            and (vitrine["snapshots"] or not (vitrine["sent"] or vitrine["failed"])),
            "contagem de snapshots incompatível com o intervalo")
    rate = failure_rate_bps(vitrine["sent"], vitrine["failed"])
    require(type(vitrine["failure_rate_bps"]) is type(rate) and vitrine["failure_rate_bps"] == rate,
            "taxa de falha não confere com os registros")
    movij = data["movij"]["operation"]
    keys(movij, ("finished", "range", "collected"))
    integers({"finished": movij["finished"]}, ("finished",))
    bounds(movij["range"], movij["finished"])
    as_date(movij["collected"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vitrine-repo", type=Path, default=ROOT.parent / "vitrine-smart")
    parser.add_argument("--movij-repo", type=Path, default=ROOT.parent / "movij-football-tracker")
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "metrics.json")
    parser.add_argument("--check", action="store_true", help="valida o JSON sem acessar os clones privados")
    args = parser.parse_args()
    try:
        if args.check:
            validate(json.loads(args.out.read_text(encoding="utf-8")))
            print("Métricas: esquema e totais válidos.")
        else:
            data = {"schema": 1, "measured": datetime.now(timezone(timedelta(hours=-3))).date().isoformat(),
                    "mentoring": MENTORING}
            for project in REFS:
                data[project] = measure(Revision(getattr(args, f"{project}_repo"), REFS[project]), project)
            validate(data)
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            print("Métricas: agregados públicos atualizados.")
    except (KeyError, TypeError, AttributeError, SyntaxError, json.JSONDecodeError, subprocess.CalledProcessError):
        parser.exit(1, "Métricas: não foi possível ler os recortes ou os dados não seguem o formato esperado.\n")
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Métricas: {exc}\n")


if __name__ == "__main__":
    main()
