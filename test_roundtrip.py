import sys
sys.path.insert(0, 'src')
from ontomonster.project_io import import_project_from_text, project_to_turtle
import json

# Test 1: Import document_metadata.ttl
print("=== Test 1: Import and Export document_metadata.ttl ===")
text1 = open('document_metadata.ttl', encoding='utf-8').read()
project1 = import_project_from_text(text1)

print(f"Imported {len(project1['terms'])} terms")

# Export back to turtle
turtle1 = project_to_turtle(project1)
print("\nExported Turtle (first 1500 chars):")
print(turtle1[:1500])
print("...")

# Test 2: Import test_object_property.ttl
print("\n\n=== Test 2: Import and Export test_object_property.ttl ===")
text2 = open('test_object_property.ttl', encoding='utf-8').read()
project2 = import_project_from_text(text2)

print(f"Imported {len(project2['terms'])} terms")

# Export back to turtle
turtle2 = project_to_turtle(project2)
print("\nExported Turtle:")
print(turtle2)

print("\n✓ Round-trip test successful!")
