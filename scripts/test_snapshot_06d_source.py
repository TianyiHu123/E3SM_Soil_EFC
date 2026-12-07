"""Bounded regression for 06D protected-source before/after comparison."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import snapshot_06d_source as audit


class SourceFingerprintTests(unittest.TestCase):
    def setUp(self):
        self.current={'site':'ABBY',
                      'members':[{'member_id':'g00001','files':[{'path':'source/rpointer.lnd',
                                 'size':10,'mtime_ns':3,'inode':4,'sha256':'a'}]}],
                      'authority':{'manifest.csv':'b'},
                      'pinned_revisions':{'E3SM_Hu':'c','upstream':'d'},
                      'protected_roots':{'scratch':{'inode':1,'mtime_ns':2}}}
        self.before={'matches_before':False,**self.current}

    def test_bookkeeping_fields_do_not_change_protected_fingerprint(self):
        changes=audit.fingerprint_changes(self.current,self.before)
        self.assertEqual(changes['member_change_count'],0)
        self.assertFalse(changes['member_list_changed'])
        self.assertEqual(changes['authority_change_count'],0)
        self.assertFalse(changes['site_changed'] or changes['pinned_revisions_changed'])

    def test_source_and_authority_changes_still_fail_closed(self):
        changed=json.loads(json.dumps(self.current))
        changed['members'][0]['files'][0]['size']=11
        changed['authority']['manifest.csv']='different'
        changes=audit.fingerprint_changes(changed,self.before)
        self.assertEqual(changes['member_ids'],['g00001'])
        self.assertEqual(changes['authority_paths'],['manifest.csv'])
        self.assertTrue(changes['member_list_changed'])

    def test_reordered_or_duplicated_members_fail_closed(self):
        changed=json.loads(json.dumps(self.current))
        changed['members'].append(changed['members'][0])
        changes=audit.fingerprint_changes(changed,self.before)
        self.assertTrue(changes['member_list_changed'])

    def test_mismatch_writes_actionable_failure_evidence(self):
        changed=json.loads(json.dumps(self.current))
        changed['authority']['manifest.csv']='different'
        with tempfile.TemporaryDirectory(prefix='06d-source-audit-') as base:
            before=Path(base)/'before.json';before.write_text(json.dumps(self.before))
            output=Path(base)/'after.json'
            argv=['snapshot_06d_source.py','--site','ABBY','--output',str(output),
                  '--compare',str(before)]
            with patch.object(audit,'snapshot',return_value=changed),patch.object(sys,'argv',argv):
                with self.assertRaisesRegex(ValueError,'fingerprint changed'):
                    audit.main()
            failure=json.loads(output.with_suffix('.json.failure.json').read_text())
            self.assertEqual(failure['changes']['authority_paths'],['manifest.csv'])
            self.assertFalse(output.exists())


if __name__=='__main__':unittest.main()
