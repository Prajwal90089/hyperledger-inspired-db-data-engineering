# Guide for managers

1. **Create your security keys** under My account. You sign approvals with them. Keep the backup file safe.
2. **Create a project** and give each person a team: Bronze, Silver or Gold. Everyone is told.
3. **Connect S3** on the project's S3 tab, if files come from there. Your AWS admin creates a role that trusts EnhanceX, using the external ID shown.
4. **Set quality rules**, if you want them. See below.
5. **Schedule imports**, if new files keep arriving in S3. See below.
6. **Watch progress** at the top of the project. "Needs rework" means a team sent data back.

| Tab | Use it to |
|---|---|
| Approvals | Allow or refuse exports. Send or replace key files |
| Teams | Add or remove people. Removing someone replaces every key they could use |
| Quality rules | Decide what a result must meet before it can be saved |
| Imports | Bring in new S3 files automatically, and see what came in |
| Data trail | See where each dataset came from |
| Blockchain | See who did what, and check that nothing was changed |

## Quality rules

You can ask for a lowest quality score, a limit on missing values, a smallest number of rows, columns that must be there, no duplicate rows, and no personal details. Choose which results are checked: Business Ready, the handoff to Gold, or Final data.

- A result that breaks a rule cannot be saved, and there is no way to skip this. Silver and Gold see the rules while they work.
- Rules count from the moment you save them. Results saved earlier stay as they are.
- Each change is recorded on the blockchain, and Silver and Gold are told.
- The personal details rule looks for known names and patterns. It can miss some, so still check before you approve an export.

## S3 connections

Click **Test** after connecting. If you made a typing mistake, click **Edit**. **Delete** removes the connection from EnhanceX only: imported files stay, and nothing changes in AWS. While a scheduled import or an unfinished export uses a connection, you cannot delete it or change its bucket or folder.

## Scheduled imports

Choose a connected bucket, a folder and how often to look: every 15 minutes, hour, 6 hours or day. New CSV and Excel files are encrypted, and Silver gets the key files by email, just as when Bronze imports a file by hand.

- **Cleaning:** choose a recipe that Silver saved. It is applied when someone from Silver unlocks the file with their key file, because EnhanceX does not open stored data on its own. They check the result, can undo any step, and save it.
- **Each file comes in once.** A file that changes in S3 comes in again as a new version. Files that were there before the schedule are left alone unless you include them.
- **Problems:** you and the Bronze team are told once if a file is not usable or the folder cannot be read. An unusable file is not tried again until it changes. A folder is tried again at the next check.
- Exports that EnhanceX wrote to the same bucket are skipped. Imports stop when the project is completed or the subscription ends.

## Exports

An approved export leaves EnhanceX without encryption. Check what it contains and who asked. Approved downloads last 24 hours.
