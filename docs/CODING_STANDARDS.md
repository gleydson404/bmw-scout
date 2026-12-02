# Coding Standards

These standards apply to every module in `bmw-scout`. Follow them consistently; they are
deliberately simple so that the codebase stays easy to review, test, and reason about.

## Type hints everywhere

- Every function and method must have complete type hints, including the return type.
- Always write `-> None` explicitly for functions that return nothing; never omit the return
  type.
- Annotate container element types, e.g. `list[str]`, `dict[str, float]`, `tuple[str, int]`,
  never bare `list`, `dict`, or `tuple`.
- Prefer built-in generics (`list[str]`) over `typing.List`, and `X | None` over
  `Optional[X]`.

## Pure business logic

- Write business logic as pure functions wherever possible.
- Pure functions must not rely on hidden state, module globals, or singletons.
- No I/O inside transformations: no HTTP calls, no file reads or writes, no logging setup,
  no clock reads, no sleeps.
- Identical input must always produce identical output; no randomness and no dependence on
  the current time inside transformation helpers.

## Isolate I/O at module boundaries

All side effects must live at the edges of the program, in dedicated modules:

- `bmw_client.py` — HTTP requests, retries, throttling.
- `cli.py` — argument parsing, orchestration, process exit codes.
- `logging_conf.py` — logging configuration.
- `csv_writer.py` — writing files to disk.

Everything downstream of these boundaries (extraction, feature mapping, scoring) must be pure
and independently testable.

## No runtime AI/LLM parsing

- No LLM or AI-based parsing at runtime.
- All extraction is deterministic Python operating directly on BMW's JSON structures.
- Field lookups, fallbacks, and normalisations must be explicit and covered by tests.

## KISS and DRY

- No complex class hierarchies; inheritance must not be used to model behaviour.
- Prefer small module-level functions and plain `dataclasses` for structured data.
- Do not repeat logic — factor shared helpers into one place.

## Config drives behaviour

- Config drives behaviour; never hardcode weights, filters, endpoints, or option codes in
  source code.
- Read tunables from the files in `config/`: `search.yaml`, `autoscout24.yaml`, and the scoring
  profiles.
- Any new option code, weight, filter, endpoint, or feature label belongs in YAML, not Python.

Structural constants are the exception, not a licence to hardcode tunables. The current code
intentionally hardcodes:

- the 69-column CSV order in `extract.py`;
- the six extracted feature names in `features.py` and `score.py`;
- the four feature names accepted by `require_features`;
- `source = "bmw"` in the BMW extractor;
- snapshot filename prefixes;
- the `autoscout24.yaml` filename used by `refresh_as24_snapshot`.

Changing any of those requires a code change plus tests. Do not add a new tunable as a Python
constant when it can live in YAML.

## CSV output rules

- CSV must be UTF-8 **with BOM** (`utf-8-sig`).
- Fields must be safely quoted when they contain delimiters, quotes, or newlines.
- Protect against spreadsheet formula injection: values beginning with `=`, `+`, `-`, `@`,
  tab, or carriage return must be prefixed/escaped so they are treated as text.
- Use `\r\n` line endings and a stable, documented column order.

## Tests are mandatory

- Tests are mandatory for extraction, feature mapping, scoring, config loading, and CSV
  writing.
- Tests must be deterministic (no network, no clock dependence, no randomness).
- Use local fixtures only — never hit BMW endpoints from tests.

## Tooling

- Use `ruff` for linting.
- Use `pytest` for tests.
- The canonical environment is Podman: `podman run --rm --entrypoint uv bmw-scout run pytest`
  and `... run ruff check .`.
- For fast local feedback the checked-in `uv` environment is equivalent:
  `uv run --extra dev pytest` and `uv run --extra dev ruff check .`.
- Do not rely on globally installed Python packages; pin dependencies through `pyproject.toml`
  and `uv.lock`.
