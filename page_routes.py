import os
import py_compile
from html.parser import HTMLParser
from flask import Blueprint, send_file, render_template, request, jsonify, current_app
from game_engine import BASE_DIR, server_logs, logger, find_file

page_bp = Blueprint('page_bp', __name__)


@page_bp.route('/')
def index():
    html_path = find_file('index.html')
    if html_path:
        return send_file(html_path)
    return jsonify({'error': 'index.html not found'}), 404


@page_bp.route('/route')
@page_bp.route('/route.html')
@page_bp.route('/routes')
@page_bp.route('/routes.html')
def routes_page():
    page_path = find_file('routes.html') or find_file('route.html')
    if page_path:
        return send_file(page_path)
    return jsonify({'error': 'routes.html not found'}), 404


@page_bp.route('/game.js')
@page_bp.route('/static/game.js')
def serve_game_js():
    js_path = find_file('game.js')
    if js_path:
        return send_file(js_path, mimetype='application/javascript')
    return jsonify({'error': 'game.js not found'}), 404


@page_bp.route('/logs')
@page_bp.route('/api/logs')
@page_bp.route('/check_logs')
def view_logs():
    logs_text = "\n".join(server_logs) if server_logs else "No logs recorded yet."
    return f"""<!DOCTYPE html>
<html>
<head><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>Logs</title></head>
<body style="background:#0b0f19;color:#38bdf8;font-family:monospace;padding:14px;">
  <button onclick="location.reload()">Refresh</button>
  <button onclick="location.href='/'">Back to Game</button>
  <button onclick="location.href='/routes'">Routes</button>
  <pre style="margin-top:12px;white-space:pre-wrap;">{logs_text}</pre>
</body></html>"""


@page_bp.route('/api/client-log', methods=['POST'])
def api_client_log():
    data = request.json or {}
    logger.warning(f"[CLIENT] {data.get('msg', '')}")
    return jsonify({'ok': True})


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
            self.errors.append(f"Line {self.getpos()[0]}: Unexpected closing tag </{tag}>")
        elif self.stack[-1][0] != tag:
            open_tag, open_line = self.stack.pop()
            self.errors.append(f"Line {self.getpos()[0]}: Expected </{open_tag}> (opened at line {open_line}), found </{tag}>")
        else:
            self.stack.pop()


@page_bp.route('/check_code')
@page_bp.route('/check-code')
@page_bp.route('/run_checks')
def route_check_code():
    report = []
    for root, dirs, files in os.walk(BASE_DIR):
        if '.venv' in root or '.git' in root:
            continue
        for f in files:
            full_path = os.path.join(root, f)
            rel_path = os.path.relpath(full_path, BASE_DIR)
            if f.endswith('.py'):
                try:
                    py_compile.compile(full_path, doraise=True)
                    report.append(f"[OK] {rel_path}")
                except py_compile.PyCompileError as e:
                    report.append(f"[ERROR] {rel_path}: {e.msg}")
            elif f.endswith('.html'):
                with open(full_path, 'r', encoding='utf-8') as file:
                    content = file.read()
                parser = TagValidator()
                parser.feed(content)
                for unclosed_tag, line_no in parser.stack:
                    parser.errors.append(f"Line {line_no}: Unclosed <{unclosed_tag}> tag")
                report.append(f"[ERROR] {rel_path}: {parser.errors}" if parser.errors else f"[OK] {rel_path}")
            elif f.endswith('.js'):
                with open(full_path, 'r', encoding='utf-8') as file:
                    js_code = file.read()
                if '```' in js_code:
                    report.append(f"[ERROR] {rel_path}: Contains stray backticks (```)")
                elif js_code.count('{') != js_code.count('}'):
                    report.append(f"[ERROR] {rel_path}: Mismatched braces {{ vs }}")
                else:
                    report.append(f"[OK] {rel_path}")

    output = "\n".join(report) if report else "No files found."
    return f"<pre style='background:#0b0f19;color:#38bdf8;padding:16px;font-family:monospace;font-size:13px;'>{output}</pre>"


@page_bp.route('/test-api')
@page_bp.route('/test_api')
def test_all_apis():
    results = []
    with current_app.test_client() as client:
        res_join = client.post('/api/join', json={'pool_type': 101, 'max_players': 2, 'prize': 0.85, 'username': 'TEST_USER'})
        join_data = res_join.get_json() or {}
        room_id = join_data.get('room_id')
        results.append(f"[{'OK' if res_join.status_code == 200 and room_id else 'FAIL'}] POST /api/join -> HTTP {res_join.status_code} (room_id={room_id})")

        if room_id:
            res_draw = client.post('/api/draw', json={'room_id': room_id, 'source': 'closed'})
            draw_data = res_draw.get_json() or {}
            drawn_card = draw_data.get('card')
            results.append(f"[{'OK' if res_draw.status_code == 200 and drawn_card else 'FAIL'}] POST /api/draw -> HTTP {res_draw.status_code}")

            if drawn_card:
                res_disc = client.post('/api/discard', json={'room_id': room_id, 'card_id': drawn_card['id']})
                results.append(f"[{'OK' if res_disc.status_code == 200 else 'FAIL'}] POST /api/discard -> HTTP {res_disc.status_code}")

            res_drop = client.post('/api/drop', json={'room_id': room_id})
            drop_data = res_drop.get_json() or {}
            results.append(f"[{'OK' if res_drop.status_code == 200 else 'FAIL'}] POST /api/drop -> HTTP {res_drop.status_code} ({drop_data.get('message')})")

            res_decl = client.post('/api/declare', json={'room_id': room_id, 'is_valid': False, 'deadwood': 45})
            decl_data = res_decl.get_json() or {}
            results.append(f"[{'OK' if res_decl.status_code == 200 else 'FAIL'}] POST /api/declare -> HTTP {res_decl.status_code} ({decl_data.get('message')})")

    output = "\n".join(results)
    if find_file('return.html'):
        return render_template('return.html', output=output)
    return f"<pre style='background:#0b0f19;color:#4caf50;padding:16px;font-family:monospace;font-size:13px;'>{output}</pre>"
