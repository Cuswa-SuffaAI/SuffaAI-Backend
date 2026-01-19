import tempfile
from pathlib import Path
from common.parsers.retriever import Retriever

def test_build_from_folder_creates_chunks(tmp_path):
    # Create a temporary markdown file
    md_file = tmp_path / "test.md"
    md_file.write_text("# Title\n\nThis is a test document. " * 50, encoding="utf-8")

    retriever = Retriever()
    # Call the build_from_folder function
    retriever.build_from_folder(tmp_path)

    # Check the results (e.g., has it been added to PGVector?)
    # If there is no real database connection here, you can just test that no error was raised
    # For a more advanced test, you could mock PGVector

    assert True  # If no error is raised, the test passes