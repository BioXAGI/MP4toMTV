import unittest
from pathlib import Path
import studio_shell
class StudioShellTests(unittest.TestCase):
 def test_compatible_routes_shared_navigation_and_unmodified_scripts(self):
  root=Path(__file__).parent
  for route,(filename,title,_) in studio_shell.PAGES.items():
   with self.subTest(route=route):
    source=(root/'action-transfer'/filename).read_text(encoding='utf-8');html=studio_shell.render(root,route)
    self.assertEqual(html.count('aria-current="page"'),1);self.assertIn('href="'+route+'" aria-current="page"',html)
    self.assertIn('aria-label="Video generation tools"',html);self.assertIn('href="/studio.css"',html);self.assertNotIn('<!--STUDIO_NAV-->',html)
    self.assertEqual(html.split('</main>')[1],source.split('</main>')[1])
    for url in studio_shell.PAGES:self.assertIn('class="studio-link" href="'+url+'"',html)
 def test_unknown_route_is_not_file_serving(self):
  with self.assertRaises(KeyError):studio_shell.render(Path(__file__).parent,'/../walking.py')
if __name__=='__main__':unittest.main()
