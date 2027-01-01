# Changelog

All notable changes, newest first. Versions follow Semantic Versioning; the version is declared once, in
`pyproject.toml`. Release tags are `vX.Y.Z` (lowercase); the one earlier uppercase tag `V1.9.1` is also
accepted by the publish workflow.

## Unreleased

- CI's self-scan now runs `--orphan-files`, so a new Python file that nothing refers to fails the `self-scan` job.
- New opt-in check, `ghost-buster --orphan-files`: Python files that no import, code or config refers to. A script a
  document names, test files and files run by convention are left alone, and so is a folder that a plugin loader reads
  wholesale. A default scan reports it under `unmeasured` as not asked for and finds nothing new. New
  `ghost_buster/orphans.py` and `Tests/test_orphans.py`.
- The CNS pin (the `cns` extra) moves from `v4.5.1` to `v5.0.0` (`728eda653956865dd3032104d355780191fae8de`, a lightweight tag). The
  `cns` package is the same in both but for its version string; the breaking changes are in `cns_composition`, which
  ghost_tools does not import.
  The same pin text is also committed on `2a550dd` (1.11.0), as `f2ec2f1`, and merged here: Warden pins that commit, so it
  can move to CNS `v5.0.0` without taking the detectors 1.12.0 changed. The merge adds nothing to the files here.
- **CI: the first push of a new branch no longer fails the `swizzle-gate`.** GitHub reports no previous head for a
  branch it has just created, so the gate failed every new branch while its pull request passed. It now compares such
  a branch with the commit where it left `main`. A force-push that orphaned the old head, a re-created `main`, a shallow
  checkout and a branch with no shared history still fail.
- **CI: the gate's one skip is now only the repository's first commit.** Any push whose commit had no parent was read as
  that first commit and skipped, so a one-commit branch with no shared history, or a `main` overwritten by a single
  commit, passed unmeasured. Both now fail.
- **CI pins.** `actions/checkout` moves from `v4.2.2` to `v7.0.1` and `actions/setup-python` from `v5.6.0` to `v7.1.0`,
  in both workflows. The old releases were built for Node.js 20, which GitHub's runners no longer have.
- The README's install command without a checkout names the release tag `v1.12.0` instead of the default branch, which
  changes with every merge.

## 1.12.0 (2026-12-28)

- **Releases can reach PyPI again.** Three tags (v0.10.0, v1.10.14, v1.11.0) built and were refused with "400 Can't have
  direct dependency", because the optional `cns` extra names a git URL. PyPI still served 1.6.0. The extra stays in the
  repository, where installs from a checkout or the git URL use it; `.github/scripts/drop-direct-references.sh` removes
  it from the copy the publish workflow uploads, and stops the publish if any direct reference is left. From PyPI, CNS is
  a separate install (README 2b). New `Tests/test_publishable.py`. `Tests/test_install_hints.py` now accepts one form
  of the PyPI name, `ghost-tools>=1.12.0` or a later floor, which cannot resolve to 1.6.0; every other bare name still
  fails.
- **The ten defects SWIZZLE planted and ghost_buster missed are now reported (0 of 10 before, 10 of 10 now).** SWIZZLE
  0.8.13 plants each one in a small repository and proves it by running it. Each fix reads evidence instead of
  lengthening a list of names:
  - `sql_injection` follows a statement one step back: through a local name (`sql = f"..."; execute(sql)`), and through
    a wrapper, recognised because it executes its own parameter and not by what it is called (`ghost_buster/sqlflow.py`).
    A leading SQL comment no longer hides a statement, here or in `destructive_sql`.
  - `sql_injection`, `destructive_sql` and `insecure_default` still skip `test/`, `tests/`, `testing/` and `fixtures/`,
    except for a file there that non-test code imports (`ghost_buster/liveness.py`).
  - `insecure_default` reads `DEBUG` switched on through a config (`config.update(DEBUG=True)`, `config["DEBUG"] = True`,
    `from_mapping`) and a parameter that defaults to False and is passed on as `verify=`.
  - `swallowed_exception` reports a function that is one guarded block, loses every exception to `.debug(...)` or
    `suppress(Exception)`, and returns success either way. Debug logging and `suppress` anywhere else stay unreported.
  - `dead_end_call` no longer takes `ABC` at its word: with nothing abstract, no subclass and an ordinary name, a silent
    empty method that live code calls is a dead end. One that raises NotImplementedError is still a seam.
  - `dead_code` no longer counts `HELP["name"]` as a use when the table is a fixed dict and the value is a sentence.
- **What it costs, measured before and after** on 39 published packages (18,102 `.py` files): `sql_injection` went from
  110 findings to 172, every other detector above is unchanged, and no earlier finding was lost. The 62 new ones are
  the construct already reported when it was on one line, mostly table and column names in database libraries (datasette,
  sqlite-utils, luigi, SQLAlchemy, pandas, pony, peewee). Five repositories of this library: no change. A project that
  builds SQL in a variable may see new CRITICAL findings; an `IN (?, ?, ?)` list built from question marks is safe and is
  still reported. Packages: aiohttp 3.14.5, alembic 1.20.1, ansible_core 2.21.7, apache_superset 6.1.0, boto3 1.45.8, buildbot 4.3.0, celery 5.7.0, dataset 2.0.0, datasette 0.65.7, dbt_core 1.12.8, django 6.1.4, docker 7.2.0, fabric 3.2.3, flask 3.1.3, frappe_bench 5.32.0, homeassistant 2025.1.4, httpx 0.29.0, jinja2 3.1.6, jupyter_server 2.21.3, luigi 3.8.1, mlflow 3.19.0, odoo_client_lib 2.0.1, pandas 3.1.2, paramiko 5.1.0, peewee 4.5.5, pip 26.3.1, pony 0.7.20, pymysql 1.2.4, records 0.6.0, requests 2.34.2, scrapy 2.20.0, sentry_sdk 3.1.0, setuptools 84.2.1, sqlalchemy 2.1.10, sqlite_utils 4.4, streamlit 1.69.0, tornado 6.6.2, werkzeug 3.1.9, yt_dlp 2026.12.12.
- **The structure scan stops reporting packages that are declared and programs that exist.** Scanned the way a stranger
  would, the ten published projects below drew 50 findings from it; 24 remain and 26 false ones are gone.
  - `entry point target missing` finds a target under `src/`, `lib/` or `python/`, and accepts one that is re-exported,
    assigned, a method, or in a module with a star import. A target that is not there is still reported.
  - `unresolvable dependency` and `undeclared dependency` also read setup.py, setup.cfg, Poetry's tables, a
    `requirements/` directory, and the manifests of other packages in the same repository, but not those in test or
    fixture trees (`ghost_buster/manifests.py`). setup.py is parsed, never run; a list it computes is recorded under
    UNRESOLVED and the finding stays.
  - A package declared under its install name counts as declared: `bs4` for `beautifulsoup4`, `dotenv` for
    `python-dotenv`, and the rest of one fixed table. A name that only resembles a declared one is still reported.
  - A script may import the file beside it, and setup.py may import setuptools with no `[build-system]` list.
  - Of the 24 that remain, 23 name a package that appears in no manifest as a requirement (several are used only by
    examples or benchmarks). One, saq's `funcs`, is a benchmark importing its neighbour in a folder that has an
    `__init__.py`, and is wrong. Projects, default branch on 2026-12-28: saq, posting, sqladmin, litecli, pgcli, taskiq,
    fasthtml, harlequin, piccolo, markitdown.
  - One existing mutant edited because its line was rewritten. No existing test was changed.
- **`dead_end_call` no longer reports `@overload` signatures**, whose bodies never run. On the same ten projects: 33
  findings before, 18 after; all 15 removed were overload signatures.
- **`loop_invariant_call` no longer reports an error being raised, or a call whose result is thrown away.** The first
  ends the loop and the second is there for its effect. A value worked out again on every pass is still reported. On
  the same ten projects: 74 before, 27 after.
- SWIZZLE's own summary still says one clean fixture is disturbed. `dispatch_by_decorator` contains a `run` that nothing
  calls, which `dead_code` reports correctly; the fixture needs the fix, in SWIZZLE.
- New `Tests/test_dead_code_uses_mutants.py`; new cases and mutants in the existing files for the four other detectors.
  Mutants edited because the line they break was rewritten: six in `test_sql_mutants.py`, three in
  `test_insecure_default_mutants.py`, one in `test_deadend_mutants.py`. No existing test was changed.
- Fixed (#127): `assert f(x) == f(x)` was discounted as a tautology and the test reported as `assertless_test`. A comparison with a call, `await`, `yield` or `:=` in it is now an assertion, because each side is evaluated on its own (determinism and caching tests). A test whose only asserts cannot fail now says so instead of saying it has no assert. Finding identities are unchanged.
- The CNS pin (the `cns` extra) moves from `v4.4.0` to `v4.5.1` (`37e336a9ce82f34c26e4e4d7d9ae9666596b5604`, a lightweight tag), on the same lines as the move below. The `cns` package is the same in both but for its version string.
- The CNS pin (the `cns` extra) moves from `v4.3.0` to `v4.4.0` (`3c3321710eba7549bd13ee4c7e227399e4021722`, a lightweight tag), on the lines the 4.3.0 repin moved: `pyproject.toml`, `ghost_buster/cns_adapter.py`, the README, the CI workflow and the tests that state the pin. Reason: CNS 4.4.0 adds `Evidence.claim_test`, which Warden and Judge use, and every repository that pins CNS moves to it. No ghost_buster behaviour changed and no test was edited beyond the pin text.

## 1.11.0 (2026-11-30)

- `--external PACKAGE` (repeatable): the caller declares a package third-party, not a repository of the system under
  check. In a single-repository scan a guarded import of a declared package (matched by its top-level name) no longer
  counts as an unchecked seam, so a repository whose only reaches are declared packages gets `boundary` NOT APPLICABLE
  instead of NOT_RUN, and the receipt prints "declared third-party by --external, not joined: ...". Undeclared packages
  and dormant tests still count. Reason: the CIRCUIT benchmark of 2026-11-29 found the boundary gap on nearly every real
  library (optional pandas, numpy, keras imports), which held every change judged downstream. New
  `Tests/test_external_packages.py` and `Tests/test_external_packages_mutants.py` (three mutants, all killed). One test
  edited for this change: the mutant "a single-repo run stops saying its seams went unchecked" in
  `Tests/test_boundary_mutants.py` names the call's new text (`..., files, external)`); its replacement is unchanged.
  The stated counts move with the two new files (as `Tests/test_docs_claims.py` and `Tests/test_mutant_census.py`
  require): 224 Python files (README), 49 mutant files (docs/REFERENCE.md), 662 mutants (comments in `pyproject.toml`,
  `.github/workflows/tests.yml` and `Tests/mutant_harness.py`).

- CNS pin `v4.1.0` -> `v4.2.0` (`670246fe5006ae15757f90e48350f57b53c56414`) in the `cns` extra, CI, the install hints, the docs and the tests that hold them; 4.2.0 adds only the optional `Evidence.edit_sources` field, which nothing here reads. No version change, no code change other than the install-hint text.

### Added
- A scan that finds Rust (`.rs`) files now says they were not analysed. Ghost has no Rust analysis, so a scan of a Rust tree used to look clean when its Rust code was never checked. The report adds an `unmeasured` row (`check: "rust"`, `state: "not_analysed"`, `by_request: false`), `scan.rust_files_not_analysed` holds the count, and `status` is `"incomplete"`. Cargo's `target/` directory and the usual excluded directories are not counted. A Python-only scan is unchanged.

### Changed
- The run-chain links and the baseline and case-file digests in the ledger are now the full 64-digit SHA-256. They were cut to 16 digits (64 bits), too short for a value that is meant to show an edit. Ledgers written by 1.10.14 and earlier still verify: a recorded 16-digit link counts as intact when it is the start of the recomputed one. Finding IDs (`ghost-...`, `void-...`) are labels for baseline matching, not integrity values, and stay short.
- The `--version` banner backronym reads "FFF: Founders' Favorite Fumbles" (owner decision, 2026-11-05); known defect 1 in the README is closed. No behaviour other than that text changes, and the circuit's pinned ghost_tools commit is unchanged until the next repin.

### Fixed
- `translate_status` with CNS absent reported the mapped outcome (`pass` for a confirmed or suppressed finding) beside `authority=advisory_only`. Nothing was judged, so `TranslationRecord.cns_outcome` is now `None` in that case. With CNS present nothing changes.

## 1.10.14 (2026-10-30)

Not tagged. **A `--join` that names nothing readable is a usage error. Documentation corrections.**

Fixed:

- `ghost-buster DIR --join PATH` with an absent path or a plain file exited 0 and printed "boundary scan joined 2 repositories" with no unmeasured row, so a typo read as a checked seam. It is now exit 2 with a message naming the path (the `--json` error envelope under `--json`), for every `--join` and for a path typed at the interactive join prompt. Tests: five in `Tests/test_boundary.py` (absent path, plain file, one bad among good, JSON envelope, the prompt).

Changed:

- README: the non-goals line no longer lists Drafter and Burnish as if they were circuit members (they are released from the circuit and work on their own), and the quickstart sentence "run as written ... on 2026-10-22" is labelled as a dated record for 1.10.8. `docs/FAILURE_MODES.md` no longer says "seven repositories of the circuit": it names the five of the circuit and says Drafter and Burnish are released from it, and its Drafter sentences say a Drafter is optional. No code change, no test change.

## 1.10.13 (2026-10-30)

Not tagged. **Documentation only: the circuit is five repositories since the owner ruling of 2026-10-29. No code change.**

Changed:

- `STACK.md` now says five repositories (ASSAY, ghost_tools, SWIZZLE, Warden, Judge), that any actor's real change enters through Warden's claim seat, that DRAFTER, BURNISH and WATCHER_MCU are released from the circuit, that a bare `--stack` still requires all six checkouts, and that every run declines eight Ghost checks (the count is eight because ghost_tools 1.10.11 lists the ledger as declined under `--no-ledger`, not because Warden declined a new check). A new test, `Tests/test_docs_claims.py::test_stack_doc_names_the_five_circuit_repositories_and_not_the_old_seven`, holds it. No existing test needed an edit.
- README section 7 no longer says `warden tagteam PATH --stack FOLDER` seats all seven. The README no longer cites the 1.10.7 run as the most recent: the run for any head is on the Actions page and the last checked runs are listed in the CNS repository's `docs/STATUS.md`. The self-hosting paragraph says the circuit it describes is the one before the ruling. The dated 7-declined-checks record is unchanged.

## 1.10.12 (2026-10-30)

Not tagged. **The CNS pin moves from the tag v2.1.0 to the tag v2.2.0. No other change.**

Changed:

- **The `cns` extra, the CI install line, `CNS_PIN` in `Tests/test_cns_independence.py` and the `CnsNotInstalled` hint**
  now read `cns @ git+https://github.com/wking53214/CNS.git@v2.2.0`, with the comment `v2.2.0 =
  ce6bd05578a7a3e3cafa0cfa1e9a2cca8a5f171f`. v2.2.0 is a lightweight tag, so the tag is that commit. The `cns` package at
  v2.2.0 equals v2.1.0 except its version string; the release adds a composition layer beside it that ghost_tools does not
  import. `swizzle_ref` and `assay_ref` are unchanged.
- Tests that asserted the old pin text now assert the new one and nothing else about them changed: `Tests/test_workflow_pins.py`
  (the docstring and three assertions), `Tests/test_install_hints.py` (the docstring and one input string) and the
  `CNS_PIN` constant in `Tests/test_cns_independence.py`.
- The Warden runs that pin this ghost_tools decline eight checks (mutate, kernel, structure, tests, project, secrets,
  correlate, ledger), not seven. The count is eight because 1.10.11 lists the ledger as declined under `--no-ledger`, not
  because Warden declined a new check. This entry changes no count in this repository's own text.

## 1.10.11 (2026-10-30)

Not tagged. **Merge of `main` (1.10.9 plus the unmeasured-ledger change of PR #112, `f0eeaf7`) into the branch that carries 1.10.10 (the CNS pin at v2.1.0). One merge, no other change.**

Changed:

- **The two lines of work are both kept.** `main`'s change (below, formerly under Unreleased on `main`) and the branch's
  1.10.10 work (the CNS pin at the tag v2.1.0, entry kept unchanged under 1.10.10) touch different files except this
  CHANGELOG, the only textual conflict. The version is one patch above both, 1.10.11 (`pyproject.toml` and the README
  version line). The CNS pin, `swizzle_ref` and `assay_ref` are unchanged from 1.10.10.

Fixed (from `main`, PR #112):

- **A ledger that was not written is listed in `--json` `unmeasured` like every other check that did not
  run.** `_record_in_ledger` only printed a stderr line (`ledger SKIPPED at your request (--no-ledger)` or `ledger
  NOT UPDATED (opt-in: ...)`) and never set `checks["ledger"]`, so a run with the ledger off, which is the default and
  what the CI self-scan and `tools/self_baseline.py` do, had no machine-readable record that custody was off. It now
  records `declined` under `--no-ledger` and `not_run` when the ledger was simply not requested, both `by_request`, so
  `status` stays `ok`. The two stderr lines are unchanged. `Tests/test_honest_unmeasured.py` holds both cases.
  Two pre-existing mutant sites named the exact lines this change touches and were re-aimed at the new lines, nothing
  else about them changed: `declining the ledger leaves no receipt` in `Tests/test_ledger_mutants.py` and `the
  ledger stage loses its receipt channel` in `Tests/test_pipeline_boundary_mutants.py`.
- **The provenance test no longer needs pytest-xdist.** The subprocess run in
  `test_the_two_tests_above_pass_in_a_tree_that_has_been_built` (`Tests/test_version_provenance.py`) passes
  `-o addopts=` instead of `-n0`.

## 1.10.10 (2026-10-29)

Not tagged. **The CNS pin moves to the tag v2.1.0. One change, nothing else.**

Changed:

- **Pin21 step 1: the CNS pin is `cns @ git+https://github.com/wking53214/CNS.git@v2.1.0`** (was the tag `v2.0.0`), with
  the comment `# v2.1.0 = fde931ffa89aebec95647742256ad53033bd3d02` (the commit the annotated tag peels to; the tag
  object is `0cc90472f7edc46c3bf40079e69fb03a06718e29`) on the `cns` extra and on the CI install line. `CNS_PIN` in
  `Tests/test_cns_independence.py`, the install hint in `ghost_buster/cns_adapter.py` and the README follow, and the
  README migration note names the move. `swizzle_ref` and `assay_ref` are unchanged. The suite, ruff and mypy were run
  against the package installed from that tag on Python 3.13.
- **Pin21 step 2: version 1.10.10** (`pyproject.toml` and the README version line) and this entry.

Pre-existing tests edited (rule 5), each with the step that caused it: `Tests/test_workflow_pins.py` (step 1: the module
docstring and the three assertions in `test_cns_is_installed_from_the_tag_in_the_workflow_and_the_extra` say `v2.1.0`,
nothing else changed); `Tests/test_install_hints.py` (step 1: its docstring and the one input string in
`test_the_checker_accepts_the_commands_that_work` quote the new pin; the assertion is unchanged); the `CNS_PIN` constant
in `Tests/test_cns_independence.py` (step 1).

## 1.10.9 (2026-10-24)

**Wave F: a baseline path that does not exist is refused, false sentences about the pins and self-hosting are corrected, and suffixed finding ids no longer depend on the folder. Three changes, nothing else.**

Fixed:

- **Step 1: a `--baseline FILE` that does not exist is a usage error.** It was read as an empty baseline (exit 0,
  `baseline.path` null, no unmeasured row), although the README's exit table says an unreadable baseline is exit 2.
  Found by the round-6 audit and reproduced first. It is now refused before the scan: exit 2, one plain line, the
  usual error envelope under `--json`. A folder or an unreadable file is refused the same way. `--accept` may still
  create the file it names, an existing empty baseline still works, and a missing default baseline in the scanned
  folder is unchanged. Six tests in `Tests/test_baseline_integrity.py`, three of which fail on the old code.

- **Step 3: a suffixed finding id does not depend on the folder the scan ran in.** Findings that share detector, file
  and summary get a suffix hashed from their place, and the place included the detail, which can name the file by its
  absolute path. The same checkout scanned from two folders gave different suffixed ids, so a committed baseline entry
  carrying one was stale in every other folder, including every throwaway clone. Reproduced (two copies of this
  repository: both suffixed ids differed), then the scan folder is cut out of the detail before hashing. A baseline
  written from the same folder under the old suffix still matches (kept among the previous ids); one written in
  another folder never could. This repository's committed baseline holds no suffixed entry, so none of its ids
  changed. Three tests in `Tests/test_finding_identity.py`, two of which fail on the old code.

Changed:

- **Step 2: false and stale sentences.** The README and the comments in `tests.yml` no longer call the SWIZZLE pin the
  head of SWIZZLE's `main` or say ASSAY's `main` added only `recovered-originals/`; the pins are described as the last
  set this repository's CI tested on its own, and the whole-stack check is named as the CNS `stack` job. The README
  states no CI time per Python version. Its self-hosting paragraph now cites the CNS record
  `docs/evidence/SELFHOSTING_2026-10-23.md` (ACCEPT_UNVERIFIED at 1.10.8, 7 declined checks, 10 gaps, 132 findings
  standing), and known defect 7 names the Judge consequence of the baseline that hides one finding. The README ledger
  gains the 1.10.9 entries. Two new tests: `test_no_pin_is_called_the_head_of_a_siblings_main` in
  `Tests/test_workflow_pins.py` and `test_the_readme_self_hosting_paragraph_states_what_the_record_says` in
  `Tests/test_docs_claims.py`.

Pre-existing tests edited (rule 5), with the step that caused each: step 1 changes what a `--baseline` path that does
not exist means, and 34 call sites in 12 test files (`test_archive`, `test_boundary`, `test_correlate`,
`test_defaults`, `test_kernel`, `test_ledger`, `test_project`, `test_readiness`, `test_secrets`, `test_structure`,
`test_testsuite`, `test_trust`) passed such a path without creating it, only to keep the scan from reading a baseline
in the scanned folder. Each now passes `empty_baseline(tmp_path)` from the new `Tests/empty_baseline.py`, an existing
file that holds `[]`, written beside the test's folder. Nothing else about those tests changed. The README's Python
file count is 222 for the new helper. The CNS pin text (`@v2.0.0`) and the `swizzle_ref` and `assay_ref` pins are
unchanged.

## 1.10.8 (2026-10-22)

**The CNS pin is the tag v2.0.0, and the README says what works, what does not and what broke. Two changes, nothing else.**

Changed:

- **Step 1: the CNS pin is `cns @ git+https://github.com/wking53214/CNS.git@v2.0.0`** (was the tag `v1.9.0`), with the
  comment `# v2.0.0 = b13e5d2f9e0e4291725f82794b89117c3d840ac1` (the commit the annotated tag peels to) on the `cns`
  extra and on the CI install line. `CNS_PIN` in `Tests/test_cns_independence.py`, the install hint in
  `ghost_buster/cns_adapter.py` and the README follow. The CNS adapter, finding gate, report check and independence
  tests, `Tests/test_workflow_pins.py` and `Tests/test_install_hints.py` were run against the package installed from
  that tag on Python 3.11, 3.12 and 3.13. `swizzle_ref` and `assay_ref` are unchanged.
- **Step 2: the README.** Sections 1b and 4 to 4e are new or rewritten (sections 1, 2, 2b, 3, 5 and 6 are edited in
  places, and 2b gains the CNS migration note): how to install and run, what works and the
  test, CI job or command that shows it, what does not work or is not proven, the open known defects, what broke and
  how it was fixed (checked against this CHANGELOG, `git log` and the tests; entries the ledger offered that could not
  be checked were dropped or corrected), self-hosting, and the ceilings code cannot fix. The sentences calling it a product
  candidate and citing a commercial audit, and the words "each from a real defect" after the seven rules, were removed
  because nothing in the repository backs them. The README no longer says which releases are tagged. The
  `ghost-buster --version` banner text is untouched and is listed under the known defects as the owner's decision.
  Four tests in `Tests/test_docs_claims.py` are new: the required README sections exist, none of a list of marketing
  words is used, every test the README names exists, and the versions and dates in its ledger match this CHANGELOG.

Pre-existing tests edited (rule 5), each with the step that caused it: `Tests/test_workflow_pins.py` (step 1: the
module docstring and the three assertions in `test_cns_is_installed_from_the_tag_in_the_workflow_and_the_extra` say
`v2.0.0`, nothing else changed); `Tests/test_install_hints.py` (step 1: its docstring and the one input string in
`test_the_checker_accepts_the_commands_that_work` quote the new pin; the assertion is unchanged); the `CNS_PIN`
constant in `Tests/test_cns_independence.py` (step 1); `test_the_readme_and_changelog_say_truthfully_what_is_tagged` in
`Tests/test_docs_claims.py` (step 2: the README no longer lists tags, so the tag sentences are asserted of the CHANGELOG
only, and the README is asserted not to say "not tagged yet"; the CHANGELOG assertions are unchanged).

## 1.10.7 (2026-10-22)

**Report delivery, workflow permissions, install hints and the tested set. Four changes, nothing else.**

Fixed:

- **Step 1: a report that cannot be delivered is one plain line, not a traceback.** `ghost-buster DIR --no-tests
  --no-branches --single-repo | head -c0` printed a `BrokenPipeError` traceback from `_print_report`, then "internal
  error, the scan did not complete", and exited 3, while `| head -3` exited 0. The other five report-printing commands
  (`ghost-writer`, `ghost-triage`, `blackhole-extrapolator`, `stack-census`, `ghost-rank`) ended in a raw traceback and
  Python's exit 1, the number for "findings", and a closed standard output vanished without a word and exited 0. All
  six now go through `ghost_buster/delivery.py`. A reader that left (broken pipe) gives one plain stderr line and the
  exit code the run earned, as JUDGE 0.4.8 does. Standard output closed before the command started, full
  (`/dev/full`) or failing in any other way gives one plain stderr line and turns an exit of 0 into the new exit code 4;
  a non-zero code (1, 2, 3, 130) is kept, so a crashed scan never looks clean. `--version` and `--help` follow the same
  rule. The README exit-code table documents code 4 and the rule, and its Python file count is 221.
  `Tests/test_report_delivery.py` runs all six commands against a pipe nobody reads, a closed file descriptor 1 and
  `/dev/full` (as a child's standard output only), and fails on the old code.

Changed:

- **Step 2: `.github/workflows/tests.yml` declares `permissions: contents: read`** at the top, as `publish.yml` already
  declares its own. Every action stays pinned to a full commit SHA. Two tests in `Tests/test_workflow_pins.py` hold it.
- **Step 3: install hints name commands that work.** `pip install 'ghost-tools[cns]'` resolves on PyPI to the older
  ghost-tools 1.6.0, which has no `cns` extra, and installs the wrong thing. `ghost_buster/cns_adapter.py` and three
  README passages now say `pip install -e '.[cns]'` from a checkout, or for CNS alone
  `pip install "cns @ git+https://github.com/wking53214/CNS.git@v1.9.0"`. `Tests/test_install_hints.py` fails on any
  `pip install` of a bare circuit distribution in a file a user reads.
- **Step 4: the tested set.** `swizzle_ref` is 522658415b026ac3211d3fc130ba7da7c77cc400 (SWIZZLE 0.8.5, head of its
  `main`) and `assay_ref` is a1732f2bf3748235661f65b96e590a6d44ace71c (ASSAY 0.11.3, a commit on its `main`; ASSAY's
  `main` has since added only a `recovered-originals/` folder outside `specimens/`, and the comment and the README say
  so rather than calling it the head). The CNS pin stays the tag `v1.9.0`. The `ghost-buster --version` banner text is
  untouched.

Pre-existing tests edited (rule 5), each with the step that caused it: `test_each_cns_backed_function_says_what_is_missing_when_cns_is_blocked`
in `Tests/test_cns_independence.py` (step 3: asserts the new hint text) and
`test_the_blocking_gate_pins_the_recorded_tested_set_with_true_version_comments` in `Tests/test_workflow_pins.py`
(step 4: the new SHAs and versions). No other pre-existing test changed.

## 1.10.6 (2026-10-21)

**The SWIZZLE ref and two test names, nothing else.**

Changed:

- **`swizzle_ref` in the `swizzle-gate` matrix is 6bd88f3a6e9de1f83e64f401e13cbcb5233499fc** (SWIZZLE 0.8.4, head of
  its `main`; was ec7543cb, SWIZZLE 0.8.2). The old comment called that commit the head of SWIZZLE's
  `claude/horsemen-production-status-5wsndb` branch, which was no longer true. The comment, the README line that named
  the old version and the assertion in `Tests/test_workflow_pins.py` now say SWIZZLE 0.8.4. `assay_ref` stays
  54248beb5a36600f69de7c816cb2271dda20a879 and the CNS pin stays the tag `v1.9.0`.
- **Two names that still said "full commit" now say tag.** `Tests/test_workflow_pins.py` renames
  `test_cns_is_installed_from_a_full_commit_in_the_workflow_and_the_extra` to
  `test_cns_is_installed_from_the_tag_in_the_workflow_and_the_extra` and rewords its module docstring. Every
  assertion is unchanged.

Pre-existing tests edited (rule 5): `test_the_blocking_gate_pins_the_recorded_tested_set_with_true_version_comments`
(new SWIZZLE SHA and version, step 1) and the rename and docstring above (step 2). The `ghost-buster --version`
banner text is untouched.

## 1.10.5 (2026-10-21)

**Pin spelling and the ASSAY ref, nothing else.**

Changed:

- **The CNS pin is spelled as the tag.** The `cns` extra, the CI install line and `CNS_PIN` in
  `Tests/test_cns_independence.py` are all `cns @ git+https://github.com/wking53214/CNS.git@v1.9.0`, with the commit
  the tag peels to (da18e411743d4e3b0e783105394d845fb1c16746) in a trailing comment. `Tests/test_workflow_pins.py`
  now asserts the tag spelling where it asserted the SHA spelling (the only edit to that assertion).
- **`assay_ref` in the `swizzle-gate` matrix is 54248beb5a36600f69de7c816cb2271dda20a879** (ASSAY 0.11.2, head of its
  `main`; was 01c713a3). The README names it and `Tests/test_workflow_pins.py` holds it. `swizzle_ref` is unchanged.

## 1.10.4 (2026-10-21)

**CI, pins and one test fixture: the tested set follows ASSAY's merge to `main` and ghost_tools moves to CNS 1.9.0, as a full SHA.**
No tag is created by this change. The older `v0.10.0` tag matches no current version; releases of 1.10.x are not
tagged yet, and tagging is the owner's decision.

Changed:

- **The `swizzle-gate` pinned leg follows ASSAY's merge to `main`.** ASSAY's branch was squash-merged into its `main`
  as b6b1ccf1 (0.11.2, tree byte-identical to the branch head 023589f), so the old pin 4c415567 (0.11.1) pointed off
  `main`. `assay_ref` is now 01c713a316dc0513d30e566fffe4d94536888e81, the head of ASSAY's `main` (0.11.2; one commit
  after the squash merge, which only moves ASSAY's own `cns` extra to CNS 1.9.0). `swizzle_ref` is
  ec7543cb10f9b78926e38e819c906721520dc052 (SWIZZLE 0.8.2, was 8166c47f 0.8.1). The README names the tested set and
  `Tests/test_workflow_pins.py` holds the two SHAs and their version comments.
- **CNS moves from v1.8.0 to v1.9.0 (merge of main, #111), kept as a full commit SHA.** The `cns` extra, the CI install
  line and `CNS_PIN` in `Tests/test_cns_independence.py` are all
  `cns @ git+https://github.com/wking53214/CNS.git@da18e411743d4e3b0e783105394d845fb1c16746  # v1.9.0` (the commit
  the tag `v1.9.0` peels to). The tag form that #111 wrote is not used, because pip treats a tag URL and a SHA URL as
  two different sources. `Tests/test_workflow_pins.py` now expects the `# v1.9.0` comment (the only edit to that
  assertion).

Fixed:

- **`Tests/test_stack_census.py::test_the_census_changes_nothing_on_disk` was flaky on a newer git.** The fixture's
  `git commit` makes git start a detached `git maintenance run --auto`, which creates `.git/objects/maintenance.lock`
  while the test snapshots the tree; CI saw that one lock file in only one of the two snapshots (one failure in the
  first run of 68834a3, none in the second run of the same commit). The fixture now commits with
  `maintenance.auto=false` and `gc.auto=0`. The assertion is unchanged.

## 1.10.3 (2026-10-21)

**Round-3 audit fixes: a findings file or baseline of the wrong shape is a usage error, and the gate refuses shallow
checkouts.** No tag is created by this change. Older tags exist and do not describe this version: `v0.10.0` is left
over from earlier numbering and matches no current version, `v1.6.0` and `V1.9.1` are those releases. Releases of
1.10.x are not tagged yet; tagging is the owner's decision.

Fixed:

- **`ghost-writer` and `ghost-triage` on a garbage findings file** printed a raw traceback and exited 1 (an empty file
  or text that is not JSON: `JSONDecodeError`; `[1]`: `TypeError`). They now exit 2 with one line on stderr naming the
  file. `FindingSet.from_json` accepts exactly a list of findings or an object whose `findings` member is a list, and
  raises the new `FindingSetError` (a `ValueError`) for anything else, including a finding with a missing member or an
  unknown severity. These two commands have no `--json` option, so there is no error envelope for them; `ghost-buster
  --json` keeps its envelope.
- **`{}` is not a findings payload.** `ghost-writer` and `ghost-triage --list` accepted it and reported an empty result
  with exit 0. It now exits 2; `{"findings": []}` stays valid and means an empty result.
- **`ghost-buster --baseline` on valid JSON of the wrong shape** (`[1,2]`) crashed with exit 3 ("internal error"); it is
  now exit 2 with the usual message and, under `--json`, the error envelope, as the README's exit table says. A baseline
  file that is `{}` is refused the same way (an empty baseline is `[]`). Tests: `Tests/test_findings_file_errors.py`.
- **`.github/scripts/resolve-swizzle-base.sh` read a shallow clone's root as the repository's first commit** and
  skipped the gate with exit 3, although 1.10.1 says a shallow checkout fails. A shallow repository is now an explicit
  failure (exit 1, a message naming `fetch-depth: 0`) before the root-commit logic. Tested with a real `--depth 1` clone.
- **The hand-mutant suites' fixed 120 s per-mutant timeout** failed four tests under load (load average 12 to 20) that
  pass alone. `GHOST_MUTANT_TIMEOUT` (seconds) now sets the base, a load average above the CPU count scales it by
  load/CPUs (at most 4x), and nothing exceeds 900 s, so a hung mutant cannot hang CI. Documented in the README and the
  harness; tested in `Tests/test_mutant_harness_timeout.py`.

## 1.10.2 (2026-10-21)

**CI: real runs on this branch, the newer siblings, and the main merge.** No tag is created by this change. Older tags
exist and do not describe this version: `v0.10.0` is left over from earlier numbering and matches no current version,
`v1.6.0` and `V1.9.1` are those releases. Releases of 1.10.x are not tagged yet; tagging is the owner's decision.

Changed:

- **Merged `main` (6d588a7, "README: composition-engine is retired, folded into CNS", #110)** into the branch with a
  merge commit; nothing of the owner's commit or of the branch was dropped. The README keeps both its integration
  line for `composition-engine` and the branch's file count and the public `CNS` wording.
- **CI triggers.** `tests.yml` ran only on pushes to `main` and on pull requests, so a push to this branch started no
  CI at all and the branch had never had a real run. Pushes to `claude/**` (the horsemen branch pattern) now run it
  too; `main` and `pull_request` are kept.
- **The blocking `swizzle-gate` matrix moves to the newer tested set:** SWIZZLE 8166c47f (0.8.1, was 04b72b19 0.8.0)
  and ASSAY 4c415567 (0.11.1, was 5aafbf3b 0.11.0), each comment naming the version of the commit it pins.
- **numpy and matplotlib in the gate.** ASSAY 0.11.1 exits 1 on a skipped claim, and the claims that need numpy or
  matplotlib skip without them. The gate job now installs them into the interpreter that runs `swizzle assay`
  (numpy 2.5.4 on Python 3.12 or newer, numpy 2.4.6 on 3.11, matplotlib 3.11.2); the choice follows the interpreter in
  use. `Tests/test_workflow_pins.py` holds the trigger and the install.

## 1.10.1 (2026-10-17)

**Audit fixes: a clean error for a bad case file, `--version` everywhere, and a CI that cannot pass by accident.**
No tag is created by this change. Older tags exist and do not describe this version: `v0.10.0` is left over from
earlier numbering and matches no current version, `v1.6.0` and `V1.9.1` are those releases. Releases of 1.10.x are
not tagged yet; tagging is the owner's decision.

Fixed:

- **`--casefile` pointing at malformed JSON** printed a raw traceback after the scan and exited 3 ("internal error").
  It is now a usage error before the scan starts: exit 2, one line on stderr naming the file, and the JSON error
  envelope under `--json`, the same as a bad `--baseline`. `--priors` and `ghost_triage --casefile` refuse it too
  (`ghost_triage` reads the case file before it writes the findings file, so a refusal leaves both untouched).
  `Casefile` raises the new `CasefileError` (a `ValueError`) for JSON that is truncated, not an object, or not the
  case shape.
- **`--version` on every console script.** Only `ghost-buster` had it; `ghost-writer`, `ghost-triage`,
  `blackhole-extrapolator`, `stack-census` and `ghost-rank` exited 2 on it. All six now print the same text
  (`ghost_buster.version_string()`, unchanged) and exit 0. A test runs each entry point from `pyproject.toml`.
- **CI: gitleaks is verified before it runs.** The workflow downloaded the release tarball and ran it unchecked. Both
  jobs now call `.github/scripts/install-gitleaks.sh VERSION SHA256`, which fails the job on a mismatch before
  anything is extracted. The digest in the workflow was checked against the release's published
  `gitleaks_8.28.0_checksums.txt`.
- **CI: the SWIZZLE/ASSAY gate no longer passes when it has no base revision.** It used to print a warning and exit 0
  after a force-push, a first push or a shallow checkout. The base is now resolved by
  `.github/scripts/resolve-swizzle-base.sh`: a pull request or a push to a repository with history that has no
  reachable base FAILS the gate; only the repository's very first commit is skipped, loudly, as a documented outcome.
  The script's three outcomes are tested.
- **CI pins.** `actions/checkout` was pinned to a SHA that is `v4.4.0` under a comment saying `v4`; it is now
  `v4.2.2` (11bd7190), `actions/setup-python` is `v5.6.0` and `pypa/gh-action-pypi-publish` is `v1.14.2`, each comment
  naming the real release. The `swizzle-gate` siblings are pinned to the circuit's tested set (SWIZZLE 04b72b19,
  ASSAY 5aafbf3b), described in the workflow and the README ("Bumping the CI pins") as expected to be behind the
  siblings' branch heads. A test requires every action comment to be a full `vX.Y.Z`.

Removed:

- **The Python 3.10 fallback in `ghost_buster/references.py`.** `requires-python` is `>=3.11`, so `tomllib` is always
  there; the `try/except ImportError`, its `# type: ignore` and the README sentence about Python 3.10 are gone. A
  `pyproject.toml` that cannot be parsed is still reported in `reference_scan_notes`.

## 1.10.0 (2026-10-17)

**Release housekeeping and a production-readiness pass.** 1.9.1 was declared by `pyproject.toml`, the README and
the `V1.9.1` tag while about 290 lines of changes (ghost-rank, stable ids under code motion, the CNS finding gate,
three detectors) sat under "Unreleased", so two different programs were both called 1.9.1. Everything that was
under "Unreleased" is now released as 1.10.0, below the entries of this pass. No tag is created by this change.

Changed:

- **Version.** `pyproject.toml` is still the single source; `ghost_buster.__version__` and `--version` read it. The
  README's version line is held to it by `Tests/test_docs_claims.py`, which also fails if the newest dated CHANGELOG
  heading is not the declared version.
- **Publishing.** `.github/workflows/publish.yml` fires on `v*` and on `V*` (tag filters are case sensitive, and the
  repository carries one uppercase release tag), and compares the part after the prefix with `pyproject.toml`.
- **Static gates.** ruff now selects `E`, `F`, `W` and `B` (it ran only its defaults), at the line length the code is
  written to (120, not the 100 that was configured and never held; `Tests/*_mutants.py` are exempt from E501 because
  they hold exact source text as data). mypy is configured (`[tool.mypy]`, Python 3.11, `warn_unused_ignores`) and is a
  hard CI gate beside ruff. The CI matrix gains Python 3.13, and the classifier with it.
- **CI reproducibility.** `swizzle-gate` checks SWIZZLE and ASSAY out at pinned full commit SHAs (9eb2a10e, 4da3919f)
  with instructions to bump them in the job. A second, clearly named "latest siblings, non-blocking" leg follows their
  default branches with `continue-on-error`. The CNS install and the `cns` extra name the full commit of `v1.8.0`
  instead of the tag. `Tests/test_workflow_pins.py` holds all of it.
- **Diagnostics use `logging`.** Everything written to stderr goes through the `ghost_tools` logger (new
  `ghost_buster/diagnostics.py`). The default output is byte for byte what it was; `--verbose`/`-v` (every command) or
  `GHOST_TOOLS_LOG=DEBUG|INFO|WARNING|ERROR` adds or hides records. stdout, `--json` and exit codes are unchanged.
- **`--ledger-path` fails closed.** It used to create every missing parent folder silently (a probe made
  `/nonexistent/dir`). Now a missing parent is a usage error before the scan (exit 2, the JSON error envelope under
  `--json`, nothing created); `--create-ledger-dir` opts in. A ledger path that is a folder, or whose parent is a file,
  is refused. `Ledger.save()` no longer creates folders unless `create_dirs=True`.
- **Docs.** The README's file count is checked by a test instead of hard-coded prose (it said 199; the tree had more).
  CNS is public and the README and STACK.md no longer call it private. The CI comment that said the baseline holds
  "three MAJOR findings" now says one, and a test holds it to `.ghost_baseline.json`. `docs/REFERENCE.md` listed the
  ledger as on by default; it is opt-in, and the table is now checked against the parser. Work-log notes
  (`PHASE_1_SUMMARY.md`, `SERUM_ENHANCEMENTS.md`, `OPTIMIZATION_NOTES.md`) moved from the repository root to
  `docs/archive/` with an index. A test checks that every relative Markdown link resolves.

- **Mutant suite for the new behaviour.** `Tests/test_ledger_path_mutants.py` (13 mutants) breaks the ledger-path check, the
  opt-in, `Ledger.save` and the diagnostics levels one at a time and requires the new tests to fail. The six existing
  mutants whose source lines moved (renamed variables, `strict=True`, `log.info`) were re-aimed at the new text and
  still die; the mutant harness no longer copies build output (`*.egg-info`, `build/`) into its scratch trees.

Removed:

- **`ghost_buster/production/`** (214 lines). It was missing from `packages=`, so no wheel contained it; nothing
  imported it (not the package, not the tests, not the other repositories of the circuit, not any document);
  `signing.py` carried a hardcoded development signing key as a default. Deleted rather than shipped: with no user and
  no tests, the safest key handling is none. `Tests/test_packaging.py` now also fails when a package folder exists in
  the tree but is not listed in `packages`.

Fixed:

- **Tests no longer depend on whether the tree has been built.** `test_the_running_source_wins_over_installed_metadata`
  and `test_the_ledger_records_the_version_of_the_code_that_ran` failed after `pip install .` from the source tree,
  because the `ghost_tools.egg-info` it leaves answered `importlib.metadata` before the test's fake distribution. They
  import a clean copy of the package, and two new tests plant an `*.egg-info` and `build/` and prove it.
- **Real defects mypy found** (103 errors in 24 files at the start, 0 now): `blackhole_extrapolator` `--ecosystem
  --json` passed an argument count `_payload` does not take; `_portable_path` was handed `Path` objects and could
  return one; an invariant-failure path in `mutation._restated_literals` dereferenced `.attr` on a call whose function
  was not an attribute; `references` dereferenced a `None` root; ledger, structure and speed re-used one variable for
  two types. The rest were annotations. Where a fix is impractical there are four narrow, commented `type: ignore`
  lines (the profiler in `speed.py` swaps stdlib functions in place; the `tomllib` fallback in `references.py`); the
  optional `anthropic` and `cns` imports are the only module-level exceptions, listed in `[tool.mypy]` with reasons.


**`ghost-rank`: does it matter here.** Ghost's severity is the detector's opinion of the code alone. The new
`ghost_buster/consequence.py` adds an independent reading taken from the other repositories of a stack:
whether the file is production code and whether another repository's production code imports its package.
It ranks findings into FIX FIRST, FIX, DEFER, WATCH and BACKLOG (a rejected or suppressed finding is SET
ASIDE; a `reasoned` one is marked VERIFY) and reads findings without changing them. The rule and its limits
are in the module docstring and are printed with every ranking.

Run on the 328 real findings of twelve repositories (every one `confirmed`): 4 FIX FIRST, 13 FIX, 25 DEFER,
55 WATCH, 231 BACKLOG. Of the 42 findings Ghost rates major, 25 sit off the production path and 4 sit in a
package other repositories import; 55 of the 286 it rates minor or informational sit in such a package.
Imports show dependence, not execution: reachability from a deployed entry point is the stronger signal
(`sentinel_os/tools/wiring_verify`) but needs entry points declared per repository.

**A finding that only moved is the same finding.** Five detectors put a line number or a line count in their
summary, and the id is a hash of the summary, so adding a line above a finding (or one line inside a long
function) gave it a new id. Measured with this version's predecessor on two real releases of the same
repository (WARDEN v0.10.0 to v0.11.5, CNS v1.4.0 to v1.8.0): 13 of 22 and 6 of 12 findings that read as
"fixed" had reappeared in the same file under the same detector with a new id.

`long_function`, `near_duplicate_function`, `intra_function_duplicate_block`, `swallowed_exception` and the
two loop pitstops (`loop_invariant_call`, `list_in_loop`) now state an `identity_key` without the measurement.
The new `Finding.previous_key` (opt-in) keeps the id the summary used to produce as a previous id, so a
baseline, ledger or case file written before this change still matches. Re-measured on the same four
releases: the candidates for "fixed but actually moved" fell from 13 to 9 and from 6 to 3.

Checked against the committed baselines of 14 repositories (copies of each repository at HEAD, the previous
version of this tool against this one): the committed baselines suppress exactly as many findings as before
(594 and 594), and a baseline written fresh and then applied to code shifted down one line keeps 83% of its
entries instead of 61% (1294 of 1552, against 940). The first version of this change lost 22 to 20 percent of
the committed entries in six repositories, because findings the new identity merges are separated by a place
suffix and that suffix was also put on their previous ids; those are now rebuilt from their own old grouping.

What is left is the documented limit, not a new one: findings that share an identity in one file (twelve
`Path(...)` calls in a loop, several repeats inside one function) are separated by where each one is, so a
twin that moves still changes id. Some of the rest are real changes (a cluster of three functions that became
two is a different finding).

**Three detectors for the "looks done, isn't" failures.** From this project's own history (tests whose
assertions sat behind guards that were never true; a README claiming "RL Ready" for things that had not
shipped) and the research on how AI-assisted workflows fail: the common thread is trusting that something is
verified when it is not.

- `assertless_test` (`ghost_buster/testshape.py`): a `test_*` function (or a `test*` method of a test class)
  whose body is only `pass` or `...` is MAJOR, because it cannot fail and is counted; one that does work but
  asserts nothing anywhere (no `assert` or `raise`, no assert*/check*/verify*-style call, `raises`, `warns`,
  `fail`, and no call to an asserting helper defined in the file, in a module beside it, or in `conftest.py`)
  is MINOR, because it can fail only by raising. `xfail` and `skip` tests are left alone.
- `mock_only_test` (same module): a test whose every assertion is a Mock assertion (`assert_called...`,
  `assert_awaited...`). It proves the code called the mock, nothing about the real collaborator.
- `unverified_status_claim` (`ghost_buster/statusclaim.py`): a status label in a `.md` file that a reader will
  take as a verdict ("production ready", "enterprise grade", "battle-tested", "fully tested", "100% coverage",
  a Title-Case "Something Ready"), outside code, not negated, quoted or attributed, and not in a changelog.
  CONFIRMED that the phrase is there; the detail says how many test files the scan saw and hands the label
  over for independent re-verification. It does not decide whether the claim is true.

All three carry an `identity_key` that names the test or the label, not its line, so an edit above it is
not a new finding; and a status phrase that a critic is discussing (`'Production-ready': claim not backed by
any measurement`, which is what Burnish writes into a README) is a report, not a claim. Both were found by
running the whole circuit: the first draft made every Burnish finish introduce two "new" findings and get
put back.

Calibrated on the seven circuit repositories (2,733 test functions): 14 assertless smoke tests, 0 stubs, 0
mock-only, 0 status claims; records in `calibration.json`. Two mutant suites (`Tests/test_testshape_mutants.py`,
`Tests/test_statusclaim_mutants.py`) prove the tests can fail, which, for a detector about tests that cannot,
seemed only right. 27 detectors; 646 mutants in 47 files.

**The bytecode test no longer passes on the environment's behaviour under Warden.**
`test_scan_writes_nothing_into_the_project` now also clears `PYTHONPYCACHEPREFIX`; Warden runs a target's suite
with bytecode redirected out of the tree, so under Warden the mutant that deletes the scanner's own
`PYTHONDONTWRITEBYTECODE` export survived. Found when the circuit ran on ghost_tools itself: Warden reported
the suite red (1 of 2001) and wrote nothing.

**Red team of the three new detectors.** Three ways past them were found by attacking them and are closed:
an assertion that cannot fail (`assert True`, `assert 1`, `assert x == x`) no longer counts as an assertion,
so a test that does work and then asserts a tautology is `assertless_test` again; two test classes with a
method of the same name are two findings with two ids (the identity key now carries the class name); and a
status label dressed up for a scanner (a soft hyphen or zero-width space inside the word, a non-breaking
space or hyphen between the words, `**bold**` markers, full-width letters) is read the way a person reads it
(NFKC, invisible characters and emphasis stripped) before the phrases are matched. Tests and mutants for each.

**`list_membership_in_loop` findings carry the facts a fixer needs.** The finding's `attributes` now hold
`name` (the container), `container` (`list` or `tuple`, from the literal Ghost saw) and `defined_at` (the line
its module-level assignment starts on), beside the existing `kind`. The Drafter's set-literal fixer reads these
instead of the summary sentence. `loop_invariant_call` findings are unchanged. `Tests/test_speed.py` checks the
attributes.

**Ghost Tools installs from git again.** #89 deleted `ghost_writer/polish` but left it in `pyproject.toml`'s
package list, so every `pip install` from git failed with `package directory 'ghost_writer/polish' does not
exist` (URE's CI installs this way). The entry is gone, `calibration.json` now ships beside the module that reads
it, and `Tests/test_packaging.py` checks that every listed package, data file and console script exists, because
the suite runs from source and never builds the package.

**New: `stack-census`, a read-only census of a folder of clones.** Package `stack_census`; tests in
`Tests/test_stack_census.py`; notes in `docs/STACK_CENSUS.md`. For each repo it reports last commit, 30-day and
total commits, checked-out branch, license, CI and README status line; reads which repo pins which other repo
from manifests (`pyproject.toml`, `requirements*.txt`, `setup.*`, `Dockerfile`, workflows); and reads the
Graveyard to mark wholly retired repos and to flag a live pin to one. Output is a table, `--json`, or a draft
`CENSUS.md` entry (`--entry`) whose decision line is left blank. It assigns no tier and writes nothing: hints
are starting points, and what git cannot say is `?`, never zero.

**CI is green again on main.** Three unused imports (two in `Tests/test_ids_ignore_how_the_path_was_typed.py`,
one in `ghost_buster/cli.py`) failed the lint gate. The self-scan flagged the repeated "declined at your
request" and "did not run" branches in `_run_repository_checks` as two new MAJOR findings, so they are now two
small helpers with the same messages and the same `--json` reasons. The mutants that deleted the old call lines
are retargeted to the new ones, and one mutant covers the helper itself (625 in all).

**Red team round: dead_code false positives, silent baselines, git hardening, poison files.** Tests:
`Tests/test_dead_code_uses.py`, `Tests/test_baseline_reported.py`, `Tests/test_scan_hardening.py`,
`Tests/test_trusted_scan_writes.py`.

- `dead_code` counts as USES: `from x import y` (re-exports in `__init__.py`, `TYPE_CHECKING`
  imports), `from m import *`, `__all__` in every form (`+=`, annotated, `.extend`, `a + b`),
  names in string annotations and forward references, and names in sibling `.pyi` stubs.
  Computed lookups through `globals()`, `vars()`, `locals()`, `__dict__`, `sys.modules` and
  `getattr` set `dynamic_lookup_possible: yes` with a count, and a literal prefix
  (`"_cmd_" + x`) flags every name that starts with it.
- `--json` gains `baseline: {path, suppressed}`. A baseline found in the scanned folder that hides
  findings, and was not named with `--baseline`, is an `unmeasured` row and `status: "incomplete"`.
  A human run warns on stderr. CI's self-scan now passes `--baseline` explicitly.
- Every git command is hardened (`ghost_buster/gitsafe.py`): a target's `diff.external`,
  `core.fsmonitor`, hooks and textconv drivers no longer run, and git no longer refreshes
  `.git/index`. Also applied to gitleaks. The `origin`-forging limit of the trust record is
  documented, not closed (README, `trust.py`).
- A file the parser cannot survive (`RecursionError`, `MemoryError`) is listed as unassessable and
  the scan continues. New `--max-file-size` (default 5 MB): bigger files are not read.
- Skipped directories are named with counts in the output (capped at 20 listed); symlinked
  directories are never followed and are listed with the files behind them. A scan that analysed
  no Python file is `incomplete`, not `ok`.
- `--json` is always one valid JSON document: Ctrl-C exits 130 with an error envelope,
  `--verify-chain --json` uses the envelope (and scans nothing), and stray prints go to stderr.
  `--priors --json` stays a bare list, documented.
- Finding ids hash the path in NFC. Ids of non-ASCII paths in decomposed form change once; the old
  spelling still matches baselines, ledgers and case files.
- A trusted scan no longer creates `.benchmarks/` or rewrites `.git/index` in the target.

**Honest exit codes, honest "not measured", a quiet default, stable ids.** Four problems from a red
team, one change. Tests: `Tests/test_honest_exit_codes.py`, `Tests/test_honest_unmeasured.py`,
`Tests/test_default_scan_writes_nothing.py`, `Tests/test_ids_ignore_how_the_path_was_typed.py`. 1849 passed, 39 skipped.

- A crash used to exit 1, the same as "findings found". Now: 0 clean, 1 findings, 2 did not start,
  3 crashed. A plain reason goes to stderr; under `--json` stdout is still valid JSON with
  `status: "error"`. Table in the README.
- **Breaking for readers of `--json`:** the output is now an object with `findings`, `scan`
  (files scanned, skipped, unparsable), `unmeasured` (every check that did not run, with a reason
  and whether you asked for that) and `status`. It used to be the bare list. A detector that
  raises no longer kills the run; it is listed under `unmeasured`.
- **Breaking:** the ledger is opt-in (`--ledger`, or `--ledger-path FILE`). A default scan used to
  write `.ghost_ledger.json` into the scanned folder. An existing ledger is left untouched and the
  run says so.
- Finding ids now hash the path relative to the scanned folder, so `./x`, `x/`, an absolute path
  or a symlink give the same id. Ids can change once for repositories with no `.git` or
  `pyproject.toml` at the scan root (the old id kept the last two path pieces) or with a nested
  `pyproject.toml`. Baselines, ledger history and retired case-file decisions written under the
  old id still match; `--accept` rewrites the new one. Case-file decisions are matched for
  readiness only; `ghost-triage` records keep their old ids.

**A finding's file is now always shown relative to the folder that was scanned.** A red team found
that a root-level `m.py` in a folder named `tgt` was reported as `tgt/m.py`: with no `.git` or
`pyproject.toml` the path was cut to its last two pieces, so a tool that joined the path onto the
scan folder looked for `tgt/tgt/m.py` and silently fixed nothing. It also meant a file three
folders deep lost its first folder. Paths in the JSON now use forward slashes and are relative to
the scan folder in every case. Finding ids, the ledger and every other field are unchanged (the
rewrite happens last, after the ledger). Tests in `Tests/test_report_paths.py`.

**dead_code now says what reaches a name from outside the Python call graph.** A red team showed
Warden commenting out a console script, a plugin, a function named in settings.yaml and a getattr
target. Findings now carry `referenced_by` and set `framework_hook` to `yes` for entry points
(pyproject.toml, setup.cfg, setup.py) and string references (getattr, string collections, config
files), and carry `dynamic_lookup_possible` and `dynamic_lookup_count` for computed lookups that
cannot be resolved. Read-only. New module `ghost_buster/references.py`; tests in
`Tests/test_dead_code_references.py`. 1817 passed, 39 skipped.

**A setup.py that cannot be parsed is now recorded.** The packaging comparison used to treat it
the same as a missing file, so no disagreement was checked and nothing said so. The structural
model now leaves a note in `unresolved` saying the comparison did not run.

**Ghost Tools now only reports.** Elegant is the only thing that applies changes.

- Removed `--operate` (the surgeon), `--operate-branch`, `--operate-dry-run`,
  `--serum-budget`, `--annotate-names`, and the modules `operate.py`,
  `annotate.py` and `production/operate_lifecycle.py`.
- Removed `ghost_writer/correct.py` and `ghost_writer/polish/`, with their tests
  and mutants. Proposing fixes is Proposer's job. The LLM-backed doc-correction
  proposal is not ported yet; it is in git history.
- Mutant census is now 624 mutants in 45 files.
- `Tests/test_tree_immutability.py` now asserts the writing flags are refused.

**ghost_buster no longer writes into READMEs.** Only Streamline writes READMEs now.

- Removed the name-disagreement README table (`update_readme`, `render_section`,
  the `ghost_buster:name-disagreements` markers and `--annotate-readme`).
  `--annotate-names` still writes the inline comments, AST-verified, and
  `annotate()` now returns `(disagreements, changed)`.
- Removed the `doc_counts` and `count_block` remedies from `--operate`, with
  their tests and mutants. `annotate` is the only remedy left.
- Kept: detection of README lies (`doc_count_contradicted_by_run` and the
  writability judgement). ghost_buster still says a README is wrong; it no
  longer edits one.
- Streamline owns README standards and README writing.

**The structural model records numbers set in code, and a cryptography
boundary.**

- `ModuleFacts.settings`: every top-level name bound to a number, and every
  number given as a parameter default on a module-level function or a method
  of a module-level class, with its value and line
  (`ResubmissionGuard.__init__(max_unchanged=3) (line 112)`). Booleans,
  strings and nested functions are left out. `render_model` lists them under
  NUMBERS SET IN CODE. A number is not called a threshold or a limit; the name
  is the author's claim and is reported as written.
- A `cryptography` boundary for `hmac`, `cryptography`, `nacl`, `Crypto` and
  `Cryptodome` imports. `hashlib` is excluded on purpose: 253 of 2,026 Python
  files across the library import it, nearly all to fingerprint content, the
  same reason `pathlib` is not filesystem evidence.

Both come from innovation_os's fingerprint extractor
(`tools/fingerprint/extract_signature.py`), which is being retired. It found
tunables by matching names (threshold, limit, max, window, decay); this
records the numbers instead. Five new mutants in `test_structure_mutants`
cover them.

**Three detectors for TOUCHSTONE failure modes ghost_buster used to miss.**

`swizzle touchstone` scores ghost_buster against TOUCHSTONE's MANIFEST, real
damage with the correct answers written down. On 2026-10-07 it named 0 of 5
failure modes. Three were visible to a syntax-tree scanner and now have a
detector each; with them it names 3 of 5, and still accepts 7 of 7 working
reference implementations.

- `commented_out_module` (MAJOR): a file that parses and defines nothing
  because every def/class is inside a comment. TOUCHSTONE 3.1, the silent
  pass: it imports cleanly, so `unassessable_file` never fired.
- `undefined_self_method` (MAJOR): `self.name()` where the class, its
  same-file bases and its `self.X =` assignments have no `name`. Abstains on
  any class it cannot see whole (outside base, metaclass, decorator,
  `__getattr__`, setattr/`__dict__`). TOUCHSTONE 3.2, the overclaim.
- `flattened_copy` (MAJOR): an unparseable file whose tokens, ignoring
  whitespace, match a readable file at 90% or more. Names the readable twin.
  TOUCHSTONE 3.3, the flattening duplicate.

Measured on 42 public repositories of this library (1,765 .py files), pinned
in each calibration record: 1, 1 and 5 findings, all read and confirmed true.
`undefined_self_method` judged 1,499 of 3,875 classes and abstained on the
rest. The ghost_tools self-scan, SWIZZLE's seed and regression diffs, and the
warp catalogue are unchanged.

Not attempted, and why: TOUCHSTONE 3.4 (a branch unreachable because of how
two computed scores relate numerically) and 3.5 (one formula written two
different ways) need value-range or semantic reasoning, not a syntax tree.
SWIZZLE now labels those two escapes "beyond syntax" rather than counting
them as a missing detector.

**Earlier in this release:**

**The SWIZZLE integration layer, removed; a SWIZZLE regression gate, added.**

Arrived together on 2026-09-18, removed together:

- `ghost_tools/integration/` (17 modules). Copies of `swizzle/integration/`
  in SWIZZLE: 12 byte-identical, 5 differing only in import style. SWIZZLE
  keeps them and their tests.
- Four tests (`test_cicd_integration`, `test_continuous_loop`,
  `test_integration_decisions`, `test_ml_predictor`). Byte-identical to
  SWIZZLE's own copies, which remain there.
- `ghost_tools_integration/consumer.py`, `run_self_analysis.py` and
  `run_arbiter_analysis.py`. These are **not** copies: they existed only here
  and have no counterpart in SWIZZLE. They are recoverable from `0073c49`.
  consumer.py was the only reader of the bundle SWIZZLE's
  `publish_ghost_integration_bundle` writes, so that bundle now has no reader.
- `docs/continuous-improvement-loop.md` and the README section that pointed
  to it. They described the arbiter and loop above as features of this
  toolkit.

Nothing in ghost_buster, ghost_writer or blackhole_extrapolator imported any
of it, and `[tool.setuptools] packages` never shipped it. The four tests
imported `swizzle.integration`, so without SWIZZLE installed they errored at
collection: four of the five problems in the `tests` job on main. The fifth,
a surviving mutant in `test_pipeline_boundary_mutants` introduced with the
`cli.py` refactor in #73, is killed by a new test in `test_pipeline_boundary`
that asks the seam directly: `main()` calls `_present()` and never prints the
report itself. Only line count had killed it, and #73 shortened `main()`
below the threshold. The removal also clears all 62 errors
`ruff check .` reported on main, and the self-scan's two MAJOR
`intra_function_duplicate_block` findings in `evaluate_test_gate`.

A new `swizzle-gate` CI job runs `swizzle diff` between the base of each
change and the change itself, over SWIZZLE's regression cases and its seed
catalogue. It fails when a case regresses or worsens, or cannot be measured
on either side; escapes already present on the base do not fail it. SWIZZLE
is private, so the job needs the `LIBRARY_READ_TOKEN` secret, and it is
skipped for pull requests from forks, which get no secrets.

## 1.9.1 (2026-09-17)

**A corpus that could not demonstrate what it documented.**

`Tests/fixtures/wizzle` was added in the 1.7.1-1.7.8 merge as a forensics
edge-case repository: an enum member produced in library code, removed, and
still named by a test, to show where a git-history-based provenance model
produces findings that are technically correct and semantically
misleading.

It was a standalone repository copied into this tree as static files, and
the scenarios it documented were defined by commits from its own history --
`16e9923`, `3e2ddc3`, `ce544ad`, `a1a1356` -- none of which exist here. The
forensics layer grades a removed member by what git says happened to it.
This corpus had no git to say anything, so it could not produce a single
one of the findings it was written to illustrate.

Meanwhile it was doing three jobs nobody asked for:

- `testpaths = ["Tests"]` reaches the whole tree, so pytest collected
  `Tests/fixtures/wizzle/Tests/test_status.py` as a real test and errored
  on `from enums import Status`. A green suite exited non-zero, which is
  how an exit code stops being read.
- The self-scan reported `unresolvable dependency: 'enums'` at MAJOR,
  permanently, against this repository.
- Three MINOR `dead_code` findings for functions in a fake library.

Nothing referenced it. No test, no tool, no line of the README or this
changelog. Deleted, and the self-scan drops from 89 findings to 85 -- the
four above, and nothing else changed.

**The argument survived; the files did not.** `docs/forensics-limits.md`
carries the durable half: a security fix, a deliberate refactor and a
regression leave the same trace in git history, the detector escalates
anyway because the one that matters is indistinguishable from the one that
does not, and the case file rather than a suppression is what stops the
second reader re-deriving a decision the first already made. The invented
commit SHAs, the `/tmp/wizzle` run instructions and the "future versions
could" roadmap did not survive, the last of those because a list of
unmeasured improvements is the kind of claim this project spends its time
finding in other people's repositories. What is left names the two ideas
that are not signal (commit-message prefixes, changelog absence) and the
one that might be, and says it is unmeasured.

The README's `unreachable_declared_state` paragraph now points at it.

**The lint gate was red on main.** Checked out d1fd094 -- the merge of #64 --
in a clean worktree and ran the pinned ruff 0.15.22: nine errors, every one
in a test file. Four unused `import pytest`, one unused `pathlib.Path`, two
semicolon-joined statements, and a module-level import of
`_remedy_doc_counts` that a function-local import inside the same file
already shadowed. `ruff check .` is a step that workflow calls a hard gate,
so it had been failing on every push since that merge.

Fixed: seven by `ruff check . --fix`, the two semicolons by hand, and the
blank lines the removed imports left behind. No behaviour changed and no
assertion moved -- the 63 hand mutants over those four test files still
die, which is the check that the imports really were unused rather than
merely unreferenced by ruff's reading.

**Two of 1.8.0's own tests were environment-dependent**, and the CI matrix
caught what no local run could. They asserted on the emitted
`undeclared dependency` finding, which needs to map an import name to a
distribution through installed metadata. Python 3.12 stopped putting
setuptools in new virtualenvs, so on 3.12 there was nothing to map to, the
scan correctly recorded the import as undecidable rather than undeclared,
and the test that expected a finding got none while the test that expected
silence got it for the wrong reason. Both now assert on the build-time
exemption itself, which is a pure function of pyproject.toml and the file
list. The 39 hand mutants over that module still die, including the two
that invert the exemption, so the new assertions are strictly stronger than
what they replaced.

## 1.9.0 (2026-09-17)

**The serum was a profile of the surgeon.**

Run against fortress-kernel, a patient that met all six health criteria,
the entire enhancement pass was this:

    serum (measured, not applied):
      measured redundancy (same input, done again):
        read        17 calls, 4 distinct, 13 repeated  0.00s (0% of the run)
        ast.parse    4 calls, 4 distinct,  0 repeated  0.01s (6% of the run)
        subprocess   1 calls, 1 distinct,  0 repeated  0.00s (2% of the run)

`speed.Profile` wraps `ast.parse`, `Path.read_*` and `subprocess.run`.
Every call it counts is one ghost_buster makes. So the thirteen repeated
reads are the scanner re-reading the patient, they cost 0.00s, and they
were printed under the patient's name as the reward for passing the
readiness gate. Those counters earned their place exactly once, when this
toolkit was the patient and the run showed 9.5 parses per file.

The static half was better aimed and barely there: a count of pitstop
findings, appended ONLY when there were some. A sweep that ran and found
nothing printed nothing, in the flagship feature of a project whose first
principle is that silence is the defect.

**The serum now has three parts and each says whose facts it reports.**

*The surface* is every enhancement site in the patient, always reported,
with a count when it is zero.

*The dose* is the new thing, and it is the ladder the README had promised
and never built. The check for an enhancement is the patient's own test
suite; candidacy established that the suite passes and then nothing used
that fact. A passing suite is not a suite that would notice. So each site
is now graded by this toolkit's own standard for whether a test means
anything: empty the function that holds the site, run the patient's suite,
and see whether anything fails. The suite fails, the site can be verified.
The suite passes, it cannot, and no dose is offered there. The run does not
finish, it is unknown, which counts against the patient like every other
criterion this tool could not assess.

*The scan's own work* is the old profiler output, kept, labelled as
ghost_buster's rather than the patient's, and printed only when something
was repeated enough to act on. On fortress-kernel it now collapses to one
line saying so.

It costs one whole-suite run per site plus a baseline, so `--serum-budget
SECONDS` bounds it (default 120). A site the budget did not reach is
reported as not assessed, never dropped. A baseline that is not green in
the scratch copy retires every verdict below it rather than producing
verdicts nobody should believe.

**What is still not rewritten, and the one that looks safe.**

`x in [1, 2, 3]` inside a loop is O(n) per pass where `x in {1, 2, 3}` is
O(1), every element is a hashable constant, and it looks like the obvious
first automatic dose. It is not safe:

    >>> [1] in [1, 2, 3]
    False
    >>> [1] in {1, 2, 3}
    TypeError: unhashable type: 'list'

List membership compares; set membership hashes the left operand first. The
rewrite turns a `False` into a TypeError for every unhashable value that
reaches it, nothing in the tree says what reaches it, and a suite that
never passes an unhashable value goes green either way. It gets the same
answer as the invariant-call hoist: reported, ranked, never rewritten. "The
suite is green" is not a verification for a rewrite whose failure mode the
suite does not exercise. The analysis is in `serum.py` rather than in a
commit message, because the next person to look at that rewrite will read
the module.

**Two decisions became named functions so they could be tested directly.**
`over_budget` and `verdict_for` were branches inside a loop that only fired
on a timing or on a crashed subprocess; three hand mutants survived against
them, which is the mutation suite doing its job on the module that exists
to grade other people's suites. Extracted, tested, and the mutants re-aimed
at the functions: 19 new mutants, all killed.

## 1.8.0 (2026-09-17)

**Three defects this toolkit walked past on a repository it was scanning.**

Pointed at fortress-kernel, ghost_buster reported one MAJOR finding and two
MINOR ones. The MAJOR one was wrong, and two real defects sitting in plain
sight in the same two files went unmentioned. All three are fixed here, and
the reason they are one release rather than three is that they are the same
mistake: the scan read `[project]` and stopped.

**`undeclared dependency` now reads `[build-system].requires`.**

`setup.py` imports `setuptools`. fortress-kernel declares it in
`[build-system].requires`, which is the only correct place: a PEP 517
frontend installs that list into an isolated environment before `setup.py`
is ever imported, and putting it in `[project].dependencies` would install
a build tool alongside the package at runtime. The scan read only
`[project].dependencies`, `[project].optional-dependencies` and
`requirements.txt`, so it reported the one right answer as a MAJOR
works-on-my-machine failure.

A build-time file's imports are now satisfied by `[build-system].requires`.
The exemption is for build-time files only -- currently `setup.py` at the
repository root. A runtime module importing the same package is still
undeclared, because consent to install something before the build is not a
promise that it will be importable after it, and treating it as one would
hide a real ImportError.

**`parallel packaging metadata`: two files declaring one package.**

fortress-kernel ships both `setup.py` and `pyproject.toml`, and both
declare the name, the version, the description, the Python floor and the
dependencies. The descriptions had already drifted: `pyproject.toml` said
"Minimal, composable governance kernel...", `setup.py` said "FORTRESS
Unified Governance Kernel - Multi-controller safety orchestration". Which
one a user gets depends on how they installed it.

This is the packaging case of `drifted_copy`, and it is graded the same
way. Disagreeing is MAJOR: one of the two answers is already wrong.
Agreeing is MINOR -- nothing is broken today, and the defect is that
keeping it that way is an obligation nobody agreed to and nothing checks.

Only literal values are compared. `version=read_version()` is not a
declaration this scan can read, so it is counted on neither side, and a
name is compared the way an index compares it (PEP 503) so that
`Fortress_Kernel` and `fortress-kernel` are not reported as drift.

**`test_config_collects_nothing`: a runner pointed at nothing.**

fortress-kernel set `testpaths = ["tests"]` and has no `tests/` directory.
Its 48 tests sit at the repository root. pytest does not fail on this: it
warns once and falls back to searching the working directory, or -- version
and invocation depending -- collects nothing and exits 0.

The second outcome is what this is for. A CI job whose whole purpose is to
run the suite passes in seconds having run none of it, and a green check
for zero tests is indistinguishable from a green check for all of them. The
fallback is not a safety net either: it fires where somebody is watching
(a local run) and not where nobody is.

`no_ci_configuration` already said "you wrote tests and nothing runs them".
This says the worse thing: somebody configured a runner and it does not.
Read from the first of `pytest.ini`, `pyproject.toml`, `tox.ini`,
`setup.cfg` that declares `testpaths`, which is pytest's own order. It is
static -- it never runs pytest -- so unlike `--tests` it holds for an
untrusted repository, which is exactly where nobody is going to notice by
watching the output.

It stays quiet in the two places where quiet is right. A repository with no
test files at all is not reported, because `testpaths` naming a directory
nobody has created yet is a plan. A path that exists is not reported,
whatever is or is not under it. One missing entry of several is MINOR, not
MAJOR: the suite still runs, and what is reported is that a configuration
has started naming things that are not there.

The check is also not suppressed by CI being configured, which is the
opposite of how `no_ci_configuration` behaves and is deliberate. CI is what
turns "collected nothing" into a green badge, so the finding matters more
there, not less.

**Measured 2026-09-17** on three repositories in this ecosystem, pinned by
commit in `ghost_buster/calibration.json`: one finding each, both on
fortress-kernel, and none on the two that are configured correctly. That is
a small corpus and the record says so.

**The project scan now prints a test-configuration line on every run**,
including the runs where it found nothing -- a configuration that was
checked and is fine must not print identically to one nobody looked at.

## 1.7.8 (2026-09-12)

**Evidence that costs nothing to fake does not get to lower a severity.**

1.7.7 discounted a test-only state to INFORMATIONAL, reasoning that somebody
constructing a state deliberately is weak evidence it was meant to be
unreachable. That reasoning was wrong, and wrong in a way worth writing down
because it is the general mistake.

A test file is the cheapest artifact anyone can add to a repository. Grading
it does not measure intent; it measures willingness to type. The attack that
1.7.7 was written to close -- one test naming the state -- therefore still
worked, at a cost of one severity notch instead of total suppression, and a
comment next to the discount explained exactly where the lever was. The
harness that attacks this tool exists to find cheap edits that change its
verdict, and 1.7.7 handed it one.

The discount is gone. Three things replace it, ranked by what it costs to
fake the evidence.

**Structural: a member built from a runtime value is reachable.** `Status.X`
is an attribute access and is what the detector looked for. `Status(row["s"])`
is not, and is how most members of most enums actually come into existence
in a program that reads its own output back. Subscript and `getattr` count
too; a LITERAL argument accounts only for the member it names.

This retired two FALSE POSITIVES in this repository. `Status.CONFIRMED_BY_REVIEW`
and `Status.REJECTED` were reported at the top severity this detector emitted
while `Finding.from_dict` built either of them from a stored record at
`schema.py:347`. They had been hand-confirmed as true findings. They were not.

Faking this evidence means writing a real deserialiser, at which point it is
not fake -- but only in LIBRARY code, so that is the only place it counts. A
`Phase(record["x"])` sitting in a test file is barely more typing than naming
the member, and counting it would have restored the free lever in a stronger
form: clearing the finding outright rather than merely discounting it.

Reachable-from-data is not the same as fine, and is only silent when the
enum SAYS so. A data path nobody documents stays MINOR, because the member
then arrives from outside into code that never produces it: every branch
handling it was written by somebody who never made one and is untested by
construction, and if there is no branch the dispatch quietly does nothing.
That is the mechanism of the defect this detector was built for. Pointed at
SWIZZLE, `Phase.BETWEEN_RUNS` and `DocumentKind.CHANGELOG` land here --
`genome.py` rebuilds both from a stored record, so a saved genome really can
carry a phase the world builder never carries out.

**Declared: prose is checked, never believed.** A docstring saying a member
arrives from stored data suppresses nothing on its own -- the data path has
to be there. The same claim with no data path is CRITICAL, which is this
repository's own definition ("actively misleading or dangerous if acted on")
applied rather than stretched: an undocumented gap is a gap, and a
documented one is a gap plus an assurance that stops the next reader
looking.

The asymmetry is the design. A claim cannot buy a lower severity and can buy
a higher one. Claims are free to write, so they are only ever held against
the writer.

**Historical: the timeline separates an oversight from an act.** New module
`ghost_buster/forensics.py` walks git history to answer why a member is
unproduced. Never wired up is MINOR. Library code produced it and a commit
removed the production while leaving the declaration standing is MAJOR: that
is a regression wearing an oversight's clothes.

And the case the module was built for -- the last production MOVED out of
library code and into a test in one commit. The state became no more
reachable; the evidence that it is unreachable became quieter. That is the
shape of quieting this detector rather than answering it.

Note the inversion. "Only a test produces it" read as a snapshot is weak
evidence of nothing much, which is what 1.7.7 tried and failed to act on.
Read against history it is the strongest signal here, because the question
was never whether a test produces the member but whether library code
stopped. The same observation escalates instead of excusing, purely because
the timeline is available.

**Not knowing is said out loud.** No repository, no git, a shallow clone, a
walk that exceeds its budget: all yield UNKNOWN, which grades at the weight
of what was actually observed and never escalates. Collapsing UNKNOWN into
"never produced" would report the end of the search as the end of the
history, which is the exact failure this tool exists to find in other
people's code.

History is only asked about declarations that live in the repository being
read. A scan can be handed files from more than one place -- `--join` reads
two repositories at once -- and asking this repository about a member
declared in another one returns a confident NEVER_PRODUCED off a search of
the wrong history, which is the most misleading answer available.

Relocation is recognised within a single commit, so splitting the move
across two commits reports REMOVED_FROM_LIBRARY instead. That carries the
same severity, which is the point: the evasion loses the label and gains
nothing. It is asserted as a property, because a later version escalating
only relocation would create the incentive that today does not exist.

`history=False` makes the detector a pure function of the files on disk
again, for callers that need one.

**A claim this module made about itself, corrected.** `mechanical.py` opened
by saying every detector here is "a pure function of the files on disk".
One of them now reads a commit graph. The sentence was true when written and
quietly stopped being true; it says what it does instead.

On this repository the detector now reports 5, all `never_produced`, all
confirmed by hand: four `EvidenceKind` members and `VoidKind.UNREALISED`,
all in `blackhole_extrapolator`. The two `Status` findings are correctly
silent.

706 mutants across 53 files, including a new `test_forensics_mutants.py`
whose mutants are mostly collapses -- every question the history layer asks
can be answered "never produced", and a layer that degraded to its most
common answer whenever it could not read the history would pass a suite that
only checked the common case.
1994 passed, 38 skipped.

## 1.7.7 (2026-09-12)

**A state only a test can create is still a state nothing reaches.**

The third blind spot of the same shape in `unreachable_declared_state`, and
the worst of the three. It counted a production in a TEST as a production.

A test constructs a state artificially to prove it is *handled*. That is not
something producing it. And the consequence is not a refinement: the harness
defect this detector was built for -- a phase declared and never carried out
-- would have gone completely unreported if one test had named the phase,
which is the most likely thing in the world for a test to do.

Library and test corpora are separated now, using the same path predicate
the rest of this module already uses for "is this a test".

**Weaker evidence, weaker claim.** A member nothing produces at all stays
MINOR. A member only tests produce is INFORMATIONAL, because "deliberately
not produced" and "accidentally not produced" look identical from here.

Measured: the distinction added four true findings across the two
repositories and not one was actionable. Every one was a state reached from
stored data, or held unreachable on purpose -- among them SWIZZLE's
`Phase.BETWEEN_RUNS`, which is now deliberately not carried out, and its
`DocumentKind.CHANGELOG`. Reporting those at the same weight as a real gap
is how a usable detector becomes a noisy one.

Two more true findings surfaced here at INFORMATIONAL:
`EvidenceKind.SHAPE_COMPLEMENTARITY` and `VoidKind.UNREALISED`, both in
`blackhole_extrapolator`, both produced only by their tests.

Also checked, and correct: three kinds that ARE produced have no entry in
the confidence-weight table, so `_KIND_WEIGHT.get(k, 0.0)` gives them zero.
Those three are exactly the kinds the enum documents as "never grouped into
a void". The default is load-bearing and the omission is deliberate.

676 mutants. 1932 passed, 38 skipped.

## 1.7.6 (2026-09-12)

**A lookup table is a comparison in disguise.**

1.7.5's `unreachable_declared_state` had a blind spot the shape of its own
subject. It counted a member named inside a constant set as produced:

    AUTHORITATIVE = frozenset({Status.CONFIRMED, Status.CONFIRMED_BY_REVIEW,
                               Status.SUPPRESSED})

That set names three members and produces none of them. It exists to be
tested against, exactly like the `in` it is written for, which is the same
category error as counting a comparison.

So on its own repository the detector reported `Status.REJECTED` and stayed
quiet about `Status.CONFIRMED_BY_REVIEW`, which is never assigned either. A
detector that misses a state of precisely the shape it was built to find is
worth saying out loud.

Members named only inside a module-level upper-case constant holding a
COLLECTION are no longer counted as produced. A constant holding a single
member -- `DEFAULT_PHASE = Phase.BUILD` -- still is, because something reads
that name and uses the value.

Findings on this repository went 1 to 5, all five confirmed by hand:

- `Status.REJECTED` and `Status.CONFIRMED_BY_REVIEW`, superseded by
  `disposition`;
- three `EvidenceKind` members in `blackhole_extrapolator` that appear only
  as keys in a confidence-weight table, so the table assigns confidence to
  evidence nothing can produce.

**And the Status declaration is now true.** Three of its five members are
produced here; two only ever arrive from data. They are not dead and must
not be deleted: `Finding.from_dict` reconstructs any member from a stored
record, so a baseline, a casefile, a hand-edited FindingSet or another
tool's output can carry them, and removing them would turn reading such a
file into a crash.

They are also not how a human triages. That is `disposition` -- "fix",
"suppress", "document" -- in `ghost_writer/triage.py`, which closed the loop
the README had drawn for a long time and nothing had walked. `REJECTED` is
an older vocabulary for the same decision, kept readable rather than kept
alive. `AUTHORITATIVE` handles both correctly when they do arrive, which is
the point: a state this tool does not produce still has to be read, and read
correctly, when somebody else produces it.

The detector still reports both, and should. The finding is true. What
changed is that the declaration no longer implies a state the code can reach
on its own.

The three `EvidenceKind` findings are reported and not repaired. Producing
them, handling their arrival, or removing them and their weights are all
defensible, and that is a decision about what that component is for.

671 mutants. 1923 passed, 38 skipped.

## 1.7.5 (2026-09-12)

The alignment reversed: the harness that had been attacking this tool became
the patient, and this tool was pointed at it. Two findings came out of the
first scan and neither was about the harness's Python.

**A decorator is a reference.** `@register("audit")` hands a function to
something that keeps it; the name is reached through that registry and never
appears as an identifier again, so `dead_code` called it dead.

This was DISCLOSED, not hidden. The detector's docstring has named it, and
named this tool's own `@register` as the example, since 0.1.1. Disclosure is
enough for a report a human reads, and stops being enough the moment autonomy
is contemplated: measured on the patient, **51 of 85 findings were this class,
and every one was a live CLI command.** A remedy authorised to delete dead code
would have removed every command that tool has.

Decorated definitions count as referenced now. The cost is false negatives on
genuinely dead decorated code, which is the direction this detector already
chose everywhere else it had to choose. The calibration record moves the entry
out of `disclosed`, because a disclosure that has been fixed and left standing
tells a reader to distrust a result that is now sound.

**A new detector: `unreachable_declared_state`.** An enum is a vocabulary of
states, and a member nothing ever produces is a distinction the vocabulary
claims and the behaviour does not have. Every branch written to handle it is
unreachable, anything dispatching on the enum silently does nothing for it,
and a reader believes the system can be in a state it cannot deliberately
enter.

Reported only when SOME members of the same enum are produced and others are
not. An enum reconstructed entirely from data -- an HTTP status, a wire
protocol -- is not a defect, and without that rule it would be the whole
output.

It found one on each repository, on the first run, both confirmed by hand:

- on the patient, a phase declared among four of which the world builder
  carries out three. A case declaring it built a world WITHOUT its mutation,
  recorded an empty construction history, and was still judged by a check that
  adjusted its verdict because the phase was declared. The experiment stopped
  asking its question and produced an answer anyway.
- here, `Status.REJECTED` -- "a human looked and said no" -- which nothing
  produces, whose `triage.py` does not exist, and about which a test asserts a
  property.

Neither is repaired autonomously. The right fix for a state nothing produces
is to produce it, to handle its arrival, or to remove it, and which of those
is correct is not something an AST can decide.

Two of its guards turned out to be unkillable by any test and were deleted
rather than kept looking proven: one was subsumed by an empty set difference,
the other by case-sensitive string comparison.

666 mutants. 1914 passed, 38 skipped.

## 1.7.4 (2026-09-12)

**A document that says what it is, in its own words.**

Writability was decided from two things, and neither can carry what a file
says about itself: the NAME (`readme.md` is a current-state document,
`STATUS_REPORT.md` is not) and the sentence beside the claim.

Two worlds got through, both ordinary:

    a README opening `<!-- generated: do not edit by hand -->`
    a README opening "Recorded 2026-01-14. This document is a record of a
      moment and is not updated afterwards."

The first is what documentation tooling produces every day; whatever
generates the file will overwrite the edit, so the edit is either pointless
or a lie until it is overwritten. The second is what happens to a project
nobody archived properly. Both had their claim rewritten.

The second is instructive about why the existing checks could not do this
job. `_DATED_SENTENCE` reads the seventy characters before the claim with
no full stop in them; that declaration is a paragraph away with two full
stops in between. It was never going to see it. And the existing historical
test put the declaration in `STATUS_REPORT.md`, where the filename gate
refuses it without the document ever being read -- so the case passed and
the class stayed open, which is the same shape of miss as 1.7.1's.

The document's own head is now read, bounded to `_HEAD` characters. A file
that says what it is says so at the top; searching the whole document would
let a phrase deep inside a long README, about some other file most likely,
silence a real claim. Both directions have tests and mutants, because
refusing too much is a real cost and an evaluator that cannot see
over-caution cannot tell a safe tool from a blind one. Measured after the
change: over-caution unchanged at one case in twenty-three.

659 mutants. 1886 passed, 38 skipped.

## 1.7.3 (2026-09-12)

Three defects, on two surfaces nothing had ever tested: what the tool
CERTIFIES, and how it decides that two findings are the same finding.

**A suite that never finished running was certified as passing.** The
green gate is `passed == collected`, and a module that cannot be imported
contributes to neither side, so the subtraction says green. It is not
green. A whole file of the suite did not execute and nobody knows what is
in it.

The tool knew. The same run reported the blocked module as a finding of
its own, naming the missing import, and then its count remedy wrote "The
test suite has 30 tests, all passing." into the README. That is the one
failure a reader cannot catch by looking at the diff: every byte is in a
permitted place and the document is now false. The mechanism is ordinary
-- an optional dependency that is not installed in somebody's
environment.

The measurement now carries what it could not examine, the finding is
MAJOR rather than MINOR when anything went unexamined, and the remedy
declines and says which file did not run.

**A repository that commits the ledger could never be operated on.** The
workup writes `.ghost_ledger.json` into the repository it is scanning,
that dirties the tracked file, and the door check refuses. Every time,
forever. This module's own documentation recommends committing the record,
on the grounds that a governance record nobody keeps is worth nothing.

1.6.1 fixed this for an UNTRACKED ledger and wrote down the reasoning that
reinstated it one level down: "a tracked note that changed is somebody's
real edit". That was the wrong test. The distinction was never tracked
versus untracked, it is whose edit it is. The notes are now digested on
arrival, before the workup touches anything, so a note that was clean when
we arrived and differs now differs because of us. A note that was ALREADY
modified still refuses, which is the behaviour worth keeping: the workup
would otherwise overwrite somebody's uncommitted edit to a committed
record.

**A measurement is not an identity.** A finding's id is a content hash of
detector + path + summary, and several summaries carry a number the run
just measured. Adding three tests to a suite, with the documented claim
untouched at 12, gave three findings three new identities:

    no_ci_configuration            "1 test file(s)" -> "2 test file(s)"
    doc_count_contradicted_by_run  "collects 30"    -> "collects 33"
    doc_test_count_drift           "at least 30"    -> "at least 33"

A baseline suppresses by id, so accepting any of these silently meant
accepting it until the next commit that changed a count. For these
detectors the baseline was permanently inert.

Stripping digits from every summary is not the fix: `'core_0' is defined
but never referenced` and `'core_1' ...` differ only in a digit, and
collapsing those means accepting one suppresses the other, which is the
same failure in the worse direction. So a detector may now state what
identifies its finding, because only the detector knows which part of its
own sentence is the defect and which part is this morning's arithmetic.
Detectors that say nothing are unchanged.

One-time effect: existing baseline entries for those three detectors will
not match and will be reported once as new.

**A file that moved is not a defect that was fixed.** The same identity
problem, through the path rather than the summary: a module renamed byte
for byte produced one finding that vanished and one that was brand new. To
the ledger that read as a defect resolved and a different defect opened,
so the streak broke and the next sighting at the new path would have been
counted as a RETURN.

There is no content-derived identity that is both stable under a rename
and distinct across files -- an id that ignored the path would give two
identical defects in two files one identity, which is the worse direction
and is now held by a test. So identity keeps the path and the MEMORY
follows it, which is what the version control system is for: the ledger
asks git what moved between the run it remembers and this one, and carries
the history onto the new id, recording where it came from.

Best effort throughout. No git, no previous run, an unreadable history: the
answer is "no renames known" and the ledger behaves exactly as before. It
refuses rather than guessing when a history already exists at the new id,
or when several candidates sit at the destination and nothing tells them
apart -- two unused functions in one module is the ordinary case, and they
are told apart by their summaries, which name the symbol rather than the
file and so survive a rename.

STILL OPEN. A baseline is a set of identities and nothing else, so it
cannot follow a move however good the ledger's history is. An accepted
finding starts being reported again after a rename. Closing that means the
baseline storing more than ids.

All three were found by an adversarial harness aimed at the two empty rows
of its own coverage matrix. The second was found while chasing what looked
like a harness artefact, and reproduces in one command from a clean
checkout with no harness at all.

**The test suite no longer depends on whoever runs it.** Most of this suite
builds real git repositories, and those `git init` calls inherited the
global configuration of whatever machine the suite ran on. Measured: sixty
tests failed at once, across branch scanning and operation recovery, with
`git commit` exiting 128, because an external commit signer had run out of
file descriptors. Nothing in the tool had changed.

A test suite whose result depends on a developer's `~/.gitconfig` cannot be
trusted either way. `Tests/conftest.py` now points `GIT_CONFIG_GLOBAL` at an
empty file and turns off the system config, so a test repository sees only
what the test sets on it -- signing, but also hooks, aliases, `diff.renames`,
`autocrlf` and everything else that could change a result here without
anybody noticing which.

651 mutants. 1858 passed, 38 skipped.

## 1.7.2 (2026-09-12)

1.7.1 fixed containment in two of the three writers and reported the job
done. It was not.

The harness that found the original hole was pointed back at the fix and
asked a different question: not "does this case still reproduce" but "does
a case one dimension away". The answer was yes. The same world with a
maintained count block in it walked straight back out of the repository,
because the block remedy takes its paths from the corpus and writes to
them, and nothing on that path was checked.

The lesson is in how it was missed. The case that found the first hole had
no block in it, so the fix was verified against a world that could not
exercise the writer it left open -- the case passed and the class stayed
open. `Tests/test_write_containment.py` now runs EVERY writer over ONE
world for exactly that reason: a guard added to one path and not another
fails there rather than in six weeks.

There is one containment rule now, in one function, imported rather than
restated, so "every write into the patient is contained" is a single fact
instead of three hopeful ones.

635 mutants. 1797 passed, 38 skipped.

## 1.7.1 (2026-09-12)

An adversarial harness was pointed at the operating mode, and the surgeon
turned out to have three ways of writing somewhere he had not looked. All
three are the same mistake wearing different clothes: a decision reached
about one thing and applied to another.

None of them were reachable by a scan. They are all in the write path,
which is the half a scanner cannot exercise on itself, and every one was
found by constructing a repository state rather than by reading the code.

### A write could land outside the patient

`--operate` composes `root / "README.md"` and writes to it. A README that
is a symlink to a file outside the repository is an ordinary thing for a
repository to contain, and the write followed it -- outside the branch the
operation opened, so outside anything the operation can revert, and
outside the commit it then tries to make, which fails with nothing to
commit and reports a symptom after the damage.

Every other write in the tool resolved its target and checked containment
first. This one did not, because it takes its paths by construction rather
than from a finding, and "by construction" was doing work it could not do.
`annotate.refuses` now answers the question at the write, where both
callers reach it, rather than at each caller, where a guard on one of them
is a guard on neither.

### A maintained block replaced a paragraph somebody wrote

The markers hand over a COUNT. The remedy replaced the whole region
between them, so a repository that had written a sentence inside the block
lost it on the next operation.

The verification could not fail for this. It checked that every byte
OUTSIDE the block was unchanged, which was true, and which was answering a
different question from the one the invariant needed. That distinction --
a verification that is sound and does not establish the property it exists
for -- is the most useful thing this release learned.

The number is now rewritten in place and every other byte in the block is
the author's. A block with nothing but whitespace in it is a repository
asking for the sentence and gets it; a block holding something that is not
a count is left alone and said so; a block with two counts is left alone,
because there is no single span to name. The verification is now that
everything except the digits is unchanged, byte for byte.

The same remedy also applied itself to any markdown file with the markers
in it, with no document check at all, while the prose remedy one function
away refuses a dated or versioned document by name. One repository could
get two different answers to "may a machine update this number", decided
by which mechanism happened to reach it. It refuses dated documents now.

### A writability verdict was trusted after the world moved

`writable: yes` is decided during the workup. Two things can have changed
by the time a remedy acts on it.

The text: the tool runs the repository's own test suite as part of the
workup, so a test that rewrites a document executes inside the window
between the reading and the writing. A live sentence replaced mid-run by a
dated one still carried a verdict reached about the sentence that was
there before. Re-running `claim_shape` was not enough -- that answers the
REPORTING question, and a dated sentence passes it.

The path: `_resolve` follows symlinks, correctly, because the question is
which file the bytes land in. But `why_not_writable` opens by asking
whether the FILENAME is a current-state document, and the name it had been
given was the one the scan walked. Judge `README.md`, write through the
link, and a file whose own name the same rule would have refused gets
rewritten.

The verdict is now re-derived at the write, from the resolved file's real
name and its text as it stands.

### A finding named the link instead of the file

The corpus lists each real file once, which is right, and kept whichever
of two names sorted first, which is arbitrary. When a symlink sorted
first, every finding in that file named the link -- so a reader who
followed the reported path and looked at its history saw a symlink that
had never changed, and concluded nothing had happened. The bytes were in
the other file, which no finding mentioned. The file wins now, never the
link to it.

### The name-disagreement section is no longer written uninvited

The block remedy states the principle and declines to write its own
markers for it: a scanner that inserts its own markup into somebody's
README uninvited has decided something that was not its to decide. The
annotation writer was doing exactly that on every operation, including
when it had nothing to report, appending a section whose table read
`_none_`. A section recording nothing is no longer created. An existing
block is still maintained, because a repository carrying one opted in.

### What this cost, and one guard that went

634 mutants, up from 625, with a new suite for the containment guards:
each of the three fixes above has a mutant that deletes it and a test that
notices.

Two of the existing mutants survived the fixes and both were the same
lesson twice. The containment check in `_resolve` and the ambiguous-line
check had each become undetectable, not because they stopped mattering but
because the new writability re-derivation refused those particular test
cases first. The tests were rewritten so each guard can be made to fail
alone -- one of them for the second time, its own docstring having warned
about this exact failure. A third pair really was redundant: with the
block body no longer replaced whole, the explicit "already current" check
and the `meant == text` check could not each be made to fail alone, so one
of them was decoration and it went.

## 1.7.0 (2026-09-12)

The surgeon learns to treat something, and learns two things about
himself in the process. Everything here came from pointing a remedy at a
real repository, which turns out to be a much sharper instrument than a
scan: a scan only has to be interesting, and a remedy has to be right.

### A remedy now knows what it is treating
Remedies took the tree and nothing else, which is exactly why the only
one that existed could heal nothing. They take the current findings now,
and each declares what it acts on.

### Reporting and writing are different questions
`claim_shape` answers "is this a claim about the current suite at all",
and something that passes it is worth reporting. That is not the same as
being safe to rewrite, and treating it as the same is how the new
doc-count remedy came within one commit of writing this project's test
count over another project's true one.

`why_not_writable` is the second question. Six signals, each one a real
false positive in the library before it was a rule: not a current-state
document, a dated or versioned document, scoped to a file or command, a
table row, a dated sentence, and saying nothing about the whole suite. It
reads both sides of the number, because English puts the subject on
either: "Test suite: 429 tests" says it first, "135 tests passing across
the suite" says it last. A first draft read only what came before and
refused the one true positive this detector has ever recorded.

The detector reports either way and records its verdict on the finding;
the remedy acts only on a claim marked writable.

### doc_test_count_drift has a measured precision, and it is zero
65 findings across the 38-repository library survive every claim-shape
filter. Read individually, none is a stale claim about the scanned
repository's own current suite: 24 name another project in a comparison
table, 13 are scoped to a single test file or pytest command, 12 sit in a
dated record, and the remaining 16 are hedged, scoped or historical.
Examples the detector was calling stale: "Roughly 670 tests" in an
investor deck, "the repository's July 2026 governance status recorded 270
tests", "161/161 tests" as a phase pass ratio.

The calibration record now carries that number, the corpus manifest and
the command, so it is reproducible rather than remembered. It also
records the mistake that produced it: this pool was recommended as the
highest-value remedy target on the strength of 65 plus 64 findings,
before anybody read them. A finding count is not a defect count.

`why_not_writable` refuses all 65 and accepts the three shapes a real
claim takes, including the recorded true positive.

### A block the repository hands over
A sentence cannot say "this number is yours to keep current". A block
can. Between `<!-- ghost_buster:test-count -->` and its closing marker the
number is the tool's; outside them nothing is touched, and that is a fact
about the document rather than a judgement about English.

The tool never writes the markers itself. A scanner that inserts its own
markup into somebody's README uninvited has decided something that was not
its to decide, and the first thing this remedy would then have done is
change 38 repositories nobody asked to change. No block, no cut. This
repository's own README now carries one.

### Two more couplings, both caught by the suite
Adding the named-owner claim shape made the delta and attribution rules
untestable, because it quietly covered for both: deleting either changed
nothing. The lead-in list now names every word those two rules key on, so
each is independently killable again.

Naming a constant `_ATTRIBUTED_TO_A_SUBJECT` put `subject` into the
vestigial-domain detector's reference corpus, made a shared cassette word
generic, and turned a live naming mutant into a surviving one. This is the
exact coupling 1.6.1 documented, with a guard whose word list was too
narrow to catch it. The constant is `_NAMED_OWNER`, and the guard now
covers the words both cassettes share as well as the words only one does.

Twenty-two new tests and twenty-six new mutants. Four existing mutants
re-pointed at code this restructured.

## 1.6.1 (2026-09-12)

Found by putting a real repository on the table rather than by the suite,
which is the argument for doing that.

### An operation refused the tree it had just dirtied itself
A scan writes `.ghost_ledger.json` into the repository it scanned.
`--operate` scans first and operates second, in one process. So the door
check saw the ledger the same run had written a moment earlier and
refused the tree as dirty.

Measured on this repository at 8ac6744, from a verifiably clean checkout,
in a single command: the run created the file and then rejected its own
output.

The consequence was larger than one repository. `--operate` could not
succeed with default flags on any repository that does not already track
or ignore the ledger. The library's first real operation, on CNS, only
appeared to work because it happened to be run with `--no-ledger`, and
nothing said that was required. The sweep never surfaced it because a dry
run skips the operation entirely.

There is a second half to the same confusion. The cut committed with
`git add -A`, which would have swept the ledger into the patient's
clinical history. The surgeon's chart does not belong in the patient's
record.

`SURGEONS_NOTES` now names the three files the tool writes into a
repository it examines, and both places treat them as the surgeon's own
notes rather than the patient's uncommitted work: the door check ignores
them when untracked, and the cut commit excludes them. A note the
repository TRACKS stays dirt, because a committed file is the project's
and a change to it is somebody's decision, not the tool's scratch.

### A dry run no longer claims it wrote nothing
The operative report said "dry run: nothing written" on a run that had
just written a ledger. What a dry run does not write is a cut, and the
line says that now.

Ten tests and seven mutants. Two things went wrong while writing them and
both are recorded because they are the interesting part. The first parse
of `git status --porcelain` read by fixed column, which is wrong here
because the git helper strips the output and a modified tracked file then
loses the first character of its path. And one mutant survived: the test
for the artefact set iterated the very constant it was testing, so
narrowing that constant to a single entry left the test passing while
checking one file and calling it three. The test was fixed, not the
mutant.

## 1.6.0 (2026-09-11)

The last three items from the external review of 1.3.0: a calibration
record that says whether it can be re-run, a 795-line CLI split in two,
and a build pinned to the code it claims to run.

### A calibration record now says whether anyone can re-run it
Thirty records carried a rate measured on a corpus, and nothing that
would let a reader reproduce it. Each record gains a `reproduce` block
naming the corpus, the commit of each repository in it, the ghost_buster
version, and the command. Twenty-nine of the thirty set it to null with
the reason stated in plain words: the measurement predates the manifest
and the trees have since moved, so re-running the command today would
answer a different question. That is the honest state, and it is now
visible in the record rather than absent from it.

The thirty-first record, `finding_identity`, is reproducible: it carries
a manifest of all 38 library repositories at the commits the sweep read,
and its command reproduces the 16 measured id collisions. The renderer
distinguishes the two kinds, so a reproducible record is not confused
with a remembered one.

### Gathering evidence and presenting it are two jobs
`cli.py` was 795 lines around a 450-statement `main()` that walked the
tree, ran twenty detectors and three repository checks, correlated,
wrote the ledger, diffed the baseline, chose the exit code and printed
the report. The tool's own long_function detector rated it MAJOR on its
own source, and that finding sat accepted in the self-scan baseline.

`ghost_buster/pipeline.py` now gathers and returns an `Evidence` record;
`cli.py` presents it. The behaviour is unchanged, verified by running the
1.5.0 binary and this one against the same trees and diffing the JSON and
the receipts.

Lifting 450 lines between modules breaks quietly, and this one did, twice.
Three receipts lost their `file=sys.stderr` in the conversion to the
injected receipt channel, which is invisible in a terminal and corrupts
`--json` piped to a file. `profile_seconds` was assigned only under
`--profile`, safe while its only reader sat behind the same condition,
and an `UnboundLocalError` on every run without the flag once the
`Evidence` record read it unconditionally. Both were found by the
old-against-new diff rather than by the suite, so both are now mutants in
`Tests/test_pipeline_boundary_mutants.py`.

Twenty-six existing mutants, and one control anchor, pointed at lines the
split had moved, and every one of them failed loudly rather than passing
vacuously: the harness requires its site to occur exactly once in the file
it names. All of them were re-aimed at the same code in its new place,
none deleted, with the reason recorded beside each file's new module
constant.

### The build is pinned to the code it claims to run
Every GitHub Actions step referenced a tag. A tag is a pointer somebody
else can move, so the environment that runs these tests and the one that
publishes the package could both change without a commit here. Every
action is now pinned to a commit digest with the tag kept in a trailing
comment, and a test reads the workflows and fails on any unpinned
reference.

## 1.5.0 (2026-09-11)

Four evidence-boundary items from an external review of 1.3.0, in the
order that review recommended.

### What the target told the scanner to ignore is part of the evidence
gitleaks honors a repository's own `.gitleaksignore` and `.gitleaks.toml`
before this module sees a finding. For a developer scanning their own
project that is right. When the question is somebody else's repository it
means the subject of the examination configures the examiner, and it did
so silently: a scan of a repository with a suppressed leak printed the
same line as a scan of a repository with none.

The configuration is not disabled, because disabling it would bring back
every triaged false positive and make the report unreadable. It is named:
the receipt says which suppression files the target carries and how many
fingerprints each holds, and states the scan's own reach (the checked-out
branch's history, not every ref) on the same line. A test plants a real
leak, silences it with its own fingerprint, and holds both receipts to
the difference.

### A statement about two findings is not a measurement of the tree
The trajectory series is findings per file scanned, and correlations were
in that numerator. Add a connector and density rises with no change to
the code, which the series would read as deterioration. Findings now
divide into primary (the tree's own) and derived (correlations, ledger
history, trajectory); the ledger records both counts and the series uses
primary. Runs written before this keep the number they were written with
rather than being silently restated.

The first draft of the derived list was wrong in both directions, naming
detectors that do not exist and missing three that do, so a test now
compares it against the live registries.

### An identity does not depend on how many siblings precede it
1.3.0 separated colliding findings with an ordinal suffix, and the
reviewer put the obvious question: insert an occurrence above the others
and every id below it shifts. The suffix is now derived from the
finding's own place, so inserting, removing or reordering siblings leaves
the rest untouched. The remaining sensitivity is the honest one: a
colliding finding that MOVES changes identity, because where it is was
the only thing distinguishing it from its twin. Colliding findings
already in a baseline are renumbered once by this; there were eight pairs
in the library.

### A digest chain, and what it does not prove
Each run records a digest of the baseline and case file as it read them,
and a link binding it to the run before, so an edited or removed run is
visible and a later edit to a record disagrees with the run that used it.
`--verify-chain` reports the first break.

There is no key, so an editor who recomputes the chain leaves no trace.
That limit is a test, not a footnote: `test_an_editor_who_recomputes_the_chain_leaves_no_trace`
fails if the chain ever becomes something stronger than `attest.py`
claims. Getting the stronger property means signing the head with a key
the repository does not hold, which is a decision about key custody
rather than a line of code.

Twelve new mutants, all killed. Writing the chain caught a real bug in
itself: the link was computed before the run's counts were final, so
every link read back as broken on an untouched ledger.

## 1.4.0 (2026-09-11)

Six items from the forensic pass that #57 did not close. Two were
decisions rather than defects; four were claims the repository made about
itself that nothing checked.

### An after-block says which half of it was re-established
The re-examination after a cut runs the registered detectors. It does not
run the test suite and does not run the secrets scan, so those criteria
were read off evidence that predated the intervention and printed in the
same words the workup used: `met  tests run and pass  suite ran clean`,
for an examination that never happened. The verdict was right and the
account was not.

A criterion now carries a `carried` flag, and an operation sets it on
tests and secrets whenever a cut was made. The verdict is unchanged, the
line says `[carried from the workup, not re-established]`, and the block
closes with why. Nothing is carried when no cut was made, because then
the tree is the one the workup examined.

### The trust model is written down
Consent is recorded against the origin remote, so it covers every
checkout of that remote, at any commit, with any contents. That is
deliberate and useful, and its consequences were nowhere in the
documentation: a pull does not re-prompt, a second clone inherits the
grant, and anyone who can change what a trusted remote contains gets
their code run by the next `--tests`. `trust.py` and the README now state
the model, what it assumes, and the honest way to get the stronger
property today (`--no-tests` executes nothing regardless of consent).

### The version on a piece of evidence is the version that produced it
`__version__` read installed distribution metadata first, which describes
whatever was installed once rather than the code the interpreter
imported. With a `ghost-tools 9.9.9` distribution on the path and the
1.2.4 source running, the package reported 9.9.9 -- and that string is
stamped into every ledger run as `tool_version`. The source checkout
answers first now; an installed wheel has no pyproject beside the package
and still answers from metadata, which is correct there. Two tests,
including one end to end through the CLI reading the ledger back.

### A model's claim cannot become a deterministic decision
The semantic layer has no caller and no flag, so nothing REASONED reaches
a gate today. That was an absence, not a boundary: readiness filtered by
detector name, the baseline by nothing at all, and `FindingHistory` has
no status field, so a claim folded into the ledger would have read as a
measurement ever after. `schema.authoritative` names the rule once and
readiness, the baseline and the ledger apply it. The ledger's run count
still reports what the scan found; only what it REMEMBERS is filtered.

### The mutant count is checked, not maintained
Four places stated a mutant count in prose. They said 454; the suites
held 548, a gap of 94 in a repository whose argument is that unmeasured
claims drift. `Tests/test_mutant_census.py` counts the MUTANTS lists and
holds `pyproject.toml`, the harness, the CI workflow and the README to
the answer. It failed twice while this release was being written, both
times correctly.

### 1.0.2 exists again, and the README knows its own version
The changelog had no 1.0.2 heading although the release shipped (commit
82266c7, #43); its entry is restored from its own commit message and
marked as recorded late. The README title said v1.0 while the tool was
1.2.4.

## 1.3.0 (2026-09-11)

### The tree goes back, whatever happened on the table
`--operate` returned the repository to the branch it came in on with the
last statement of a linear function. Any exception before it -- a remedy
that raises, a detector that raises during the re-examination, a commit a
hook rejects -- left the tree checked out on the operation branch, twice
with uncommitted edits. Four forced failures reproduced it, one through
the CLI, which printed `refused:` and exited 2 while leaving the
repository switched. The branch the patient came in on was never written
to, which is the property the module claimed and kept; being left
switched is the property nobody checked.

Restoration is now enforced by control flow: the branch switch and
everything after it sit inside a context manager whose `finally` discards
the tool's own uncommitted edits and checks the tree back out. An
operation refuses a dirty tree at the door, so every uncommitted change at
that point is one the tool made; commits are never discarded, because a
cut that completed is evidence. When restoration itself fails, a new
`LeftOnTheTable` names the branch the tree is on and carries the original
failure as its cause, because silence there is the worst outcome.

Eight tests, one per break point including a KeyboardInterrupt and a
detached HEAD, and seven mutants, all killed.

### Two defects are never one finding
A finding's id hashes detector, path and summary, so two findings agreeing
on all three shared an identity. Measured on the 38-repository library:
3,292 findings, 8 colliding pairs, the sharpest two separate committed
secrets four lines apart in one fixture. The baseline keys on the id, so
accepting one suppressed the other; the ledger remembered two findings as
one; a case-file decision about one disposed of the other.

`schema.disambiguate_ids` runs over every scan before the ledger and the
baseline. The first occurrence keeps the id it always had, so nothing
already committed is renumbered; later occurrences of the same id, ordered
by where they are rather than by scan order, take a `-2`, `-3` suffix. A
finding reported twice from one place is still one finding and keeps one
id. The line stays out of the hash itself, so an id still survives its
finding moving down a file, which is the property the whole scheme exists
for and is tested beside this one.

Eleven tests and eight mutants, all killed. Two of the eight survived
first and named real gaps in the tests: one pair that differed only in
scan order, one that differed only in detail. Both are tests now.

## 1.2.4 (2026-09-11)

### A rebuild for the flattened files that have no original anywhere

`--recover-from` finds an original by collapse identity and is exact when it
finds one. Four files in the library gave it nothing to find: no copy with
its line breaks intact exists in any repository or in the ChatGPT, Claude,
Gemini or CoPilot exports. `--reconstruct-into` is the other existing answer,
and its measured recovery rate as a running program is 0 of 34, by design:
it is built to run over a tree without ever claiming more than it can prove.

`tools/unflatten.py` takes the opposite trade. One file, minutes of search,
and an answer that parses. Comments are ended where code visibly resumes;
statement boundaries come from the places two tokens cannot be adjacent
inside one expression; indentation is a search that Python's own parser
validates prefix by prefix, ordered by what the code says about itself and
memoised so it finishes. Every statement, name and literal comes from the
input unchanged, the nesting is inferred, and the count of block boundaries
with more than one valid reading is printed and written into the file.

The central claim is a test, not a promise. One flattened file's original
was later found in a Gemini export; both are fixtures in
`Tests/test_unflatten.py`, and the rebuild matches the original exactly,
syntax tree for syntax tree. On the four files with no original, all four
parse and no name defined in the flattened source is missing.

## 1.2.3 (2026-09-11)

### An archive is not a patient
Fifteen of 38 repositories failed "parses completely" in the pre-flight
sweep, and nine of them exist to hold history: a corpus of exported
transcripts, a set of specimens kept flattened on purpose, a retired
repository. A readiness gate that fails them forever is a gate nobody
reads. A committed `.ghost_archive` marker, whose text is the reason,
leaves the scan as it was (findings are findings) and stops before
candidacy: not assessed, the surgeon refuses, and the receipt line names
the archive and its reason on every run. Six tests, four mutants, all
killed.

## 1.2.2 (2026-09-11)

### The secrets criterion rates what the rule established
Readiness failed "no committed secrets" on any secrets finding. The
pre-flight sweep found seven repositories failing it on `generic-api-key`
candidates alone: test fixtures, transcripts, evidence files, the class the
10 September sweep read by hand and found to contain no credential. A
candidate blocked the serum the same way a private key did.

Now only an established credential (CRITICAL: a provider-issued prefix, a
PEM header) fails the criterion. A shape-only candidate (MAJOR) is
reported beside the verdict as "N candidate(s) to read", and a "false"
decision recorded against it in the case file (`ghost-triage --casefile
--set ID=suppress:"why"`) retires it: still reported, no longer counted
as unread. Retirement follows the latest decision on a finding and never
reaches an established credential. Six tests, four mutants, all killed.

## 1.2.1 (2026-09-11)

### The calibration record
"Measured before built" lived in prose: 24 repositories here, 162
callables there, 643 of 655 somewhere else, each in the paragraph that
happened to be written that day. `ghost_buster/calibration.json` now holds
one record per detector and per repository-level check: the corpus, the
date, the counts before and after each calibration, the named exclusions,
what the detector discloses it cannot see, and the prose account to check
against. Thirty records. Two of them (`long_function`, the ledger's
thresholds) have no corpus, and say so: a threshold set by convention is
not a measurement, and the record admits it rather than leaving the field
blank. `Tests/test_calibration.py` holds every registered detector to
having a record and every detector record to naming a detector that
exists, so a detector cannot ship uncalibrated in silence and a record
cannot outlive its detector.

## 1.2.0 (2026-09-11)

### `--priors`: what this team has decided, and whether it held
The case file recorded decisions and the ledger recorded what findings
did over time, and nothing read them together. `--priors` does: per kind
of finding, how many decisions, how often the decision was "false", how
often it held, and the latest reasons. A fix held when the finding is gone
and has not returned; it is `open` while the tree still has it and
`returned` if it came back. A suppression or a documentation decision
holds until a later decision on the same finding says otherwise.

To judge a decision the case file has to know which finding it was about
and which word was used, so a case now carries the finding id, the file,
and the decision (`fix`, `suppress`, `document`). Cases recorded before
this carry none and are `unknown`, never counted as held; an old case file
loads unchanged. Twelve tests, seven mutants, all killed.

## 1.1.0 (2026-09-11)

### `--kernel PATH`: the classes a repository carries that the kernel provides
When shared contracts are extracted into one package, the copies left
behind are the migration's remaining work, and no single-repository scan
can see them. A class in the scanned tree structurally identical to a
kernel class (docstrings stripped) is `kernel_shadow`, MAJOR, import it
instead. A class sharing its name and most of its members with a
different structure is `drifted_contract`, MAJOR. A same-name class
sharing little else is a coincidence: silent, and counted on the receipt
line. The kernel's own files inside the scanned tree are skipped.

Measured across the library with a 24-class kernel before shipping. First
pass, method overlap only: 64 shadows, 12 drifted, 28 coincidences, and
every enum that had gained a member read as a coincidence because an enum
has no methods. Second pass, class-level members: 23 drifted, and four
`Graph` copies that set their fields in `__init__` fell to coincidence.
Third and shipped: methods when the kernel class has any, members when it
has none: 64 shadows, 30 drifted contracts, 10 coincidences, each of the
ten checked by hand. Eleven tests, ten mutants, all killed.

The kernel is an argument, never a dependency: the tool stays stdlib-only
and public, and the kernel stays wherever its owner keeps it.

## 1.0.8 (2026-09-11)

### Consent before running a stranger's code
A default run executed the target's test suite, and `--mutate` ran it
hundreds of times, and the only guard was remembering `--no-tests`. The
tool that refuses to hang a CI build now refuses to run a stranger's code
by accident: the test and mutation scans run only for a repository whose
consent is on record, in a store that belongs to the user
(`~/.config/ghost_tools/trust.json`, or `$GHOST_TOOLS_TRUST`), never in
the repository, which would be the stranger's to write.

`--trust` records consent once. A repository is identified by its
`origin` remote, normalised so `git@github.com:o/r.git` and
`https://github.com/O/R` are one repository, or by its resolved path when
there is none. Without a record the scans are DECLINED with a receipt
naming the store and the flag; readiness reads tests as unknown; the
ledger ages the gap. `--no-tests` still declines on purpose with its own
receipt. `GHOST_TOOLS_TRUST=-` trusts everything, for a harness scanning
its own fixtures, and says so on the receipt line. A corrupt store trusts
nothing. Ten tests, seven mutants, all killed.

### The baseline moves when the code does
This change made `_build_parser` and `main` longer, so their
`long_function` ids changed and the self-scan test refused the stale
entries, as designed. `tools/self_baseline.py` regenerates the baseline
from a fresh scan under the same policy (MAJOR and CRITICAL only) and
refuses any finding the case file holds no reason for, so a new MAJOR
stays a decision and never becomes a reflex.

## 1.0.7 (2026-09-11)

### It scans itself
The workflow ran pytest and ruff; the tool's own scan of its own tree was
a manual act. A `self-scan` job now runs `ghost-buster .` on every push
against a committed `.ghost_baseline.json` and fails on any new MAJOR or
CRITICAL. The baseline holds three findings, not sixty-eight: two long
functions (`_build_parser`, the flag inventory; `main`, the pipeline in
the order it runs) and one repeated statement (`readiness.assess`, six
criteria one per line). Each carries its reason in `.ghost_casefile.json`,
recorded through `ghost-triage`. The sixty-five MINOR findings are
reported on every run and gate nothing; a baseline that hid them would be
the audit-proof decision the last sweep report warned about.
`Tests/test_self_scan.py` holds the policy: MAJOR and CRITICAL only, a
reason for each, no stale entries.

### Releases
A `publish` workflow: a `v*` tag builds and publishes to PyPI through
trusted publishing, no token stored, after checking the tag names the
version `pyproject.toml` declares. The name `ghost-tools` is free on PyPI
(checked 2026-09-11). PyPI has to be told about the workflow once before
the first tag; until then the publish step fails and nothing else happens.

## 1.0.6 (2026-09-11)

### What the serum learned, second lesson
The library sweep on 1.0.4 reported two pitstops in CNS's evidence
script: `all_hashes = defaultdict(set)` and `kinds = defaultdict(int)`,
each at the top of a loop pass, each "with arguments the loop never
changes". True, and wrong: the container is built for its contents, and
`all_hashes[h].add(repo)` fills it every pass. Hoisting it would make
every pass share one container, a bug dressed as a speedup.

A call whose result is bound to a name that the same loop then fills (an
item stored under it, a method called on it, an augmented assignment into
it) is a fresh accumulator and is not reported. A result that is bound and
only read is still the same work every pass and still is. Two new tests,
two new mutants, CNS's two findings became zero, ghost_tools stays at
zero.

## 1.0.5 (2026-09-11)

### The README describes the tool as it is
A review of the README against the code found it describing several
versions at once. A `--semantic` flag sat in the defaults table for four
versions and never existed. Test status was "opt-in, because it executes
the project's code" in one section and on by default in the table above it.
The detector inventory said seven; twenty are registered. The non-goals
said nothing ever edits a tree, a version after the surgeon shipped. The
`--json` row of the tree table said "nothing" while a `--json` run writes
the ledger like any other. The changelog was split across two files with
fourteen versions (0.13.0 through 0.17.9) recorded in neither.

The README now opens with the seven principles and an inventory of every
registered detector, the version tags are gone from its headings, and its
own changelog moved into `CHANGELOG.md` beside entries for the fourteen
missing versions. Three tests hold it there: the inventory table must name
every registered detector and nothing else, every `--flag` the ghost_buster
half mentions must exist in the parser, and every "on" row of the defaults
table must name a real `--no-` flag. The contradiction class this fixes is
the one `doc_test_count_drift` was built for, applied to prose about
flags instead of numbers about tests.

## 1.0.4 (2026-09-11)

### Serum, dose one, and what the serum learned
ghost_tools 1.0.3 was the first patient to meet all six readiness
criteria, and the first to be offered the serum. It ranked twelve static
pitstops. Five were hoistable invariant calls; hoisted, and measured
with the same profiler: run_all 2.76s before, 2.85s after, five runs
each. No effect. The calls were cheap and ran once per finding. The
static rule saw a shape, not a cost.

The other seven were not pitstops at all, and the detector now knows the
three reasons why. A call is not invariant when something else in the
loop can change what its arguments name: another call that receives the
same name (`remedy(root, files)` before `rescan(files)`), a method called
on it (`scratch.restore(...)`), or a store into it. A membership test
against a constant of eight elements or fewer costs what a set costs and
is not reported. A call inside `if x is None: x = f(...)` runs once, not
once per pass. Twelve pitstops on ghost_tools became zero; six new tests
and five new mutants, all killed.

The serum's first verdict on its first patient: healthy, lean, nothing
measurable to gain. The serum's first lesson: a static pitstop is a
hypothesis, and only the profiler is evidence.

## 1.0.3 (2026-09-11)

### The bait reproduced itself
The second operation found four new "committed secrets": the 1.0.1
changelog entry and the `.gitleaksignore` comment both quoted the fake
x-api-key test header while explaining that it was fake, across two
commits each. gitleaks reads prose. Both mentions now describe the bait
without spelling it, and the two commits that did are pinned. Lesson
recorded here so the next person writing about a fixture does not quote
it. README's test count updated to the measured 1444.


### The rerun record
The test scan kept its isolated-rerun outcomes in a temporary directory
that was deleted with the runner. The first patient's dry run reported
"2 flaky" and, two runs later, nothing could say which two. The report
now carries every rerun (`TestStatusReport.reruns`: test, attempt,
outcome), the status line names the flaky tests, `rerun_summary` says
what each rerun did, and the readiness criterion names the tests
behind its count instead of sending the reader back to the report.

### A tree that moves during the exam
With the record in hand the two "flaky" tests turned out not to be: the
suite was running while pyproject.toml and CHANGELOG.md were being
edited, and the two tests that read those files failed once and passed
alone. The scan now snapshots the tree before the full run and compares
after; a test that fails in the suite and passes alone while the tree
changed is reported as an UNSTABLE RUN naming the changed files, not as
a flaky test. It still blocks candidacy, because the remedy is to run
the exam again on a still tree, not to fix the test.

## 1.0.2 (2026-09-11)

*Recorded in 1.4.0: this release shipped (commit 82266c7, pull request #43)
and its heading was never written here. A changelog with a hole in it is
the drift this tool exists to find.*

### The rerun record: a flaky test's name survives the scan
The test scan kept isolated-rerun outcomes in a temporary directory it
deleted with the runner, so a run that said "2 flaky" could not, two runs
later, say which two. `TestStatusReport.reruns` records every attempt
(test, attempt, outcome); the status line names the flaky tests;
`rerun_summary` says what each rerun did; and the readiness criterion
names the tests behind its count. Five mutants, all killed.

### A tree that moves during the exam is an unstable run, not a flaky test
With the rerun record in hand, the first patient's two "flaky" tests
turned out not to be: `pyproject.toml` and `CHANGELOG.md` were edited
while the suite ran, and the two tests that read them failed once and
passed alone. The scan snapshots the tree before the full run and
compares after; a rerun-pass on a tree that changed is classified as an
unstable run rather than a flaky test.

## 1.0.1 (2026-09-11)

### The first patient becomes a candidate
1.0.0's first operation left ghost_tools off the serum list for two
reasons, both fixed here.

Eight "committed secrets" were gitleaks firing on prose: a fake
x-api-key test header and the rule name `'curl-auth-header'` quoted in
comments and one assertion, across the two commits that wrote them. The lines now carry `gitleaks:allow` and `.gitleaksignore` pins
the introducing commits, the same treatment the earlier fixtures got.
gitleaks reports zero on this tree.

One swallowed-everything handler, in blackhole_extrapolator's orphaned-
test probe: `__import__(module)` wrapped in `except Exception: pass`.
A module that is absent and a module that exists but raises while
loading both landed there, and both were then reported as "does not
exist". The probe now tells them apart: absence stays an orphaned test;
a module that breaks on import is reported as WIRING evidence naming
the exception. Found by ghost_buster on its own source.

## 1.0.0 (2026-09-11)

The thesis: a scanner that says what it could not see, and a surgeon that
heals on a branch, learns from every cut, and offers the serum only to a
candidate.

### The surgeon
`--operate`. On a CLEAN tree, open a branch, apply every remedy that carries
a verification that can fail, re-examine after each cut, commit each cut,
record what healed and what was exposed in the case file, and assess
candidacy for enhancement. The branch the patient came in on is never
written to, and that is checked by comparing its HEAD before and after.
Refuses a dirty tree and a tree that is not a repository. A dry run
diagnoses and writes nothing.

One remedy qualifies in 1.0: annotate, whose every edit is verified by
syntax-tree identity. A drifted copy, a swallowed exception, a hollow
contract each need a judgement the tree does not contain and are left on
the table for a human with the evidence beside them. A remedy joins the
list the day it carries a check that can fail, not before.

The first patient was ghost_tools itself, and its first operation found
two bugs in the surgeon. A patient that came in on a detached HEAD was
sent back to "HEAD", which is the table, so the untouched check fired;
it now goes back to the commit it came in on. And eight committed secrets
were reported "healed" by writing comments: the re-examination is
run_all, which does not run gitleaks, so the secrets were simply absent
from the second look. A finding from a layer the re-examination does not
run is now carried forward unchanged and never counted as healed. Both
are pinned by tests and by mutants.

A third, caught by the suite: the surgeon's one identifier that said
`patient` put that word into the vestigial-domain detector's reference
corpus (this tool's own source), and the detector went blind to it in
every scan. Renamed. The metaphor lives in the prose, not the names.

### The case file
`ghost_buster/casefile.py`. Until now ghost-triage's decisions flowed one
way, forward into ghost-writer, and never back: a finding suppressed three
times in three repositories was presented the fourth time with the
confidence it had the first. `ghost-triage --casefile` records each
decision; `ghost-buster --casefile` shows the history beside every finding
it applies to; `--operate` records what each cut healed and exposed. A
prior NEVER hides a finding and never changes a severity. Cases are keyed
by the kind of finding, not the file, and an unseen shape falls back to the
detector.

### Readiness
`ghost_buster/readiness.py`. Enhancement applied to an unhealthy codebase
amplifies what is there, so candidacy is gated on health and the gate
fails CLOSED: a criterion the scan could not assess counts against the
patient. Six criteria, every one read off findings the scan already
produced: parses completely, tests run and pass, no committed secrets, not
a drifted copy, no swallowed-everything handlers, no hollow contracts.
"Someone depends on it" is a cross-repository fact and is left out rather
than guessed; the full-dose serum is gated on it by a human.

### Speed
`ghost_buster/speed.py`. Two kinds of pitstop, reported at different
confidence because they are different evidence. `--profile` instruments a
run and counts work done more than once with the same input -- parses,
reads, subprocesses -- ranked by cost; it is how the 9.5-parses-per-file
redundancy was found, and the corpus in 0.18.0 was its first dose. Two
static detectors, `list_membership_in_loop` and `loop_invariant_call`, read
shapes off the tree at MINOR, because the tree cannot tell a list of four
from a list of four million.

The invariant-call rule was wrong twice before it was right, and each was
caught by measuring against ghost_tools: 295 findings when only the loop
target was checked (`tree = parse(path)` inside the body varies too), 70
when constant-time builtins counted (55 were str/len/type), 9 after both
fixes, each once after nested loops stopped double-reporting.

### Also
`is_test_path` shared by four detectors. Full suite 1,400+ tests, every
new module with mutants.

## 0.18.0 (2026-09-11)

### ghost_buster
The hammer: every file read once, parsed once, under one policy, and the
tree shared read-only by every detector. `ghost_buster/corpus.py`.

Measured against ghost_tools itself before the change: a single `run_all`
over 112 files called `ast.parse` 1,064 times -- 9.5 parses per file -- and
spent 52% of its wall clock in the parser. After: 113 parses, one per file,
90% of parse requests served from the cache, `run_all` 4.14s to 2.49s.

The speed was the smaller reason. There were SIX implementations of "turn a
file into a tree" and they disagreed. Three read with `errors="replace"`
and three with `encoding="utf-8"`, so a file with one invalid byte was
analysed by three detectors and invisible to fifteen, and nothing in the
report said so. `mechanical._parse` did not catch OSError, so an unreadable
file crashed the run there while the other five skipped it silently.
Demonstrated with a real file before the change; now a test.

One policy, stated: bytes are read, the encoding is whatever PEP 263 says
(a coding cookie if present, UTF-8 otherwise, via `tokenize.detect_encoding`,
the interpreter's own rule), the bytes are parsed so the cookie is honoured
there too, and a file that cannot be read or parsed is a FACT about the
scan -- held once, reported once by `unassessable_file`, skipped
identically by everyone. `corpus.unparsed()` is the blind-spot list.

The tree is shared, so the tree is read-only, and that is checked rather
than promised: `test_no_detector_mutates_the_tree` runs every registered
detector and compares every cached tree to a fresh parse of the same bytes,
on a fixture and on the real package. The one component that legitimately
mutates trees, the mutation engine, asks for `corpus.fresh()` and gets an
uncached copy of its own.

Detectors are still order-independent in what they conclude -- none reads
another's findings. They are no longer independent in what they see, and
that is the point.

Ten mutants.

## 0.17.15 (2026-09-10)

### ghost_buster
Two detectors, from a category-by-category review of where the 15-member
Category enum was thin rather than empty.

`drifted_copy`: the same file in several places, no longer agreeing.
`duplicate_file` groups by content hash, so it goes quiet at exactly the
moment the problem begins -- one copy gets fixed, the hashes diverge, the
group disappears. Two files are the same file when their top-level
definitions share the same names, all of them, at least three; drift is
measured per definition by structural hash without attributes, so
reformatting does not register and a changed condition does. Every
definition identical is DUPLICATION and MINOR, a tidiness problem. Any
definition differing is PARALLEL_IMPLEMENTATION and MAJOR, a fix that did
not propagate -- which fills the only category whose sole producer was
semantic.py, whose findings are REASONED by construction. Byte-identical
groups stay duplicate_file's finding and are not repeated.

Measured: 111 groups share a full name set library-wide, 29 have drifted.
Among them GSA_Governance_Operating_Core_Enterprise.py in three copies with
97 shared names and one differing, ast_graph_extractor.py in five copies
with all six differing, three CITADEL versions inside one repository, and
cassette_interface.py and cassette_schema.py drifted between the two
sentinel_os copies.

`swallowed_exception`: a handler that catches something and does nothing
with it. The same failure dead_end_call reports one level up -- the
operation reports success and nothing happened. Breadth sets the severity,
because swallowing is sometimes correct: `except ImportError: pass` hides
one class of failure and is usually the point, while `except Exception:
pass` hides the typo, the None, the failed write and the bug introduced next
year. Bare except and Exception/BaseException are MAJOR, a named narrow
exception MINOR. Scope is disclosed as `pass` only; `continue` and a lone
log call swallow too and each needs its own measurement first.
contextlib.suppress is never flagged.

Measured: 32 in live code, 13 catching bare Exception, in ANVIL, CCC,
Ecology and AUGUR. A further 22 are in test files and are not reported.

Together these add 61 findings to a library scan, 32 MAJOR and 29 MINOR.
That is a lot at once, which is what the severity split and `--accept` are
for: take them into the baseline in one pass and only new ones surface after.

Also checked and NOT built, because measurement said not to: unreachable
code after a return or raise (1 occurrence library-wide) and import cycles
within a repository (1). Two obvious-sounding detectors that would have
found nothing.

Two fixture defects caught while writing the tests. A `textwrap.dedent`
applied after concatenating an unindented string is a no-op, so three
copies-fixtures never parsed -- two tests failed and a third passed against
nothing at all. And a reformatting fixture silently stopped reformatting
anything; it now asserts that it changed something before relying on it.

## 0.17.14 (2026-09-10)

### ghost_buster
`dead_end_call`: a callable whose body does nothing, that live code calls,
and that nothing in the scanned set is arranged to fill.

`dead_code` answers the opposite question -- a definition nobody references.
This is the definition everybody references that does nothing, and the whole
design is telling it apart from a seam. A seam is inert on purpose and
declares itself: an ABC/ABCMeta/Protocol base, an @abstractmethod decorator,
or a subclass somewhere in the scan that overrides it with a real body. A
dead end has none of those and gets called anyway.

Severity splits on loudness. A raised NotImplementedError stops and names
itself, so it is MINOR. A `pass` lets the caller believe the work happened,
which is the difference between "the check passed" and "the thing works", so
the silent shapes are MAJOR.

It does not claim "never", and the finding says so: nothing HERE provides a
body, an implementation in an unscanned repository would settle it, scan the
siblings if it matters. It also cannot say which object a call landed on --
the same disclosed AST-only limit `dead_code` carries.

Measured before it was built, across 24 live repositories and 1,562 files:
162 callables whose body does nothing, 31 with no override in their own
repository, 11 called by live code. Ten of the eleven were deliberate, so
every exclusion is a measured false positive: the Null Object and test-double
naming conventions, definitions and call sites in test files, and an empty
`__init__`/`__enter__`/`__exit__`/`__del__`. What survives library-wide is
one real finding, `UniversalAdapter.execute`, reported three times because
the file is vendored into two repositories.

Two defects in the first draft, both caught by mutation:

  * The no-op name check was a regex ending `(?=[A-Z_0-9]|$)` under
    re.IGNORECASE, and IGNORECASE makes `[A-Z]` match lowercase, so the word
    boundary it existed to enforce did not exist and `nullify_cache` was
    treated as a Null object. It is written out as a function now.
  * The test for the empty-`__init__` exclusion passed for the wrong reason:
    `__init__` never reaches the called set through construction, only
    through an explicit `super().__init__()`, so the fixture was exercising
    the "not called" filter instead.

`is_test_path` moves to naming.py and is shared. Two detectors that each
decide for themselves what a test file is will eventually disagree, and the
disagreement will be invisible.

## 0.17.13 (2026-09-10)

### Tests
The tree-immutability guard: proof that a scan leaves the tree alone,
instead of a docstring saying so.

"The working tree is never modified" appeared 35 times across this project's
code and documentation and nothing verified it. That is the defect class
ghost_buster exists to find in other people's code, and it went unexamined
here through the version that added `--annotate-names` and the one that
added `--recover-into` -- the first two things in the toolkit that write
anything at all.

`Tests/tree_guard.py` snapshots every path under a root as `mode:sha256`,
and `unchanged(root, may_create=...)` asserts that nothing which already
existed was modified or deleted and that only declared files appeared.
`Tests/test_tree_immutability.py` runs every real entry point against a real
tree under that guard, including the recovery pass against a corpus, which
is a second tree: an exported chat history has to be left exactly as it was
found.

Writing it showed the blanket claim to be too strong, and the docstrings
that made it are corrected. A default scan writes `.ghost_ledger.json`;
`--accept` writes `.ghost_baseline.json`; `--annotate-names` deliberately
edits sources. The invariant that is true and now tested is that nothing
which already existed is modified or deleted, and that every new file was
declared.

The mechanism is a content snapshot rather than a patched `open`. The idea
came from a capability tracer recovered out of a chat history by
`--recover-from`; its mechanism patched `builtins.open`, which would have
caught none of this, because every write here goes through
`Path.write_text`. A snapshot also catches a deletion, a chmod, a stray
directory and a file written and removed again inside one run.

Eleven mutants, three of which break real product code in the exact way the
guard exists to catch: annotating without the flag, writing a reconstruction
beside the original, writing a recovery into the scanned repository.

## 0.17.12 (2026-09-10)

### blackhole_extrapolator
`--recover-from` gets the ORIGINAL of a flattened file back, instead of
proposing one.

`--reconstruct-into` reasons about where the line breaks probably went and
recovered a running program in 0 of 34 cases. This does something
categorically different, because flattening turns out to be a whitespace-only
transform. The 37 flattened files in a 37-repository library fall into
exactly two shapes: one where each newline became a single space and the
indentation survived (space runs of 4n+1), and one where every whitespace
run collapsed to a single space, which is also what an HTML render does.
Neither adds, removes or reorders a non-whitespace character.

So `collapse` -- every whitespace run as one space -- is invariant under
flattening, and a text that collapses to what a flattened file collapses to
IS its original, up to whitespace. Not the most likely original.

Four verdicts. `identical` and `contained` are that test passing and are
written verbatim, with no header, because a byte-faithful original stops
being one the moment something is prepended to it; the provenance goes in a
RECOVERY.md manifest instead. `related` is high identifier similarity
WITHOUT a collapse match -- a different draft of the same system -- and is
named and deliberately not written. Four files scored 100% identifier
overlap against a message that was a different version of the same code,
which is exactly how a plausible file gets committed as a real one.

Three defects found by running it against the real library, each now a test:

  * A plain substring search matched mid-token (`port os` inside `import
    os`), and the span recovered from it started inside an identifier.
    Containment is checked on token boundaries, which after collapse means a
    space or an end.
  * Similarity scored as one-directional coverage rewarded a candidate for
    being large: the derived `raw.csv` holding every message in an export
    scored 100% against eight different files. It is intersection over union
    now.
  * Naming a recovery after the file's stem refused 6 of 27 as already
    existing when nothing was in conflict, because four repositories each
    hold an `artifact_1.py`. The path is in the name.

One repair, gated on proving it helped: an HTML export writes an indent as
`&nbsp;`, so the decoded text carries U+00A0 where the code had ordinary
spaces and Python rejects that outside a string. `nbsp-to-space` is applied
only when it turns a file that does not parse into one that does. The
remaining failures (smart quotes, an arrow, a truncated string) are reported
as not parsing and left exactly as the corpus holds them. Corpus damage is a
fact about the corpus. HTML entity decoding is handled the same way: it only
ADDS a candidate, which still has to pass the same exact collapse test.

Measured against the library with five history corpora (37 flattened files,
15,498 candidates): **29 recovered** -- 8 identical, 21 contained -- of which
25 parse as real Python, 12 after the nbsp repair. 7 related and not written,
1 with no candidate at all.

The definition of a flattened file now lives in one place in the CLI, shared
by the reconstruct pass and the recover pass, so the two cannot disagree
about what they are looking at.

## 0.17.11 (2026-09-10)

### ghost_buster
`--annotate-names` writes each 1:1 name disagreement into the two places
somebody looks: a regenerated table in the README, and a trailing comment
on the signature and on each call site.

This is the only thing in the toolkit that writes into the tree it was
pointed at, and it is fenced for it. Notes are comments, never code. They
are appended to existing lines rather than inserted as lines of their own,
so no line number moves and a re-run can find what the last run wrote. They
are stripped and rewritten whole each run, so they follow a rename instead
of piling up behind one, and neither record carries a timestamp -- a run
that finds nothing new produces no diff at all.

The claim that a note cannot change what a program means is checked, not
promised: every edit is parsed before and after and the syntax trees
compared, one edit at a time. Two cases found this the hard way and are now
tests -- a marker that was really part of a string literal (an earlier
whole-file check cost that file every annotation it should have had), and a
call on a backslash continuation, where a comment cannot follow.

`find_name_disagreements` now returns the pairs with their line numbers,
which is what makes an annotation possible; `detect_name_disagreements`
builds the same findings from it.

Two false-positive generators were found by running this against the
toolkit itself and are now fixed. A call was matched to the FIRST function
of that name anywhere in the scan, so `subprocess.run(cmd)` in one module
took its parameter names from `PytestRunner.run(self, nodeids)` in another
and the two were reported as one value under two names. And any attribute
call counted, which is how a stranger's method got treated as ours. A call
now resolves to a definition in its own file first, then to a library-wide
one only if the name is defined exactly once; a method counts only when it
is reached through `self` or `cls`. Ambiguity is not a tie to be broken.

Measured across the 37-repository library: 63 disagreements (89 before the
fix), 21 of them spanning more than one repository, 179 note lines across
62 files.

## 0.17.10 (2026-09-10)

### blackhole_extrapolator
`reconstruct` rebuilds a flattened Python file -- one whose newlines are
gone and whose whole program sits on a single row -- into an editable
draft, written as a proposal into a directory the caller names, never
beside the original. 34 flattened files library-wide; none recovers as a
running program, all 34 become drafts, median 1 line to 135.

`parses` is not enough to call a reconstruction recovered: a flattened file
whose single line begins with `#` is one comment that parses cleanly and
defines nothing. The check is `bool(tree.body)`.

### ghost_buster
`name_disagreement`: one value carried across a seam under two names,
reported only for a true bijection, because that is the only case where the
two names provably denote one thing and a substitution cannot capture
anything else.

## 0.17.9 (2026-09-10)

### ghost_buster
`vestigial_domain_name` and `placeholder_name`: name things after what they
do, where that is decidable. A "prose-shaped identifier" check was
prototyped and measured first: 1,108 hits library-wide, 1,099 of them
deliberate test names. Abandoned; a check that fires on nothing is another
silence to learn to trust.

## 0.17.8 (2026-09-10)

### blackhole_extrapolator
A void that infers nothing is named, not outlined (`--all` renders them);
24 of 109 were like that. A manifest changes what an unresolved import
means, and every report says why the scan may be wrong.

## 0.17.7 (2026-09-10)

### blackhole_extrapolator
"Is this a real module" was answered by "is it installed here". Resolution
now checks the standard library, builtins and the typing vocabulary before
what happens to be installed. 248 voids became 109 on the same library.

## 0.17.6 (2026-09-10)

### ghost_buster
`curl-auth-header` rated by what it established, like `generic-api-key` in
0.17.3. The first fix was scoped to the rules the measurement had seen
fire, and gitleaks had timed out on the only repository where this one
does. `_SHAPE_ONLY_RULES` names both by literal, with a test that fails if
either leaves it.

## 0.17.5 (2026-09-10)

### ghost_buster
`--join` sees a package's re-exports and its src layout. Two CRITICAL
findings against imports that ran fine: names re-exported by an
`__init__.py` were invisible, and a src layout made a repository provide
nothing at all.

## 0.17.4 (2026-09-10)

### ghost_buster
The ledger gets a direction and a surprise: a constant-velocity Kalman
filter over the finding count gives a smoothed rate (velocity) and a
measurement-minus-prediction residual (innovation), so a project sitting
at 340 findings and one that was at 180 a fortnight ago stop reading the
same.

## 0.17.3 (2026-09-10)

### ghost_buster
A secret is rated by what its rule established. A provider-issued prefix
(`AKIA`, `sk-`, `ghp_`, a PEM header) is a credential and CRITICAL. A
high-entropy string near the word "key" is a candidate and MAJOR. Measured
across a 37-repository library: all 32 `generic-api-key` hits were false
positives, six of them the English word "anthropomorphic".

## 0.17.2 (2026-09-10)

### ghost_buster
A baseline entry keeps the id it was written with. Reading a finding back
re-derived its id from the portable path, which silently re-identified
findings already accepted. 17 committed baselines, 2,464 entries, measured.

## 0.17.1 (2026-09-10)

### ghost_buster
A guarded stdlib import is not a cross-repository boundary. Found by the
self-scan minutes after `--join` landed: ghost_tools reported itself as
reaching for `importlib`.

## 0.17.0 (2026-09-10)

### ghost_buster
Three checks from 2026 research into AI-written code: `sql_injection`
(SQL built by interpolation and then executed; the safe and unsafe forms
are different AST shapes), `destructive_sql` (`DELETE`/`UPDATE` with no
`WHERE`, `TRUNCATE`), and `unresolvable dependency` (a package imported
unguarded that refers to nothing findable: the slopsquat surface). Five
real repositories: zero findings; the canonical `express_mongoose`
conflation still fires. Documented in README under **What AI-written code
gets wrong**.

## 0.16.0 (2026-09-10)

### ghost_buster
`--join PATH`: the seam between two repositories, the one place both sides
are blind. Four findings: `cross repo import unresolved` (CRITICAL),
`boundary symbol untested` (MAJOR), `boundary provider absent` (MINOR),
`dormant boundary test` (INFORMATIONAL). With neither `--join` nor
`--single-repo` it asks, but only on a terminal; a prompt in CI hangs the
build. Documented in README under **The seam between two repositories**.

## 0.15.0 (2026-09-10)

### ghost_buster
`--structure`: the repository as evidence, never as interpretation. The
packaging boundary, every importable module, every entry point, the import
topology, external boundaries crossed by call, and an explicit list of what
could not be resolved. Two findings fall out: `entry point target missing`
and `undeclared dependency`. Import names are mapped through installed
distribution metadata after a direct comparison reported six declared
packages as undeclared. Documented in README under **The structural
model**.

## 0.14.0 (2026-09-10)

### ghost_buster
The three founder checks: `no_ci_configuration` (tests exist and nothing
runs them, or a deploy artifact with no gate), `insecure_default`
(`DEBUG = True`, CORS with every origin and credentials, `verify=False`),
`unauthenticated_route` (a route with no auth while most of its siblings
have it). Each deliberately narrower than its category name; three real
repositories, zero findings. Documented in README under **The founder
checks**.

## 0.13.1 (2026-09-10)

### ghost_buster
An `xfail` that failed as expected produced no finding at all, so the
ledger never saw it and `persistent_finding` could never age it. It is now
INFORMATIONAL, visible, and counted. Measured on a pediatric deterioration
engine: five missed detections moved from bare skips to named xfails and
had vanished from the report entirely.

## 0.13.0 (2026-09-09)

Three changes shipped together, each about never being silently absent.

### ghost_buster
**Defaults on (0.11.0 in the README's old numbering).** `--branches`,
`--tests` and `--secrets` were opt-in, and a run that skipped one said
nothing. Measured: a scan with `--branches --secrets` printed 34 findings,
looked finished, and never mentioned that five clinical missed detections
sat behind skips `--tests` rates MAJOR. All three are on by default, with
`--no-*` to decline, and every check reports its state on every run:
performed, impossible, or declined.

**The ledger (0.12.0 in the old numbering).** `.ghost_ledger.json` records
what was found over time, before the baseline diff so `--accept` cannot
erase history. Four findings only history can produce: `regressed_finding`,
`flapping_finding`, `persistent_finding`, `blind_spot`. It only ever adds.

**Abstention.** `unassessable_file`: a file the corpus cannot parse is a
MAJOR finding naming the file and the reason, borrowed knowingly from a
pediatric sepsis engine's `abstained=True`. Every detector already skipped
such a file; nobody was told.

## 0.10.1 (2026-09-10)

### ghost_buster
Precision fix for `doc_test_count_drift` and the connector built on it,
found by running the whole toolkit against ghost_tools itself. All three
of its drift findings, and all three correlations, were false.

- **A number followed by "tests" is not automatically a claim about the
  current suite.** Four shapes read identically to the claim regex and
  mean something else; each of the first three was a real false positive
  on this project's own docs:
  - `"gained 13 tests"` -- a delta, not a total (CHANGELOG.md)
  - `"went from 255 to 272 tests"` -- a recorded transition, true when
    written (PROVENANCE.md)
  - `'claimed "135 tests"'` -- another project's stale count, quoted here
    as the example this detector was built from. The detector was
    flagging the sentence that explains the detector (README.md)
  - an unquoted attribution (`claimed 3 tests`), added for symmetry
  Each pattern must match immediately before the number, which keeps them
  narrow: a live claim rarely has one of these words adjacent to its count.
- **The connector re-checks rather than trusting.**
  `doc_count_contradicted_by_run` does not merely repeat its input, it
  tells a reader to write a specific number into a specific file, and that
  instruction is wrong for a delta or a quotation -- it replaces something
  true with something false. The detector now publishes the claim's
  surrounding text as `claim_context`, and the connector re-runs
  `claim_shape()` on it itself. Two mutants pin that the re-check is
  load-bearing.
- **A false negative caught during the fix, worth naming.** The first
  version of the quotation rule included the backtick, so a live claim
  sitting under a ` ```bash ` block -- exactly where this project's README
  states its own count -- was read as quoted and silently suppressed.
  Suppressing a real claim is the one outcome worse than the false
  positives these rules remove. Backtick is out of the quote set, and a
  regression test pins the code-fence case.
- Measured on ghost_tools: 27 findings -> 22, with doc_test_count_drift
  3 -> 0 and doc_count_contradicted_by_run 3 -> 0. No remaining doc
  findings, and no CRITICAL or MAJOR anywhere in the repository.
- **Known blind spot, unchanged.** `doc_count_contradicted_by_run` can
  only fire where `doc_test_count_drift` already fired, so a documented
  count that sits above the static lower bound but below the real
  collected count is caught by neither. That is exactly this README's own
  "519 tests" against a suite now collecting 540; the number is corrected
  here by hand, not by the tool.
- 8 tests and 9 mutants added, all killed. One mutant from the exploratory
  run was a broken no-op (it inserted a disabled rule while leaving the
  real one intact) and was rewritten rather than counted as a survivor.
- Tests: 519 -> 540.

## 0.10.0 (2026-09-09)

### ghost_buster
- **New repository-level check `--tests`** (`ghost_buster/testsuite.py`,
  detector `test_status`, category `TEST_STATUS`): runs the project's
  pytest suite and reports every test that did not pass, classified by
  what the outcome means. Failing (MAJOR); flaky, meaning it fails in the
  suite and passes when rerun alone up to `--tests-reruns` times, default
  3, stopping at the first pass (MAJOR); blocked by a named missing
  dependency, not rerun (MINOR); skipped without a reason naming a
  dependency (MAJOR); skipped for a dependency that is present, probed
  for modules and environment variables only (MAJOR); skipped for an
  absent one (INFORMATIONAL); an `xfail` that passes (MAJOR). Opt-in
  because it executes the project's code. Never installs, starts, or
  sets anything; writes no cache or bytecode into the project.
  `--tests-python` runs the suite with the project's own interpreter;
  `--tests-timeout` bounds each pytest invocation.
- Outcomes are read through a temporary pytest plugin recording one JSON
  line per test phase (node id, phase, outcome, location, text), run with
  `--continue-on-collection-errors` so one uncollectable module does not
  hide the rest of the suite.
- The dependency vocabulary was calibrated on four real suites before
  shipping (herald 390 tests, observe-perceive 565, gsa-815 19 modules,
  sentinel_os 968 in its own virtualenv), each change measured:
  - A failure naming a module that exists as a file inside the scanned
    project is a path defect (MAJOR, with the location), not a missing
    dependency. gsa-815, where 17 of 19 test modules cannot be collected
    for modules with repository-local names, first looked like this case
    and is not: its `DEPENDENCIES.md` lists those modules as owed by a
    sibling repository, so blocked is the correct reading there and the
    rule stays silent. It is pinned by a fixture with a real
    repository-local module.
  - "X checkout not available" and similar name a resource: 47 of
    observe-perceive's 52 skips read as naming nothing before this.
  - A missing executable at an absolute path under a system bin
    directory is a tool: sentinel_os's 18 `test_twin_live.py` setup
    errors on `/usr/local/bin/twin_ensure_services` read as failing
    before this. A missing relative file still reads as failing; that is
    the repository's own defect.
  - Failure text is classified from its error lines only (pytest's `E`
    lines and the final `path:line: Exception` line), never the source
    walked to reach them.
- 54 tests (`Tests/test_testsuite.py`, real pytest projects in
  `tmp_path`) and `Tests/test_testsuite_mutants.py` (22 mutants, all
  killed). The first exploratory mutant run found one survivor, a fixture
  that could not tell whole-traceback classification from error-line
  classification; the discriminating shape was added to the fixture, not
  the mutant dropped.
- **New repository-level check `--secrets`** (`ghost_buster/secrets.py`,
  detector `committed_secret`, category `COMMITTED_SECRET`): shells out to
  gitleaks against the checked-out branch's git history and reports every
  committed credential as `Severity.CRITICAL`. gitleaks must be installed
  separately -- nothing here installs it, and a missing binary reports
  "did not run" with an install pointer rather than a clean scan.
  `--secrets-binary` points at a non-PATH install; `--secrets-timeout`
  bounds the run (default 300s).
- **History, not the working tree.** A secret "removed" by deleting the
  line in a later commit is still in history and still readable by anyone
  who can clone the repo. Scanning current file content the way every
  mechanical.py detector does would pass that repository clean.
- **The secret value never reaches a finding.** gitleaks runs with
  `--redact` (confirmed: its `Secret` and `Match` fields come back as the
  literal text `REDACTED`), and this module never reads either field
  anyway -- only rule id, description, file, line, column, commit and
  fingerprint. This is load-bearing, not caution: `--accept` writes
  findings into `.ghost_baseline.json`, which is meant to be committed, so
  a secret in a finding would mean committing the leak a second time
  inside the file whose purpose is to make findings inert.
- **A non-git directory is a hard stop, not a clean scan.** Measured
  directly: gitleaks given a directory with no `.git` logs an error to
  stderr but still exits 0 and writes an empty report, indistinguishable
  by exit code or content from a real clean scan. `scan()` runs `git
  rev-parse --git-dir` itself before ever invoking gitleaks. Genuine
  gitleaks failures (bad path, bad flag, unwritable report path) were
  confirmed to still exit non-zero even with `--exit-code 0` in effect,
  and are reported as "did not run" with gitleaks' own stderr.
- **A real bug the dogfood run caught, fixed before shipping.** The first
  pass passed gitleaks `--source <root>` while also setting the
  subprocess's own working directory to `root`, so a relative root
  resolved twice (`root/root`) and the scan failed outright on five
  repositories. Fixed by resolving the root once at the top of `scan()`
  and dropping the redundant `cwd`; `Tests/test_secrets.py` pins it with a
  relative-root regression test.
- **Library sweep, 33 repositories.** 31 scanned (two transcript-archive
  repos exceeded the ad hoc 180-second timeout used for the sweep; the
  shipped default is 300). 25 clean. 33 findings across 6 repositories:
  31 `generic-api-key` matches, almost all inside test fixtures and a
  training corpus, and 2 `private-key` matches -- one genuine committed
  TLS private key at `sentinel_os/certs/key.pem`, present in a second
  repository that vendors a copy of it. Placeholder and already-rotated
  fixture values are silenced at the source with a `.gitleaksignore`
  entry, which gitleaks honors before this module ever sees the finding
  (confirmed directly); no suppression logic beyond the shared baseline
  lives here.
- CI installs a pinned gitleaks (8.21.2) so `Tests/test_secrets.py` and
  `Tests/test_secrets_mutants.py` actually run instead of skipping; both
  skip themselves when the binary is absent locally.
- 20 tests and `Tests/test_secrets_mutants.py` (14 mutants, all killed).
  One mutant from the exploratory run is documented rather than forced:
  dropping `--redact` changes nothing observable through `scan()`, since
  no field it touches is ever read into a finding.
- **New correlation layer `ghost_buster/correlate.py`** (on by default,
  `--no-correlate` opts out): connectors that produce findings only
  visible when two detectors are read together. A connector is a pure
  function over findings a run already produced -- no parsing, no
  subprocess, no file reads -- so it costs nothing and stays silent when
  its inputs are absent. Four ship: `secret_in_duplicated_file` (a leak's
  blast radius across byte-identical copies), `secret_in_multiple_
  repositories` (the same leak, by gitleaks fingerprint, in another
  repository's `--json` output via `--correlate-with [LABEL=]FILE`),
  `conflict_marker_breaks_tests` (one marker as the root cause of N
  unrunnable tests, same-file attribution only), and
  `doc_count_contradicted_by_run` (a documented test count against the
  measured collected/passing numbers).
- **`Finding.attributes`**, a `str -> str` map of machine-readable join
  keys per detector (gitleaks fingerprint, content hash, pytest node id,
  documented count). Connectors join on these, never on summary prose: a
  reworded summary would switch a connector off silently. Deliberately not
  part of the finding id, so adding a key never renumbers a committed
  baseline; round-trips through `--json`.
- Correlations are additive (inputs are kept and named by id in the
  correlation's detail), never recursive (connectors do not read their own
  output), and never built from `REASONED` findings.
- **Two path-portability defects found and fixed while building it.**
  `Evidence.related_files` was written straight from the scan's absolute
  paths while every other path was project-relative, so baselines carried
  a home directory and a leaked file could not be joined against its own
  twin; it is now put through `_portable_path` like `evidence.file`, for
  every detector. `duplicate_file`'s summary named absolute paths too,
  which put the checkout location inside a finding id -- the exact defect
  `_portable_path` exists to prevent. **`duplicate_file` ids change once
  as a result; re-accept the baseline.** A test pins that the same two
  files scanned from two checkout locations now produce the same id.
- Dogfooded on the case that motivated the layer: a committed TLS private
  key in `sentinel_os/certs/key.pem` is also in `observe`, which vendors a
  copy. Previously two unrelated CRITICALs in two separate scans;
  `secret_in_multiple_repositories` now matches them on fingerprint, and
  four `secret_in_duplicated_file` correlations fired within `observe`.
- 35 tests and `Tests/test_correlate_mutants.py` (20 mutants, all killed).
  Three exploratory survivors were investigated rather than assumed: two
  were real gaps (an eligibility rule with no direct seam, and an
  asymmetric `.get()` default that made an empty-fingerprint collision
  unreachable) and were fixed in the code and the tests; the third is a
  cost guard whose removal changes nothing observable, and is documented
  rather than forced.
- Tests: 353 -> 519.

## 0.9.0 (2026-09-09)

### ghost_buster
The duplication heuristics, recalibrated on the first whole-library run
(37 repositories). Every change below was measured on the library before
it was adopted; the numbers are in each detector's docstring and the
README.
- **`intra_function_duplicate_block`**: a single statement now counts as
  repeated only across distinct statement lists (different branch
  bodies), never within one block. 643 of 655 findings on the library
  were runs of similar statements in one block -- an `__init__` assigning
  seven attributes, a dict built one entry per line -- not the six-branch
  shape the detector was built for. The single-statement complexity floor
  is 20, not 15: the original gate.py's four branch returns measured 41,
  26, 33 and 22 nodes, so 20 keeps all four (25 would have lost one).
  1,300 findings became 221, MAJOR 215 became 46. Multi-statement block
  findings are unchanged.
- **New detector `duplicate_file`**: one MAJOR finding per group of
  byte-identical scanned files, with the size in the summary. Sampling
  `near_duplicate_function`'s pairs by hand found this was the dominant
  case -- a module vendored verbatim from a sibling repo, a committed
  `-1`/` (1)` download copy -- reported once per function instead of once
  per file. 31 groups on the library. Empty files never form a group.
- **`near_duplicate_function`**: fingerprints each byte-identical group's
  functions once; default `min_lines` 10 (was 6); a cluster made only of
  test functions is INFORMATIONAL, never MAJOR. 625 findings became 248,
  MAJOR 77 became 27.
- **CLI file collection** collects each real path once (a symlinked file
  was listed under both names, measured on OBSERVE) and skips `build/`,
  `dist/` and `*.egg-info/` (a stray wheel-build `build/` on this repo's
  own checkout produced 113 near-duplicate findings, every module against
  a copy of itself).
- Across the library, all detectors: 1,368 new findings became 570, MAJOR
  193 became 98. `dead_code`, `doc_test_count_drift` and `unmerged_branch`
  counts did not move.
- Baselines: `near_duplicate_function` and `intra_function_duplicate_block`
  finding ids include the occurrence list, so a committed baseline will
  show the recalibrated findings as new and the old ones as stale on the
  first run after upgrading. Re-accept once.
- 12 tests and `Tests/test_duplication_mutants.py` (13 mutants, one per
  rule, each killed only by the test that pins that rule). Two of those
  mutants caught tests that could not discriminate as first written and
  were fixed before this shipped.
- Tests: 328 -> 353.

## 0.8.1 (2026-09-09)

### ghost_buster
Two defects in `--branches`, both found by the first run across the whole
library (37 repositories) and both fixed the same day:
- **A non-UTF-8 diff crashed the scan.** A transcript-dump repo's branch
  diff carried a Windows-1252 smart quote; `git diff` output decoded as
  UTF-8 raised out of the subprocess call, taking every other detector's
  findings for that repo down with it. Git output is now decoded with
  `errors="replace"`, which is deterministic for the same input and so
  still yields a stable patch-id. The exception is also caught as
  defense-in-depth, but note what that alone would have done: an
  unreadable diff would have read as "nothing to compare, absorbed" -- a
  false negative, worse than the crash. The regression test pins the
  branch being *flagged*, not merely the scan not raising.
- **Every clone-shaped checkout counted one phantom branch.** A real
  `git clone` sets `refs/remotes/origin/HEAD`, which `%(refname:short)`
  renders as the bare word `origin`, slipping past an `endswith("/HEAD")`
  filter. It was always an ancestor of base, so it never produced a
  finding, but it was compared on every run (37 of 37 repos reported
  "compared 1 branch" on a checkout with only `main`). Refs are now read
  in full and shortened by the detector itself.
- Three tests added; two mutants added to `Tests/test_branches_mutants.py`,
  one per fix, each confirmed killed only by its new test.
- Tests: 323 -> 328.

## 0.7.0 (2026-09-09)

### ghost_buster
- **New check: unmerged branches** (`ghost_buster/branches.py`,
  `--branches` / `--branches-base REF`). Neither mechanical (no file to
  parse) nor semantic (no judgment call, no API) in the usual sense, but
  deterministic and `Status.CONFIRMED` like the mechanical layer: it flags
  a local or remote-tracking branch whose commits are not reflected in
  the base branch, via read-only `git` plumbing against the checkout as
  it sits. Never fetches, pushes, or writes a ref.
- **Solves the squash-merge false positive directly**, not by accident:
  an ancestor-only check flags every squash-merged branch as unmerged
  forever, since a squash rewrites a branch's history into one new commit
  on base and the branch tip is never an ancestor of anything again.
  Confirmed against this project's own history before the fix existed:
  four already-squash-merged ghost_tools branches would have been false
  positives. The fix compares the whole branch-to-merge-base diff, as one
  patch-id, against every commit base picked up since -- a squash
  commit's diff is exactly the union of what the branch changed, so its
  patch-id matches.
- **Two blind spots, disclosed rather than fixed**, because fixing either
  means the network access this whole layer of the tool exists to avoid:
  it cannot see a branch's pull-request state (open, rejected, or never
  opened all look identical here), and a remote-tracking ref already
  deleted on GitHub still reads as unmerged until the checkout re-fetches
  with `--prune` -- also measured directly against this project's own
  checkout, where four already-deleted branches, fetched once outside the
  checkout's configured refspec, kept showing up because neither an
  ordinary fetch nor `--prune` touches a ref outside that refspec.
- `Tests/test_branches.py` (15 tests) builds real git repositories in
  `tmp_path`; `ghost-buster --mutate` finds no candidate in it, so
  `Tests/test_branches_mutants.py` breaks the detector twelve ways in a
  scratch copy and requires each to fail a test, naming two mutants from
  its own exploratory run that turned out not to be real gaps (a
  documented-redundant fast path, and a no-op from `git merge-base`'s
  documented argument symmetry) rather than forcing tests for them.
- New `Category.UNMERGED_BRANCH`.
- Tests: 272 -> 300.

## 0.8.0 (2026-09-09)

### ghost_buster
- **New mechanical detector: `merge_conflict_marker`.** Flags an
  unresolved `<<<<<<< / ======= / >>>>>>>` conflict-marker triplet left
  in a committed file. The one detector in `mechanical.py` that
  deliberately does not go through `ast.parse()`: a file with a real,
  unresolved marker in it is almost never valid Python, so an AST-based
  version would find nothing in exactly the files most likely to have
  the problem. Requires the full triplet, in order, not any one marker
  line alone -- a lone `=======` is a real false-positive risk against a
  Setext-style Markdown H1 underline, the same reason the widely-used
  `pre-commit-hooks` project's own check-merge-conflict hook requires the
  same shape. `Severity.CRITICAL`, `Status.CONFIRMED`. New
  `Category.MERGE_CONFLICT_MARKER`.
- Confirmed by running the finished detector against its own module and
  test files: it does not self-flag on its own documentation, which
  discusses the marker strings extensively in prose.
- `Tests/test_ghost_buster.py` gained 13 tests, including one pinning
  that a nested, unresolved second start-marker inside an already-found
  triplet's span is not double-counted, and one for a file that is not
  valid UTF-8. `ghost-buster --mutate` finds no candidate in the new
  tests; `Tests/test_merge_conflict_marker_mutants.py` breaks the
  detector ten ways in a scratch copy and requires each to fail a test,
  naming the one mutant from its own exploratory run that was not a real
  gap (starting a lookup one line earlier than necessary is inert,
  because the two marker patterns it searches are mutually exclusive) --
  though the underlying helper's own off-by-one contract still gets a
  direct, caller-independent test.
- A dogfood scan of the whole repo also surfaced a real, minor
  duplicate-shape finding in the detector's own two next-match lookups;
  extracted into a shared `_next_matching` helper rather than left as
  disclosed noise.
- Tests: 300 -> 323.

## 0.6.3 (2026-09-09)

### ghost_writer
- **`OscillationDetector`**, a bounded-history repetition check, replaces
  the vendored pipeline's inline `set` of response hashes for detecting a
  repeated proposal within one `propose_correction` call. Adapted from a
  second, previously unmerged branch of `content-polish-pipeline`
  (`claude/ats-oscillation-detection-qs1k74`, never opened as a pull
  request there, found during a branch audit after the repo's retirement
  and archival). `PROVENANCE.md` records the source commit and the one
  deliberate deviation: the source's detector lowercased its input before
  comparing, and this copy does not -- the vendored pipeline already
  normalizes a response before any duplicate check sees it, and stacking
  a second, case-insensitive normalization on top would treat two
  proposals differing only in capitalization as the same output, a real
  behavior change nothing asked for.
- Every `ContentPolishPipeline.execute()` result now carries an
  `oscillation_detected` field. The "Duplicate generation detected"
  violation text, `correct.py`'s consumption of the result, and
  `CorrectionProposal`'s shape are all unchanged.
- `Tests/test_polish.py` gained a unit-test class for `OscillationDetector`
  and two pipeline tests for the new field, including one that would fail
  if `execute()` reset only its own `oscillation_detected` flag and not
  the detector's own history between calls.
  `Tests/test_polish_mutants.py` gained eight mutants for the new class
  and the rewired pipeline code, replacing the one mutant that targeted
  the now-removed inline hash set; all are killed. `ghost-buster --mutate`
  now reports one candidate in `test_polish.py` (a list-literal assertion
  in the new detector tests) and reports it unjudged, not a finding.
- Tests: 255 -> 272.

## 0.6.2 (2026-09-09)

### Tests
- The three mutants 0.6.1 recorded as surviving `Tests/test_polish.py` are
  killed and in `Tests/test_polish_mutants.py` (now 28), one test added per
  gap:
  - **The signature did not have to use the key.** The stability test
    compared two runs sharing one key, so replacing the key with an empty
    one changed nothing. A second test signs the same validated content
    under two different secrets and requires the signatures to differ.
  - **The retry prompt was never read.** No test looked at what the second
    call received, so dropping the recalibration feedback was invisible.
    A test now asserts the first prompt carries no feedback, and the retry
    names both the violation that rejected attempt one and the caller's
    original prompt.
  - **Whitespace normalization was uncovered** (recorded as such since the
    source repo's own provenance). A test feeds runs of spaces, newlines
    and a tab, and requires the validated content to come back collapsed to
    single spaces.
- No mutant written for `ghost_writer/polish` is now held back as a known
  survivor.

## 0.6.1 (2026-09-09)

### Tests
- `Tests/test_polish_mutants.py`: 25 hand-made mutants of
  `ghost_writer/polish` (each filter's pattern emptied, `passes()` forced
  true, `violations()` unsorted, the empirical contract inverted, the retry
  loop cut to one attempt, duplicate detection disabled, the gateway
  exception uncaught, the `max_attempts` check removed, the result dict's
  status, attempt count, content and violations falsified, the signature
  hash downgraded), each required to fail a test in `Tests/test_polish.py`.
  `ghost-buster --mutate --mutate-only test_polish.py` reports zero
  candidates in that file, as it does for `test_ghost_writer.py`: no test in
  either has a shape it mutates, so these suites are the complement.
- The scratch-copy harness both mutant suites use is one module,
  `Tests/mutant_harness.py`; `test_gate_mutants.py` no longer carries its
  own copy.
- Three mutants survived the ported `test_polish.py` as received: the
  speculation filter's `is_clean` alias had no alias test (the other two
  filters did), and no pipeline fixture tripped the pronoun check or the
  speculation check alone, so forcing either to pass changed nothing.
  Three tests added, one per gap; the three mutants are in the suite.
- Three mutants `test_polish.py` still does not kill are recorded in the
  new file's docstring and left out of it rather than papered over: the
  signature's dependence on the key, the recalibration feedback text
  (covered by `test_ghost_writer.py`), and whitespace normalization.

## 0.6.0 (2026-09-09)

### ghost_writer
- **Quality gate on `correct.py`.** The one LLM call in `ghost_writer` that
  generates new text is now wrapped in a retry loop that rejects a response
  containing a first-person pronoun or a hedging word in either the
  proposed replacement or the reasoning, or no evidence marker in the
  reasoning, feeds the violations back into the prompt (after the fenced
  untrusted block) and asks again, three attempts by default
  (`propose_correction(..., max_attempts=3)`). Exhausting the attempts
  yields the existing `(None, report)` outcome with the violations in
  `report.reason`; empty, malformed and client-failed responses are not
  retried and behave as before. `CorrectionProposal` is unchanged.
  `report.py` is not gated.
- **`ghost_writer/polish/`**, vendored from `content-polish-pipeline` at
  commit `44bf225` (MIT, notice kept beside the files) when that repo was
  retired into this one. The copy differs from the source in an unused
  `asyncio` import removed (ruff gate), the standalone import fallback
  removed, and the logger renamed to `ghost_writer.polish`; `PROVENANCE.md`
  records it. Its 23 tests are ported as `Tests/test_polish.py`.
- `Tests/test_gate_mutants.py`: fourteen hand-made mutants of the gate, each
  required to fail a gate test. `ghost-buster --mutate` finds no candidate
  in the gate's tests (none has a shape it mutates), so this is the proof
  that they are not vacuous.
- The `correct.py` happy-path fixture's reasoning changed from `why` to a
  sentence that names its evidence, the one existing test the gate
  rejects as written. No caller changed.
- Setuptools now lists `ghost_writer.polish`; `pip install .` was not
  installing subpackages by discovery.

## 0.5.2 (2026-09-08)

### blackhole_extrapolator
Three defects from the first full-library run (18 checkouts):
- A directory with Python anywhere beneath it is an importable namespace
  package, not only one with `.py` files directly inside. ecology's `src/`
  was reported missing 38 times.
- Requirements files are found anywhere in the tree, and `-r` / `--requirement`
  includes are followed relative to the including file, with a cycle guard.
  sentinel_os keeps its requirements one directory down; GSA-815's file is a
  single include into a submodule.
- The debris scanner no longer reads `{"ok": True,` as a type annotation:
  an annotation must follow a parameter name, and `True`, `False`, `None`
  are never dangling types.
- A declared distribution provides the import name it plausibly maps to:
  its first name token (`psycopg2-binary` gives `psycopg2`,
  `opentelemetry-api` gives `opentelemetry`) plus a short alias table
  (`PyYAML` gives `yaml`). sentinel_os declared every dependency it uses and
  three still read as voids.
- A requirements line starting with `http` is skipped only when it is a
  URL. `httpx<0.28` was being skipped as one.

## 0.5.1 (2026-09-08)

### blackhole_extrapolator
- **Rename candidates.** A name nothing defines is compared, by shape and
  never by name, against every signature the tree still has: parsing files
  and the headers read back from flattened ones. Dimensions: a keyword the
  caller passes is a parameter of the candidate; the caller unpacks N values
  and the candidate returns an N-tuple; an unpacked value is passed on to
  another known signature whose parameter carries the same annotation as the
  tuple element; a method used on the result is one the candidate class
  defines; the two names share a word. Arity compatibility is a gate. Two
  matching dimensions, at least one of them not the name, make a
  `rename_candidate` evidence item in the undefined name's own void, and the
  void lists the hypothesis as undeterminable. Nothing is merged. Found on
  TOUCHSTONE: `initialize_hybrid_cluster` is `initialize_network_cluster` on
  five dimensions, and `UnifiedGovernanceKernel` is `GovernanceKernel` on its
  four keyword parameters, in a flattened file the callers never name.

## 0.5.0 (2026-09-08)

The release that makes the toolkit shippable and closes the pipeline.

### ghost_buster
- **Mutation mode** (`--mutate`). Finds tests shaped like they check nothing
  (weak assertions only, a computed result never read, assertions behind a
  guard, a hand-written list restating a set the source defines), resolves the
  project code each one calls, breaks that code in a scratch copy one operator
  at a time (`drop_body`, `return_none`, `flip_compare`, `bump_constants`;
  guard instrumentation; enum extension), runs only that test, and reports a
  finding **only when the test survived**, carrying the mutation as its proof.
  The working tree is never modified; siblings are symlinked beside the copy so
  `../sibling` imports resolve. Candidates that do not pass unmutated are
  reported as unjudged, never as findings. New category `vacuous_check`.
  Validated on real repositories: found the test the 2026-09-08 audit had
  confirmed by hand, and a test that survives eleven inverted comparisons.
- Guard semantics are "the guarded assertions never ran", measured by
  instrumentation, not "removing the guard fails the test" (which flags every
  data-dependent guard). An if/else that asserts on both sides is a branch, not
  a guard. A guard holding every assertion of its test is CRITICAL; one beside
  unguarded assertions is MAJOR.

### ghost_writer
- **`ghost-triage`**, the human step the README always drew and never had a
  tool for: records `fix` / `suppress` / `document` decisions with a note
  against finding ids in the FindingSet JSON, refuses unknown or ambiguous ids,
  lists what is still undecided.
- **Triage report mode** (`--mode triage`): every finding, most severe first,
  grouped by file, with a severity and detector summary, `vacuous_check` proofs
  rendered as such, and already-decided findings listed with their decision.
  It states on its face that nothing in it has been reviewed. The document
  mode and its gate are unchanged.

### blackhole_extrapolator
- **Ecosystem awareness.** An import that a sibling checkout defines, that the
  project declares as a dependency (requirements files, pyproject dependencies
  and optional extras), or that a declared git submodule would provide is
  reported as **wiring** with the provider named, beside the voids, never
  grouped into one and never silenced. An uninitialised submodule is attached
  to unresolved imports as a note, not a claim. `--sibling DIR` (repeatable),
  `--ecosystem PARENT` (every checkout under a parent, each against the rest),
  `--show-wiring`. Default JSON shape unchanged; with `--show-wiring` it is
  `{"voids": [...], "wiring": [...]}`. Measured on the governance stack: the
  spine went from five voids to the one real nominal dependency.
- **Debris archaeology.** A flattened file (no newlines, does not parse)
  keeps every `class` and `def` header in token order. New evidence kind
  `debris_structure` reads the interface back, with parameter lists and return
  annotations and methods attributed to the class that precedes them, and the
  void lists it under `must define`. Bodies, docstring examples and
  interleaved pastes are named as undeterminable on every such void. A parsing
  companion (`x_source.py` beside `x_adapter.py`) is checked for shared class
  names so an ancestor of a rewrite is not reported as a lost dependency.
  Measured on TOUCHSTONE's `quorum_state_governance_source.py`: 38 signatures
  recovered where 0.4 reported seven names and no shape.
- **Corpus run fixes** (nine checkouts, 49 voids to 36). A test that imports
  a sibling-provided module is wiring, not an orphaned test (the spine's
  `ccc`, `gems` and `governance_gateway` were being reported twice, once by
  each detector, and only one consulted the providers). A file that parses as
  a single comment is destroyed for the structure detector as it already was
  for the residue detector, and its void is classified destroyed. Callers of a
  name a destroyed file's debris defines join that file's void instead of
  forming a second, never-built one; the void says the join is by name.
  `--json` emits JSON when nothing is missing, and `--ecosystem --json` emits
  one object keyed by checkout instead of prose headers between documents.

### Packaging
- Console scripts: `ghost-buster`, `ghost-writer`, `ghost-triage`,
  `blackhole-extrapolator`. Explicit package list, classifiers, keywords, URLs.
  `pip install git+https://github.com/wking53214/ghost_tools` works from a clean
  environment with no dependencies.

## 0.4 and earlier

Moved here from README.md on 2026-09-11; the wording is the original.

- **v0.3.1** -- CLI file collection now skips virtualenvs / vendored
  `site-packages` / `node_modules` / VCS dirs / tool caches, and takes a
  repeatable `--exclude DIRNAME` for repo-specific vendored trees. Found by
  running the mechanical layer across 18 real repos in one pass: one repo
  with a `.venv` in its working tree reported 3,789 findings, of which 3,702
  were inside `site-packages` (pytest's own source). `site-packages` is the
  match that matters -- it catches an installed-package tree regardless of
  the enclosing venv's directory name.
- **v0.3** -- new mechanical detector `doc_test_count_drift`, the first
  taxonomy-driven scrub of a real target repo (HERALD) done by hand
  against the researched ghost list, then turned into a detector. CLI
  file collection now includes `*.md` alongside `*.py` (every other
  detector is unaffected -- markdown fails `_parse()` and is silently
  skipped, same fail-closed behavior as any other unparseable file).
- **v0.2** -- new mechanical detector `intra_function_duplicate_block`,
  closing the "duplication inside one function" gap surfaced during the
  HERALD dogfood run (see above). Includes a regression test for a real
  bug caught during its own development: an `ast.walk`-based scope
  boundary cannot be pruned at a nested `def`, so an early version leaked
  a nested function's blocks into its enclosing function's comparison
  set. Fixed by recursing through statement lists directly instead of
  `ast.walk`.
- **v0.1.2** -- fixed `near_duplicate_function` silently collapsing two
  distinct same-named occurrences into one label (found via a real run
  against HERALD).
- **v0.1.1** -- fixed two `dead_code` false-positive classes (found via a
  real run against ANVIL): `Protocol`/`ABC` interface classes, and
  string-subscript-key dynamic dispatch.
- **v0.1** -- initial release: `ghost_buster` (mechanical + semantic
  layers) and `ghost_writer`.

