# Creates a Desktop (and optional Start menu) shortcut that starts the app
# with no black console window. Claude runs this after asking the user.
#   powershell -NoProfile -ExecutionPolicy Bypass -File base\tools\make_shortcut.ps1 -Name "CS Python Template" [-StartMenu]
param(
    [Parameter(Mandatory = $true)][string]$Name,
    [switch]$StartMenu
)

$appFolder = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$target = Join-Path $appFolder ".venv\Scripts\pythonw.exe"
if (-not (Test-Path $target)) {
    Write-Error "Run launch.bat once first, so the app is set up."
    exit 1
}
$icon = Join-Path $appFolder "app\icon.ico"

$places = @([Environment]::GetFolderPath("Desktop"))
if ($StartMenu) { $places += [Environment]::GetFolderPath("Programs") }

$shell = New-Object -ComObject WScript.Shell
foreach ($place in $places) {
    $link = $shell.CreateShortcut((Join-Path $place "$Name.lnk"))
    $link.TargetPath = $target
    $link.Arguments = "-m base"
    $link.WorkingDirectory = $appFolder
    if (Test-Path $icon) { $link.IconLocation = $icon }
    $link.Description = $Name
    $link.Save()
    Write-Output "Shortcut made: $place\$Name.lnk"
}
