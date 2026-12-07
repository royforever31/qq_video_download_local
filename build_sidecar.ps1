Write-Host "Installing dependencies..."
python -m pip install -r requirements.txt --trusted-host pypi.org --trusted-host files.pythonhosted.org
python -m pip install pyinstaller --trusted-host pypi.org --trusted-host files.pythonhosted.org

Write-Host "Cleaning previous build cache..."
Remove-Item -Recurse -Force build, dist -ErrorAction SilentlyContinue

Write-Host "Building FastAPI server as a single executable..."
python -m PyInstaller --onefile --paths . --name video-api-server-win server/main.py

$TARGET = "x86_64-pc-windows-msvc"

Write-Host "Copying binary to Tauri folder as video-api-server-$TARGET.exe"
$destDir = "frontend\src-tauri"
if (-not (Test-Path -Path $destDir)) {
    New-Item -ItemType Directory -Path $destDir | Out-Null
}

Copy-Item -Path "dist\video-api-server-win.exe" -Destination "$destDir\video-api-server-$TARGET.exe" -Force

Write-Host "Done! Run 'pnpm tauri dev' or 'pnpm tauri build' in the frontend directory."
