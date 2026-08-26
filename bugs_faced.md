# Bugs Faced & Fixed — repo-intel W1

A running log of real bugs hit during Week 1 tree ingestion. Each entry has: symptom, root cause, fix, lines/files. This file is NOT a TODO — it's a record. Append-only; new bugs go at the bottom.

---

## BUG-005 — `repos_route` returns `[]` forever (logic error)

**Symptom:** GET `/octocat/` returned `[]` even though `get_repoFileTree` clearly computed grouped data (visible in prints).

**Root cause:** The loop body computed `grouped = get_repoFileTree(...)` and then dropped it on the floor. The accumulator `result = []` was initialized but never appended to. The TODO comment `# TODO: flatten or restructure grouped into result as needed` was left unresolved.

**Fix:** Replace the TODO with an explicit append: `result.append({"name": repo_name, "owner": repo_owner, "full_name": repo_fullname, "fork": repo_fork, "tree": grouped})`.

**Lesson:** An accumulator pattern without the accumulate is a silent no-op. If you initialize `result = []` and there's no `result.append(...)` anywhere, something is missing.

**Files:** `main.py` lines 163-170

---

## BUG-006 — Empty repo → HTTP 409 → crash (pending fix)

**Symptom:** GET `/Ben160804/Chatify` → `requests.exceptions.HTTPError: 409 Client Error: Conflict for url: https://api.github.com/repos/Ben160804/ResQ/commits`.

**Root cause:** `Ben160804/ResQ` is an empty repo (zero commits). GitHub's `/repos/.../commits` endpoint returns 409 Conflict for empty repos. `retrieve_SHA` calls `raise_for_status()` which throws on any 4xx/5xx, crashing the whole request.

**Why it matters:** A single user with an empty repo (common for new accounts, forks, or skeleton projects) will break the entire cataloging response. Same class of bug as "one bad apple spoils the batch."

**Fix (planned):** Catch `requests.HTTPError` in the loop body, record the error in the result entry (`{"error": "409: empty repo"}`), and `continue`. Client receives partial success + explicit error entries instead of a total 500.

**Status:** fixed.

**Files:** `main.py` lines 156-162, `retrieve_SHA` lines 100-112

---

## BUG-007 — `/favicon.ico` crashes the route (fixed)

**Symptom:** `requests.exceptions.HTTPError: 404 Client Error: Not Found for url: https://api.github.com/users/favicon.ico/repos`.

**Root cause:** Browsers auto-request `/favicon.ico` for every page load. FastAPI redirects `/favicon.ico` → `/favicon.ico/` (307), which matches `/{username}/` with `username="favicon.ico"`. Then `get_repos("favicon.ico", 1)` hits GitHub's API → 404 → crash.

**Fix:** Added `@app.get("/favicon.ico")` returning `Response(status_code=204)` BEFORE the dynamic route so favicon requests never reach `repos_route`.

**Files:** `main.py` lines 180-182
