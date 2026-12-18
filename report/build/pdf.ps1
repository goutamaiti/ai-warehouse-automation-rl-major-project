$d = 'L:\Major_Project\Project_Report\ECE_format'
$w = New-Object -ComObject Word.Application
$w.Visible = $false
$w.DisplayAlerts = 0
try {
    $doc = $w.Documents.Open("$d\Project_Report.docx")
    $doc.Repaginate(); $null = $doc.Fields.Update(); $doc.Repaginate(); $null = $doc.Fields.Update()
    $doc.Save()
    $doc.ExportAsFixedFormat("$d\Project_Report.pdf", 17)
    "pages: " + $doc.ComputeStatistics(2)
    $doc.Close($false)
} finally { $w.Quit() }
