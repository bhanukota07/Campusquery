import { useEffect, useState } from "react";
import { getDocument, getDocumentFileUrl, getDocumentPageUrl } from "../services/api";
import { clampPage, DEFAULT_ZOOM, MAX_ZOOM, MIN_ZOOM, stepZoom } from "../utils/pdfPreview";

export default function PdfPreviewModal({ source, verificationLabel, onClose }) {
  const citedPage = Math.max(1, Number(source?.page_number) || 1);
  const [page, setPage] = useState(citedPage);
  const [totalPages, setTotalPages] = useState(citedPage);
  const [zoom, setZoom] = useState(DEFAULT_ZOOM);
  const [docMeta, setDocMeta] = useState(null);
  const [imageUrl, setImageUrl] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    setPage(citedPage);
    setTotalPages(citedPage);
    setZoom(DEFAULT_ZOOM);
    setDocMeta(null);
    setError("");
  }, [source?.document_id, citedPage]);

  useEffect(() => {
    const onKeyDown = (e) => {
      if (e.key === "Escape") onClose?.();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  useEffect(() => {
    if (!source?.document_id) return;
    let active = true;

    getDocument(source.document_id)
      .then((meta) => {
        if (!active) return;
        if (!meta?.is_active) {
          setError("This document version is currently inactive and unavailable for preview.");
          setLoading(false);
          return;
        }
        setDocMeta(meta);
        const count = Math.max(1, Number(meta.page_count) || 1);
        setTotalPages(count);
        setPage((prev) => clampPage(prev, count));
      })
      .catch((err) => {
        if (!active) return;
        setError(err.message || "Document could not be loaded.");
        setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [source?.document_id]);

  useEffect(() => {
    if (!source?.document_id || !docMeta?.is_active) return;
    let active = true;
    let objectUrl = "";

    setLoading(true);
    setError("");

    const url = getDocumentPageUrl(source.document_id, page, zoom);
    fetch(url)
      .then(async (res) => {
        if (!res.ok) {
          const data = await res.json().catch(() => ({}));
          throw new Error(data.detail || `Unable to render page (${res.status}).`);
        }
        const headerPages = Number(res.headers.get("X-Total-Pages"));
        if (headerPages > 0 && active) {
          setTotalPages(headerPages);
        }
        return res.blob();
      })
      .then((blob) => {
        if (!active) return;
        objectUrl = URL.createObjectURL(blob);
        setImageUrl(objectUrl);
      })
      .catch((err) => {
        if (!active) return;
        setError(
          err instanceof TypeError
            ? "Cannot reach the CampusQuery server to render this page."
            : err.message || "Unable to render PDF page."
        );
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [source?.document_id, docMeta?.is_active, page, zoom]);

  if (!source) return null;

  const canPrev = page > 1;
  const canNext = page < totalPages;
  const zoomPercent = Math.round((zoom / DEFAULT_ZOOM) * 100);

  return (
    <div
      className="pdf-modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label={`Preview ${source.filename}`}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose?.();
      }}
    >
      <div className="pdf-modal">
        <header className="pdf-modal-header">
          <div className="pdf-modal-title-group">
            <h3>📄 {source.filename}</h3>
            <div className="pdf-modal-meta">
              <span>
                Page {page} of {totalPages}
                {source.version ? ` · v${source.version}` : ""}
              </span>
              {verificationLabel && (
                <span className="pdf-status-badge">{verificationLabel}</span>
              )}
            </div>
          </div>

          <button
            type="button"
            className="pdf-close-btn"
            onClick={onClose}
            aria-label="Close source preview"
          >
            ✕
          </button>
        </header>

        <div className="pdf-toolbar">
          <div className="pdf-toolbar-group">
            <button
              type="button"
              onClick={() => setPage((p) => clampPage(p - 1, totalPages))}
              disabled={!canPrev || loading}
            >
              ← Prev
            </button>
            <span className="pdf-page-indicator">
              {page} / {totalPages}
            </span>
            <button
              type="button"
              onClick={() => setPage((p) => clampPage(p + 1, totalPages))}
              disabled={!canNext || loading}
            >
              Next →
            </button>
            {page !== citedPage && (
              <button
                type="button"
                className="pdf-jump-btn"
                onClick={() => setPage(clampPage(citedPage, totalPages))}
              >
                Cited Page ({citedPage})
              </button>
            )}
          </div>

          <div className="pdf-toolbar-group">
            <button
              type="button"
              onClick={() => setZoom((z) => stepZoom(z, "out"))}
              disabled={zoom <= MIN_ZOOM || loading}
              aria-label="Zoom out"
            >
              −
            </button>
            <span className="pdf-zoom-indicator">{zoomPercent}%</span>
            <button
              type="button"
              onClick={() => setZoom((z) => stepZoom(z, "in"))}
              disabled={zoom >= MAX_ZOOM || loading}
              aria-label="Zoom in"
            >
              +
            </button>
            <button
              type="button"
              onClick={() => setZoom(stepZoom(zoom, "reset"))}
              disabled={zoom === DEFAULT_ZOOM || loading}
            >
              Reset
            </button>
            {docMeta?.is_active && (
              <a
                className="pdf-open-link"
                href={getDocumentFileUrl(source.document_id)}
                target="_blank"
                rel="noopener noreferrer"
              >
                Open PDF ↗
              </a>
            )}
          </div>
        </div>

        <div className="pdf-viewport">
          {error ? (
            <div className="pdf-error-state">
              <p>⚠️ {error}</p>
            </div>
          ) : loading && !imageUrl ? (
            <div className="pdf-loading-state">Loading page {page}...</div>
          ) : (
            <div className="pdf-page-frame">
              <img
                src={imageUrl}
                alt={`${source.filename} page ${page}`}
                className={loading ? "pdf-page-img loading" : "pdf-page-img"}
              />
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
