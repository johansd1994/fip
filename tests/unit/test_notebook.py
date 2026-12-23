import json

from src.config.settings import ROOT


def test_the_notebook_is_committed_without_outputs():
    notebook = json.loads(
        (ROOT / "notebooks" / "s03_eda.ipynb").read_text(encoding="utf-8")
    )
    code = [cell for cell in notebook["cells"] if cell["cell_type"] == "code"]
    assert code
    assert all(c["outputs"] == [] and c["execution_count"] is None for c in code)
