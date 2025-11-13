"""
Tests for change detection system.

Tests Git integration, incremental parsing, and change analysis.
"""

import subprocess
import tempfile
from pathlib import Path

import pytest

from property_graph_engine.changes import ChangeDetector, ChangeSet
from property_graph_engine.changes.changeset import ChangeType, FileChangeType
from property_graph_engine.changes.git_integration import GitRepository
from property_graph_engine.changes.incremental_parser import IncrementalParser


class TestGitIntegration:
    """Test Git repository integration."""

    @pytest.fixture
    def git_repo(self, tmp_path):
        """Create a temporary Git repository."""
        repo_path = tmp_path / "test_repo"
        repo_path.mkdir()

        # Initialize Git repo
        subprocess.run(["git", "init"], cwd=repo_path, check=True, capture_output=True)
        subprocess.run(
            ["git", "config", "user.name", "Test User"],
            cwd=repo_path,
            check=True,
            capture_output=True,
        )
        subprocess.run(
            ["git", "config", "user.email", "test@example.com"],
            cwd=repo_path,
            check=True,
            capture_output=True,
        )
        # Disable GPG signing
        subprocess.run(
            ["git", "config", "commit.gpgsign", "false"],
            cwd=repo_path,
            check=True,
            capture_output=True,
        )

        # Create initial file
        test_file = repo_path / "test.py"
        test_file.write_text(
            """
def hello():
    return "Hello"

def world():
    return "World"
"""
        )

        # Initial commit
        subprocess.run(["git", "add", "."], cwd=repo_path, check=True, capture_output=True)
        subprocess.run(
            ["git", "commit", "-m", "Initial commit"],
            cwd=repo_path,
            check=True,
            capture_output=True,
        )

        yield repo_path

    def test_git_repository_initialization(self, git_repo):
        """Test GitRepository initialization."""
        git = GitRepository(str(git_repo))
        assert git.repo_path == git_repo

    def test_get_current_commit(self, git_repo):
        """Test getting current commit SHA."""
        git = GitRepository(str(git_repo))
        commit_sha = git.get_current_commit()
        assert len(commit_sha) == 40  # SHA is 40 characters

    def test_get_changed_files(self, git_repo):
        """Test detecting changed files."""
        # Modify file
        test_file = git_repo / "test.py"
        test_file.write_text(
            """
def hello():
    return "Hello, World!"

def world():
    return "World"

def new_function():
    return "New"
"""
        )

        # Commit change
        subprocess.run(
            ["git", "add", "."], cwd=git_repo, check=True, capture_output=True
        )
        subprocess.run(
            ["git", "commit", "-m", "Add new function"],
            cwd=git_repo,
            check=True,
            capture_output=True,
        )

        # Get changes
        git = GitRepository(str(git_repo))
        commit_sha = git.get_current_commit()
        changes = git.get_changed_files(commit_sha)

        assert len(changes) == 1
        assert changes[0].path == "test.py"
        assert changes[0].change_type == FileChangeType.MODIFIED

    def test_get_file_content_at_commit(self, git_repo):
        """Test retrieving file content at specific commits."""
        # Modify file
        test_file = git_repo / "test.py"
        original_content = test_file.read_text()

        test_file.write_text(
            """
def hello():
    return "Modified"
"""
        )

        subprocess.run(
            ["git", "add", "."], cwd=git_repo, check=True, capture_output=True
        )
        subprocess.run(
            ["git", "commit", "-m", "Modify hello"],
            cwd=git_repo,
            check=True,
            capture_output=True,
        )

        git = GitRepository(str(git_repo))
        commit_sha = git.get_current_commit()

        old_content, new_content = git.get_file_content_at_commit("test.py", commit_sha)

        assert "Hello" in old_content
        assert "Modified" in new_content


class TestIncrementalParser:
    """Test incremental parsing functionality."""

    def test_parse_file(self):
        """Test initial file parsing."""
        parser = IncrementalParser()

        code = """
def hello():
    return "Hello"
"""

        ast = parser.parse_file("test.py", code, "python")
        assert ast is not None

    def test_incremental_update(self):
        """Test incremental parsing on file update."""
        parser = IncrementalParser()

        old_code = """
def hello():
    return "Hello"
"""

        new_code = """
def hello():
    return "Hello, World!"
"""

        # Initial parse
        parser.parse_file("test.py", old_code, "python")

        # Update file
        old_ast, new_ast, was_incremental = parser.update_file(
            "test.py", new_code, old_code, "python"
        )

        assert old_ast is not None
        assert new_ast is not None
        # Incremental parsing may or may not be used depending on implementation

    def test_cache_management(self):
        """Test AST cache management."""
        parser = IncrementalParser()

        code = """
def test():
    pass
"""

        parser.parse_file("test.py", code, "python")

        # Check cache
        cached_ast = parser.get_cached_ast("test.py")
        assert cached_ast is not None

        # Clear cache
        parser.clear_cache("test.py")
        assert parser.get_cached_ast("test.py") is None


class TestChangeDetector:
    """Test main ChangeDetector functionality."""

    @pytest.fixture
    def test_repo(self, tmp_path):
        """Create a test repository with some history."""
        repo_path = tmp_path / "change_test_repo"
        repo_path.mkdir()

        # Initialize Git repo
        subprocess.run(["git", "init"], cwd=repo_path, check=True, capture_output=True)
        subprocess.run(
            ["git", "config", "user.name", "Test User"],
            cwd=repo_path,
            check=True,
            capture_output=True,
        )
        subprocess.run(
            ["git", "config", "user.email", "test@example.com"],
            cwd=repo_path,
            check=True,
            capture_output=True,
        )
        # Disable GPG signing
        subprocess.run(
            ["git", "config", "commit.gpgsign", "false"],
            cwd=repo_path,
            check=True,
            capture_output=True,
        )

        # Create initial file
        test_file = repo_path / "module.py"
        test_file.write_text(
            """
class Calculator:
    def add(self, a, b):
        return a + b

    def subtract(self, a, b):
        return a - b

def helper():
    return "helper"
"""
        )

        subprocess.run(["git", "add", "."], cwd=repo_path, check=True, capture_output=True)
        subprocess.run(
            ["git", "commit", "-m", "Initial version"],
            cwd=repo_path,
            check=True,
            capture_output=True,
        )

        yield repo_path

    def test_change_detector_initialization(self, test_repo):
        """Test ChangeDetector initialization."""
        detector = ChangeDetector(str(test_repo))
        assert detector.repo_path == test_repo

    def test_analyze_simple_function_change(self, test_repo):
        """Test detecting a simple function modification."""
        # Modify a function
        test_file = test_repo / "module.py"
        test_file.write_text(
            """
class Calculator:
    def add(self, a, b):
        return a + b

    def subtract(self, a, b):
        return a - b

def helper():
    return "modified helper"
"""
        )

        subprocess.run(
            ["git", "add", "."], cwd=test_repo, check=True, capture_output=True
        )
        subprocess.run(
            ["git", "commit", "-m", "Modify helper function"],
            cwd=test_repo,
            check=True,
            capture_output=True,
        )

        # Analyze changes
        detector = ChangeDetector(str(test_repo))
        changeset = detector.analyze_commit()

        assert changeset.commit_sha is not None
        assert len(changeset.modified_files) == 1
        assert len(changeset.affected_functions) >= 1

        # Check that helper function was detected
        func_names = [f.name for f in changeset.affected_functions]
        assert "helper" in func_names

    def test_analyze_function_addition(self, test_repo):
        """Test detecting a new function."""
        # Add a new function
        test_file = test_repo / "module.py"
        test_file.write_text(
            """
class Calculator:
    def add(self, a, b):
        return a + b

    def subtract(self, a, b):
        return a - b

    def multiply(self, a, b):
        return a * b

def helper():
    return "helper"
"""
        )

        subprocess.run(
            ["git", "add", "."], cwd=test_repo, check=True, capture_output=True
        )
        subprocess.run(
            ["git", "commit", "-m", "Add multiply method"],
            cwd=test_repo,
            check=True,
            capture_output=True,
        )

        # Analyze
        detector = ChangeDetector(str(test_repo))
        changeset = detector.analyze_commit()

        # Check for added functions
        added_funcs = changeset.get_added_functions()
        assert len(added_funcs) >= 1

        # Verify multiply was added
        func_names = [f.name for f in added_funcs]
        assert "multiply" in func_names

    def test_analyze_uncommitted_changes(self, test_repo):
        """Test analyzing uncommitted changes."""
        # Modify file without committing
        test_file = test_repo / "module.py"
        test_file.write_text(
            """
class Calculator:
    def add(self, a, b):
        # Added comment
        return a + b

    def subtract(self, a, b):
        return a - b

def helper():
    return "helper"
"""
        )

        # Analyze uncommitted changes
        detector = ChangeDetector(str(test_repo))
        changeset = detector.analyze_uncommitted_changes()

        assert changeset.commit_sha is None
        assert len(changeset.modified_files) >= 1

    def test_impact_summary(self, test_repo):
        """Test getting impact summary."""
        # Make a change
        test_file = test_repo / "module.py"
        test_file.write_text(
            """
class Calculator:
    def add(self, a, b, c):  # Signature changed
        return a + b + c

    def subtract(self, a, b):
        return a - b

def helper():
    return "helper"
"""
        )

        subprocess.run(
            ["git", "add", "."], cwd=test_repo, check=True, capture_output=True
        )
        subprocess.run(
            ["git", "commit", "-m", "Change add signature"],
            cwd=test_repo,
            check=True,
            capture_output=True,
        )

        detector = ChangeDetector(str(test_repo))
        changeset = detector.analyze_commit()

        summary = changeset.get_impact_summary()

        assert summary["modified_files"] >= 1
        assert summary["affected_functions"] >= 1

    def test_analyze_file_change(self):
        """Test analyzing a single file change."""
        old_code = """
def foo():
    return 1

def bar():
    return 2
"""

        new_code = """
def foo():
    return 1

def bar():
    return 3  # Changed

def baz():  # New
    return 4
"""

        detector = ChangeDetector(".")  # Dummy repo path for this test

        # This should work without Git
        changeset = detector.analyze_file_change("test.py", old_code, new_code, "python")

        assert len(changeset.affected_functions) >= 1

        # Check for modified and added functions
        modified = changeset.get_modified_functions()
        added = changeset.get_added_functions()

        assert len(modified) >= 1 or len(added) >= 1


class TestChangeSetDataStructure:
    """Test ChangeSet data structure."""

    def test_changeset_creation(self):
        """Test creating a ChangeSet."""
        changeset = ChangeSet(commit_sha="abc123")
        assert changeset.commit_sha == "abc123"
        assert len(changeset.modified_files) == 0

    def test_get_modified_file_paths(self):
        """Test getting modified file paths."""
        from property_graph_engine.changes.changeset import FileChange

        changeset = ChangeSet()
        changeset.modified_files = [
            FileChange(path="file1.py", change_type=FileChangeType.MODIFIED),
            FileChange(path="file2.py", change_type=FileChangeType.ADDED),
        ]

        paths = changeset.get_modified_file_paths()
        assert "file1.py" in paths
        assert "file2.py" in paths

    def test_has_signature_changes(self):
        """Test detecting signature changes."""
        from property_graph_engine.changes.changeset import FunctionChange

        changeset = ChangeSet()

        # Add function with signature change
        changeset.affected_functions = [
            FunctionChange(
                function_id="test::foo",
                name="foo",
                file_path="test.py",
                change_type=ChangeType.MODIFIED,
                signature_changed=True,
            )
        ]

        assert changeset.has_signature_changes()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
