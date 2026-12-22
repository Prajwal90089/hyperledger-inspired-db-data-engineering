# Guide for managers

1. **Create your security keys** under My account. You sign approvals with them. Keep the backup file safe.
2. **Create a project** and give each person a team: Bronze, Silver or Gold. Everyone is told.
3. **Connect S3** on the project's S3 tab, if files come from there. Your AWS admin creates a role that trusts EnhanceX, using the external ID shown.
4. **Set quality rules**, if you want them. See below.
5. **Watch progress** at the top of the project. "Needs rework" means a team sent data back.

| Tab | Use it to |
|---|---|
| Approvals | Allow or refuse exports. Send or replace key files |
| Teams | Add or remove people. Removing someone replaces every key they could use |
| Quality rules | Decide what a result must meet before it can be saved |
| Data trail | See where each dataset came from |
| Blockchain | See who did what, and check that nothing was changed |

## Quality rules

You can ask for a lowest quality score, a limit on missing values, a smallest number of rows, columns that must be there, no duplicate rows, and no personal details. Choose which results are checked: Business Ready, the handoff to Gold, or Final data.

- A result that breaks a rule cannot be saved, and there is no way to skip this. Silver and Gold see the rules while they work.
- Rules count from the moment you save them. Results saved earlier stay as they are.
- Each change is recorded on the blockchain, and Silver and Gold are told.
- The personal details rule looks for known names and patterns. It can miss some, so still check before you approve an export.

## Exports

An approved export leaves EnhanceX without encryption. Check what it contains and who asked. Approved downloads last 24 hours.
