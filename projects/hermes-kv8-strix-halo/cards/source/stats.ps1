$ErrorActionPreference='Stop'
$root=Join-Path $PSScriptRoot '../..'
$chain = Import-Csv -Encoding utf8 -LiteralPath (Join-Path $root 'data/chain.csv')
$natural = Import-Csv -Encoding utf8 -LiteralPath (Join-Path $root 'experiments/natural/data/recall.csv')
$ledger = Import-Csv -Encoding utf8 -LiteralPath (Join-Path $root 'experiments/ledger/data/summary.csv') | Where-Object { $_.scenario -eq 'changes' -and $_.level -eq '128' }
$segments=[ordered]@{}
$points=@()
foreach ($level in '72','128','192') {
    $cycles=@($chain | Where-Object { $_.level_k -eq $level -and $_.event -eq 'compressed' })
    if (@($cycles | Where-Object { $_.correct -ne '50' -or $_.action_ok -ne '1' }).Count -ne 0) {throw 'Control failed'}
    $segments[$level]=@($cycles|ForEach-Object {[double]::Parse($_.compression_s,[CultureInfo]::InvariantCulture)})
    $last=@($chain |Where-Object level_k -eq $level)[-1]
    if ($last.source_tokens -ne '541264') { throw 'Journal changed' }
}
$base=@($chain|Where-Object level_k -eq '128')
$test=@($natural|Where-Object level_k -eq '128')
if ($test.Count -ne 5 -or $base.Count -ne 5 -or $test[-1].source -ne '541771'){throw 'Sample changed'}
foreach ($i in 0..4) {
    if ($test[$i].event -ne $base[$i].event -or $test[$i].cycle -ne $base[$i].cycle -or $test[$i].action_ok -ne '1') {throw 'Check points'}
    $points+=@{code=[int]$base[$i].correct;dialog=[int]$test[$i].reviewed;event=$test[$i].event;cycle=[int]$test[$i].cycle}
}
$pair=@([int]$ledger.recall_off,[int]$ledger.recall_quotes)
if ($ledger.cycles -ne '4' -or ($pair -join ',') -ne '37,42') {throw 'Check paired test'}
[ordered]@{durations=$segments;series=$points;pair=$pair} | ConvertTo-Json -Depth 6 |Set-Content -Encoding utf8 -LiteralPath (Join-Path $PSScriptRoot 'stats.json')
