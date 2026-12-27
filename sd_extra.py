"""Storm Outlook (NOAA Storm Prediction Center), Property Check, extra places and
Storm History."""
import json
import os
import threading
import time

import udi_interface

import sd_nodes as sd
import wordbook

LOGGER = udi_interface.LOGGER

# ---------------------------------------------------------------- outlook
SPC = 'https://www.spc.noaa.gov/products/outlook/day%dotlk_%s.lyr.geojson'
RISK = {'TSTM': 1, 'MRGL': 2, 'SLGT': 3, 'ENH': 4, 'MDT': 5, 'HIGH': 6}
NO_OUTLOOK = 7
OUTLOOK_EVERY = 1800
OUTLOOK_NAMES = ('Storm Outlook Today', 'Storm Outlook Tomorrow', 'Storm Outlook Day 3')


class Outlook(udi_interface.Node):
    id = 'outlook'
    drivers = [
        {'driver': 'ST', 'value': NO_OUTLOOK, 'uom': 25, 'name': 'Risk'},
        {'driver': 'GV1', 'value': 0, 'uom': 51, 'name': 'Tornado Chance'},
        {'driver': 'GV2', 'value': 0, 'uom': 51, 'name': 'Damaging Wind Chance'},
        {'driver': 'GV3', 'value': 0, 'uom': 51, 'name': 'Large Hail Chance'},
    ]
    commands = {}


class Outlook3(udi_interface.Node):
    id = 'outlook3'
    drivers = [
        {'driver': 'ST', 'value': NO_OUTLOOK, 'uom': 25, 'name': 'Risk'},
        {'driver': 'GV4', 'value': 0, 'uom': 51, 'name': 'Severe Storm Chance'},
    ]
    commands = {}


def in_ring(lon, lat, ring):
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def covers(geometry, lat, lon):
    kind = (geometry or {}).get('type')
    if kind == 'Polygon':
        polygons = [geometry['coordinates']]
    elif kind == 'MultiPolygon':
        polygons = geometry['coordinates']
    elif kind == 'GeometryCollection':
        return any(covers(g, lat, lon) for g in geometry.get('geometries') or [])
    else:
        return False
    for rings in polygons:
        # an odd number of rings around the point means inside (holes cancel out)
        if sum(in_ring(lon, lat, r) for r in rings) % 2:
            return True
    return False


def categorical(data, lat, lon):
    best = 0
    for f in data['features']:
        level = RISK.get(str(f['properties'].get('LABEL')))
        if level and level > best and covers(f.get('geometry'), lat, lon):
            best = level
    return best


def chance(data, lat, lon):
    best = 0
    for f in data['features']:
        try:
            value = float(f['properties'].get('LABEL'))
        except (TypeError, ValueError):
            continue
        percent = int(round(value * 100))
        if percent > best and covers(f.get('geometry'), lat, lon):
            best = percent
    return best


def lower48(here):
    return 24 <= here[0] <= 50 and -126 <= here[1] <= -66


def risks(places):
    """{key: [risk day 1, 2, 3]} and the home chances, for {key: (lat, lon)}."""
    levels = {k: [NO_OUTLOOK] * 3 for k in places}
    chances = [None, None, None]
    home = places.get('home')
    for day in (1, 2, 3):
        try:
            data = json.loads(sd.fetch(SPC % (day, 'cat')))
            for key, here in places.items():
                if lower48(here):
                    levels[key][day - 1] = categorical(data, here[0], here[1])
            if home and lower48(home):
                names = ('torn', 'wind', 'hail') if day < 3 else ('prob',)
                chances[day - 1] = [chance(json.loads(sd.fetch(SPC % (day, n))), home[0], home[1]) for n in names]
        except Exception as ex:
            LOGGER.warning('Storm Damage: cannot read the day %d outlook: %s', day, ex)
    return levels, chances


def show_outlook(ctl):
    levels = ctl._risk.get('home', [NO_OUTLOOK] * 3)
    for day in (1, 2, 3):
        node = ctl._nodes['outlk%d' % day]
        node.setDriver('ST', levels[day - 1])
        got = ctl._chances[day - 1]
        if day < 3:
            for driver, value in zip(('GV1', 'GV2', 'GV3'), got or (0, 0, 0)):
                node.setDriver(driver, value)
        else:
            node.setDriver('GV4', got[0] if got else 0)


# ---------------------------------------------------------------- property check
def qualifies(r, miles, hail, wind):
    if r['dist'] > miles:
        return False
    if r['kind'] in (1, 3):
        return True
    if r['kind'] == 2:
        return r['hail'] >= hail
    return r['kind'] == 7 and r['wind'] >= wind


class Property(udi_interface.Node):
    id = 'property'
    drivers = [
        {'driver': 'ST', 'value': 0, 'uom': 25, 'name': 'Property'},
        {'driver': 'GV1', 'value': 0, 'uom': 25, 'name': 'Reason'},
        {'driver': 'GV2', 'value': sd.NONE_MILES, 'uom': 116, 'name': 'Distance'},
        {'driver': 'GV3', 'value': 0, 'uom': 25, 'name': 'Direction From You'},
        {'driver': 'GV4', 'value': 0, 'uom': 105, 'name': 'Hail Size'},
        {'driver': 'GV5', 'value': 0, 'uom': 48, 'name': 'Wind Speed'},
        {'driver': 'GV6', 'value': sd.NONE_MINUTES, 'uom': 45, 'name': 'Minutes Ago'},
        {'driver': 'GV7', 'value': 0, 'uom': 25, 'name': 'Place'},
    ]

    def clear_alert(self, command=None):
        ctl = self.controller
        with sd.LOCK:
            state = load(ctl, 'property.json', {'active': None, 'handled': {}})
            for r in ([state['active']] if state['active'] else []) + ctl._close:
                state['handled'][r['key']] = r['time']
            state['active'] = None
            save(ctl, 'property.json', state)
            ctl._property = None
            ctl._test_until = 0
            sd.draw(ctl)

    commands = {'CLEAR': clear_alert}


def update_property(ctl, reports, miles, hail, wind):
    now = time.time()
    state = load(ctl, 'property.json', {'active': None, 'handled': {}})
    ctl._close = [r for r in reports if qualifies(r, miles, hail, wind)]
    waiting = [r for r in ctl._close if r['key'] not in state['handled']]
    if waiting:
        newest = max(waiting, key=lambda r: r['time'])
        if not state['active'] or newest['time'] >= state['active']['time']:
            state['active'] = newest
    state['handled'] = {k: t for k, t in state['handled'].items() if now - t < 5 * 86400}
    save(ctl, 'property.json', state)
    ctl._property = state['active']


def show_property(ctl, r, now):
    node = ctl._nodes['prop']
    r = r or {}
    node.setDriver('ST', 1 if r else 0)
    node.setDriver('GV1', r.get('kind', 0))
    node.setDriver('GV2', r.get('dist', sd.NONE_MILES))
    node.setDriver('GV3', r.get('dir', 0))
    node.setDriver('GV4', r.get('hail', 0))
    node.setDriver('GV5', r.get('wind', 0))
    node.setDriver('GV6', max(0, min(sd.NONE_MINUTES - 1, int((now - r['time']) // 60))) if r else sd.NONE_MINUTES)
    wordbook.show(node, 'GV7', 'sd_text', r.get('place', ''))


# ---------------------------------------------------------------- extra places
class Place(udi_interface.Node):
    id = 'place'
    drivers = [
        {'driver': 'ST', 'value': 0, 'uom': 25, 'name': 'Damage'},
        {'driver': 'GV1', 'value': 0, 'uom': 25, 'name': 'New Report'},
        {'driver': 'GV2', 'value': 0, 'uom': 56, 'name': 'Reports'},
        {'driver': 'GV3', 'value': sd.NONE_MILES, 'uom': 116, 'name': 'Closest Distance'},
        {'driver': 'GV4', 'value': 0, 'uom': 25, 'name': 'Closest Type'},
        {'driver': 'GV5', 'value': sd.NONE_MINUTES, 'uom': 45, 'name': 'Closest Minutes Ago'},
        {'driver': 'GV6', 'value': 0, 'uom': 25, 'name': 'Town'},
        {'driver': 'GV7', 'value': NO_OUTLOOK, 'uom': 25, 'name': 'Risk Today'},
        {'driver': 'GV8', 'value': NO_OUTLOOK, 'uom': 25, 'name': 'Risk Tomorrow'},
    ]
    commands = {}


def show_places(ctl, now):
    miles, hail, wind = ctl._limits
    for number, place in ctl._places.items():
        node = ctl._nodes.get('place%d' % number)
        if node is None:
            continue
        keep = [r for r in place['reports'] if now - r['time'] <= ctl._hours * 3600 and r['dist'] <= ctl._radius]
        near = min(keep, key=lambda r: (r['dist'], -r['time'])) if keep else None
        close = any(qualifies(r, miles, hail, wind) for r in keep)
        node.setDriver('ST', 2 if close else (1 if keep else 0))
        node.setDriver('GV1', 1 if any(now - r['first'] < sd.NEW_FOR for r in keep) else 0)
        node.setDriver('GV2', len(keep))
        node.setDriver('GV3', near['dist'] if near else sd.NONE_MILES)
        node.setDriver('GV4', near['kind'] if near else 0)
        node.setDriver('GV5', max(0, int((now - near['time']) // 60)) if near else sd.NONE_MINUTES)
        wordbook.show(node, 'GV6', 'sd_text', place['town'])
        levels = ctl._risk.get('place%d' % number, [NO_OUTLOOK] * 3)
        node.setDriver('GV7', levels[0])
        node.setDriver('GV8', levels[1])


def place_nodes(ctl):
    """Add a node for each extra ZIP code and remove those no longer wanted."""
    added = False
    for number in (2, 3, 4, 5):
        address = 'place%d' % number
        if number in ctl._places and address not in ctl._nodes:
            ctl._nodes[address] = Place(ctl.poly, ctl.address, address, 'Place %d' % number)
            ctl.poly.addNode(ctl._nodes[address])
            added = True
        elif number not in ctl._places and ctl.poly.getNode(address):
            ctl.poly.delNode(address)
            ctl._nodes.pop(address, None)
    if added:
        time.sleep(3)


# ---------------------------------------------------------------- history
HISTORY = 'https://mesonet.agron.iastate.edu/geojson/lsr.geojson?states=%s&sts=%s&ets=%s'
FULL = 10000
LINES = ('GV7', 'GV8', 'GV9', 'GV10', 'GV11', 'GV12')
NO_DAYS = 9999


class History(udi_interface.Node):
    id = 'history'
    drivers = [
        {'driver': 'ST', 'value': 0, 'uom': 25, 'name': 'Past Year'},
        {'driver': 'GV1', 'value': 0, 'uom': 56, 'name': 'Hail Reports'},
        {'driver': 'GV2', 'value': 0, 'uom': 56, 'name': 'Wind Damage Reports'},
        {'driver': 'GV3', 'value': 0, 'uom': 56, 'name': 'Tornado Reports'},
        {'driver': 'GV4', 'value': 0, 'uom': 105, 'name': 'Largest Hail'},
        {'driver': 'GV5', 'value': NO_DAYS, 'uom': 10, 'name': 'Days Since Hail'},
        {'driver': 'GV6', 'value': NO_DAYS, 'uom': 10, 'name': 'Days Since Wind Damage'},
    ] + [{'driver': d, 'value': 0, 'uom': 25, 'name': 'Report %d' % i} for i, d in enumerate(LINES, 1)]
    commands = {}


def stamp(seconds):
    return time.strftime('%Y-%m-%dT%H:%MZ', time.gmtime(seconds))


def read_span(states, start, end, here, radius):
    text = sd.fetch(HISTORY % (','.join(states), stamp(start), stamp(end)), 90)
    # the service stops at 10000 records, so ask again in halves
    if len(json.loads(text)['features']) >= FULL and end - start > 2 * 86400:
        middle = (start + end) / 2
        return read_span(states, start, middle, here, radius) + read_span(states, middle, end, here, radius)
    return [r for r in sd.parse(text, here, radius, False) if r['kind'] in (1, 2, 3)]


def update_history(ctl, here, states, radius):
    """Once a day: the whole year the first time, then only the last 45 days."""
    now = time.time()
    want = [round(here[0], 3), round(here[1], 3), radius, sorted(states)]
    book = load(ctl, 'history.json', {})
    full = book.get('for') != want
    if not full and now - book.get('fetched', 0) < 86400:
        ctl._history = book['reports']
        return
    found = {} if full else {r['key']: r for r in book['reports']}
    start = now - (366 if full else 45) * 86400
    while start < now:
        end = min(start + 30 * 86400, now + 3600)
        for r in read_span(states, start, end, here, radius):
            found[r['key']] = r
        start = end
    reports = sorted((r for r in found.values() if now - r['time'] <= 366 * 86400),
                     key=lambda r: -r['time'])
    save(ctl, 'history.json', {'for': want, 'fetched': now, 'reports': reports})
    ctl._history = reports


def history_thread(ctl, here, states, radius):
    if not ctl._history_busy.acquire(False):
        return
    try:
        update_history(ctl, here, states, radius)
        sd.draw(ctl)
    except Exception as ex:
        LOGGER.warning('Storm Damage: cannot read the storm history: %s', ex)
    finally:
        ctl._history_busy.release()


COMPASS = ('', 'N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW')


def line(r):
    day = time.strftime('%b %d %Y', time.localtime(r['time']))
    if r['kind'] == 2:
        what = 'Hail %g in' % r['hail']
    elif r['kind'] == 1:
        what = 'Tornado'
    else:
        what = 'Wind damage' + (' %d mph' % r['wind'] if r['wind'] else '')
    return '%s: %s, %d mi %s, %s' % (day, what, r['dist'], COMPASS[r['dir']], r['place'])


def show_history(ctl, now):
    if ctl._history is None:
        return
    node = ctl._nodes['hist']
    reports = ctl._history
    by_kind = {k: [r for r in reports if r['kind'] == k] for k in (1, 2, 3)}
    node.setDriver('ST', 1 if reports else 0)
    node.setDriver('GV1', len(by_kind[2]))
    node.setDriver('GV2', len(by_kind[3]))
    node.setDriver('GV3', len(by_kind[1]))
    node.setDriver('GV4', max((r['hail'] for r in by_kind[2]), default=0))
    for driver, kind in (('GV5', 2), ('GV6', 3)):
        rows = by_kind[kind]
        node.setDriver(driver, int((now - max(r['time'] for r in rows)) // 86400) if rows else NO_DAYS)
    # one line per day and type, so one storm does not fill all six boxes
    picked, seen = [], set()
    for r in sorted(reports, key=lambda r: -r['time']):
        key = (time.strftime('%Y%m%d', time.localtime(r['time'])), r['kind'])
        if key not in seen:
            seen.add(key)
            picked.append(r)
    texts = [line(r) for r in picked[:len(LINES)]]
    wordbook.prepare(node.poly, 'sd_text', texts)
    for driver, text in zip(LINES, texts + [''] * len(LINES)):
        wordbook.show(node, driver, 'sd_text', text)


# ---------------------------------------------------------------- files
def load(ctl, name, default):
    try:
        with open(os.path.join(ctl.persist_dir, name)) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save(ctl, name, data):
    try:
        with open(os.path.join(ctl.persist_dir, name), 'w') as f:
            json.dump(data, f)
    except OSError as ex:
        LOGGER.warning('Storm Damage: %s not saved: %s', name, ex)


# ---------------------------------------------------------------- setup
def setup(ctl):
    ctl._risk = {}
    ctl._chances = [None, None, None]
    ctl._risk_time = 0
    ctl._risk_for = None
    ctl._places = {}
    ctl._property = None
    ctl._close = []
    ctl._limits = (5, 1.0, 58)
    ctl._radius = 25
    ctl._history = None
    ctl._history_busy = threading.Lock()
    for day, name in enumerate(OUTLOOK_NAMES, 1):
        address = 'outlk%d' % day
        ctl._nodes[address] = (Outlook if day < 3 else Outlook3)(ctl.poly, ctl.address, address, name)
    ctl._nodes['prop'] = Property(ctl.poly, ctl.address, 'prop', 'Property Check')
    ctl._nodes['prop'].controller = ctl
    ctl._nodes['hist'] = History(ctl.poly, ctl.address, 'hist', 'Storm History')


def draw(ctl, now, testing):
    show_outlook(ctl)
    test = dict(sd.test_report(ctl._test_until - 300), dist=1) if testing else None
    show_property(ctl, test or ctl._property, now)
    show_places(ctl, now)
    show_history(ctl, now)
