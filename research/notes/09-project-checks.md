# 09 — Project checks in the sandbox, measured on real repositories

Measured 2026-12-19 on the development Mac (Apple silicon, macOS 27.2), with the confinement of note 08.
Code: `m1/relay/workspace.py` (`check_spec_problem`, `_link_deps`, `_run_check`, `run_confined_checks`) and
`m1/relay/confine.py` (`read_exec`, `too_broad`); tests: `m1/tests/test_workspace.py` `CheckDepsTests`.

Labels: **[M]** measured here; **[I]** inference; **[NV]** not verified.

## Question

After a write task the worker runs the project's check in a clean copy of the new commit, confined, network
off (D39). The copy holds committed text files only. Most real test suites need things that are never
committed: installed packages (a virtualenv, `node_modules`), sometimes a toolchain cache. Which suites can run
like this, what is needed to make them run, and what still breaks?

## What was added

A check spec may now carry, besides `argv`, `cwd`, `timeout_seconds` and `tool_dirs`:

- `"deps": {"<path in the copy>": "<absolute folder>"}`. Before the run each folder appears in the copy at that
  path. The path becomes a real folder in the copy holding one link per entry of the dependency folder (one
  level deeper for `@scope` folders); the sandbox gets the dependency folder's real path as `read_exec`: read
  and execute, never write. Consequences, all measured by the tests [M]:
  - a test imports from it and runs programs in it;
  - writing into an installed package, replacing a file in it or making a folder inside a package is refused;
  - a link inside the dependency folder pointing elsewhere under the home folder is still refused (the sandbox
    checks the resolved path);
  - a new entry next to the links (a cache a tool creates, e.g. Vite's `node_modules/.vite-temp`) is written
    into the copy, not the dependency folder; cache folders that already exist in the dependency folder are not
    linked, so a fresh one is made;
  - a link in the dependency folder that points back into the project's own checkout (how npm and pnpm
    workspaces link a sibling package) is pointed at the same path in the copy instead, so the commit's version
    of the sibling is what gets imported, never the working files;
  - removing the copy removes the links only.
  Validation refuses: a relative or missing target, a file, anything `confine.too_broad` refuses (root,
  top-level system folders, a home folder itself), a folder that is or contains the project, a git folder or
  anything inside one, copy paths that are absolute, contain `..` or `.git`, or are nested in one another, and
  a path already present in the commit.
- `"env": {...}`: plain strings, added to the sandbox's fresh environment. `HOME` and `TMPDIR` cannot be
  overridden; names that look like credentials (`*_TOKEN`, `*_API_KEY`, `*SECRET*`, `PASSWORD`, `AUTH`, ...)
  are refused, because the check's output goes back to the executor and into the report.
- `"max_file_bytes"` (at most 50 MB): the per-file limit of the check's copy only. The executor's copy keeps
  the 1 MB limit; a check sometimes needs a committed data file just over it.

## Method

For each repository: find the project's own test command (package scripts, pyproject, Makefile, CI workflows,
README, agent instructions), pick the fastest meaningful offline unit-test command (no browser end-to-end, no
network, no GPU, nothing that talks to a real account), and run it exactly as the worker would: the HEAD
commit exported into a fresh folder, dependencies brought in with `deps`, the command wrapped by
`confine.wrap` with network off. Nothing was installed into or written to any checkout; no suite was run
unconfined. Up to three attempts per project; each failure was diagnosed from the output.

## Results (ten repositories)

| Kind of project | n | Result in the sandbox | Time |
|---|---|---|---|
| Python, pytest in a project virtualenv | 1 | passes after deselecting 13 of ~4,200 tests | 100–115 s |
| Python backend (pytest, separate virtualenv) + JS widget (`node --test`) | 1 | passes as is | 9–13 s |
| TypeScript, Vitest, single package | 3 | pass; one needed 3 asset test files excluded | 0.3–31 s |
| TypeScript, Vitest, pnpm monorepo (6 packages) | 1 | passes; needed `max_file_bytes` and 1 asset test file excluded | 23–34 s |
| LaTeX paper (cached TeX engine) | 1 | builds offline from the engine's cache | 1.3–1.7 s |
| Python research code without tests | 3 | the projects' own byte-compile check passes | <0.5 s |

All ten have a check that passes on HEAD [M], measured twice (once while iterating, once with the final
code). A negative control (a throwaway clone with one assertion inverted) reported `failed`, with the base
passing, through `run_confined_checks` [M]. None needed secrets; none needed network once the tests that
fetch live data were deselected.

## What broke, and why

1. **Writing a cache into the dependency folder** [M]. Vite bundles its config into
   `node_modules/.vite-temp` before running tests. With the folder linked whole and read-only every Vite-based
   suite failed at start-up (`EPERM`). Fixed by the overlay (a writable folder of links) and by not linking
   existing cache folders. Vite's `--configLoader runner` also avoids the write [M].
2. **OpenSSL configuration outside the allowed paths** [M]. Homebrew's Node reads its OpenSSL config from the
   Homebrew `etc` folder and refuses to start without it. `OPENSSL_CONF=/dev/null` in `env` is enough for
   offline tests; no extra grant needed.
3. **Workspace packages linked into the real checkout** [M]. In a pnpm monorepo `node_modules/@org/pkg` links
   to `../../packages/pkg` of the working checkout, which the sandbox refuses (correctly: it is not the
   commit). Fixed by re-pointing such links at the copy.
4. **Committed files left out of the copy** [M]. Media and fonts are never copied; tests that check that every
   registered image exists fail. A committed JSON data file of 1.05 MB was left out by the 1 MB limit and broke
   a fifth of a monorepo's test files. Fixes: exclude the asset tests in the check's own arguments;
   `max_file_bytes` for the data file.
5. **Tests that quietly use the network** [M]. Several "unit" tests in one suite fetched live market prices
   through a data library; offline they got no price and asserted on the wrong message. They are not
   hermetic; deselected in the check.
6. **Tests that open a local server** [M]. Four tests bound a listening socket on 127.0.0.1 (a fake HTTP
   endpoint; a port-availability probe). The profile allows no listening sockets. Deselected. A loopback mode
   (bind and connect on 127.0.0.1 only) would let them run, but would also let a confined test connect to any
   service listening on loopback on the Mac; not added [I for the exposure].
7. **Too slow for one check** [M]. A game's simulation suite did not finish in 290 s confined; its unit folder
   alone takes ~30 s. The check runs the unit folder.
8. `/bin/sh` reports that it cannot read `/private/var/select/sh` (it then falls back and works) [M]; `/bin/bash`
   avoids the noise.

What did not break, and was expected to:

- **Editable installs pointing at the real checkout** [M]. A uv virtualenv carries a `.pth` file adding the
  working checkout to `sys.path`. Inside the sandbox that folder is unreadable, so Python skips it and imports
  the package from the copy (the current folder comes first; checked by printing the imported module's path,
  and listing the checkout's package folder was refused). The commit is what is tested, not the working files. A src-layout project would need `PYTHONPATH=src` in `env` [I].
- Virtualenvs outside the checkout (Poetry keeps them under the user's cache folder) work the same way.
- Native add-ons and binaries inside `node_modules` (esbuild, Rollup/Rolldown bindings) load and run from a
  `read_exec` folder.
- Interpreters by real path: a virtualenv's `bin/python` is a link to a uv-, Homebrew- or python.org-managed
  interpreter; the spec names the virtualenv's link (so `pyvenv.cfg` is found) and grants the interpreter's
  install folder in `tool_dirs`.

## Limits of the comparison with the base commit

The worker compares exit codes only: a check that already fails on the base reports `failed-before` and can
never report that a change broke something else. A check that is red on HEAD for environmental reasons is
therefore almost useless. That is why the environment-caused failures above were deselected rather than left
for the base comparison. Comparing the set of failing tests between the two runs would remove this, at the
cost of parsing each runner's output [I; not implemented].

## What a dependency grant exposes

- The whole dependency folder is readable and executable, including entries not linked into the copy (cache
  folders are only skipped in the overlay, not hidden from the sandbox). A `node_modules` or virtualenv
  normally holds no secrets; a cache inside one might [I].
- `tool_dirs` of `/opt/homebrew/Cellar` and `/opt/homebrew/opt` (needed by Homebrew's Node, Python and TeX)
  make every Homebrew package readable (note 08).
- A dependency folder under the user's cache folder (a Poetry virtualenv, a TeX engine's bundle cache) is
  readable; nothing else in that cache folder is.
- No network, loopback or write grant was added.

## Still open

- Installed dependencies drift from the commit: a change that adds a package fails its check until the owner
  installs it; the check cannot install it (no network, read-only folder). The report then shows a failure the
  base does not have.
- A TeX build from the cache fails if a change uses a package the cache does not hold [I].
- The always-on host was not measured; checks run where the worker runs.
- Times are single runs on one machine, with other work running at the same time for some of them.
