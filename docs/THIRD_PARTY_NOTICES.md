# Third-Party Notices

Generated 2026-12-30 from the locked Python environment (apps/api) and apps/web/package.json. Python licences are taken from distribution metadata (License-Expression/License where present); consult each project for authoritative terms. PyMuPDF is deliberately NOT a dependency (AGPL/commercial — ADR-0002).

## Python dependencies (apps/api)

| Package | Version | License (metadata) |
|---|---|---|
| aiosqlite | 0.22.1 | see package |
| alembic | 1.20.1 | MIT |
| annotated-doc | 0.0.7 | MIT |
| annotated-types | 0.9.0 | MIT |
| anyio | 4.17.0 | MIT |
| argon2-cffi | 25.1.0 | MIT |
| argon2-cffi-bindings | 26.2.0 | MIT |
| asyncpg | 0.32.0 | Apache-2.0 |
| attrs | 26.1.0 | MIT |
| beautifulsoup4 | 4.15.0 | MIT License |
| certifi | 2026.11.20 | MPL-2.0 |
| cffi | 2.1.1 | MIT-0 |
| click | 8.5.1 | BSD-3-Clause |
| colorama | 0.4.6 | see package |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause |
| dnspython | 2.9.2 | ISC |
| email-validator | 2.4.0 | Unlicense |
| fastapi | 0.170.4 | MIT |
| greenlet | 3.5.6 | MIT AND PSF-2.0 |
| grpcio | 1.86.1 | Apache-2.0 |
| h11 | 0.16.0 | MIT |
| h2 | 4.4.1 | MIT |
| hpack | 4.2.0 | MIT |
| httpcore | 1.0.9 | BSD-3-Clause |
| httptools | 0.9.0 | MIT |
| httpx | 0.29.0 | BSD-3-Clause |
| httpx-sse | 0.4.3 | MIT |
| hyperframe | 6.2.1 | MIT |
| idna | 3.22 | BSD-3-Clause |
| iniconfig | 2.3.1 | MIT |
| jsonschema | 4.26.0 | MIT |
| jsonschema-specifications | 2025.9.1 | MIT |
| Mako | 1.4.3 | MIT |
| MarkupSafe | 3.0.4 | BSD-3-Clause |
| mcp | 1.30.0 | MIT |
| nexus-rpc | 1.6.0 | MIT |
| numpy | 2.6.0 | BSD-3-Clause AND 0BSD AND MIT AND CC0-1.0 |
| opentelemetry-api | 1.46.2 | Apache-2.0 |
| opentelemetry-sdk | 1.46.2 | Apache-2.0 |
| opentelemetry-semantic-conventions | 0.67b2 | Apache-2.0 |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause |
| pluggy | 1.7.0 | MIT |
| portalocker | 4.5.0 | BSD-3-Clause |
| protobuf | 7.37.1 | BSD-3-Clause |
| pycparser | 3.12 | BSD-3-Clause |
| pydantic | 2.14.4 | MIT |
| pydantic-settings | 2.16.4 | MIT |
| pydantic_core | 2.50.5 | MIT |
| Pygments | 2.21.1 | BSD-2-Clause |
| PyJWT | 2.15.1 | MIT |
| pypdf | 7.4.2 | BSD-3-Clause |
| pytest | 9.2.0 | MIT |
| pytest-asyncio | 1.5.0 | Apache-2.0 |
| python-dotenv | 1.2.5 | BSD-3-Clause |
| python-multipart | 0.0.37 | Apache-2.0 |
| pywin32 | 312 | PSF |
| PyYAML | 6.0.5 | MIT |
| qdrant-client | 1.21.0 | Apache-2.0 |
| redis | 8.2.1 | MIT |
| referencing | 0.37.0 | MIT |
| rpds-py | 2026.12.2 | MIT |
| soupsieve | 4.1.6 | MIT |
| SQLAlchemy | 2.1.10 | MIT |
| sse-starlette | 5.0.0 | BSD-3-Clause |
| starlette | 1.11.2 | BSD-3-Clause |
| temporalio | 1.38.0 | MIT |
| types-protobuf | 7.37.0.20261227 | Apache-2.0 |
| typing-inspection | 0.4.5 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| urllib3 | 2.8.1 | MIT |
| uvicorn | 0.58.0 | BSD-3-Clause |
| watchfiles | 1.3.0 | MIT |
| websockets | 17.4 | BSD-3-Clause |

## Frontend direct dependencies (apps/web/package.json)

| Package | Constraint |
|---|---|
| next (dependencies) | ^15.3.0 |
| react (dependencies) | ^19.1.0 |
| react-dom (dependencies) | ^19.1.0 |
| @types/node (devDependencies) | ^22.15.0 |
| @types/react (devDependencies) | ^19.1.0 |
| @types/react-dom (devDependencies) | ^19.1.0 |
| typescript (devDependencies) | ^5.8.0 |

Transitive frontend dependencies are pinned in apps/web/package-lock.json (Next.js, React — MIT).

## Services / external APIs (not bundled)

- PostgreSQL, Qdrant, Redis, Temporal, Arize Phoenix: deployed as official container images; see their respective licences.
- WhatsApp Business Platform (Meta), Botpress, Voiceflow, hosted LLM/embedding APIs: external services used via API; no code or assets vendored.
- Optional extras not installed by default: docling (MIT), fastembed (Apache-2.0 ecosystem), pydantic-ai (MIT).
