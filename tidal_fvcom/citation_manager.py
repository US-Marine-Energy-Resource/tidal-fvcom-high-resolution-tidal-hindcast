from pathlib import Path
import warnings
import re
from citeproc import (
    CitationStylesStyle,
    CitationStylesBibliography,
    Citation,
    CitationItem,
)
from citeproc.source.bibtex import BibTeX

REFERENCES_DIR = Path(Path(__file__).parent, "references")

REFERENCES_FILE = Path(REFERENCES_DIR, "./references.bib")
# CSL_FILE = Path(REFERENCES_DIR, "./apa-6th-edition.csl")
# CSL_FILE = Path(REFERENCES_DIR, "./ieee-with-url.csl")
CSL_FILE = Path(REFERENCES_DIR, "./chicago-author-date.csl")


def clean_html_formatting(text):
    """
    Remove HTML formatting from citation text and convert smart quotes
    """
    # Remove HTML italic tags
    text = re.sub(r"<i>(.*?)</i>", r"\1", text)
    # Remove HTML bold tags (if any)
    text = re.sub(r"<b>(.*?)</b>", r"\1", text)
    # Convert HTML entities
    text = text.replace("&amp;", "&")
    text = text.replace("&lt;", "<")
    text = text.replace("&gt;", ">")
    text = text.replace("&quot;", '"')
    text = text.replace("&#39;", "'")

    # Convert Unicode smart quotes to straight quotes
    text = text.replace("\u201c", '"')  # Left double quotation mark
    text = text.replace("\u201d", '"')  # Right double quotation mark
    text = text.replace("\u2018", "'")  # Left single quotation mark
    text = text.replace("\u2019", "'")  # Right single quotation mark
    text = text.replace("\u2010", "-")  # Hyphen (from your output)

    text = text.replace(
        '"', "'"
    )  # Convert double quotes to single quotes (Helps with json output)

    return text


def format_reference(reference_id, show_warnings=False):
    """
    Format a single reference using modern bibtexparser and CSL
    Args:
        reference_id: the citation key to format
        show_warnings: if False (default), suppress citeproc warnings
    Returns:
        formatted reference string
    """
    # Conditionally silence warnings
    if not show_warnings:
        warnings.filterwarnings("ignore", category=UserWarning, module="citeproc")

    try:
        # For CSL processing, specify UTF-8 encoding
        bib_source = BibTeX(REFERENCES_FILE, encoding="utf-8")

        # Check if the reference exists
        if reference_id not in bib_source:
            raise ValueError(
                f"Reference '{reference_id}' not found in {REFERENCES_FILE}. "
                f"Available references: {', '.join(bib_source.keys())}"
            )

        # Load CSL style
        style = CitationStylesStyle(CSL_FILE)

        # Create bibliography
        bibliography = CitationStylesBibliography(style, bib_source)

        # Create proper Citation object with CitationItem
        citation_item = CitationItem(reference_id)
        citation = Citation([citation_item])

        # Register the citation
        bibliography.register(citation)

        # Generate formatted reference
        # Convert generator to list to avoid StopIteration issues
        try:
            bib_items = list(bibliography.bibliography())
        except StopIteration as si:
            raise ValueError(
                f"Reference '{reference_id}' formatting failed - StopIteration raised during bibliography generation. "
                f"This usually means the BibTeX entry is malformed or missing required fields. "
                f"Check the entry in {REFERENCES_FILE}."
            ) from si

        if not bib_items:
            raise ValueError(
                f"Reference '{reference_id}' formatting failed - no bibliography items generated. "
                f"Check that the reference exists in {REFERENCES_FILE} and is properly formatted."
            )

        formatted_text = str(bib_items[0])
        # Clean HTML formatting
        clean_text = clean_html_formatting(formatted_text)
        return clean_text

    except ValueError:
        # Re-raise ValueError so configuration errors are caught
        raise
    except StopIteration as si:
        # Catch StopIteration at this level too
        raise ValueError(
            f"Reference '{reference_id}' formatting failed - StopIteration raised. "
            f"This usually means the BibTeX entry is malformed or missing required fields. "
            f"Check the entry in {REFERENCES_FILE}."
        ) from si
    except Exception as e:
        raise RuntimeError(f"Error formatting '{reference_id}': {str(e)}") from e
    finally:
        # Reset warning filters if we changed them
        if not show_warnings:
            warnings.resetwarnings()


def format_citation(reference_id, show_warnings=False):
    """
    Format an in-text citation (short form) using CSL
    Args:
        reference_id: the citation key to format
        show_warnings: if False (default), suppress citeproc warnings
    Returns:
        formatted in-text citation string, e.g., "(Spicer et al. 2025)"
    """
    # Conditionally silence warnings
    if not show_warnings:
        warnings.filterwarnings("ignore", category=UserWarning, module="citeproc")

    try:
        # For CSL processing, specify UTF-8 encoding
        bib_source = BibTeX(REFERENCES_FILE, encoding="utf-8")

        # Check if the reference exists
        if reference_id not in bib_source:
            raise ValueError(
                f"Reference '{reference_id}' not found in {REFERENCES_FILE}. "
                f"Available references: {', '.join(bib_source.keys())}"
            )

        # Load CSL style
        style = CitationStylesStyle(CSL_FILE)

        # Create bibliography
        bibliography = CitationStylesBibliography(style, bib_source)

        # Create proper Citation object with CitationItem
        citation_item = CitationItem(reference_id)
        citation = Citation([citation_item])

        # Register the citation
        bibliography.register(citation)

        # Generate in-text citation using cite() method
        # The callback is for warning about missing citations
        in_text = bibliography.cite(citation, lambda item: None)
        formatted_text = str(in_text)
        
        # Clean HTML formatting
        clean_text = clean_html_formatting(formatted_text)
        return clean_text

    except ValueError:
        # Re-raise ValueError so configuration errors are caught
        raise
    except Exception as e:
        raise RuntimeError(f"Error formatting citation '{reference_id}': {str(e)}") from e
    finally:
        # Reset warning filters if we changed them
        if not show_warnings:
            warnings.resetwarnings()


def format_standard_citation(reference_id, show_warnings=False):
    """
    Format a technical standard identifier from its BibTeX number and year
    (e.g., 'IEC/TS 62600-201 Ed. 1.0 (2015)').
    """
    if not show_warnings:
        warnings.filterwarnings("ignore", category=UserWarning, module="citeproc")

    try:
        bib_source = BibTeX(REFERENCES_FILE, encoding="utf-8")

        if reference_id not in bib_source:
            raise ValueError(
                f"Reference '{reference_id}' not found in {REFERENCES_FILE}. "
                f"Available references: {', '.join(bib_source.keys())}"
            )

        entry = bib_source[reference_id]
        # citeproc-py maps BibTeX 'number' to CSL 'issue'
        number = entry.get("number") or entry.get("issue")
        issued = entry.get("issued")
        year = issued.get("year") if isinstance(issued, dict) else None

        if not number or not year:
            raise ValueError(
                f"Reference '{reference_id}' in {REFERENCES_FILE} must define "
                "both 'number' and 'year' fields for standard citation formatting."
            )

        return clean_html_formatting(f"{number} ({year})")
    finally:
        if not show_warnings:
            warnings.resetwarnings()


def format_references(references, show_warnings=False):
    """
    Format multiple references using modern bibtexparser and CSL
    Args:
        references: list of citation keys to format
        show_warnings: if False (default), suppress citeproc warnings
    Returns:
        formatted references string
    """
    formatted_references = []
    for ref in references:
        formatted_references.append(format_reference(ref, show_warnings=show_warnings))
    return "\n".join(formatted_references)


# Test the functions
if __name__ == "__main__":
    # Test with a single reference (show warnings for testing)
    print("Testing single reference:")
    result = format_reference("mhkdr_submission", show_warnings=True)
    print(result)
    print()

    # Test with multiple references (show warnings for testing)
    print("Testing multiple references:")
    test_refs = ["mhkdr_submission", "all_deb2024_tidal_iec"]
    results = format_references(test_refs, show_warnings=True)
    print(results)
