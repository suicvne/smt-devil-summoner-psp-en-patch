"""Real ISO launcher extraction, exact PNG encoding and input protection."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import io
import json
import random
import shutil
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from PIL import Image
import launcher_images as p
from build_iso import BASE_ISO


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='rr_launcher_test_')
        self.addCleanup(self.temp.cleanup)
        self.directory=Path(self.temp.name)/'launcher'
        p.extract(BASE_ISO,self.directory)

    def test_noop_and_reextract_preserve_pngs(self):
        before={f:f.read_bytes() for f in self.directory.iterdir()}
        self.assertEqual(p.apply(BASE_ISO,self.directory)[0],[])
        p.extract(BASE_ISO,self.directory)
        self.assertEqual(before,{f:f.read_bytes() for f in before})
        path=self.directory/'PIC1.PNG'
        with Image.open(path) as im:im.save(path,compress_level=0)
        self.assertEqual(p.apply(BASE_ISO,self.directory)[0],[])

    def test_exact_colors_alpha_and_fixed_extents(self):
        for name in p.FILES:
            path=self.directory/name
            with Image.open(path) as source:
                im=Image.new('RGBA',source.size,(23,45,67,255))
            im.putpixel((0,0),(111,33,55,127));im.save(path)
        writes,report=p.apply(BASE_ISO,self.directory)
        self.assertEqual(len(writes),2)
        for (offset,raw),entry in zip(writes,report['changed_assets']):
            self.assertEqual(len(raw),entry['size'])
            with Image.open(io.BytesIO(raw)) as actual, Image.open(self.directory/Path(entry['png']).name) as expected:
                actual.verify()
            with Image.open(io.BytesIO(raw)) as actual, Image.open(self.directory/Path(entry['png']).name) as expected:
                self.assertEqual(actual.convert('RGBA').tobytes(),expected.convert('RGBA').tobytes())

    def test_bad_size_stale_source_and_missing_file_rejected(self):
        path=self.directory/'ICON0.PNG'
        original=path.read_bytes()
        Image.new('RGBA',(2,2)).save(path)
        with self.assertRaisesRegex(ValueError,'dimensions'):p.apply(BASE_ISO,self.directory)
        with Image.open(io.BytesIO(original)) as im:Image.new('RGBA',im.size).save(path)
        manifest=p.load_manifest(self.directory)
        manifest['assets']['ICON0.PNG']['source_sha256']='stale'
        (self.directory/'manifest.json').write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError,'stale source'):p.apply(BASE_ISO,self.directory)
        path.unlink()
        with self.assertRaisesRegex(ValueError,'inventory'):p.apply(BASE_ISO,self.directory)

    def test_oversized_launchers_relocate_losslessly_without_moving_game_files(self):
        rng=random.Random(31)
        for name in p.FILES:
            path=self.directory/name
            with Image.open(path) as im:width,height=im.size
            Image.frombytes('RGBA',(width,height),rng.randbytes(width*height*4)).save(path)
        writes,report=p.apply(BASE_ISO,self.directory)
        self.assertEqual(len(report['relocated_assets']),2)
        self.assertFalse(report['file_sizes_preserved'])
        candidate=Path(self.temp.name)/'larger-launcher.iso'
        shutil.copyfile(BASE_ISO,candidate)
        with candidate.open('r+b') as stream:
            for offset,raw in writes:
                stream.seek(offset);stream.write(raw)
        self.assertEqual(candidate.stat().st_size,BASE_ISO.stat().st_size)
        before=p.iso9660.index_iso(BASE_ISO);after=p.iso9660.index_iso(candidate)
        self.assertEqual(set(before),set(after))
        moved={entry['iso_path'] for entry in report['relocated_assets']}
        for name in before:
            if name not in moved:self.assertEqual(before[name],after[name],name)
        actual,extents=p.read_sources(candidate)
        for entry in report['relocated_assets']:
            name=Path(entry['iso_path']).name
            self.assertEqual(extents[name]['offset'],entry['offset'])
            self.assertEqual(extents[name]['size'],entry['size'])
            with Image.open(io.BytesIO(actual[name])) as im,Image.open(self.directory/name) as expected:
                self.assertEqual(im.convert('RGBA').tobytes(),expected.convert('RGBA').tobytes())
            with candidate.open('rb') as stream:
                stream.seek(entry['directory_record_offset']+2);fields=stream.read(16)
            self.assertEqual(struct.unpack('<I',fields[:4])[0],struct.unpack('>I',fields[4:8])[0])
            self.assertEqual(struct.unpack('<I',fields[8:12])[0],struct.unpack('>I',fields[12:])[0])
        # All bytes outside the two new PNGs and their file records are unchanged.
        spans=sorted((offset,offset+len(raw)) for offset,raw in writes)
        self.assertTrue(all(a[1]<=b[0] for a,b in zip(spans,spans[1:])))
        cursor=0
        with BASE_ISO.open('rb') as a,candidate.open('rb') as b:
            for lo,hi in spans+[(BASE_ISO.stat().st_size,BASE_ISO.stat().st_size)]:
                a.seek(cursor);b.seek(cursor)
                left=lo-cursor
                while left:
                    count=min(left,1048576)
                    self.assertEqual(a.read(count),b.read(count));left-=count
                cursor=hi

    def test_oversized_art_is_rejected_without_quantizing(self):
        rng=random.Random(17)
        im=Image.frombytes('RGBA',(144,80),rng.randbytes(144*80*4))
        with self.assertRaisesRegex(ValueError,'storage budget'):p.encode_fixed_png(im,10522)


if __name__=='__main__':unittest.main()
