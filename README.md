# Paradise Key Rewards

Project nay dung `mine_paradise_hell_chests.py` de mine reward cua Paradise/Hell/Netherworld keys tu local `EFTable_*.db` va xuat workbook `.xlsx` dang bang ngang.

## File chinh

- `mine_paradise_hell_chests.py`
- `paradise_hell.env`
- `paradise_normal_active_keys.xlsx` la output mau/gan nhat.

## Chay nhanh

```powershell
cd D:/Mangot5/LOSTARK/EFGame/data2.lpk.files/EFGame_Extra/ClientData/TableData/paradise-key-rewards
C:/Users/ADMIN/.local/bin/python3.14.exe mine_paradise_hell_chests.py
```

Script doc `paradise_hell.env` trong cung thu muc.

## Cau hinh quan trong

```env
TABLE_DATA_DIR=D:/Mangot5/LOSTARK/EFGame/data2.lpk.files/EFGame_Extra/ClientData/TableData

PARADISE_HELL_KEY_CLASSIFY_INDEX=98000010
PARADISE_HELL_PRIMARY_KEY=2003
PARADISE_HELL_XLSX=paradise_normal_active_keys.xlsx
PARADISE_HELL_CSV=
PARADISE_HELL_MAX_ROWS=200
PARADISE_HELL_RAW_TEMPLATE=false
```

Gia tri hay dung:

- `PARADISE_HELL_PRIMARY_KEY=2003`: Paradise thuong / Destiny keys.
- `PARADISE_HELL_PRIMARY_KEY=2004`: Paradise Hell / Netherworld keys.
- `PARADISE_HELL_KEY_ID=659000004,659000023`: loc key item id.
- `PARADISE_HELL_REWARD_ID=1020,1021`: loc reward table id.
- `PARADISE_HELL_XLSX=...`: ten file Excel output.

## Lenh mau

Paradise thuong:

```powershell
C:/Users/ADMIN/.local/bin/python3.14.exe mine_paradise_hell_chests.py --primary-key 2003 --xlsx paradise_normal_active_keys.xlsx
```

Paradise Hell / Netherworld:

```powershell
C:/Users/ADMIN/.local/bin/python3.14.exe mine_paradise_hell_chests.py --primary-key 2004 --xlsx paradise_hell_active_keys.xlsx
```

Loc 1 key:

```powershell
C:/Users/ADMIN/.local/bin/python3.14.exe mine_paradise_hell_chests.py --primary-key 2003 --key-id 659000004 --xlsx one_key.xlsx
```

Loc 1 reward table:

```powershell
C:/Users/ADMIN/.local/bin/python3.14.exe mine_paradise_hell_chests.py --primary-key 2003 --reward-id 1020 --xlsx reward_1020.xlsx
```

Dung env file khac:

```powershell
C:/Users/ADMIN/.local/bin/python3.14.exe mine_paradise_hell_chests.py --env-file D:/path/to/paradise_hell.env
```

## Format workbook

Moi sheet la 1 reward table dang active, dat ten theo:

```text
ID - Ten item chia - Item level
```

Vi du:

```text
659000004-Destiny Key I-1580
659000014-Flame Key I-1580
```

Bang trong sheet:

- Dong: `Base`, `Level 1`, ..., `Level 9`, `Max`
- Cot: ten reward da normalize
- Gia tri: so luong reward

Script da xu ly:

- Mo tiep RandomBox/DropBase ben trong chest, khong dung o gia tri `x1` cua chest item.
- Resolve money/currency qua `EFTable_Money.db`.
- Gop Gold/Silver thanh tong so tien that.
- An Gem Chest o cac tier khong thuc su xuat hien.
- Loc cot `Artisan's Metallurgy/Tailoring` neu toan bo gia tri chi la `1`.
- Deduplicate cac sheet co cung `RewardId`.
- Giu item level trong ten sheet du bi gioi han 31 ky tu cua Excel.

## Kiem tra output nhanh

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

