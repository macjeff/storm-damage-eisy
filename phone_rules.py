"""Which node values send a phone or Alexa alert."""
TITLE = 'Storm Damage'
QUIET = ('risk', 'damage', 'places')
# (nodedef, driver, label, bad values or 'count' or 'new', words, good values)
RULES = [
    ('property', 'ST', 'property', {1}, {1: 'may be damaged, check it', 0: 'all clear'}, (0,)),
    ('outlook', 'ST', 'risk', {3, 4, 5, 6}, {3: 'slight', 4: 'enhanced', 5: 'moderate', 6: 'high'}, (0, 1, 2)),
    ('summary', 'ST', 'damage', {1}, {1: 'reported in your area'}, (0,)),
    ('place', 'ST', 'places', {1, 2}, {1: 'damage reported', 2: 'damage reported close by'}, (0,)),
]
