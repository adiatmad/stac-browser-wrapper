# Plan: OAM uploader-aware duplicate checks

## Design

Use the uploader API's external-ID lookup as the authoritative first check. The API returns the OAM upload UUID as `item_id` when status is `Succeeded`. A 404 is not proof that the ID is unused: the public route intentionally hides non-succeeded uploads from non-owners. If lookup does not confirm a result, use the existing bounded STAC bbox search and compare `properties.oam:external_id` exactly, then retain exact Item ID and spatial-overlap fallbacks.

An ambiguous lookup 404 or lookup transport/server failure must remain a warning state. It must not trigger the current green "Ready for submission" UI.

## Risks and mitigations

- **Hidden active uploads:** explicitly treat public 404 as inconclusive.
- **Lookup service outage:** continue catalogue checks, but retain an inconclusive status if no published match is found.
- **Identifier confusion:** test the source external ID separately from the uploader-generated STAC Item ID.
- **Redirects:** use a fixed HTTPS HOTOSM endpoint, query parameters, timeout, and disabled redirects.
- **Architecture drift:** keep the change in app.py and the existing AST-based unit test pattern.
