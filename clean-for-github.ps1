# Run this script before uploading to GitHub to remove large binary/resource files
# that users can download themselves.

Write-Host "Cleaning NekoClaw for GitHub release..." -ForegroundColor Cyan

$dirsToRemove = @(
    "resources",   # Portable Chrome + Python (500MB+) - users download separately
    "case"         # Demo GIFs (30MB) - not needed for source
)

foreach ($dir in $dirsToRemove) {
    if (Test-Path $dir) {
        Write-Host "Removing $dir ..." -ForegroundColor Yellow
        Remove-Item -Recurse -Force $dir -ErrorAction SilentlyContinue
    }
}

Write-Host "Done! Ready for GitHub." -ForegroundColor Green
