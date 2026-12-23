# AGENTS.md

## Board and matrix ordering

Entries in **The board** table and the **Capabilities matrix** share the same row order (same position numbers).

### Sort rules
1. **Primary: score descending.** Higher score = higher position.
2. **Tie-breaking within the same score: insertion order.** Ties are *not* re-sorted by star count — entries keep the order they were added.

### Updating a score
When a new feature raises an entry's score:
- Determine which score tier it now belongs to.
- Place it at the *end* of that tier (last among ties), consistent with insertion-order tie-breaking.
- If the new position number happens to be the same as the old one (e.g., the entry was already adjacent to the tier above), no row reordering is needed — just update the score and feature cells.
- Update both the board table and the capabilities matrix to stay in sync.

## Board data freshness

The board's ⭐ and **Pushed** cells and the license in each Project cell's `<sub>stack · license · …</sub>` line are mechanical snapshots; the feature cells and Score are the manual, audited part.

- ⭐ / Pushed / License: refresh with `python3 scripts/refresh-board-data.py` (`--dry-run` first). A daily GitHub Action (`.github/workflows/refresh-board-data.yml`) runs the same script and commits the diff; a repo it can't fetch fails the run after the other rows are committed. The script updates every app table and sorts the ones without a Score by ⭐. Never touch feature cells or the board's row order here.
- Feature cells / Score: only change through a re-audit of the project's README, docs and source (clone under `refs/<name>/`), judged by the rules in the readme's Methodology section. After re-auditing a row, log it in `audits.md`: a row in the log and the project's line in "Latest audit per row". Sort rules above still apply if the score changes.
- Blank matrix cells and blank Pushed cells mean "not observed", not "no".
- Full feature re-audits (source → feature cells → re-rank): use the `reaudit-board` skill (`.opencode/skills/reaudit-board/`) and `scripts/apply-board-audit.py`.
