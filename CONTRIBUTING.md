# Contributing

## Requirements

- Python 3.11+
- Stable Rust (for the core and CLI)
- Git

## Development setup

```bash
git clone https://github.com/Gonzaa21/flowreplay.git
cd flowreplay
cargo build
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e "./sdk[dev]"
```

## Before opening a pull request

```bash
cargo fmt --check
cargo clippy -- -D warnings
cargo test
pytest
```

## Guidelines

- One change per pull request, with a description of the problem and the solution.
- Include a test that fails without your change.
- Write commit messages in the imperative: `add field matching`.
- For scope or data-format changes, open an issue first.

## Reporting bugs

Use the issue template and include:

- OS and Python and Rust versions.
- Steps to reproduce.
- Expected and actual output.
- The trace file if possible, without sensitive data.

## Code of conduct

This project follows the [Contributor Covenant](CODE_OF_CONDUCT.md). By participating you agree to its terms.
