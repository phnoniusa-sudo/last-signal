# last-signal

## Run

```bash
pip install -r requirements.txt
uvicorn main:app --host 127.0.0.1 --port 8080
```

`GET /` serves the public landing page. `GET /v1/pricing` and `POST /v1/pricing/quote` are public. Subscription routes
require a Bearer JWT (`admin`, `customer`, or `read_only`). There is no public
registration or token-minting endpoint.

Optional environment variables:

- `DATABASE_URL` — Postgres URL (for example `postgresql+psycopg2://user:pass@host:5432/dbname`). If unset, the app uses SQLite at `/tmp/lastsignal.db` and creates the schema on startup.
- `JWT_SECRET` — 32+ character secret used to verify JWTs. If unset, an ephemeral secret is generated for this process only (tokens will not survive a restart).
