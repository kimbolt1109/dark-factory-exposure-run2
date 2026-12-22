# Dashboard design note (stage 4, unchanged from stage 2)

`GET /dashboard` serves one self-contained HTML page: inline CSS and JavaScript, no external host, no web fonts, no images.
The page reads the service itself with `fetch` (`GET /summary`, `GET /exposures?limit=50[&ecosystem=...]`), sending the token
typed into the page as `Authorization: Bearer <token>`. Text is written with `textContent`, so nothing from the API is parsed as HTML.

## Layout

One column, at most 960 px wide, centred, system font stack.

1. Header: title "Exposure dashboard" and a one-line hint ("Enter the operations token to read the fleet").
2. Controls card: a labelled token input (`dashboard-token`), then the buttons `dashboard-open` ("Open") and `dashboard-refresh` ("Refresh"),
   then the ecosystem filter (`exposures-ecosystem`) with its label. The error banner (`dashboard-error`) sits under the controls.
3. Fleet section (hidden until a read succeeds):
   - five summary tiles (day, open exposures, overdue, exploited open, risk), each a small caption above a large plain integer;
   - the exposure list (`exposures`), one row per exposure, then an "No open exposures" line outside the list when it is empty.

An exposure row shows, left to right on desktop: the id `deployment/advisory`, the package (`heron libz`), the running version, the due day and a state badge
(`open`, `overdue`, `exploited`). The state badge is coloured and also spelled out, so colour is never the only signal.

## Widths

- Desktop (1280x800): tiles in one row of five; rows are a five-column grid with a faint caption row printed once above the list.
- Phone (390x844): controls stack (input full width, the two buttons side by side, the select full width); tiles wrap to two per row;
  each exposure row becomes a card: id and badge on the first line, then package + version, then the due day with its caption.
  Long ids and versions wrap (`overflow-wrap: anywhere`), so the page never scrolls sideways.

## States (S2-38)

| State | What shows |
|---|---|
| initial (before open) | controls only; no `summary-*` and no `exposure-*` element is visible; no error |
| error | the error banner with a message ("That token is not the operations token." or the status the service answered); the fleet section is hidden and emptied, also after an earlier success |
| loaded with exposures | tiles with the five integers; up to 50 rows in `GET /exposures` order; error hidden |
| loaded with none | tiles; the empty list; the line "No open exposures" |
| ecosystem chosen | the select keeps the choice; when open, the list is read again with `ecosystem=` and shows only matching rows |
| after refresh | tiles and rows read again; token and filter unchanged; before the first open the refresh button does nothing |

Success after failure hides the error. A reply that arrives after a newer request was made is ignored.

## Stage 4

The page, its ids, texts and states are unchanged. An exposure that is accepted (`accepted_until` set) is still listed and keeps its badge
(`open`, `overdue` or `exploited`): the page reads `overdue` and `exploited` as the service reports them, and the service never reports an
accepted exposure as overdue. The tiles show what `GET /summary` answers, where an accepted exposure counts as open but not as overdue and weighs nothing.
