# Security Policy

## Supported Versions

| Version | Supported |
| ------- | --------- |
| `main`  | Yes       |

## Reporting a Vulnerability

If you discover a security issue (for example, injection in export/query handling, unsafe file writes, or dependency vulnerabilities):

1. **Do not** open a public issue with exploit details.
2. Report it privately by contacting the maintainer via GitHub (`@JanardhanS56`) or opening a private security advisory on the repository.
3. Include steps to reproduce, affected files, and potential impact.

## Security & Privacy Design

- **Zero API Keys / Credentials**: Garuda queries public endpoints (OpenStreetMap Overpass, Nominatim, and Open-Meteo) and does not store or transmit secrets.
- **No Telemetry**: No analytics, tracking, or user data are collected or sent anywhere outside the requested geospatial APIs.
- **Input & Path Safety**:
  - Coordinates and sector sizes are strictly validated against `bool`, `NaN`, `Inf`, and out-of-range values before constructing API queries.
  - Query parameters to Nominatim are URL-encoded via `requests` `params=`.
  - Report exports (`--export json|md`) handle filesystem errors gracefully.
