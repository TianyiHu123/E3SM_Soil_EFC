#!/usr/bin/env python3
"""Inspect production-style annual-only settings without creating 06D cases."""
import configparser
import json
import sys
from pathlib import Path
from types import SimpleNamespace

CAMP=Path(__file__).resolve().parents[1]
sys.path.insert(0,'/pscratch/sd/t/tianyihu/elm-olmt-efc')
from model_ELM.set_histvars import set_histvars  # noqa: E402


def main():
    rows=[]
    for site in ('ABBY','JERC','OSBS','SOAP'):
        path=CAMP/'configs'/f'{site}_ppe2_vertc_efc_l3s3.example.cfg'
        cfg=configparser.ConfigParser(interpolation=None);cfg.read(path)
        sec=cfg['spinup_postprocessing']
        if sec.getboolean('annual_only') is not True or sec['variables'].strip():
            raise ValueError(site+' production-style spinup requests hourly diagnostics')
        values={}
        case=SimpleNamespace(branch_manifest={'g00001':'source'},spinup_annual_only=True,
            postproc_vars=[],case_options={'use_vertsoilc':'.true.'},
            compset='I1850CNPRDCTCBC',
            customize_namelist=lambda variable,value:values.__setitem__(variable,value))
        set_histvars(case,spinup=True)
        if ('hist_fincl2' in values or values['hist_nhtfrq']!='-8760' or
            values['hist_mfilt']!='1' or
            not {'TOTSOMC','TOTSOMN'} <= set(values['hist_fincl1'].replace("'",'').split(','))):
            raise ValueError(site+' annual-only effective history tape invalid')
        rows.append({'site':site,'annual_only':True,'hourly_tape':False,
                     'hist_nhtfrq':values['hist_nhtfrq'],'hist_mfilt':values['hist_mfilt'],
                     'annual_fields':len(values['hist_fincl1'].split(','))})
    print(json.dumps({'accepted':True,'sites':rows},indent=2))


if __name__=='__main__':main()
