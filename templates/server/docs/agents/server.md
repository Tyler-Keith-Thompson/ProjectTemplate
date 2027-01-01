# The server

`App` is a library so tests can reach it; the executable only calls `configure(_:)` and serves.

- Routes live in `Sources/App/Routes.swift`, registered from `configure(_:)`. Tests use
  VaporTesting: `withApp(configure: configure) { app in try await app.testing().test(...) }`, so
  each test runs the production configuration on an application of its own, without a port.
- Configuration comes from the environment (`Environment.get`), never from files baked into the
  image. Production refuses to start when something it needs is missing rather than fall back.
<!-- database:begin -->
- The database is SQLite through Fluent: the file at `DATABASE_PATH`, else memory, which each
  test's application gets a fresh one of. Add a migration for every schema change, after the
  existing ones in `configure(_:)`; never edit one that has shipped. Fluent requires its models
  to be classes (`final class …: Model, @unchecked Sendable`); keep them internal to `App`.
<!-- database:end -->
- The Docker image builds with SwiftPM from `Package.swift`, pinned by `swift/Package.resolved`
  (the same pins Bazel uses), so `just spm` must build too.
- `LoadTests/load.js` calls every route; add a request and a `check` there with each new route.
  Its thresholds (error rate, p95 and p99 latency) are the pass mark, and `just load` exits
  non-zero when one fails. Run it after a change to a hot route or to the image.
<!-- database:begin -->
  It starts the image on a throwaway database. Point `BASE_URL` at a deployed server only on
  purpose: the test writes greetings to whatever database it reaches.
<!-- database:end -->
<!-- fly:begin -->
- Every push to `main` deploys to Fly.io once CI passes (`deploy` in `Release.yml`). Run <!-- ci:line -->
  `just docker` before pushing a change to the image, its entry point or `fly.toml`. <!-- ci:line -->
- `just deploy` deploys this checkout to Fly.io; nothing deploys on push. Run `just docker` <!-- !ci:line -->
  before deploying a change to the image, its entry point or `fly.toml`. <!-- !ci:line -->
<!-- database:begin -->
- SQLite lives on one machine's volume, so the app runs on one machine (`--ha=false`). Don't
  scale it out.
<!-- database:end -->
<!-- litestream:begin -->
- Litestream (`litestream.yml`) replicates every write to B2 and the entry point restores the
  database on an empty volume. The replica is the backup: a migration that drops data drops it
  there too.
<!-- litestream:end -->
<!-- fly:end -->
