export function shortErrorTitle(title: string): string {
  if (!title) {
    return "Unknown Error";
  }

  const normalized = title.trim();

  if (!normalized) {
    return "Unknown Error";
  }

  // Keep short titles unchanged.
  if (normalized.length <= 120) {
    return normalized;
  }

  // Prevent long log/error messages from taking over the tree UI.
  return `${normalized.slice(0, 117)}...`;
}