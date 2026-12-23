import test from "node:test";
import assert from "node:assert/strict";
import {
  buildDocumentFileUrl,
  buildDocumentPageUrl,
  clampPage,
  DEFAULT_ZOOM,
  MAX_ZOOM,
  MIN_ZOOM,
  stepZoom,
} from "../src/utils/pdfPreview.js";

test("clampPage keeps page within 1..totalPages", () => {
  assert.equal(clampPage(0, 5), 1);
  assert.equal(clampPage(-3, 5), 1);
  assert.equal(clampPage(3, 5), 3);
  assert.equal(clampPage(99, 5), 5);
  assert.equal(clampPage(2.9, 5), 2);
});

test("stepZoom increments, decrements, clamps, and resets", () => {
  assert.equal(stepZoom(DEFAULT_ZOOM, "in"), 1.75);
  assert.equal(stepZoom(DEFAULT_ZOOM, "out"), 1.25);
  assert.equal(stepZoom(MAX_ZOOM, "in"), MAX_ZOOM);
  assert.equal(stepZoom(MIN_ZOOM, "out"), MIN_ZOOM);
  assert.equal(stepZoom(2.25, "reset"), DEFAULT_ZOOM);
});

test("document file and page URLs encode id and clamp page/zoom", () => {
  assert.equal(buildDocumentFileUrl("/api/v1", 7), "/api/v1/documents/7/file");
  assert.equal(
    buildDocumentPageUrl("/api/v1", 7, 4, 1.5),
    "/api/v1/documents/7/pages/4?zoom=1.5"
  );
  assert.equal(
    buildDocumentPageUrl("/api/v1", 7, 0, 10),
    `/api/v1/documents/7/pages/1?zoom=${MAX_ZOOM}`
  );
});
