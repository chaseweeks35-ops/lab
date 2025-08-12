
# Pokemon Restock Bot (Refactored)

## Quickstart (Windows 11)

1. Install Python 3.10+ and Git.
2. Create virtualenv:
   ```
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```
3. Copy `READme.txt` to `.env` and fill in your DISCORD_TOKEN and other variables.
4. Run:
   ```
   python main.py
   ```
5. Use slash commands `/status`, `/products`. Admins can use `/shutdown` and `/sync`.

## Tests & Type Checks
- Run tests: `pytest`
- Type check: `mypy`

