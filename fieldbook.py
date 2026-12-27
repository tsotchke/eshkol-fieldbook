#!/usr/bin/env python3
"""Fieldbook shell. The local compiled Eshkol engine owns all calculations."""
import argparse
import json
import math
import logging
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import webbrowser
import comparison
import projects
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = Path(__file__).resolve().parent
ENGINE = HERE / ('fieldbook-engine.exe' if os.name == 'nt' else 'fieldbook-engine')
DECIMAL = re.compile(r'[+-]?(?:[0-9]{1,9}(?:\.[0-9]{0,9})?|\.[0-9]{1,9})')
SCHEMA = 'fieldbook/1'


def decimal(value):
    if not DECIMAL.fullmatch(value) or abs(float(value)) >= 1e9:
        raise ValueError('Use plain decimal values with up to nine digits on either side.')
    return format(float(value), '.9f')


def validate(index, bound, points):
    if not 5 <= len(points) <= 60 or not 1 <= index < len(points)-1:
        raise ValueError('Provide 5–60 rows and a zero-based interior index.')
    if any(len(p) != 2 for p in points):
        raise ValueError('Each row must contain x,y.')
    pairs = [(decimal(x), decimal(y)) for x, y in points]
    if any(float(x) >= float(u) for (x, _), (u, _) in zip(pairs, pairs[1:])):
        raise ValueError('x values must increase strictly.')
    if float(pairs[0][1]) == float(pairs[-1][1]):
        raise ValueError('The two endpoint readings must differ.')
    if bound is not None and float(decimal(bound)) < 0:
        raise ValueError('Maximum error cannot be negative.')
    return pairs


def check(index, bound, points):
    pairs = validate(index, bound, points)
    raw = [str(len(pairs)), str(index), '-1' if bound is None else decimal(bound)]
    raw.extend(v for pair in pairs for v in pair)
    r = subprocess.run([str(ENGINE)], input='\n'.join(raw)+'\n', text=True,
                       capture_output=True, timeout=15, cwd=HERE)
    result = json.loads(r.stdout)
    if not isinstance(result, dict) or result.get('schema') != SCHEMA:
        raise ValueError('Missing or invalid engine response.')
    err = result.get('fitted_mae')
    if not isinstance(err, (float, int)) or not math.isfinite(err) or err < 0:
        raise ValueError('Invalid numerical result.')
    limit = float(bound) if bound is not None else None
    status = 'measured' if limit is None else ('review' if err > limit else 'pass')
    if (r.returncode != int(status == 'review') or result.get('status') != status
            or result.get('index') != index or result.get('holdout') != len(points)-3
            or result.get('max_mae') != limit or len(result.get('rows', [])) != len(points)-2):
        raise ValueError('Engine failed or returned an inconsistent verdict.')
    json.dumps(result, allow_nan=False)
    return result, r.returncode


def run_request(body):
    if body.startswith(b'compare\n'):
        return comparison.wire_request(body[8:])
    fields = body.decode('ascii').splitlines()
    if len(fields) < 3 or len(fields) > 123 or len(fields) != 3 + 2*int(fields[0]):
        raise ValueError('Malformed table.')
    limit = decimal(fields[2])
    return check(int(fields[1]), None if float(limit) == -1 else limit,
                 list(zip(fields[3::2], fields[4::2])))[0]


class LocalView(BaseHTTPRequestHandler):
    """Serve only the embedded page and its numerical endpoint, never a directory."""
    def log_message(self, *args):
        """Keep the launch URL and measurements out of HTTP diagnostics."""
        if self.server.diagnostics:
            method = self.command if self.command in ('GET', 'POST') else 'OTHER'
            logging.getLogger('fieldbook.local').info('%s %s', method, getattr(self,'_status','error'))

    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def send(self, code, payload=b'', mime='text/plain'):
        self._status = code
        self.send_response(code)
        self.send_header('Content-Type', mime+'; charset=utf-8')
        self.send_header('Content-Length', str(len(payload)))
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Security-Policy',
                         "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
                         "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(payload)

    def matches(self):
        return (self.path == self.server.route and
                self.headers.get('Host') == self.server.hostport)

    def do_GET(self):
        if not self.matches():
            return self.send(404)
        self.send(200, self.server.view, 'text/html')

    def do_POST(self):
        if not (self.matches() and self.headers.get('Origin') == 'http://'+self.server.hostport
                and self.headers.get('X-Fieldbook') == '1'):
            return self.send(403)
        try:
            size = int(self.headers.get('Content-Length', '-1'))
            if not 0 < size <= 6000:
                return self.send(413)
            response = run_request(self.rfile.read(size))
            self.send(200, json.dumps(response, allow_nan=False).encode(), 'application/json')
        except subprocess.TimeoutExpired:
            self.send(504, b'Native calculation timed out')
        except (OSError, subprocess.SubprocessError):
            self.send(503, b'Native engine unavailable')
        except ValueError:
            self.send(400, b'Cannot process input')


def make_server(diagnostics=False):
    view = (HERE/'local.html').read_bytes()
    server = ThreadingHTTPServer(('127.0.0.1', 0), LocalView)
    server.diagnostics = diagnostics
    server.view = view
    server.hostport = '127.0.0.1:'+str(server.server_port)
    server.route = '/'+secrets.token_urlsafe(24)
    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='cmd', required=True)
    run = sub.add_parser('check', help='Compute one trial. Exits 0 pass, 1 review, 2 invalid.')
    run.add_argument('csv', type=Path)
    run.add_argument('--index', type=int, required=True, help='Zero-based interior index')
    run.add_argument('--max-mae', help='Maximum permitted mean absolute error')
    run.add_argument('--all', action='store_true', help='Include all possible choices')
    serve = sub.add_parser('serve', help='Open the native engine in a local browser')
    serve.add_argument('--no-open', action='store_true')
    project = sub.add_parser('run', help='Recalculate both checks from one Fieldbook project.')
    project.add_argument('project', type=Path)
    comparison.commands(sub)
    serve.add_argument('--diagnostics',action='store_true',help='Print method and response status only to stderr')
    args = parser.parse_args()
    if args.cmd == 'run':
        try:
            result = projects.replay(args.project, check)
            print(json.dumps(result, allow_nan=False))
            return int(result['status'] == 'review')
        except (ValueError, OSError, RecursionError, subprocess.SubprocessError) as exc:
            print(json.dumps(dict(schema=projects.RESULT, status='invalid', error=str(exc))))
            return 2
    if args.cmd in ('compare','replay'):
        return comparison.main(args)
    if args.cmd == 'serve':
        if args.diagnostics:
            logging.basicConfig(level=logging.INFO,format='%(message)s')
        with make_server(diagnostics=args.diagnostics) as server:
            url = 'http://'+server.hostport+server.route
            print(url, flush=True)
            if not args.no_open:
                webbrowser.open(url)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                return 0
    try:
        with args.csv.open('rb') as f:
            raw = f.read(6001)
        if len(raw) > 6000:
            raise ValueError('Expected at most 6000 bytes.')
        points = [[s.strip() for s in line.split(',')]
                  for line in raw.decode('utf-8-sig').strip().splitlines()]
        result, rc = check(args.index, args.max_mae, points)
        if not args.all:
            result.pop('rows')
        print(json.dumps(result, allow_nan=False))
        return rc
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        print(json.dumps({'schema':SCHEMA, 'status':'invalid', 'error':str(exc)}))
        return 2


if __name__ == '__main__':
    sys.exit(main())
