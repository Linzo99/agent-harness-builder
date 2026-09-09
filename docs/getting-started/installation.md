# Installation

> For developers and system administrators preparing the host environment.

This document details system prerequisites, runtime dependencies, and toolchain configurations necessary to run the Agent Builder backend and compile tenant WebAssembly tools.

## Prerequisites

| Requirement | Minimum Version | Source / Citation | Purpose |
|---|---|---|---|
| Python | 3.11+ | `pyproject.toml:7` | Backend server runtime and dependencies. |
| uv | Latest | `README.md:79` | Fast Python package and environment manager. |
| Rust & Cargo | Stable | `README.md:79` | Compiling tenant tools into WebAssembly. |
| wasm32-wasip1 | Target installed | `scripts/build_customer_tool.sh:22` | WASI compilation target for sandboxed execution. |
| Supabase / Postgres | Postgres 15+ | `README.md:70` | Primary data store with pgvector, pg_cron, and pg_net. |

## Step-by-Step Installation

### 1. Clone the Repository

```bash
git clone https://github.com/Linzo99/agent-builder.git
cd agent-builder
```

### 2. Install Python Dependencies

Use `uv` to create a virtual environment and synchronize dependencies:

```bash
uv sync
```

To include development and testing dependencies:

```bash
uv sync --extra dev
```

### 3. Install Rust and WASI Target

If you plan to compile or edit tenant tools locally:

```bash
# Install Rust toolchain via rustup if not already present
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh

# Add the WASI target
rustup target add wasm32-wasip1
```

### 4. Set Up Supabase Database

1. Create a Supabase project.
2. Open the Supabase SQL Editor and execute the SQL scripts located in `supabase/` in sequential order:
   - `supabase/01_tables.sql` (`supabase/01_tables.sql:1-210`)
   - `supabase/02_views.sql` (`supabase/02_views.sql:1-12`)
   - `supabase/03_functions.sql` (`supabase/03_functions.sql:1-118`)
   - `supabase/04_policies.sql` (`supabase/04_policies.sql:1-123`)
   - `supabase/05_cron.sql` (`supabase/05_cron.sql:1-49`)

## Verification

Verify that your Python environment is functional by checking the test runner:

```bash
uv run pytest -q
```
