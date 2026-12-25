# Contributing to Garuda

Thank you for contributing to **Garuda** (`Get-Infra-Info`).

## Development Setup

1. Fork and clone the repository:
   ```bash
   git clone https://github.com/JanardhanS56/Get-Infra-Info.git
   cd Get-Infra-Info
   ```
2. Install dependencies (Python 3.9+):
   ```bash
   pip install -r requirements.txt
   ```
3. Verify the test suite passes before making changes:
   ```bash
   python -m unittest discover tests -v
   ```

## Guidelines

- **Keep changes focused**: Open an issue or reference an existing issue in your commit/PR.
- **No external network calls in unit tests**: Mock HTTP/API responses (`unittest.mock.patch`) so tests run offline and deterministically.
- **Validate inputs**: Ensure coordinate and sector-size edge cases (`bool`, `NaN`, `Inf`, `<= 0`, antimeridian bounds) are handled in `garuda/geo.py`.
- **Respect public APIs**: Keep `User-Agent` headers informative, use `garuda/apis/http_client.py` for session pooling and caching, and avoid flooding Nominatim (1 req/s limit).

## Submitting Changes

1. Create a feature or fix branch (`git checkout -b fix/short-description`).
2. Add or update unit tests in `tests/`.
3. Run `python -m unittest discover tests -v` and verify all tests pass.
4. Commit with a clear message and open a Pull Request.
