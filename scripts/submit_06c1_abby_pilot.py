"""Submit the prepared 06C1 ABBY native branch and dependent historical jobs.

Run with the OLMT_pm_TianyiPY311 Python environment. This script submits only
the two explicitly named pilot cases; it never creates or selects PPE2 cases.
"""
import json
import sys
from pathlib import Path

OLMT = Path('/pscratch/sd/t/tianyihu/elm-olmt-efc')
SCRATCH = Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc/06c1_pilot')
PREFIX = 'ABBY_06c1_nativepilot4_'
FINAL = PREFIX + 'I1850CNPRDCTCBC'
HIST = PREFIX + 'I20TRCNPRDCTCBC'

sys.path.insert(0, str(OLMT))
import model_ELM  # noqa: E402


def main():
    final = model_ELM.ELMcase(casename=FINAL, olmtdir=str(OLMT))
    historical = model_ELM.ELMcase(casename=HIST, olmtdir=str(OLMT))
    for case in (final, historical):
        if not case.strict_member_paths or case.selected_members != [1, 237]:
            raise ValueError('unexpected pilot member selection or safety mode')
        if Path(case.casedir).parent != SCRATCH/'cases':
            raise ValueError('case is outside campaign-owned pilot case root')
        if Path(case.runroot) != SCRATCH/'runs':
            raise ValueError('runroot is outside campaign-owned pilot run root')
        for number in case.selected_members:
            member = Path(case.runroot)/'UQ'/case.casename/f'g{number:05d}'
            if member.exists() and any(member.iterdir()):
                raise FileExistsError('refusing populated pilot member directory: '+str(member))
    if historical.dependcase != FINAL or historical.finidat_yst != '0211':
        raise ValueError('historical case does not depend on the new 0211 final case')
    if not final.branch_manifest or final.branch_refdate != '0201-01-01':
        raise ValueError('final case is not the approved original-member branch')
    if final.use_efc_lignin or historical.use_efc_lignin:
        raise ValueError('06C1 pilot must have EFC OFF in both stages')
    record = SCRATCH/'jobs_v4.json'
    if record.exists():
        raise FileExistsError('refusing to overwrite prior job record: '+str(record))
    first_id = final.submit_case(ensemble=True)
    record.write_text(json.dumps({'final_job_id': first_id,
                                  'final_case': FINAL, 'historical_case': HIST,
                                  'historical_job_id': None,
                                  'dependency': f'afterok:{first_id}'}, indent=2)+'\n')
    second_id = historical.submit_case(depend=first_id, ensemble=True)
    record.write_text(json.dumps({'final_job_id': first_id,
                                  'final_case': FINAL, 'historical_case': HIST,
                                  'historical_job_id': second_id,
                                  'dependency': f'afterok:{first_id}'}, indent=2)+'\n')
    print('06C1 ABBY pilot submitted:', first_id, second_id,
          f'afterok:{first_id}')


if __name__ == '__main__':
    main()
