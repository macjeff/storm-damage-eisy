"""Which node values send a phone or Alexa alert."""
import re

TITLE = 'Storm Damage'
QUIET = ('risk', 'damage', 'places')
COMPASS = ('', 'N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW')
KINDS = {1: 'tornado', 2: 'hail', 3: 'wind damage', 4: 'lightning', 5: 'flooding', 6: 'snow or ice', 7: 'high wind', 8: 'storm report'}


def _words(r):
    """One report in a few words: what, how far, which way, where."""
    what = KINDS.get(r.get('kind'), 'storm report')
    if r.get('kind') == 2 and r.get('hail'):
        what = 'hail %g in' % r['hail']
    elif r.get('kind') == 7 and r.get('wind'):
        what = 'high wind %d mph' % r['wind']
    note = ' '.join(str(r.get('details') or '').split())
    if note.upper() in ('', 'TORNADO', 'HAIL', 'LIGHTNING', 'TSTM WND DMG', 'NON-TSTM WND DMG', 'TSTM WND GST', 'FLOOD', 'FLASH FLOOD', 'HEAVY SNOW'):
        note = ''
    note = re.split(r'(?<=[.!?])\s', note)[0].strip(' .')[:90].lower() if note else ''
    out = '%s: %s' % (what, note) if note and note.lower() != what else what
    return '%s, %d mi %s, %s' % (out, r.get('dist', 0), COMPASS[r.get('dir', 0)], r.get('place') or 'nearby')


def _reports(ctl, node):
    """The listed reports for the Damage Summary node or one of the extra place nodes, nearest first."""
    import time as _t
    try:
        if node.id == 'place':
            number = int(re.search(r'(\d)$', node.address).group(1))
            found = ctl._places[number]['reports']
        else:
            found = ctl._reports or []
        now = _t.time()
        keep = [r for r in found if now - r['time'] <= ctl._hours * 3600 and r['dist'] <= ctl._radius]
    except Exception:
        return None
    keep.sort(key=lambda r: (r['dist'], -r['time']))
    return [(r['key'], _words(r)) for r in keep]


LINE = {'damage': _reports, 'places': _reports}   # label: what the reports say, added to the alert
# (nodedef, driver, label, bad values or 'count' or 'new', words, good values)
RULES = [
    ('property', 'ST', 'property', {1}, {1: 'may be damaged, check it', 0: 'all clear'}, (0,)),
    ('outlook', 'ST', 'risk', {3, 4, 5, 6}, {3: 'slight', 4: 'enhanced', 5: 'moderate', 6: 'high'}, (0, 1, 2)),
    ('summary', 'ST', 'damage', {1}, {1: 'reported in your area'}, (0,)),
    ('place', 'ST', 'places', {1, 2}, {1: 'damage reported', 2: 'damage reported close by'}, (0,)),
]
