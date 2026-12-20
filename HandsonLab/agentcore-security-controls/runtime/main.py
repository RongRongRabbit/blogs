"""HTTP server implementing AgentCore's /ping and /invocations contract.

Dedicated to this experiment; no legacy handler, framework or uv project required.
AWS IAM authentication is performed by AgentCore before forwarding invocations.
"""
import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from security_lab import run_lab

MAX_BODY = 16 * 1024
_active = 0
_lock = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def respond(self, status, value):
        body = json.dumps(value, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(body)
        self.close_connection = True

    def do_GET(self):
        if self.path != '/ping':
            self.respond(404, {'error': 'Unknown path'})
            return
        with _lock:
            status = 'HealthyBusy' if _active else 'Healthy'
        self.respond(200, {'status': status})

    def do_POST(self):
        global _active
        if self.path != '/invocations':
            self.respond(404, {'error': 'Unknown path'})
            return
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= MAX_BODY:
                self.respond(413, {'error': 'Expected JSON body of 1-16384 bytes'})
                return
            payload = json.loads(self.rfile.read(size))
            if not isinstance(payload, dict):
                raise ValueError('Expected a JSON object')
        except (ValueError, UnicodeDecodeError):
            self.respond(400, {'error': 'Invalid JSON input'})
            return
        with _lock:
            _active += 1
        try:
            result = run_lab(payload)
            self.respond(200, result)
        except ValueError as exc:
            self.respond(400, {'error': str(exc)})
        except Exception:
            logging.exception('Security experiment failed')
            self.respond(500, {'error': 'Experiment failed; inspect Runtime logs. No result claimed.'})
        finally:
            with _lock:
                _active -= 1

    def log_message(self, fmt, *args):
        logging.info(fmt, *args)


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    ThreadingHTTPServer(('0.0.0.0', 8080), Handler).serve_forever()
