# Feature Specification: Resilient STAC Item Fetching

**Status:** Implemented on feature branch  
**Branch:** `feat/planet-disaster-catalog-navigation`

## Problem
Some public STAC Item JSON documents hosted by Planet's Source Cooperative endpoint respond more slowly than the previous 10-second request timeout. The crawler currently skips an Item after one failed request, which can leave users with incomplete discovery results and no actionable recovery path.

## Outcome
Make transient network and server failures recoverable, while keeping discovery bounded and making incomplete results explicit.

## Requirements
- Use separate connection and read timeouts suitable for a public object store.
- Retry transient connection/read timeouts and HTTP 429/5xx responses a bounded number of times with short exponential backoff.
- Do not retry permanent client errors or malformed JSON indefinitely.
- Record exhausted request failures during a crawl instead of emitting one warning per Item.
- Preserve partial successful results, but clearly label them as partial when one or more linked documents remain unavailable.
- Show the failed URLs and final error details in a disclosure, with a Retry discovery action that bypasses the cached crawl result.
- Preserve existing item/page safety caps and avoid parallel fan-out or new runtime dependencies.

## Acceptance criteria
1. A request that times out twice and succeeds on the third attempt returns parsed JSON.
2. An exhausted request is recorded with its URL, attempt count, and last error.
3. The crawler passes its failure collection to linked catalog and Item fetches.
4. Partial results remain visible and the user sees a retry action plus the affected URLs.
5. A retry performs a fresh crawl rather than returning the previous cached failure result.
6. Existing STAC parsing, item caps, and OAM handoff tests continue to pass.
