# Builds a clean copy of the mod for uploading to the Steam Workshop,
# plus a zip of it for a GitHub release (Release\ProjectRimFactory-Compact-<version>.zip).
# Only the files the game needs are copied; Source, Tools, Images and the docs stay out.
#
# Usage (from the repo folder):
#   powershell -ExecutionPolicy Bypass -File Tools\make_release.ps1
#   powershell -ExecutionPolicy Bypass -File Tools\make_release.ps1 -Destination "D:\Games\RimWorld\Mods\Project RimFactory - Compact"
#
# Build the DLLs in Visual Studio (Release) before running this.

param(
    [string]$Destination = (Join-Path (Split-Path $PSScriptRoot -Parent) "Release\Project RimFactory - Compact")
)

$ErrorActionPreference = "Stop"
$repo = Split-Path $PSScriptRoot -Parent
$include = @("About", "1.6", "Bin", "Languages", "Textures", "LoadFolders.xml", "LICENSE")

# Steam writes About\PublishedFileId.txt into the uploaded folder on the first upload.
# Keep it, so later uploads update the same Workshop item instead of creating a new one.
$idFile = Join-Path $Destination "About\PublishedFileId.txt"
$savedId = if (Test-Path $idFile) { Get-Content $idFile -Raw } else { $null }

if (Test-Path $Destination) { Remove-Item $Destination -Recurse -Force }
New-Item -ItemType Directory -Path $Destination | Out-Null

foreach ($item in $include) {
    $src = Join-Path $repo $item
    if (-not (Test-Path $src)) { throw "Missing: $item" }
    Copy-Item $src -Destination $Destination -Recurse -Force
}

# Leave out debug symbols.
Get-ChildItem $Destination -Recurse -Include *.pdb | Remove-Item -Force

if ($savedId) {
    Set-Content -Path $idFile -Value $savedId.Trim() -NoNewline
} elseif (Test-Path (Join-Path $repo "About\PublishedFileId.txt")) {
    Copy-Item (Join-Path $repo "About\PublishedFileId.txt") $idFile
}

foreach ($dll in @("Bin\1.6\Assemblies\ProjectRimFactoryCompact.dll", "Bin\1.7\Assemblies\ProjectRimFactoryCompact.dll")) {
    if (-not (Test-Path (Join-Path $Destination $dll))) { Write-Warning "Not found: $dll (build the project first)" }
}

$size = (Get-ChildItem $Destination -Recurse -File | Measure-Object Length -Sum).Sum / 1MB
Write-Host ("Release ready: {0} ({1:N1} MB)" -f $Destination, $size)

# Zip for a GitHub release, named after <modVersion> in About.xml.
# The zip leaves out PublishedFileId.txt, which only matters for Steam uploads.
[xml]$about = Get-Content (Join-Path $repo "About\About.xml")
$version = $about.ModMetaData.modVersion
if (-not $version) { $version = "dev" }
$zip = Join-Path (Split-Path $Destination -Parent) ("ProjectRimFactory-Compact-{0}.zip" -f $version)
$staging = Join-Path ([IO.Path]::GetTempPath()) ("PRFC-zip-" + [guid]::NewGuid())
$inner = Join-Path $staging (Split-Path $Destination -Leaf)
Copy-Item $Destination -Destination $inner -Recurse
Remove-Item (Join-Path $inner "About\PublishedFileId.txt") -ErrorAction SilentlyContinue
if (Test-Path $zip) { Remove-Item $zip -Force }
Compress-Archive -Path $inner -DestinationPath $zip
Remove-Item $staging -Recurse -Force
Write-Host ("Zip ready: {0}" -f $zip)
