#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Test the import endpoint with document_metadata.ttl."""

import json
import requests
from pathlib import Path

# Read test file.
test_file = Path.home() / "Desktop" / "document_metadata.ttl"
if not test_file.exists():
    print(f"Test file not found: {test_file}")
    exit(1)

content = test_file.read_text(encoding="utf-8")

# Call import endpoint.
url = "http://localhost:8000/api/import"
payload = {"filename": "document_metadata.ttl", "text": content}

try:
    response = requests.post(url, json=payload)
    print(f"Status: {response.status_code}")

    if response.status_code == 200:
        data = response.json()
        if "error" in data:
            print(f"Error: {data['error']}")
        else:
            print(f"Success! Imported {len(data.get('terms', []))} terms")
            print(f"Prefix: {data.get('prefix', 'N/A')}")
            print(f"IRI: {data.get('iri', 'N/A')}")

            # Show first few term names.
            if data.get("terms"):
                print("\nFirst 5 terms:")
                for term in data["terms"][:5]:
                    print(f"  - {term.get('name', 'unnamed')}")
    else:
        print(f"Error response: {response.text}")

except Exception as e:
    print(f"Request failed: {e}")
