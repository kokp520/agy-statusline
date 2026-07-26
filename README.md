# agy-statusline

[English](README.md) | [繁體中文](README.zh-TW.md)

Statusline for [Antigravity CLI](https://github.com/google-antigravity/antigravity-cli) (`agy`). Reads JSON payload piped from the `statusLine` command and renders configurable indicators.

## Requirements

- Python 3.8+ (standard library only)

## Install & Enable

**Auto Install**
```bash
./install.sh
```
To uninstall: `./uninstall.sh`

**Manual Install**
1. Copy files:
   ```bash
   mkdir -p ~/.config/agy-statusline
   cp agy_statusline.py config.json ~/.config/agy-statusline/
   ```
2. Update `~/.gemini/antigravity-cli/settings.json`:
   ```json
   {
     "statusLine": {
       "command": "/absolute/path/to/.config/agy-statusline/agy_statusline.py",
       "enabled": true
     }
   }
   ```
3. Run `/statusline on` inside `agy`.

## Configuration (`config.json`)

Changes apply on the next status tick (no restart needed). Lookup order: script directory -> `~/.config/agy-statusline/` -> `~/.agy-statusline/`.

- `theme`: `"nerd"` (truecolor + glyphs) or `"classic"` (plain text).
- `separator`: String between segments.
- `order`: Display order and default candidate list.
- `indicators`: Map of name -> bool to toggle specific indicators.

*Note: Indicators automatically hide if required data is missing from the payload.*

## Commands

```bash
# List available indicators
python3 agy_statusline.py --list

# Render built-in sample payload
python3 agy_statusline.py --self-test

# Use custom config and plain text mode
python3 agy_statusline.py --config /path/to/config --classic
```

## Extending

Add a new function wrapped with `@indicator` in `agy_statusline.py`, then add its name to `order` in `config.json`:

```python
@indicator("clock", "Current local time")
def ind_clock(p, t):
    now = datetime.now().strftime("%H:%M")
    return f"{t.fg(150,150,150)}{t.glyph('','⏰')} {now}{t.reset()}"
```
- `p (Payload)`: Fault-tolerant data accessor.
- `t (Theme)`: Color and glyph helpers.
