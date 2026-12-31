import tempfile
import unittest
import zipfile
from pathlib import Path
from tank_workshop.watermark import combined_package_identity,package_components


class CompositionTests(unittest.TestCase):
    def package(self,path,description='TW-CYBERMARK/1'):
        with zipfile.ZipFile(path,'w') as archive:
            archive.writestr('meta.xml','<root><description>'+description+'</description></root>')
        return path

    def test_a_plus_b_and_repeated_merge(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            a=self.package(root/'A.wotmod')
            identity=combined_package_identity([a],'B')
            self.assertEqual(identity['filename'],'A+B.wotmod')
            merged=self.package(root/'000_A+B.wotmod','TW-CYBERMARK/1 | '+identity['description_token'])
            self.assertEqual(package_components(merged),['A','B'])
            next_identity=combined_package_identity([a,merged],'C')
            self.assertEqual(next_identity['filename'],'A+B+C.wotmod')
            self.assertEqual(combined_package_identity([merged],'B')['filename'],'A+B.wotmod')

    def test_filename_cleaning_and_length(self):
        identity=combined_package_identity([],'x'*250)
        self.assertLess(len(identity['filename']),180)
        self.assertEqual(combined_package_identity([],'a/b:c')['filename'],'a_b_c.wotmod')


if __name__=='__main__':
    unittest.main()
