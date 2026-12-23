export const MIN_ZOOM = 0.75;
export const MAX_ZOOM = 2.5;
export const DEFAULT_ZOOM = 1.5;
export const ZOOM_STEP = 0.25;

/**
 * Clamp a 1-indexed page number within [1, totalPages].
 */
export function clampPage(page, totalPages) {
  const maxPage = Math.max(1, Number(totalPages) || 1);
  const parsed = Number(page);
  if (!Number.isFinite(parsed) || parsed < 1) return 1;
  return Math.min(maxPage, Math.floor(parsed));
}

/**
 * Step zoom in ('in'), out ('out'), or reset ('reset').
 */
export function stepZoom(currentZoom, direction) {
  if (direction === "reset") return DEFAULT_ZOOM;
  const base = Number.isFinite(Number(currentZoom)) ? Number(currentZoom) : DEFAULT_ZOOM;
  const next = direction === "in" ? base + ZOOM_STEP : base - ZOOM_STEP;
  const clamped = Math.max(MIN_ZOOM, Math.min(MAX_ZOOM, next));
  return Math.round(clamped * 100) / 100;
}

export function buildDocumentFileUrl(apiPrefix, documentId) {
  return `${apiPrefix}/documents/${encodeURIComponent(documentId)}/file`;
}

export function buildDocumentPageUrl(apiPrefix, documentId, pageNumber, zoom = DEFAULT_ZOOM) {
  const safePage = clampPage(pageNumber, pageNumber);
  const safeZoom = Math.max(MIN_ZOOM, Math.min(MAX_ZOOM, Number(zoom) || DEFAULT_ZOOM));
  return `${apiPrefix}/documents/${encodeURIComponent(documentId)}/pages/${safePage}?zoom=${safeZoom}`;
}
