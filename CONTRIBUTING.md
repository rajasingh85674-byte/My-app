# Contributing

Bug reports, docs fixes and pull requests are welcome.

## Check before you push
```bash
python3 -m py_compile *.py          # every module must compile
```
The GitHub Actions build (`.github/workflows/build.yml`) checks all modules, the design markers and the safety scan.

## Ground rules
- **Never invent data.** If a source gives no number, show NO LIVE DATA. No demo or sample data.
- **No secrets in code or commits.** Keys go only in the app's private storage.
- **No AI or connector may place an order** (`AI_CAN_PLACE_ORDERS = False`). Every order needs manual CONFIRM,
  a stop-loss, 1% max risk per trade and the 2% daily-loss auto-lock.
- **No "guaranteed / sure-shot / risk-free / 100%" wording** anywhere. Everything is learning, practice and rule-check.
- If you add a `.py` module, add it to the module lists in `build.yml` and to `MODULES` in `broker.py`.
- Keep `buildozer.spec` committed (do not add `*.spec` to `.gitignore`).
