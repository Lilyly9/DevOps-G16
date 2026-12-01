"""Bounded, thread-safe service metrics and the B16 structured log contract.

Uses Prometheus text format 0.0.4 without adding runtime dependencies.
Job/trace IDs belong in logs, never in metric labels.
"""
from datetime import datetime, timezone
import json
import math
import threading

CONTENT_TYPE = 'text/plain; version=0.0.4; charset=utf-8'
STAGES = {
    'draft': ('draft',),
    'buildchecker': ('full-check', 'recheck'),
    'echecker': ('incremental-check',),
    'mdfixer': ('repair',),
}
RESULTS = ('succeeded', 'failed', 'timed_out')
BUCKETS = (0.01, 0.05, 0.1, 0.5, 1, 5, 10, 30, 60, 300, 900)
LOG_LOCK = threading.Lock()


def log_event(service, stage, event, *, job_id=None, trace_id=None,
              duration_ms=0, error_code=None, retry_count=0, status=None):
    """Emit one JSON line, omitting requests, credentials and exception text."""
    record = {
        'timestamp': datetime.now(timezone.utc).isoformat(timespec='milliseconds'),
        'service': service, 'level': 'ERROR' if error_code else 'INFO',
        'job_id': job_id, 'trace_id': trace_id, 'stage': stage, 'event': event,
        'duration_ms': round(duration_ms, 3), 'retry_count': retry_count,
        # Compatibility with the existing E14 evidence readers.
        'role': service, 'elapsed_ms': round(duration_ms, 3),
    }
    if error_code:
        record['error_code'] = error_code
    if status:
        record['status'] = status
    with LOG_LOCK:
        print(json.dumps(record, ensure_ascii=False, allow_nan=False), flush=True)
    return record


class ServiceMetrics:
    def __init__(self, service):
        self.service = service
        self.stages = STAGES[service]
        self.lock = threading.Lock()
        self.samples = {(stage, result): [0, 0.0, [0] * len(BUCKETS)]
                        for stage in self.stages for result in RESULTS}

    def stage(self, payload):
        stage = payload.get('stage', self.stages[0])
        if stage not in self.stages:
            raise ValueError('Unsupported service stage')
        return stage

    def observe(self, stage, result, duration_seconds):
        if not math.isfinite(duration_seconds) or duration_seconds < 0:
            raise ValueError('Duration must be finite and non-negative')
        with self.lock:
            sample = self.samples[(stage, result)]
            sample[0] += 1
            sample[1] += duration_seconds
            for index, boundary in enumerate(BUCKETS):
                if duration_seconds <= boundary:
                    sample[2][index] += 1

    def render(self):
        with self.lock:
            samples = [(stage, result, count, total, tuple(buckets))
                       for (stage, result), (count, total, buckets) in self.samples.items()]
        lines = [
            '# HELP devops_service_info Business service identity.',
            '# TYPE devops_service_info gauge',
            f'devops_service_info{{service="{self.service}"}} 1',
            '# HELP devops_tasks_total Completed service stage calls by result.',
            '# TYPE devops_tasks_total counter',
        ]
        for stage, result, count, _total, _buckets in samples:
            labels = f'service="{self.service}",stage="{stage}",result="{result}"'
            lines.append(f'devops_tasks_total{{{labels}}} {count}')
        lines.extend([
            '# HELP devops_task_failures_total Failed or timed out service stage calls.',
            '# TYPE devops_task_failures_total counter',
        ])
        for stage, result, count, _total, _buckets in samples:
            if result != 'succeeded':
                labels = f'service="{self.service}",stage="{stage}",result="{result}"'
                lines.append(f'devops_task_failures_total{{{labels}}} {count}')
        lines.extend([
            '# HELP devops_stage_duration_seconds Wall time of a service stage call in seconds.',
            '# TYPE devops_stage_duration_seconds histogram',
        ])
        for stage, result, count, total, buckets in samples:
            labels = f'service="{self.service}",stage="{stage}",result="{result}"'
            for boundary, value in zip(BUCKETS, buckets):
                lines.append(f'devops_stage_duration_seconds_bucket{{{labels},le="{boundary}"}} {value}')
            lines.append(f'devops_stage_duration_seconds_bucket{{{labels},le="+Inf"}} {count}')
            lines.append(f'devops_stage_duration_seconds_sum{{{labels}}} {total:.9g}')
            lines.append(f'devops_stage_duration_seconds_count{{{labels}}} {count}')
        return ('\n'.join(lines) + '\n').encode('utf-8')
