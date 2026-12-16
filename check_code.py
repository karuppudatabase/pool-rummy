import py_compile
import glob
from html.parser import HTMLParser

class TagValidator(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack = []
        self.errors = []
        self.void_tags = {'meta', 'link', 'br', 'hr', 'img', 'input'}

    def handle_starttag(self, tag, attrs):
        if tag not in self.void_tags:
            self.stack.append((tag, self.getpos()[0]))

    def handle_endtag(self, tag):
        if tag in self.void_tags:
            return
        if not self.stack:
            self.errors.append(f"Line {self.getpos()[0]}: Unexpected </{tag}>")
        elif self.stack[-1][0] != tag:
            open_tag, open_line = self.stack.pop()
            self.errors.append(f"Line {self.getpos()[0]}: Expected </{open_tag}> (opened line {open_line}), found </{tag}>")
        else:
            self.stack.pop()

def run_checks():
    report = []

    for py_file in glob.glob('*.py'):
        try:
            py_compile.compile(py_file, doraise=True)
            report.append(f"[OK] {py_file}")
        except py_compile.PyCompileError as e:
            report.append(f"[ERROR] {py_file}: {e.msg}")

    for html_file in glob.glob('*.html'):
        with open(html_file, 'r', encoding='utf-8') as f:
            content = f.read()
        parser = TagValidator()
        parser.feed(content)
        for tag, line_no in parser.stack:
            parser.errors.append(f"Line {line_no}: Unclosed <{tag}>")
        report.append(f"[ERROR] {html_file}: {parser.errors}" if parser.errors else f"[OK] {html_file}")

    for js_file in glob.glob('*.js'):
        with open(js_file, 'r', encoding='utf-8') as f:
            js_code = f.read()
        if '```' in js_code:
            report.append(f"[ERROR] {js_file}: Contains stray backticks (```)")
        elif js_code.count('{') != js_code.count('}'):
            report.append(f"[ERROR] {js_file}: Mismatched braces {{ vs }}")
        else:
            report.append(f"[OK] {js_file}")

    return "\n".join(report)

if __name__ == '__main__':
    print(run_checks())
