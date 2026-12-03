"""Read prepared case contracts and stage representative members in isolated scratch.

This never launches ELM or populates a production member run directory.
"""
import argparse
import hashlib
import json
import pickle
import shutil
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
from netCDF4 import Dataset

ROOT = Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ctrlvertc_efc')
sys.path.insert(0, '/pscratch/sd/t/tianyihu/elm-olmt-efc')
import model_ELM  # noqa: E402; needed for unpickling


def xml_entries(path):
    return {entry.attrib['id']: entry.attrib.get('value')
            for entry in ET.parse(path).iter('entry')}


def namelist_value(path, key):
    for line in path.read_text().splitlines():
        if line.lstrip().startswith(key+' '):
            return line.split('=', 1)[1].strip().strip("'\"")
    raise ValueError(f'{key} missing in {path}')


def sha(path):
    with path.open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def prepared(site):
    root = ROOT/'06c2_native'/site
    stem = site+'_06c2_native10x7_'
    final, historical = [stem+s for s in ('I1850CNPRDCTCBC', 'I20TRCNPRDCTCBC')]
    cases = {}
    for label, name in (('final', final), ('historical', historical)):
        case_dir = root/'cases'/name
        with (case_dir/(name+'.pkl')).open('rb') as handle:
            case = pickle.load(handle)
        xml = xml_entries(case_dir/'env_run.xml')
        lnd = case_dir/'CaseDocs/lnd_in'
        datm = case_dir/'CaseDocs/datm_in'
        script = (case_dir/'case.submit_ensemble').read_text()
        assert case.nsamples == 1024 and case.np_ensemble == 512
        assert case.per_variable_only and case.ensemble_slots_per_node == 256
        assert case.postproc_workers == 8
        assert len(case.samples) == 18 and case.samples.shape == (18, 1024)
        assert case.exeroot == str(root/'build/native')
        assert '#SBATCH --nodes=2' in script and '#SBATCH --ntasks=512' in script
        assert '#SBATCH --qos=regular' in script and 'manage_ensemble.py' in script
        assert '--n_postproc_workers 8' in script
        assert 'srun --exact' not in script  # manager launches these dynamically
        assert xml['CONTINUE_RUN'] == 'FALSE' and xml['GET_REFCASE'] == 'FALSE'
        assert xml['STOP_OPTION'] == 'nyears'
        assert xml['REST_OPTION'] in ('nyears', '$STOP_OPTION')
        assert 'use_efc_lignin = .false.' in (root/'runs'/name/'run/efc_lignin.nml').read_text().lower()
        driver = (case_dir/'CaseDocs/drv_in').read_text().lower()
        assert 'atm_cpl_dt = 3600' in driver and 'lnd_cpl_dt = 3600' in driver
        if label == 'final':
            assert xml['RUN_TYPE'] == 'branch' and xml['RUN_REFCASE'] == site+'_ppe2_vertc_I1850CNPRDCTCBC'
            assert xml['RUN_REFDATE'] == '0201-01-01' and xml['RUN_REFTOD'] == '00000'
            assert xml['STOP_N'] == '10' and xml['REST_N'] == '5'
            assert namelist_value(lnd, 'finidat') in ('', ' ')
            assert namelist_value(lnd, 'nrevsn') == xml['RUN_REFCASE']+'.elm.r.0201-01-01-00000.nc'
            assert ' 201 2018 2022 ' in datm.read_text()
            assert 'hist_nhtfrq = -8760,-1' in lnd.read_text()
            assert 'hist_dov2xy = .true.,.true.' in lnd.read_text()
            assert len(case.branch_manifest) == 1024
        else:
            assert xml['RUN_TYPE'] == 'startup' and xml['RUN_STARTDATE'] == '2018-01-01'
            assert xml['STOP_N'] == xml['REST_N'] == '7'
            assert namelist_value(lnd, 'finidat').endswith(final+'.elm.r.0211-01-01-00000.nc')
            assert ' 2018 2018 2024 ' in datm.read_text()
            assert len(case.postproc_vars) == 37
            assert {'SR', 'GPP', 'NPP', 'H2OSOI', 'TSOI'} <= set(case.postproc_vars)
        cases[label] = case
    record = json.loads((root/'prepare_identity.json').read_text())
    assert sha(root/'build/native/e3sm.exe') == record['source_executable_sha256']
    return root, cases, record


def stage(site, root, case, record, member):
    mid = f'g{member:05d}'
    technical = root/'technical_staging'/mid
    if technical.exists():
        raise FileExistsError(technical)
    template = root/'runs'/case.casename/'run'
    staged_template = technical/'runs'/case.casename/'run'
    staged_template.parent.mkdir(parents=True)
    shutil.copytree(template, staged_template, symlinks=False)
    case.runroot = str(technical/'runs')
    case.ensemble_copy(member)
    dest = technical/'runs/UQ'/case.casename/mid
    source = Path(case.branch_manifest[mid])
    stamp = '0201-01-01-00000'
    names = [f'{record["original_case"]}.{component}.{stamp}.{ext}'
             for component,ext in (('elm.r','nc'),('cpl.r','nc'),('datm.rs1','bin'),
                                   ('elm.rh0','nc'),('elm.rh1','nc'))]
    for name in names:
        assert sha(source/name) == sha(dest/name), (mid,name)
    assert (dest/'rpointer.lnd').read_text().strip() == './'+names[0]
    assert (dest/'rpointer.drv').read_text().strip() == names[1]
    assert (dest/'rpointer.atm').read_text().splitlines()[1] == names[2]
    assert namelist_value(dest/'lnd_in', 'nrevsn') == names[0]
    assert namelist_value(dest/'lnd_in', 'finidat') in ('', ' ')
    param = dest/f'clm_params_{member:05d}.nc'
    original = source/f'clm_params_{member:05d}.nc'
    with Dataset(param) as nc, Dataset(original) as ref:
        for n, (name,index) in enumerate(record['parameter_entries']):
            current = np.asarray(nc[name][:]); old = np.asarray(ref[name][:])
            assert np.array_equal(current, old), (mid,name,'original mismatch')
            if index:
                assert np.all(current[index] == case.samples[n,member-1]), (mid,name,index)
            else:
                assert np.all(current == case.samples[n,member-1]), (mid,name)
    return {'member_id':mid,'sample_row':member,'staged_run':str(dest),
            'original_checkpoint':str(source/names[0]),
            'parameter_file':str(param),'parameter_sample_count':len(record['parameter_entries']),
            'restart_copy_count':len(names)}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('site', choices=('ABBY','JERC','OSBS','SOAP'))
    parser.add_argument('--stage-members', nargs='*', type=int, default=[])
    parser.add_argument('--record-suffix',default='')
    args=parser.parse_args()
    root,cases,record=prepared(args.site)
    result={'site':args.site,'prepared':True,'members':[]}
    for member in args.stage_members:
        result['members'].append(stage(args.site,root,cases['final'],record,member))
    suffix = '_'+'_'.join(f'g{n:05d}' for n in args.stage_members) if args.stage_members else ''
    output=root/('prepared_validation'+suffix+args.record_suffix+'.json')
    if output.exists():
        raise FileExistsError(output)
    output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__ == '__main__':
    main()
