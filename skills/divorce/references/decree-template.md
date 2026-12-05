# Divorce Decree Report Template

Use this structure when delivering the final migration report to the user.

```markdown
## Divorce Decree: `<old-package>` -> `<new-package>`

### 1. Relationship Audit
- **Target repository**: `<repo>`
- **Breakup risk score**: `<score>/100` (`<verdict>`)
- **Custody sites**: `<count>` imports across `<files>` files
- **Reason for separation**: `<evidence>`

### 2. Chosen Replacement
- **Replacement**: `<new-package>` (`<stdlib or latest version>`)
- **Migration path**: `<deterministic codemod | guided refactor>`
- **Key API changes**:
  - `<before>` -> `<after>`

### 3. Migration & Prenup Verification
- **Baseline tests**: `<PASS | FAIL | SKIPPED>` (`<command>`)
- **Files updated**: `<list>`
- **Post-migration tests**: `<PASS | FAIL (rolled back)>`

### 4. Performance Before vs After
| Metric | Before | After | Delta |
| --- | ---: | ---: | ---: |
| Median latency (ms) | `<before>` | `<after>` | `<delta%>` |
| P95 latency (ms) | `<before>` | `<after>` | `<delta>` |
| Peak memory (KB) | `<before>` | `<after>` | `<delta%>` |

### 5. Follow-up & Caveats
- `<any manual edge cases, lockfile refreshes, or runtime notes>`
```
