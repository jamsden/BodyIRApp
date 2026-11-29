# BodyIRApp – working conventions

## Branches
- `main` is the default branch; `develop` is where work happens. Merge `develop` → `main` to release.
- Commit messages reference issues with `Closes #N`. GitHub only auto-closes them when the commit reaches `main`.
- **Releasing** (see README "Building and releasing"): make sure CI is green on `develop`, fast-forward `main` to `develop`, push, then tag `v<version>` (must match `version.py`) and push the tag. The Release workflow creates a **draft** GitHub Release for the user to review and publish.
- **After every merge to `main`:** GitHub auto-closes all issues referenced by `Closes #N`, and the board's "Item closed" automation can move them to Done, **including To Validate issues with unchecked boxes**. Snapshot the board statuses before pushing `main`. Afterwards, reopen every auto-closed issue that still has unchecked boxes, with a comment explaining why, and set it back to To Validate.

## Issue lifecycle
Issues are tracked on the GitHub Project **BodyIRApp** (board view: https://github.com/users/jamsden/projects/1/views/2, project number 1, linked to `jamsden/BodyIRApp`). Its **Status** field is **New → In Progress → To Validate → Done**. New issues must be added to the project with status New.

Changing status with `gh` (needs the `project` token scope):

```bash
# add a new issue to the project
gh project item-add 1 --owner jamsden --url https://github.com/jamsden/BodyIRApp/issues/N
# find its item id
gh project item-list 1 --owner jamsden --format json --limit 100 \
  --jq '.items[] | select(.content.number == N) | .id'
# set status
gh project item-edit --id <ITEM_ID> --project-id PVT_kwHOABECqs4BtxMI \
  --field-id PVTSSF_lAHOABECqs4BtxMIzhr4-80 --single-select-option-id <OPTION_ID>
```

Status option ids: New `26106ed8`, In Progress `37a5f395`, To Validate `a87ddce2`, Done `4c741080`.

**Warning:** editing the Status field's options (`updateProjectV2Field`) creates new option ids and **clears every item's status**. Snapshot the statuses first (`gh project item-list ... --jq '.items[] | "\(.id) \(.content.number) \(.status)"'`) and reapply them afterwards.

### Workflow
1. **New**: all work (features, designs, defects, enhancements) starts as a New issue. Every issue has a **description** of the problem or need and a **proposed resolution**. When filing issues, add them to the project as New.
2. **In Progress**: the user moves issues to In Progress to choose what is worked on next. Work on In Progress issues only. Don't move an issue to In Progress unless the user asks.
3. **To Validate**: only for issues with **checkboxes the developer must address**. When the code is updated, tested and pushed to `develop`, post the **resolution comment** (below). Then, as the last step of the work, Claude moves the issue itself:
   - **Resolution has unchecked `### To validate` boxes** (manual tests, listening, running the app on screen) → **To Validate**.
   - **No manual validation needed** (automated tests cover it, e.g. docs-only or internal refactors) → straight to **Done**. The resolution then has no checklist.
4. **Done**: validated, with no unchecked boxes. For To Validate issues, the user ticks the checkboxes and either moves the issue or asks Claude to; Claude doesn't move a To Validate issue to Done unless asked. The issue itself closes when `develop` is merged to `main`. Closed issues (including won't-fix) go to Done automatically via the board's "Item closed" workflow.
   - **An issue must not move to Done while it has any unchecked task-list box** (`- [ ]`) in its body or comments. Before moving an issue to Done, even when asked, check it:
     ```bash
     gh issue view N -R jamsden/BodyIRApp --json body,comments \
       --jq '[.body, .comments[].body] | join("\n")' | grep -c -- '- \[ \]'
     ```
     If the count isn't 0, don't move it. List the unchecked items for the user instead.

The user moves some issues by hand and asks Claude to move others; the process is the same either way. Before starting work, check the board for what is In Progress; To Validate issues are waiting on the user, not on Claude.

## Resolving an issue
When an issue's code is committed, pushed to `develop` and tested, post a **resolution comment** containing:
1. The commit link(s) and branch.
2. **What was done**: the concrete changes.
3. Any finding or decision that changed the approach, including approaches tried and rejected.
4. **Results**: measured before/after numbers where relevant (e.g. on `docs/Martin 00C.wav`).
5. **Tests** added or changed.
6. Any remaining caveats. If only partly resolved, say what remains and keep the issue open.
7. **To validate**: every step that needs manual verification (running the app on screen, listening on the audio interface, anything automated tests can't cover), as a Markdown task list (`- [ ] ...`), one checkable step per line, under a `### To validate` heading. The same applies to any other manual verification step anywhere in an issue.

## Development
- Tests: `venv/bin/python -m pytest` (install with `pip install -r requirements-dev.txt`).
- Work test-first for IR processing changes; `tests/test_ir_processor.py` builds synthetic recordings from a known IR.
- `docs/Martin 00C.wav` is a real 30 s stereo recording (piezo, mic) for before/after comparisons.
