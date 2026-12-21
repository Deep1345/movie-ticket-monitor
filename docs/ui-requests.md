# Which requests the UI makes (Day 4 Own-it)

Every request the React UI sends, page by page, matched to its endpoint in Swagger UI
(http://localhost:8000/api/docs/). It was captured on 2026-12-21 by loading each page and reading the
server's request log, which records the same requests as the browser DevTools Network tab. The
query counts come from the `X-Query-Count` dev header.

To see it yourself: open DevTools (F12) → **Network** → filter **Fetch/XHR**, then reload a page.

## Every page

| Request | Endpoint | Why |
|---|---|---|
| `GET /<page>` | (not API) the React app's `index.html` | Any non-API URL returns the app, which then picks the page from the URL |
| `GET /assets/index-….js`, `.css` | (not API) static files | The compiled app. Cached forever, because the file name changes on every build |
| `GET /api/auth/me/` → **401** when logged out | `auth_me_retrieve` | `AuthProvider` asks "who is logged in?" once per page load. A 401 just means "nobody", not an error |

## Page by page (logged out)

| Page | API requests (DB queries) | Notes |
|---|---|---|
| `/` city picker | `GET /api/cities/` (2) | The counts on the cards come from `annotate()` (Day 5) |
| `/cities/chennai` | `GET /api/movies/?city=chennai` (2), `GET /api/theatres/?city=chennai` (2), `GET /api/cities/` (2) | All three run in parallel. The city list is fetched only to show the city's name |
| `/movies/36?city=chennai` | `GET /api/movies/36/` (1), `GET /api/cities/` (2, for the city dropdown), `GET /api/showtimes/?movie=36&city=chennai` plus `&page=2` … `&page=5` (2 each) | `apiGetAll` follows each page's `next` link until it runs out: ~90 shows ÷ 20 per page = 5 requests, one after another |
| `/theatres/109` | `GET /api/theatres/109/` (1), `GET /api/showtimes/?theatre=109` plus pages 2–5 (2 each) | Same paging as the movie page |
| `/login`, `/register` | none besides `me` | The POSTs happen when you submit (below) |
| `/account` (logged out) | none besides `me` | `RequireAuth` sees the 401 and switches to `/login?next=/account` *inside the browser*, so the server gets no new request |

Not in our server's log, but visible in DevTools:
- **Posters:** `https://image.tmdb.org/t/p/w342/….jpg`, downloaded from TMDB, lazily (only when near the screen).
- **Map:** the `TheatreMap-….js/.css` chunk, then tiles from `https://tile.openstreetmap.org/{z}/{x}/{y}.png`, on
  city and theatre pages only.

## Actions (from `frontend/src/auth.jsx` and `api.js`; covered by `accounts/tests/test_auth_api.py`)

| Action | Requests |
|---|---|
| Log in | `GET /api/auth/csrf/` (only if there's no `csrftoken` cookie yet) → `POST /api/auth/login/` with the `X-CSRFToken` header → 200 + the user. Django then sets a new `sessionid` cookie and **rotates** `csrftoken` |
| Register | the same CSRF step → `POST /api/auth/register/` → 201 + the user, already logged in |
| Log out | `POST /api/auth/logout/` → 204 |
| Change a filter or date | a fresh `GET /api/showtimes/?…` with the new query string. The filters live in the URL, so reloading keeps them |

## Things worth knowing ("requests I couldn't explain" at first)

1. **The 401 on `me` on every page.** It's expected, but Django logs it as an `Unauthorized:` warning. It's harmless
   noise in development.
2. **5 sequential showtime requests** on the movie and theatre pages when "All dates" is selected. That's fine at
   ~90 shows, but each page waits for the one before it. Options later: pick today's date by default, or allow a
   bigger `page_size` for this endpoint. (Anonymous rate limit: 120 requests/min, so ~7 requests per page view is
   far below it.)
3. **`GET /api/cities/` just to print one city's name** on the city and movie pages. That's small (5 rows, 2 queries),
   but a `GET /api/cities/<slug>/` detail endpoint would be more precise.
4. **Page 2+ URLs have their parameters in a different order** (`?city=…&movie=…&page=2`). They come from DRF's
   `next` link, which rebuilds the query string. They mean the same thing.
