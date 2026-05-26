# Contributing to Indian Stock Monitor

Thank you for your interest in contributing! Here's how to get started.

---

## Development Setup

```bash
git clone https://github.com/YOUR_USERNAME/indian-stock-monitor.git
cd indian-stock-monitor
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

---

## Before You Submit a PR

1. **All offline tests must pass:**
   ```bash
   python tests/test_pipeline_offline.py
   ```

2. **No syntax errors (CI checks this):**
   ```bash
   python -m flake8 . --select=E9,F63,F7,F82 --exclude=venv,__pycache__
   ```

3. **New features need tests** in `tests/test_pipeline_offline.py`.  
   If your feature requires network access, add it to `tests/test_data.py` instead.

4. **Never commit `.env`** or any file containing API keys.

---

## Code Style

- Follow the existing docstring format ("""Module\nShort description""")
- All config values go in `config/settings.py` — no magic numbers in code
- New indicators go in `analysis/indicators.py`
- New strategy logic goes in `strategies/`
- Keep functions focused — one responsibility per function

---

## Adding a New Indicator

1. Add the calculation in `analysis/indicators.py` as a static method on `IndicatorEngine`
2. Call it inside `add_all()`
3. Add the latest value extraction in `get_latest_values()`
4. Add a scoring factor in `analysis/signals.py` → `SignalGenerator`

---

## Adding a New Alert Channel

1. Create `alerts/your_channel.py` following the pattern in `alerts/telegram_bot.py`
2. Implement `send(message: str) -> bool`
3. Import and wire it into `v1_monitor.py`

---

## Reporting Issues

Please use the GitHub issue templates. Include:
- Python version (`python --version`)
- OS
- Steps to reproduce
- Full traceback from `logs/monitor.log`
