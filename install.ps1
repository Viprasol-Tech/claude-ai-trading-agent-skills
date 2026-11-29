# Installs every Agent Trading Guard skill into %USERPROFILE%\.claude\skills (Claude Code personal skills).
$Dest = if ($args[0]) { $args[0] } else { Join-Path $env:USERPROFILE ".claude\skills" }
$Src = Join-Path $PSScriptRoot "plugins\agent-trading-guard\skills"
if (-not (Test-Path $Src)) { Write-Error "skills folder not found: $Src"; exit 1 }
New-Item -ItemType Directory -Force -Path $Dest | Out-Null
Get-ChildItem $Src -Directory | ForEach-Object {
  $t = Join-Path $Dest $_.Name
  if (Test-Path $t) { Remove-Item $t -Recurse -Force }
  Copy-Item $_.FullName $t -Recurse
  Write-Host "installed $($_.Name)"
}
Write-Host ""
Write-Host "Done. Restart Claude Code, then try: `"Add a deterministic order gate to my LLM trading agent.`""
