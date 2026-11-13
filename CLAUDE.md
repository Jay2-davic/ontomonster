# OntoMonster Development Guide

This file provides guidance for Claude and developers working on
OntoMonster.

## Project Overview

OntoMonster is a local ontology authoring tool that helps build
ontologies aligned with BFO and CCO. It provides autofill from
reference ontologies, consistency scanning, and validated export.

## Architecture

- **Backend**: FastAPI application (Python)
- **Frontend**: Static HTML/JavaScript served by FastAPI
- **Storage**: Local file system (Parquet for workspace state, OWL/TTL
  for exports)
- **Reference Cache**: Parsed reference ontologies stored in refcache/
  directory

## Code Standards

### Python Code Quality

- **PEP 8 Compliance**: Code lines max 79 characters, comments max 72
  characters
- **Logging**: Use structured logging with `logging.getLogger(
  "onto_monster")`. Never use `print()` for production code.
- **Exception Handling**: Prefer specific exceptions (ValueError,
  KeyError, FileNotFoundError) over bare `except Exception`. Document
  why broad handlers are needed when truly necessary.
- **Type Hints**: Use Python type hints for function signatures

### Documentation Standards

- **ASD-STE-100**: All user-facing documentation must follow
  ASD-STE-100 simplified technical English
- **Docstrings**: Use docstrings for all public functions and classes
- **Comments**: Explain why, not what. Code should be self-documenting.

## Configuration

### Environment Variables

OntoMonster uses environment variables for configuration. See
`.env.example` for all available options.

Key variables:

- `ONTO_MONSTER_LOG`: Log level (DEBUG, INFO, WARNING, ERROR).
  Default: INFO
- `ONTO_MONSTER_CORS_ORIGINS`: Comma-separated list of allowed CORS
  origins for production deployment

### CORS Configuration for Production

The application includes CORS middleware with secure defaults. For
local development, it allows `http://localhost:8000` and
`http://127.0.0.1:8000`.

**For production deployment:**

1. Set the `ONTO_MONSTER_CORS_ORIGINS` environment variable to your
   allowed origins:
   ```bash
   export ONTO_MONSTER_CORS_ORIGINS="https://example.com,https://www.example.com"
   ```

2. Or create a `.env` file (copy from `.env.example`):
   ```
   ONTO_MONSTER_CORS_ORIGINS=https://example.com,https://www.example.com
   ```

3. Never use wildcard (`*`) for CORS origins in production

**Security considerations:**

- Only add origins you control and trust
- Use HTTPS in production (https://, not http://)
- Include all subdomains that need access (www, api, etc.)
- Review CORS settings before each deployment

## API Standards

### Health Check Endpoints

The application provides standard health check endpoints:

- `GET /health`: Returns `{"status": "ok"}` if server is running
- `GET /ready`: Returns readiness status including refcache load state

Use these for:
- Container orchestration health checks
- Load balancer health probes
- Monitoring and alerting

### Error Responses

All API endpoints return structured error responses:

```json
{
  "error": "Human-readable error message",
  "detail": "Additional context (optional)",
  "code": "MACHINE_READABLE_CODE (optional)"
}
```

Common error codes:
- `PROJECT_CREATE_ERROR`: Failed to create project
- `PROJECT_OPEN_ERROR`: Failed to open project
- `NO_PROJECT`: No project is currently open
- `FILE_SYSTEM_ERROR`: File system operation failed

## Development Workflow

### Running Locally

```bash
# Install dependencies
pip install -e .

# Run the app
ontomonster

# Or with pixi
pixi install
pixi run ontomonster
```

### Testing Changes

1. Start the application: `ontomonster`
2. Open browser to http://localhost:8000
3. Test your changes
4. Check logs for errors

### Making Changes

1. Create feature branch from `main`
2. Make changes following code standards
3. Test locally
4. Update CHANGELOG.md
5. Commit with descriptive message
6. Create pull request

## Common Tasks

### Adding a New API Endpoint

1. Add route handler in `src/ontomonster/app.py`
2. Use structured error responses (`make_error_response()`)
3. Add logging for important operations
4. Document in docstring
5. Test with frontend

### Adding Environment Configuration

1. Add variable to `.env.example` with description
2. Read in code with `os.environ.get()`
3. Document in this file under Configuration
4. Test with different values

### Handling Exceptions

```python
# Good: Specific exceptions
try:
    file_path.read_text()
except FileNotFoundError:
    logger.error("File not found: %s", file_path)
except (OSError, IOError) as e:
    logger.error("File system error: %s", e)

# Acceptable: Broad handler with comment explaining why
try:
    linkml_generator.serialize()
except Exception as e:
    # Broad handler needed: LinkML can raise various exceptions
    # (ValueError, RuntimeError, RDF parse errors, etc).
    logger.error("Generation failed: %s", e)
```

## Deployment

### Production Checklist

- [ ] Set `ONTO_MONSTER_CORS_ORIGINS` to production domains
- [ ] Set `ONTO_MONSTER_LOG` to `WARNING` or `ERROR`
- [ ] Verify health check endpoints work
- [ ] Test with production-like data volume
- [ ] Review security settings
- [ ] Set up monitoring and alerting

### Performance Considerations

- Reference cache build runs in background thread
- Export operations use thread pool to avoid blocking
- Org-level locks prevent concurrent export corruption
- Progress polling uses exponential backoff

## Troubleshooting

### Application Won't Start

1. Check Python version (3.11+ required)
2. Verify all dependencies installed: `pip install -e .`
3. Check port 8000 is available
4. Review startup logs for errors

### CORS Errors in Production

1. Verify `ONTO_MONSTER_CORS_ORIGINS` is set correctly
2. Check that origins include protocol (https://)
3. Ensure no trailing slashes on origins
4. Restart application after changing environment variables

### Slow Reference Cache Build

1. Check file sizes in reference-ontologies/
2. Review timeout settings (60s per file)
3. Enable debug logging: `ONTO_MONSTER_LOG=DEBUG`
4. Check available system memory

## Resources

- [FastAPI Documentation](https://fastapi.tiangolo.com/)
- [PEP 8 Style Guide](https://pep8.org/)
- [ASD-STE-100 Simplified English](http://www.asd-ste100.org/)
- [Semantic Versioning](https://semver.org/)
