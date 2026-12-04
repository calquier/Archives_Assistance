# Lance le serveur de l'Archiviste (http://127.0.0.1:8770) sans ouvrir le navigateur.
# Utilisé au démarrage de Windows (voir installer-demarrage.ps1). Ne fait rien s'il tourne déjà.
$racine = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "env.ps1")
$occupe = Get-NetTCPConnection -LocalPort 8770 -State Listen -ErrorAction SilentlyContinue
if ($occupe) { exit 0 }
& (Join-Path $racine ".venv\Scripts\python.exe") -m archiviste serveur --port 8770
