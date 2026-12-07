import tempfile
import unittest
from pathlib import Path

from scripts.submit_06d_pair import script_gate


class PairScript(unittest.TestCase):
    def test_effective_regular_request_and_no_duplicate_or_memory(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'case.submit_ensemble'
            body='''#!/bin/bash -e
#SBATCH --time=06:00:00
#SBATCH --qos=regular
#SBATCH --account=m4803
#SBATCH --nodes=2
#SBATCH --ntasks=512
./manage_ensemble.py --case TEST --n_postproc_workers 8 --resume_strict
'''
            path.write_text(body)
            self.assertEqual(len(script_gate(path,True)),64)
            with self.assertRaisesRegex(ValueError,'resume mode'):
                script_gate(path,False)
            path.write_text(body+'#SBATCH --mem=32G\n')
            with self.assertRaisesRegex(ValueError,'explicit full-node memory'):
                script_gate(path,True)


if __name__=='__main__':unittest.main()
