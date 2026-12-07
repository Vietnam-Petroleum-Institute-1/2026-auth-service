// Next adds basePath to Link and router paths, but not to raw src attributes or public files.
const BASE_PATH = process.env.NEXT_PUBLIC_BASE_PATH ?? '';

export function withBasePath(path: string): string {
  return `${BASE_PATH}${path}`;
}

// At the site root this app is the root itself, so there is no separate portal to send people to.
export const isServedUnderPath = BASE_PATH !== '';
