"""JosePDFs — turn static PDFs into structured, API-ready REDCap data.

Like Joseph reading Pharaoh's unstructured dreams and turning them into the
ordered plans that governed Egypt, this tool reads unstructured PDF documents
and turns them into validated records ready to import into a REDCap database.

The engine is generic; all project-specific knowledge lives in a swappable
DomainConfig (see josepdfs.domain).
"""
__version__ = "0.1.0"
