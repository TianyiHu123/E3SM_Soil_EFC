"""Shallow, read-only PPE2 branch-readiness inventory for campaign 06C1.

Checks terminal restart names and pointers, without reading history payloads.
Writes a compact JSON summary to the requested campaign-owned path.
"""
import argparse
import configparser
import hashlib
import json
import os
import re
from pathlib import Path

ORIGINAL = Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc')
SITES = ('ABBY', 'JERC', 'OSBS', 'SOAP')
DATE = '0201-01-01-00000'


def sha256(path):
    with open(path, 'rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def read_section(path, section):
    cfg = configparser.ConfigParser(interpolation=None)
    cfg.read(path)
    return dict(cfg[section])


def site_summary(site):
    site_root = ORIGINAL/site
    cfg_file = site_root/'config'/f'{site}_ppe2_vertc.cfg'
    cfg = {key: read_section(cfg_file, key) for key in
           ('machine','simulation','run_lengths','ensemble','case_options')}
    final_case = f'{site}_ppe2_vertc_I1850CNPRDCTCBC'
    hist_case = f'{site}_ppe2_vertc_I20TRCNPRDCTCBC'
    final_root = site_root/'UQ'/final_case
    historical_root = site_root/'UQ'/hist_case
    final_ids = sorted(p.name for p in final_root.iterdir() if p.is_dir() and re.fullmatch(r'g\d{5}',p.name))
    historical_ids = sorted(p.name for p in historical_root.iterdir() if p.is_dir() and re.fullmatch(r'g\d{5}',p.name))
    missing = {kind: [] for kind in ('elm','cpl','datm_stream','elm_rh0','elm_rh1','pointer')}
    for mid in final_ids:
        d = final_root/mid
        names = {
            'elm': f'{final_case}.elm.r.{DATE}.nc',
            'cpl': f'{final_case}.cpl.r.{DATE}.nc',
            'datm_stream': f'{final_case}.datm.rs1.{DATE}.bin',
            'elm_rh0': f'{final_case}.elm.rh0.{DATE}.nc',
            'elm_rh1': f'{final_case}.elm.rh1.{DATE}.nc',
        }
        for kind, name in names.items():
            file = d/name
            if not file.is_file() or file.stat().st_size == 0:
                missing[kind].append(mid)
        pointers = [d/'rpointer.lnd', d/'rpointer.drv', d/'rpointer.atm']
        if any(not p.is_file() for p in pointers):
            missing['pointer'].append(mid)
        else:
            atm = pointers[2].read_text().splitlines()
            if (names['elm'] not in pointers[0].read_text() or
                    names['cpl'] not in pointers[1].read_text() or
                    len(atm) < 2 or names['datm_stream'] not in atm[1]):
                missing['pointer'].append(mid)
    sample = final_root/final_ids[0]
    stream = (sample/'datm.streams.txt.CLM1PT.ELM_USRDAT').read_text()
    data_paths = re.findall(r'<filePath>\s*([^<]+?)\s*</filePath>', stream)
    forcing_path = Path(data_paths[-1].strip())
    months = sorted(p.name for p in forcing_path.glob('????-??.nc'))
    def selected_lines(path, names):
        return [line.strip() for line in path.read_text().splitlines()
                if any(re.match(r'^\s*'+name+r'\s*=',line,re.I) for name in names)]
    original_exe = site_root/f'{site}_ppe2_vertc_I1850CNRDCTCBC_ad_spinup/bld/e3sm.exe'
    return {
        'site':site, 'config':str(cfg_file), 'config_sha256':sha256(cfg_file),
        'final_case':final_case, 'historical_case':hist_case,
        'final_member_count':len(final_ids), 'historical_member_count':len(historical_ids),
        'member_sets_equal':final_ids == historical_ids,
        'member_first_last':[final_ids[0],final_ids[-1]],
        'terminal_refdate':'0201-01-01',
        'component_missing_counts':{k:len(v) for k,v in missing.items()},
        'component_missing_examples':{k:v[:8] for k,v in missing.items() if v},
        'full_component_branch_ready':len(final_ids)==1024 and final_ids==historical_ids and
             all(not v for v in missing.values()),
        'forcing_path':str(forcing_path),
        'forcing_month_first_last':[months[0],months[-1]], 'forcing_month_count':len(months),
        'metdir':cfg['simulation']['metdir'].strip("'\""),
        'resolution':cfg['simulation']['res'],
        'domainfile':cfg['case_options']['domainfile'].strip("'\""),
        'surffile':cfg['case_options']['surffile'].strip("'\""),
        'source_mods':cfg['case_options']['srcmods'].strip("'\""),
        'native_executable':str(original_exe), 'native_executable_bytes':original_exe.stat().st_size,
        'native_executable_sha256':sha256(original_exe),
        'parameter_file':cfg['case_options']['paramfile'].strip("'\""),
        'parameter_list':cfg['ensemble']['parm_list'].strip("'\""),
        'sample_matrix':cfg['ensemble']['ensemble_file'].strip("'\""),
        'original_settings':{
            'run_lengths':cfg['run_lengths'],
            'final_drv_in':selected_lines(sample/'drv_in',('start_type','start_ymd','stop_n','restart_n','calendar')),
            'final_lnd_in':selected_lines(sample/'lnd_in',('dtime','spinup_state','finidat','hist_mfilt','hist_nhtfrq','use_vertsoilc','use_nofire')),
            'final_datm_in':selected_lines(sample/'datm_in',('streams','taxmode')),
            'historical_drv_in':selected_lines(historical_root/final_ids[0]/'drv_in',('start_type','start_ymd','stop_n','restart_n','calendar')),
            'historical_datm_in':selected_lines(historical_root/final_ids[0]/'datm_in',('streams','taxmode')),
        },
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    sites = [site_summary(site) for site in SITES]
    parm_list = Path(sites[0]['parameter_list'])
    matrix = Path(sites[0]['sample_matrix'])
    lines = [line for line in matrix.read_text().splitlines() if line.strip()]
    result = {
        'source_root':str(ORIGINAL), 'source_is_read_only':True,
        'sites':sites,
        'parameter_list_rows':len(parm_list.read_text().splitlines()),
        'parameter_list_sha256':sha256(parm_list),
        'matrix_rows':len(lines), 'matrix_columns':len(lines[0].split()),
        'matrix_sha256':sha256(matrix),
    }
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({s['site']:{'members':s['final_member_count'],
                                'branch_ready':s['full_component_branch_ready'],
                                'missing':s['component_missing_counts']}
                      for s in sites},indent=2))


if __name__ == '__main__':
    main()
