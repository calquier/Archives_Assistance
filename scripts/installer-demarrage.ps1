# Fait démarrer l'Archiviste tout seul à l'ouverture de session Windows (raccourci dans le dossier Démarrage),
# pour que les liens de la Console personnelle fonctionnent toujours. Le serveur est lancé tout de suite aussi.
# Pour annuler : supprimer le raccourci « Archiviste » du dossier shell:startup.
$script = Join-Path $PSScriptRoot "serveur.ps1"
$demarrage = [Environment]::GetFolderPath("Startup")
$lien = Join-Path $demarrage "Archiviste.lnk"
$shell = New-Object -ComObject WScript.Shell
$raccourci = $shell.CreateShortcut($lien)
$raccourci.TargetPath = "powershell.exe"
$raccourci.Arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$script`""
$raccourci.WorkingDirectory = Split-Path -Parent $PSScriptRoot
$raccourci.WindowStyle = 7
$raccourci.Description = "Archiviste : serveur local (http://127.0.0.1:8770)"
$raccourci.Save()
Start-Process "powershell.exe" -ArgumentList "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$script`"" -WindowStyle Hidden
Write-Host "Démarrage automatique installé : $lien"
