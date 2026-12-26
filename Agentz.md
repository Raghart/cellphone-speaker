# Agentz.md — Code conventions and preferences

Personal guide of preferences for writing code. It is portable across projects: if the project has its own `AGENTS.md` (or agent documentation), that file takes precedence for project-specific matters, and this one summarizes my general preferences.

## Decisions and scope

- **Ask before assuming:** if a relevant question about scope, design, architecture, or behavior comes up while implementing a task, tell the user, raise the question, and wait for their answer.
  
- **Small, focused changes:** one task per change; avoid unrelated refactors.

- **Short, simple solutions:** prefer the most direct solution that satisfies the requirement. Avoid overengineering, premature abstractions, speculative code, and "clever" solutions.

- **Readability first:** clear code over tricks.

- **Follow the existing style:** respect the naming, structure, patterns, and conventions of the language, framework, and project.

- **No dead code or duplication:** remove unused code and extract repeated logic. Shared constants, configuration, and rules live in a single place (source of truth).

- **Do not edit generated files by hand:** change the source and regenerate.

## Modules and architecture

- **Modular code:** separate by responsibility (protocol, network, audio, UI, persistence, etc.). Each module groups the logic for its responsibility and exposes a clear interface.

- **Minimal entry point:** `main` (or equivalent) only orchestrates modules; it must not contain business logic.

- **Avoid monolithic files:** if a responsibility grows, split it into a new module.

- **Explicit configuration:** do not hardcode IPs, paths, URLs, or secrets; use arguments, environment variables, or the stack's configuration mechanism.

- **Justified dependencies:** prefer the standard library or what is already in use; justify every new dependency.

## Errors, resources, and concurrency

- **Explicit errors:** do not silence exceptions; catch only what you know how to handle. In Dart/Kotlin, avoid `!`/`!!` unless it is safe.

- **No silent fallbacks:** if a requirement is mandatory, make it fail explicitly with a clear message instead of degrading without warning.

- **Safe visible errors:** messages for end users must be clear and actionable; never interpolate exceptions, `toString()`, stack traces, plugin names, codes, or internal technical details. Technical details go only to logs or internal diagnostic fields.

- **Resources:** close sockets, files, streams, and subscriptions (`with`, `try/finally`, `dispose`). Do not assume that external or network operations deliver or complete everything.

- **Concurrency:** respect the lifecycle, do not block the main thread, and, in Python or other environments, protect shared state and close threads/streams. Handle with care asynchronous operations that finish after closing or releasing resources.

## Testing and verification

- Add or update tests when you change logic.

- If there is no infrastructure to test something, say so instead of inventing it or faking coverage.

- Run the linter, the analyzer, and the relevant tests after every change. If you touched a shared source or a generator, also run its tests and the synchronization check.

- Do not add golden/image tests or automated comparisons to chase visual fidelity to designs (Figma or others): the design is a guide, not a pixel-perfect contract, and it is adjusted directly in the UI when needed.

- Unit tests must be able to run in isolation, with doubles/mocks for hardware, audio, network, or external services.

## Documentation and language

- Update the README or main documentation in the same change when behavior, architecture, protocol, or requirements vary.
  
- Update the agent/structure documentation when files, responsibilities, or workflows change.

- Keep documentation brief and up to date; avoid duplicating the same information across several files.

- **Language:** comments, documentation, and communication with the user in Spanish. Text visible to the end user goes in English unless the project already uses another language; do not mix languages within the same app.

- **Personal files:** do not touch `TODO.md` or equivalent user files unless explicitly asked.
