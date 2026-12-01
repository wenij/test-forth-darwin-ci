"""Diagnostic event sets for the two SHA-bound v13 loop bodies."""
import os

STUDY = os.environ.get('IFORTH_MODEL_SCOPE', 'traffic')
if STUDY not in ('traffic', 'observable', 'cfg'):
    raise ValueError(f'unrecognized loop model {STUDY!r}')

# Offsets refer to the original source event IDs. events.json maps these to
# Darwin PCs and physical_model.py authenticates both complete Darwin bodies.
DATA_ONLY = {
    'bubble': (0x2fc,0x310,0x36c,0x37c,0x3b8,0x3cc),
    'sieve': (0x3b0,0x3cc,0x3d0,0x3d8,0x450,0x454,0x45c,0x4a4,0x4b8),
}
THROUGH_RETURN = {'bubble': (0x300,), 'sieve': (0x3f4,0x424)}
THROUGH_BRANCH = {
    "bubble": (),
    "sieve": (0x46c,),
}
THROUGH_DISJOINT_ACCESS = {
    "bubble": (0x300,0x328,0x330,0x334,0x360,0x364,0x370,0x374,0x388,),
    "sieve": (0x3bc,0x3f4,0x424,0x464,0x4a8,),
}
RULES = ('full','data','scoped','repeat') if STUDY=='observable' else ('full','four','moves','minimum')

if STUDY=='cfg':
    RULES=('full','linear','cfg','owned')

def bind_events(events):
    if STUDY in ('observable','cfg'):
        for word, records in events.items():
            for record in records.values():
                record['kind']='required'
            groups=[('four',DATA_ONLY),('moves',THROUGH_RETURN)] if STUDY=='observable' else [
                ('four',DATA_ONLY),('moves',THROUGH_BRANCH),('arithmetic',THROUGH_DISJOINT_ACCESS)]
            for bit, group in groups:
                for pc in group[word]:
                    item=records[str(pc)]
                    assert item['base']=='x27' and not item['load'] and item['kind']=='required'
                    item['kind']=bit
    return events
