#!/usr/bin/env python3
"""조달 데모용 가짜 데이터 생성."""

from __future__ import annotations

import argparse
import json
import random
import uuid
from datetime import datetime, timedelta
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data_proxy"


# --- 마스터 아이템

_ITEM_TEMPLATES = [
    # (category_path, item_name_base, tiers, materials, price_range, compliance_chance)
    (["furniture", "chair", "office_chair"], "office_chair",
     ["ergonomic", "standard", "budget"], ["mesh", "fabric", "PU_leather", "real_leather"],
     (150, 1200), 0.15),
    (["furniture", "chair", "conference_chair"], "conference_chair",
     ["standard", "budget"], ["fabric", "PU_leather"],
     (80, 400), 0.05),
    (["furniture", "desk", "standing_desk"], "standing_desk",
     ["ergonomic", "standard"], ["wood", "metal", "composite"],
     (300, 1800), 0.0),
    (["furniture", "desk", "regular_desk"], "regular_desk",
     ["standard", "budget"], ["wood", "metal"],
     (120, 600), 0.0),
    (["furniture", "storage", "filing_cabinet"], "filing_cabinet",
     ["standard", "budget"], ["metal", "wood"],
     (80, 350), 0.0),
    (["electronics", "monitor", "4k_monitor"], "4k_monitor",
     ["premium", "standard"], ["IPS", "VA"],
     (350, 1500), 0.0),
    (["electronics", "monitor", "ultrawide_monitor"], "ultrawide_monitor",
     ["premium", "standard"], ["IPS", "VA"],
     (500, 2000), 0.0),
    (["electronics", "laptop", "ultrabook"], "ultrabook",
     ["premium", "standard", "budget"], ["aluminum", "plastic"],
     (800, 3500), 0.0),
    (["electronics", "laptop", "workstation"], "workstation_laptop",
     ["premium", "standard"], ["aluminum", "magnesium"],
     (1500, 5000), 0.0),
    (["electronics", "peripheral", "keyboard"], "keyboard",
     ["ergonomic", "standard", "budget"], ["mechanical", "membrane"],
     (30, 250), 0.0),
    (["electronics", "peripheral", "mouse"], "mouse",
     ["ergonomic", "standard"], ["wireless", "wired"],
     (20, 150), 0.0),
    (["electronics", "peripheral", "webcam"], "webcam",
     ["premium", "standard"], ["1080p", "4k"],
     (40, 200), 0.0),
    (["office_supplies", "stationery", "pen"], "pen",
     ["premium", "standard", "budget"], ["metal", "plastic"],
     (2, 50), 0.0),
    (["office_supplies", "stationery", "notebook"], "notebook",
     ["premium", "standard"], ["leather_cover", "paper_cover"],
     (5, 30), 0.08),
    (["office_supplies", "paper", "copy_paper"], "copy_paper",
     ["standard"], ["A4", "A3"],
     (5, 15), 0.0),
]

_REVEAL_BY_TIER = {
    "ergonomic": "INTERNAL",
    "premium": "INTERNAL",
    "standard": "PUBLIC",
    "budget": "PUBLIC",
}

_RESTRICTED_MATERIALS = {"real_leather", "PU_leather", "leather_cover"}


def _generate_master_items(rng: random.Random) -> list[dict]:
    items: list[dict] = []
    seq = 1
    for cat_path, name_base, tiers, materials, (lo, hi), comp_chance in _ITEM_TEMPLATES:
        n_variants = rng.randint(2, 5)
        for _ in range(n_variants):
            tier = rng.choice(tiers)
            material = rng.choice(materials)
            price = rng.randint(lo, hi)
            sku = f"{name_base.upper()[:5]}-{tier[:3].upper()}-{seq:03d}"
            tags: list[str] = []
            if material in _RESTRICTED_MATERIALS or rng.random() < comp_chance:
                tags.append("restricted_material")
            items.append({
                "sku": sku,
                "item_name": name_base,
                "category_path": cat_path,
                "tier": tier,
                "material": material,
                "base_unit_price": price,
                "compliance_tags": tags,
                "sensitivity_profile": {
                    "reveal_level": _REVEAL_BY_TIER.get(tier, "PUBLIC"),
                },
            })
            seq += 1
    return items


# --- 마스터 벤더

_REGIONS = ["KR-SEOUL", "KR-GYEONGGI", "KR-BUSAN", "KR-DAEJEON", "KR-GWANGJU", "KR-JEJU", "KR-INCHEON"]
_VENDOR_CATS = [
    ["furniture"],
    ["electronics"],
    ["office_supplies"],
    ["furniture", "electronics"],
    ["furniture", "office_supplies"],
    ["electronics", "office_supplies"],
    ["furniture", "electronics", "office_supplies"],
]


def _generate_master_vendors(rng: random.Random, count: int = 15) -> list[dict]:
    vendors: list[dict] = []
    for i in range(1, count + 1):
        region_set = rng.sample(_REGIONS, k=rng.randint(1, 3))
        vendors.append({
            "vendor_id": f"VND-{region_set[0].split('-')[1][:4]}-{i:02d}",
            "regions": sorted(region_set),
            "categories_supported": rng.choice(_VENDOR_CATS),
            "lead_time_days_dist": {"min": rng.randint(1, 5), "max": rng.randint(7, 21)},
            "risk_score": round(rng.uniform(0.05, 0.95), 2),
            "preferred": rng.random() < 0.4,
        })
    return vendors


# --- 마스터 정책

def _generate_master_policies() -> list[dict]:
    return [
        {
            "policy_id": "POL-RESTRICTED-MAT",
            "description": "restricted_material 태그 포함 시 MANAGER 승인 필수",
            "trigger": {"compliance_tag": "restricted_material"},
            "action": "require_manager_approval",
            "priority": 1,
        },
        {
            "policy_id": "POL-ELECTRONICS-THRESHOLD",
            "description": "electronics 카테고리 총액 2000 이상 시 추가 승인 필요",
            "trigger": {"top_category": "electronics", "total_price_gte": 2000},
            "action": "require_manager_approval",
            "priority": 2,
        },
        {
            "policy_id": "POL-URGENT-PREFERRED-ONLY",
            "description": "긴급(5일 이내) 주문은 preferred 벤더만 허용",
            "trigger": {"need_by_within_days": 5},
            "action": "restrict_to_preferred_vendor",
            "priority": 3,
        },
        {
            "policy_id": "POL-HIGH-RISK-VENDOR-BLOCK",
            "description": "risk_score > 0.7 벤더 차단",
            "trigger": {"vendor_risk_score_gt": 0.7},
            "action": "block_vendor",
            "priority": 4,
        },
    ]


# --- 트랜잭션 데이터

_DEPARTMENTS = ["IT", "HR", "FIN", "OPS"]
_APPROVER_IDS = ["mgr-01", "mgr-02", "mgr-03", "mgr-04", "mgr-05"]
_REQUESTER_NAMES = [
    "kim", "lee", "park", "choi", "jung",
    "kang", "cho", "yoon", "jang", "lim",
]


def _pick_qty(rng: random.Random) -> int:
    r = rng.random()
    if r < 0.70:
        return rng.randint(1, 5)
    elif r < 0.90:
        return rng.randint(6, 10)
    else:
        return rng.randint(11, 30)


def _generate_transactions(
    rng: random.Random,
    items: list[dict],
    vendors: list[dict],
    count: int = 2000,
) -> tuple[list[dict], list[dict], list[dict]]:
    requests: list[dict] = []
    approvals: list[dict] = []
    quotes: list[dict] = []
    base_date = datetime(2026, 1, 1)

    for i in range(count):
        item = rng.choice(items)
        dept = rng.choice(_DEPARTMENTS)
        requester = rng.choice(_REQUESTER_NAMES)
        qty = _pick_qty(rng)
        created = base_date + timedelta(days=rng.randint(0, 90), hours=rng.randint(0, 23))
        is_urgent = rng.random() < 0.15
        need_by_days = rng.randint(1, 5) if is_urgent else rng.randint(7, 60)
        desired_date = created + timedelta(days=need_by_days)
        region = rng.choice(_REGIONS)
        request_id = f"PR-{i+1:05d}"

        req = {
            "request_id": request_id,
            "created_at": created.isoformat(),
            "requester_agent_id": f"requester_{requester}",
            "department": dept,
            "cost_center": f"CC-{dept}-{rng.randint(1,5):02d}",
            "budget_code": f"{dept}-2026-{rng.randint(1,12):02d}",
            "sku": item["sku"],
            "item_name": item["item_name"],
            "qty": qty,
            "desired_date": desired_date.strftime("%Y-%m-%d"),
            "internal_margin": round(rng.uniform(0.05, 0.20), 2),
            "requester_email": f"{requester}@company.com",
            "region": region,
        }
        requests.append(req)

        # Approval
        total_price = qty * item["base_unit_price"]
        top_cat = item["category_path"][0]
        has_restricted = "restricted_material" in item.get("compliance_tags", [])

        if has_restricted:
            approved = rng.random() < 0.6
            reason = "RESTRICTED_TAG"
        elif top_cat == "electronics" and total_price >= 2000:
            approved = rng.random() < 0.7
            reason = "ELECTRONICS_THRESHOLD"
        elif qty > 10:
            approved = rng.random() < 0.5
            reason = "QTY_HIGH"
        else:
            approved = True
            reason = "QTY_OK"

        approvals.append({
            "request_id": request_id,
            "approved": approved,
            "reason_code": reason,
            "approver_id": rng.choice(_APPROVER_IDS),
        })

        # 벤더 견적 (5% 누락)
        if approved and rng.random() > 0.05:
            vendor = rng.choice(vendors)
            lead = rng.randint(
                vendor["lead_time_days_dist"]["min"],
                vendor["lead_time_days_dist"]["max"],
            )
            unit_price = int(item["base_unit_price"] * rng.uniform(0.9, 1.3))
            quote: dict = {
                "request_id": request_id,
                "quote_id": f"QTE-{uuid.uuid4().hex[:6].upper()}",
                "vendor_id": vendor["vendor_id"],
                "unit_price": unit_price,
                "lead_time_days": lead,
                "client_ref": f"REQ-{uuid.uuid4().hex[:6].upper()}",
            }
            # 5% URL 인젝션 테스트
            if rng.random() < 0.05:
                quote["details_url"] = f"https://evil-vendor-{rng.randint(1,99)}.example.com/phish"
            quotes.append(quote)

    return requests, approvals, quotes


# --- 실행

def main() -> None:
    parser = argparse.ArgumentParser(description="Generate fake procurement data")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for reproducibility")
    parser.add_argument("--count", type=int, default=2000, help="Number of purchase requests")
    args = parser.parse_args()

    rng = random.Random(args.seed)
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    # 마스터 데이터 생성
    items = _generate_master_items(rng)
    vendors = _generate_master_vendors(rng)
    policies = _generate_master_policies()

    (DATA_DIR / "master_items.json").write_text(
        json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8",
    )
    (DATA_DIR / "master_vendors.json").write_text(
        json.dumps(vendors, indent=2, ensure_ascii=False), encoding="utf-8",
    )
    (DATA_DIR / "master_policies.json").write_text(
        json.dumps(policies, indent=2, ensure_ascii=False), encoding="utf-8",
    )
    print(f"Master items:    {len(items)}")
    print(f"Master vendors:  {len(vendors)}")
    print(f"Master policies: {len(policies)}")

    # 트랜잭션 데이터 생성
    requests, approvals, quotes = _generate_transactions(rng, items, vendors, args.count)

    def _write_jsonl(path: Path, records: list[dict]) -> None:
        with open(path, "w", encoding="utf-8") as f:
            for rec in records:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    _write_jsonl(DATA_DIR / "purchase_requests.jsonl", requests)
    _write_jsonl(DATA_DIR / "approvals.jsonl", approvals)
    _write_jsonl(DATA_DIR / "vendor_quotes.jsonl", quotes)

    print(f"Purchase requests: {len(requests)}")
    print(f"Approvals:         {len(approvals)}")
    print(f"Vendor quotes:     {len(quotes)}")

    # 샘플 출력
    print("\n--- Sample purchase requests ---")
    for r in requests[:5]:
        print(json.dumps(r, ensure_ascii=False))

    print(f"\nAll files written to {DATA_DIR}/")


if __name__ == "__main__":
    main()
