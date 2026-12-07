#!/bin/bash
set -e

echo "Installing dependencies..."
python3 -m pip install -r requirements.txt --trusted-host pypi.org --trusted-host files.pythonhosted.org
python3 -m pip install pyinstaller --trusted-host pypi.org --trusted-host files.pythonhosted.org

echo "Cleaning previous build cache..."
rm -rf build dist

echo "Building FastAPI server as a single executable..."
python3 -m PyInstaller --onefile --paths . --name video-api-server-mac server/main.py

echo "Detecting architecture..."
ARCH=$(uname -m)
if [ "$ARCH" = "arm64" ]; then
    TARGET="aarch64-apple-darwin"
else
    TARGET="x86_64-apple-darwin"
fi

echo "Copying binary to Tauri folder as video-api-server-$TARGET"
cp dist/video-api-server-mac "frontend/src-tauri/video-api-server-$TARGET"

echo "Done! Run 'pnpm tauri dev' or 'pnpm tauri build' in the frontend directory."
