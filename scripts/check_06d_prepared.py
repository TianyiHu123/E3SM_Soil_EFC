#!/usr/bin/env python3
"""Independent prepared-case audit for a full 06D site before model submission."""
import argparse
import configparser
import gzip
import hashlib
import json
import pickle
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace

import numpy as np

CAMP=Path(__file__).resolve().parents[1]
PPE=Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc')
OLMT=Path('/pscratch/sd/t/tianyihu/elm-olmt-efc')
sys.path.insert(0,str(OLMT))
import model_ELM  # noqa: F401; pickle registration
from elm_olmt_Tianyi import load_config,validate_spinup_postprocessing
from model_ELM.set_histvars import set_histvars
from validate_06c4_efc_pilot import sha,nml


def need(ok,why):
    if not ok:raise ValueError(why)


def xml(path):
    return {x.attrib['id']:x.attrib.get('value') for x in ET.parse(path).iter('entry')}


def value(path,key):
    matches=re.findall(r'^\s*'+re.escape(key)+r'\s*=\s*(.*)$',path.read_text(),re.M|re.I)
    return matches[-1].strip().strip("'\"") if matches else None


def history_fields(path,key):
    """Read a CIME-wrapped hist_fincl list, including indented continuation lines."""
    lines=path.read_text().splitlines()
    starts=[i for i,line in enumerate(lines)
            if re.match(r'^\s*'+re.escape(key)+r'\s*=',line,re.I)]
    need(len(starts)==1,'expected one '+key+' assignment in '+str(path))
    first=lines[starts[0]].split('=',1)[1]
    parts=[first]
    for line in lines[starts[0]+1:]:
        if not re.match(r"^\s*'",line):break
        parts.append(line)
    body=' '.join(parts)
    fields=re.findall(r"'([^']+)'",body)
    need(bool(fields) and not re.sub(r"'[^']+'|[\s,]",'',body),
         'malformed '+key+' list in '+str(path))
    return fields


def main(args):
    root=args.root;site=args.site
    need(root.is_dir() and not root.is_symlink(),'production root missing/symlink')
    cfg=load_config(args.config);validate_spinup_postprocessing(cfg)
    need(cfg['simulation']['sites']==site,'config site mismatch')
    need(cfg['machine']['runroot']==str(root/site) and
         cfg['machine']['caseroot']==str(root/'cases'/site) and
         cfg['machine']['exeroot']=='' and
         cfg['external_initialization']['production_root']==str(root),
         'production case/run/build root mismatch')
    need(cfg['ensemble']['nsamples']==1024 and cfg['ensemble']['np_ensemble']==512 and
         cfg['ensemble']['slots_per_node']==256 and cfg['ensemble']['postproc_workers']==8 and
         cfg['ensemble']['per_variable_only'] is True and
         cfg['ensemble'].get('selected_members','')=='',
         'full production member/resource settings mismatch')
    stem=cfg['simulation']['case_names']+'_';final=stem+'I1850CNPRDCTCBC';hist=stem+'I20TRCNPRDCTCBC'
    need(not any(x in stem for x in ('06d','06D','pilot')),'scientific case name changed')
    build=root/site/final/'bld/e3sm.exe'
    need(build.is_file() and build.stat().st_size>0,'fresh site executable missing')
    result={'accepted':False,'site':site,'root':str(root),'config':str(args.config),
            'config_sha256':sha(args.config),'executable':str(build),'executable_sha256':sha(build),
            'cases':{},'source_mods':{}}
    revision=subprocess.check_output(['git','-C',cfg['machine']['modelroot'],'rev-parse','HEAD'],text=True).strip()
    need(revision=='c5c57db25b68d8bc87e28f1ff60e6e849939af67',
         'pinned E3SM scientific source revision changed')
    result['scientific_source_revision']=revision
    result['static_inputs']={}
    for key in ('domainfile','surffile','paramfile'):
        path=Path(cfg['case_options'][key])
        need(path.is_file() and path.stat().st_size>0,site+' static input missing: '+key)
        result['static_inputs'][key]={'path':str(path),'size':path.stat().st_size,
                                      'sha256':sha(path)}
    logs=list(build.parent.glob('e3sm.bldlog.*.gz'))
    need(len(logs)==1,'site build log missing/ambiguous')
    with gzip.open(logs[0],'rt',errors='replace') as f:buildtext=f.read()
    need('EfcLigninForcingMod.F90' in buildtext and 'DecompCascadeCNMod.F90' in buildtext,
         'dual-pool source not compiled in fresh build')
    result['build_log']=str(logs[0]);result['build_log_sha256']=sha(logs[0])
    cache=(build.parent/'cmake-bld/CMakeCache.txt').read_text()
    result['toolchain']={key:next((line.split('=',1)[1] for line in cache.splitlines()
        if line.startswith(key+':')),None) for key in
        ('CMAKE_Fortran_COMPILER','CMAKE_C_COMPILER','CMAKE_CXX_COMPILER')}
    expected_mods=CAMP/'SourceMods/control-efc-l3s3/src.elm'
    need(len(list(expected_mods.iterdir()))==5,'accepted SourceMods file count changed')
    for source in sorted(expected_mods.iterdir()):
        copied=root/'cases'/site/final/'SourceMods/src.elm'/source.name
        need(copied.is_file() and sha(copied)==sha(source),'effective SourceMods mismatch: '+source.name)
        result['source_mods'][source.name]=sha(source)
    native_cfg=load_config(CAMP/'configs'/f'{site}_native_06c2.cfg')
    for section,keys in (('simulation',('metdir','mettype','sites','res','use_cpl_bypass')),
                         ('biogeochemistry',('nutrients','nutrient_comp','soil_decomp','use_fates')),
                         ('case_options',('domainfile','surffile','paramfile','flanduse_timeseries',
                                          'use_nofire','use_vertsoilc'))):
        for key in keys:need(cfg[section].get(key)==native_cfg[section].get(key),
                             site+' static source config differs: '+section+'/'+key)
    matrix=np.loadtxt(PPE/'params/sobol18_1024.txt')
    need(matrix.shape==(1024,18),'original matrix shape changed')
    hstart=int(cfg['run_lengths']['trans_startyear']);hyears=int(cfg['run_lengths']['nyears_trans'])
    sstart=int(cfg['external_initialization']['refdate'][:4]);syears=int(cfg['run_lengths']['nyears_final'])
    for stage,case in (('spinup',final),('historical',hist)):
        casedir=root/'cases'/site/case;run=root/site/case/'run'
        with (casedir/(case+'.pkl')).open('rb') as f:obj=pickle.load(f)
        runxml=xml(casedir/'env_run.xml');buildxml=xml(casedir/'env_build.xml')
        lnd=casedir/'CaseDocs/lnd_in';datm=casedir/'CaseDocs/datm_in'
        script=casedir/'case.submit_ensemble';body=script.read_text()
        need(obj.nsamples==1024 and obj.samples.shape==(18,1024) and
             np.array_equal(obj.samples,matrix.T) and
             obj.selected_members==list(range(1,1025)) and
             obj.per_variable_only and obj.efc_stage==stage and
             obj.efc_manifest_sha256==cfg['efc']['member_manifest_sha256'] and
             len(obj.efc_manifest)==1024,
             stage+' full pickle original matrix/member/forcing identity mismatch')
        need(obj.exeroot==str(build.parent) and buildxml['EXEROOT']==str(build.parent),
             stage+' fresh site build/exeroot mismatch')
        need('#SBATCH --qos=regular' in body and '#SBATCH --time=06:00:00' in body and
             '#SBATCH --nodes=2' in body and '#SBATCH --ntasks=512' in body and
             '#SBATCH --account=m4803' in body and '--n_postproc_workers 8' in body and
             '#SBATCH --mem=' not in body,
             stage+' effective regular-QOS resource request mismatch')
        need('[ $? -eq 0 ] && rm -v' not in body and
             'rm -v '+str(root/site/'slurm_error_${SLURM_JOB_ID}.*') not in body,
             stage+' generated launcher removes scheduler logs')
        need(runxml['GET_REFCASE']=='FALSE' and runxml['STOP_OPTION']=='nyears',
             stage+' CIME run controls mismatch')
        need(value(lnd,'dtime')=='3600' and value(lnd,'spinup_state')=='0' and
             value(lnd,'use_vertsoilc')=='.true.' and value(lnd,'use_nofire')=='.true.',
             stage+' effective scientific land controls mismatch')
        need('efc_lignin' not in lnd.read_text(),stage+' EFC leaked into native lnd_in')
        sidecar=(run/'efc_lignin.nml').read_text()
        need(sidecar==obj.efc_namelist_text() and 'use_efc_lignin = .true.' in sidecar and
             "efc_lignin_file = ''" in sidecar,stage+' template EFC ON/empty marker mismatch')
        orig_case=f'{site}_ppe2_vertc_'+('I1850CNPRDCTCBC' if stage=='spinup' else 'I20TRCNPRDCTCBC')
        orig_lnd=PPE/site/orig_case/'run/lnd_in'
        for key in ('dtime','spinup_state','use_nofire','use_vertsoilc','co2_ppmv',
                    'fatmlndfrc','model_year_align_ndep','stream_year_first_ndep',
                    'stream_year_last_ndep','model_year_align_pdep','stream_year_first_pdep',
                    'stream_year_last_pdep','flanduse_timeseries'):
            need(value(lnd,key)==value(orig_lnd,key),stage+' changed original ELM setting '+key)
        if stage=='spinup':
            expected_history={}
            history_case=SimpleNamespace(
                branch_manifest={'g00001':'original checkpoint'},spinup_annual_only=True,
                postproc_vars=[],case_options=cfg['case_options'],compset='I1850CNPRDCTCBC',
                customize_namelist=lambda variable,value:expected_history.__setitem__(variable,value))
            set_histvars(history_case,spinup=True)
            expected_fields=re.findall(r"'([^']+)'",expected_history['hist_fincl1'])
            need(obj.dobuild and obj.spinup_annual_only and obj.postproc_vars==[] and
                 runxml['RUN_TYPE']=='branch' and runxml['RUN_REFDATE']==f'{sstart:04d}-01-01' and
                 runxml['RUN_REFCASE']==f'{site}_ppe2_vertc_I1850CNPRDCTCBC' and
                 runxml['STOP_N']==str(syears) and runxml['REST_N']=='5' and
                 value(lnd,'hist_nhtfrq')=='-8760' and value(lnd,'hist_mfilt')=='1' and
                 value(lnd,'hist_fincl2') is None and
                 history_fields(lnd,'hist_fincl1')==expected_fields and
                 {'TOTSOMC','TOTSOMN'} <= set(expected_fields),
                 'annual-only full-component final branch/clock/history mismatch')
            need(value(lnd,'nrevsn')==f'{site}_ppe2_vertc_I1850CNPRDCTCBC.elm.r.0201-01-01-00000.nc' and
                 value(lnd,'finidat') in ('',' '),'final branch original nrevsn/finidat mismatch')
            need(f' {sstart} 2018 2022 ' in datm.read_text(),
                 'final DATM cycling alignment mismatch')
        else:
            need(not obj.dobuild and len(obj.postproc_vars)==37 and
                 runxml['RUN_TYPE']=='startup' and
                 runxml['RUN_STARTDATE']==f'{hstart:04d}-01-01' and
                 runxml['STOP_N']==str(hyears) and runxml['REST_N']==str(hyears),
                 'historical startup/duration mismatch')
            need(value(lnd,'finidat').endswith(final+f'.elm.r.{sstart+syears:04d}-01-01-00000.nc'),
                 'historical future same-site EFC finidat mismatch')
            need(f' {hstart} {hstart} {hstart+hyears-1} ' in datm.read_text(),
                 'historical calendar-matched DATM mismatch')
        result['cases'][stage]={'case':case,'case_directory':str(casedir),
            'case_pickle_sha256':sha(casedir/(case+'.pkl')),
            'script_sha256':sha(script),'script':str(script),
            'run_xml':{k:runxml.get(k) for k in
               ('RUN_TYPE','RUN_STARTDATE','RUN_REFCASE','RUN_REFDATE','STOP_N','REST_N','GET_REFCASE')},
            'history':{'hist_nhtfrq':value(lnd,'hist_nhtfrq'),'hist_mfilt':value(lnd,'hist_mfilt')},
            'selected_members':len(obj.selected_members),'postproc_vars':obj.postproc_vars}
    result['accepted']=True
    args.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'accepted':True,'site':site,'executable_sha256':result['executable_sha256']}))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--site',choices=('ABBY','JERC','OSBS','SOAP'),required=True)
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--config',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists():raise FileExistsError(args.output)
    main(args)
