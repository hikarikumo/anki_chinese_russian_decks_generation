import json
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile
import core

class PipelineTest(unittest.TestCase):
    def args(self, root, kind='chunks'):
        return SimpleNamespace(input=core.BASE/'examples'/f'{kind}.jsonl',output=root/'out',cache=root/'cache',audio='none',legacy_assets=None)

    def inspect(self,path):
        with zipfile.ZipFile(path) as z:
            self.assertIsNone(z.testzip())
            with tempfile.TemporaryDirectory() as tmp:
                db=Path(tmp)/'c.db'; db.write_bytes(z.read('collection.anki2'))
                with sqlite3.connect(db) as c:
                    return c.execute('select guid,flds from notes').fetchall(),json.loads(c.execute('select models from col').fetchone()[0])

    def test_packages_stable_and_no_leak(self):
        with tempfile.TemporaryDirectory() as tmp:
            args=self.args(Path(tmp)); original=args.input.read_bytes()
            first=core.build(args,'chunks'); second=core.build(args,'chunks')
            for direction in ('zh_ru','ru_zh'):
                rows,models=self.inspect(first/f'chunks_{direction}.apkg')
                newer,_=self.inspect(second/f'chunks_{direction}.apkg')
                self.assertEqual(len(rows),2)
                self.assertEqual(sorted(x[0] for x in rows),sorted(x[0] for x in newer))
                model=next(iter(models.values()))
                self.assertEqual(len(model['tmpls']),1)
                q=model['tmpls'][0]['qfmt']
                self.assertNotIn('Audio',q)
                self.assertNotIn('Pinyin',q)
                if direction=='ru_zh': self.assertNotIn('{{Target}}',q)
            self.assertFalse(core.HANZI.search((first/'speaking.md').read_text()))
            self.assertEqual(original,args.input.read_bytes())

    def test_question_side_hides_reading(self):
        for kind in ('chunks','hanzi'):
            q=core.make_model(kind,'zh_ru').templates[0]['qfmt']
            for field in ('Target','SourceZH'):
                if '{{'+field+'}}' in q:
                    self.assertRegex(q,r'class="[^"]*question[^"]*">\{\{'+field)
        self.assertIn('.question rt{display:none}',core.CSS)

    def test_listening_deck(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); args=self.args(root); args.audio='tts'
            sound=root/'zh_fake.mp3'; sound.write_bytes(b'fake')
            with patch('core.audio_for',return_value=sound):
                path=core.build(args,'chunks')
            self.assertEqual(len(list(path.glob('*.apkg'))),3)
            rows,models=self.inspect(path/'chunks_audio_ru.apkg')
            self.assertEqual(len(rows),2)
            template=next(iter(models.values()))['tmpls'][0]
            self.assertIn('{{TargetAudio}}',template['qfmt'])
            for field in ('Target','Pinyin','Meaning','Cue'):
                self.assertNotIn('{{'+field+'}}',template['qfmt'])
            self.assertIn('[sound:zh_fake.mp3]',rows[0][1])

    def test_max_chunks(self):
        import argparse
        text='我有猫。你呢？\n除了我，\n他也有。\nHello!\n下次见'
        self.assertEqual(core.count_sentences(text),4)
        for given,expected in ((None,core.MAX_CHUNKS),(3,3),('max',4)):
            self.assertEqual(core.chunk_limit(SimpleNamespace(max_chunks=given),text),expected)
        self.assertEqual(core.parse_max_chunks('15'),15)
        for bad in ('0','-1','abc','1.5',''):
            with self.assertRaises(argparse.ArgumentTypeError):core.parse_max_chunks(bad)

    def test_bad_entries_do_not_lose_batch(self):
        good,other=(json.loads(e.model_dump_json()) for e in core.read_entries(core.BASE/'examples/chunks.jsonl','chunks'))
        def batch(*entries): return json.dumps({'entries':entries},ensure_ascii=False)
        self.assertEqual(len(core.sort_entries(batch({**good,'target':good['target']+'。'}),'chunks')[0]),1)
        broken=[{**other,'target':'没有这个'},{**other,'id':'a','speaking_ru':'Скажите 猫'},{**other,'id':'b','pinyin':'hǎo'},{'id':'c'}]
        entries,bad=core.sort_entries(batch(good,*broken),'chunks')
        self.assertEqual([e.id for e in entries],[good['id']])
        self.assertEqual(len(bad),4)

    def test_ids_are_stable(self):
        ids={k:core.make_model(*k).model_id for k in core.ID_OFFSETS}
        self.assertEqual(ids[('chunks','zh_ru')],1948312600)
        self.assertEqual(ids[('hanzi','ru_zh')],1948312603)
        self.assertEqual(len(set(ids.values())),len(ids))

    def test_hanzi(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=core.build(self.args(Path(tmp),'hanzi'),'hanzi')
            self.assertEqual(len(self.inspect(path/'hanzi_ru_zh.apkg')[0]),1)

    def test_failure_not_published(self):
        with tempfile.TemporaryDirectory() as tmp:
            args=self.args(Path(tmp)); args.audio='tts'
            with patch('core.audio_for',side_effect=RuntimeError('network down')):
                with self.assertRaises(RuntimeError):core.build(args,'chunks')
            self.assertEqual(list(args.output.iterdir()),[])

    def test_no_manual_review(self):
        entry=core.read_entries(core.BASE/'examples/chunks.jsonl','chunks')[0]
        with tempfile.TemporaryDirectory() as tmp:
            args=self.args(Path(tmp))
            args.input=Path(tmp)/'input.jsonl'
            core.dump_entries([entry.model_copy(update={'reviewed':False})],args.input)
            path=core.build(args,'chunks')
            rows,_=self.inspect(path/'chunks_ru_zh.apkg')
            fields=dict(zip(core.FIELDS,rows[0][1].split('\x1f')))
            self.assertIn('<rt>wǒ</rt>',fields['Target'])
            self.assertIn('class="tone3"',fields['Target'])
            self.assertIn('<ruby',fields['Pattern'])
            self.assertNotIn('<ruby',fields['Cue'])

    def test_tones_and_context(self):
        from pronunciation import align, tone, ruby, entry_overrides
        self.assertEqual([tone(s) for s in ['mā','má','mǎ','mà','ma']],[1,2,3,4,5])
        self.assertEqual(align('中国兴趣','Zhōngguó xìngqù'),['zhōng','guó','xìng','qù'])
        self.assertEqual(align('银行','yín háng'),['yín','háng'])
        self.assertEqual(align('刚坐下，就','gāng zuò xia , jiù'),['gāng','zuò','xia','jiù'])
        entry=core.read_entries(core.BASE/'examples/chunks.jsonl','chunks')[1]
        rendered=ruby(entry.source_zh,entry_overrides(entry))
        self.assertEqual(rendered.count('<ruby'),len(core.HANZI.findall(entry.source_zh)))
        self.assertIn('<rt>xìng</rt>',rendered)
        self.assertIn('&lt;script&gt;',ruby('<script>水'))
        with self.assertRaises(ValueError):align('喝','hǎo')

    def test_plain_text_build_and_generate(self):
        # Exercise CLI routing with an ordinary story; only the external analysis is mocked.
        entries=core.read_entries(core.BASE/'examples/chunks.jsonl','chunks')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            source=root/'chinese_text.txt'
            original='一个男人去洗手间。第一间有人，他就去了第二间。'
            source.write_text(original,encoding='utf-8')
            def fake_prepare(args,kind):
                self.assertEqual(args.input.read_text(encoding='utf-8'),original)
                core.dump_entries(entries,args.output)
            for command in ('build','generate'):
                output=root/command
                argv=['builder',command,'--input',str(source),'--output',str(output),'--audio','none']
                with patch('sys.argv',argv),patch('core.prepare',side_effect=fake_prepare) as analysis:
                    core.main('chunks')
                analysis.assert_called_once()
                self.assertEqual(len(list(output.rglob('*.apkg'))),2)
            self.assertEqual(source.read_text(encoding='utf-8'),original)

    def test_build_default_input(self):
        from contextlib import ExitStack
        with ExitStack() as stack:
            stack.enter_context(patch('sys.argv',['builder','build']))
            prepare=stack.enter_context(patch('core.prepare'))
            stack.enter_context(patch('core.build'))
            core.main('chunks')
            self.assertEqual(prepare.call_args.args[0].input,core.BASE.parent/'chinese_text.txt')

    def test_gemini_json_schema_and_default_model(self):
        from google import genai
        entries=core.read_entries(core.BASE/'examples/chunks.jsonl','chunks')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            source=root/'text.txt'; source.write_text('我想喝点水。',encoding='utf-8')
            for index,model in enumerate((None,'latest','custom-model')):
                args=SimpleNamespace(input=source,output=root/f'{index}.jsonl',model=model,cache=root/f'cache{index}',hanzi_db=root/'missing')
                with patch.dict('os.environ',{'GOOGLE_API_KEY':'test','GEMINI_MODEL':''}),patch.object(genai,'Client') as client:
                    generate=client.return_value.__enter__.return_value.models.generate_content
                    generate.return_value.text=core.Batch(entries=entries).model_dump_json()
                    core.prepare(args,'chunks')
                    config=generate.call_args.kwargs['config']
                    self.assertIsNone(config.response_schema)
                    self.assertFalse(config.response_json_schema['$defs']['Entry']['additionalProperties'])
                    self.assertEqual(generate.call_args.kwargs['model'],model if model=='custom-model' else core.DEFAULT_MODEL)

    def test_bad_input(self):
        entry=core.read_entries(core.BASE/'examples/hanzi.jsonl','hanzi')[0]
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'x.jsonl'
            for entries in ([entry,entry],
                            [entry.model_copy(update={'target':'喝茶'})]):
                core.dump_entries(entries,p)
                with self.assertRaises(ValueError):core.read_entries(p,'hanzi')

if __name__=='__main__': unittest.main()
