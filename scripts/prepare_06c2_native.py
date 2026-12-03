"""Preflight or create isolated four-site PPE2 native 10+7 ensemble inputs.

No model execution or scheduler submission. The original PPE2 tree is read only.
Use the OLMT_pm_TianyiPY311 interpreter from Perlmutter.
"""
import argparse
import configparser
import csv
import hashlib
import json
import shutil
import sys
from pathlib import Path

import numpy as np
from netCDF4 import Dataset

CAMPAIGN = Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc')
ORIGINAL = Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc')
PRODUCTION = CAMPAIGN/'06c2_native'
SITES = ('ABBY','JERC','OSBS','SOAP')
PLAN_MATRIX_SHA = 'fc5524902e98b801f5130147779eb38f44695143b1f30e10555e7a8156905b23'
PLAN_LIST_SHA = '77faf93901e6cb0d7a8d8f31ed161161d573ac26f12515b36e61f979ecea87bf'
sys.path.insert(0,str(Path('/pscratch/sd/t/tianyihu/elm-olmt-efc')))
from model_ELM.branch_ensemble import load_branch_manifest, assert_safe_branch_paths  # noqa: E402
from inventory_06c1_ppe2 import site_summary  # noqa: E402


def sha(path):
    with open(path,'rb') as handle:
        return hashlib.file_digest(handle,'sha256').hexdigest()


def original_cfg(site):
    path = ORIGINAL/site/'config'/f'{site}_ppe2_vertc.cfg'
    config = configparser.ConfigParser(interpolation=None)
    if not config.read(path):
        raise FileNotFoundError(path)
    return config, path


def plain(value):
    return str(value).strip().strip("'\"")


def parameter_design(config):
    listing=Path(plain(config['ensemble']['parm_list']))
    matrix_path=Path(plain(config['ensemble']['ensemble_file']))
    if listing != ORIGINAL/'params/NEON_ppe2_vertc_parmfile' or \
       matrix_path != ORIGINAL/'params/sobol18_1024.txt':
        raise ValueError('original PPE2 parameter list or matrix path changed')
    if sha(listing)!=PLAN_LIST_SHA or sha(matrix_path)!=PLAN_MATRIX_SHA:
        raise ValueError('original PPE2 parameter design hash changed')
    entries=[]
    for line in listing.read_text().splitlines():
        if line.strip() and not line.lstrip().startswith('#'):
            parts=line.split()
            entries.append((parts[0],int(parts[1])))
    matrix=np.loadtxt(matrix_path)
    if len(entries)!=18 or matrix.shape!=(1024,18) or not np.isfinite(matrix).all():
        raise ValueError('PPE2 parameter design is not a finite ordered 1024 x 18 matrix')
    baseline=Path(plain(config['case_options']['paramfile']))
    with Dataset(baseline) as nc:
        for name,index in entries:
            if name not in nc.variables or index < 0 or \
               (index and index >= nc[name].size):
                raise ValueError('PFT parameter index is invalid in site baseline: '+name)
    return listing,matrix_path,baseline,entries


def preflight(site):
    config,config_path=original_cfg(site)
    listing,matrix,baseline,entries=parameter_design(config)
    inventory=site_summary(site)
    accepted=json.loads((CAMPAIGN/'log/06c1_source_inventory.json').read_text())
    prior=next(s for s in accepted['sites'] if s['site']==site)
    if not inventory['full_component_branch_ready'] or inventory['final_member_count']!=1024:
        raise ValueError(site+' original full-component branch inventory is incomplete')
    if inventory['native_executable_sha256']!=prior['native_executable_sha256']:
        raise ValueError(site+' original native executable changed since 06C1')
    if inventory['forcing_month_count']!=84 or \
       inventory['forcing_month_first_last']!=['2018-01.nc','2024-12.nc']:
        raise ValueError(site+' meteorological forcing month range changed')
    for key in ('domainfile','surffile','srcmods','paramfile'):
        path=Path(plain(config['case_options'][key]))
        if not path.exists():
            raise FileNotFoundError(site+' '+key+': '+str(path))
    site_root=PRODUCTION/site
    assert_safe_branch_paths([site_root/'cases',site_root/'build/native',site_root/'runs'],
            ORIGINAL,[CAMPAIGN/'06c1_pilot'],production_root=site_root)
    return {'site':site,'original_config':str(config_path),
            'original_config_sha256':sha(config_path),
            'original_case':inventory['final_case'],
            'original_checkpoint':'0201-01-01-00000',
            'source_member_count':inventory['final_member_count'],
            'source_missing':inventory['component_missing_counts'],
            'source_executable':inventory['native_executable'],
            'source_executable_sha256':inventory['native_executable_sha256'],
            'parameter_list':str(listing),'parameter_list_sha256':PLAN_LIST_SHA,
            'sample_matrix':str(matrix),'sample_matrix_sha256':PLAN_MATRIX_SHA,
            'sample_shape':[1024,18],'parameter_entries':entries,
            'baseline_paramfile':str(baseline),
            'domainfile':inventory['domainfile'],'surffile':inventory['surffile'],
            'metdir':inventory['metdir'],'forcing_path':inventory['forcing_path'],
            'forcing_month_first_last':inventory['forcing_month_first_last'],
            'forcing_month_count':inventory['forcing_month_count'],
            'historical_variable_count':len([v for v in config['postprocessing']['variables'].split(',') if v.strip()]),
            'production_root':str(site_root)}


def config_text(site, original, record):
    root=PRODUCTION/site
    variable_names=[v.strip() for v in original['postprocessing']['variables'].split(',') if v.strip()]
    if len(variable_names)!=37 or not {'SR','GPP','NPP','H2OSOI','TSOI'} <= set(variable_names):
        raise ValueError(site+' historical variable interface differs from accepted PPE2 set')
    wrapped='\n            '.join(', '.join(variable_names[i:i+8])+(',' if i+8<len(variable_names) else '')
                               for i in range(0,len(variable_names),8))
    biogeo='\n'.join(f'{key} = {value}' for key,value in original['biogeochemistry'].items())
    return f'''# Full original PPE2 population; no selected_members subset.
[machine]
machine_name = pm-cpu
modelroot = /global/homes/t/tianyihu/E3SM_Hu
inputdata = /global/cfs/cdirs/e3sm/inputdata
ptclminfodata = /global/homes/t/tianyihu/E3SM_Hu/components/elm/tools/PTCLM/PTCLM_ctsmneon
caseroot = {root/'cases'}
runroot = {root/'runs'}
exeroot = {root/'build/native'}
queue = regular
project = m4803
olmt_condaenv = OLMT_pm_TianyiPY311

[simulation]
runtype = site
sites = {site}
case_names = {site}_06c2_native10x7
sitegroup = PTCLMDATA
res = {plain(original['simulation']['res'])}
mettype = site
metdir = {record['metdir']}
use_cpl_bypass = False

[biogeochemistry]
{biogeo}

[run_lengths]
nyears_ad = 0
nyears_final = 10
nyears_trans = 7
nyear_spinup_cycle = 5
trans_startyear = 2018
walltime_final = 06:00:00
walltime_trans = 02:00:00

[ensemble]
parm_list = {record['parameter_list']}
ensemble_file = {record['sample_matrix']}
nsamples = 1024
np_ensemble = 512
slots_per_node = 256
postproc_workers = 8
per_variable_only = True

[external_initialization]
target_stage = final_spinup
mode = branch
refcase = {record['original_case']}
refdate = 0201-01-01
member_manifest = {root/'manifest'/(site+'_final_0201.csv')}
source_root = {ORIGINAL}
production_root = {root}
protected_roots = {CAMPAIGN/'06c1_pilot'}
require_full_population = True

[case_options]
domainfile = {record['domainfile']}
surffile = {record['surffile']}
flanduse_timeseries = {original['case_options']['flanduse_timeseries']}
srcmods = {plain(original['case_options']['srcmods'])}
paramfile = {record['baseline_paramfile']}
use_nofire = {original['case_options']['use_nofire']}
use_vertsoilc = {original['case_options']['use_vertsoilc']}
REST_N = 5,7

[spinup_postprocessing]
variables = TSOI,H2OSOI,NPP
startyear = 201
endyear = 210
frequency = hourly

[postprocessing]
variables = {wrapped}
startyear = 2018
endyear = 2024
frequency = hourly

[efc]
use_efc_lignin = False
'''


def create(site,record):
    root=PRODUCTION/site
    config, _=original_cfg(site)
    cfg_path=CAMPAIGN/'configs'/f'{site}_native_06c2.cfg'
    if root.exists() or cfg_path.exists():
        raise FileExistsError('refusing populated 06C2 production destination for '+site)
    for folder in ('cases','runs','manifest','build/native'):
        (root/folder).mkdir(parents=True,exist_ok=False)
    manifest=root/'manifest'/f'{site}_final_0201.csv'
    with manifest.open('w',newline='') as handle:
        writer=csv.writer(handle)
        writer.writerow(('member_id','restart_dir','refcase','refdate'))
        for n in range(1,1025):
            mid=f'g{n:05d}'
            writer.writerow((mid,ORIGINAL/site/'UQ'/record['original_case']/mid,
                             record['original_case'],'0201-01-01'))
    load_branch_manifest(manifest,record['original_case'],'0201-01-01',1024,
            range(1,1025),source_root=ORIGINAL,site=site,require_complete=True)
    binary=root/'build/native/e3sm.exe'
    shutil.copy2(record['source_executable'],binary)
    if sha(binary)!=record['source_executable_sha256']:
        raise IOError('private native executable differs from original '+site)
    cfg_path.write_text(config_text(site,config,record))
    parsed=configparser.ConfigParser(interpolation=None)
    if not parsed.read(cfg_path) or parsed['ensemble'].getint('nsamples')!=1024:
        raise ValueError('generated site config is malformed: '+str(cfg_path))
    record.update({'config':str(cfg_path),'config_sha256':sha(cfg_path),
                   'manifest':str(manifest),'manifest_sha256':sha(manifest),
                   'private_executable':str(binary),'private_executable_sha256':sha(binary),
                   'production_case_prefix':f'{site}_06c2_native10x7',
                   'postprocessing_mode':'per_variable_only',
                   'selected_members':'all original g00001..g01024'})
    (root/'prepare_identity.json').write_text(json.dumps(record,indent=2)+'\n')
    return record


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--mode',choices=('preflight','create'),required=True)
    parser.add_argument('--sites',nargs='+',choices=SITES,default=list(SITES))
    args=parser.parse_args()
    for site in args.sites:
        record=preflight(site)
        if args.mode=='create':
            record=create(site,record)
        print(json.dumps({key:record[key] for key in
            ('site','source_member_count','source_missing','source_executable_sha256',
             'historical_variable_count','production_root')},sort_keys=True))


if __name__ == '__main__':
    main()
