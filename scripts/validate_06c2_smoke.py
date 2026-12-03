"""Validate bounded non-ABBY branch compatibility smokes, one member/site."""
import argparse
import json
import pickle
import sys
from pathlib import Path

import numpy as np
from netCDF4 import Dataset

ROOT=Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc')
sys.path.insert(0,'/pscratch/sd/t/tianyihu/elm-olmt-efc')
import model_ELM  # noqa: E402
from manage_ensemble import require_completed_member  # noqa: E402
from model_ELM.branch_ensemble import validate_hourly_product  # noqa: E402


def validate(site):
    root=ROOT/'06c2_smoke'/(site+'_v2')
    submitted=json.loads((root/'submission.json').read_text())
    case_name=site+'_06c2_branchsmoke_v2_I1850CNPRDCTCBC'
    member=root/'runs/UQ'/case_name/'g00237'
    with (root/'cases'/case_name/(case_name+'.pkl')).open('rb') as handle:
        case=pickle.load(handle)
    assert case.selected_members == [237] and case.run_n == 5 and case.startyear == 201
    log=require_completed_member(case,237)
    names={
        'cpl':site+'_ppe2_vertc_I1850CNPRDCTCBC.cpl.r.0201-01-01-00000.nc',
        'elm':site+'_ppe2_vertc_I1850CNPRDCTCBC.elm.r.0201-01-01-00000.nc',
        'datm':site+'_ppe2_vertc_I1850CNPRDCTCBC.datm.rs1.0201-01-01-00000.bin'}
    logs={kind:next(member.glob(kind+'.log.*')).read_text(errors='replace')
          for kind in ('cpl','lnd','atm')}
    assert 'Reading restart file '+names['cpl'] in logs['cpl']
    assert 'Reading restart file '+names['elm'] in logs['lnd']
    assert 'reading '+names['datm'] in logs['atm']
    assert 'at YMD,TOD =   02060101' in logs['cpl']
    assert (member/'e3sm_error.txt').stat().st_size == 0
    products={}
    for variable in ('TSOI','H2OSOI','NPP'):
        path=member/(variable+'.nc')
        with Dataset(path) as nc:
            bounds=validate_hourly_product(nc,variable,201,205)
            arr=np.ma.asarray(nc[variable][:])
            assert np.isfinite(np.ma.filled(arr,np.nan)).all()
            assert arr.shape[0] == 5*365*24
            assert nc['time'].calendar in ('noleap','365_day')
            products[variable]={'path':str(path),'hours':len(bounds),
                'shape':list(arr.shape),'units':nc[variable].units,
                'time_units':nc['time'].units,'calendar':nc['time'].calendar}
    assert products['TSOI']['shape'][1] == products['H2OSOI']['shape'][1] == 15
    assert products['NPP']['shape'][1:] == [1]
    return {'site':site,'job_id':submitted['job_id'],'member_id':'g00237',
            'success':True,'coupler_termination_log':log,'products':products,
            'historical_submitted':False}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('site',choices=('JERC','OSBS','SOAP'))
    args=parser.parse_args()
    record=validate(args.site)
    output=ROOT/'06c2_smoke'/(args.site+'_v2')/'validation.json'
    if output.exists(): raise FileExistsError(output)
    output.write_text(json.dumps(record,indent=2)+'\n')
    print(json.dumps(record,indent=2))


if __name__=='__main__':
    main()
