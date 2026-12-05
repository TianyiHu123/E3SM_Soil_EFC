#!/usr/bin/env python3
"""Read-only prepared ABBY 06C4 pilot gate before any model submission."""
import argparse
import gzip
import hashlib
import json
import pickle
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

CAMP=Path(__file__).resolve().parents[1]
PPE=Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc')
sys.path.insert(0,'/pscratch/sd/t/tianyihu/elm-olmt-efc')
import model_ELM  # noqa: F401 - required to load the case pickle


def sha(path):
    with open(path,'rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def xml(path):
    return {entry.attrib['id']:entry.attrib.get('value') for entry in ET.parse(path).iter('entry')}


def nml(path,key):
    for line in path.read_text().splitlines():
        if line.lstrip().startswith(key+' '):return line.split('=',1)[1].strip().strip("'\"")
    raise ValueError(f'{key} missing in {path}')


def nml_optional(path,key):
    for line in path.read_text().splitlines():
        if line.lstrip().startswith(key+' '):return line.split('=',1)[1].strip().strip("'\"")
    return None


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--attempt',required=True,type=Path)
    args=parser.parse_args();root=args.attempt;site='ABBY'
    stem='ABBY_06c4_efc_l3s3_pilot1_'
    final,historical=(stem+'I1850CNPRDCTCBC',stem+'I20TRCNPRDCTCBC')
    build=root/site/final/'bld/e3sm.exe'
    if not build.is_file():raise FileNotFoundError('fresh EFC executable missing: '+str(build))
    expected_mods=CAMP/'SourceMods/control-efc-l3s3/src.elm'
    result={'accepted':False,'attempt':str(root),'executable':str(build),
            'executable_sha256':sha(build),'cases':{},'source_mods':{}}
    if result['executable_sha256']=='49ef13869c2d60ea8f66f33cc7f6405bdb37afc38ec815e99311fa3b395e933c':
        raise ValueError('pilot reused accepted native executable')
    buildlogs=list(build.parent.glob('e3sm.bldlog.*.gz'))
    if len(buildlogs)!=1:raise ValueError('fresh EFC build log missing or ambiguous')
    with gzip.open(buildlogs[0],'rt',errors='replace') as stream:buildtext=stream.read()
    if 'EfcLigninForcingMod.F90' not in buildtext or 'DecompCascadeCNMod.F90' not in buildtext:
        raise ValueError('fresh build log lacks selected EFC source compilation')
    result['build_log']=str(buildlogs[0]);result['build_log_sha256']=sha(buildlogs[0])
    cache=(build.parent/'cmake-bld/CMakeCache.txt').read_text()
    result['toolchain']={}
    for key in ('CMAKE_Fortran_COMPILER','CMAKE_C_COMPILER','CMAKE_CXX_COMPILER'):
        matches=[line.split('=',1)[1] for line in cache.splitlines() if line.startswith(key+':')]
        result['toolchain'][key]=matches[-1] if matches else None
    for label,name in (('final_spinup',final),('historical',historical)):
        casedir=root/'cases'/site/name
        with (casedir/(name+'.pkl')).open('rb') as stream:case=pickle.load(stream)
        runxml=xml(casedir/'env_run.xml');buildxml=xml(casedir/'env_build.xml')
        native_build=xml(CAMP/'06c2_native/ABBY/cases'/
            ('ABBY_06c2_native10x7_'+('I1850CNPRDCTCBC' if label=='final_spinup' else 'I20TRCNPRDCTCBC'))/
            'env_build.xml')
        for key in ('COMPILER','MPILIB','DEBUG','BUILD_THREADED','SMP_BUILD','COMP_INTERFACE','USE_ESMF_LIB'):
            if buildxml.get(key)!=native_build.get(key):
                raise ValueError(label+' build setting differs from accepted native: '+key)
        lnd=casedir/'CaseDocs/lnd_in';datm=casedir/'CaseDocs/datm_in'
        original_case='ABBY_ppe2_vertc_'+('I1850CNPRDCTCBC' if label=='final_spinup' else 'I20TRCNPRDCTCBC')
        original_run=PPE/'ABBY'/original_case/'run'
        stable_keys=('dtime','spinup_state','use_nofire','use_vertsoilc','co2_ppmv',
            'fatmlndfrc','model_year_align_ndep','stream_year_first_ndep',
            'stream_year_last_ndep','model_year_align_pdep',
            'stream_year_first_pdep','stream_year_last_pdep','flanduse_timeseries')
        for key in stable_keys:
            if nml_optional(lnd,key)!=nml_optional(original_run/'lnd_in',key):
                raise ValueError(label+' changed original PPE2 ELM setting '+key)
        current_surface=Path(nml(lnd,'fsurdat'))
        source_surface=Path(nml(original_run/'lnd_in','fsurdat'))
        if not current_surface.is_absolute():current_surface=root/site/name/'run'/current_surface
        if not source_surface.is_absolute():source_surface=original_run/source_surface
        if sha(current_surface)!=sha(source_surface):
            raise ValueError(label+' surface file differs from original PPE2')
        tokens=(('presaero.clim_1850 1 1850 1850',) if label=='final_spinup' else
                ('presaero.trans_1850-2000 1850 1850 2000',
                 'co2tseries.20tr 1766 1766 2010'))
        for token in tokens:
            if token not in datm.read_text() or token not in (original_run/'datm_in').read_text():
                raise ValueError(label+' changed accepted aerosol/CO2 DATM stream '+token)
        sidecar=(root/site/name/'run/efc_lignin.nml').read_text()
        script=(casedir/'case.submit_ensemble').read_text()
        assert case.nsamples==1024 and case.samples.shape==(18,1024)
        assert case.selected_members==[1,421] and case.per_variable_only
        assert case.efc_mode=='member_manifest' and len(case.efc_manifest)==1024
        assert case.efc_stage==('spinup' if label=='final_spinup' else 'historical')
        assert case.efc_manifest_sha256=='6c0795a160e305bd1fc1abce124b712533073fe94ccb6042528e41de06ae5fd1'
        assert sidecar==case.efc_namelist_text() and "use_efc_lignin = .true." in sidecar
        assert "efc_lignin_file = ''" in sidecar
        assert runxml['GET_REFCASE']=='FALSE' and runxml['STOP_OPTION']=='nyears'
        assert buildxml['EXEROOT']==str(build.parent) and case.exeroot==str(build.parent)
        assert '#SBATCH --qos=shared' in script and 'manage_ensemble.py' in script
        assert '#SBATCH --mem=32G' in script and '--n_postproc_workers 2' in script
        assert 'efc_lignin' not in lnd.read_text()
        if label=='final_spinup':
            assert case.dobuild and runxml['RUN_TYPE']=='branch'
            assert runxml['RUN_REFCASE']=='ABBY_ppe2_vertc_I1850CNPRDCTCBC'
            assert runxml['RUN_REFDATE']=='0201-01-01' and runxml['STOP_N']=='50' and runxml['REST_N']=='5'
            assert nml(lnd,'finidat') in ('',' ')
            assert nml(lnd,'nrevsn')=='ABBY_ppe2_vertc_I1850CNPRDCTCBC.elm.r.0201-01-01-00000.nc'
            assert ' 201 2018 2022 ' in datm.read_text()
            assert nml(lnd,'hist_nhtfrq')=='-8760,-1'
            assert set(case.postproc_vars)=={'K_LITR3','K_SOIL3','O_SCALAR'}
        else:
            assert not case.dobuild and runxml['RUN_TYPE']=='startup'
            assert runxml['RUN_STARTDATE']=='2018-01-01' and runxml['STOP_N']==runxml['REST_N']=='7'
            assert nml(lnd,'finidat').endswith(final+'.elm.r.0251-01-01-00000.nc')
            assert ' 2018 2018 2024 ' in datm.read_text()
            assert len(case.postproc_vars)==37
        result['cases'][label]={'case':name,'case_directory':str(casedir),
            'case_pickle_sha256':sha(casedir/(name+'.pkl')),
            'template_sidecar':sidecar,'run_xml':{k:runxml.get(k) for k in
                ('RUN_TYPE','RUN_STARTDATE','RUN_REFCASE','RUN_REFDATE','STOP_N','REST_N','GET_REFCASE')},
            'exeroot':case.exeroot,'stage':case.efc_stage,
            'selected_members':[f'g{i:05d}' for i in case.selected_members],
            'postproc_vars':case.postproc_vars,
            'script_sha256':sha(casedir/'case.submit_ensemble')}
    for source in sorted(expected_mods.iterdir()):
        if not source.is_file():continue
        copied=root/'cases'/site/final/'SourceMods/src.elm'/source.name
        if not copied.is_file() or sha(copied)!=sha(source):
            raise ValueError('effective SourceMods mismatch: '+source.name)
        result['source_mods'][source.name]=sha(source)
    result['accepted']=True
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
