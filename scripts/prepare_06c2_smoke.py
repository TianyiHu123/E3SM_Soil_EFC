"""Create a five-year, one-member branch compatibility smoke for JERC/OSBS/SOAP.

The full PPE2 matrix/manifest remain attached; only original g00237 is run.
This creates inputs only. The caller prepares and submits via normal OLMT.
"""
import argparse
import configparser
import hashlib
import shutil
from pathlib import Path

ROOT=Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc')


def sha(path):
    with path.open('rb') as handle:
        return hashlib.file_digest(handle,'sha256').hexdigest()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('site',choices=('JERC','OSBS','SOAP'))
    parser.add_argument('--attempt',type=int,default=2)
    args=parser.parse_args()
    site=args.site
    production=ROOT/'06c2_native'/site
    smoke=ROOT/'06c2_smoke'/(site+'_v'+str(args.attempt))
    cfg_path=ROOT/'configs'/(site+'_native_06c2_smoke_v'+str(args.attempt)+'.cfg')
    if smoke.exists() or cfg_path.exists():
        raise FileExistsError('refusing existing smoke target')
    config=configparser.ConfigParser(interpolation=None)
    config.optionxform=str  # Preserve CIME's uppercase REST_N key.
    if not config.read(ROOT/'configs'/(site+'_native_06c2.cfg')):
        raise FileNotFoundError('production config missing')
    config['machine']['caseroot']=str(smoke/'cases')
    config['machine']['runroot']=str(smoke/'runs')
    config['machine']['exeroot']=str(smoke/'build/native')
    config['machine']['queue']='shared'
    config['simulation']['case_names']=site+'_06c2_branchsmoke_v'+str(args.attempt)
    config['run_lengths']['nyears_final']='5'
    # OLMT requires a declared dependent stage for this workflow; prepare it
    # but submit only the five-year branch case in this compatibility smoke.
    config['run_lengths']['nyears_trans']='7'
    config['run_lengths']['walltime_final']='00:20:00'
    config['ensemble']['np_ensemble']='1'
    config['ensemble']['selected_members']='g00237'
    config['ensemble']['memory']='32G'
    config['external_initialization']['production_root']=str(smoke)
    config['external_initialization']['protected_roots']=str(ROOT/'06c1_pilot')+','+str(ROOT/'06c2_native')
    config['external_initialization']['require_full_population']='False'
    config['case_options']['REST_N']='5,7'
    config['spinup_postprocessing']['endyear']='205'
    for folder in ('cases','runs','build/native'):
        (smoke/folder).mkdir(parents=True,exist_ok=False)
    binary=smoke/'build/native/e3sm.exe'
    shutil.copy2(production/'build/native/e3sm.exe',binary)
    if sha(binary)!=sha(production/'build/native/e3sm.exe'):
        raise IOError('smoke binary copy differs from production native executable')
    with cfg_path.open('w') as handle:
        handle.write('# Isolated original g00237, five-year technical branch smoke.\n')
        config.write(handle)
    print(cfg_path)


if __name__=='__main__':
    main()
