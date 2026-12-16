"""Command-line interface. Example: python -m securitaly_manual_builder.cli data/projects/esempio"""
import argparse
from pathlib import Path

from .core.engine import THEME_PATH, build_manual
from .paths import OUTPUT_DIR


def main():
    parser = argparse.ArgumentParser(description="Genera un manuale PDF da una cartella progetto.")
    parser.add_argument("project", type=Path, help="Cartella con manual.json, content.md e images/")
    parser.add_argument("-o", "--output", type=Path, help="Percorso del PDF")
    parser.add_argument("--theme", type=Path, default=THEME_PATH, help="Template JSON alternativo")
    args = parser.parse_args()
    try:
        result = build_manual(args.project, args.output or OUTPUT_DIR / (args.project.resolve().name + ".pdf"), args.theme)
    except Exception as exc:
        parser.exit(1, f"ERRORE: {exc}\n")
    print(f"PDF: {result.path}\nPagine totali: {result.pages}\nPagine note aggiunte: {result.notes}")


if __name__ == "__main__":
    main()
