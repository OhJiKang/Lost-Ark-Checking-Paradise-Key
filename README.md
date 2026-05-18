# Paradise Key Rewards

`mine_paradise_hell_chests.py` mines Paradise/Hell/Netherworld key rewards from local `EFTable_*.db` SQLite tables and exports a wide `.xlsx` workbook.

## Files

- `mine_paradise_hell_chests.py`
- `paradise_hell.env`
- `paradise_hell.env.example`
- `paradise_normal_active_keys.xlsx`, the latest generated sample output

## Quick Start

```powershell
cd D:/Mangot5/LOSTARK/EFGame/data2.lpk.files/EFGame_Extra/ClientData/TableData/paradise-key-rewards
C:/Users/ADMIN/.local/bin/python3.14.exe mine_paradise_hell_chests.py
```

By default, the script reads `paradise_hell.env` from this folder. If you are setting up a fresh checkout, copy `paradise_hell.env.example` to `paradise_hell.env` and adjust `TABLE_DATA_DIR`.

## Important Configuration

```env
TABLE_DATA_DIR=D:/Mangot5/LOSTARK/EFGame/data2.lpk.files/EFGame_Extra/ClientData/TableData

PARADISE_HELL_KEY_CLASSIFY_INDEX=98000010
PARADISE_HELL_PRIMARY_KEY=2003
PARADISE_HELL_XLSX=paradise_normal_active_keys.xlsx
PARADISE_HELL_CSV=
PARADISE_HELL_MAX_ROWS=200
PARADISE_HELL_RAW_TEMPLATE=false
```

Common values:

- `PARADISE_HELL_PRIMARY_KEY=2003`: normal Paradise / Destiny keys.
- `PARADISE_HELL_PRIMARY_KEY=2004`: Paradise Hell / Netherworld keys.
- `PARADISE_HELL_KEY_ID=659000004,659000023`: optional key item-id filter.
- `PARADISE_HELL_REWARD_ID=1020,1021`: optional reward table-id filter.
- `PARADISE_HELL_XLSX=...`: Excel output filename.

## CLI Examples

Normal Paradise keys:

```powershell
C:/Users/ADMIN/.local/bin/python3.14.exe mine_paradise_hell_chests.py --primary-key 2003 --xlsx paradise_normal_active_keys.xlsx
```

Paradise Hell / Netherworld keys:

```powershell
C:/Users/ADMIN/.local/bin/python3.14.exe mine_paradise_hell_chests.py --primary-key 2004 --xlsx paradise_hell_active_keys.xlsx
```

Filter one key:

```powershell
C:/Users/ADMIN/.local/bin/python3.14.exe mine_paradise_hell_chests.py --primary-key 2003 --key-id 659000004 --xlsx one_key.xlsx
```

Filter one reward table:

```powershell
C:/Users/ADMIN/.local/bin/python3.14.exe mine_paradise_hell_chests.py --primary-key 2003 --reward-id 1020 --xlsx reward_1020.xlsx
```

Use a different environment file:

```powershell
C:/Users/ADMIN/.local/bin/python3.14.exe mine_paradise_hell_chests.py --env-file D:/path/to/paradise_hell.env
```

## Workbook Format

Each active reward table is exported as one sheet. Sheet names use this pattern:

```text
KeyId - key item name - item level
```

Examples:

```text
659000004-Destiny Key I-1580
659000014-Flame Key I-1580
```

Sheet layout:

- Rows: `Base`, `Level 1`, ..., `Level 9`, `Max`
- Columns: normalized reward names
- Values: reward quantities

The script also:

- Expands RandomBox/DropBase contents instead of stopping at the outer chest item count.
- Resolves money/currency rewards through `EFTable_Money.db`.
- Combines Gold/Silver into real total values.
- Hides Gem Chest columns for tiers where the gem reward is not actually used.
- Removes `Artisan's Metallurgy/Tailoring` columns when every visible value is only `1`.
- Deduplicates sheets that share the same `RewardId`.
- Preserves item level in sheet names while respecting Excel's 31-character sheet-name limit.

## Quick Output Check

```powershell
$env:PYTHONIOENCODING='utf-8'
@'
import openpyxl
wb = openpyxl.load_workbook('paradise_normal_active_keys.xlsx', read_only=True, data_only=True)
print(wb.sheetnames)
ws = wb[wb.sheetnames[0]]
for row in ws.iter_rows(min_row=1, max_row=4, values_only=True):
    print(row)
'@ | C:/Users/ADMIN/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe -
```
