# macOS `.dmg` 安裝、使用與打包指南

本文件說明如何在 macOS 安裝未簽章版 `Jobsmith` `.dmg`、本機資料保存位置，以及開發者如何在本機或 GitHub Actions 產出乾淨的 `.dmg`。

---

## 一、給一般使用者：安裝與首次開啟

### 1. 安裝步驟
1. 下載對應晶片架構的 `.dmg`：
   - **Apple Silicon（M1 / M2 / M3 / M4）**：`Jobsmith-macOS-arm64-unsigned.dmg`
   - **Intel Mac**：`Jobsmith-macOS-x64-unsigned.dmg`
2. 雙擊開啟 `.dmg` 掛載映像檔。
3. 將 `Jobsmith.app` 拖曳到 `Applications`（應用程式）資料夾。
4. 完成後可退出桌面上的 Jobsmith 磁碟映像。

### 2. 解除 macOS Gatekeeper 警告（未簽章 App 首次開啟）
目前發佈的 `.dmg` 尚未經過 Apple Developer ID 簽章與公證（notarization），首次雙擊可能會出現「無法驗證開發者」或「已損毀」提示。請擇一處理：

- **方法 A（圖形介面）**：
  1. 在 `Applications` 中對 `Jobsmith.app` 按**右鍵 → 打開**（若仍被擋，先點「取消」）。
  2. 開啟「**系統設定 → 隱私權與安全性**」，往下滑找到被阻擋的 `Jobsmith` 提示，點選「**強制打開（Open Anyway）**」。
- **方法 B（Terminal 指令）**：
  ```bash
  xattr -cr /Applications/Jobsmith.app
  ```
  執行後即可直接雙擊開啟（只需要做這一次）。

### 3. 本機資料與 SQLite 存放位置
- `.dmg` 內**不包含**任何個人資料或現有資料庫。
- 首次啟動 `Jobsmith.app` 時，程式會自動在以下目錄建立所需的 SQLite 資料庫與設定檔：
  - `~/Library/Application Support/Jobsmith/app.sqlite`（投遞包、履歷記憶、工作貢獻、匯入職缺、搜尋紀錄）
  - `~/Library/Application Support/Jobsmith/checkpoints.sqlite`（LangGraph 檢查點）
  - `~/Library/Application Support/Jobsmith/.env`（本機 AI 後端與環境設定）
- 日後更新版本並覆蓋 `/Applications/Jobsmith.app` 時，上述資料夾內的紀錄會完整保留，不會被覆蓋。

### 4. 首次啟動設定 AI 引擎
- 若只使用「免 AI 找職缺」，無需任何設定即可使用。
- 若需使用履歷健檢、投遞包產生或模擬面試，請在右上角控制台選擇：
  - **本機 CLI**：已登入的 `claude`（Claude Code）、`codex`（Codex CLI）或 `agy`（Antigravity CLI）
  - **本機模型**：已啟動的 Ollama / llama.cpp
  - **BYOK**：填入 OpenAI 相容端點的 `base_url`、`api_key` 與 `model`

---

## 二、給開發者：產出乾淨的 `.dmg`

### 方式 A：使用 GitHub Actions（建議，可同時產出 arm64 與 x64）
1. 在 GitHub Repo 進入 **Actions → Build unsigned macOS DMG**（[.github/workflows/macos-unsigned.yml](../.github/workflows/macos-unsigned.yml)）。
2. 點選 **Run workflow**：
   - 若僅需測試安裝檔，保持 `publish_release=false`，完成後從 Workflow Artifacts 下載 `.dmg`。
   - 若要附掛到正式 Release，勾選 `publish_release=true` 並填入對應的 `release_tag`。

### 方式 B：在 Mac 本機打包
> 注意：本機打包只會產出與你目前 Mac 相同晶片架構（Apple Silicon 或 Intel）的 `.dmg`。

1. **建置前端**：
   ```bash
   make build
   ```
2. **確認 Python 環境與 PyInstaller**：
   ```bash
   make venv
   .venv/bin/python -m pip install pyinstaller
   ```
3. **產生 macOS 圖示（`.icns`）**：
   ```bash
   mkdir -p build/macos/Jobsmith.iconset
   SRC="frontend/public/logo512.png"
   ICONSET="build/macos/Jobsmith.iconset"
   sips -z 16 16 "$SRC" --out "$ICONSET/icon_16x16.png"
   sips -z 32 32 "$SRC" --out "$ICONSET/icon_16x16@2x.png"
   sips -z 32 32 "$SRC" --out "$ICONSET/icon_32x32.png"
   sips -z 64 64 "$SRC" --out "$ICONSET/icon_32x32@2x.png"
   sips -z 128 128 "$SRC" --out "$ICONSET/icon_128x128.png"
   sips -z 256 256 "$SRC" --out "$ICONSET/icon_128x128@2x.png"
   sips -z 256 256 "$SRC" --out "$ICONSET/icon_256x256.png"
   sips -z 512 512 "$SRC" --out "$ICONSET/icon_256x256@2x.png"
   sips -z 512 512 "$SRC" --out "$ICONSET/icon_512x512.png"
   sips -z 1024 1024 "$SRC" --out "$ICONSET/icon_512x512@2x.png"
   iconutil -c icns "$ICONSET" -o build/macos/Jobsmith.icns
   ```
4. **打包 `.app`**：
   ```bash
   .venv/bin/python -m PyInstaller jobsmith-macos.spec --noconfirm --clean
   ```
   產出位置：`dist/Jobsmith.app`（`jobsmith-macos.spec` 只會打包前端與 `data/demo_*`、`data/fallback_jobs.json`，不會包含本機 `.sqlite` 或 `.env`）。
5. **封裝成 `.dmg`**：
   ```bash
   rm -rf dist/dmg-root
   mkdir -p dist/dmg-root
   cp -R dist/Jobsmith.app dist/dmg-root/
   ln -s /Applications dist/dmg-root/Applications
   hdiutil create \
     -volname "Jobsmith" \
     -srcfolder dist/dmg-root \
     -ov \
     -format UDZO \
     dist/Jobsmith-macOS-unsigned.dmg
   ```
