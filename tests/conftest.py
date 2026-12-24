import sys
from pathlib import Path

# Los tests importan los módulos de src/ directamente.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
