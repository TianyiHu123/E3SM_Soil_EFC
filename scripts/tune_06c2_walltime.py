"""Bound 06C2 final-spinup Slurm reservation using measured pilot/smoke runtime.

The OLMT regular-QOS ensemble script applies a 3x multiplier, so a two-hour
configured stage walltime gives a six-hour final-spinup allocation.
Historical remains at its prepared eight-hour allocation for 37 products.
Only scheduler time changes; CIME clocks, histories and science inputs do not.
"""
import argparse
import hashlib
import json
import os
import pickle
import sys
from pathlib import Path

ROOT=Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc')
sys.path.insert(0,'/pscratch/sd/t/tianyihu/elm-olmt-efc')
import model_ELM  # noqa: E402


def sha(path):
    with path.open('rb') as handle:
        return hashlib.file_digest(handle,'sha256').hexdigest()


def tune(site):
    root=ROOT/'06c2_native'/site
    config=ROOT/'configs'/(site+'_native_06c2.cfg')
    old='walltime_final = 06:00:00'
    new='walltime_final = 02:00:00'
    source=config.read_text()
    if source.count(old)!=1 or (root/'submission.json').exists():
        raise ValueError('config already modified or submitted: '+site)
    name=site+'_06c2_native10x7_I1850CNPRDCTCBC'
    case_dir=root/'cases'/name
    with (case_dir/(name+'.pkl')).open('rb') as handle:
        case=pickle.load(handle)
    script=case_dir/'case.submit_ensemble'
    if '#SBATCH --time=18:00:00' not in script.read_text():
        raise ValueError('unexpected original final-spinup launch script: '+site)
    config.write_text(source.replace(old,new))
    current=os.getcwd()
    try:
        case.create_ensemble_script(walltime='02:00:00')
    finally:
        os.chdir(current)
    if '#SBATCH --time=06:00:00' not in script.read_text():
        raise ValueError('final-spinup allocation was not updated: '+site)
    identity=root/'prepare_identity.json'
    record=json.loads(identity.read_text())
    record['config_sha256']=sha(config)
    record['final_script_sha256']=sha(script)
    record['final_sbatch_time']='06:00:00'
    record['historical_sbatch_time']='08:00:00'
    record['resource_adjustment']='pilot and three 5-year site smokes completed in under five minutes per member; 6h final cap fits the current balance with paired 8h historical reservation'
    identity.write_text(json.dumps(record,indent=2)+'\n')
    return {'site':site,'config_sha256':record['config_sha256'],
            'final_sbatch_time':record['final_sbatch_time'],
            'final_script_sha256':record['final_script_sha256']}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--sites',nargs='+',choices=('ABBY','JERC','OSBS','SOAP'),
                        default=['ABBY','JERC','OSBS','SOAP'])
    args=parser.parse_args()
    for site in args.sites: print(json.dumps(tune(site)))


if __name__=='__main__':
    main()
