# Déclare l'Archiviste comme serveur MCP local dans l'app Claude (Windows), pour que la Console personnelle
# affiche ses chiffres et sa recherche. Redémarrer l'app Claude ensuite (Quitter depuis l'icône près de l'horloge).
$racine = Split-Path -Parent $PSScriptRoot
$python = Join-Path $racine ".venv\Scripts\python.exe"
$candidats = @(Join-Path $env:APPDATA "Claude")
$candidats += Get-ChildItem (Join-Path $env:LOCALAPPDATA "Packages") -Directory -Filter "Claude_*" -ErrorAction SilentlyContinue |
    ForEach-Object { Join-Path $_.FullName "LocalCache\Roaming\Claude" }
$dossiers = $candidats | Where-Object { Test-Path $_ }
if (-not $dossiers) { $dossiers = @($candidats[0]); New-Item -ItemType Directory -Force -Path $dossiers[0] | Out-Null }
foreach ($dossier in $dossiers) {
    $fichier = Join-Path $dossier "claude_desktop_config.json"
    if (Test-Path $fichier) {
        Copy-Item $fichier "$fichier.avant-archiviste" -Force
        $config = Get-Content $fichier -Raw -Encoding UTF8 | ConvertFrom-Json
    } else {
        $config = [pscustomobject]@{}
    }
    if (-not $config.PSObject.Properties["mcpServers"]) { $config | Add-Member -NotePropertyName mcpServers -NotePropertyValue ([pscustomobject]@{}) }
    $serveur = [pscustomobject]@{ command = $python; args = @("-m", "archiviste", "mcp"); env = [pscustomobject]@{ PYTHONIOENCODING = "utf-8" } }
    $config.mcpServers | Add-Member -NotePropertyName archiviste -NotePropertyValue $serveur -Force
    $json = $config | ConvertTo-Json -Depth 20
    [IO.File]::WriteAllText($fichier, $json, (New-Object Text.UTF8Encoding $false))
    Write-Host "Archiviste déclaré dans $fichier"
}
Write-Host "Redémarrez l'app Claude pour activer le serveur « archiviste »."
