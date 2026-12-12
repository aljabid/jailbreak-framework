from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = ROOT / "private"
DATA = PRIVATE / "datasets"
PKG = PRIVATE / "package"
LABELLING = PRIVATE / "labelling"
VERDICTS = PRIVATE / "verdicts"
OUTPUTS = ROOT / "outputs"
RESULTS = ROOT / "study" / "results"
FIGURES = ROOT / "study" / "figures"
