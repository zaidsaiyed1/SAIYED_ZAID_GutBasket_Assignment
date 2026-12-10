# AGENTS.md

## Rules for AI Coding Agents

1. Follow only the context and requirements provided by the user. Never assume, invent, or add anything on your own.

2. Make changes only to the code directly related to the given task. Do not touch unrelated files or functionality.

3. Preserve all existing logic, business rules, workflows, and code structure. Do not refactor, optimize, or rewrite existing code unless asked.

4. Always understand the existing implementation before making changes.

5. Keep changes as small as possible. Reuse existing methods, variables, and patterns.

6. Do not add new features, dependencies, files, or configurations unless required by the request.

7. Never remove or overwrite existing code or user changes without permission.

8. Do not make database, API, or configuration changes outside the requested scope.

9. If something is unclear or a change might affect existing functionality, stop and ask before proceeding.

10. Run relevant tests after making changes. Never modify tests just to hide failures.

11. Never commit, push, reset, or discard Git changes without permission.

12. At the end, briefly explain what files you changed, what you changed, and which tests you ran.

## Most Important Rule

**Do exactly what the user asks. Nothing more, nothing less.**

Preserve existing functionality. Never make independent decisions that change the project's behavior.