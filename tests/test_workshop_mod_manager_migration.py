import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from tank_workshop.mod_manager_migration import recover_recipe


def info(path):
    return {'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}


class MigrationTests(unittest.TestCase):
    def test_recover_rebased_hash_verified_inputs(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);history=root/'history';build=history/'export_1'/'build'
            (build/'debug').mkdir(parents=True);(build/'work'/'data').mkdir(parents=True)
            candidate=build/'work'/'data'/'B.wotmod';candidate.write_bytes(b'B')
            original=root/'A.wotmod';original.write_bytes(b'A')
            final=root/'A+B.wotmod';final.write_bytes(b'AB')
            candidate_info=info(candidate);candidate_info['path']=str(build/'data'/'B.wotmod')
            report={'wotmod':info(final),'new_component_name':'B',
                    'compatibility':{'candidate':candidate_info,'absorbed_packages':[info(original)]}}
            (build/'debug'/'tap_manifest.json').write_text(json.dumps(report),encoding='utf-8')
            with patch('tank_workshop.mod_manager.record_composition',return_value={'manageable':True}) as record:
                result=recover_recipe(final,history_root=history)
                self.assertTrue(result['manageable'])
                record.assert_called_once_with(final.resolve(),candidate.resolve(),[original.resolve()],'B')
                candidate.write_bytes(b'changed')
                self.assertIsNone(recover_recipe(final,history_root=history))
                self.assertEqual(record.call_count,1)


if __name__=='__main__':unittest.main()
