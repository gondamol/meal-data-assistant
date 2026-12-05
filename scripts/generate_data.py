"""Generate the synthetic programme data in data/raw/ (deterministic, seed 2026).

    uv run python scripts/generate_data.py

A made-up community maternal and child health programme ("Mama na Mtoto") run by
community health volunteers (CHVs) in nine sub-counties of Kisumu, Homa Bay and
Siaya, January 2025 to September 2026. No real person, household or facility
record is used: every id, date and count is generated here. Place names are real
so the questions read naturally; the numbers say nothing about those places.

The exports imitate a SurveyCTO/ODK project, including the problems real exports
have. Each planted problem is counted in data/raw/_planted_issues.json, so the
tests can check that the warehouse's cleaning rules find exactly these.
"""

from __future__ import annotations

import csv
import json
import random
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
SEED = 2026
EXTRACTED_ON = date(2026, 10, 10)  # the export date: referral follow-up is cut off here

SUB_COUNTIES = {
    "Kisumu": ["Kisumu East", "Nyando", "Seme"],
    "Homa Bay": ["Rachuonyo North", "Ndhiwa", "Suba South"],
    "Siaya": ["Bondo", "Rarieda", "Ugenya"],
}
# Spellings field teams actually type; the warehouse maps them back (seed sub_county_aliases).
ALIASES = {
    "Kisumu East": ["kisumu east", "Kisumu-East"],
    "Rachuonyo North": ["Rachuonyo Nth", "rachuonyo north"],
    "Suba South": ["Suba S.", "suba south"],
    "Ugenya": ["UGENYA"],
}
QUARTERS = [(2025, q) for q in (1, 2, 3, 4)] + [(2026, q) for q in (1, 2, 3)]
FACILITIES = {
    "Kisumu East": ["Kisumu East Sub-County Hospital", "Nyalunya Health Centre"],
    "Nyando": ["Ahero Sub-County Hospital", "Nyang'oma Health Centre"],
    "Seme": ["Manyuanda Health Centre", "Kombewa Sub-County Hospital"],
    "Rachuonyo North": ["Kendu Bay Sub-County Hospital", "Rachuonyo Health Centre"],
    "Ndhiwa": ["Ndhiwa Sub-County Hospital", "Pala Health Centre"],
    "Suba South": ["Magunga Health Centre", "Sindo Health Centre"],
    "Bondo": ["Bondo Sub-County Hospital", "Usigu Health Centre"],
    "Rarieda": ["Madiany Sub-County Hospital", "Aram Health Centre"],
    "Ugenya": ["Ukwala Sub-County Hospital", "Sega Health Centre"],
}

# Per sub-county behaviour, so the indicators differ in ways a manager would ask about.
CHV_ACTIVE = {  # probability a CHV submits any visit in a quarter
    "Ndhiwa": 0.78,
    "Suba South": 0.85,
}
DANGER_REFERRAL = {"Suba South": 0.62, "Seme": 0.95}  # referral given a danger sign
COMPLETION_BASE = {"Nyando": 0.58, "Bondo": 0.83, "Rarieda": 0.80, "Suba South": 0.60}


def quarter_bounds(year: int, q: int) -> tuple[date, date]:
    start = date(year, 3 * q - 2, 1)
    end = date(year + (q == 4), 1 if q == 4 else 3 * q + 1, 1) - timedelta(days=1)
    return start, end


def rand_date(rng: random.Random, start: date, end: date) -> date:
    return start + timedelta(days=rng.randint(0, (end - start).days))


def stamp(d: date, rng: random.Random) -> str:
    t = datetime(d.year, d.month, d.day, rng.randint(7, 19), rng.randint(0, 59))
    return t.strftime("%Y-%m-%d %H:%M:%S")


def write(name: str, rows: list[dict]) -> None:
    with open(RAW / name, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main() -> int:
    rng = random.Random(SEED)
    RAW.mkdir(parents=True, exist_ok=True)
    planted = {
        "duplicate_submissions": 0,
        "test_submissions": 0,
        "sub_county_misspellings": 0,
        "visit_date_after_submission": 0,
        "visits_unknown_household": 0,
        "referral_completed_before_referred": 0,
        "danger_sign_missing": 0,
    }

    # --- CHVs ---------------------------------------------------------------
    chvs = []
    for county, subs in SUB_COUNTIES.items():
        for sub in subs:
            for _ in range(rng.randint(10, 14)):
                n = len(chvs) + 1
                joined = (
                    date(2025, 1, 1)
                    if rng.random() < 0.85
                    else rand_date(rng, date(2025, 4, 1), date(2026, 3, 31))
                )
                chvs.append(
                    {
                        "chv_id": f"CHV{n:03d}",
                        "county": county,
                        "sub_county": sub,
                        "joined_on": joined.isoformat(),
                    }
                )
    write("chv_roster.csv", chvs)

    # --- households ---------------------------------------------------------
    households, hh_by_chv = [], {}
    for chv in chvs:
        joined = date.fromisoformat(chv["joined_on"])
        for year, q in QUARTERS:
            start, end = quarter_bounds(year, q)
            if end < joined:
                continue
            n_new = (
                rng.randint(25, 40)
                if (start <= joined <= end) or (year, q) == (2025, 1)
                else rng.randint(0, 6)
            )
            for _ in range(n_new):
                hh = f"HH{len(households) + 1:05d}"
                sub = chv["sub_county"]
                if sub in ALIASES and rng.random() < 0.04:
                    sub = rng.choice(ALIASES[sub])
                    planted["sub_county_misspellings"] += 1
                households.append(
                    {
                        "hh_id": hh,
                        "chv_id": chv["chv_id"],
                        "sub_county": sub,
                        "registered_on": rand_date(rng, max(start, joined), end).isoformat(),
                        "members": rng.randint(2, 9),
                        "pregnant_women": int(rng.random() < 0.18),
                        "children_under5": rng.choice([0, 0, 1, 1, 1, 2, 2, 3]),
                    }
                )
                hh_by_chv.setdefault(chv["chv_id"], []).append(households[-1])
    write("households.csv", households)

    # --- visits and referrals -------------------------------------------------
    visits, referrals = [], []
    for year, q in QUARTERS:
        start, end = quarter_bounds(year, q)
        for chv in chvs:
            sub = chv["sub_county"]
            p_active = CHV_ACTIVE.get(sub, 0.93)
            if sub == "Ndhiwa" and (year, q) == (2026, 2):
                p_active = 0.55  # a quarter with many inactive CHVs
            if date.fromisoformat(chv["joined_on"]) > end or rng.random() > p_active:
                continue
            homes = [
                h for h in hh_by_chv.get(chv["chv_id"], []) if h["registered_on"] <= end.isoformat()
            ]
            if not homes:
                continue
            for _ in range(rng.randint(18, 55)):
                hh = rng.choice(homes)
                vdate = rand_date(rng, max(start, date.fromisoformat(hh["registered_on"])), end)
                vtype = rng.choices(
                    ["anc_followup", "postnatal", "child_under5", "general"], [3, 2, 4, 3]
                )[0]
                danger = rng.random() < 0.07
                p_ref = DANGER_REFERRAL.get(sub, 0.86) if danger else 0.03
                referred = rng.random() < p_ref
                key = f"uuid:{rng.getrandbits(64):016x}"
                vsub = sub
                if sub in ALIASES and rng.random() < 0.03:
                    vsub = rng.choice(ALIASES[sub])
                    planted["sub_county_misspellings"] += 1
                danger_txt = "yes" if danger else "no"
                if rng.random() < 0.01:
                    danger_txt = ""
                    planted["danger_sign_missing"] += 1
                row = {
                    "KEY": key,
                    "SubmissionDate": stamp(vdate + timedelta(days=rng.randint(0, 3)), rng),
                    "chv_id": chv["chv_id"],
                    "hh_id": hh["hh_id"],
                    "sub_county": vsub,
                    "visit_date": vdate.isoformat(),
                    "visit_type": vtype,
                    "danger_sign": danger_txt,
                    "referred": "1" if referred else "0",
                }
                visits.append(row)
                if referred:
                    p_done = COMPLETION_BASE.get(sub, 0.72) + 0.02 * QUARTERS.index((year, q))
                    if sub == "Nyando" and (year, q) == (2026, 1):
                        p_done = 0.40  # a quarter when referral completion fell
                    done = rng.random() < min(p_done, 0.95)
                    completed = vdate + timedelta(days=rng.randint(0, 25)) if done else None
                    if done and rng.random() < 0.04:  # some come back much later
                        completed = vdate + timedelta(days=rng.randint(31, 60))
                    if completed and completed > EXTRACTED_ON:
                        completed = None
                    referrals.append(
                        {
                            "referral_id": f"REF{len(referrals) + 1:05d}",
                            "visit_key": key,
                            "hh_id": hh["hh_id"],
                            "referred_on": vdate.isoformat(),
                            "facility": rng.choice(FACILITIES[sub]),
                            "service_received_on": completed.isoformat() if completed else "",
                        }
                    )

    # Plant the rest of the problems, each on a different visit, so the counts are exact.
    canonical = {s for subs in SUB_COUNTIES.values() for s in subs}
    clean = [  # misdated rows are dropped, so they must carry no other planted problem
        v
        for v in visits
        if v["sub_county"] in canonical and v["danger_sign"] and v["referred"] == "0"
    ]
    rng.shuffle(clean)
    to_duplicate, to_misdate, to_copy = clean[:140], clean[140:149], clean[149:164]
    for v in to_duplicate:  # re-submitted forms: same KEY, later submission, kept as latest
        dup = dict(v)
        dup["SubmissionDate"] = stamp(
            datetime.fromisoformat(v["SubmissionDate"]).date() + timedelta(days=1), rng
        )
        visits.append(dup)
        planted["duplicate_submissions"] += 1
    for v in to_misdate:  # typo in the visit date: later than the form was submitted
        sub_date = datetime.fromisoformat(v["SubmissionDate"]).date()
        v["visit_date"] = (sub_date + timedelta(days=rng.randint(20, 300))).isoformat()
        planted["visit_date_after_submission"] += 1
    for v in to_copy:  # household id typed wrong
        bad = dict(v)
        bad["KEY"] = f"uuid:{rng.getrandbits(64):016x}"
        bad["hh_id"] = f"HH9{rng.randint(1000, 9999)}"
        bad["referred"] = "0"
        visits.append(bad)
        planted["visits_unknown_household"] += 1
    for i in range(12):  # training-day test forms
        d = rand_date(rng, date(2025, 1, 6), date(2025, 1, 10))
        visits.append(
            {
                "KEY": f"uuid:test{i:04d}",
                "SubmissionDate": stamp(d, rng),
                "chv_id": "TEST",
                "hh_id": "HH00001",
                "sub_county": "Kisumu East",
                "visit_date": d.isoformat(),
                "visit_type": "general",
                "danger_sign": "no",
                "referred": "0",
            }
        )
        planted["test_submissions"] += 1
    for r in rng.sample([r for r in referrals if r["service_received_on"]], 7):
        r["service_received_on"] = (
            date.fromisoformat(r["referred_on"]) - timedelta(days=rng.randint(1, 20))
        ).isoformat()
        planted["referral_completed_before_referred"] += 1

    rng.shuffle(visits)
    write("visits.csv", visits)
    write("referrals.csv", referrals)

    # --- targets ---------------------------------------------------------------
    targets = []
    for subs in SUB_COUNTIES.values():
        for sub in subs:
            n_chv = sum(c["sub_county"] == sub for c in chvs)
            for year, q in QUARTERS:
                period = f"{year}-Q{q}"
                targets += [
                    {
                        "indicator_id": "IND02",
                        "sub_county": sub,
                        "period": period,
                        "target": n_chv * 32,
                    },
                    {"indicator_id": "IND04", "sub_county": sub, "period": period, "target": 80},
                    {"indicator_id": "IND06", "sub_county": sub, "period": period, "target": 90},
                ]
    write("targets.csv", targets)

    meta = {
        "seed": SEED,
        "extracted_on": EXTRACTED_ON.isoformat(),
        "planted": planted,
        "rows": {
            "chvs": len(chvs),
            "households": len(households),
            "visits": len(visits),
            "referrals": len(referrals),
        },
    }
    (RAW / "_planted_issues.json").write_text(json.dumps(meta, indent=1))
    print(json.dumps(meta, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
