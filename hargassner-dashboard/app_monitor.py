"""Independent HA-host VM-health observer. No controller/broker/control access here;
the separate house monitor (house_monitor.py) reads room sensors and uses MQTT through Core."""
from dataclasses import dataclass, field
import http.client
import json
import os
from pathlib import Path
import re
import ssl
import stat
import subprocess
import sys
import threading
import time

import health_alerts as health
from ingress_proxy import Settings, TOKEN_PATTERN, read_options, upstream_connection

SUPERVISOR_IP = '172.30.32.2'
HEARTBEAT_PATH = '/api/dashboard/v1/monitor-health'
NOTIFY_PATH = '/core/api/services/persistent_notification/create'
DISMISS_PATH = '/core/api/services/persistent_notification/dismiss'
# Read only: the oldest `last_changed` of all states. Home Assistant keeps states, like
# notifications, in memory, so after its restart even the oldest one is new.
TEMPLATE_PATH = '/core/api/template'
OLDEST_STATE = "{{ states | map(attribute='last_changed') | min | as_timestamp }}"
REQUEST_TIMEOUT = 5
MAX_RESPONSE = 65536
# Failed polls in a row before the VM counts as unreachable; a silent VM is
# caught by the report lease of operation_watchdog.py as well.
CONFIRM_FAILURES = 3
ZONE_PATTERN = re.compile(r'[A-Za-z][A-Za-z0-9_+-]{0,30}(?:/[A-Za-z0-9_+-]{1,30}){0,2}')


@dataclass(frozen=True)
class MonitorSettings:
    enabled: bool
    upstream: Settings = field(repr=False)
    token: str | None = field(default=None, repr=False)
    interval: int = 30

    @classmethod
    def load(cls, filename='/data/options.json'):
        options = read_options(filename)
        upstream = Settings.from_options(options)
        if not isinstance(options, dict) or type(options.get('monitor_enabled', False)) is not bool:
            raise ValueError('monitor_configuration')
        enabled = options.get('monitor_enabled', False)
        if not enabled:
            return cls(False, upstream)
        token = options.get('monitor_token')
        interval = options.get('monitor_poll_interval', 30)
        if (not isinstance(token, str) or not TOKEN_PATTERN.fullmatch(token)
                or token == upstream.token or type(interval) is not int or not 15 <= interval <= 60):
            raise ValueError('monitor_configuration')
        return cls(True, upstream, token, interval)


def supervisor_token(environ=None):
    token = (os.environ if environ is None else environ).get('SUPERVISOR_TOKEN')
    if (not isinstance(token, str) or not 1 <= len(token) <= 8192
            or any(ord(char) < 33 or ord(char) > 126 for char in token)):
        raise ValueError('supervisor_token_unavailable')
    return token


def private_directory(path):
    path = Path(path).absolute()
    for ancestor in (path, *path.parents):
        if ancestor.is_symlink():
            raise health.Refusal('state_invalid')
    if not path.exists():
        path.mkdir(mode=0o700)
    info = path.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) != 0o700):
        raise health.Refusal('state_invalid')
    return path


def request_worker(request):
    """Fixed two-destination transport; called only in the bounded child."""
    connection = None
    try:
        kind = request.get('kind')
        if kind == 'heartbeat':
            # Re-run the SAME origin/connect-IP policy in this isolated child.
            settings = Settings(request['host'], request['port'], request['authority'],
                                request['token'], request.get('connect_host'))
            if (not isinstance(settings.host, str) or not settings.host
                    or type(settings.port) is not int or not 1 <= settings.port <= 65535
                    or not TOKEN_PATTERN.fullmatch(settings.token)):
                raise ValueError('request_invalid')
            context = ssl.create_default_context()
            connection = upstream_connection(settings, context, REQUEST_TIMEOUT - 1)
            connection.request('GET', HEARTBEAT_PATH, headers={
                'Host': settings.authority, 'X-Hargassner-Health': settings.token,
                'Accept': 'application/json', 'Connection': 'close'})
            response = connection.getresponse()
            if response.status != 200:
                return {'ok': False}
            if response.getheader('Content-Encoding', 'identity').lower() != 'identity':
                return {'ok': False}
            length = response.getheader('Content-Length')
            if length is not None and (not re.fullmatch('[0-9]{1,8}', length) or int(length) > MAX_RESPONSE):
                return {'ok': False}
            raw = response.read(MAX_RESPONSE + 1)
            if response.length not in (None, 0):
                return {'ok': False}
            return {'ok': True, 'document': health.decode(raw)}
        if kind in ('notification', 'dismissal', 'core_oldest'):
            token = request['token']
            if (not isinstance(token, str) or not 1 <= len(token) <= 8192
                    or any(ord(char) < 33 or ord(char) > 126 for char in token)):
                raise ValueError('request_invalid')
            event = request.get('event')
            if kind == 'dismissal':
                component = request.get('component')
                if component not in health.KINDS:
                    raise ValueError('request_invalid')
                path, payload = DISMISS_PATH, {'notification_id': 'harg_health_' + component}
                identity = None
            elif kind == 'core_oldest':
                path, payload, identity = TEMPLATE_PATH, {'template': OLDEST_STATE}, None
            else:
                health.validate_state({**health.initial_state(), 'queue': [event]})
                condition = request.get('condition')
                if condition is not None:
                    health.validate_state({**health.initial_state(), 'conditions': {event['component']: condition}})
                    # A queued historical event must not raise an obsolete alert
                    # or clear a newer problem while an outage backlog drains.
                    if any(condition[key] != event[key] for key in ('status', 'reason')):
                        return {'ok': True}
                zone = request.get('zone')
                action, payload = health.ha_notification(
                    event, zone if isinstance(zone, str) and ZONE_PATTERN.fullmatch(zone) else None)
                if action is None:
                    return {'ok': True}
                path = NOTIFY_PATH if action == 'create' else DISMISS_PATH
                identity = event['event_id']
            body = json.dumps(payload, allow_nan=False).encode()
            # Only the two local notification services and the fixed template are allowed.
            connection = http.client.HTTPConnection(SUPERVISOR_IP, 80, timeout=REQUEST_TIMEOUT - 1)
            connection.request('POST', path, body=body, headers={
                'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json',
                **({'Idempotency-Key': identity} if identity else {}), 'Connection': 'close'})
            response = connection.getresponse()
            if kind == 'core_oldest' and response.status == 200:
                return {'ok': True, 'oldest': float(response.read(64))}
            return {'ok': 200 <= response.status < 300}
        return {'ok': False}
    except Exception:
        return {'ok': False}
    finally:
        if connection is not None:
            connection.close()


def bounded_request(request):
    """Parent wall deadline includes DNS, TLS, headers and body reads."""
    try:
        response = subprocess.run([sys.executable, str(Path(__file__).resolve()), '_request'],
                                  input=json.dumps(request, allow_nan=False).encode(),
                                  capture_output=True, timeout=REQUEST_TIMEOUT,
                                  env={'PATH': os.environ.get('PATH', '/usr/bin:/bin'),
                                       'PYTHONDONTWRITEBYTECODE': '1', 'PYTHONUNBUFFERED': '1',
                                       **{key: os.environ[key] for key in ('SSL_CERT_FILE', 'SSL_CERT_DIR') if key in os.environ}})
        reply = health.decode(response.stdout)
        if response.returncode or not isinstance(reply, dict) or reply.get('ok') is not True:
            raise health.Refusal('delivery_failed')
        return reply
    except (OSError, ValueError, TypeError, health.Refusal, subprocess.TimeoutExpired):
        raise health.Refusal('delivery_failed') from None


class Monitor:
    """One poller, durable bounded outbox, at most one send per interval."""
    def __init__(self, settings, token, state_directory='/data/health-monitor',
                 *, network=bounded_request, clock=time.time, monotonic=time.monotonic, zone=lambda: None):
        self.settings, self.token, self.network, self.clock = settings, token, network, clock
        # Home Assistant's time zone (the house monitor reads it): a time in a
        # notification's text is given in it, else in UTC.
        self.zone = zone
        # (wall, monotonic) of the last recorded evaluation. It lives only in this
        # process; after a restart the persisted wall stamp is the only reference.
        self.monotonic, self.reading = monotonic, None
        self._notification_cleanup = set(health.KINDS)
        self.directory = private_directory(state_directory)
        self.state_path = self.directory / 'alert-state.json'
        self.last_error = None
        self.failures = 0
        self.core_seen = None  # wall time until which HA has lost no notification
        self._status_lock = threading.Lock()
        self._operation_heartbeat = None
        self._status = {'schema_version': 1, 'enabled': True, 'running': False,
                        'last_check_at': None, 'queue_count': None,
                        'last_delivery_condition': None, 'last_error': None}

    def zone_name(self):
        try:
            zone = self.zone()
        except Exception:
            return None
        return zone if isinstance(zone, str) and ZONE_PATTERN.fullmatch(zone) else None

    def status(self):
        with self._status_lock:
            return {**self._status, 'last_delivery_condition':
                    dict(self._status['last_delivery_condition']) if self._status['last_delivery_condition'] else None}

    def operation_heartbeat(self):
        with self._status_lock:
            observed = self._operation_heartbeat
        if observed is None or not 0 <= self.monotonic() - observed[0] < 90:
            return {'status': 'unknown'}
        return dict(observed[1])

    def update_status(self, **fields):
        with self._status_lock:
            self._status.update(fields)

    def heartbeat(self):
        upstream = self.settings.upstream
        request = {'kind': 'heartbeat', 'host': upstream.host, 'port': upstream.port,
                   'authority': upstream.authority, 'connect_host': upstream.connect_host,
                   'token': self.settings.token}
        try:
            return self.network(request)['document'], False
        except (health.Refusal, KeyError, TypeError):
            return None, True

    def restore_alerts(self, rows, saved, proposed, now):
        """Queue the open alerts once more after a restart of Home Assistant, which forgets them.
        Returns the state and the new `core_seen`, valid once that state is saved."""
        if self.core_seen is None:
            self.core_seen = saved['last_evaluated_at']
        kept = {kind: row for kind, row in rows.items() if row['status'] in ('healthy', 'maintenance')}
        if len(kept) < len(rows):
            try:
                oldest = self.network({'kind': 'core_oldest', 'token': self.token}).get('oldest')
            except health.Refusal:
                return proposed, self.core_seen  # away: asked again at the next poll
            if health.number(oldest) and self.core_seen is not None and self.core_seen < oldest <= now:
                proposed = health.transition(rows, {**proposed, 'conditions': kept}, now)
        return proposed, now

    def poll_once(self, stop=None):
        document, failed = self.heartbeat()
        self.failures = self.failures + 1 if failed else 0
        now, tick = self.clock(), self.monotonic()
        self.update_status(last_check_at=now if health.number(now) and now >= 0 else None)
        with health.state_lock(self.state_path):
            try:
                saved = health.read_json(self.state_path, private=True)
            except health.Refusal:
                if self.state_path.exists() or self.state_path.is_symlink():
                    raise health.Refusal('state_invalid') from None
                saved = health.initial_state()
            rows = health.evaluate(document, now=now, endpoint_failed=failed, saved=saved)
            stepped = health.stepped_back(self.reading, (now, tick))
            known = health.validate_state(saved)['conditions']
            if failed and not stepped and self.failures < CONFIRM_FAILURES and set(known) == set(health.KINDS):
                # Not confirmed yet: keep the last conditions.
                rows = {kind: dict(known[kind]) for kind in health.KINDS}
            rows = health.effective_conditions(rows, saved, now, stepped)
            with self._status_lock:
                self._operation_heartbeat = (tick, dict(rows['heartbeat']))
            deferred, core_seen = False, self.core_seen
            try:
                proposed = health.transition(rows, saved, now, stepped)
                if not (stop is not None and stop.is_set()):
                    proposed, core_seen = self.restore_alerts(rows, saved, proposed, now)
            except health.Refusal as error:
                if str(error) != 'state_capacity':
                    raise
                proposed, deferred = saved, True
            health.atomic_json(self.state_path, proposed)
            if not deferred:
                self.core_seen = core_seen
                # Advance only with a recorded evaluation, so a step seen while
                # nothing could be recorded is still measured on the next poll.
                self.reading = (now, tick)
            self.update_status(queue_count=len(proposed['queue']))
            if proposed['queue'] and not (stop is not None and stop.is_set()):
                # Newest state wins (review 2026-11-23). A queued event with a
                # later event of the same component behind it is superseded: the
                # notification shows only a component's last state, so it is
                # never delivered, and a flapping VM no longer leaves the visible
                # notification minutes behind. Deliver the first event that is
                # not superseded; every event before it is superseded and leaves
                # the queue with it, only after a successful delivery (a failure
                # keeps the outbox unchanged). Order across components is kept.
                queue = proposed['queue']
                index = next(i for i, item in enumerate(queue)
                             if not any(later['component'] == item['component'] for later in queue[i + 1:]))
                event = queue[index]
                try:
                    self.network({'kind': 'notification', 'token': self.token, 'event': event, 'condition': rows[event['component']],
                                  'zone': self.zone_name()})
                except health.Refusal:
                    return {'pending': len(proposed['queue']), 'delivered': 0, 'error': 'delivery_failed'}
                if all(rows[event['component']][key] == event[key] for key in ('status', 'reason')):
                    self._notification_cleanup.discard(event['component'])
                self.update_status(last_delivery_condition={key: event[key] for key in ('component', 'transition', 'status', 'reason')})
                del queue[:index + 1]       # the delivered event and the superseded ones before it
                health.atomic_json(self.state_path, proposed)
                self.update_status(queue_count=len(proposed['queue']))
                if deferred:
                    # At most one delivery per poll. Several polls may be
                    # needed to make room for all current condition changes.
                    try:
                        proposed = health.transition(rows, proposed, now, stepped)
                    except health.Refusal as error:
                        if str(error) != 'state_capacity':
                            raise
                        return {'pending': len(proposed['queue']), 'delivered': 1, 'error': 'state_capacity'}
                    health.atomic_json(self.state_path, proposed)
                    self.reading = (now, tick)
                    self.update_status(queue_count=len(proposed['queue']))
                return {'pending': len(proposed['queue']), 'delivered': 1}
            if deferred:
                return {'pending': len(proposed['queue']), 'delivered': 0, 'error': 'state_capacity'}
            # Clear legacy healthy/recovery banners after an app update, one
            # silent request per poll. Never dismiss an unknown or failed check.
            if not proposed['queue'] and not (stop is not None and stop.is_set()):
                component = next((kind for kind in health.KINDS if kind in self._notification_cleanup
                                  and rows[kind]['status'] in ('healthy', 'maintenance')), None)
                if component:
                    try:
                        self.network({'kind': 'dismissal', 'token': self.token, 'component': component})
                    except health.Refusal:
                        return {'pending': 0, 'delivered': 0, 'error': 'delivery_failed'}
                    self._notification_cleanup.discard(component)
            return {'pending': len(proposed['queue']), 'delivered': 0}

    def run(self, stop):
        self.update_status(running=True)
        try:
            while not stop.is_set():
                try:
                    reply = self.poll_once(stop)
                    failure = reply.get('error')
                except (health.Refusal, OSError, ValueError, TypeError):
                    failure = 'state_or_monitor_unavailable'
                self.update_status(last_error=failure)
                if failure != self.last_error:
                    print('Health monitor: unavailable.' if failure else 'Health monitor: ready.', flush=True)
                    self.last_error = failure
                stop.wait(self.settings.interval)
        finally:
            self.update_status(running=False)


if __name__ == '__main__':
    try:
        if sys.argv[1:] != ['_request']:
            raise ValueError('internal_worker_only')
        request = health.decode(sys.stdin.buffer.read(MAX_RESPONSE + 1))
        reply = request_worker(request)
    except Exception:
        reply = {'ok': False}
    print(json.dumps(reply, allow_nan=False))
    raise SystemExit(0 if reply.get('ok') else 2)
