"""Lightweight OpenAPI evidence validation, not full specification conformance."""
from __future__ import annotations
import json
import re

METHODS = {"get","put","post","delete","options","head","patch","trace"}

def openapi_evidence(body: str) -> tuple[bool,str]:
    try:
        doc = json.loads(body)
    except (ValueError, TypeError, RecursionError):
        return False,"Not valid JSON"
    if not isinstance(doc,dict):
        return False,"OpenAPI document must be a JSON object"
    version = doc.get("openapi")
    swagger = doc.get("swagger")
    if isinstance(version,str) and re.fullmatch(r"3\.\d+\.\d+(?:[-+][A-Za-z0-9.\-]+)?",version):
        family="OpenAPI "+version
    elif swagger=="2.0":
        family="Swagger 2.0"
    else:
        return False,"Missing or unsupported OpenAPI/Swagger version"
    info=doc.get("info")
    if not isinstance(info,dict) or not all(isinstance(info.get(k),str) and info[k].strip() for k in ("title","version")):
        return False,"info.title and info.version must be non-empty strings"
    paths=doc.get("paths")
    if not isinstance(paths,dict):
        return False,"paths must be an object"
    for path, item in paths.items():
        if not isinstance(path,str) or not path.startswith("/"):
            return False,"Path keys must begin with /"
        if not isinstance(item,dict):
            return False,f"Path {path} must be an object"
        for key, operation in item.items():
            if key.lower() in METHODS and not isinstance(operation,dict):
                return False,f"Operation {key.upper()} {path} must be an object"
    return True,f"{family}; {len(paths)} path(s); info.title={info['title'][:80]}"


def contract_diagnostics(body):
    """Inventory declared operations and contract gaps without fetching references."""
    valid, detail = openapi_evidence(body)
    if not valid:
        return {"valid_structure": False, "detail": detail, "operations": 0, "issues": []}
    doc = json.loads(body)
    issues = []
    counts = {}
    operations = 0
    methods = ("get", "put", "post", "delete", "options", "head", "patch", "trace")

    def issue(kind, location):
        counts[kind] = counts.get(kind, 0) + 1
        if len(issues) < 30:
            issues.append({"kind": kind, "location": location[:180]})

    for path, item in sorted(doc["paths"].items()):
        for method in methods:
            operation = item.get(method)
            if not isinstance(operation, dict):
                continue
            operations += 1
            location = f"{method.upper()} {path}"
            if not any(isinstance(operation.get(key), str) and operation[key].strip()
                       for key in ("summary", "description")):
                issue("missing_operation_description", location)
            responses = operation.get("responses")
            if not isinstance(responses, dict) or not responses:
                issue("missing_responses", location)
            parameters = operation.get("parameters", [])
            shared_parameters = item.get("parameters", [])
            if not isinstance(parameters, list) or not isinstance(shared_parameters, list):
                issue("invalid_parameters", location)
            else:
                declared = {
                    parameter.get("name") for parameter in shared_parameters + parameters
                    if isinstance(parameter, dict) and parameter.get("in") == "path"
                    and parameter.get("required") is True and isinstance(parameter.get("name"), str)
                }
                if not any(isinstance(parameter, dict) and "$ref" in parameter
                           for parameter in shared_parameters + parameters):
                    if set(re.findall(r"\{([^{}]+)\}", path)) - declared:
                        issue("missing_required_path_parameter", location)
            security = operation.get("security", doc.get("security", []))
            components = doc.get("components")
            definitions = components.get("securitySchemes", {}) if isinstance(components, dict) else doc.get("securityDefinitions", {})
            if not isinstance(security, list) or any(not isinstance(requirement, dict) for requirement in security):
                issue("invalid_security_requirements", location)
            elif any(not isinstance(definitions, dict) or name not in definitions
                     for requirement in security for name in requirement):
                issue("undefined_security_scheme", location)

    stack = [(doc, "#")]
    while stack:
        node, location = stack.pop()
        if isinstance(node, list):
            stack.extend((child, f"{location}/{index}") for index, child in enumerate(node))
        elif isinstance(node, dict):
            ref = node.get("$ref")
            if isinstance(ref, str):
                if not ref.startswith("#/"):
                    issue("reference_not_resolved", location)
                else:
                    from urllib.parse import unquote

                    target = doc
                    for part in unquote(ref[2:]).split("/"):
                        part = part.replace("~1", "/").replace("~0", "~")
                        if isinstance(target, dict) and part in target:
                            target = target[part]
                        elif isinstance(target, list) and part.isascii() and part.isdigit() and len(part) < 7 and int(part) < len(target):
                            target = target[int(part)]
                        else:
                            issue("unresolved_local_reference", location)
                            break
            stack.extend((child, f"{location}/{key}"[:180]) for key, child in node.items())
    if not operations:
        issue("no_operations", "#/paths")
    return {"valid_structure": True, "detail": detail, "operations": operations,
            "issue_counts": counts, "issues": issues}
