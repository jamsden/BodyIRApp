# BodyIRApp – working conventions

## Branches
- `main` is the default branch; `develop` is where work happens. Merge `develop` → `main` to release.
- Commit messages reference issues with `Closes #N`. GitHub only auto-closes them when the commit reaches `main`.

## Issue lifecycle
Issues are tracked on the GitHub Project **BodyIRApp** (https://github.com/users/jamsden/projects/1, project number 1, linked to `jamsden/BodyIRApp`). Its **Status** field is **New → In Progress → Done**. New issues must be added to the project with status New.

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

Status option ids: New `8aa84f75`, In Progress `7ff3621e`, Done `a46e622d`.

- **New**: filed, not started.
- **In Progress**: set when work on the issue starts.
- **Done**: set when the fix is committed and pushed to `develop`. The issue itself closes when `develop` is merged to `main`.

## Resolving an issue
Every resolved issue gets a **resolution comment** posted when it moves to Done, containing:
1. The commit link(s) and branch.
2. **What was done**: the concrete changes.
3. Any finding or decision that changed the approach, including approaches tried and rejected.
4. **Results**: measured before/after numbers where relevant (e.g. on `docs/Martin 00C.wav`).
5. **Tests** added or changed.
6. Any remaining caveats. If only partly resolved, say what remains and keep the issue open.

## Development
- Tests: `venv/bin/python -m pytest` (install with `pip install -r requirements-dev.txt`).
- Work test-first for IR processing changes; `tests/test_ir_processor.py` builds synthetic recordings from a known IR.
- `docs/Martin 00C.wav` is a real 30 s stereo recording (piezo, mic) for before/after comparisons.
