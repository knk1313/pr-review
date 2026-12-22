# Default review lenses

Used when the repository has no `REVIEW.md`. Go through every lens over the whole diff.

- design: whether the change belongs here and fits how the parts interact
- functionality: whether it does what was intended, including edge cases, failures, and concurrency
- complexity: whether it is harder to read or more general than the need
- tests: whether tests cover the changed behavior and would fail if it broke
- naming: whether names say what the thing is or does
- comments: whether comments follow the repository rule and are still true
- style: whether it follows the style guide of the repository, leaving out what a linter or formatter would catch
- consistency: whether it matches the surrounding code and conventions
- documentation: whether documents that describe the changed behavior were updated
- dependencies: whether a new or changed dependency is needed, maintained, and pinned
- security (brief): whether it opens an obvious hole, such as injection, a leaked secret, or a missing permission check
