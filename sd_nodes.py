"""Storm Damage: National Weather Service Local Storm Reports (read through the
Iowa Environmental Mesonet) and nodes."""
import calendar
import json
import math
import os
import re
import threading
import time
import urllib.parse
import urllib.request

import udi_interface

import wordbook

LOGGER = udi_interface.LOGGER
LOCK = threading.RLock()
FEED = 'https://mesonet.agron.iastate.edu/geojson/lsr.geojson?states=%s&hours=%d'
ZIP_URL = 'https://api.zippopotam.us/us/%s'
ADDRESS_URL = ('https://geocoding.geo.census.gov/geocoder/locations/onelineaddress'
               '?benchmark=Public_AR_Current&format=json&address=%s')
AGENT = 'eisy-storm-damage'
NONE_MILES = 999
NONE_MINUTES = 100000
NEW_FOR = 1800
LATE_LIMIT = 21600
NEAR_STATES = (
    'AL:FL,GA,MS,TN AK: AZ:CA,CO,NV,NM,UT AR:LA,MO,MS,OK,TN,TX CA:AZ,NV,OR CO:AZ,KS,NE,NM,OK,UT,WY CT:MA,NY,RI '
    'DE:MD,NJ,PA DC:MD,VA FL:AL,GA GA:AL,FL,NC,SC,TN HI: ID:MT,NV,OR,UT,WA,WY IL:IA,IN,KY,MO,WI IN:IL,KY,MI,OH '
    'IA:IL,MN,MO,NE,SD,WI KS:CO,MO,NE,OK KY:IL,IN,MO,OH,TN,VA,WV LA:AR,MS,TX ME:NH MD:DC,DE,PA,VA,WV '
    'MA:CT,NH,NY,RI,VT MI:IN,OH,WI MN:IA,ND,SD,WI MS:AL,AR,LA,TN MO:AR,IA,IL,KS,KY,NE,OK,TN MT:ID,ND,SD,WY '
    'NE:CO,IA,KS,MO,SD,WY NV:AZ,CA,ID,OR,UT NH:MA,ME,VT NJ:DE,NY,PA NM:AZ,CO,OK,TX,UT NY:CT,MA,NJ,PA,VT '
    'NC:GA,SC,TN,VA ND:MN,MT,SD OH:IN,KY,MI,PA,WV OK:AR,CO,KS,MO,NM,TX OR:CA,ID,NV,WA PA:DE,MD,NJ,NY,OH,WV '
    'RI:CT,MA SC:GA,NC SD:IA,MN,MT,ND,NE,WY TN:AL,AR,GA,KY,MO,MS,NC,VA TX:AR,LA,NM,OK UT:AZ,CO,ID,NM,NV,WY '
    'VT:MA,NH,NY VA:DC,KY,MD,NC,TN,WV WA:ID,OR WV:KY,MD,OH,PA,VA WI:IA,IL,MI,MN WY:CO,ID,MT,NE,SD,UT PR: VI:')


def fetch(url, timeout=40):
    req = urllib.request.Request(url, headers={'User-Agent': AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read(12000000).decode('utf-8', 'replace')


def miles(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 3958.8 * 2 * math.asin(min(1.0, math.sqrt(h)))


def compass(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    y = math.sin(lon2 - lon1) * math.cos(lat2)
    x = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(lon2 - lon1)
    return int((math.degrees(math.atan2(y, x)) % 360 + 22.5) // 45) % 8 + 1


def kind_of(text, totals):
    """Report type number, or None for a report that is not listed."""
    t = str(text or '').upper()
    if t.startswith('MARINE') or t == 'RAIN':
        return None
    if t == 'TORNADO':
        return 1
    if t == 'HAIL':
        return 2
    if 'WND DMG' in t:
        return 3
    if t == 'LIGHTNING':
        return 4
    if 'FLOOD' in t:
        return 5
    if t == 'SNOW':
        return 6 if totals else None
    if any(w in t for w in ('ICE', 'SLEET', 'FREEZING', 'SNOW', 'BLIZZARD')):
        return 6
    if 'WND' in t or 'WIND' in t:
        return 7
    return 8


def parse(text, here, radius, totals):
    out = []
    for f in json.loads(text)['features']:
        try:
            p = f['properties']
            kind = kind_of(p.get('typetext'), totals)
            if kind is None:
                continue
            pos = (float(p['lat']), float(p['lon']))
            dist = miles(here, pos)
            if dist > radius:
                continue
            when = calendar.timegm(time.strptime(p['valid'], '%Y-%m-%dT%H:%M:%SZ'))
            try:
                size = float(p.get('magf') or p.get('magnitude') or 0)
            except ValueError:
                size = 0.0
            unit = str(p.get('unit') or '').upper()
            mph = size if 'MPH' in unit else (size * 1.15078 if unit.startswith('K') else 0)
            place = '%s, %s %s' % (p.get('city') or '', p.get('county') or '', p.get('st') or '')
            out.append({'key': '%s|%s|%s|%s' % (p['valid'], p['lat'], p['lon'], p.get('typetext')),
                        'kind': kind, 'time': when, 'dist': int(round(dist)), 'dir': compass(here, pos),
                        'hail': round(size, 2) if kind == 2 else 0, 'wind': int(round(mph)),
                        'place': place.strip(' ,'),
                        'details': str(p.get('remark') or p.get('typetext') or '').strip()})
        except (KeyError, TypeError, ValueError) as ex:
            LOGGER.warning('Storm Damage: skipped a record: %s', ex)
    return out


def mark_seen(seen, reports, now, first_run):
    for r in reports:
        if r['key'] not in seen:
            seen[r['key']] = [0 if first_run or now - r['time'] > LATE_LIMIT else now, r['time']]
        r['first'] = seen[r['key']][0]
    for k in [k for k, s in seen.items() if now - s[1] > 4 * 86400]:
        del seen[k]


# long remarks are spread over several boxes, cut between words
DETAIL_BOXES = ('GV7', 'GV8', 'GV9', 'GV10')
BOX = 100


def pieces(text, count, size=BOX):
    text, out = ' '.join(str(text or '').split()), []
    while text and len(out) < count:
        if len(text) <= size:
            out.append(text)
            text = ''
            break
        cut = text.rfind(' ', 0, size + 1)
        cut = cut if cut > 0 else size
        out.append(text[:cut])
        text = text[cut:].lstrip()
    if text and out:
        out[-1] = out[-1][:size - 4] + ' ...'
    return out + [''] * (count - len(out))


class Report(udi_interface.Node):
    id = 'report'
    drivers = [
        {'driver': 'ST', 'value': 0, 'uom': 25, 'name': 'Report'},
        {'driver': 'GV1', 'value': NONE_MILES, 'uom': 116, 'name': 'Distance'},
        {'driver': 'GV2', 'value': 0, 'uom': 25, 'name': 'Direction From You'},
        {'driver': 'GV3', 'value': NONE_MINUTES, 'uom': 45, 'name': 'Minutes Ago'},
        {'driver': 'GV4', 'value': 0, 'uom': 105, 'name': 'Hail Size'},
        {'driver': 'GV5', 'value': 0, 'uom': 48, 'name': 'Wind Speed'},
        {'driver': 'GV6', 'value': 0, 'uom': 25, 'name': 'Place'},
        {'driver': 'GV7', 'value': 0, 'uom': 25, 'name': 'Details 1'},
        {'driver': 'GV8', 'value': 0, 'uom': 25, 'name': 'Details 2'},
        {'driver': 'GV9', 'value': 0, 'uom': 25, 'name': 'Details 3'},
        {'driver': 'GV10', 'value': 0, 'uom': 25, 'name': 'Details 4'},
    ]
    commands = {}


class Summary(udi_interface.Node):
    id = 'summary'
    drivers = [{'driver': 'ST', 'value': 0, 'uom': 25, 'name': 'Area'}] + [
        {'driver': 'GV%d' % i, 'value': 0, 'uom': 56, 'name': 'Count %d' % i} for i in range(1, 8)]
    commands = {}


def show(node, r, now):
    r = r or {}
    node.setDriver('ST', r.get('kind', 0))
    node.setDriver('GV1', r.get('dist', NONE_MILES))
    node.setDriver('GV2', r.get('dir', 0))
    node.setDriver('GV3', max(0, min(NONE_MINUTES - 1, int((now - r['time']) // 60))) if r else NONE_MINUTES)
    node.setDriver('GV4', r.get('hail', 0))
    node.setDriver('GV5', r.get('wind', 0))
    wordbook.show(node, 'GV6', 'sd_text', r.get('place', ''))
    for driver, text in zip(DETAIL_BOXES, pieces(r.get('details'), len(DETAIL_BOXES))):
        wordbook.show(node, driver, 'sd_text', text)


def test_report(started):
    return {'kind': 3, 'time': started, 'dist': 2, 'dir': 1, 'hail': 0, 'wind': 0,
            'place': 'TEST place', 'details': 'TEST: tree down, not real', 'first': started}


def draw(ctl):
    if not getattr(ctl, '_ready', False):
        return
    with LOCK:
        now = time.time()
        testing = now < ctl._test_until
        import sd_extra
        if ctl._reports is None:
            if testing:
                show(ctl._nodes['newr'], test_report(ctl._test_until - 300), now)
                sd_extra.show_property(ctl, dict(test_report(ctl._test_until - 300), dist=1), now)
            return
        keep = [r for r in ctl._reports if now - r['time'] <= ctl._hours * 3600 and r['dist'] <= ctl._radius]
        new = [r for r in keep if now - r['first'] < NEW_FOR]
        top = min(new, key=lambda r: (r['dist'], -r['time'])) if new else None
        show(ctl._nodes['newr'], test_report(ctl._test_until - 300) if testing else top, now)
        show(ctl._nodes['latest'], max(keep, key=lambda r: r['time']) if keep else None, now)
        show(ctl._nodes['near'], min(keep, key=lambda r: (r['dist'], -r['time'])) if keep else None, now)
        total = ctl._nodes['total']
        total.setDriver('ST', 1 if keep else 0)
        total.setDriver('GV1', len(keep))
        for driver, kind in (('GV2', 3), ('GV3', 2), ('GV4', 4), ('GV5', 5), ('GV6', 1), ('GV7', 6)):
            total.setDriver(driver, sum(1 for r in keep if r['kind'] == kind))
        sd_extra.draw(ctl, now, testing)


def notice(ctl, text):
    ctl._note = text
    wanted = {}
    if text:
        wanted['sd'] = text
    if not str((getattr(ctl, '_params', {}) or {}).get('address') or '').strip():
        wanted['address'] = '<b>Storm Damage: type in your street address</b><br>Open Configuration, type your street address in <b>address</b> (for example 100 Main St, Springfield, IL) and press Save Changes. This message goes away when you do.'
    if wanted == getattr(ctl, '_notices', None):
        return
    ctl._notices = wanted
    try:
        ctl.poly.Notices.clear()
        for key, value in wanted.items():
            ctl.poly.Notices[key] = value
    except Exception as ex:
        LOGGER.warning('Storm Damage: notice failed: %s', ex)


def node_refresh(ctl):
    """Developer switch in persist/: 0 removes the added nodes on this start, 2 adds them fresh."""
    path = os.path.join(ctl.persist_dir, 'dev_node_refresh.json')
    try:
        with open(path) as f:
            state = json.load(f)['node_refresh']
    except (OSError, ValueError, KeyError):
        state = None
    if state == 0:
        for address in ('newr', 'latest', 'near', 'total', 'outlk1', 'outlk2', 'outlk3', 'prop', 'hist',
                        'place2', 'place3', 'place4', 'place5'):
            if ctl.poly.getNode(address):
                ctl.poly.delNode(address)
    if state != 1:
        try:
            with open(path, 'w') as f:
                json.dump({'node_refresh': 2 if state == 0 else 1}, f)
        except OSError as ex:
            LOGGER.warning('Storm Damage: %s', ex)
    return state == 0


def setup(ctl):
    # the settings page crashes on an empty {} here; it needs a list
    try:
        ctl.poly.send({'set': [{'key': 'customtypedparams', 'value': []}]}, 'custom')
    except Exception as ex:
        LOGGER.warning('Settings record not fixed: %s', ex)
    ctl._note = None
    ctl._last = 0
    ctl._fails = 0
    ctl._test_until = 0
    ctl._reports = None
    ctl._hours = 24
    ctl._nodes = {}
    notice(ctl, '')
    if node_refresh(ctl):
        return
    ctl._nodes['newr'] = Report(ctl.poly, ctl.address, 'newr', 'New Damage')
    ctl._nodes['latest'] = Report(ctl.poly, ctl.address, 'latest', 'Latest Damage')
    ctl._nodes['near'] = Report(ctl.poly, ctl.address, 'near', 'Closest Damage')
    ctl._nodes['total'] = Summary(ctl.poly, ctl.address, 'total', 'Damage Summary')
    import sd_extra
    sd_extra.setup(ctl)
    for node in ctl._nodes.values():
        ctl.poly.addNode(node)
    time.sleep(3)
    ctl._ready = True


def number(value, default, low, high):
    try:
        return min(high, max(low, float(value)))
    except (TypeError, ValueError):
        return default


def find_address(ctl, address):
    """Position and state of a street address (US Census), remembered once found."""
    path = os.path.join(ctl.persist_dir, 'address.json')
    try:
        with open(path) as f:
            place = json.load(f)
    except (OSError, ValueError):
        place = {}
    if place.get('address') != address:
        reply = json.loads(fetch(ADDRESS_URL % urllib.parse.quote(address)))
        matches = reply['result']['addressMatches']
        if not matches:
            return None
        found = matches[0]
        place = {'address': address, 'lat': float(found['coordinates']['y']),
                 'lon': float(found['coordinates']['x']), 'state': found['addressComponents']['state']}
        with open(path, 'w') as f:
            json.dump(place, f)
    return place


def location(ctl, params):
    """(position, state or '')"""
    lat, lon = str(params.get('latitude') or '').strip(), str(params.get('longitude') or '').strip()
    zip_code = str(params.get('zip_code') or '').strip()[:5]
    place = {}
    ctl._warn = ''
    address = ' '.join(str(params.get('address') or '').split())
    if address and not (lat and lon):
        try:
            found = find_address(ctl, address)
            why = 'was not found'
        except Exception as ex:
            found, why = None, 'could not be looked up'
            LOGGER.warning('Storm Damage: address lookup failed: %s', type(ex).__name__)
        if found:
            return (found['lat'], found['lon']), found['state']
        if not re.fullmatch(r'\d{5}', zip_code):
            raise ValueError('your address %s; check it or enter a zip_code' % why)
        ctl._warn = 'Storm Damage: your address %s, so the ZIP code is being used. Include street, town and state.' % why
    if re.fullmatch(r'\d{5}', zip_code):
        path = os.path.join(ctl.persist_dir, 'location.json')
        try:
            with open(path) as f:
                place = json.load(f)
        except (OSError, ValueError):
            place = {}
        if place.get('zip') != zip_code:
            found = json.loads(fetch(ZIP_URL % zip_code))['places'][0]
            place = {'zip': zip_code, 'lat': float(found['latitude']), 'lon': float(found['longitude']),
                     'state': found['state abbreviation']}
            with open(path, 'w') as f:
                json.dump(place, f)
    if lat or lon:
        return (float(lat), float(lon)), place.get('state', '')
    if not place:
        raise ValueError('enter your address or 5 digit zip_code in the settings')
    return (place['lat'], place['lon']), place['state']


def states_for(params, state):
    given = re.findall(r'[A-Z]{2}', str(params.get('states') or '').upper())
    if given:
        return given
    if not state:
        raise ValueError('enter states in the settings, for example VA,MD')
    near = dict(item.split(':') for item in NEAR_STATES.split())
    return [state] + [s for s in near.get(state, '').split(',') if s]


def refresh_now(ctl):
    if not getattr(ctl, '_ready', False):
        return
    with LOCK:
        ctl._last = time.time()
        params = getattr(ctl, '_params', {}) or {}
        try:
            here, state = location(ctl, params)
            states = states_for(params, state)
        except Exception as ex:
            ctl._fails += 1
            ctl.setDriver('ST', 0)
            notice(ctl, 'Storm Damage cannot find your location: %s.' % ex)
            return
        import sd_extra
        ctl._hours = int(number(params.get('hours'), 24, 1, 72))
        radius = number(params.get('radius_miles'), 25, 1, 300)
        limits = (number(params.get('property_miles'), 5, 1, 50),
                  number(params.get('property_hail_inches'), 1.0, 0.25, 6),
                  number(params.get('property_wind_mph'), 58, 30, 200))
        totals = str(params.get('rain_snow_totals') or '').strip().lower() in ('true', 'yes', '1')
        places = extra_places(ctl, params)
        wanted = list(states)
        for place in places.values():
            wanted += [s for s in states_for({}, place['state']) if s not in wanted]
        ctl._radius, ctl._limits = radius, limits
        ctl._places = places
        for place in places.values():
            place.setdefault('reports', [])
        sd_extra.place_nodes(ctl)
        where = dict([('home', here)] + [('place%d' % n, p['pos']) for n, p in places.items()])
        if ctl._risk_for != where or time.time() - ctl._risk_time >= sd_extra.OUTLOOK_EVERY:
            ctl._risk, ctl._chances = sd_extra.risks(where)
            ctl._risk_for, ctl._risk_time = where, time.time()
        history_miles = number(params.get('history_miles'), 10, 1, 50)
        threading.Thread(target=sd_extra.history_thread, args=(ctl, here, states, history_miles), daemon=True).start()
        try:
            text = fetch(FEED % (','.join(wanted), ctl._hours))
            reports = parse(text, here, max(radius, limits[0]), totals)
            for place in places.values():
                place['reports'] = parse(text, place['pos'], max(radius, limits[0]), totals)
        except Exception as ex:
            ctl._fails += 1
            LOGGER.warning('Storm Damage: cannot read the storm reports: %s', ex)
            ctl.setDriver('ST', 0)
            if ctl._fails >= 3:
                notice(ctl, 'Storm Damage cannot read the storm reports. Values may be old.')
            draw(ctl)
            return
        path = os.path.join(ctl.persist_dir, 'seen.json')
        try:
            with open(path) as f:
                seen, first_run = json.load(f), False
        except (OSError, ValueError):
            seen, first_run = {}, True
        now = time.time()
        for group in [reports] + [p['reports'] for p in places.values()]:
            mark_seen(seen, group, now, first_run)
        try:
            with open(path, 'w') as f:
                json.dump(seen, f)
        except OSError as ex:
            LOGGER.warning('Storm Damage: %s', ex)
        sd_extra.update_property(ctl, reports, *limits)
        ctl._reports = reports
        ctl._fails = 0
        ctl.setDriver('ST', 1)
        notice(ctl, getattr(ctl, '_warn', ''))
        draw(ctl)


def extra_places(ctl, params):
    """{number: place} for zip_code_2 to zip_code_5."""
    path = os.path.join(ctl.persist_dir, 'places.json')
    try:
        with open(path) as f:
            known = json.load(f)
    except (OSError, ValueError):
        known = {}
    out = {}
    for number_ in (2, 3, 4, 5):
        zip_code = str(params.get('zip_code_%d' % number_) or '').strip()[:5]
        if not re.fullmatch(r'\d{5}', zip_code):
            continue
        try:
            if zip_code not in known:
                found = json.loads(fetch(ZIP_URL % zip_code))['places'][0]
                known[zip_code] = {'town': '%s %s' % (found['place name'], found['state abbreviation']),
                                   'state': found['state abbreviation'],
                                   'pos': [float(found['latitude']), float(found['longitude'])]}
            out[number_] = dict(known[zip_code], pos=tuple(known[zip_code]['pos']))
        except Exception as ex:
            LOGGER.warning('Storm Damage: cannot find zip_code_%d: %s', number_, ex)
    try:
        with open(path, 'w') as f:
            json.dump(known, f)
    except OSError as ex:
        LOGGER.warning('Storm Damage: %s', ex)
    return out
