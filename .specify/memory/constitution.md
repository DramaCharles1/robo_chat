<!--
Sync Impact Report (temporary; remove before commit)
- Version change: (unfilled template) → 1.0.0
- Modified principles: none renamed (initial adoption; all five principle slots filled)
- Added sections: Core Principles I-V, Technical Constraints, Development Workflow & Quality
  Gates, Governance
- Removed sections: none
- Deferred TODOs: none. Ratification date set to the date of initial adoption (2026-12-10).
  Implementation language/stack intentionally not mandated; to be set by the first feature plan.
-->
# robo_chat Constitution

## Core Principles

### I. Thin Bridge Between Chat and Agent
robo_chat is a layer between a chat and an agent. Its sole responsibility is to translate,
route, and relay messages between the two sides.

- Chat-side concerns (transport, formatting, user identity) MUST be isolated from agent-side
  concerns (invocation, tool calls, responses) behind explicit interfaces.
- Business or reasoning logic that belongs to the agent MUST NOT be implemented in robo_chat.
- Chat-platform specifics MUST NOT leak into agent-facing code, and vice versa.

Rationale: a narrow, well-bounded layer lets either the chat or the agent be replaced without
rewriting the other.

### II. Documented Code (NON-NEGOTIABLE)
All code MUST be documented.

- Every public module, class, function, and configuration option MUST have a docstring or
  equivalent documentation describing purpose, inputs, outputs, and errors.
- Non-obvious logic MUST carry comments explaining why, not what.
- User-facing behavior (setup, configuration, message flow) MUST be described in the project
  README or docs, and updated in the same change that alters the behavior.
- A change that adds or modifies code without updating its documentation MUST NOT be merged.

Rationale: the layer sits between two independent systems; maintainers need clear contracts to
reason about it.

### III. Tested Code (NON-NEGOTIABLE)
All code MUST be tested.

- Every new or changed behavior MUST be accompanied by automated tests in the same change.
- Tests SHOULD be written before the implementation and MUST fail before the implementation
  makes them pass (Red-Green-Refactor).
- Bug fixes MUST include a regression test that fails without the fix.
- The full test suite MUST pass before any change is merged.

Rationale: without tests, regressions in message handling go unnoticed until users are affected.

### IV. Contract and Integration Testing at the Boundaries
The chat-side and agent-side interfaces are the project's critical contracts.

- Each boundary MUST have contract tests that verify the shape of messages exchanged.
- Chat and agent dependencies MUST be replaceable with fakes or mocks so unit tests run without
  network access or live services.
- End-to-end message flow (chat → robo_chat → agent → robo_chat → chat) MUST be covered by at
  least one integration test using test doubles.
- Any change to a boundary contract MUST update its contract tests and documentation.

Rationale: the layer's correctness is defined by how faithfully it honors both contracts.

### V. Simplicity and Observability
- Solutions MUST start with the simplest design that satisfies the requirement; added
  complexity MUST be justified in the plan (YAGNI).
- Message handling MUST emit structured logs sufficient to trace a message across the layer
  (correlation identifier, direction, outcome).
- Errors from either side MUST be surfaced explicitly and MUST NOT be silently swallowed.
- Secrets, tokens, and message content containing personal data MUST NOT be logged or
  committed.

Rationale: a relay layer is hard to debug without traceability, and mishandled failures or
secrets directly harm users.

## Technical Constraints

- The technology stack is not fixed by this constitution; it MUST be chosen and recorded in
  the feature plan, and the same stack MUST be used consistently unless an amendment or plan
  justification states otherwise.
- External credentials and endpoints MUST be provided through configuration or environment,
  never hard-coded.
- Inputs received from the chat and responses received from the agent MUST be treated as
  untrusted and validated at the boundary.

## Development Workflow & Quality Gates

- Work proceeds through the Spec Kit flow: specify, plan, tasks, implement.
- Every plan MUST include a Constitution Check against Principles I-V.
- A change is mergeable only when: tests pass, new and changed code is documented, and the
  reviewer has confirmed compliance with this constitution.
- Task lists MUST include test tasks and documentation tasks for each user story.

## Governance

This constitution supersedes other project practices. Where a conflict exists, the
constitution prevails.

- **Amendments**: proposed via a change to this file that states the rationale and any
  required follow-up changes to templates or documentation; approved through normal review.
- **Versioning**: semantic versioning. MAJOR for backward-incompatible principle removals or
  redefinitions; MINOR for new principles/sections or materially expanded guidance; PATCH for
  clarifications and wording fixes.
- **Compliance review**: every plan and pull request review MUST verify compliance with the
  principles above. Violations MUST be fixed or explicitly justified in the plan's complexity
  tracking.

**Version**: 1.0.0 | **Ratified**: 2026-12-10 | **Last Amended**: 2026-12-10
