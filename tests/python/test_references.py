# SPDX-FileCopyrightText: 2026 Stefano Campanella
# SPDX-License-Identifier: MIT
"""Every DOI the site links has its citation in docs/references.bib: mystmd then takes it from
there, without asking doi.org, which does not always answer (a build of 26 Nov 2026 failed on it).
The pages are docs/*.md and the Markdown cells of the notebooks (notebooks/).
A new DOI's citation: `curl -sL -H "Accept: application/x-bibtex" https://doi.org/DOI`."""

import json
import pathlib
import re

ROOT = pathlib.Path(__file__).parents[2]
DOCS = ROOT / "docs"
# A DOI may hold balanced parentheses, as the American Meteorological Society's older ones do:
# 10.1175/1520-0442(1995)008<1999:TOGOTS>2.0.CO;2.
LINKED = re.compile(r"\]\(https://doi\.org/(10\.(?:[^()\s]|\([^()\s]*\))+)\)")
CITED = re.compile(r"\bdoi\s*=\s*\{([^}]+)\}", re.IGNORECASE)


def markdown(notebook: pathlib.Path) -> str:
  if notebook.suffix == ".py":  # jupytext's percent format: Markdown cells are comments
    cells = re.split(r"^# %%", notebook.read_text(), flags=re.MULTILINE)
    return "\n".join(cell for cell in cells if cell.startswith(" [markdown]"))
  cells = json.loads(notebook.read_text())["cells"]
  return "\n".join("".join(cell["source"]) for cell in cells if cell["cell_type"] == "markdown")


def pages() -> list[str]:
  texts = [page.read_text() for page in DOCS.glob("*.md")]
  notebooks = [*(ROOT / "notebooks").glob("*.py"), *(ROOT / "notebooks").glob("*.ipynb")]
  return texts + [markdown(notebook) for notebook in notebooks]


def test_a_doi_with_parentheses_is_read_whole() -> None:
  text = "[P95](https://doi.org/10.1175/1520-0442(1995)008<1999:TOGOTS>2.0.CO;2) and [x](https://doi.org/10.1/a)"
  assert LINKED.findall(text) == ["10.1175/1520-0442(1995)008<1999:TOGOTS>2.0.CO;2", "10.1/a"]


def test_no_linked_doi_has_angle_brackets() -> None:
  # mystmd (1.14.0) encodes them in a link (%3C, %3E) and finds no valid DOI in a citation that
  # has them: it asks doi.org, and warns of a duplicate citation. Those articles are linked by
  # their journal's page instead.
  linked = {doi for text in pages() for doi in LINKED.findall(text)}
  assert not {doi for doi in linked if "<" in doi or ">" in doi}


def test_every_linked_doi_has_its_citation() -> None:
  linked = {doi.lower() for text in pages() for doi in LINKED.findall(text)}
  cited = {doi.lower() for doi in CITED.findall((DOCS / "references.bib").read_text())}
  assert linked, "no DOI found: the pattern no longer matches the pages"
  assert linked <= cited, f"not in docs/references.bib: {sorted(linked - cited)}"
