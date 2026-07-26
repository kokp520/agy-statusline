# agy-statusline

[English](README.md) | [繁體中文](README.zh-TW.md)

適用於 [Antigravity CLI](https://github.com/google-antigravity/antigravity-cli)（`agy`）的狀態列。讀取 `agy` 透過 `statusLine` 指令傳入的 JSON payload，渲染自訂指標並輸出。

## 環境需求

- Python 3.8+（僅依賴標準函式庫）

## 安裝與啟用

**自動安裝**
```bash
./install.sh
```
或移除：`./uninstall.sh`

**手動安裝**
1. 複製檔案至設定檔目錄：
   ```bash
   mkdir -p ~/.config/agy-statusline
   cp agy_statusline.py config.json ~/.config/agy-statusline/
   ```
2. 編輯 `~/.gemini/antigravity-cli/settings.json`：
   ```json
   {
     "statusLine": {
       "command": "你的絕對路徑/.config/agy-statusline/agy_statusline.py",
       "enabled": true
     }
   }
   ```
3. 在 `agy` 內執行 `/statusline on`。

## 設定 (`config.json`)

設定檔支援熱更新，免重啟即生效。自動尋找路徑：腳本同目錄 -> `~/.config/agy-statusline/` -> `~/.agy-statusline/`。

- `theme`: `"nerd"`（真彩 + 圖示）或 `"classic"`（純文字）。
- `separator`: 指標分隔符。
- `order`: 指標顯示順序與預設開啟清單。
- `indicators`: 個別強制開關（`true`/`false`）。

*註：當 Payload 缺少某指標所需的資料時，該指標會自動隱藏。*

## 常用指令

```bash
# 列出所有可用指標
python3 agy_statusline.py --list

# 渲染內建測試範例
python3 agy_statusline.py --self-test

# 使用自訂設定檔與純文字模式
python3 agy_statusline.py --config /path/to/config --classic
```

## 擴充指標

在 `agy_statusline.py` 中使用 `@indicator` 裝飾器新增函式，並於 `config.json` 啟用：

```python
@indicator("clock", "目前本地時間")
def ind_clock(p, t):
    now = datetime.now().strftime("%H:%M")
    return f"{t.fg(150,150,150)}{t.glyph('','⏰')} {now}{t.reset()}"
```
- `p (Payload)`: 讀取狀態資料（容錯取值）。
- `t (Theme)`: 提供顏色與圖示處理。
