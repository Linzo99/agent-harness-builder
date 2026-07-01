# WhatsApp Agent Platform
#
# The image bundles BOTH:
#   • the Python runtime that serves the platform (FastAPI + wasmtime)
#   • the Rust + WASI toolchain, so customer tools can be compiled at runtime
#     (the builder agent writes Rust → cargo build --target wasm32-wasip1 → tools.wasm)
#
# If you never compile tools inside the container, you can drop the Rust layer
# and ship a much smaller image — wasmtime (a pip dep) is all that's needed to RUN .wasm.

FROM python:3.12-slim

# ── System deps ───────────────────────────────────────────────────────────────
RUN apt-get update && apt-get install -y --no-install-recommends \
        curl \
        build-essential \
        ca-certificates \
        git \
    && rm -rf /var/lib/apt/lists/*

# ── uv (Python package manager) ───────────────────────────────────────────────
RUN pip install --no-cache-dir uv

# ── Rust toolchain + WASI target ──────────────────────────────────────────────
ENV RUSTUP_HOME=/opt/rustup \
    CARGO_HOME=/opt/cargo \
    PATH=/opt/cargo/bin:$PATH
RUN curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs \
      | sh -s -- -y --no-modify-path --profile minimal --default-toolchain stable \
    && rustup target add wasm32-wasip1

# ── wasi-sdk: C toolchain for the wasm target ─────────────────────────────────
# Lets C-FFI crates (rusqlite/bundled SQLite, sha2, …) compile to wasm32-wasip1.
# build_customer_tool.sh auto-detects /opt/wasi-sdk and points cc-rs at it.
ENV WASI_SDK_PATH=/opt/wasi-sdk
RUN ARCH="$(dpkg --print-architecture)" \
    && case "$ARCH" in amd64) WA=x86_64 ;; arm64) WA=arm64 ;; *) WA="$ARCH" ;; esac \
    && curl -sL -o /tmp/wasi-sdk.tar.gz \
        "https://github.com/WebAssembly/wasi-sdk/releases/download/wasi-sdk-33/wasi-sdk-33.0-${WA}-linux.tar.gz" \
    && mkdir -p /opt/wasi-sdk \
    && tar xzf /tmp/wasi-sdk.tar.gz -C /opt/wasi-sdk --strip-components=1 \
    && rm /tmp/wasi-sdk.tar.gz

# ── Application ───────────────────────────────────────────────────────────────
WORKDIR /app

# Python deps first (better layer caching)
COPY pyproject.toml uv.lock ./
COPY app ./app
RUN uv sync --frozen

# Rest of the project (sdk, scripts, etc.)
COPY . .

# Pre-warm the Cargo registry cache by compiling tools_sdk.
# Downloads serde, serde_json into /opt/cargo/registry/ during image build
# so customer tool builds at runtime need no network access.
RUN cd tools_sdk \
    && cargo build --release --target wasm32-wasip1 \
    && rm -rf target

# Git identity for builder agent commits inside the container
RUN git config --global user.email "builder@platform" && \
    git config --global user.name "Builder Agent"

ENV ENVIRONMENT=production

EXPOSE 8000

CMD ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
