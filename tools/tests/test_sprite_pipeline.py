"""Real-asset codec and full-build sprite regression tests (requires Pillow)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import toolpath  # noqa: E402,F401  -- rebuilds the flat tools/ namespace

import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import sprite_pipeline as p
import build_iso as build
from text_width_checks import report_pixel_overflows
from PIL import Image


class SpriteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory(prefix='rr_sprite_tests_')
        cls.root=Path(cls.temp.name)
        cls.fixture=cls.root/'fixture'
        cls.sources,cls.extents=p.read_sources(build.BASE_ISO)
        cls.export=p.extract(build.BASE_ISO,cls.fixture)
        cls.manifest=p.load_manifest(cls.fixture)

    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()

    def setUp(self):
        self.case=tempfile.TemporaryDirectory(dir=self.root)
        self.root_case=Path(self.case.name)
        self.directory=self.root_case/'sprites'
        shutil.copytree(self.fixture,self.directory)
        self.addCleanup(self.case.cleanup)

    def edit(self,name='statusw',index=7):
        entry=next(e for e in self.manifest['assets'] if e['archive']==name and e['section']==index)
        _,_,template=next(s for s in p.sections(self.sources[name]) if s[0]==index)
        path=self.directory/entry['png']
        image=p.mig.to_image(template)
        if p.mig.parse_layout(template)['bpp'] == 32:
            color=image.getpixel((0,0));color=(color[0]^1,*color[1:])
        else:
            color=next(c for c in p.mig.decode(template)['palette'] if c!=image.getpixel((0,0)))
        image.putpixel((0,0),color);image.save(path)
        return entry

    def test_all_54_assets_roundtrip_exactly(self):
        self.assertEqual(self.export['by_archive'],dict(datatit=9,datapack=17,statusw=22,eve_files=6))
        formats=set()
        for name,data in self.sources.items():
            for index,_,template in p.sections(data):
                if p.archive.section_ext(template)!='.mig':continue
                formats.add(p.mig.parse_layout(template)['palette_format'])
                with self.subTest(archive=name,section=index):
                    self.assertEqual(p.mig.replace_from_png(template,p.mig.to_image(template)),template)
        self.assertEqual(formats,{'rgba8888','rgba5551',None})

    def test_single_pixel_edits_preserve_palette_padding_and_other_pixels(self):
        for name,data in self.sources.items():
            for index,_,template in p.sections(data):
                if p.archive.section_ext(template)!='.mig':continue
                with self.subTest(archive=name,section=index):
                    image=p.mig.to_image(template);tex=p.mig.decode(template);layout=tex['layout']
                    # Exercise last visible pixel, including narrow strides and
                    # non-multiple-of-eight heights. Hidden padding must survive.
                    x,y=image.width-1,image.height-1
                    if layout['bpp'] == 32:
                        color=(17,93,201,71)
                    else:
                        color=next(c for c in tex['palette'] if c!=image.getpixel((x,y)))
                    image.putpixel((x,y),color)
                    output=p.mig.replace_from_png(template,image)
                    self.assertEqual(p.mig.to_image(output).tobytes(),image.tobytes())
                    changed=[i for i,(a,b) in enumerate(zip(template,output)) if a!=b]
                    byte_x=x*(layout['bpp']//8)
                    address=layout['mig_start']+layout['pixel_offset']+((y//8)*(layout['byte_stride']//16)+byte_x//16)*128+(y%8)*16+byte_x%16
                    self.assertTrue(changed)
                    self.assertTrue(set(changed)<=set(range(address,address+layout['bpp']//8)))

    def test_direct_rgba_complete_extent_and_seam_pixels(self):
        _, off, template=next(s for s in p.sections(self.sources['statusw']) if s[0]==2)
        self.assertEqual(off,0x248E0)
        self.assertEqual(len(template),0x1880)
        layout=p.mig.parse_layout(template)
        self.assertEqual(layout['pixel_offset'],0x80)
        self.assertEqual(layout['byte_stride'],384)
        image=p.mig.to_image(template)
        self.assertEqual(image.getpixel((0,0)),(132,173,247,255))
        # Native final four bytes must not be lost at the old archive boundary.
        self.assertEqual(bytes(image.getpixel((95,15))),template[-4:])
        # Edits on both sides of byte-block, row-block and icon boundaries,
        # with novel colors/alpha, must survive direct RGBA without quantizing.
        points=[(0,0),(3,0),(4,0),(15,7),(16,8),(47,7),(48,8),(95,15)]
        for n,xy in enumerate(points):image.putpixel(xy,(n+1,117,233,73))
        output=p.mig.replace_from_png(template,image)
        self.assertEqual(p.mig.to_image(output).tobytes(),image.tobytes())
        self.assertEqual(output[:0x80],template[:0x80])
        with self.assertRaisesRegex(ValueError,'exceeds section'):
            p.mig.to_image(template[:-12])

    def legacy_direct_export(self):
        manifest=p.load_manifest(self.directory)
        entry=next(e for e in manifest['assets'] if e['png']=='statusw/section_0002.png')
        # Model an old exporter baseline and its twelve-byte-early slice.
        oldoff=entry['source_offset']-12
        blob=self.sources['statusw'][oldoff:oldoff+entry['source_size']]
        image=Image.new('RGBA',(96,16),(30,40,50,255));path=self.directory/entry['png'];image.save(path)
        entry.update(source_offset=oldoff,source_section_sha256=p.sha(blob),
                     baseline_rgba_sha256=p.sha(image.tobytes()),baseline_png_sha256=p.sha(path.read_bytes()))
        (self.directory/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
        return path

    def test_direct_repair_preserves_other_edits_and_is_idempotent(self):
        self.legacy_direct_export();self.edit('statusw',19)
        before={str(f.relative_to(self.directory)):f.read_bytes() for f in self.directory.rglob('*.png')}
        oldmanifest=p.load_manifest(self.directory)
        backup=self.root_case/'backup'
        report=p.repair_direct_exports(build.BASE_ISO,self.directory,backup)
        self.assertEqual(report['repaired'],['statusw/section_0002.png'])
        for name,data in before.items():
            if name!='statusw/section_0002.png':self.assertEqual((self.directory/name).read_bytes(),data)
        newmanifest=p.load_manifest(self.directory)
        for old,new in zip(oldmanifest['assets'],newmanifest['assets']):
            if old['png']!='statusw/section_0002.png':self.assertEqual(old,new)
        self.assertEqual((backup/'statusw/section_0002.png').read_bytes(),before['statusw/section_0002.png'])
        self.assertEqual(p.repair_direct_exports(build.BASE_ISO,self.directory,backup)['status'],'already-correct')
        _,report=p.apply(self.sources,self.directory)
        self.assertEqual([e['section'] for e in report['changed_assets']],[19])
        path=self.directory/'statusw/section_0002.png'
        with Image.open(path) as im:
            im.putpixel((95,15),(123,45,67,89));im.save(path)
        output,report=p.apply(self.sources,self.directory)
        actual=next(blob for i,_,blob in p.sections(output['statusw']) if i==2)
        self.assertEqual(p.mig.to_image(actual).getpixel((95,15)),(123,45,67,89))
        self.assertEqual(next(e for e in report['changed_assets'] if e['section']==2)['palette_mapped_pixels'],0)

    def test_direct_repair_rejects_modified_target_before_any_writes(self):
        path=self.legacy_direct_export()
        with Image.open(path) as im:im.putpixel((0,0),(1,2,3,4));im.save(path)
        before={f:f.read_bytes() for f in self.directory.rglob('*') if f.is_file()}
        with self.assertRaisesRegex(ValueError,'edited direct RGBA PNG was preserved'):
            p.repair_direct_exports(build.BASE_ISO,self.directory,self.root_case/'backup')
        self.assertEqual(before,{f:f.read_bytes() for f in before})

    def test_new_colors_map_only_edited_pixels_and_size_changes_fail(self):
        template=next(s[2] for s in p.sections(self.sources['statusw']) if s[0]==7)
        image=p.mig.to_image(template);before=list(image.getdata())
        image.putpixel((0,0),(117,29,233,73))
        output=p.mig.replace_from_png(template,image);after=list(p.mig.to_image(output).getdata())
        self.assertEqual(before[1:],after[1:])
        self.assertEqual(output,p.mig.replace_from_png(template,image))
        with self.assertRaisesRegex(ValueError,'dimensions'):
            p.mig.replace_from_png(template,Image.new('RGBA',(2,2)))

    def test_no_edits_do_not_revert_fresh_text_or_font_patches(self):
        sources=dict(self.sources)
        # Fresh changes in the text archive and a font sheet are preserved
        # because unchanged baseline PNGs are not reinserted.
        for name,index in [('eve_files',0),('datapack',9)]:
            _,offset,template=next(s for s in p.sections(sources[name]) if s[0]==index)
            data=bytearray(sources[name]);data[offset+12]^=1;sources[name]=bytes(data)
        output,report=p.apply(sources,self.directory)
        self.assertEqual(output,sources)
        self.assertEqual(report['unchanged_assets'],54)
        self.assertEqual(report['changed_assets'],[])

    def test_resaved_png_is_noop_and_reextract_preserves_edits(self):
        path=self.directory/'statusw/section_0007.png'
        with Image.open(path) as img:img.save(path,compress_level=0)
        self.assertNotEqual(p.sha(path.read_bytes()),next(e['baseline_png_sha256'] for e in self.manifest['assets'] if e['png']=='statusw/section_0007.png'))
        self.assertEqual(p.apply(self.sources,self.directory)[0],self.sources)
        self.edit();edited=path.read_bytes()
        report=p.extract(build.BASE_ISO,self.directory)
        self.assertEqual(report['status'],'already-extracted-edits-preserved')
        self.assertEqual(path.read_bytes(),edited)

    def test_readme_only_checkout_can_build_then_extract(self):
        directory=self.root_case/'checkout'
        directory.mkdir();guide=directory/'README.md';guide.write_text('Tracked editing guide.\n')
        output,report=p.apply(self.sources,directory)
        self.assertEqual(output,self.sources)
        self.assertEqual(report['status'],'sprites-not-extracted')
        exported=p.extract(build.BASE_ISO,directory)
        self.assertEqual(exported['assets'],54)
        self.assertEqual(guide.read_text(),'Tracked editing guide.\n')
        self.assertEqual(p.apply(self.sources,directory)[0],self.sources)

    def test_stale_edited_source_and_missing_unknown_pngs_fail(self):
        entry=self.edit();sources=dict(self.sources)
        data=bytearray(sources['statusw']);data[entry['source_offset']+12]^=1;sources['statusw']=bytes(data)
        with self.assertRaisesRegex(ValueError,'stale source'):p.apply(sources,self.directory)
        (self.directory/entry['png']).unlink()
        with self.assertRaisesRegex(ValueError,'inventory'):p.apply(self.sources,self.directory)
        (self.directory/'unknown.png').write_bytes(b'not a png')
        with self.assertRaisesRegex(ValueError,'inventory'):p.apply(self.sources,self.directory)

    def test_changed_sprite_overlay_preserves_archive_layout(self):
        entry=self.edit()
        output,report=p.apply(self.sources,self.directory)
        self.assertEqual(output['datapack'],self.sources['datapack'])
        self.assertEqual(output['eve_files'],self.sources['eve_files'])
        self.assertEqual(len(report['changed_assets']),1)
        self.assertEqual(report['changed_assets'][0]['changed_bytes'],1)
        self.assertEqual(len(output['statusw']),len(self.sources['statusw']))
        end=entry['source_offset']+entry['source_size']
        self.assertEqual(output['statusw'][:entry['source_offset']],self.sources['statusw'][:entry['source_offset']])
        self.assertEqual(output['statusw'][end:],self.sources['statusw'][end:])

    def test_legacy_manifest_upgrade_preserves_existing_artwork(self):
        self.edit('statusw',7)
        manifest=p.load_manifest(self.directory)
        manifest['assets']=[e for e in manifest['assets'] if e['archive']!='datatit']
        del manifest['archives']['datatit']
        shutil.rmtree(self.directory/'datatit')
        shutil.rmtree(self.directory/'launcher')
        (self.directory/'manifest.json').write_text(json.dumps(manifest))
        before={f:f.read_bytes() for f in self.directory.rglob('*.png')}
        self.assertEqual(p.apply(self.sources,self.directory)[1]['changed_assets'][0]['section'],7)
        report=p.extract(build.BASE_ISO,self.directory)
        self.assertEqual(report['status'],'extended')
        self.assertEqual(report['assets'],54)
        for f,data in before.items():self.assertEqual(f.read_bytes(),data)
        self.assertEqual(p.load_manifest(self.directory)['assets'][:45],manifest['assets'])
        self.assertEqual(p.launcher_images.apply(build.BASE_ISO,self.directory/'launcher')[0],[])

    def test_full_build_applies_all_four_archives_and_launcher_after_text(self):
        for name,index in [('datapack',2),('statusw',2),('statusw',7),('eve_files',24),('datatit',2),('datatit',5)]:self.edit(name,index)
        for name in p.launcher_images.FILES:
            path=self.directory/'launcher'/name
            with Image.open(path) as im:
                Image.new('RGBA', im.size, (51,102,153,255)).save(path)
        baseline=self.root_case/'baseline.iso';edited=self.root_case/'edited.iso'
        with contextlib.redirect_stdout(io.StringIO()),report_pixel_overflows():
            a=build.build(baseline,self.root_case/'baseline.json',self.root_case/'basework',self.fixture)
            b=build.build(edited,self.root_case/'edited.json',self.root_case/'editwork',self.directory)
        self.assertEqual(a['sprites']['changed_assets'],[])
        self.assertEqual(len(b['sprites']['changed_assets']),6)
        self.assertTrue(b['outside_extent_regions_byte_identical'])
        changed=[]
        with baseline.open('rb') as left,edited.open('rb') as right:
            offset=0
            while block:=left.read(1024*1024):
                other=right.read(len(block))
                changed.extend(offset+i for i,(x,y) in enumerate(zip(block,other)) if x!=y)
                offset+=len(block)
        expected=[]
        for e in b['sprites']['changed_assets']:
            template=next(s[2] for s in p.sections(self.sources[e['archive']]) if s[0]==e['section'])
            layout=p.mig.parse_layout(template)
            expected.append(self.extents[e['archive']]['offset']+e['offset']+layout['mig_start']+layout['pixel_offset'])
        self.assertEqual(len(b['launcher_images']['changed_assets']),2)
        for offset, data in p.launcher_images.apply(build.BASE_ISO,self.directory/'launcher')[0]:
            source=build.read_extent(build.BASE_ISO,offset,len(data))
            expected.extend(offset+i for i,(a,b) in enumerate(zip(source,data)) if a!=b)
        self.assertEqual(changed,sorted(expected))
        self.assertEqual(b['extents']['eboot']['sha256'],a['extents']['eboot']['sha256'])
        with self.assertRaises(FileExistsError):build.build(edited,self.root_case/'repeat.json',self.root_case/'editwork',self.directory)


if __name__=='__main__':unittest.main(verbosity=2)
