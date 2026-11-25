# Lyra Windows helper. Usually called from the .bat files next to this script.
#   -Action install   create Startup + Desktop shortcuts
#   -Action remove    delete those shortcuts
#   -Action stop      stop a running Lyra
param(
    [ValidateSet("install", "remove", "stop")]
    [string]$Action = "install"
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Startup = [Environment]::GetFolderPath("Startup")
$Desktop = [Environment]::GetFolderPath("Desktop")
$Shortcuts = @(
    @{ Path = (Join-Path $Startup "Lyra.lnk"); Args = "run.py --startup"; Name = "Startup (runs at login)" },
    @{ Path = (Join-Path $Desktop "Lyra.lnk"); Args = "run.py"; Name = "Desktop" }
)

function Get-LyraPort {
    $port = 8765
    $envFile = Join-Path $Root ".env"
    if (Test-Path $envFile) {
        $line = Get-Content $envFile | Where-Object { $_ -match "^\s*PORT\s*=\s*(\d+)" } | Select-Object -First 1
        if ($line -and ($line -match "(\d+)")) { $port = [int]$Matches[1] }
    }
    return $port
}

switch ($Action) {
    "install" {
        $pythonw = Join-Path $Root ".venv\Scripts\pythonw.exe"
        if (-not (Test-Path $pythonw)) { throw "Missing $pythonw. Run install_windows_startup.bat instead." }
        $icon = Join-Path $Root "web\lyra.ico"
        $shell = New-Object -ComObject WScript.Shell
        foreach ($s in $Shortcuts) {
            $lnk = $shell.CreateShortcut($s.Path)
            $lnk.TargetPath = $pythonw
            $lnk.Arguments = $s.Args
            $lnk.WorkingDirectory = $Root
            $lnk.Description = "Lyra - personal AI assistant"
            if (Test-Path $icon) { $lnk.IconLocation = "$icon,0" }
            $lnk.Save()
            Write-Host "  [OK] $($s.Name) shortcut: $($s.Path)"
        }
    }
    "remove" {
        foreach ($s in $Shortcuts) {
            if (Test-Path $s.Path) { Remove-Item $s.Path; Write-Host "  Removed $($s.Path)" }
        }
    }
    "stop" {
        $port = Get-LyraPort
        $conns = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
        if (-not $conns) { Write-Host "  Lyra isn't running (nothing on port $port)."; break }
        foreach ($procId in ($conns.OwningProcess | Sort-Object -Unique)) {
            Stop-Process -Id $procId -Force
            Write-Host "  Stopped Lyra (process $procId)."
        }
    }
}
