# Packages

- `exports/`: saved flow exports, starter packages, inventories and uploaded evidence.
- `releases/`: generated flow import packages and the mockup review bundle.
- `archive/`: superseded revisions moved out of `releases/` from 2026-10-28 onward.
  Do not import them. Some builders and tests still read them as Update donors
  or historical fixtures: the Dispatch/Intake v1.2.0 exports, Facelift 1.1.3–1.1.9
  and Restore 1.1.3-r1/r2, and the v0.3.1 Reconciliation starter. Keep them.
- [checklist.md](./checklist.md): the fixes still owed on each current release,
  the archive log and the list of files that must be in `releases/`.

Archive rule (owner, 2026-11-02): when a fix version is built, move the version
it supersedes from `releases/` to `archive/` in the same change. Repoint any
donor or fixture paths, and update `checklist.md`. A bundle moves only when
everything inside it is superseded or also ships as a current standalone file.
`python3 -m unittest tests.test_release_folder` checks the folders and the
checklist list.

Facelift v1.1.10's review ZIP includes both the neutral, package-derived native
preview and the separate optional Nessco Tech mockups. Extract the whole ZIP
and open `ERP_Facelift_Native_Preview.html` first. The package does not install
a theme. The v1.1.9, v1.1.8 and earlier unversioned review ZIPs are retained in
`archive/`.

Package ZIPs are git-ignored (`/packages/**/*.zip`), so move them with a plain
`mv`; `git mv -k` skips ignored files without an error.

ZIP contents and filenames were preserved during organization. These archives
are ignored by Git; keep appropriate private backups. A successful build is not
tenant deployment or runtime acceptance.