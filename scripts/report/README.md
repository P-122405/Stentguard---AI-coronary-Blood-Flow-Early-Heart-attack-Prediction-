# Rebuilding the project report

The report is written in Markdown under `docs/report/`. These scripts assemble it into
`docs/report/StentGuard_Project_Report.docx` and export the matching PDF.

## Before you start

1. Fill in the values in `docs/report/details.yaml` (name, USN, guide, college and so on).
   Leave a value empty and the build highlights that placeholder in yellow.
2. Install the report tools in a separate Python environment. They are not part of the
   application's locked requirements:

       python -m venv build/report-tools
       build/report-tools/Scripts/python.exe -m pip install python-docx pymupdf pypandoc_binary pyyaml pillow

   On Linux or macOS use `build/report-tools/bin/python` in place of the Windows path.
3. Microsoft Word must be installed. The PDF export and the table-of-contents update run
   through Word's automation interface (Windows only).

## Rebuild

From the repository root, in PowerShell:

    build\report-tools\Scripts\python.exe scripts\report\build_report.py
    powershell -ExecutionPolicy Bypass -File scripts\report\finish_word.ps1 `
        -In build\report\stage1_fixed.docx `
        -Docx docs\report\StentGuard_Project_Report.docx `
        -Pdf docs\report\StentGuard_Project_Report.pdf

`build_report.py` writes the intermediate file under `build/report/` (gitignored).
`finish_word.ps1` opens it in Word, updates the contents and list fields, saves the .docx
and exports the .pdf.

## Check the output

    build\report-tools\Scripts\python.exe scripts\report\verify_pdf.py

It checks page labels, contents page numbers, margin overflow and stranded headings, and
prints the pages per chapter. Look at any page it flags before committing.
