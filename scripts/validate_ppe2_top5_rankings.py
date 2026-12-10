#!/usr/bin/env python3
"""Require all eight complete ranking outputs before plotting starts."""

from __future__ import annotations

import json

import rank_ppe2_hydrothermal as ranking


def main() -> None:
    for site in ranking.SITES:
        for ensemble in ranking.ENSEMBLES:
            path = ranking.OUT / site / f"{ensemble}.json"
            result = json.loads(path.read_text())
            if (result["site"] != site or result["ensemble"] != ensemble
                    or len(result["top5"]) != 5
                    or result["eligible_members"] < 5):
                raise ValueError(f"incomplete ranking: {path}")
            print(f"ready: {site} {ensemble}, {result['eligible_members']} members", flush=True)


if __name__ == "__main__":
    main()
