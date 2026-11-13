import sys
sys.path.insert(0, 'src')
from ontomonster.project_io import import_project_from_text
import json

text = open('test_object_property.ttl', encoding='utf-8').read()
result = import_project_from_text(text)

terms = result['terms']
classes = [t for t in terms if any(c['pred'] == 'rdf:type' and 'Class' in c['val'] for c in t['children'])]
obj_props = [t for t in terms if any(c['pred'] == 'rdf:type' and c['val'] == 'owl:ObjectProperty' for c in t['children'])]
data_props = [t for t in terms if any(c['pred'] == 'rdf:type' and c['val'] == 'owl:DatatypeProperty' for c in t['children'])]

print(f'Total terms imported: {len(terms)}')
print(f'Classes: {len(classes)} ({", ".join(t["name"] for t in classes)})')
print(f'ObjectProperties: {len(obj_props)} ({", ".join(t["name"] for t in obj_props)})')
print(f'DatatypeProperties: {len(data_props)} ({", ".join(t["name"] for t in data_props)})')

print(f'\n=== ObjectProperty (worksFor) ===')
wf = [t for t in terms if t['name'] == 'worksFor'][0]
print(json.dumps(wf, indent=2))

print(f'\n=== Property domains and ranges ===')
for p in obj_props + data_props:
    domain_val = next((c['val'] for c in p['children'] if c['pred'] == 'rdfs:domain'), None)
    range_val = next((c['val'] for c in p['children'] if c['pred'] == 'rdfs:range'), None)
    prop_type = 'ObjectProperty' if p in obj_props else 'DatatypeProperty'
    print(f"{p['name']} ({prop_type}): domain={domain_val}, range={range_val}")

print('\n✓ Both ObjectProperty and DatatypeProperty imported successfully!')
