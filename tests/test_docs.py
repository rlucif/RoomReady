"""Documentation checks: fail the build when code and docs drift apart."""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from roomready import config as C, integration  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"


def read(name):
    return (DOCS / name).read_text(encoding="utf-8")


def test_every_event_type_is_in_the_data_dictionary():
    text = read("data-dictionary.md")
    missing = [t for t in sorted(integration.EVENT_TYPES) if f"`{t}`" not in text]
    assert not missing, f"Document these event types in docs/data-dictionary.md: {missing}"


def test_every_module_is_in_the_module_guide():
    text = read("modules.md")
    mods = [p.stem for p in (ROOT / "roomready").glob("*.py") if p.stem != "__init__"]
    missing = [m for m in mods if f"`{m}.py`" not in text]
    assert not missing, f"Describe these modules in docs/modules.md: {missing}"


def test_every_adapter_is_documented():
    text = read("data-dictionary.md")
    for name in integration.ADAPTERS:
        assert name.split()[0] in text


def test_schema_version_in_docs_matches_code():
    text = read("data-dictionary.md")
    m = re.search(r"Schema version:\s*\*\*(\d+)\*\*", text)
    assert m and int(m.group(1)) == integration.SCHEMA_VERSION


def test_changelog_mentions_current_schema():
    assert f"schema version {integration.SCHEMA_VERSION}" in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8").lower()


def test_doc_links_resolve():
    for md in [ROOT / "README.md", ROOT / "ARCHITECTURE.md", *DOCS.rglob("*.md")]:
        for link in re.findall(r"\]\(([^)#\s]+)\)", md.read_text(encoding="utf-8")):
            if link.startswith("http"):
                continue
            assert (md.parent / link).exists(), f"Broken link in {md.relative_to(ROOT)}: {link}"


def test_sla_targets_in_docs_match_config():
    text = read("data-dictionary.md")
    for urg, minutes in C.SLA_MIN.items():
        assert f"{urg} | {minutes} min" in text
