from __future__ import annotations

import argparse
import re
import sqlite3
import zipfile
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape, quoteattr

try:
    import pandas as pd
except ModuleNotFoundError:
    pd = None


DEFAULT_TABLE_DATA_DIR = Path(__file__).resolve().parent
DEFAULT_ENV_FILE = DEFAULT_TABLE_DATA_DIR / "paradise_hell.env"
TIER_LABELS = {
    1: "Base",
    10: "Level 1",
    20: "Level 2",
    30: "Level 3",
    40: "Level 4",
    50: "Level 5",
    60: "Level 6",
    70: "Level 7",
    80: "Level 8",
    90: "Level 9",
    100: "Max",
}
MAX_DETAIL_ITEMS = 8

SECTION_CLASSIFY_INDEX = {
    "s2": {10800},
    "nether": {10801},
    "hell": {10801},
    "paradise_hell": {10801},
    "all": {10800, 10801, 10810},
}
SECTION_PRIMARY_KEY = {
    "nether": 2004,
    "hell": 2004,
    "paradise_hell": 2004,
}
DEFAULT_KEY_CLASSIFY_INDEX = 98000010
INFERNO_TYPE_LABELS = {
    1: "Destiny",
    2: "Hell",
    3: "Netherworld Flame",
    4: "Netherworld Frost",
}
SHEET_COLUMNS = ["Tier", "Tên Rewards", "Số Lượng"]
WIDE_LEVEL_COLUMN = "Level"
TIER_ORDER = list(TIER_LABELS.values())
GEM_HIDDEN_TIERS = set(TIER_ORDER[:8])
ARTISAN_SINGLE_COUNT_PREFIXES = (
    "Artisan's Metallurgy:",
    "Artisan's Tailoring:",
)


def load_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def db_path(root: Path, env: dict[str, str], key: str, default_name: str) -> Path:
    value = env.get(key, default_name)
    path = Path(value)
    return path if path.is_absolute() else root / path


def output_path(value: str, base: Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else base / path


def connect(path: Path) -> sqlite3.Connection:
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    return con


def strip_tags(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text or "").strip()


class ParadiseHellMiner:
    def __init__(self, root: Path, env: dict[str, str]) -> None:
        self.root = root
        self.inferno_con = connect(db_path(root, env, "TRINITY_INFERNO_DB", "EFTable_TrinityInferno.db"))
        self.reward_con = connect(db_path(root, env, "TRINITY_INFERNO_REWARD_DB", "EFTable_TrinityInfernoReward.db"))
        self.drop_base_con = connect(db_path(root, env, "DROP_BASE_DB", "EFTable_DropBase.db"))
        self.drop_entity_con = connect(db_path(root, env, "DROP_ENTITY_DB", "EFTable_DropEntity.db"))
        self.random_box_base_con = connect(db_path(root, env, "RANDOM_BOX_BASE_DB", "EFTable_RandomBoxBase.db"))
        self.random_box_entity_con = connect(db_path(root, env, "RANDOM_BOX_ENTITY_DB", "EFTable_RandomBoxEntity.db"))
        self.money_con = connect(db_path(root, env, "MONEY_DB", "EFTable_Money.db"))
        self.item_con = connect(db_path(root, env, "ITEM_DB", "EFTable_Item.db"))
        self.msg_con = connect(db_path(root, env, "GAME_MSG_DB", "EFTable_GameMsg.db"))

    def close(self) -> None:
        for con in [
            self.inferno_con,
            self.reward_con,
            self.drop_base_con,
            self.drop_entity_con,
            self.random_box_base_con,
            self.random_box_entity_con,
            self.money_con,
            self.item_con,
            self.msg_con,
        ]:
            con.close()

    def msg(self, key: str) -> str:
        if not key:
            return ""
        row = self.msg_con.execute("select MSG from GameMsg where KEY = ?", (key,)).fetchone()
        return strip_tags(row["MSG"]) if row else ""

    def item_name(self, item_id: int) -> str:
        row = self.item_con.execute("select Name from Item where PrimaryKey = ?", (item_id,)).fetchone()
        if row and row["Name"]:
            return self.msg(row["Name"]) or row["Name"]
        return self.msg(f"tip.name.item_{item_id}")

    def money_name(self, money_type: int) -> str:
        row = self.money_con.execute("select Name, DropModelName from Money where PrimaryKey = ?", (money_type,)).fetchone()
        if not row:
            return f"Money {money_type}"
        return self.msg(row["Name"]) or self.msg(row["DropModelName"]) or f"Money {money_type}"

    def item_info(self, item_id: int) -> dict[str, Any]:
        row = self.item_con.execute(
            "select Name, Desc, Category, Grade, BalanceLevel from Item where PrimaryKey = ?",
            (item_id,),
        ).fetchone()
        if not row:
            return {"ItemName": self.item_name(item_id), "ItemDesc": "", "Category": "", "Grade": "", "ItemLevel": ""}
        return {
            "ItemName": self.msg(row["Name"]) or row["Name"],
            "ItemDesc": self.msg(row["Desc"]) or row["Desc"],
            "Category": row["Category"],
            "Grade": row["Grade"],
            "ItemLevel": row["BalanceLevel"],
        }

    @staticmethod
    def shorten(parts: list[str], limit: int = MAX_DETAIL_ITEMS) -> str:
        if len(parts) <= limit:
            return "; ".join(parts)
        return "; ".join(parts[:limit]) + f"; +{len(parts) - limit} more"

    def describe_entity(self, entity_id: int) -> list[str]:
        rows = self.drop_entity_con.execute(
            """
            select SecondaryKey, NormalType, NormalId, NormalMoneyType,
                   NormalMinCount, NormalMaxCount, DropMinCount, DropMaxCount,
                   DisplayRatio
            from DropEntity
            where PrimaryKey = ?
            order by SecondaryKey
            """,
            (entity_id,),
        ).fetchall()
        descriptions: list[str] = []
        for row in rows:
            normal_type = int(row["NormalType"] or 0)
            normal_id = int(row["NormalId"] or 0)
            money_type = int(row["NormalMoneyType"] or 0)
            min_count = int(row["NormalMinCount"] or row["DropMinCount"] or 0)
            max_count = int(row["NormalMaxCount"] or row["DropMaxCount"] or min_count)
            count = str(min_count) if min_count == max_count else f"{min_count}-{max_count}"
            name = self.money_name(money_type) if normal_type == 2 else self.item_name(normal_id) or f"Item {normal_id}"
            descriptions.append(f"{name} x{count}")
        return descriptions

    def entity_rewards(self, entity_id: int, multiplier: int = 1) -> list[dict[str, Any]]:
        rows = self.drop_entity_con.execute(
            """
            select SecondaryKey, NormalType, NormalId, NormalMoneyType, NormalMinCount, NormalMaxCount,
                   DropMinCount, DropMaxCount
            from DropEntity
            where PrimaryKey = ?
            order by SecondaryKey
            """,
            (entity_id,),
        ).fetchall()
        rewards: list[dict[str, Any]] = []
        for row in rows:
            normal_type = int(row["NormalType"] or 0)
            normal_id = int(row["NormalId"] or 0)
            money_type = int(row["NormalMoneyType"] or 0)
            min_count = int(row["NormalMinCount"] or row["DropMinCount"] or 0)
            max_count = int(row["NormalMaxCount"] or row["DropMaxCount"] or min_count)
            if min_count == max_count:
                count: int | str = min_count * multiplier
            else:
                count = f"{min_count * multiplier}-{max_count * multiplier}"
            rewards.append(
                {
                    "Tên Rewards": self.money_name(money_type) if normal_type == 2 else self.item_name(normal_id) or f"Item {normal_id}",
                    "Số Lượng": count,
                }
            )
        return rewards

    def random_box_entity_rewards(self, entity_id: int, multiplier: int = 1) -> list[dict[str, Any]]:
        rows = self.random_box_entity_con.execute(
            """
            select SecondaryKey, NormalType, NormalId, NormalMoneyType, NormalMinCount, NormalMaxCount,
                   DropMinCount, DropMaxCount
            from RandomBoxEntity
            where PrimaryKey = ?
            order by SecondaryKey
            """,
            (entity_id,),
        ).fetchall()
        rewards: list[dict[str, Any]] = []
        for row in rows:
            normal_type = int(row["NormalType"] or 0)
            normal_id = int(row["NormalId"] or 0)
            money_type = int(row["NormalMoneyType"] or 0)
            min_count = int(row["NormalMinCount"] or row["DropMinCount"] or 0)
            max_count = int(row["NormalMaxCount"] or row["DropMaxCount"] or min_count)
            if min_count == max_count:
                count: int | str = min_count * multiplier
            else:
                count = f"{min_count * multiplier}-{max_count * multiplier}"
            rewards.append(
                {
                    "Tên Rewards": self.money_name(money_type) if normal_type == 2 else self.item_name(normal_id) or f"Item {normal_id}",
                    "Số Lượng": count,
                }
            )
        return rewards

    def random_box_rewards(self, item_id: int) -> list[dict[str, Any]]:
        rows = self.random_box_base_con.execute(
            """
            select DropIndex, DropIndex2, RandomBoxEntityId, RandomBoxEntityId2
            from RandomBoxBase
            where PrimaryKey = ?
            order by SecondaryKey
            """,
            (item_id,),
        ).fetchall()
        rewards: list[dict[str, Any]] = []
        for row in rows:
            for entity_column in ["RandomBoxEntityId", "RandomBoxEntityId2"]:
                entity_id = int(row[entity_column] or 0)
                if entity_id:
                    rewards.extend(self.random_box_entity_rewards(entity_id))
            for drop_column in ["DropIndex", "DropIndex2"]:
                drop_id = int(row[drop_column] or 0)
                if drop_id:
                    rewards.extend(self.drop_id_rewards(drop_id, expand_random_box=False))
        return rewards

    def drop_id_rewards(self, drop_id: int, expand_random_box: bool = True) -> list[dict[str, Any]]:
        if expand_random_box:
            random_rewards = self.random_box_rewards(drop_id)
            if random_rewards:
                return random_rewards

        base_rows = self.drop_base_con.execute(
            """
            select SecondaryKey, EntityIndex, Repetition
            from DropBase
            where PrimaryKey = ?
            order by SecondaryKey
            """,
            (drop_id,),
        ).fetchall()
        if base_rows:
            rewards: list[dict[str, Any]] = []
            for base in base_rows:
                rewards.extend(self.entity_rewards(int(base["EntityIndex"] or 0), int(base["Repetition"] or 1)))
            return rewards

        entity_rewards = self.entity_rewards(drop_id)
        if entity_rewards:
            return entity_rewards

        item = self.item_name(drop_id)
        if item:
            return [{"Tên Rewards": item, "Số Lượng": 1}]

        return [{"Tên Rewards": f"Unknown {drop_id}", "Số Lượng": 1}]

    def describe_drop_id(self, drop_id: int) -> tuple[str, str]:
        item = self.item_name(drop_id)
        if item:
            return "Item", item

        base_rows = self.drop_base_con.execute(
            """
            select SecondaryKey, Ratio, EntityIndex, Repetition
            from DropBase
            where PrimaryKey = ?
            order by SecondaryKey
            """,
            (drop_id,),
        ).fetchall()
        if base_rows:
            parts = []
            shown_rows = base_rows[:3]
            for base in shown_rows:
                entities = self.describe_entity(int(base["EntityIndex"] or 0))
                entity_text = self.shorten(entities) if entities else f"Entity {base['EntityIndex']}"
                parts.append(f"{entity_text} [DropBase {base['SecondaryKey']}: {base['Ratio']}%, rep {base['Repetition']}]")
            if len(base_rows) > len(shown_rows):
                parts.append(f"+{len(base_rows) - len(shown_rows)} DropBase rows")
            return "DropBase", " | ".join(parts)

        entity_parts = self.describe_entity(drop_id)
        if entity_parts:
            return "DropEntity", self.shorten(entity_parts)

        return "Unknown", str(drop_id)

    def active_keys(
        self,
        key_classify_index: int,
        primary_key: int | None,
        reward_ids: set[int] | None,
        key_ids: set[int] | None,
    ) -> list[dict[str, Any]]:
        sql = """
            select ClassifyIndex, PrimaryKey, SecondaryKey, JumpCount, InfernoType,
                   InfernoEventId, InfernoRewardId, RewardDisplay, RewardBoxCount
            from TrinityInferno
            where ClassifyIndex = ?
        """
        params: list[Any] = [key_classify_index]
        if primary_key is not None:
            sql += " and PrimaryKey = ?"
            params.append(primary_key)
        if reward_ids:
            sql += " and InfernoRewardId in ({})".format(",".join("?" for _ in reward_ids))
            params.extend(sorted(reward_ids))
        if key_ids:
            sql += " and SecondaryKey in ({})".format(",".join("?" for _ in key_ids))
            params.extend(sorted(key_ids))
        sql += " order by InfernoRewardId, InfernoType, JumpCount, SecondaryKey"

        keys: list[dict[str, Any]] = []
        for row in self.inferno_con.execute(sql, params).fetchall():
            info = self.item_info(int(row["SecondaryKey"]))
            keys.append(
                {
                    "KeyClassifyIndex": row["ClassifyIndex"],
                    "ParadiseTypeId": row["PrimaryKey"],
                    "KeyId": row["SecondaryKey"],
                    "KeyName": info["ItemName"] or f"Item {row['SecondaryKey']}",
                    "KeyGrade": info["Grade"],
                    "ItemLevel": info["ItemLevel"],
                    "JumpCount": row["JumpCount"],
                    "InfernoType": INFERNO_TYPE_LABELS.get(row["InfernoType"], row["InfernoType"]),
                    "InfernoTypeId": row["InfernoType"],
                    "InfernoEventId": row["InfernoEventId"],
                    "RewardId": row["InfernoRewardId"],
                    "RewardDisplay": row["RewardDisplay"],
                    "RewardBoxCount": row["RewardBoxCount"],
                }
            )
        return keys

    def reward_rows(self, reward_ids: set[int]) -> list[dict[str, Any]]:
        if not reward_ids:
            return []
        sql = "select * from TrinityInfernoReward where PrimaryKey in ({})".format(
            ",".join("?" for _ in reward_ids)
        )
        params: list[Any] = sorted(reward_ids)
        sql += " order by PrimaryKey, SecondaryKey"

        rows_by_reward: list[dict[str, Any]] = []
        for reward in self.reward_con.execute(sql, params).fetchall():
            base = {
                "RewardClassifyIndex": reward["ClassifyIndex"],
                "RewardId": reward["PrimaryKey"],
                "Tier": TIER_LABELS.get(reward["SecondaryKey"], str(reward["SecondaryKey"])),
            }
            for idx in range(1, 21):
                drop_id = int(reward[f"MainDropId{idx}"] or 0)
                ratio = int(reward[f"Ratio{idx}"] or 0)
                if not drop_id or ratio <= 0:
                    continue
                kind, detail = self.describe_drop_id(drop_id)
                rows_by_reward.append(
                    {
                        **base,
                        "Slot": idx,
                        "ChanceWeight": ratio,
                        "DropId": drop_id,
                        "DropIdType": kind,
                        "Reward": detail,
                    }
                )

            for label, column in [("Additional", "SubDropId"), ("Abundant Additional", "PlentyDropId")]:
                drop_id = int(reward[column] or 0)
                if not drop_id:
                    continue
                kind, detail = self.describe_drop_id(drop_id)
                rows_by_reward.append(
                    {
                        **base,
                        "Slot": label,
                        "ChanceWeight": int(reward["PlentyPropRatio"] or 0) if column == "PlentyDropId" else "",
                        "DropId": drop_id,
                        "DropIdType": kind,
                        "Reward": detail,
                    }
                )
        return rows_by_reward

    def reward_sheet_rows(self, reward_ids: set[int]) -> dict[int, list[dict[str, Any]]]:
        if not reward_ids:
            return {}
        sql = "select * from TrinityInfernoReward where PrimaryKey in ({})".format(
            ",".join("?" for _ in reward_ids)
        )
        sql += " order by PrimaryKey, SecondaryKey"

        by_reward: dict[int, list[dict[str, Any]]] = {}
        for reward in self.reward_con.execute(sql, sorted(reward_ids)).fetchall():
            reward_id = int(reward["PrimaryKey"])
            tier = TIER_LABELS.get(reward["SecondaryKey"], str(reward["SecondaryKey"]))
            for idx in range(1, 21):
                drop_id = int(reward[f"MainDropId{idx}"] or 0)
                ratio = int(reward[f"Ratio{idx}"] or 0)
                if not drop_id or ratio <= 0:
                    continue
                for item in self.drop_id_rewards(drop_id):
                    by_reward.setdefault(reward_id, []).append({"Tier": tier, **item})

            for column in ["SubDropId", "PlentyDropId"]:
                drop_id = int(reward[column] or 0)
                if not drop_id:
                    continue
                for item in self.drop_id_rewards(drop_id):
                    by_reward.setdefault(reward_id, []).append({"Tier": tier, **item})

        return {reward_id: self.aggregate_sheet_rows(rows) for reward_id, rows in by_reward.items()}

    @staticmethod
    def aggregate_sheet_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        order: list[tuple[str, str]] = []
        totals: dict[tuple[str, str], Any] = {}
        for row in rows:
            key = (str(row["Tier"]), str(row["Tên Rewards"]))
            if key not in totals:
                order.append(key)
                totals[key] = row["Số Lượng"]
                continue
            old = totals[key]
            new = row["Số Lượng"]
            totals[key] = old + new if isinstance(old, int) and isinstance(new, int) else f"{old}+{new}"
        return [{"Tier": tier, "Tên Rewards": name, "Số Lượng": totals[(tier, name)]} for tier, name in order]

    def sheets_for_active_keys(
        self,
        key_classify_index: int,
        primary_key: int | None,
        reward_ids: set[int] | None,
        key_ids: set[int] | None,
    ) -> dict[str, list[dict[str, Any]]]:
        keys = self.active_keys(key_classify_index, primary_key, reward_ids, key_ids)
        rows_by_reward = self.reward_sheet_rows({int(key["RewardId"]) for key in keys})
        sheets: dict[str, list[dict[str, Any]]] = {}
        used_names: set[str] = set()
        used_reward_ids: set[int] = set()
        for key in keys:
            reward_id = int(key["RewardId"])
            if reward_id in used_reward_ids:
                continue
            used_reward_ids.add(reward_id)
            base_name = key_sheet_name(key)
            sheet_name = unique_sheet_name(base_name, used_names)
            sheets[sheet_name] = wide_sheet_rows(rows_by_reward.get(reward_id, []))
        return sheets

    def rows_for_active_keys(
        self,
        key_classify_index: int,
        primary_key: int | None,
        reward_ids: set[int] | None,
        key_ids: set[int] | None,
    ) -> list[dict[str, Any]]:
        keys = self.active_keys(key_classify_index, primary_key, reward_ids, key_ids)
        reward_rows = self.reward_rows({int(key["RewardId"]) for key in keys})
        by_reward: dict[int, list[dict[str, Any]]] = {}
        for row in reward_rows:
            by_reward.setdefault(int(row["RewardId"]), []).append(row)

        output: list[dict[str, Any]] = []
        for key in keys:
            for reward in by_reward.get(int(key["RewardId"]), []):
                output.append({**key, **reward})
        return output

    def rows(self, classify_indexes: set[int], reward_ids: set[int] | None) -> list[dict[str, Any]]:
        sql = "select * from TrinityInfernoReward where ClassifyIndex in ({})".format(
            ",".join("?" for _ in classify_indexes)
        )
        params: list[Any] = sorted(classify_indexes)
        if reward_ids:
            sql += " and PrimaryKey in ({})".format(",".join("?" for _ in reward_ids))
            params.extend(sorted(reward_ids))
        sql += " order by ClassifyIndex, PrimaryKey, SecondaryKey"

        output: list[dict[str, Any]] = []
        for reward in self.reward_con.execute(sql, params).fetchall():
            base = {
                "ClassifyIndex": reward["ClassifyIndex"],
                "RewardId": reward["PrimaryKey"],
                "Tier": TIER_LABELS.get(reward["SecondaryKey"], str(reward["SecondaryKey"])),
            }
            for idx in range(1, 21):
                drop_id = int(reward[f"MainDropId{idx}"] or 0)
                ratio = int(reward[f"Ratio{idx}"] or 0)
                if not drop_id or ratio <= 0:
                    continue
                kind, detail = self.describe_drop_id(drop_id)
                output.append(
                    {
                        **base,
                        "Slot": idx,
                        "ChanceWeight": ratio,
                        "DropId": drop_id,
                        "DropIdType": kind,
                        "Reward": detail,
                    }
                )

            for label, column in [("Additional", "SubDropId"), ("Abundant Additional", "PlentyDropId")]:
                drop_id = int(reward[column] or 0)
                if not drop_id:
                    continue
                kind, detail = self.describe_drop_id(drop_id)
                output.append(
                    {
                        **base,
                        "Slot": label,
                        "ChanceWeight": int(reward["PlentyPropRatio"] or 0) if column == "PlentyDropId" else "",
                        "DropId": drop_id,
                        "DropIdType": kind,
                        "Reward": detail,
                    }
                )
        return output


def parse_ids(value: str | None) -> set[int] | None:
    if not value:
        return None
    return {int(part.strip()) for part in value.split(",") if part.strip()}


def parse_bool(value: str | bool | None) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


def unique_sheet_name(name: str, used_names: set[str]) -> str:
    cleaned = re.sub(r"[\[\]:*?/\\]", "_", name)[:31] or "Sheet"
    candidate = cleaned
    counter = 2
    while candidate in used_names:
        suffix = f"_{counter}"
        candidate = cleaned[: 31 - len(suffix)] + suffix
        counter += 1
    used_names.add(candidate)
    return candidate


def short_key_name(name: str) -> str:
    cleaned = name.strip()
    cleaned = re.sub(r"^Netherworld\s+", "", cleaned)
    cleaned = cleaned.replace("Hell Key of Destiny", "Destiny Key")
    return cleaned


def key_sheet_name(key: dict[str, Any]) -> str:
    key_id = str(key["KeyId"])
    item_level = str(key.get("ItemLevel") or "")
    suffix = f"-{item_level}" if item_level else ""
    prefix = f"{key_id}-"
    max_key_name_len = max(1, 31 - len(prefix) - len(suffix))
    name = short_key_name(str(key["KeyName"]))[:max_key_name_len].rstrip(" -")
    return f"{prefix}{name}{suffix}"


def combine_quantity(left: Any, right: Any) -> Any:
    if left in ("", None):
        return right
    if right in ("", None):
        return left
    if isinstance(left, int) and isinstance(right, int):
        return left + right
    return f"{left}+{right}"


def normalize_reward(name: str, quantity: Any, tier: str) -> tuple[str, Any] | None:
    cleaned = name.strip()

    gold_match = re.fullmatch(r"([\d,]+) Gold Bars?", cleaned)
    if gold_match and isinstance(quantity, int):
        return "Gold", int(gold_match.group(1).replace(",", "")) * quantity

    silver_match = re.fullmatch(r"([\d,]+) Silver Safe", cleaned)
    if silver_match and isinstance(quantity, int):
        return "Silver", int(silver_match.group(1).replace(",", "")) * quantity

    cleaned = re.sub(r"^Netherworld\s+", "", cleaned)
    cleaned = re.sub(r"^(Base|Max) Level\s+", "", cleaned)
    cleaned = re.sub(r"^Level\s+\d+\s+", "", cleaned)
    if cleaned == "Gem Chest" and tier in GEM_HIDDEN_TIERS:
        return None
    return cleaned, quantity


def wide_sheet_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    reward_names: list[str] = []
    by_tier: dict[str, dict[str, Any]] = {}
    for row in rows:
        tier = str(row["Tier"])
        normalized = normalize_reward(str(row["Tên Rewards"]), row["Số Lượng"], tier)
        if normalized is None:
            continue
        reward, quantity = normalized
        if reward not in reward_names:
            reward_names.append(reward)
        tier_row = by_tier.setdefault(tier, {WIDE_LEVEL_COLUMN: tier})
        tier_row[reward] = combine_quantity(tier_row.get(reward), quantity)

    ordered_tiers = [tier for tier in TIER_ORDER if tier in by_tier]
    ordered_tiers.extend(tier for tier in by_tier if tier not in ordered_tiers)
    reward_names = [
        reward
        for reward in reward_names
        if not is_single_count_artisan_column(reward, by_tier.values())
    ]
    columns = [WIDE_LEVEL_COLUMN, *reward_names]

    wide_rows: list[dict[str, Any]] = []
    for tier in ordered_tiers:
        source = by_tier[tier]
        wide_rows.append({column: source.get(column, "") for column in columns})
    return wide_rows


def is_single_count_artisan_column(reward: str, tier_rows: Any) -> bool:
    if not reward.startswith(ARTISAN_SINGLE_COUNT_PREFIXES):
        return False
    values = [row.get(reward) for row in tier_rows if row.get(reward) not in ("", None)]
    return bool(values) and all(value == 1 for value in values)


def column_letter(index: int) -> str:
    letters = ""
    while index:
        index, remainder = divmod(index - 1, 26)
        letters = chr(65 + remainder) + letters
    return letters


def xlsx_cell(value: Any, row_index: int, col_index: int) -> str:
    ref = f"{column_letter(col_index)}{row_index}"
    if isinstance(value, int | float):
        return f'<c r="{ref}"><v>{value}</v></c>'
    text = escape(str(value))
    return f'<c r="{ref}" t="inlineStr"><is><t>{text}</t></is></c>'


def xlsx_sheet_xml(rows: list[dict[str, Any]]) -> str:
    columns = list(rows[0]) if rows else [WIDE_LEVEL_COLUMN]
    all_rows = [dict(zip(columns, columns, strict=True)), *rows]
    xml_rows = []
    for row_index, row in enumerate(all_rows, start=1):
        cells = "".join(xlsx_cell(row.get(column, ""), row_index, col_index) for col_index, column in enumerate(columns, start=1))
        xml_rows.append(f'<row r="{row_index}">{cells}</row>')
    cols = "".join(
        f'<col min="{idx}" max="{idx}" width="{"14" if idx == 1 else "22"}" customWidth="1"/>'
        for idx in range(1, len(columns) + 1)
    )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f"<cols>{cols}</cols>"
        f'<sheetData>{"".join(xml_rows)}</sheetData>'
        '</worksheet>'
    )


def write_xlsx(sheets: dict[str, list[dict[str, Any]]], xlsx_path: Path) -> None:
    sheet_names = list(sheets)
    workbook_sheets = "".join(
        f'<sheet name={quoteattr(name)} sheetId="{idx}" r:id="rId{idx}"/>'
        for idx, name in enumerate(sheet_names, start=1)
    )
    workbook_rels = "".join(
        f'<Relationship Id="rId{idx}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{idx}.xml"/>'
        for idx in range(1, len(sheet_names) + 1)
    )
    overrides = "".join(
        f'<Override PartName="/xl/worksheets/sheet{idx}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        for idx in range(1, len(sheet_names) + 1)
    )

    with zipfile.ZipFile(xlsx_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            f"{overrides}</Types>",
        )
        zf.writestr(
            "_rels/.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            "</Relationships>",
        )
        zf.writestr(
            "xl/workbook.xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f"<sheets>{workbook_sheets}</sheets></workbook>",
        )
        zf.writestr(
            "xl/_rels/workbook.xml.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f"{workbook_rels}</Relationships>",
        )
        for idx, name in enumerate(sheet_names, start=1):
            zf.writestr(f"xl/worksheets/sheet{idx}.xml", xlsx_sheet_xml(sheets[name]))


def write_csv(rows: list[dict[str, Any]], csv_path: Path) -> None:
    if pd:
        pd.DataFrame(rows).to_csv(csv_path, index=False, encoding="utf-8-sig")
        return

    import csv

    columns = list(rows[0])
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def print_grouped(rows: list[dict[str, Any]], max_rows: int) -> None:
    columns = ["Tier", "Slot", "ChanceWeight", "DropId", "DropIdType", "Reward"]
    grouped: dict[int, list[dict[str, Any]]] = {}
    for row in rows:
        grouped.setdefault(int(row["KeyId"]), []).append(row)

    printed = 0
    for key_rows in grouped.values():
        first = key_rows[0]
        print()
        print(
            f"=== {first['KeyName']} | KeyId {first['KeyId']} | RewardId {first['RewardId']} | "
            f"{first['InfernoType']} | Jump {first['JumpCount']} | Boxes {first['RewardBoxCount']} ==="
        )
        if pd:
            df = pd.DataFrame(key_rows)[columns]
            table = df.to_string(index=False)
        else:
            table = "\n".join(
                " | ".join(str(row.get(col, "")) for col in columns)
                for row in key_rows
            )
        print(table)
        printed += len(key_rows)
        if max_rows and printed >= max_rows:
            break


def main() -> None:
    parser = argparse.ArgumentParser(description="Mine Paradise Hell / Trinity Inferno chest reward parameters.")
    parser.add_argument("--env-file", default=None, help="Config file path. Defaults to paradise_hell.env beside this script.")
    parser.add_argument("--section", default=None, choices=sorted(SECTION_CLASSIFY_INDEX), help="Section filter.")
    parser.add_argument("--classify-index", default=None, help="Comma-separated ClassifyIndex values, e.g. 10801.")
    parser.add_argument("--key-classify-index", type=int, default=None, help="TrinityInferno key ClassifyIndex. Current EN season is 98000010.")
    parser.add_argument("--primary-key", type=int, default=None, help="TrinityInferno PrimaryKey. Paradise Hell/Netherworld is 2004.")
    parser.add_argument("--reward-id", default=None, help="Comma-separated TrinityInfernoReward PrimaryKey values.")
    parser.add_argument("--key-id", default=None, help="Comma-separated key item ids.")
    parser.add_argument("--csv", default=None, help="Optional output CSV path.")
    parser.add_argument("--xlsx", default=None, help="Optional output XLSX path. Creates one sheet per active key id.")
    parser.add_argument("--max-rows", type=int, default=200, help="Rows to print. Use 0 for all.")
    parser.add_argument("--raw-template", action="store_true", help="Read reward templates directly, without filtering active keys.")
    args = parser.parse_args()

    env_file = Path(args.env_file) if args.env_file else DEFAULT_ENV_FILE
    env_base = env_file.resolve().parent
    env = load_env(env_file)
    root = Path(env.get("TABLE_DATA_DIR", DEFAULT_TABLE_DATA_DIR)).resolve()

    section = (args.section or env.get("PARADISE_HELL_SECTION") or "paradise_hell").lower()
    classify_indexes = parse_ids(args.classify_index or env.get("PARADISE_HELL_CLASSIFY_INDEX"))
    if classify_indexes is None:
        classify_indexes = SECTION_CLASSIFY_INDEX[section]
    reward_ids = parse_ids(args.reward_id or env.get("PARADISE_HELL_REWARD_ID"))
    key_ids = parse_ids(args.key_id or env.get("PARADISE_HELL_KEY_ID"))
    key_classify_index = int(args.key_classify_index or env.get("PARADISE_HELL_KEY_CLASSIFY_INDEX") or DEFAULT_KEY_CLASSIFY_INDEX)
    primary_key_value = args.primary_key if args.primary_key is not None else env.get("PARADISE_HELL_PRIMARY_KEY")
    primary_key = int(primary_key_value) if primary_key_value not in (None, "") else SECTION_PRIMARY_KEY.get(section)
    csv_value = args.csv if args.csv is not None else env.get("PARADISE_HELL_CSV")
    xlsx_value = args.xlsx if args.xlsx is not None else env.get("PARADISE_HELL_XLSX")
    max_rows = args.max_rows if args.max_rows != 200 else int(env.get("PARADISE_HELL_MAX_ROWS", "200"))
    raw_template = args.raw_template or parse_bool(env.get("PARADISE_HELL_RAW_TEMPLATE"))

    miner = ParadiseHellMiner(root, env)
    try:
        rows = (
            miner.rows(classify_indexes, reward_ids)
            if raw_template
            else miner.rows_for_active_keys(key_classify_index, primary_key, reward_ids, key_ids)
        )
        sheets = (
            {}
            if raw_template or not xlsx_value
            else miner.sheets_for_active_keys(key_classify_index, primary_key, reward_ids, key_ids)
        )
    finally:
        miner.close()

    if not rows:
        print("No Paradise Hell reward rows found.")
        return

    if csv_value:
        csv_path = output_path(csv_value, env_base)
        write_csv(rows, csv_path)
        print(f"Saved CSV: {csv_path.resolve()}")

    if xlsx_value:
        if raw_template:
            print("Skipped XLSX: sheet-per-key output is only available in active-key mode.")
        else:
            xlsx_path = output_path(xlsx_value, env_base)
            write_xlsx(sheets, xlsx_path)
            print(f"Saved XLSX: {xlsx_path.resolve()}")

    if pd:
        pd.set_option("display.max_colwidth", 120)
        pd.set_option("display.width", 240)
    if raw_template:
        if pd:
            df = pd.DataFrame(rows)
            print(df.head(max_rows).to_string(index=False) if max_rows else df.to_string(index=False))
        else:
            for row in rows[: max_rows or None]:
                print(row)
    else:
        print_grouped(rows, max_rows)


if __name__ == "__main__":
    main()
