# Engineering workflow for this repository

This project uses an evidence-first workflow for AI-assisted changes.

## Delivery loop

**define the job → collect the evidence → parse the docs → save the memory → compress the context → run the code safely → watch what changes → ship the output**

### 1. Define the job
- State the user outcome and the smallest useful scope.
- Record explicit non-goals.
- Do not turn a request into a larger product without evidence.

### 2. Collect the evidence
- Inspect the current repository before proposing edits.
- For OAM behavior, verify against the current HOTOSM/OpenAerialMap code or documentation.
- For raster behavior, prefer real GDAL output and real imagery test cases over assumptions.
- Mark uncertain behavior as uncertain; never present an inference as a verified requirement.

### 3. Parse the docs
- Extract only the rules that affect the current task.
- Prefer authoritative upstream behavior over generic GIS conventions when the goal is OAM compatibility.
- Keep source URLs/paths in the feature notes when a decision depends on them.

### 4. Save the memory
- Keep durable decisions in the feature specification and task notes.
- Record important constraints, rejected approaches, and unresolved questions.
- Do not rely on chat history as the only record of an implementation decision.

### 5. Compress the context
Before implementation, reduce the task to:
- outcome
- acceptance criteria
- evidence
- constraints
- current files
- test cases
- open risks

Avoid copying large unrelated files or logs into prompts/work items.

### 6. Run code safely
- Work on a feature branch.
- Prefer small, reviewable commits.
- Never overwrite user imagery in generated GDAL commands.
- Never invent CRS information.
- Validate generated commands before presenting them as ready to run.
- Keep local-only imagery workflows local; do not upload source imagery merely for validation.

### 7. Watch what changes
After implementation:
- inspect the diff
- run focused tests
- test the real workflow where possible
- compare behavior before/after
- investigate failures instead of masking them

A successful code write is not evidence that the feature works.

### 8. Ship the output
A feature is not done until:
- acceptance criteria are checked
- tests or manual verification are recorded
- known limitations are documented
- user-facing instructions are accurate
- no unsupported claims such as “guaranteed OAM upload” are made

## Anti-slop delivery gate

Use the anti-slop principle as a filter, not a visual style guide:
- no invented facts, metrics, screenshots, success claims, or requirements
- no decorative UI added without a user/job reason
- no generic explanatory copy when a concrete instruction is possible
- no duplicate abstractions when an existing project helper is sufficient
- no large refactor when a focused change solves the stated problem
- every new UI element must have a job and a testable state

For UI work, perform a final human-oriented pass for clarity, keyboard/focus behavior, error states, empty states, and mobile/reflow behavior where applicable.

## Spec Kit alignment

For non-trivial features, follow this sequence:

1. specify — define the user outcome and acceptance criteria
2. clarify — resolve material ambiguity
3. plan — choose the smallest architecture consistent with evidence
4. checklist — define verification gates
5. tasks — break implementation into small executable units
6. analyze — check consistency and risks before coding
7. implement — make the smallest safe change
8. converge — verify the delivered behavior against the specification

For small maintenance changes, use the same principles without creating ceremony that adds no value.

## Superpowers-inspired execution layer

Use this layer to make the existing evidence-first and Spec Kit workflow more executable. It complements the rules above; it does not replace them, add an application/runtime dependency, or require ceremony for trivial edits.

### Before implementation
- Inspect repository state, applicable instructions, relevant code/tests, and current failures before asking questions or editing.
- State the job, acceptance criteria, constraints, and non-goals. Ask one focused question only when a material decision cannot be resolved from repository evidence.
- For substantial or behavior-changing work, compare meaningful implementation options, recommend the smallest sound option, and record the approved design plus a short, testable plan in the relevant spec/tasks.
- Analyze the plan against existing architecture, safety invariants, and acceptance criteria before coding.

### Implementation and debugging
- Prefer test-first red/green/refactor: add or update a focused failing test, make the smallest change that passes, then refactor while keeping tests green. Do not manufacture a failing test when a useful regression test is not feasible; state why and use the strongest available verification.
- For failures, reproduce first, inspect the earliest relevant error and trace the root cause. Form and test one evidence-based hypothesis at a time; do not mask errors, weaken valid assertions, or change tests merely to obtain a green run.
- Keep changes small and independently verifiable. Use parallel work only for genuinely independent tasks with clear file boundaries and integrate/review their outputs before relying on them.
- Follow repository-specific safety rules, including local-first imagery handling and explicit user-controlled OAM publication.

### Review and convergence
- Review the complete diff for scope, accidental deletions, duplicated abstractions, secrets, destructive side effects, and mismatch with the approved spec.
- Run focused tests after each meaningful change, then the relevant full test suite and available real-workflow checks. Inspect actual exit status/logs; a successful edit or an unrelated green workflow is not proof.
- Separate automated-test evidence from deployment, browser, real-service, and real-imagery acceptance. Mark inaccessible checks as blocked/unverified and identify the exact evidence needed.
- Complete both a spec-compliance review (every acceptance criterion and invariant) and a code-quality/safety review before declaring done. Record remaining limitations and the next concrete action.

### Method and tool boundaries
- Apply these practices through the supported instructions/skills of the active coding environment when available; do not assume a particular skill installer or add Superpowers as a runtime package.
- Keep Spec Kit as the repository's durable source of scope, decisions, and acceptance criteria; use this execution layer for disciplined implementation, debugging, and review. Anti-Slop and Loop & Graph remain delivery gates.

## Agency Agents specialist routing

Use the upstream Agency Agents catalog as an optional set of task-specific perspectives, not as a second mandatory process or a claim of autonomous execution. Activate only the roles that address the current risk; do not run every specialist on every change. Keep Spec Kit as the durable source of requirements and acceptance criteria, Superpowers as the execution discipline, and Anti-Slop plus Loop & Graph as delivery gates.

### Routing rules

- **Product Manager** — For a new feature, unclear user problem, or materially ambiguous success criteria. Produce a concise problem statement, user outcome, measurable acceptance criteria, scope, and non-goals. Source: https://github.com/msitarzewski/agency-agents/blob/main/product/product-manager.md
- **Minimal Change Engineer** — For bug fixes, maintenance, or risk of unrelated refactoring. Prefer the smallest justified diff; record useful out-of-scope improvements separately instead of sneaking them into the patch. Source: https://github.com/msitarzewski/agency-agents/blob/main/engineering/engineering-minimal-change-engineer.md
- **Code Reviewer** — For behavior-changing code and pre-delivery review. Return one complete, prioritized set of actionable findings about correctness, regressions, maintainability, security, and test coverage; do not spend review effort on stylistic preferences already enforced by tools. Source: https://github.com/msitarzewski/agency-agents/blob/main/engineering/engineering-code-reviewer.md
- **AI-Generated Code Security Auditor** — For credentials, authentication/authorization, untrusted input, external integrations, sensitive data, or security-relevant dependency/configuration changes. Tie each finding to concrete code/evidence, impact, and remediation. Do not invent vulnerabilities or pad findings to meet a quota. Source: https://github.com/msitarzewski/agency-agents/blob/main/security/security-ai-generated-code-auditor.md
- **Evidence Collector / Reality Checker** — For acceptance and release readiness. Map requirements to appropriate evidence, report reproducible deviations, state what was actually tested, and list remaining unverified/blocked checks. Combine both perspectives in one verification pass unless separate evidence collection and certification are genuinely needed. Sources: https://github.com/msitarzewski/agency-agents/blob/main/testing/testing-evidence-collector.md and https://github.com/msitarzewski/agency-agents/blob/main/testing/testing-reality-checker.md

### Boundaries and non-duplication

- These links are references to upstream guidance; this repository does not vendor or copy full persona prompts, install the whole catalog, add an agent runtime, or imply these personas are installed in every coding environment.
- Do not duplicate Spec Kit specifications/tasks, Superpowers design/test/debug/review steps, or existing CI. A specialist perspective should improve the relevant existing step, not create a parallel checklist by default.
- Keep test-first implementation, root-cause debugging, full-diff review, and verification-before-completion from the Superpowers-inspired layer in force.
- Security reviews must be proportional to the change and evidence-based. QA screenshots may prove appearance, but behavior needs assertions, recorded outcomes, or reproducible steps too.
- Keep the single-file hosted app contract, local-first imagery processing, preservation of local data, and explicit user-controlled OAM publication unchanged.
- Treat automated CI, live Streamlit startup, browser acceptance, external-service behavior, and real-imagery results as distinct evidence categories. Never infer one from another.


## Ponytail minimal-change discipline

Apply Ponytail's smallest-complete-change rule alongside this repository's existing workflow; it does not replace or weaken the repository-specific requirements above.

- Read the affected code and trace callers, tests, fixtures, configuration, and exports before editing.
- Prefer existing project helpers and patterns, then standard-library or native platform features, then already-installed dependencies. Add no abstraction, dependency, option, or configuration without a demonstrated need.
- Make the smallest complete change, not merely the smallest diff: preserve required validation, security, accessibility, error handling, and data-loss protections.
- Add a focused test or assert-based self-check for new non-trivial logic and bug fixes. Never weaken a valid test to make a change pass.
- Review the complete diff and verify the relevant behavior. Report what was not checked and any remaining risk.
- Mark deliberate shortcuts as `shortcut: <the limit>, <when to upgrade>`.

Use the full Ponytail Skill at `.agents/skills/ponytail/SKILL.md` when the active agent supports project Skills. Existing Spec Kit, Anti-Slop, Superpowers/Loop & Graph, and repository-specific rules remain in force.


## Additional installed engineering Skills

Selected Matt Pocock engineering Skills live under `.agents/skills/`. Load the relevant Skill when its task matches: `grill-with-docs` / `grilling` for design clarification; `to-spec` and `to-tickets` for substantial work; `implement` and `tdd` for test-first implementation; `diagnosing-bugs` for anything broken, failing or slow (build a test that fails first); `code-review` for review; `improve-codebase-architecture` only when the owner asks for it; `domain-modeling` and `codebase-design` for domain language and module design; `retro` for post-work environment improvements.

These Skills complement, not replace, this repository's instructions, accepted specifications, and safety constraints. Preserve Spec Kit, Anti-Slop, Loop & Graph Engineering, and Ponytail. Where guidance overlaps, follow explicit repository constraints and the accepted spec. Ponytail's smallest-complete-change principle must never weaken tests, security, validation, or required verification. Invoke user-directed workflows only when requested; apply model-invoked guidance when relevant. If the active coding agent cannot load a Skill, follow its installed instructions where available and state the limitation rather than claiming it was invoked.

## Modern Web Guidance — mandatory for relevant web work

Use [Google Chrome Modern Web Guidance](https://github.com/GoogleChrome/modern-web-guidance) as the source of current web-platform implementation guidance. This requirement applies to every coding agent working in this repository, including agents that do not have a dedicated plugin integration.

### When to use it
Before designing or changing browser-facing UI or client-side behavior, including HTML, CSS, DOM, browser APIs, responsive layout, animation, forms and validation, accessibility, performance/Core Web Vitals, web security, dates/time zones, and web components:
1. Search the relevant capability first:
   `npx -y modern-web-guidance@latest search "<focused 2–5 word action-oriented query>"`
2. Retrieve the best matching guide ID(s):
   `npx -y modern-web-guidance@latest retrieve "<guide-id>"`
3. Read and apply the relevant implementation rules, compatibility notes, and fallback requirements before coding.
4. Verify the changed implementation against the retrieved guidance and the repository's own acceptance criteria.

On Windows, use `npx.cmd` where required. If the environment blocks network access, request the necessary permission before execution. Do not claim the guidance was consulted if the commands did not run.

### Scope and guardrails
- Search first; never invent guide IDs or rely on remembered guide content. If the first search is weak, rephrase once; if no relevant guide exists, proceed without applying unrelated guidance.
- Follow the guide's browser-support and progressive-enhancement rules. Use required fallbacks for features that are not Baseline Widely available unless this project has an explicit browser-support policy.
- Do not adopt Origin Trial, volatile, or experimental features without explicit user approval.
- Adapt vanilla HTML/CSS/JS guidance to the repository's framework and architecture; do not add dependencies or refactor unrelated code merely to follow a guide.
- This is not required for backend-only work, SQL/ORM/API routes, Python/Go processing, GIS/data pipelines, CI/CD, Docker, Git operations, or trivial tooling/docs changes unless they affect browser-facing behavior.
- Preserve all existing repository instructions, specifications, security constraints, tests, and delivery gates. Modern Web Guidance supplements them; it does not override them.
- In the delivery response, include a concise **Modern Web Guidance** note naming the guide IDs actually retrieved and the material decisions they informed. If searched but no guide applied, say so briefly.
