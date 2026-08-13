param(
    [Parameter(Mandatory = $true)][string]$InputDocx,
    [Parameter(Mandatory = $true)][string]$OutputPdf
)

$resolvedInput = (Resolve-Path -LiteralPath $InputDocx).Path
$outputDirectory = Split-Path -Parent $OutputPdf
if (-not (Test-Path -LiteralPath $outputDirectory)) {
    New-Item -ItemType Directory -Path $outputDirectory | Out-Null
}
$resolvedOutput = [System.IO.Path]::GetFullPath($OutputPdf)

$word = $null
$document = $null
try {
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $document = $word.Documents.Open($resolvedInput, $false, $false)
    $document.Repaginate()
    foreach ($field in $document.Fields) {
        [void]$field.Update()
    }
    foreach ($toc in $document.TablesOfContents) {
        [void]$toc.Update()
    }
    foreach ($section in $document.Sections) {
        foreach ($header in $section.Headers) {
            foreach ($field in $header.Range.Fields) {
                [void]$field.Update()
            }
        }
        foreach ($footer in $section.Footers) {
            foreach ($field in $footer.Range.Fields) {
                [void]$field.Update()
            }
        }
    }
    $document.Repaginate()
    $pages = $document.ComputeStatistics(2)
    $document.Save()
    $document.ExportAsFixedFormat($resolvedOutput, 17)
    Write-Output ("PAGES=" + $pages)
    Write-Output ("PDF=" + $resolvedOutput)
}
finally {
    if ($null -ne $document) {
        $document.Close($false)
        [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($document)
    }
    if ($null -ne $word) {
        $word.Quit()
        [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($word)
    }
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
}
