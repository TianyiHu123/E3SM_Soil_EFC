#!/usr/bin/env python3
"""Preserve incomplete 06D final member dirs after a validated timeout audit.

No deletion, overwrite, or submission. The independent audit is the required
predecessor; this script rechecks Slurm and retained members before renaming.
Run on a shared compute allocation, first without --apply for a dry run.
"""
import argparse
import json
import os
import pickle
import subprocess
from pathlib import Path

from audit_06d_final_recovery import ROOT
from validate_06d_efc import need, sha
from manage_ensemble import require_completed_member, strict_resume_members


def run(site, audit_dir, apply):
    root = ROOT/site
    summary_path = audit_dir/'audit_summary.json'
    summary = json.loads(summary_path.read_text())
    job = summary['original_final_job']
    need(summary['site'] == site and summary['accepted_for_archive'] and
         summary['original_job_state'] == 'TIMEOUT' and not summary['failures'],
         'independent final timeout audit did not pass')
    member_path = Path(summary['members'])
    need(sha(member_path) == summary['members_sha256'], 'audited member inventory changed')
    records = [json.loads(line) for line in member_path.read_text().splitlines()]
    need(len(records) == 1024 and all(x['member_id'] == f'g{i:05d}' and
         x['sample_row'] == i and x['site'] == site
         for i, x in enumerate(records, 1)), 'audited original member order differs')
    case = site+'_ppe2_vertc_efc_l3s3_I1850CNPRDCTCBC'
    prepared_path = root/'manifest/prepared_identity.json'
    prepared = json.loads(prepared_path.read_text())
    need(sha(prepared_path) == summary['prepared_identity_sha256'],
         'prepared site identity changed after audit')
    p = prepared['full_prepared_pickles'][case]
    need(sha(p['case']) == sha(p['archive']) == p['sha256'] ==
         summary['full_prepared_pickle_sha256'], 'full original-member pickle changed')
    with Path(p['case']).open('rb') as stream:
        full = pickle.load(stream)
    top = subprocess.check_output(['sacct','-X','-j',str(job),'-o',
                                   'JobIDRaw,State','--parsable2','-n'],text=True)
    need(any(line.split('|')[:2] == [str(job),'TIMEOUT'] for line in top.splitlines()),
         'original final job no longer confirmed TIMEOUT')
    queued = subprocess.check_output(['squeue','-u',os.environ['USER'],'-h',
                                      '-o','%j'],text=True).splitlines()
    need(case not in queued, 'final-case writer active or queued')
    source_root = root/'UQ'/case
    archive_root = root/'attempt_archive'/f'final_{job}'/'UQ'/case
    accepted = []; partial = []; missing = []
    for row in records:
        mid = row['member_id']; path = source_root/mid
        need(row['member_dir'] == str(path) and not path.is_symlink(),
             'member source path or type changed: '+mid)
        state = row['state']
        if state == 'accepted_complete':
            need(path.is_dir(), 'accepted member directory missing: '+mid)
            require_completed_member(full, int(row['sample_row']))
            accepted.append(mid)
        elif state == 'incomplete_populated':
            need(path.is_dir() and not (archive_root/mid).exists() and
                 not (archive_root/mid).is_symlink(),
                 'incomplete/archive member path changed: '+mid)
            partial.append(mid)
        elif state == 'missing':
            need(not path.exists(), 'previously missing member appeared: '+mid)
            missing.append(mid)
        else:
            raise ValueError('unexpected audited state '+state+' for '+mid)
    counts = {'accepted_complete': len(accepted), 'incomplete_populated': len(partial),
              'missing': len(missing)}
    need(counts == {k: summary['counts'][k] for k in counts} and
         sum(counts.values()) == 1024, 'audit/current population counts differ')
    record = {'phase': '06D', 'site': site, 'original_final_job': job,
              'audit_summary': str(summary_path), 'audit_summary_sha256': sha(summary_path),
              'source_root': str(source_root), 'archive_root': str(archive_root),
              'accepted_complete': accepted, 'archived_incomplete': partial,
              'missing': missing, 'counts': counts,
              'mode': 'applied' if apply else 'dry_run'}
    if apply:
        record_path = root/'manifest'/f'final_{job}_archive.json'
        journal_path = root/'manifest'/f'final_{job}_archive_moves.jsonl'
        need(not record_path.exists(), 'archive record already exists: '+str(record_path))
        need(not journal_path.exists(), 'archive journal already exists: '+str(journal_path))
        need(not archive_root.exists(), 'archive root already exists: '+str(archive_root))
        record['status'] = 'archiving'
        record['move_journal'] = str(journal_path)
        record_path.write_text(json.dumps(record, indent=2)+'\n')
        archive_root.mkdir(parents=True)
        with journal_path.open('x') as journal:
            for mid in partial:
                source = source_root/mid
                original = source.stat()
                source.rename(archive_root/mid)
                moved = (archive_root/mid).stat()
                need(not source.exists() and moved.st_ino == original.st_ino and
                     moved.st_dev == original.st_dev, 'directory move identity failed: '+mid)
                journal.write(json.dumps({'member_id': mid, 'source': str(source),
                                          'archive': str(archive_root/mid),
                                          'inode': moved.st_ino, 'device': moved.st_dev})+'\n')
                journal.flush()
        launch, retained = strict_resume_members(full, list(range(1, 1025)))
        need([f'g{n:05d}' for n in retained] == accepted and
             [f'g{n:05d}' for n in launch] == sorted(partial+missing),
             'post-archive strict resume selection differs')
        record['strict_resume_retained'] = retained
        record['strict_resume_launch'] = launch
        record['move_journal_sha256'] = sha(journal_path)
        record['status'] = 'archived'
        temp = record_path.with_suffix('.json.tmp')
        temp.write_text(json.dumps(record, indent=2)+'\n')
        temp.replace(record_path)
    return record


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--site', required=True, choices=('ABBY','JERC','OSBS','SOAP'))
    parser.add_argument('--audit-dir', required=True, type=Path)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    result = run(args.site, args.audit_dir, args.apply)
    print(json.dumps({'site': args.site, 'mode': result['mode'],
                      'counts': result['counts']}))


if __name__ == '__main__':
    main()
