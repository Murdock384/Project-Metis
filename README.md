# Project Metis

A scheduling app with an Expo/React Native frontend and a FastAPI backend.

## Structure

```
app/       Expo (React Native) client
backend/   FastAPI backend, managed with uv
```

## Quick start for fast setup

Requires [uv](https://docs.astral.sh/uv/) and Node.js 22 (see `app/.nvmrc`).

```powershell
./setup.ps1   # runs `uv sync` for the backend and `npm install` for the app
```

Then run the backend and app in separate terminals as described below.

## Setting up Backend Individually

Requires [uv](https://docs.astral.sh/uv/) and Python 3.11+ (uv will fetch the interpreter if needed).

```powershell
cd backend
uv sync                # creates .venv and installs dependencies from pyproject.toml/uv.lock
uv run uvicorn app.main:app --reload
```

The API serves at `http://127.0.0.1:8000` and you can view the swagger at `http://127.0.0.1:8000/docs`.

Configuration is read from `backend/.env` (see `Settings` in [backend/app/core/config.py](backend/app/core/config.py)). By default it uses a local SQLite database (`metis.db`), which is created on first start and is not in git.

To add or remove a dependency:

```powershell
uv add <package>
uv remove <package>
```

# Setting up Mobile APP code Individually

Requires Node.js and the Expo CLI (`npx` is enough, no global install needed).

```powershell
cd app
npm install
npm start
```

Then press `a`/`i`/`w` to launch on Android/iOS/web, or scan the QR code with Expo Go.

## Checking the scheduler

```powershell
cd backend
uv run pytest                       # all automated tests
uv run python -m evaluation.check   # shows each scenario as a day view, plus a scorecard
```

The scheduling rules and scenarios are described in [docs/scheduling-spec.md](docs/scheduling-spec.md).

## Development notes

- If the backend says the database is older than the code, delete `backend/metis.db` and restart. There are no migrations yet, so this clears local data.

- Backend code conventions (layering, static-method core logic, dependency passing, DRY) are in [Backend-Architecture/SKILL.md](Backend-Architecture/SKILL.md). Read it before changing backend code.
- Backend dependencies are locked via `uv.lock` — commit it alongside `pyproject.toml` changes.
- The app talks to the backend via `app/src/api` — update the base URL there if the backend isn't running on the default local address.
