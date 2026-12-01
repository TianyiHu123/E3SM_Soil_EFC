#!/usr/bin/env python3
"""Regenerate Fig09 monthly/daily/hourly three-case flux time series only."""
from __future__ import annotations
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plot_efc_diagnostics_05b as P
import plot_efc_diagnostics_06b2 as D

def main():
    P.style()
    parent = os.path.join(D.CAMP, "figures/06b2_l3s3")
    os.makedirs(parent, exist_ok=True)
    files = D._fig09_from_cases(parent)
    if not files:
        print("FIG09_FAILED")
        return 1
    for k, (png, pdf) in files.items():
        print(k, png, pdf)
    print("FIG09_CADENCE_DONE")
    return 0

if __name__ == "__main__":
    sys.exit(main())
