# Web Mutation Latency

Every new or materially changed user action that changes server-side or shared state is latency-benchmarked by default.
This includes creates, edits, deletes, promotions, toggles, reorders, imports, and administrative actions. The benchmark
travels with the implementation and is part of its review evidence.

## What To Measure

Start the clock when the client dispatches the mutation. Stop it only when the action's new canonical state is visible
through the same read model the UI trusts. Include the mutation response, follow-up reads, polling, aggregation, and any
page or component refresh. Report warm p50 and p95 over multiple samples; distinguish a cold-start result when it matters.
Keep response latency as a diagnostic sub-measure, but do not substitute it for visible-state latency.

The verifier must wait for a signal unique to the new state. A per-sample nonce is the default: send it with the synthetic
mutation and require the canonical read path to return that exact nonce. A selector, status, or value that the old state
already satisfied can finish early and produce a false fast result.

## Safe Benchmark Contract

- Use an isolated synthetic record or benchmark namespace that is safe to overwrite repeatedly.
- Do not benchmark against owner data, an irreversible action, billing, messaging, or another external side effect.
- Clean up synthetic state or make it bounded and self-replacing.
- Keep credentials and local endpoints in gitignored configuration.
- Record the sample count, environment, p50, p95, and baseline or comparison in review evidence.

Tachometer implements this contract with named `[[mutations]]` entries and
`tachometer service-latency mutation --mutation <name> --manifest <profile.toml>`. It substitutes a fresh
`${TACHOMETER_NONCE}` into every request, waits for that nonce through the configured verification path, and retains
response and visible-state percentiles locally. A configuration is rejected unless it explicitly says `safe = true`.

## Design Guidance

Prefer mutation responses that return the canonical changed object and let the client patch only the affected component.
Avoid recomputing unrelated aggregates, serial downstream lookups, and full-page reloads when a targeted read or returned
object can establish the new state. Do not trade correctness for speed: if work must be asynchronous, return an operation
identifier and measure until the canonical read model reports completion.

An exemption is exceptional. When a representative safe mutation cannot be constructed, the pull request explains why,
benchmarks the closest safe proxy, and identifies the unmeasured portion. “The endpoint changes data” is not by itself an
exemption; the expected solution is an isolated synthetic fixture.
