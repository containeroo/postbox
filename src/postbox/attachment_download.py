"""Send a bounded PDF to a conversation view without a public URL."""

from base64 import b64encode
from pathlib import Path
from urllib.parse import quote

from mcp.types import BlobResourceContents, CallToolResult, EmbeddedResource, TextContent

from .errors import MailError
from .models import Attachment, Model

PDF_DOWNLOAD_URI = "ui://postbox/pdf-download.html"
MAX_PDF_DOWNLOAD_BYTES = 512 * 1024


class PdfDownload(Model):
    filename: str
    size_bytes: int


def pdf_download_result(attachment: Attachment, data: bytes) -> CallToolResult:
    if attachment.content_type != "application/pdf" or not data.startswith(b"%PDF-"):
        raise MailError("Select an application/pdf attachment with a valid PDF header.")
    if len(data) > MAX_PDF_DOWNLOAD_BYTES:
        raise MailError("This PDF exceeds the 512 KiB download limit. Use another mail client.")
    filename = attachment.filename
    if not filename.casefold().endswith(".pdf"):
        filename = filename[:176].rstrip(" .") + ".pdf"

    pdf = EmbeddedResource(
        type="resource",
        resource=BlobResourceContents(
            uri=f"postbox://attachment/{quote(filename, safe='')}",
            mime_type="application/pdf",
            blob=b64encode(data).decode("ascii"),
        ),
    )

    return CallToolResult(
        content=[
            TextContent(
                type="text",
                text="The original PDF is available to the Postbox card. "
                "Use the card's download or draft attachment control if supported.",
            )
        ],
        structured_content=PdfDownload(filename=filename, size_bytes=len(data)).model_dump(),
        _meta={"postbox/pdf": pdf.model_dump(mode="json", by_alias=True, exclude_none=True)},
    )


def pdf_download_view() -> str:
    return Path(__file__).with_name("pdf_download.html").read_text(encoding="utf-8")
