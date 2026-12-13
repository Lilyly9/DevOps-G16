"""Validate B2 monitoring evidence without connecting to or changing services."""
from datetime import datetime, timedelta, timezone
import json
import math
import re

from observability import BUCKETS, RESULTS, STAGES

ROLES = tuple(STAGES)
PAIRS = {(role, stage) for role, stages in STAGES.items() for stage in stages}


def resolve_targets(data):
    """Validate current B2 or existing B1 jobs using exact Compose endpoint identities."""
    from urllib.parse import urlsplit
    if data.get('status') != 'success':
        raise ValueError('Prometheus targets API did not succeed')
    accepted = {'devops-business', *('e14-' + role for role in ROLES)}
    targets = [row for row in data.get('data', {}).get('activeTargets', [])
               if row.get('labels', {}).get('job') in accepted]
    if len(targets) != len(ROLES):
        raise ValueError('Expected exactly four current or existing B16 targets')
    jobs, health = {}, {}
    for row in targets:
        labels, url = row['labels'], urlsplit(row['scrapeUrl'])
        role = url.hostname
        if (role not in STAGES or role in jobs or url.port != 8080 or url.path != '/metrics'
                or url.scheme not in ('http', 'https') or url.username or url.password or url.query or url.fragment):
            raise ValueError('Unexpected or duplicate Compose scrape endpoint')
        job = labels['job']
        if (job not in ('devops-business', 'e14-' + role) or labels.get('instance') not in (None, role + ':8080')
                or labels.get('service') not in (None, role) or
                (job == 'devops-business' and labels.get('service') != role)):
            raise ValueError('Target labels and Compose endpoint identify different services')
        jobs[role], health[role] = job, row.get('health')
    if set(jobs) != set(ROLES):
        raise ValueError('Missing business scrape target')
    return {'target_jobs': jobs, 'health': health, 'targets_all_up': all(value == 'up' for value in health.values()),
            'note': 'Job labels are preserved exactly; service identity is checked against the Compose endpoint.'}


def timestamp(value):
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.tzinfo is None:
        raise ValueError('Timestamp must include a timezone')
    return parsed.astimezone(timezone.utc)


def collection_window(start=None, end=None, step=5, now=None):
    if bool(start) != bool(end):
        raise ValueError('Supply both --window-start and --window-end')
    finish = timestamp(end) if end else (now or datetime.now(timezone.utc))
    begin = timestamp(start) if start else finish - timedelta(minutes=30)
    # Prometheus evaluates millisecond timestamps. Send millisecond boundaries
    # instead of rejecting its rounded response against microsecond inputs.
    begin = begin.replace(microsecond=begin.microsecond // 1000 * 1000)
    finish = finish.replace(microsecond=finish.microsecond // 1000 * 1000)
    seconds = (finish - begin).total_seconds()
    if not 0 < seconds <= 86400 or not 1 <= step <= 300 or seconds / step > 11000:
        raise ValueError('Use a positive window up to 24h, step 1..300s, and at most 11000 intervals')
    return {'start': begin.isoformat(), 'end': finish.isoformat(),
            'start_epoch': begin.timestamp(), 'end_epoch': finish.timestamp(), 'step_seconds': step}


def verify_metrics(text, role):
    """Check the producer's bounded labels, counter agreement and cumulative buckets."""
    types, samples = {}, {}
    names = {'devops_service_info', 'devops_tasks_total', 'devops_task_failures_total',
             'devops_stage_duration_seconds_bucket', 'devops_stage_duration_seconds_sum',
             'devops_stage_duration_seconds_count'}
    pattern = re.compile(r'([a-zA-Z_:][a-zA-Z0-9_:]*)\{([^}]*)\}\s+(\S+)(?:\s+\d+)?')
    label_pattern = re.compile(r'([a-zA-Z_][a-zA-Z0-9_]*)=("(?:\\.|[^"\\])*")')
    for line in text.splitlines():
        if line.startswith('# TYPE devops_'):
            parts = line.split()
            if len(parts) != 4 or parts[2] in types:
                raise ValueError('Invalid or duplicate metric TYPE')
            types[parts[2]] = parts[3]
        elif line.startswith('devops_'):
            match = pattern.fullmatch(line)
            if not match or match[1] not in names:
                raise ValueError('Invalid business metric sample')
            labels, position = {}, 0
            for item in label_pattern.finditer(match[2]):
                if match[2][position:item.start()] != (',' if position else '') or item[1] in labels:
                    raise ValueError('Invalid or duplicate metric labels')
                labels[item[1]] = json.loads(item[2])
                position = item.end()
            if position != len(match[2]) or labels.get('service') != role:
                raise ValueError('Metric service does not match its HTTP endpoint')
            key = (match[1], tuple(sorted(labels.items())))
            value = float(match[3])
            if key in samples or not math.isfinite(value) or value < 0:
                raise ValueError('Duplicate, non-finite or negative metric sample')
            if not match[1].endswith('_sum') and not value.is_integer():
                raise ValueError('Metric count must be an integer')
            samples[key] = value
    if types != {'devops_service_info': 'gauge', 'devops_tasks_total': 'counter',
                 'devops_task_failures_total': 'counter', 'devops_stage_duration_seconds': 'histogram'}:
        raise ValueError('Missing or unexpected business metric TYPE declarations')
    expected = set()

    def sample(name, **labels):
        key = (name, tuple(sorted(labels.items())))
        expected.add(key)
        if key not in samples:
            raise ValueError('Missing required metric series: ' + name + ' ' + str(labels))
        return samples[key]

    if sample('devops_service_info', service=role) != 1:
        raise ValueError('Service identity gauge must equal one')
    calls, failures = 0, 0
    for stage in STAGES[role]:
        for result in RESULTS:
            labels = dict(service=role, stage=stage, result=result)
            count = sample('devops_tasks_total', **labels)
            calls += int(count)
            if result != 'succeeded':
                failed = sample('devops_task_failures_total', **labels)
                if failed != count:
                    raise ValueError('Failure counter disagrees with task count')
                failures += int(failed)
            if sample('devops_stage_duration_seconds_count', **labels) != count:
                raise ValueError('Histogram count disagrees with task count')
            total = sample('devops_stage_duration_seconds_sum', **labels)
            if count == 0 and total != 0:
                raise ValueError('Empty histogram has a nonzero sum')
            previous = 0
            for boundary in (*map(str, BUCKETS), '+Inf'):
                current = sample('devops_stage_duration_seconds_bucket', **labels, le=boundary)
                if not previous <= current <= count:
                    raise ValueError('Histogram buckets are not cumulative or exceed count')
                previous = current
            if previous != count:
                raise ValueError('Histogram +Inf bucket disagrees with count')
    if samples.keys() != expected:
        raise ValueError('Unexpected business series or unbounded metric labels')
    return {'service': role, 'series': len(samples), 'stage_calls': calls, 'failures': failures}


def verify_range(data, kind, window, require_all=True, target_jobs=None):
    """Validate real query_range responses; idle duration NaN is retained as missing data."""
    if data.get('status') != 'success' or data.get('data', {}).get('resultType') != 'matrix':
        raise ValueError('Prometheus range query did not return a successful matrix')
    if target_jobs is not None and (set(target_jobs) != set(ROLES) or
                                   any(not isinstance(job, str) or not job for job in target_jobs.values())):
        raise ValueError('Expected explicit jobs for all four business targets')
    expected = {(role,) for role in ROLES} if kind == 'up' else (
        PAIRS if kind == 'stage-p95' else
        {(role, result) for role in ROLES for result in RESULTS if kind != 'failures' or result != 'succeeded'})
    identities, services, points, nan_points = set(), set(), 0, 0
    down = {role: 0 for role in ROLES}
    for series in data['data']['result']:
        labels, values = series['metric'], series['values']
        role = labels.get('service')
        if kind == 'up' and target_jobs and role is None:
            role = next((name for name in ROLES if labels.get('instance') == name + ':8080'), None)
        if role not in STAGES or not values:
            raise ValueError('Range series has an unknown service or no samples')
        if kind == 'up':
            expected_job = target_jobs[role] if target_jobs else 'devops-business'
            if (labels.get('job'), labels.get('instance')) != (expected_job, role + ':8080'):
                raise ValueError('Range UP series does not identify the Compose target')
            if set(labels) - {'__name__', 'job', 'instance', 'service'} or labels.get('__name__', 'up') != 'up':
                raise ValueError('Unexpected UP labels')
            identity = (role,)
        else:
            field = 'stage' if kind == 'stage-p95' else 'result'
            if set(labels) != {'service', field}:
                raise ValueError('Unexpected aggregate range labels')
            identity = (role, labels[field])
        if identity not in expected or identity in identities:
            raise ValueError('Unexpected or duplicate range series')
        identities.add(identity)
        services.add(role)
        previous_time = -math.inf
        for instant, raw_value in values:
            instant, value = float(instant), float(raw_value)
            if (not math.isfinite(instant) or not window['start_epoch'] <= instant <= window['end_epoch']
                    or instant <= previous_time):
                raise ValueError('Range samples are unordered or outside the requested window')
            previous_time = instant
            points += 1
            if math.isnan(value) and kind == 'stage-p95':
                nan_points += 1
                continue
            if not math.isfinite(value) or value < 0:
                raise ValueError('Invalid range sample value')
            if kind == 'up':
                if value not in (0, 1):
                    raise ValueError('UP sample must equal zero or one')
                down[role] += int(value == 0)
            elif kind != 'stage-p95' and not value.is_integer():
                raise ValueError('Range task/failure count must be an integer')
    if not points or (require_all and identities != expected):
        raise ValueError('Range query lacks required business series')
    return {'services': sorted(services), 'series': len(identities), 'samples': points,
            'nan_samples': nan_points, 'complete_series': identities == expected,
            'down_samples_by_service': down if kind == 'up' else {}}


def verify_trace_chain(records, window=None, require_full=True):
    """A full job needs five finished stages, including the distinct final recheck."""
    active, terminal = set(), {}
    for record in records:
        if window and not window['start_epoch'] <= timestamp(record['timestamp']).timestamp() <= window['end_epoch']:
            raise ValueError('Job log lies outside the metric collection window')
        pair = (record['service'], record['stage'])
        event = record['event']
        if pair not in PAIRS:
            raise ValueError('Unknown service/stage in trace')
        if event == 'stage_started':
            if pair in active:
                raise ValueError('Overlapping stage starts in the job trace')
            active.add(pair)
        elif event in ('stage_succeeded', 'stage_failed', 'stage_timed_out'):
            if pair not in active:
                raise ValueError('Stage terminal event has no preceding start')
            active.remove(pair)
            terminal[pair] = event
        else:
            raise ValueError('Unknown stage event in job trace')
    complete = not active and set(terminal) == PAIRS and all(e == 'stage_succeeded' for e in terminal.values())
    if require_full and not complete:
        raise ValueError('Full acceptance needs five completed successful stages, including recheck')
    return {'complete_successful_chain': complete,
            'finished_stages': [role + '/' + stage for role, stage in sorted(terminal)],
            'unfinished_stages': [role + '/' + stage for role, stage in sorted(active)],
            'missing_stages': [role + '/' + stage for role, stage in sorted(PAIRS - terminal.keys())]}
