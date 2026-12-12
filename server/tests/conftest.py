import sys
from pathlib import Path

# Importable as tf_lab whether pytest runs from the repo root or from server/.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
