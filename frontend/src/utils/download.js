/**
 * Binary download helper.
 *
 * Two details that are easy to get wrong and cause silent failures:
 *
 * 1. **Object URL cleanup.** `createObjectURL` pins the blob in memory for the
 *    lifetime of the document. Without the matching `revokeObjectURL` every
 *    download leaks a few hundred kilobytes that is never reclaimed until a
 *    page reload — which, on a dashboard someone leaves open all day, adds up.
 *
 * 2. **Errors arrive as blobs.** With `responseType: 'blob'`, axios wraps a
 *    JSON error body in a Blob too, so the usual `error.response.data.detail`
 *    is a Blob rather than a string and any message extraction yields
 *    `[object Blob]`. `readBlobError` reads it back as text and parses it, so a
 *    403 or 500 still surfaces a sentence the user can act on.
 */

/** Trigger a browser save dialog for an axios blob response. */
export function saveBlob(response, fallbackFilename) {
  const contentType = response.headers?.['content-type'] || 'application/octet-stream'
  const blob = new Blob([response.data], { type: contentType })

  // Prefer the server's filename from Content-Disposition when it sent one.
  const disposition = response.headers?.['content-disposition'] || ''
  const match = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(disposition)
  const filename = match ? decodeURIComponent(match[1]) : fallbackFilename

  const url = window.URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.setAttribute('download', filename)
  link.style.display = 'none'
  document.body.appendChild(link)
  link.click()
  link.remove()
  // Deferred so the click has definitely been dispatched before the URL dies.
  window.setTimeout(() => window.URL.revokeObjectURL(url), 0)
  return filename
}

/** Read a JSON error that came back inside a Blob, and return its message. */
export async function readBlobError(error, fallback = 'The download failed.') {
  const data = error?.response?.data
  if (data instanceof Blob) {
    try {
      const text = await data.text()
      const parsed = JSON.parse(text)
      return parsed.detail || fallback
    } catch {
      return fallback
    }
  }
  if (typeof data?.detail === 'string') return data.detail
  return error?.message || fallback
}
