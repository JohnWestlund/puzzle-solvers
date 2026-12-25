# Patches waiting for a branch

`leftovers-fixes.patch` fixes `whiteout.py` and the tangram example on
`push/leftovers-2026-12-23` (that branch is unchanged). To apply it:

```
git fetch origin push/leftovers-2026-12-23 claude/zealous-edison-0mep5g
git show origin/claude/zealous-edison-0mep5g:patches/leftovers-fixes.patch > ../leftovers-fixes.patch
git switch -c push/leftovers-fixes origin/push/leftovers-2026-12-23
git am ../leftovers-fixes.patch
python3 -m unittest test_whiteout test_tangram
```
