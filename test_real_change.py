#!/usr/bin/env python3
"""
Test change detection on a real commit.

This script demonstrates the ChangeDetector analyzing actual repository changes.
"""

from property_graph_engine.changes import ChangeDetector

def main():
    # Initialize detector on this repository
    detector = ChangeDetector("/home/user/property-graph-engine")

    print("=" * 80)
    print("Testing Change Detection on Real Repository")
    print("=" * 80)
    print()

    # Analyze the most recent commit
    print("Analyzing most recent commit...")
    changeset = detector.analyze_commit()

    print(f"\n📋 Commit Information:")
    print(f"   SHA: {changeset.commit_sha}")
    if changeset.statistics:
        print(f"   Message: {changeset.statistics.get('commit_message', 'N/A')}")
        print(f"   Author: {changeset.statistics.get('commit_author', 'N/A')}")
        print(f"   Date: {changeset.statistics.get('commit_date', 'N/A')}")

    print(f"\n📁 Modified Files ({len(changeset.modified_files)}):")
    for file_change in changeset.modified_files:
        print(f"   - {file_change.path} ({file_change.change_type.value})")
        if file_change.changed_lines:
            print(f"     Changed lines: {file_change.changed_lines}")

    print(f"\n🔧 Affected Functions ({len(changeset.affected_functions)}):")
    for func_change in changeset.affected_functions:
        print(f"   - {func_change.name} ({func_change.change_type.value})")
        print(f"     File: {func_change.file_path}")
        if func_change.old_signature and func_change.new_signature:
            print(f"     Old signature: {func_change.old_signature}")
            print(f"     New signature: {func_change.new_signature}")
            print(f"     Signature changed: {func_change.signature_changed}")
        if func_change.start_line:
            print(f"     Lines: {func_change.start_line}-{func_change.end_line}")

    print(f"\n📊 Impact Summary:")
    summary = changeset.get_impact_summary()
    for key, value in summary.items():
        print(f"   {key}: {value}")

    print(f"\n⚡ Performance:")
    if changeset.statistics:
        elapsed = changeset.statistics.get('elapsed_time', 0)
        print(f"   Analysis time: {elapsed:.4f}s")
        print(f"   Files analyzed: {changeset.statistics.get('files_analyzed', 0)}")

    print(f"\n🎯 Impact Scope:")
    print(f"   {len(changeset.impact_scope)} function(s) potentially affected")
    if changeset.impact_scope:
        print(f"   Affected function IDs:")
        for func_id in sorted(changeset.impact_scope):
            print(f"   - {func_id}")

    print("\n" + "=" * 80)
    print("✅ Change Detection Test Complete!")
    print("=" * 80)

    # Verify the detection worked correctly
    print("\n🔍 Verification:")
    if len(changeset.modified_files) > 0:
        print("   ✓ Successfully detected modified files")
    else:
        print("   ✗ No modified files detected")

    if len(changeset.affected_functions) > 0:
        print("   ✓ Successfully detected affected functions")
    else:
        print("   ⚠ No affected functions detected (may need AST format adjustment)")

    return changeset

if __name__ == "__main__":
    changeset = main()
