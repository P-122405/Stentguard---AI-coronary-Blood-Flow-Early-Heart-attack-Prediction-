param(
    [Parameter(Mandatory = $true)][string]$In,
    [Parameter(Mandatory = $true)][string]$Docx,
    [Parameter(Mandatory = $true)][string]$Pdf
)

$ErrorActionPreference = "Stop"
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
try {
    $doc = $word.Documents.Open((Resolve-Path $In).Path, $false, $true)

    # Contents entries: compact, single spaced, Times New Roman.
    foreach ($id in @(-20, -21, -22)) {
        $st = $doc.Styles.Item($id)
        $st.Font.Name = "Times New Roman"
        $st.Font.Size = 12
        $st.ParagraphFormat.LineSpacingRule = 0
        $st.ParagraphFormat.SpaceBefore = 0
        $st.ParagraphFormat.SpaceAfter = 4
    }
    $doc.Styles.Item(-20).Font.Bold = $false

    # Word saves a lone equation in a table cell as a display equation. Make those inline again,
    # so they sit in the text line like the other symbols. wdOMathDisplay = 0, wdOMathInline = 1;
    # wdWithInTableCell = 12.
    $inlined = 0
    foreach ($om in $doc.OMaths) {
        if ($om.Type -eq 0 -and $om.Range.Information(12)) {
            $om.Type = 1
            $inlined++
        }
    }
    Write-Output ("inline equations restored in tables: " + $inlined)

    $doc.Fields.Update() | Out-Null
    for ($pass = 0; $pass -lt 2; $pass++) {
        $doc.Repaginate()
        foreach ($toc in $doc.TablesOfContents) { $toc.Update() }
        $doc.Fields.Update() | Out-Null
    }
    $doc.Repaginate()

    # Chapter entries in the contents are bold; the lists of figures and tables are regular.
    $contents = $doc.TablesOfContents.Item(1)
    foreach ($para in $contents.Range.Paragraphs) {
        if ($para.Style.NameLocal -eq "TOC 1") { $para.Range.Font.Bold = $true }
    }
    foreach ($idx in @(2, 3)) {
        $r = $doc.TablesOfContents.Item($idx).Range
        $r.Font.Bold = $false
        $r.Font.Italic = $false
    }

    $doc.SaveAs2([System.IO.Path]::GetFullPath($Docx), 16)
    $doc.ExportAsFixedFormat([System.IO.Path]::GetFullPath($Pdf), 17)
    Write-Output ("pages: " + $doc.ComputeStatistics(2))
    $doc.Close(0)
}
finally {
    $word.Quit()
}
