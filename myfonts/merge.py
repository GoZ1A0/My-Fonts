"""Explicit, transactional character expansion and identity-preserving template import."""
import copy
import hashlib
import shutil
import time
import uuid
from pathlib import Path
from fontTools.ttLib import TTFont
from .layout import characters, load_manifest
from .template import ASSETS

PRESETS = {
    'uppercase': 'ABCDEFGHIJKLMNOPQRSTUVWXYZ',
    'lowercase': 'abcdefghijklmnopqrstuvwxyz',
    'numbers': '0123456789',
    'punctuation_en': '''.,:;!?"'`-_/\\@#$%&*()[]{}''',
    'arithmetic': '+−×÷=±∓·⋅',
    'relations': '≠≈≃≅<>≤≥≪≫∝≡',
    'calculus': '∞√∛∑∏∫∬∭∮∂∇∆',
    'sets': '∈∉∋⊂⊃⊆⊇∪∩∅∀∃∄¬∧∨⊕⊗',
    'arrows': '←↑→↓↔↕↖↗↘↙⇐⇒⇔↦',
    'brackets': '()[]{}⟨⟩⌈⌉⌊⌋|‖',
    'greek': 'ΑΒΓΔΕΖΗΘΙΚΛΜΝΞΟΠΡΣΤΥΦΧΨΩαβγδεζηθικλμνξοπρστυφχψωϑϕϖ',
}

class MergeError(ValueError):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)

class MergeMixin:
    def merge_preview(self, args):
        template = None
        if args.get('id'):
            template = next((t for t in self.state['templates'] if t['id'] == args['id']), None)
            if template is None: raise MergeError('template_missing', '模板不存在。')
            manifest = load_manifest(self.file(template['manifest']))
        elif args.get('manifest'):
            manifest = load_manifest(Path(args['manifest']))
            pdf = Path(args.get('pdf', ''))
            if not pdf.is_file() or hashlib.sha256(pdf.read_bytes()).hexdigest() != manifest.get('pdf_sha256'):
                raise MergeError('pdf_mismatch', 'PDF 与 manifest 校验值不匹配。')
        else:
            manifest = None
        if manifest:
            text = ''.join(c['text'] for p in manifest['pages'] for c in p['characters'])
            for p in manifest['pages']:
                for c in p['characters']:
                    if len(c['text']) != 1 or ord(c['text']) != c['codepoint']:
                        raise MergeError('invalid_character', '模板字符编码无效。')
            existing = next((t for t in self.state['templates'] if t['id'] == manifest['template_id']), None)
            if existing and load_manifest(self.file(existing['manifest'])) != manifest:
                raise MergeError('identity_conflict', '模板身份相同但内容不同。')
        else:
            text = args.get('text', '')
        chars, _ = characters(text)
        old = set(self.target_codes())
        added = [c for c in chars if str(ord(c)) not in old]
        overlap = [c for c in chars if str(ord(c)) in old]
        reference = args.get('reference', 'NotoSansCJKsc-Regular.otf')
        if reference not in {'NotoSansCJKsc-Regular.otf', 'NotoSerifCJKsc-Regular.otf'}:
            raise MergeError('invalid_reference', '参考字体无效。')
        with TTFont(ASSETS / reference, lazy=True) as font:
            cmap = font.getBestCmap()
            uncovered = [c for c in chars if ord(c) not in cmap]
        return dict(text=''.join(chars), added=''.join(added), overlap=''.join(overlap),
                    added_count=len(added), overlap_count=len(overlap), total=len(old)+len(added),
                    approved=sum(bool((self.active(f'{ord(c)}:{i}') or {}).get('approved')) for c in overlap for i in range(1,6)),
                    missing_reference=uncovered, template_id=manifest['template_id'] if manifest else None,
                    already_imported=bool(manifest and any(t['id']==manifest['template_id'] for t in self.state['templates'])))

    def merge_apply(self, args):
        with self.lock:
            if any(j['status'] in {'running', 'queued'} for j in self.state['jobs']):
                raise MergeError('task_busy', '请等待或暂停当前任务。')
            result = self.merge_preview(args)
            before = copy.deepcopy(self.state)
            stage = destination = None
            try:
                if args.get('manifest') and not result['already_imported']:
                    stage = self.root / 'templates' / ('.import-' + uuid.uuid4().hex)
                    stage.mkdir(parents=True)
                    shutil.copyfile(args['manifest'], stage/'template.manifest.json')
                    shutil.copyfile(args['pdf'], stage/'template.pdf')
                    # Revalidate copied bytes before committing: source may change during copy.
                    copied = load_manifest(stage/'template.manifest.json')
                    if copied['template_id'] != result['template_id'] or hashlib.sha256((stage/'template.pdf').read_bytes()).hexdigest()!=copied['pdf_sha256']:
                        raise MergeError('pdf_mismatch', 'PDF 与 manifest 校验值不匹配。')
                    destination = self.root/'templates'/('import-'+uuid.uuid4().hex)
                    stage.rename(destination)
                    self.state['templates'].append(dict(id=copied['template_id'],
                        manifest=str((destination/'template.manifest.json').relative_to(self.root)),
                        pdf=str((destination/'template.pdf').relative_to(self.root)),
                        pages=len(copied['pages']), mode=copied['mode'], created=time.time(), imported=True,
                        origin={'manifest':str(Path(args['manifest']).resolve()),'pdf_sha256':copied['pdf_sha256'],
                                'template_id':copied['template_id']}))
                if result['added']:
                    self.set_scope(result['text'], 'append', 'custom')
                    self.state['template_config'] = {**self.state.get('template_config',{}), 'text':result['added'],
                                                     'preset':'custom','scope_action':'keep'}
                if result['added'] or (args.get('manifest') and not result['already_imported']):
                    self.state.setdefault('merges', []).append(dict(id=uuid.uuid4().hex, time=time.time(),
                        template_id=result['template_id'], added=result['added'], overlap=result['overlap'],
                        policy='preserve-existing-samples', source=args.get('manifest','current-project')))
                if result['added'] or (args.get('manifest') and not result['already_imported']):
                    self.version_commit('合并模板' if result['template_id'] else '扩充字符', 'merge')
                else:
                    self.save()
            except Exception:
                self.state = before
                for folder in [stage, destination]:
                    if folder and folder.exists() and folder.resolve().is_relative_to((self.root/'templates').resolve()):
                        shutil.rmtree(folder)
                raise
            return result
