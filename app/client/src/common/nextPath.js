// Where somebody goes on after signing in: /login?next=<path and query>.

// `value` if it is a path of this site, else null. The same rule as `safe_next` in the server's
// auth.py: a browser reads `//host` and `/\host` as another site, and drops control characters first.
export const safeNext = (value) => {
  // eslint-disable-next-line no-control-regex
  if (!value || !value.startsWith('/') || /^\/[/\\]|[\x00-\x1f]/.test(value)) return null
  return value
}

// The login page for somebody who isn't signed in and asked for `location`.
export const loginPath = ({ pathname, search }) => (pathname + search === '/' ? '/login' : `/login?next=${encodeURIComponent(pathname + search)}`)
