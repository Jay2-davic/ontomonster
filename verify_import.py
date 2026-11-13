#!/usr/bin/env python3
"""Verification script to test if import button routing is working correctly.

Run this to verify the server is serving the latest code with cache-busting headers.
"""
import sys
import requests
from pathlib import Path


def check_server():
    """Check if server is running and serving correct headers."""
    url = "http://127.0.0.1:8000"

    print("🔍 Checking OntoMonster server...\n")

    try:
        response = requests.get(url, timeout=5)

        print(f"✓ Server is running at {url}")
        print(f"  Status code: {response.status_code}")
        print()

        # Check cache headers
        print("📋 Cache-Control Headers:")
        headers_to_check = [
            "cache-control",
            "pragma",
            "expires"
        ]

        all_good = True
        for header in headers_to_check:
            value = response.headers.get(header, "NOT SET")
            if value == "NOT SET":
                print(f"  ❌ {header}: {value}")
                all_good = False
            else:
                print(f"  ✓ {header}: {value}")

        print()

        # Check HTML content for meta tags
        content = response.text
        meta_tags = [
            'Cache-Control" content="no-cache',
            'Pragma" content="no-cache',
            'Expires" content="0'
        ]

        print("📄 HTML Meta Tags:")
        for tag in meta_tags:
            if tag in content:
                print(f"  ✓ Found: <meta ... {tag} ...>")
            else:
                print(f"  ❌ Missing: <meta ... {tag} ...>")
                all_good = False

        print()

        # Check for import button code
        if 'Import Ontology: routing to workspace via importViaBackend' in content:
            print("✓ Import button routing code is present")
        else:
            print("❌ Import button routing code NOT FOUND")
            all_good = False

        print()

        if all_good:
            print("✅ ALL CHECKS PASSED - Server is configured correctly!")
            print()
            print("Next steps:")
            print("1. Hard refresh your browser: Ctrl+Shift+R (or Cmd+Shift+R on Mac)")
            print("2. Open DevTools Console (F12)")
            print("3. Test the Import Ontology button")
            print("4. Check console for 'Import Ontology: routing to workspace' message")
            return 0
        else:
            print("❌ SOME CHECKS FAILED")
            print()
            print("The server may need to be restarted to pick up the changes.")
            print("Run: uvicorn ontomonster.app:app --reload")
            return 1

    except requests.exceptions.ConnectionError:
        print(f"❌ Cannot connect to {url}")
        print()
        print("Is the server running?")
        print("Start it with: uvicorn ontomonster.app:app --reload")
        return 1
    except Exception as e:
        print(f"❌ Error: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(check_server())
