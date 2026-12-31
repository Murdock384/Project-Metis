# Backend architecture

Scope: `backend/` (Python 3.11+, FastAPI, SQLAlchemy, Pydantic, managed with `uv`).

These rules keep decision-making code easy to read and test in isolation, and make every dependency visible at the call site. Follow them for new code. When you touch existing code that breaks them, move the code you are changing toward the rules. Don't refactor unrelated code just to comply.

## 1. Two layers, never mixed

**Orchestration layer** (`app/api/v1/endpoints/`, and `app/services/*_service.py` when a module coordinates a workflow)

- Does: validate input, receive the DB session, load rows, call core logic, persist results, commit or roll back, translate errors into HTTP responses, shape output.
- Does not: make domain decisions (scoring, scheduling, conflict rules, slot math), build domain-specific branching, or contain long functions.

**Core layer** (`app/core/`, grouped into subpackages by area, e.g. `app/core/scheduling/`)

- Does: pure computation and domain rules over plain data (dataclasses, primitives, Pydantic schemas from `app/schemas/`).
- Does not import FastAPI, SQLAlchemy sessions or models (`app/models/`, `app/db/`), or `settings`. Does not do I/O: no DB, no HTTP, no reading the clock. Pass `now` in as an argument.
- `app/core/config.py` holds settings only. Don't put logic there.

**Test for placement:** if a function needs a `Session`, a request, or `settings` to make its decision, the decision belongs in core. Extract it into a core class that takes plain inputs, and let the orchestration function gather those inputs and call it.

## 2. Core logic: one responsibility per class, mostly static methods

- Put core logic in a class named for its single responsibility (e.g. `RouteScorer`, `SlotAllocator`). If you need the word "and" to describe it, split it.
- Prefer `@staticmethod`s. Every input comes in as an argument. A static method must not read `self`, module globals, or `settings`, and must not cache or mutate hidden state.
- Why: a reader can understand a call by reading its arguments, with no instance state to track.
- Choose the class type for inputs and results with the table in section 7.
- Use an instance only when polymorphism is the point, such as implementations of the `RouteProvider` Protocol. In that case, construct the instance in the orchestration layer and inject it. Don't construct providers deep inside helpers.
- Plain module-level functions are acceptable only for small private helpers (leading underscore) inside one orchestration module. Core logic goes in a class.

```python
class RouteScorer:
    @staticmethod
    def best(candidates: list[RoutePlan]) -> RoutePlan:
        return min(candidates, key=lambda plan: (plan.duration_minutes, plan.transfer_count))
```

## 3. Dependency injection: pass everything in

- The endpoint gets the session with `Depends(get_db)` and passes it down. Core never calls `get_db`, never opens a session, and never imports `settings`.
- The orchestration layer reads `settings` and passes the specific values core needs (`api_key`, `dev_user_id`, timeouts).
- Don't construct external clients (HTTP clients, provider SDKs) inside core or inside helpers that core calls. Construct them in orchestration and pass them in.
- Pass `now: datetime` into anything that reasons about time. Never call `datetime.now()` in core.

## 4. Don't repeat yourself

- Before writing a helper, search `backend/` for an existing one (`rg` for the function name and the key expression). Reuse it.
- Logic that appears a second time gets extracted into one place, and every caller uses it. Examples to centralize: serializing route steps (`[step.model_dump(mode="json") for step in plan.steps]`), mapping a `RoutePlan` onto a schedule row, UTC normalization, and the error-to-HTTP mapping.
- Don't copy a `try/except` block into each endpoint. Keep one error translator per router, and have every endpoint use it.
- Don't extract an abstraction for a single use. Wait for the second real occurrence, then extract.

## 5. Errors cross the boundary in one direction

- Core raises domain exceptions (defined in the core module that raises them). Core never raises `HTTPException`.
- Orchestration catches domain exceptions and translates them to HTTP status codes in one place.
- Call `db.rollback()` in the orchestration layer when a write fails after it has started.

## 6. Other rules

- Keep endpoint handlers thin. Each handler should read as: parse, call, respond.
- Add dependencies with `uv add <package>` (or `uv add --dev`) from `backend/`, and commit `pyproject.toml` together with `uv.lock`.
- `backend/metis.db` is each developer's own local SQLite file. Git ignores it: never commit it, and don't edit it by hand. The backend creates it on startup.
- Comments explain *why* (constraints, surprising behaviour, timezone quirks), not what the code does.
- Write tests for core logic against plain inputs. They need no database and no network. Put them under `backend/tests/`.
- Don't add features, configuration, or abstractions beyond what the task asks for.

## Known gaps in the existing code

These predate this document. Bring code into line when you are already changing it:

- `app/services/scheduler_service.py` is pure core logic (CP-SAT scheduler) that sits in `services/`. Move it to `app/core/scheduling/` when you next change it, and wrap its functions in a class.
- `app/services/transport_service.py` mixes orchestration with route scoring (the `min(...)` in `preview_transport`), uses module-level functions for core logic, builds providers inside `get_provider`, and duplicates step serialization in `_write_plan` and `_add_revision`.
- `app/api/v1/endpoints/transport_events.py` imports a private helper (`_plan_from_schedule`) from a service, and repeats `try/except` blocks in each handler.

## Before you finish

- [ ] Every file under `app/core/` imports no `fastapi`, `sqlalchemy`, `app.models`, `app.db`, or `app.core.config`.
- [ ] Each new class has one responsibility, and its methods are static unless polymorphism requires an instance.
- [ ] No logic is duplicated. Search for the expression you wrote.
- [ ] Domain exceptions are translated to HTTP only in the orchestration layer.
- [ ] The backend still imports: `cd backend` then `uv run python -c "import app.main"`. Run the tests if you added any.

## 7. Which kind of class to use

Ask: could this object be created with bad values that the code should reject? If so, use Pydantic. Take the first row that fits.

| The class is | Use | Where |
|---|---|---|
| A database table | SQLAlchemy model | `app/models/` |
| Crossing the API, or read from a file, Google or Gemini | Pydantic `BaseModel` | `app/schemas/` |
| An input to a core component or provider | Pydantic `BaseModel` with `frozen=True` and `extra="forbid"` | Next to that component |
| Something our own code calculates | Plain `@dataclass(frozen=True)` | Next to the code that creates it |

- Pydantic is always `BaseModel`. Don't use `pydantic.dataclasses`, so `@dataclass` always means a plain value our own code calculated.
- Writing checks in `__post_init__` is a sign the class should be Pydantic.
- Don't add value rules to results such as `Plan`. `PlanValidator` has to receive a faulty plan to report it.

## Using Pydantic models for any fixed data contracts (e.g., request/response schemas, config files, or provider responses)

Pydantic models are used for data validation and serialization. They should be defined in `app/schemas/` and used consistently across the backend. You can also use field validators if you need some custom logic for validation. If there are some places where it does more bad then good let me know and we can discuss it. The main point is to have a single source of truth for data contracts and avoid duplicating validation logic across the codebase.
