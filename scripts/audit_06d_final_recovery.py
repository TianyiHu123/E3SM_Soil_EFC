#!/usr/bin/env python3
"""Read-only, independent audit before a timed-out 06D final-spinup retry.

Run on a shared compute node after the original final job leaves Slurm. This
does not archive or submit anything. A completed ELM member with a failed
annual/identity audit is a hard gate failure, not a candidate for rerun.
"""
import argparse
import configparser
import csv
import json
import os
import pickle
import subprocess
import traceback
from pathlib import Path

import numpy as np

from validate_06d_efc import (CAMP, COMPACT_SHA, MATRIX_SHA, PARAM_SHA, PILOT_SHA,
                              PPE, ROOT_SHA, SITES, check_member,
                              declared_schedule, need, sha)
from manage_ensemble import require_completed_member

ROOT = Path('/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc_efc_l3s3')


def run(site, job, output):
    root = ROOT/site
    prepared = json.loads((root/'manifest/prepared_identity.json').read_text())
    need(prepared['accepted'] and prepared['site'] == site, 'prepared site identity differs')
    need(sha(CAMP/'log/06c4_pilot_validation.json') == PILOT_SHA and
         sha(CAMP/'log/06c3c_forcing_summary.json') == COMPACT_SHA,
         'accepted pilot/forcing summary changed')
    cfg_path = Path(prepared['executed_config'])
    need(sha(cfg_path) == prepared['executed_config_sha256'], 'executed config changed')
    cfg = configparser.ConfigParser(interpolation=None)
    need(cfg.read(cfg_path), 'executed config missing')
    final_case = site+'_ppe2_vertc_efc_l3s3_I1850CNPRDCTCBC'
    hist_case = site+'_ppe2_vertc_efc_l3s3_I20TRCNPRDCTCBC'
    p = prepared['full_prepared_pickles'][final_case]
    need(sha(p['archive']) == sha(p['case']) == p['sha256'],
         'authoritative full prepared final pickle changed')
    with Path(p['case']).open('rb') as stream:
        final_pkl = pickle.load(stream)
    matrix_path = PPE/'params/sobol18_1024.txt'
    list_path = PPE/'params/NEON_ppe2_vertc_parmfile'
    need(sha(matrix_path) == MATRIX_SHA and sha(list_path) == PARAM_SHA,
         'original PPE2 parameter authority changed')
    matrix = np.loadtxt(matrix_path)
    need(matrix.shape == (1024, 18) and np.array_equal(final_pkl.samples, matrix.T)
         and final_pkl.selected_members == list(range(1, 1025)),
         'full original sample/selection identity differs')
    entries = [line.split()[:2] for line in list_path.read_text().splitlines()
               if line.strip() and not line.lstrip().startswith('#')]
    need(len(entries) == 18, 'original parameter list differs')
    fsum = json.loads((CAMP/'log/06c3c_forcing_summary.json').read_text())
    need(sha(Path(fsum['operational_attempt'])/'forcing_summary.json') == ROOT_SHA,
         'accepted root forcing summary changed')
    nsum = json.loads((CAMP/'log/06c2_completion_summary.json').read_text())
    schedule = declared_schedule(cfg, site, fsum, nsum)
    f = schedule['forcing_summary']
    native = schedule['native_summary']
    need(sha(native['manifest']) == native['manifest_sha256'],
         'original branch manifest changed')
    need(sha(f['forcing_members_csv']) == f['forcing_members_csv_sha256'] ==
         cfg['efc']['member_manifest_sha256'], 'accepted forcing manifest changed')
    with Path(f['forcing_members_csv']).open() as stream:
        rows = list(csv.DictReader(stream))
    need(len(rows) == 1024 and all(row['member_id'] == f'g{i:05d}' and
         row['site'] == site and int(row['sample_row']) == i
         for i, row in enumerate(rows, 1)), 'forcing member order/identity changed')
    forcing = {row['member_id']: row for row in rows}
    variables = [x.strip() for x in cfg['postprocessing']['variables'].split(',') if x.strip()]
    need(len(variables) == 37, 'historical variable contract differs')

    top = subprocess.check_output(['sacct', '-X', '-j', str(job), '-o',
                                   'JobIDRaw,State', '--parsable2', '-n'], text=True)
    states = [line.split('|')[1] for line in top.splitlines()
              if line.split('|')[0] == str(job)]
    need(states == ['TIMEOUT'], f'original final job {job} is not a confirmed TIMEOUT: {states}')
    queued = subprocess.check_output(['squeue', '-u', os.environ['USER'], '-h',
                                      '-o', '%j'], text=True).splitlines()
    need(final_case not in queued, 'an original final-case writer is active or queued')
    member_root = root/'UQ'/final_case
    need(member_root.is_dir(), 'final member root missing')
    counts = {'accepted_complete': 0, 'incomplete_populated': 0, 'missing': 0,
              'complete_but_failed_audit': 0}
    failures = []
    with (output/'members.jsonl').open('x') as stream:
        for n in range(1, 1025):
            mid = f'g{n:05d}'
            path = member_root/mid
            record = {'site': site, 'member_id': mid, 'sample_row': n,
                      'member_dir': str(path)}
            need(not path.is_symlink(), 'symlink member directory: '+str(path))
            if not path.exists():
                record['state'] = 'missing'
            else:
                need(path.is_dir(), 'non-directory member target: '+str(path))
                try:
                    require_completed_member(final_pkl, n)
                    model_done = True
                except (OSError, RuntimeError, ValueError) as error:
                    model_done = False
                    record['incomplete_reason'] = f'{type(error).__name__}: {error}'
                if model_done:
                    audit = check_member(site, n, ROOT, cfg, schedule, matrix, entries,
                                         forcing, final_case, hist_case, final_pkl, None,
                                         variables, {}, 'readiness', set())
                    if audit['accepted']:
                        record['state'] = 'accepted_complete'
                        record['terminal'] = audit['final_terminal']
                        record['annual_intervals'] = audit['annual_h0']['intervals']
                        record['parameter_sha256'] = audit['parameters_spinup']['sha256']
                    else:
                        record['state'] = 'complete_but_failed_audit'
                        record['error'] = audit['error']
                        failures.append({'member_id': mid, 'error': audit['error']})
                else:
                    record['state'] = 'incomplete_populated'
            counts[record['state']] += 1
            stream.write(json.dumps(record, sort_keys=True)+'\n')
            if n % 64 == 0:
                stream.flush()
                print(site, n, counts, flush=True)
    result = {'phase': '06D', 'site': site, 'original_final_job': job,
              'original_job_state': states[0], 'accepted_for_archive': not failures,
              'counts': counts, 'failures': failures,
              'members': str(output/'members.jsonl'),
              'members_sha256': sha(output/'members.jsonl'),
              'prepared_identity_sha256': sha(root/'manifest/prepared_identity.json'),
              'full_prepared_pickle_sha256': p['sha256'],
              'executed_config_sha256': prepared['executed_config_sha256']}
    (output/'audit_summary.json').write_text(json.dumps(result, indent=2)+'\n')
    need(not failures, 'complete final members failed independent audit; see '+str(output))
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--site', choices=SITES, required=True)
    parser.add_argument('--job', type=int, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=False)
    try:
        result = run(args.site, args.job, args.output_dir)
    except BaseException as error:
        (args.output_dir/'audit_failure.json').write_text(json.dumps({
            'phase': '06D', 'site': args.site, 'original_final_job': args.job,
            'accepted_for_archive': False,
            'error': f'{type(error).__name__}: {error}',
            'traceback': traceback.format_exc()}, indent=2)+'\n')
        raise
    print(json.dumps({'site': args.site, 'counts': result['counts'],
                      'accepted_for_archive': result['accepted_for_archive']}))


if __name__ == '__main__':
    main()
