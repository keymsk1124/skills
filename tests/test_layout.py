"""Checks skill layout, licenses, and English/.ja document sibling pairs."""

from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]


def skills(root=ROOT):
    return sorted(p.parent for p in root.glob('*/SKILL.md'))


def docs_and_templates(root=ROOT):
    paths = []
    for path in sorted(root.rglob('*')):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if rel.parts[0] in ('.git', 'tests') or any(part.startswith('.') for part in rel.parts):
            continue
        if path.suffix == '.md' or (len(rel.parts) >= 3 and rel.parts[1] == 'assets'):
            paths.append(path)
    return paths


def frontmatter(skill_md):
    match = re.match(r'---\n(.*?)\n---\n', skill_md.read_text(), re.S)
    return match.group(1) if match else ''


class Layout(unittest.TestCase):
    def test_every_skill_carries_the_repository_license(self):
        license_text = (ROOT / 'LICENSE').read_text()
        self.assertTrue(skills())
        for skill in skills():
            with self.subTest(skill=skill.name):
                self.assertEqual((skill / 'LICENSE.txt').read_text(), license_text)
                self.assertRegex(frontmatter(skill / 'SKILL.md'), r'(?m)^license: MIT$')

    def test_skill_name_matches_its_directory(self):
        for skill in skills():
            with self.subTest(skill=skill.name):
                self.assertRegex(frontmatter(skill / 'SKILL.md'), rf'(?m)^name: {re.escape(skill.name)}$')

    def test_skill_name_follows_the_naming_rules(self):
        # Agent Skills specification and Claude's skill rules: 1-64 characters of
        # lowercase letters, digits, and single inner hyphens, without reserved words.
        for skill in skills():
            with self.subTest(skill=skill.name):
                self.assertRegex(skill.name, r'\A[a-z0-9]+(-[a-z0-9]+)*\Z')
                self.assertLessEqual(len(skill.name), 64)
                for reserved in ('anthropic', 'claude'):
                    self.assertNotIn(reserved, skill.name)

    def test_every_doc_and_template_has_matching_ja_sibling(self):
        files = docs_and_templates()
        self.assertTrue(files)
        for path in files:
            with self.subTest(path=str(path.relative_to(ROOT))):
                if path.stem.endswith('.ja'):
                    sibling = path.with_name(path.stem[:-3] + path.suffix)
                else:
                    sibling = path.with_name(path.stem + '.ja' + path.suffix)
                self.assertTrue(sibling.is_file(), f'missing sibling: {sibling}')

    def test_japanese_skill_docs_have_no_frontmatter(self):
        ja_skills = sorted(ROOT.glob('*/SKILL.ja.md'))
        self.assertEqual([p.parent for p in ja_skills], skills())
        for skill_ja in ja_skills:
            with self.subTest(skill=skill_ja.parent.name):
                self.assertFalse(skill_ja.read_text().startswith('---'))


if __name__ == '__main__':
    unittest.main()
