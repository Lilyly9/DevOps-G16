"""Add B2 observability around B1's unchanged E14 business implementation."""
import importlib.util
import json
from pathlib import Path, PurePosixPath
import subprocess
import sys
import threading
import time
from http.server import ThreadingHTTPServer

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'labs/e11e12'))
from observability import CONTENT_TYPE, ServiceMetrics, log_event


def failure_code(error):
    if isinstance(error, (TimeoutError, subprocess.TimeoutExpired)) or 'TIMED_OUT' in str(error):
        return 'TIMEOUT', 'timed_out'
    code = getattr(error, 'code', None)
    if not code:
        messages = {'Report identity mismatch': 'REPORT_IDENTITY_MISMATCH',
                    'Report transfer hash mismatch': 'REPORT_HASH_MISMATCH',
                    'No missing dependency to repair': 'NO_MISSING_DEPENDENCY'}
        code = messages.get(str(error), type(error).__name__.upper())
        if str(error).startswith('Patch rejected:'):
            code = 'REPAIR_REJECTED'
    return code, 'failed'


def make_handler(original):
    """Keep B1 run()/health and lab_* counters; add stage metrics and JSON events."""
    role = original.ROLE
    metrics = ServiceMetrics(role)
    business_lock = threading.Lock()

    class Handler(original.Handler):
        b2_metrics = metrics

        def log_message(self, _format, *_args):
            # Scrape/access noise otherwise hides business events in Docker tails.
            pass

        def do_GET(self):
            if self.path != '/metrics':
                return super().do_GET()
            body = original.METRICS.render() + metrics.render()
            self.reply(200, body, CONTENT_TYPE)

        def do_POST(self):
            if self.path != '/v1/run':
                return self.reply(404, {'error': 'NOT_FOUND'})
            data, retry_count = {}, 0
            stage = metrics.stages[0]
            start = time.monotonic()
            error_code, outcome, status = None, 'succeeded', 200
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 1 <= length <= 100000:
                    raise ValueError('Invalid request size')
                data = json.loads(self.rfile.read(length))
                if not isinstance(data, dict):
                    data = {}
                    raise ValueError('Request must be a JSON object')
                # B1's verified orchestrator uses final-full for its recheck.
                # Explicit stage metadata takes precedence in newer clients.
                selected = data.get('stage')
                if selected is None:
                    selected = ('recheck' if role == 'buildchecker' and
                                PurePosixPath(data.get('out', '')).name == 'final-full' else metrics.stages[0])
                stage = metrics.stage({'stage': selected})
                retry_count = data.get('retry_count', 0)
                if type(retry_count) is not int or retry_count < 0:
                    retry_count = 0
                    raise ValueError('retry_count must be a non-negative integer')
                with business_lock:
                    start = time.monotonic()
                    log_event(role, stage, 'stage_started', job_id=data.get('job_id'),
                              trace_id=data.get('trace_id'), retry_count=retry_count)
                    result = original.run(data)
                    duration = time.monotonic() - start
            except Exception as error:
                error_code, outcome = failure_code(error)
                status = 422
                duration = time.monotonic() - start
                result = {'status': 'FAILED', 'role': role, 'error_code': error_code, 'error': str(error)}
            metrics.observe(stage, outcome, duration)
            original.METRICS.observe(outcome.upper(), duration)
            log_event(role, stage, 'stage_' + outcome, job_id=data.get('job_id'),
                      trace_id=data.get('trace_id'), duration_ms=duration * 1000,
                      error_code=error_code, retry_count=retry_count, status=outcome.upper())
            return self.reply(status, result)

    return Handler


def main():
    original_path = Path(__file__).with_name('service.py')
    spec = importlib.util.spec_from_file_location('b2_existing_e14_service', original_path)
    original = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(original)
    handler = make_handler(original)
    server = ThreadingHTTPServer(('0.0.0.0', 8080), handler)
    server.daemon_threads = True
    server.serve_forever()


if __name__ == '__main__':
    main()
