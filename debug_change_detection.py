#!/usr/bin/env python3
"""
Debug script to understand change detection behavior.
"""

from property_graph_engine.changes import ChangeDetector
from property_graph_engine.changes.change_analyzer import ChangeAnalyzer

def main():
    detector = ChangeDetector("/home/user/property-graph-engine")
    analyzer = ChangeAnalyzer()

    # Get the current commit
    commit_sha = detector.git.get_current_commit()
    print(f"Analyzing commit: {commit_sha}")

    # Get the changed file
    file_changes = detector.git.get_affected_files_by_extension(
        commit_sha, {".py"}
    )

    if not file_changes:
        print("No Python files changed")
        return

    file_change = file_changes[0]
    print(f"\nFile: {file_change.path}")

    # Get old and new content
    old_content, new_content = detector.git.get_file_content_at_commit(
        file_change.path, commit_sha
    )

    print(f"\nOld content length: {len(old_content)} bytes")
    print(f"New content length: {len(new_content)} bytes")

    # Parse both versions
    old_ast, new_ast, was_incremental = detector.parser.update_file(
        file_change.path,
        new_content,
        old_content,
        "python"
    )

    print(f"\nOld AST type: {type(old_ast)}")
    print(f"New AST type: {type(new_ast)}")
    print(f"Was incremental: {was_incremental}")

    # Extract functions from both
    old_functions = analyzer._extract_functions(old_ast)
    new_functions = analyzer._extract_functions(new_ast)

    print(f"\nOld functions found: {len(old_functions)}")
    for name in sorted(old_functions.keys()):
        print(f"  - {name}")

    print(f"\nNew functions found: {len(new_functions)}")
    for name in sorted(new_functions.keys()):
        print(f"  - {name}")

    # Find differences
    added = set(new_functions.keys()) - set(old_functions.keys())
    deleted = set(old_functions.keys()) - set(new_functions.keys())
    common = set(old_functions.keys()) & set(new_functions.keys())

    print(f"\nAdded functions: {len(added)}")
    for name in sorted(added):
        print(f"  + {name}")

    print(f"\nDeleted functions: {len(deleted)}")
    for name in sorted(deleted):
        print(f"  - {name}")

    print(f"\nCommon functions: {len(common)}")
    for name in sorted(common):
        old_sig = analyzer._get_function_signature(old_functions[name])
        new_sig = analyzer._get_function_signature(new_functions[name])
        changed = " (signature changed)" if old_sig != new_sig else ""
        print(f"  = {name}{changed}")
        if old_sig != new_sig:
            print(f"    Old: {old_sig}")
            print(f"    New: {new_sig}")

if __name__ == "__main__":
    main()
