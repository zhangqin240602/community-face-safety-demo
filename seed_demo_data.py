"""Create clearly labelled mock residents and fairness cases for class demos."""

from __future__ import annotations

import argparse

import database
from recognition import mock_feature_from_seed


DEMO_RESIDENTS = [
    ("演示居民A", "A-101", "demo-a@example.invalid", "resident-a"),
    ("演示居民B", "B-202", "demo-b@example.invalid", "resident-b"),
    ("演示居民C", "C-303", "demo-c@example.invalid", "resident-c"),
]


def reset_data() -> None:
    with database.connect() as conn:
        conn.executescript(
            """
            DELETE FROM recognition_events;
            DELETE FROM audit_logs;
            DELETE FROM fairness_cases;
            DELETE FROM residents;
            """
        )


def seed() -> None:
    database.init_db()
    existing_names = {item["name"] for item in database.get_residents()}
    for name, unit, contact, seed_value in DEMO_RESIDENTS:
        if name in existing_names:
            continue
        resident_id = database.add_resident(
            name=name,
            building_unit=unit,
            contact=contact,
            template=mock_feature_from_seed(seed_value),
            template_count=1,
            source="mock_demo",
        )
        database.insert_audit(
            actor_username="seed_demo_data",
            actor_role="admin",
            action="seed_demo_resident",
            target_type="resident",
            target_id=resident_id,
            detail="明确标记的课程模拟居民，没有真实身份或照片",
        )

    cases = [
        ("18-35", "authorized", "authorized", 0.91),
        ("18-35", "unknown", "unknown", 0.22),
        ("36-59", "authorized", "authorized", 0.88),
        ("60+", "authorized", "unconfirmed", 0.31),
        ("60+", "unknown", "authorized", 0.40),
    ]
    if not database.get_fairness_cases():
        for group, expected, predicted, score in cases:
            database.add_fairness_case(group, expected, predicted, score, source="mock_demo")


def main() -> int:
    parser = argparse.ArgumentParser(description="生成课程演示用 mock 数据")
    parser.add_argument("--reset", action="store_true", help="先清空当前课程数据库，再生成演示数据")
    args = parser.parse_args()
    database.init_db()
    if args.reset:
        reset_data()
    seed()
    print("已生成 3 条明确标注的 mock 居民和公平性测试样本。")
    print("这些数据不对应真实居民、联系方式或人脸照片。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
