"""Generate DOCX copies of the synthetic demo TXT documents."""
from pathlib import Path
from docx import Document

ROOT = Path(__file__).parents[1] / "data" / "demo_documents"

def main() -> None:
    for txt_path in sorted(ROOT.glob("*.txt")):
        lines = txt_path.read_text(encoding="utf-8").splitlines()
        doc = Document()
        for line in lines:
            value = line.strip()
            if not value:
                continue
            if value.startswith("Document title:"):
                doc.add_heading(value.removeprefix("Document title: ").strip(), level=1)
            elif value[0].isdigit() and ("." not in value[:3] or value[:3].endswith(".")):
                doc.add_heading(value, level=2)
            else:
                doc.add_paragraph(value)
        doc.save(ROOT / f"{txt_path.stem}.docx")

if __name__ == "__main__":
    main()
