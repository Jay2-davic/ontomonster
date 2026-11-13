import sys
sys.path.insert(0, 'src')
from ontomonster.project_io import import_project_from_text
import json

text = open('document_metadata.ttl', encoding='utf-8').read()
result = import_project_from_text(text)

terms = result['terms']
classes = [t for t in terms if any(c['pred'] == 'rdf:type' and 'Class' in c['val'] for c in t['children'])]
props = [t for t in terms if any(c['pred'] == 'rdf:type' and 'Property' in c['val'] for c in t['children'])]

print(f'Total terms imported: {len(terms)}')
print(f'Classes: {len(classes)} ({", ".join(t["name"] for t in classes)})')
print(f'Properties: {len(props)}')
print(f'\nProperty names:')
for p in props:
    print(f'  - {p["name"]}')

print(f'\n=== Sample property (hasTitle) ===')
ht = [t for t in terms if t['name'] == 'hasTitle'][0]
print(json.dumps(ht, indent=2))

print(f'\n=== Verification ===')
# Check that each property has domain and range
for p in props:
    has_domain = any(c['pred'] == 'rdfs:domain' for c in p['children'])
    has_range = any(c['pred'] == 'rdfs:range' for c in p['children'])
    domain_val = next((c['val'] for c in p['children'] if c['pred'] == 'rdfs:domain'), None)
    range_val = next((c['val'] for c in p['children'] if c['pred'] == 'rdfs:range'), None)
    print(f"{p['name']}: domain={domain_val}, range={range_val}")

print('\n✓ Import successful!')
